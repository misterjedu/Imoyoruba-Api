"""profile username bio location

Revision ID: 002
Revises: 001
Create Date: 2026-05-15

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("profiles", sa.Column("username", sa.String(32), nullable=True))
    op.add_column("profiles", sa.Column("bio", sa.Text(), nullable=True))
    op.add_column("profiles", sa.Column("location", sa.String(255), nullable=True))
    op.execute(
        """
        CREATE UNIQUE INDEX uq_profiles_username_ci
        ON profiles (lower(username))
        WHERE username IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_profiles_username_ci")
    op.drop_column("profiles", "location")
    op.drop_column("profiles", "bio")
    op.drop_column("profiles", "username")
