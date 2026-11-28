"""Codecs for private intervention rows."""

from collections.abc import Mapping
from datetime import datetime
from typing import cast
from uuid import UUID

from app.coaching.domain.models import CoachIntervention, CoachResolution, CoachTrigger


def intervention_values(value: CoachIntervention) -> dict[str, object]:
    return {
        "id": value.id,
        "organization_id": value.organization_id,
        "simulation_id": value.simulation_id,
        "branch_id": value.branch_id,
        "turn_id": value.turn_id,
        "snapshot_id": value.snapshot_id,
        "trigger": value.trigger.value,
        "rules_version": value.rules_version,
        "explanation": value.explanation,
        "recommendation": value.recommendation,
        "quote": value.quote,
        "created_at": value.created_at,
        "resolved_at": value.resolved_at,
        "resolution": value.resolution.value if value.resolution else None,
    }


def intervention_from_row(value: object) -> CoachIntervention:
    row = cast(Mapping[str, object], value)
    return CoachIntervention(
        cast(UUID, row["id"]),
        cast(UUID, row["organization_id"]),
        cast(UUID, row["simulation_id"]),
        cast(UUID, row["branch_id"]),
        cast(UUID, row["turn_id"]),
        cast(UUID, row["snapshot_id"]),
        CoachTrigger(str(row["trigger"])),
        str(row["explanation"]),
        str(row["recommendation"]),
        str(row["quote"]),
        cast(datetime, row["created_at"]),
        cast(datetime | None, row["resolved_at"]),
        CoachResolution(str(row["resolution"])) if row["resolution"] else None,
        int(cast(int, row["rules_version"])),
    )
