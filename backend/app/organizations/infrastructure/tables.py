from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
)

from app.shared.persistence.metadata import metadata

organizations = Table(
    "organizations",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", String(100), nullable=False),
    Column("slug", String(80), nullable=False, unique=True),
    Column("active", Boolean, nullable=False, server_default="true"),
    Column("created_by", Uuid, ForeignKey("pein.users.id"), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
memberships = Table(
    "organization_memberships",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, ForeignKey("pein.organizations.id"), nullable=False),
    Column("user_id", Uuid, ForeignKey("pein.users.id"), nullable=False),
    Column("active", Boolean, nullable=False, server_default="true"),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    UniqueConstraint("organization_id", "user_id", name="uq_memberships_organization_user"),
    UniqueConstraint("organization_id", "id", name="uq_memberships_organization_id"),
)
roles = Table(
    "roles",
    metadata,
    Column("code", String(40), primary_key=True),
    Column("scope", String(20), nullable=False),
    UniqueConstraint("code", "scope"),
    CheckConstraint("scope IN ('ORGANIZATION', 'PLATFORM')", name="scope"),
)
permissions = Table("permissions", metadata, Column("code", String(80), primary_key=True))
role_permissions = Table(
    "role_permissions",
    metadata,
    Column("role_code", String(40), ForeignKey("pein.roles.code"), primary_key=True),
    Column("permission_code", String(80), ForeignKey("pein.permissions.code"), primary_key=True),
)
membership_roles = Table(
    "membership_roles",
    metadata,
    Column("organization_id", Uuid, primary_key=True),
    Column("membership_id", Uuid, primary_key=True),
    Column("role_code", String(40), primary_key=True),
    Column("scope", String(20), nullable=False, server_default="ORGANIZATION"),
    CheckConstraint("scope = 'ORGANIZATION'", name="scope"),
    ForeignKeyConstraint(
        ["organization_id", "membership_id"],
        ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
    ),
    ForeignKeyConstraint(["role_code", "scope"], ["pein.roles.code", "pein.roles.scope"]),
)
platform_roles = Table(
    "platform_user_roles",
    metadata,
    Column("user_id", Uuid, ForeignKey("pein.users.id"), primary_key=True),
    Column("role_code", String(40), primary_key=True),
    Column("scope", String(20), nullable=False, server_default="PLATFORM"),
    CheckConstraint("scope = 'PLATFORM'", name="scope"),
    ForeignKeyConstraint(["role_code", "scope"], ["pein.roles.code", "pein.roles.scope"]),
)
audit_events = Table(
    "audit_events",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, ForeignKey("pein.organizations.id"), nullable=False),
    Column("actor_id", Uuid, ForeignKey("pein.users.id"), nullable=False),
    Column("action", String(80), nullable=False),
    Column("target_id", Uuid, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

Index("ix_memberships_user_active", memberships.c.user_id, memberships.c.active)
Index("ix_memberships_organization_active", memberships.c.organization_id, memberships.c.active)
Index("ix_audit_organization_created", audit_events.c.organization_id, audit_events.c.created_at)
