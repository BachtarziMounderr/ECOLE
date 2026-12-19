"""data: expire pending level proposals made from a level the learner no longer has (KI-027)

Reading proposals no longer expires them (it is a pure read); the level change does. Rows left
pending by an earlier level change are expired once here, so they stop blocking new proposals.

Revision ID: ad6f2b4e7e54
Revises: 9c5e1a3f6d43
Create Date: 2026-12-20 10:30:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "ad6f2b4e7e54"
down_revision: str | Sequence[str] | None = "9c5e1a3f6d43"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE level_proposals p SET status = 'expired', decided_at = now()
        WHERE p.status = 'pending' AND NOT EXISTS (
          SELECT 1 FROM learner_languages l
          WHERE l.user_id = p.user_id AND l.language_code = p.language_code
            AND l.archived_at IS NULL AND l.level = p.from_level
        )
        """
    )


def downgrade() -> None:
    pass  # data fix: nothing to undo
