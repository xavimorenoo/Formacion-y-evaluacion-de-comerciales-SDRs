from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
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
from sqlalchemy.dialects.postgresql import JSONB

from app.shared.persistence.metadata import metadata

simulations = Table(
    "simulations",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("scenario_version_id", Uuid, nullable=False),
    Column("participant_membership_id", Uuid, nullable=False),
    Column("active_branch_id", Uuid),
    Column("status", String(30), nullable=False),
    Column("state", JSONB, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("turn_index", Integer, nullable=False),
    Column("event_sequence", Integer, nullable=False),
    Column("seed", Integer, nullable=False),
    Column("pain_hypothesis", Text, nullable=False),
    Column("engine_version", Integer, nullable=False),
    Column("outcome", String(40)),
    Column("loss_reason", String(40)),
    Column("point_of_no_return", JSONB(none_as_null=True)),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("ended_at", DateTime(timezone=True)),
    Column("excluded_seconds", Float, nullable=False, server_default="0"),
    Column("coach_mode", String(10), nullable=False, server_default="OFF"),
    Column("coach_pause_started_at", DateTime(timezone=True)),
    Column("coach_intervention_id", Uuid),
    Column("practice_seconds", Integer, nullable=False, server_default="0"),
    Column("rewind_count", Integer, nullable=False, server_default="0"),
    Index(
        "ix_simulations_own_history",
        "organization_id",
        "participant_membership_id",
        "started_at",
        "id",
    ),
    Index("ix_simulations_team_history", "organization_id", "started_at", "id"),
    CheckConstraint("coach_mode IN ('ON', 'OFF')", name="coach_mode"),
    CheckConstraint("practice_seconds >= 0 AND rewind_count >= 0", name="practice_nonnegative"),
    CheckConstraint(
        "(coach_pause_started_at IS NULL AND coach_intervention_id IS NULL "
        "AND status <> 'PAUSED_COACH') OR "
        "(coach_pause_started_at IS NOT NULL AND coach_intervention_id IS NOT NULL "
        "AND coach_mode = 'ON' AND status IN ('PAUSED_COACH', 'ENDED'))",
        name="coach_pause_shape",
    ),
    ForeignKeyConstraint(
        ["organization_id", "id", "active_branch_id", "coach_intervention_id"],
        [
            "pein.coach_interventions.organization_id",
            "pein.coach_interventions.simulation_id",
            "pein.coach_interventions.branch_id",
            "pein.coach_interventions.id",
        ],
        name="fk_simulations_coach_intervention",
        use_alter=True,
        deferrable=True,
        initially="DEFERRED",
    ),
    CheckConstraint("excluded_seconds >= 0", name="excluded_seconds_nonnegative"),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id"],
        ["pein.scenario_versions.organization_id", "pein.scenario_versions.id"],
        ondelete="RESTRICT",
    ),
    ForeignKeyConstraint(
        ["organization_id", "participant_membership_id"],
        ["pein.organization_memberships.organization_id", "pein.organization_memberships.id"],
        ondelete="RESTRICT",
    ),
    ForeignKeyConstraint(
        ["organization_id", "id", "active_branch_id"],
        [
            "pein.simulation_branches.organization_id",
            "pein.simulation_branches.simulation_id",
            "pein.simulation_branches.id",
        ],
        name="fk_simulations_active_branch",
        use_alter=True,
        deferrable=True,
        initially="DEFERRED",
    ),
    UniqueConstraint("organization_id", "id", name="uq_simulations_organization_id"),
    UniqueConstraint(
        "organization_id",
        "id",
        "scenario_version_id",
        name="uq_simulations_scenario_version",
    ),
    CheckConstraint(
        "status IN ('CREATED', 'RUNNING', 'PAUSED_ERROR', 'PAUSED_COACH', 'ENDED')", name="status"
    ),
    CheckConstraint("revision > 0", name="revision_positive"),
    CheckConstraint("turn_index >= 0 AND event_sequence >= 0", name="sequences_nonnegative"),
    CheckConstraint("engine_version > 0", name="engine_version_positive"),
    CheckConstraint("jsonb_typeof(state) = 'object'", name="state_object"),
    CheckConstraint(
        "point_of_no_return IS NULL OR jsonb_typeof(point_of_no_return) = 'object'",
        name="point_object",
    ),
    CheckConstraint(
        "(status = 'ENDED' AND ended_at IS NOT NULL AND outcome IS NOT NULL) OR "
        "(status <> 'ENDED' AND ended_at IS NULL AND outcome IS NULL AND loss_reason IS NULL)",
        name="terminal_shape",
    ),
    CheckConstraint(
        "(outcome = 'LOST' AND loss_reason IS NOT NULL) OR "
        "(outcome IS DISTINCT FROM 'LOST' AND loss_reason IS NULL)",
        name="loss_shape",
    ),
)

simulation_turn_leases = Table(
    "simulation_turn_leases",
    metadata,
    Column("simulation_id", Uuid, primary_key=True),
    Column("id", Uuid, nullable=False, unique=True),
    Column("organization_id", Uuid, nullable=False),
    Column("command_id", Uuid, nullable=False),
    Column("input_hash", String(64), nullable=False),
    Column("expected_revision", Integer, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id"],
        ["pein.simulations.organization_id", "pein.simulations.id"],
        ondelete="CASCADE",
    ),
    CheckConstraint("expires_at > started_at", name="positive_duration"),
    CheckConstraint("expected_revision > 0", name="revision_positive"),
    CheckConstraint("input_hash ~ '^[0-9a-f]{64}$'", name="input_hash_sha256"),
)

simulation_branches = Table(
    "simulation_branches",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("status", String(20), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("parent_branch_id", Uuid),
    Column("fork_snapshot_id", Uuid),
    Column("inherited_turn_index", Integer, nullable=False, server_default="0"),
    Column("inherited_event_sequence", Integer, nullable=False, server_default="0"),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "parent_branch_id"],
        [
            "pein.simulation_branches.organization_id",
            "pein.simulation_branches.simulation_id",
            "pein.simulation_branches.id",
        ],
        name="fk_simulation_branches_parent",
        deferrable=True,
        initially="DEFERRED",
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "parent_branch_id", "fork_snapshot_id"],
        [
            "pein.simulation_state_snapshots.organization_id",
            "pein.simulation_state_snapshots.simulation_id",
            "pein.simulation_state_snapshots.branch_id",
            "pein.simulation_state_snapshots.id",
        ],
        name="fk_simulation_branches_fork_snapshot",
        use_alter=True,
        deferrable=True,
        initially="DEFERRED",
    ),
    CheckConstraint(
        "(parent_branch_id IS NULL AND fork_snapshot_id IS NULL AND inherited_turn_index = 0 "
        "AND inherited_event_sequence = 0) OR (parent_branch_id IS NOT NULL "
        "AND fork_snapshot_id IS NOT NULL AND parent_branch_id <> id)",
        name="lineage_shape",
    ),
    CheckConstraint(
        "inherited_turn_index >= 0 AND inherited_event_sequence >= 0", name="prefix_nonnegative"
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id"],
        ["pein.simulations.organization_id", "pein.simulations.id"],
        ondelete="CASCADE",
    ),
    UniqueConstraint("organization_id", "simulation_id", "id", name="uq_simulation_branches_scope"),
    CheckConstraint("status IN ('ACTIVE', 'CLOSED', 'DISCARDED')", name="status"),
)

simulation_commands = Table(
    "simulation_commands",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("input_hash", String(64), nullable=False),
    Column("expected_revision", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("sdr_text", Text, nullable=False),
    Column("receipt", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id"],
        [
            "pein.simulation_branches.organization_id",
            "pein.simulation_branches.simulation_id",
            "pein.simulation_branches.id",
        ],
        ondelete="CASCADE",
    ),
    UniqueConstraint("organization_id", "simulation_id", "id", name="uq_simulation_commands_scope"),
    CheckConstraint("input_hash ~ '^[0-9a-f]{64}$'", name="input_hash_sha256"),
    CheckConstraint("expected_revision > 0", name="expected_revision_positive"),
    CheckConstraint("status = 'COMPLETED'", name="status"),
    CheckConstraint("jsonb_typeof(receipt) = 'object'", name="receipt_object"),
)

simulation_turns = Table(
    "simulation_turns",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("command_id", Uuid),
    Column("turn_index", Integer, nullable=False),
    Column("speaker", String(20), nullable=False),
    Column("text", Text, nullable=False),
    Column("active_seconds", Integer, nullable=False),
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
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "command_id"],
        [
            "pein.simulation_commands.organization_id",
            "pein.simulation_commands.simulation_id",
            "pein.simulation_commands.id",
        ],
        ondelete="CASCADE",
        deferrable=True,
        initially="DEFERRED",
    ),
    UniqueConstraint(
        "organization_id", "simulation_id", "branch_id", "id", name="uq_simulation_turns_scope"
    ),
    UniqueConstraint(
        "organization_id",
        "simulation_id",
        "branch_id",
        "turn_index",
        name="uq_simulation_turns_index",
    ),
    CheckConstraint("turn_index > 0 AND active_seconds >= 0", name="position_nonnegative"),
    CheckConstraint("speaker IN ('SDR', 'PROSPECT')", name="speaker"),
)

simulation_events = Table(
    "simulation_events",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("event_type", String(60), nullable=False),
    Column("schema_version", Integer, nullable=False),
    Column("details", JSONB, nullable=False),
    Column("turn_id", Uuid),
    Column("active_seconds", Integer, nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False),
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
        ["organization_id", "simulation_id", "branch_id", "turn_id"],
        [
            "pein.simulation_turns.organization_id",
            "pein.simulation_turns.simulation_id",
            "pein.simulation_turns.branch_id",
            "pein.simulation_turns.id",
        ],
        ondelete="CASCADE",
        deferrable=True,
        initially="DEFERRED",
    ),
    UniqueConstraint(
        "organization_id", "simulation_id", "sequence", name="uq_simulation_events_sequence"
    ),
    CheckConstraint("sequence > 0 AND active_seconds >= 0", name="position_nonnegative"),
    CheckConstraint("schema_version > 0", name="schema_version_positive"),
    CheckConstraint("jsonb_typeof(details) = 'object'", name="details_object"),
)

simulation_state_snapshots = Table(
    "simulation_state_snapshots",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("command_id", Uuid),
    Column("revision", Integer, nullable=False),
    Column("turn_index", Integer, nullable=False),
    Column("event_sequence", Integer, nullable=False),
    Column("status", String(30), nullable=False),
    Column("state", JSONB, nullable=False),
    Column("outcome", String(40)),
    Column("loss_reason", String(40)),
    Column("point_of_no_return", JSONB(none_as_null=True)),
    Column("schema_version", Integer, nullable=False),
    Column("state_hash", String(64), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint(
        "organization_id", "simulation_id", "branch_id", "id", name="uq_simulation_snapshots_scope"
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
        ["organization_id", "simulation_id", "command_id"],
        [
            "pein.simulation_commands.organization_id",
            "pein.simulation_commands.simulation_id",
            "pein.simulation_commands.id",
        ],
        ondelete="CASCADE",
        deferrable=True,
        initially="DEFERRED",
    ),
    CheckConstraint(
        "revision > 0 AND turn_index >= 0 AND event_sequence >= 0", name="position_nonnegative"
    ),
    CheckConstraint("schema_version > 0", name="schema_version_positive"),
    CheckConstraint("state_hash ~ '^[0-9a-f]{64}$'", name="state_hash_sha256"),
    CheckConstraint("jsonb_typeof(state) = 'object'", name="state_object"),
)

discovered_facts = Table(
    "discovered_facts",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("scenario_version_id", Uuid, nullable=False),
    Column("fact_id", Uuid, nullable=False),
    Column("fact_key", String(80), nullable=False),
    Column("prospect_turn_id", Uuid, nullable=False),
    Column("question_turn_id", Uuid),
    Column("provenance", String(40), nullable=False),
    Column("pain_speaker", String(30)),
    Column("created_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "scenario_version_id"],
        [
            "pein.simulations.organization_id",
            "pein.simulations.id",
            "pein.simulations.scenario_version_id",
        ],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["organization_id", "scenario_version_id", "fact_id"],
        [
            "pein.scenario_facts.organization_id",
            "pein.scenario_facts.scenario_version_id",
            "pein.scenario_facts.id",
        ],
        ondelete="RESTRICT",
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id", "prospect_turn_id"],
        [
            "pein.simulation_turns.organization_id",
            "pein.simulation_turns.simulation_id",
            "pein.simulation_turns.branch_id",
            "pein.simulation_turns.id",
        ],
        name="fk_discovered_facts_prospect_turn",
        ondelete="CASCADE",
        deferrable=True,
        initially="DEFERRED",
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "branch_id", "question_turn_id"],
        [
            "pein.simulation_turns.organization_id",
            "pein.simulation_turns.simulation_id",
            "pein.simulation_turns.branch_id",
            "pein.simulation_turns.id",
        ],
        name="fk_discovered_facts_question_turn",
        ondelete="CASCADE",
        deferrable=True,
        initially="DEFERRED",
    ),
    UniqueConstraint(
        "organization_id",
        "simulation_id",
        "branch_id",
        "fact_id",
        "prospect_turn_id",
        "provenance",
        name="uq_discovered_facts_evidence",
    ),
    CheckConstraint(
        "provenance IN ('DISCOVERED_BY_QUESTION', 'VOLUNTEERED_BY_PROSPECT')",
        name="provenance",
    ),
    CheckConstraint(
        "(provenance = 'DISCOVERED_BY_QUESTION' AND question_turn_id IS NOT NULL) OR "
        "(provenance = 'VOLUNTEERED_BY_PROSPECT' AND question_turn_id IS NULL)",
        name="question_provenance",
    ),
)

Index(
    "uq_simulation_branches_active",
    simulation_branches.c.organization_id,
    simulation_branches.c.simulation_id,
    unique=True,
    postgresql_where=text("status = 'ACTIVE'"),
)
Index(
    "ix_simulations_participant_started",
    simulations.c.organization_id,
    simulations.c.participant_membership_id,
    simulations.c.started_at,
)
Index(
    "ix_simulations_version_participant",
    simulations.c.organization_id,
    simulations.c.scenario_version_id,
    simulations.c.participant_membership_id,
    simulations.c.started_at,
)
Index(
    "ix_simulation_turns_replay",
    simulation_turns.c.organization_id,
    simulation_turns.c.simulation_id,
    simulation_turns.c.branch_id,
    simulation_turns.c.turn_index,
)
Index(
    "ix_simulation_events_replay",
    simulation_events.c.organization_id,
    simulation_events.c.simulation_id,
    simulation_events.c.sequence,
)
Index(
    "ix_simulation_snapshots_revision",
    simulation_state_snapshots.c.organization_id,
    simulation_state_snapshots.c.simulation_id,
    simulation_state_snapshots.c.branch_id,
    simulation_state_snapshots.c.revision,
)
Index(
    "ix_discovered_facts_fact",
    discovered_facts.c.organization_id,
    discovered_facts.c.scenario_version_id,
    discovered_facts.c.fact_id,
)
