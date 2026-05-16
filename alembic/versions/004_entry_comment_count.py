"""entry comment count

Revision ID: 004
Revises: 003
Create Date: 2026-05-16

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "entries",
        sa.Column("comment_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        UPDATE entries
        SET comment_count = counts.total
        FROM (
            SELECT entry_id, COUNT(*)::integer AS total
            FROM entry_comments
            GROUP BY entry_id
        ) AS counts
        WHERE entries.id = counts.entry_id
        """
    )


def downgrade() -> None:
    op.drop_column("entries", "comment_count")
