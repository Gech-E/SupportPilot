"""Workspace accent settings and tenant-isolated answer outcome analytics."""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "supportpilot_app"


def upgrade() -> None:
    op.execute("ALTER TABLE workspaces ALTER COLUMN confidence_threshold SET DEFAULT 0.35")
    op.execute(
        "ALTER TABLE workspaces ADD COLUMN brand_color text NOT NULL DEFAULT 'sand', "
        "ADD CONSTRAINT workspaces_brand_color_valid "
        "CHECK (brand_color IN ('sand', 'sage', 'ocean', 'plum'))"
    )
    op.execute(
        "CREATE TABLE answer_events ("
        "id uuid PRIMARY KEY DEFAULT gen_random_uuid(), "
        "workspace_id uuid NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE, "
        "outcome text NOT NULL CHECK (outcome IN ('answered', 'insufficient_evidence')), "
        "citation_count smallint NOT NULL DEFAULT 0 CHECK (citation_count BETWEEN 0 AND 5), "
        "created_at timestamptz NOT NULL DEFAULT now()"
        ")"
    )
    op.execute(
        "CREATE INDEX ix_answer_events_workspace_created "
        "ON answer_events (workspace_id, created_at)"
    )
    op.execute("ALTER TABLE answer_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE answer_events FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY answer_events_select ON answer_events FOR SELECT "
        "USING (workspace_id = app_workspace_id())"
    )
    op.execute(
        "CREATE POLICY answer_events_insert ON answer_events FOR INSERT "
        "WITH CHECK (workspace_id = app_workspace_id())"
    )
    op.execute(f"GRANT SELECT, INSERT ON answer_events TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP TABLE answer_events")
    op.execute("ALTER TABLE workspaces ALTER COLUMN confidence_threshold SET DEFAULT 0.55")
    op.execute(
        "ALTER TABLE workspaces DROP CONSTRAINT workspaces_brand_color_valid, "
        "DROP COLUMN brand_color"
    )
