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
    Uuid,
    text,
)

from app.shared.persistence.metadata import metadata

voice_segments = Table(
    "simulation_voice_segments",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("organization_id", Uuid, nullable=False),
    Column("simulation_id", Uuid, nullable=False),
    Column("branch_id", Uuid, nullable=False),
    Column("speaker", String(20), nullable=False),
    Column("text", Text, nullable=False),
    Column("provider", String(30), nullable=False),
    Column("model", String(200), nullable=False),
    Column("mime_type", String(40), nullable=False),
    Column("byte_count", Integer, nullable=False),
    Column("duration_ms", Integer, nullable=False),
    Column("provider_duration_ms", Integer),
    Column("confidence", Float),
    Column("latency_ms", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("base_revision", Integer, nullable=False),
    Column("command_id", Uuid),
    Column("turn_id", Uuid),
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
    ),
    ForeignKeyConstraint(
        ["organization_id", "simulation_id", "command_id"],
        [
            "pein.simulation_commands.organization_id",
            "pein.simulation_commands.simulation_id",
            "pein.simulation_commands.id",
        ],
        ondelete="CASCADE",
    ),
    CheckConstraint("speaker IN ('SDR', 'PROSPECT')", name="speaker"),
    CheckConstraint("char_length(text) BETWEEN 1 AND 4000", name="text_length"),
    CheckConstraint(
        "duration_ms BETWEEN 1 AND 180000 AND byte_count BETWEEN 16 AND 10485760",
        name="audio_bounds",
    ),
    CheckConstraint(
        "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence"
    ),
    CheckConstraint(
        "provider_duration_ms IS NULL OR provider_duration_ms BETWEEN 1 AND 180000",
        name="provider_duration",
    ),
    CheckConstraint("latency_ms >= 0 AND base_revision > 0", name="timing"),
    CheckConstraint(
        "(speaker = 'SDR' AND turn_id IS NULL) OR "
        "(speaker = 'PROSPECT' AND turn_id IS NOT NULL AND command_id IS NULL)",
        name="attachment_shape",
    ),
    Index("ix_voice_segments_call", "organization_id", "simulation_id"),
    Index(
        "uq_voice_segments_prospect",
        "organization_id",
        "simulation_id",
        "turn_id",
        unique=True,
        postgresql_where=text("speaker = 'PROSPECT'"),
    ),
    Index(
        "uq_voice_segments_command",
        "organization_id",
        "simulation_id",
        "command_id",
        unique=True,
        postgresql_where=text("command_id IS NOT NULL"),
    ),
)
