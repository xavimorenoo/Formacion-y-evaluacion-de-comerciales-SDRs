from enum import StrEnum

from app.shared.errors import InvalidInput


class Role(StrEnum):
    ORGANIZATION_ADMIN = "OrganizationAdmin"
    SALES_MANAGER = "SalesManager"
    COACH = "Coach"
    SDR = "SDR"
    CANDIDATE = "Candidate"


class Permission(StrEnum):
    ORGANIZATION_READ = "organization.read"
    ORGANIZATION_UPDATE = "organization.update"
    MEMBERS_READ = "members.read"
    MEMBERS_MANAGE = "members.manage"
    AUDIT_READ = "audit.read"
    SCENARIO_READ = "scenario.read"
    SCENARIO_MANAGE = "scenario.manage"
    SCENARIO_PUBLISH = "scenario.publish"
    SIMULATION_PRACTICE = "simulation.practice"
    SIMULATION_READ_OWN = "simulation.read_own"
    ANALYTICS_READ_TEAM = "analytics.read_team"
    ASSIGNMENTS_MANAGE = "assignments.manage"
    HIRING_MANAGE = "hiring.manage"
    REPLAY_READ = "learning.read"
    REPLAY_PUBLISH = "learning.publish"
    MOMENT_PROPOSE = "learning.propose"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ORGANIZATION_ADMIN: frozenset(Permission),
    Role.SALES_MANAGER: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.MEMBERS_READ,
            Permission.SCENARIO_READ,
            Permission.SCENARIO_MANAGE,
            Permission.SCENARIO_PUBLISH,
            Permission.SIMULATION_PRACTICE,
            Permission.SIMULATION_READ_OWN,
            Permission.ANALYTICS_READ_TEAM,
            Permission.ASSIGNMENTS_MANAGE,
            Permission.HIRING_MANAGE,
            Permission.REPLAY_READ,
            Permission.REPLAY_PUBLISH,
            Permission.MOMENT_PROPOSE,
        }
    ),
    Role.COACH: frozenset(
        {
            Permission.REPLAY_READ,
            Permission.MOMENT_PROPOSE,
            Permission.ORGANIZATION_READ,
            Permission.MEMBERS_READ,
            Permission.SCENARIO_READ,
            Permission.SIMULATION_PRACTICE,
            Permission.SIMULATION_READ_OWN,
        }
    ),
    Role.SDR: frozenset(
        {
            Permission.REPLAY_READ,
            Permission.ORGANIZATION_READ,
            Permission.SCENARIO_READ,
            Permission.SIMULATION_PRACTICE,
            Permission.SIMULATION_READ_OWN,
        }
    ),
    Role.CANDIDATE: frozenset({Permission.ORGANIZATION_READ}),
}


def validate_roles(roles: frozenset[Role]) -> None:
    if not roles or (Role.CANDIDATE in roles and len(roles) != 1):
        raise InvalidInput("Candidate no puede combinarse con roles del equipo.")
