"""Dashboard counts: correct for each user, and blind to everyone else's data."""

from datetime import timedelta

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.models import Application, ApplicationStatusChange, EmailMessage, FollowUpTask, Opportunity
from app.modules.analytics.overview import overview
from app.modules.analytics.service import get_summary
from tests.db.conftest import DbUser, RlsOpener
from tests.db.factories import (
    add,
    contact,
    conversation,
    draft,
    now,
    outbound_message,
    seed_everything,
    sending_draft,
)


def _inbound(session: Session, user: DbUser, thread_id: object, label: str | None) -> None:
    add(
        session,
        EmailMessage(
            user_id=user.id,
            conversation_id=thread_id,
            direction="inbound",
            from_address="them@example.test",
            to_addresses=["me@example.test"],
            classification=label,
        ),
    )


def test_new_user_sees_zeros(rls: RlsOpener, alice: DbUser) -> None:
    with rls(alice) as db:
        summary = get_summary(db, alice.id)

    assert set(summary.model_dump().values()) == {0}


def test_counts_match_the_records(engine: Engine, rls: RlsOpener, alice: DbUser) -> None:
    with Session(engine) as session:
        first = contact(session, alice.id)
        second = contact(session, alice.id)
        thread = conversation(session, alice.id, first.id)
        outbound_message(
            session, alice.id, thread.id, sending_draft(session, alice.id, first.id).id
        )
        _inbound(session, alice, thread.id, "positive")
        _inbound(session, alice, thread.id, "negative")
        _inbound(session, alice, thread.id, None)
        draft(session, alice.id, second.id, status="pending_review")
        for status in ("interview_scheduled", "assessment", "rejected", "applied"):
            opportunity = add(session, Opportunity(user_id=alice.id, title=status))
            add(
                session, Application(user_id=alice.id, opportunity_id=opportunity.id, status=status)
            )
        for due, status in ((-1, "pending"), (-2, "pending"), (3, "pending"), (-1, "cancelled")):
            add(
                session,
                FollowUpTask(
                    user_id=alice.id,
                    conversation_id=thread.id,
                    contact_id=first.id,
                    due_at=now() + timedelta(days=due),
                    sequence_number={-1: 1, -2: 2, 3: 3}[due]
                    + (10 if status == "cancelled" else 0),
                    status=status,
                ),
            )
        session.commit()

    with rls(alice) as db:
        summary = get_summary(db, alice.id)

    assert summary.model_dump() == {
        "total_contacts": 2,
        "emails_sent": 1,
        "replies_received": 3,
        "positive_replies": 1,
        "interviews": 2,
        "rejections": 1,
        "pending_drafts": 1,
        "follow_ups_due": 2,
    }


def test_other_users_data_is_never_counted(
    engine: Engine, rls: RlsOpener, alice: DbUser, bob: DbUser
) -> None:
    with Session(engine) as session:
        seed_everything(session, alice.id)
        session.commit()

    with rls(bob) as db:
        summary_through_rls = get_summary(db, bob.id)
    # Even on the privileged connection, where RLS does not apply, the owner filter holds.
    with Session(engine) as session:
        summary_without_rls = get_summary(session, bob.id)

    assert set(summary_through_rls.model_dump().values()) == {0}
    assert set(summary_without_rls.model_dump().values()) == {0}


def test_overview_from_real_records(
    engine: Engine, rls: RlsOpener, alice: DbUser, bob: DbUser
) -> None:
    with Session(engine) as session:
        seed_everything(session, bob.id)  # never counted for alice
        people = [contact(session, alice.id) for _ in range(4)]
        threads = [conversation(session, alice.id, p.id) for p in people]
        for person, thread in zip(people, threads, strict=True):
            message = outbound_message(
                session, alice.id, thread.id, sending_draft(session, alice.id, person.id).id
            )
            message.sent_at = now()
        _inbound(session, alice, threads[0].id, "positive")
        _inbound(session, alice, threads[0].id, "other")  # same conversation: counted once
        _inbound(session, alice, threads[1].id, "out_of_office")  # not a reply
        _inbound(session, alice, threads[2].id, "bounce")
        threads[2].status = "bounced"
        for status, applied in (
            ("applied", True),
            ("interview_scheduled", True),
            ("interested", False),
        ):
            opportunity = add(session, Opportunity(user_id=alice.id, title=status))
            row = add(
                session,
                Application(
                    user_id=alice.id,
                    opportunity_id=opportunity.id,
                    status=status,
                    applied_at=now() if applied else None,
                ),
            )
            if status == "interview_scheduled":
                add(
                    session,
                    ApplicationStatusChange(
                        user_id=alice.id, application_id=row.id, to_status="interview_scheduled"
                    ),
                )
        add(session, Opportunity(user_id=alice.id, title="nope", status="dismissed"))
        add(
            session,
            FollowUpTask(
                user_id=alice.id,
                conversation_id=threads[0].id,
                contact_id=people[0].id,
                due_at=now(),
                sequence_number=1,
                status="cancelled",
                cancel_reason="reply",
            ),
        )
        session.commit()

    with rls(alice) as db:
        data = overview(db, alice.id)

    assert data["funnel"] == [
        {"stage": "saved", "count": 3},
        {"stage": "applied", "count": 2},
        {"stage": "interview", "count": 1},
        {"stage": "offer", "count": 0},
    ]
    assert data["applications_by_status"] == {
        "applied": 1,
        "interview_scheduled": 1,
        "interested": 1,
    }
    outreach = data["outreach"]
    assert (outreach["emails_sent"], outreach["conversations"]) == (4, 4)
    assert outreach["replied_conversations"] == 1
    assert (outreach["reply_rate"], outreach["bounce_rate"]) == (0.25, 0.25)
    assert data["follow_ups"] == {"by_status": {"cancelled": 1}, "cancel_reasons": {"reply": 1}}
    assert data["sources"] == [{"source": "added by you", "applications": 3, "applied": 2}]
    assert len(data["weekly"]) == 12
    assert data["weekly"][-1]["emails_sent"] == 4
    assert data["weekly"][-1]["applied"] == 2
    assert data["rates"]["application_to_interview"] == 0.5

    with rls(bob) as db:
        assert overview(db, bob.id)["outreach"]["emails_sent"] == 1
