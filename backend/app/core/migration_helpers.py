"""SQL for migrations that add tables after 0002: the same privileges, RLS and triggers.

Kept in one place so every new table gets exactly the protection the original ones have, and the
schema tests (tests/db/test_schema.py) keep holding.
"""

from alembic import op

CURRENT_USER_ID = "(SELECT auth.uid())"


def protect_owned_table(table: str) -> None:
    """A user-owned table: owner-only RLS, CRUD for signed-in users, nothing for anon."""
    op.execute(f"REVOKE ALL ON {table} FROM anon, authenticated")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO authenticated")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_owner ON {table} FOR ALL TO authenticated "
        f"USING (user_id = {CURRENT_USER_ID}) WITH CHECK (user_id = {CURRENT_USER_ID})"
    )
    add_updated_at_trigger(table)


def protect_shared_table(table: str) -> None:
    """A global table (e.g. discovered listings): signed-in users read, only the backend writes."""
    op.execute(f"REVOKE ALL ON {table} FROM anon, authenticated")
    op.execute(f"GRANT SELECT ON {table} TO authenticated")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY {table}_read ON {table} FOR SELECT TO authenticated USING (true)")


def protect_append_only_table(table: str) -> None:
    """An owned audit table: the owner can read and add rows, never change or delete them."""
    op.execute(f"REVOKE ALL ON {table} FROM anon, authenticated")
    op.execute(f"GRANT SELECT, INSERT ON {table} TO authenticated")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_select_own ON {table} FOR SELECT TO authenticated "
        f"USING (user_id = {CURRENT_USER_ID})"
    )
    op.execute(
        f"CREATE POLICY {table}_insert_own ON {table} FOR INSERT TO authenticated "
        f"WITH CHECK (user_id = {CURRENT_USER_ID})"
    )


def protect_private_table(table: str) -> None:
    """Backend only: RLS on, no policy, no grants (like integration_secrets)."""
    op.execute(f"REVOKE ALL ON {table} FROM anon, authenticated")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def add_updated_at_trigger(table: str) -> None:
    op.execute(
        f"CREATE TRIGGER trg_{table}_updated_at BEFORE UPDATE ON {table} "
        "FOR EACH ROW EXECUTE FUNCTION public.set_updated_at()"
    )


def drop_policies(table: str, *names: str) -> None:
    for name in names:
        op.execute(f"DROP POLICY IF EXISTS {name} ON {table}")
