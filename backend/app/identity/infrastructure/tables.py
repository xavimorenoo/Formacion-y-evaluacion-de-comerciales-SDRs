from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Table, Uuid, func

from app.shared.persistence.metadata import metadata

# External table stub for the FK only; Alembic excludes Supabase-managed schemas.
auth_users = Table("users", metadata, Column("id", Uuid, primary_key=True), schema="auth")
users = Table(
    "users",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "auth_subject",
        Uuid,
        ForeignKey("auth.users.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    ),
    Column("display_name", String(100), nullable=False),
    Column("email", String(254), nullable=False),
    Column("active", Boolean, nullable=False, server_default="true"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
