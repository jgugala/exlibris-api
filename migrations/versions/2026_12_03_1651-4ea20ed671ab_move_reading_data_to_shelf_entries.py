"""move reading data to shelf_entries

Status, rating and review move from the shared books catalog to a per-user shelf
(#27, ADR 0009). The existing values are dropped, not copied: books have no owner
to assign them to. Downgrade restores the columns empty, with every status set to
want_to_read.

Revision ID: 4ea20ed671ab
Revises: 3cb2092025e4
Create Date: 2026-12-03 16:51:24.160488

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4ea20ed671ab"
down_revision: str | Sequence[str] | None = "3cb2092025e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Rebuild books before shelf_entries references it: batch mode drops and renames
    # the table, which is safest while nothing points at it yet.
    with op.batch_alter_table("books", schema=None) as batch_op:
        batch_op.drop_column("review")
        batch_op.drop_column("rating")
        batch_op.drop_column("status")

    op.create_table(
        "shelf_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("book_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("want_to_read", "reading", "read", name="readingstatus", native_enum=False),
            nullable=False,
        ),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("review", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        # Constraint order as create_all emits it, so the stored DDL matches the
        # tests' schema (test_upgrade_head_ddl_matches_create_all).
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shelf_entries")),
        sa.UniqueConstraint("user_id", "book_id", name=op.f("uq_shelf_entries_user_id")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_shelf_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["book_id"],
            ["books.id"],
            name=op.f("fk_shelf_entries_book_id_books"),
            ondelete="CASCADE",
        ),
    )
    with op.batch_alter_table("shelf_entries", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_shelf_entries_book_id"), ["book_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("shelf_entries", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_shelf_entries_book_id"))

    op.drop_table("shelf_entries")

    # recreate="always": positioning columns needs a table rebuild, not ALTER ADD.
    with op.batch_alter_table("books", schema=None, recreate="always") as batch_op:
        # A server default, so the NOT NULL column can be added to existing rows.
        # insert_before/after put the columns back in their baseline positions.
        batch_op.add_column(
            sa.Column(
                "status",
                sa.Enum("want_to_read", "reading", "read", name="readingstatus", native_enum=False),
                nullable=False,
                server_default="want_to_read",
            ),
            insert_before="created_at",
        )
        batch_op.add_column(sa.Column("rating", sa.Integer(), nullable=True), insert_after="status")
        batch_op.add_column(sa.Column("review", sa.Text(), nullable=True), insert_after="rating")

    # Drop the default again: the baseline revision has none, and the model sets it.
    with op.batch_alter_table("books", schema=None) as batch_op:
        batch_op.alter_column("status", server_default=None)
