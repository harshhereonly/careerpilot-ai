"""Phases 4-6 against Postgres: one shared listing per job, duplicates merged, per-user matches."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    CandidateProfile,
    DiscoveryRun,
    JobListing,
    ListingSource,
    Opportunity,
    UserPreferences,
)
from app.modules.discovery.runner import run_discovery
from tests.db.conftest import AuthHeaders, DbUser, RlsOpener
from tests.discovery_fakes import fake_http

SETTINGS = Settings(
    _env_file=None,
    discovery_sources=["remotive", "arbeitnow", "greenhouse", "lever", "adzuna"],
    greenhouse_boards=["initech"],
    lever_companies=["hooli"],
    adzuna_app_id="id",
    adzuna_app_key=SecretStr("key"),
    adzuna_queries=["intern"],
    match_min_score=35,
)


@pytest.fixture(autouse=True)
def clean_listings(engine: Engine) -> Iterator[None]:
    yield
    with Session(engine) as session:
        session.execute(delete(Opportunity).where(Opportunity.listing_id.is_not(None)))
        session.execute(delete(ListingSource))
        session.execute(delete(JobListing))
        session.execute(delete(DiscoveryRun))
        session.commit()


def discover(engine: Engine, **kwargs: object) -> dict[str, object]:
    with Session(engine, expire_on_commit=False) as session:
        return run_discovery(session, trigger="manual", settings=SETTINGS, http_factory=fake_http,
                             **kwargs)  # type: ignore[arg-type]  # fmt: skip


def make_student(engine: Engine, user: DbUser) -> None:
    with Session(engine) as session:
        session.add(
            CandidateProfile(
                user_id=user.id,
                skills=["SQL"],
                programming_languages=["Python"],
                frameworks=["FastAPI"],
                tools=["PostgreSQL", "Docker"],
                degree="B.Tech",
                graduation_year=2026,
            )
        )
        session.add(
            UserPreferences(
                user_id=user.id,
                internship_roles=["Backend Intern", "Data Analyst Intern"],
                employment_types=["internship"],
                work_modes=["remote"],
                locations=["Bengaluru"],
                experience_level="fresher",
            )
        )
        session.commit()


def test_a_cycle_stores_each_job_once_and_merges_cross_source_duplicates(engine: Engine) -> None:
    result = discover(engine)
    statuses = {run["source"]: run["status"] for run in result["runs"]}  # type: ignore[attr-defined]
    assert statuses == dict.fromkeys(["remotive", "arbeitnow", "greenhouse", "lever", "adzuna"],
                                     "succeeded")  # fmt: skip
    with Session(engine) as session:
        listings = session.scalars(select(JobListing)).all()
        # 6 source records, but Acme's intern job appears on Remotive and Arbeitnow.
        assert session.scalar(select(func.count()).select_from(ListingSource)) == 6
        assert len(listings) == 5
        acme = next(row for row in listings if row.title == "Backend Engineering Intern")
        sources = session.scalars(
            select(ListingSource.source).where(ListingSource.listing_id == acme.id)
        ).all()
        assert sorted(sources) == ["arbeitnow", "remotive"]
        assert "Docker" in acme.skills  # merged from the Arbeitnow copy
        assert acme.attribution == "Source: Remotive (remotive.com)"
        assert {row.employment_type for row in listings} >= {"internship", "full_time"}


def test_running_again_updates_instead_of_duplicating(engine: Engine) -> None:
    discover(engine)
    second = discover(engine)
    assert all(run["created"] == 0 for run in second["runs"])  # type: ignore[attr-defined]
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(JobListing)) == 5


def test_old_and_vanished_listings_expire(engine: Engine) -> None:
    discover(engine)
    with Session(engine) as session:
        session.execute(
            text("UPDATE job_listings SET last_seen_at = now() - interval '5 days' "
                 "WHERE source = 'lever'")
        )  # fmt: skip
        session.execute(
            text("UPDATE job_listings SET deadline = now() - interval '1 day' "
                 "WHERE source = 'greenhouse'")
        )  # fmt: skip
        session.commit()
    discover(engine, sources=["remotive"])
    with Session(engine) as session:
        expired = set(
            session.scalars(select(JobListing.source).where(JobListing.status == "expired"))
        )
        assert expired == {"lever", "greenhouse"}


def test_matches_are_per_user_and_explainable(
    engine: Engine, alice: DbUser, bob: DbUser, rls: RlsOpener
) -> None:
    make_student(engine, alice)
    discover(engine)
    with rls(alice) as session:
        mine = session.scalars(select(Opportunity).where(Opportunity.listing_id.is_not(None))).all()
        assert mine
        assert all(o.status == "new" for o in mine)
        titles = {session.get(JobListing, o.listing_id).title for o in mine}  # type: ignore[union-attr]
        assert "Backend Engineering Intern" in titles
        assert "Senior Frontend Engineer" not in titles  # not an internship, which alice wants
        top = max(mine, key=lambda o: o.match_score or 0)
        assert top.match_analysis["breakdown"]["skills"]["reasons"]
        assert "not a prediction" in top.match_analysis["disclaimer"]
    with rls(bob) as session:
        assert session.scalars(select(Opportunity)).all() == []
        # Listings themselves are shared: bob reads the same rows.
        assert session.scalar(select(func.count()).select_from(JobListing)) == 5


def test_users_cannot_write_shared_listings(alice: DbUser, rls: RlsOpener, engine: Engine) -> None:
    discover(engine, sources=["remotive"])
    with rls(alice) as session, pytest.raises(Exception, match="permission denied"):
        session.execute(text("UPDATE job_listings SET title = 'hacked'"))


def test_cron_endpoint_needs_the_secret(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    assert api.post("/api/v1/discovery/run").status_code == 401
    unset = api.post("/api/v1/discovery/run", headers={"X-Cron-Secret": "x"})
    assert unset.status_code == 503  # no secret configured on the server
    monkeypatch.setenv("CRON_SECRET", "s3cret-value")
    get_settings.cache_clear()
    assert api.post("/api/v1/discovery/run", headers={"X-Cron-Secret": "nope"}).status_code == 401


def test_status_and_rematch_for_a_signed_in_user(
    api: TestClient, auth: AuthHeaders, alice: DbUser, engine: Engine
) -> None:
    discover(engine)
    status = api.get("/api/v1/discovery/status", headers=auth(alice)).json()
    assert {s["source"] for s in status["sources"]} == {"remotive", "arbeitnow", "greenhouse",
                                                        "lever", "adzuna"}  # fmt: skip
    make_student(engine, alice)
    counts = api.post("/api/v1/discovery/rematch", headers=auth(alice)).json()
    assert counts["created"] >= 1
    assert counts["scored"] == 5
