from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)

from app.shared.persistence.metadata import metadata

assessments = Table(
    "candidate_assessments",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, ForeignKey("pein.organizations.id"), nullable=False),
    Column("candidate_name", String(100), nullable=False),
    Column("email", String(254), nullable=False),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("results_policy", String(30), nullable=False),
    Column("participant_membership_id", Uuid),
    Column("accepted_at", DateTime(timezone=True)),
    Column("revoked_at", DateTime(timezone=True)),
    UniqueConstraint("organization_id", "id", name="uq_candidate_assessments_organization_id"),
    ForeignKeyConstraint(
        ["organization_id", "participant_membership_id"],
        ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
    ),
    CheckConstraint(
        "expires_at > created_at AND expires_at <= created_at + interval '30 days'", name="expiry"
    ),
    CheckConstraint("results_policy IN ('WITHHELD','AFTER_COMPLETION')", name="results_policy"),
    CheckConstraint(
        "(accepted_at IS NULL) = (participant_membership_id IS NULL)", name="acceptance"
    ),
    Index("ix_candidate_assessments_roster", "organization_id", "created_at", "id"),
)
slots = Table(
    "candidate_slots",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("assessment_id", Uuid, nullable=False),
    Column("scenario_version_id", Uuid, nullable=False),
    Column("position", Integer, nullable=False),
    Column("simulation_id", Uuid, unique=True),
    UniqueConstraint("organization_id", "id", name="uq_candidate_slots_organization_id"),
    UniqueConstraint("assessment_id", "position", name="uq_candidate_slots_position"),
    UniqueConstraint("assessment_id", "scenario_version_id", name="uq_candidate_slots_version"),
    ForeignKeyConstraint(
        ["organization_id", "assessment_id"],
        ["pein.candidate_assessments.organization_id", "pein.candidate_assessments.id"],
    ),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id"],
        ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id"],
        ["pein.simulations.organization_id", "pein.simulations.id"],
    ),
    CheckConstraint("position BETWEEN 1 AND 3", name="position"),
)
