"""Private Supabase Storage buckets and their owner-only policies.

Files live under ``<user_id>/...``. A signed-in user can read and write only objects whose first
folder is their own id. On plain Postgres (tests, local dev) there is no ``storage`` schema and
this migration does nothing.

Revision ID: 0003_storage_buckets
Revises: 0002_rls_and_triggers
"""

from alembic import op

revision = "0003_storage_buckets"
down_revision = "0002_rls_and_triggers"
branch_labels = None
depends_on = None

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
BUCKETS = {
    # bucket: (size limit in bytes, allowed MIME types)
    "resumes": (5 * 1024 * 1024, (PDF, DOCX)),
    "documents": (5 * 1024 * 1024, (PDF,)),
}
POLICY_PREFIX = "careerpilot_owner"
OWNER_CHECK = (
    "bucket_id IN ('resumes', 'documents') "
    "AND (storage.foldername(name))[1] = (SELECT auth.uid())::text"
)
COMMANDS = ("SELECT", "INSERT", "UPDATE", "DELETE")


def _storage_exists_sql(body: str) -> str:
    return f"""
    DO $$
    BEGIN
      IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'storage' AND table_name = 'buckets'
      ) THEN
        {body}
      END IF;
    END $$;
    """


def upgrade() -> None:
    statements: list[str] = []
    for bucket, (limit, mimes) in BUCKETS.items():
        mime_array = "ARRAY[" + ", ".join(f"''{m}''" for m in mimes) + "]"
        statements.append(
            "EXECUTE 'INSERT INTO storage.buckets (id, name, public, file_size_limit, "
            f"allowed_mime_types) VALUES (''{bucket}'', ''{bucket}'', false, {limit}, "
            f"{mime_array}) ON CONFLICT (id) DO UPDATE SET public = false, "
            "file_size_limit = EXCLUDED.file_size_limit, "
            "allowed_mime_types = EXCLUDED.allowed_mime_types';"
        )
    check = OWNER_CHECK.replace("'", "''")
    for command in COMMANDS:
        name = f"{POLICY_PREFIX}_{command.lower()}"
        statements.append(f"EXECUTE 'DROP POLICY IF EXISTS {name} ON storage.objects';")
        if command == "INSERT":
            clause = f"WITH CHECK ({check})"
        elif command == "UPDATE":
            clause = f"USING ({check}) WITH CHECK ({check})"
        else:
            clause = f"USING ({check})"
        statements.append(
            f"EXECUTE 'CREATE POLICY {name} ON storage.objects FOR {command} "
            f"TO authenticated {clause}';"
        )
    op.execute(_storage_exists_sql("\n        ".join(statements)))


def downgrade() -> None:
    statements = [
        f"EXECUTE 'DROP POLICY IF EXISTS {POLICY_PREFIX}_{c.lower()} ON storage.objects';"
        for c in COMMANDS
    ]
    # Buckets are left in place: deleting them would delete users' files.
    op.execute(_storage_exists_sql("\n        ".join(statements)))
