from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.shared.persistence.metadata import metadata

evaluation_jobs = Table(
    "evaluation_jobs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("scenario_version_id", Uuid, nullable=False),
    Column("final_revision", Integer, nullable=False),
    Column("rubric_version", Integer, nullable=False),
    Column("status", String(15), nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("available_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("lease_token", Uuid),
    Column("lease_until", DateTime(timezone=True)),
    Column("error_code", String(80)),
    Column("result", JSONB(none_as_null=True)),
    Column("completed_at", DateTime(timezone=True)),
    UniqueConstraint("organization_id", "id", name="uq_evaluation_jobs_tenant"),
    UniqueConstraint(
        "organization_id", "simulation_id", "branch_id", "final_revision", "rubric_version"
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id"],
        [
            "pein.simulation_branches.organization_id",
            "pein.simulation_branches.simulation_id",
            "pein.simulation_branches.id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id"],
        ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
    ),
    CheckConstraint(
        "final_revision > 0 AND rubric_version = 1 AND attempts BETWEEN 0 AND 3",
        name="evaluation_versions",
    ),
    CheckConstraint(
        "status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')", name="evaluation_status"
    ),
    CheckConstraint(
        "(status = 'RUNNING' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
        "(status <> 'RUNNING' AND lease_token IS NULL AND lease_until IS NULL)",
        name="evaluation_lease",
    ),
    CheckConstraint(
        "(status = 'COMPLETED' AND result IS NOT NULL AND completed_at IS NOT NULL) OR "
        "(status <> 'COMPLETED' AND result IS NULL AND completed_at IS NULL)",
        name="evaluation_result",
    ),
    Index("ix_evaluation_jobs_dispatch", "status", "available_at", "lease_until"),
)
