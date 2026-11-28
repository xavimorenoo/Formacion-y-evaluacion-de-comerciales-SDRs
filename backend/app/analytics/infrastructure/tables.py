from sqlalchemy import Column, DateTime, ForeignKeyConstraint, Index, Table, Uuid, text

from app.shared.persistence.metadata import metadata

scenario_assignments = Table(
    "scenario_assignments",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("participant_membership_id", Uuid, nullable=False),
    Column("scenario_version_id", Uuid, nullable=False),
    Column("assigned_by", Uuid, nullable=False),
    Column("assigned_at", DateTime(timezone=True), nullable=False),
    Column("due_at", DateTime(timezone=True)),
    Column("cancelled_at", DateTime(timezone=True)),
    ForeignKeyConstraint(
        ["organization_id", "participant_membership_id"],
        ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
        ondelete="CASCADE",
        name="fk_scenario_assignments_participant",
    ),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id"],
        ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
    ),
    ForeignKeyConstraint(
        ["organization_id", "assigned_by"],
        ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
        name="fk_scenario_assignments_assigner",
    ),
    Index("ix_scenario_assignments_participant", "organization_id", "participant_membership_id"),
    Index(
        "uq_scenario_assignments_active",
        "organization_id",
        "participant_membership_id",
        "scenario_version_id",
        unique=True,
        postgresql_where=text("cancelled_at IS NULL"),
    ),
)
