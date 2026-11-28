"""Describe observed team results; never interpret cross-person order as progress."""

from collections import defaultdict
from statistics import mean
from uuid import UUID

from app.analytics.domain.team import (
    CommonWeakness,
    PeerComparison,
    PeerScore,
    ScenarioAnalytics,
    TeamAttempt,
    TeamSeries,
    TeamSpin,
    WeaknessExample,
)
from app.evaluations.domain.models import Grade
from app.scenarios.domain.models import SpinLayer
from app.simulations.domain.models import SimulationStatus

type Cohort = tuple[int, bool, str, str | None, str | None]


def cohorts(entries: tuple[TeamAttempt, ...]) -> dict[Cohort, list[TeamAttempt]]:
    groups: dict[Cohort, list[TeamAttempt]] = defaultdict(list)
    for entry in entries:
        item, result = entry.attempt, entry.attempt.result
        if item.status is not SimulationStatus.ENDED or item.needs_coach_resolution or not result:
            continue
        groups[
            (
                result.rubric_version,
                result.metrics.assisted,
                result.semantic.status,
                result.semantic.provider,
                result.semantic.model,
            )
        ].append(entry)
    return groups


def team_series(entries: tuple[TeamAttempt, ...]) -> tuple[TeamSeries, ...]:
    return tuple(_series(key, group) for key, group in cohorts(entries).items())


def _series(key: Cohort, entries: list[TeamAttempt]) -> TeamSeries:
    spin: list[TeamSpin] = []
    for layer in SpinLayer:
        values = [
            (entry.member.id, score.score)
            for entry in entries
            if entry.attempt.result
            for score in entry.attempt.result.spin
            if score.layer is layer and score.score is not None
        ]
        spin.append(
            TeamSpin(
                layer,
                round(mean(score for _, score in values), 1) if values else None,
                len(values),
                len({member for member, _ in values}),
            )
        )
    evidence: dict[str, dict[tuple[UUID, UUID], WeaknessExample]] = defaultdict(dict)
    for entry in sorted(
        entries, key=lambda e: (e.attempt.started_at, e.attempt.simulation_id), reverse=True
    ):
        if not entry.attempt.result:
            continue
        for feedback in entry.attempt.result.semantic.feedback:
            if feedback.accepted and feedback.grade is Grade.NEEDS_WORK and feedback.citations:
                evidence[feedback.criterion.value].setdefault(
                    (entry.member.id, entry.attempt.simulation_id),
                    WeaknessExample(
                        entry.member,
                        entry.attempt.simulation_id,
                        feedback.citations[0].quote,
                        feedback.explanation,
                        feedback.citations[0].turn_id,
                    ),
                )
    weaknesses = []
    for criterion, cases in sorted(evidence.items()):
        participants = len({member for member, _ in cases})
        if participants >= 2:
            # Choose one example per participant before truncating to two citations.
            examples: dict[UUID, WeaknessExample] = {}
            for (member, _), example in cases.items():
                examples.setdefault(member, example)
            weaknesses.append(
                CommonWeakness(criterion, participants, len(cases), tuple(examples.values())[:2])
            )
    return TeamSeries(
        *key,
        len(entries),
        len({e.member.id for e in entries}),
        round(mean(e.attempt.result.overall for e in entries if e.attempt.result), 1),
        tuple(spin),
        tuple(weaknesses),
    )


def peer_comparisons(entries: tuple[TeamAttempt, ...]) -> tuple[PeerComparison, ...]:
    result = []
    for key, group in cohorts(entries).items():
        versions: dict[UUID, list[TeamAttempt]] = defaultdict(list)
        for entry in group:
            versions[entry.attempt.scenario_version_id].append(entry)
        for version_id, version_entries in versions.items():
            members: dict[UUID, list[TeamAttempt]] = defaultdict(list)
            for entry in version_entries:
                members[entry.member.id].append(entry)
            if len(members) < 2:
                continue
            scores = tuple(
                PeerScore(
                    items[0].member,
                    round(mean(e.attempt.result.overall for e in items if e.attempt.result), 1),
                    len(items),
                )
                for items in sorted(
                    members.values(),
                    key=lambda items: (items[0].member.display_name.casefold(), items[0].member.id),
                )
            )
            item = version_entries[0].attempt
            result.append(
                PeerComparison(version_id, item.scenario_title, item.version_number, *key, scores)
            )
    return tuple(result)


def scenario_analytics(entries: tuple[TeamAttempt, ...]) -> tuple[ScenarioAnalytics, ...]:
    versions: dict[UUID, list[TeamAttempt]] = defaultdict(list)
    for entry in entries:
        versions[entry.attempt.scenario_version_id].append(entry)
    return tuple(
        ScenarioAnalytics(
            items[0].attempt.scenario_id,
            version_id,
            items[0].attempt.scenario_title,
            items[0].attempt.version_number,
            len(items),
            len({e.member.id for e in items}),
            team_series(tuple(items)),
        )
        for version_id, items in sorted(
            versions.items(),
            key=lambda pair: (
                pair[1][0].attempt.scenario_title.casefold(),
                pair[1][0].attempt.version_number,
                pair[0],
            ),
        )
    )
