"""Private intervention and action receipts with tenant/branch causal constraints."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)

from app.shared.persistence.metadata import metadata

coach_interventions = Table(
    "coach_interventions",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("turn_id", Uuid, nullable=False),
    Column("snapshot_id", Uuid, nullable=False),
    Column("trigger", String(40), nullable=False),
    Column("rules_version", Integer, nullable=False),
    Column("explanation", Text, nullable=False),
    Column("recommendation", Text, nullable=False),
    Column("quote", String(400), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("resolved_at", DateTime(timezone=True)),
    Column("resolution", String(20)),
    UniqueConstraint(
        "organization_id", "simulation_id", "branch_id", "id", name="uq_coach_interventions_scope"
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id", "turn_id"],
        [
            "pein.simulation_turns.organization_id",
            "pein.simulation_turns.simulation_id",
            "pein.simulation_turns.branch_id",
            "pein.simulation_turns.id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id", "snapshot_id"],
        [
            "pein.simulation_state_snapshots.organization_id",
            "pein.simulation_state_snapshots.simulation_id",
            "pein.simulation_state_snapshots.branch_id",
            "pein.simulation_state_snapshots.id",
        ],
        deferrable=True,
        initially="DEFERRED",
    ),
    CheckConstraint("rules_version > 0", name="rules_version_positive"),
    CheckConstraint(
        "(resolved_at IS NULL AND resolution IS NULL) OR "
        "(resolved_at IS NOT NULL AND resolution IS NOT NULL AND resolved_at >= created_at "
        "AND resolution IN ('CONTINUE', 'REWIND', 'MODE_OFF'))",
        name="resolution_shape",
    ),
)
Index(
    "uq_coach_interventions_pending",
    coach_interventions.c.simulation_id,
    unique=True,
    postgresql_where=text("resolved_at IS NULL"),
)

coaching_commands = Table(
    "coaching_commands",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("input_hash", String(64), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("action", String(20), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id"],
        [
            "pein.simulation_branches.organization_id",
            "pein.simulation_branches.simulation_id",
            "pein.simulation_branches.id",
        ],
        ondelete="CASCADE",
    ),
    CheckConstraint("input_hash ~ '^[0-9a-f]{64}$'", name="input_hash_sha256"),
    CheckConstraint("revision > 0", name="revision_positive"),
    CheckConstraint("action IN ('MODE', 'CONTINUE', 'REWIND')", name="action"),
)
