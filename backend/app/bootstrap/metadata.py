"""Explicit model registration for migration comparison, outside the domain."""

from app.analytics.infrastructure import tables as analytics_tables
from app.coaching.infrastructure import tables as coaching_tables
from app.evaluations.infrastructure import tables as evaluation_tables
from app.hiring.infrastructure import tables as hiring_tables
from app.identity.infrastructure import tables as identity_tables
from app.learning.infrastructure import tables as learning_tables
from app.observability.infrastructure import tables as observability_tables
from app.organizations.infrastructure import tables as organization_tables
from app.prospects.infrastructure import tables as prospect_tables
from app.scenarios.infrastructure import tables as scenario_tables
from app.shared.persistence.metadata import metadata
from app.simulations.infrastructure import tables as simulation_tables
from app.voice.infrastructure import tables as voice_tables

__all__ = [
    "analytics_tables",
    "coaching_tables",
    "evaluation_tables",
    "identity_tables",
    "hiring_tables",
    "learning_tables",
    "observability_tables",
    "organization_tables",
    "prospect_tables",
    "scenario_tables",
    "simulation_tables",
    "voice_tables",
    "metadata",
]
