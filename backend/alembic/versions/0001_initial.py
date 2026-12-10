"""initial schema: 4 enums + 5 tables, constraints and indexes

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-02

依据 02 §5/§9：一次建全 users/categories/events/registrations/audit_logs。
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

ENUM_DEFS: dict[str, tuple[str, ...]] = {
    "user_role": ("admin", "organizer", "participant"),
    "user_status": ("active", "disabled"),
    "event_status": ("draft", "published", "cancelled", "finished"),
    "registration_status": ("registered", "checked_in", "cancelled"),
}


def _create_enums() -> None:
    for name, values in ENUM_DEFS.items():
        values_sql = ", ".join(f"'{value}'" for value in values)
        op.execute(f"CREATE TYPE {name} AS ENUM ({values_sql})")


def _drop_enums() -> None:
    for name in reversed(list(ENUM_DEFS)):
        op.execute(f"DROP TYPE IF EXISTS {name}")


def upgrade() -> None:
    _create_enums()

    user_role = postgresql.ENUM(*ENUM_DEFS["user_role"], name="user_role", create_type=False)
    user_status = postgresql.ENUM(
        *ENUM_DEFS["user_status"], name="user_status", create_type=False
    )
    event_status = postgresql.ENUM(
        *ENUM_DEFS["event_status"], name="event_status", create_type=False
    )
    registration_status = postgresql.ENUM(
        *ENUM_DEFS["registration_status"],
        name="registration_status",
        create_type=False,
    )

    op.create_table(
        "users",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("display_name", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", user_role, nullable=False, server_default=sa.text("'participant'")),
        sa.Column("status", user_status, nullable=False, server_default=sa.text("'active'")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("uq_users_username", "users", ["username"], unique=True)
    op.create_index(
        "uq_users_email_active",
        "users",
        ["email"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND email IS NOT NULL"),
    )
    op.create_index(
        "idx_users_role",
        "users",
        ["role"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_users_status",
        "users",
        ["status"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "categories",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
    )
    op.create_index(
        "uq_categories_name_active",
        "categories",
        ["name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_categories_sort",
        "categories",
        ["sort_order", "created_at"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "events",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("category_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organizer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", event_status, nullable=False, server_default=sa.text("'draft'")),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.String(length=300), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("registration_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_events"),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name="fk_events_category",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organizer_id"],
            ["users.id"],
            name="fk_events_organizer",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("capacity > 0", name="ck_events_capacity"),
        sa.CheckConstraint("end_at > start_at", name="ck_events_time_order"),
        sa.CheckConstraint(
            "registration_deadline <= start_at", name="ck_events_deadline"
        ),
        sa.CheckConstraint(
            "status <> 'cancelled' OR cancel_reason IS NOT NULL",
            name="ck_events_cancel_reason",
        ),
    )
    op.create_index(
        "idx_events_status_start",
        "events",
        ["status", "start_at"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_events_category_start",
        "events",
        ["category_id", "start_at"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_events_organizer_status",
        "events",
        ["organizer_id", "status"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "idx_events_deadline",
        "events",
        ["registration_deadline"],
        postgresql_where=sa.text("status = 'published'"),
    )

    op.create_table(
        "registrations",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("event_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            registration_status,
            nullable=False,
            server_default=sa.text("'registered'"),
        ),
        sa.Column(
            "registered_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_registrations"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name="fk_registrations_event",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_registrations_user",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["checked_in_by"],
            ["users.id"],
            name="fk_registrations_checked_in_by",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "status <> 'cancelled' OR cancelled_at IS NOT NULL",
            name="ck_registrations_cancelled_at",
        ),
        sa.CheckConstraint(
            "status <> 'checked_in' OR checked_in_at IS NOT NULL",
            name="ck_registrations_checked_at",
        ),
    )
    op.create_index(
        "uq_registrations_event_user",
        "registrations",
        ["event_id", "user_id"],
        unique=True,
    )
    op.create_index(
        "idx_registrations_event_status",
        "registrations",
        ["event_id", "status", "registered_at"],
    )
    op.execute(
        "CREATE INDEX idx_registrations_user ON registrations (user_id, registered_at DESC)"
    )

    op.create_table(
        "audit_logs",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=20), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("resource_type", sa.String(length=30), nullable=False),
        sa.Column("resource_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name="fk_audit_logs_actor",
            ondelete="SET NULL",
        ),
    )
    op.execute(
        "CREATE INDEX idx_audit_logs_created ON audit_logs (created_at DESC)"
    )
    op.execute(
        "CREATE INDEX idx_audit_logs_actor ON audit_logs (actor_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX idx_audit_logs_resource "
        "ON audit_logs (resource_type, resource_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX idx_audit_logs_action ON audit_logs (action, created_at DESC)"
    )
    op.create_index("idx_audit_logs_request", "audit_logs", ["request_id"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("registrations")
    op.drop_table("events")
    op.drop_table("categories")
    op.drop_table("users")
    _drop_enums()
