"""Phase 17: data export and account deletion, for the caller only."""

from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.models import Base, IntegrationSecret, ResumeVersion, User, UserIntegration
from app.modules.account.service import owned_tables
from tests.db.conftest import AuthHeaders, DbUser, TokenAwareMemoryStorage
from tests.db.factories import add, seed_everything

V1 = "/api/v1"


def _seed(engine: Engine, *users: DbUser) -> None:
    with Session(engine) as session:
        for user in users:
            seed_everything(session, user.id)
            session.flush()
            integration = session.scalars(
                select(UserIntegration).where(UserIntegration.user_id == user.id)
            ).first()
            assert integration is not None
            integration.config = {"oauth": {"state_sha256": "x"}, "label": "kept"}
            if session.scalar(
                select(IntegrationSecret.id).where(
                    IntegrationSecret.integration_id == integration.id
                )
            ):
                continue
            add(
                session,
                IntegrationSecret(
                    user_id=user.id, integration_id=integration.id, encrypted_payload=b"secret"
                ),
            )
        session.commit()


def test_export_contains_only_my_data_and_no_secrets(
    api: TestClient, auth: AuthHeaders, alice: DbUser, bob: DbUser, engine: Engine
) -> None:
    _seed(engine, alice, bob)
    response = api.get(f"{V1}/account/export", headers=auth(alice))
    assert response.status_code == 200, response.text
    assert "attachment" in response.headers["content-disposition"]
    data = response.json()
    assert data["user"]["id"] == str(alice.id)
    assert "integration_secrets" not in data["tables"]
    assert "secret" not in response.text.replace("integration", "")
    assert data["tables"]["user_integrations"][0]["config"] == {"label": "kept"}
    for table, rows in data["tables"].items():
        assert {r["user_id"] for r in rows} == {str(alice.id)}, table
    assert len(data["tables"]) >= 15


def test_delete_needs_exact_confirmation_and_removes_only_my_data(
    api: TestClient,
    auth: AuthHeaders,
    alice: DbUser,
    bob: DbUser,
    engine: Engine,
    storage: TokenAwareMemoryStorage,
) -> None:
    _seed(engine, alice, bob)
    with Session(engine) as session:
        for path in session.scalars(select(ResumeVersion.storage_path)):
            storage.objects[("resumes", path)] = (b"%PDF", "application/pdf")
    a = auth(alice)
    assert (
        api.post(f"{V1}/account/delete", headers=a, json={"email": alice.email}).status_code == 422
    )
    wrong = api.post(
        f"{V1}/account/delete",
        headers=a,
        json={"confirm": "DELETE MY ACCOUNT", "email": "someone@else.io"},
    )
    assert wrong.json()["error"]["code"] == "email_mismatch"

    done = api.post(
        f"{V1}/account/delete",
        headers=a,
        json={"confirm": "DELETE MY ACCOUNT", "email": alice.email},
    )
    assert done.status_code == 200, done.text
    assert done.json() == {"deleted": True, "files_deleted": 1, "sign_in_deleted": False}
    assert all(not path.startswith(str(alice.id)) for _, path in storage.objects)
    assert any(path.startswith(str(bob.id)) for _, path in storage.objects)

    with Session(engine) as session:
        assert session.get(User, alice.id) is None
        assert session.get(User, bob.id) is not None
        for table in [*owned_tables(), Base.metadata.tables["integration_secrets"]]:
            mine = session.scalar(
                select(func.count()).select_from(table).where(table.c.user_id == alice.id)
            )
            assert mine == 0, table.name
        assert (
            session.scalar(
                select(func.count())
                .select_from(IntegrationSecret)
                .where(IntegrationSecret.user_id == bob.id)
            )
            == 1
        )
