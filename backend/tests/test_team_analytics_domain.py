from dataclasses import replace
from uuid import uuid4

from app.analytics.domain.team import TeamAttempt, TeamMember
from app.analytics.domain.team_progress import peer_comparisons, scenario_analytics, team_series
from app.evaluations.domain.models import Citation, Criterion, Feedback, Grade, SemanticEvaluation
from app.scenarios.domain.models import SpinLayer
from app.simulations.domain.models import SimulationStatus, Speaker
from tests.test_analytics_domain import attempt


def test_peer_means_require_two_people_same_version_and_evaluator_and_are_not_progress() -> None:
    first, last, other = attempt(10), attempt(30), attempt(70)
    member, peer = TeamMember(uuid4(), "Ana"), TeamMember(uuid4(), "Luis")
    last = replace(last, scenario_version_id=first.scenario_version_id)
    other = replace(other, scenario_version_id=first.scenario_version_id)
    entries = (TeamAttempt(member, first), TeamAttempt(member, last), TeamAttempt(peer, other))
    comparison = peer_comparisons(entries)[0]
    assert [row.mean_overall for row in comparison.scores] == [20, 70]
    assert [row.evaluated_attempts for row in comparison.scores] == [2, 1]
    assert peer_comparisons(entries[:2]) == ()
    assert peer_comparisons((entries[0], replace(entries[2], attempt=attempt(70)))) == ()
    assert other.result
    assisted = replace(
        other, result=replace(other.result, metrics=replace(other.result.metrics, assisted=True))
    )
    assert peer_comparisons((entries[0], TeamAttempt(peer, assisted))) == ()


def test_team_spin_counts_non_null_calls_and_distinct_participants_without_zero_fill() -> None:
    first, last = attempt(), attempt()
    assert first.result and last.result
    first = replace(
        first,
        result=replace(
            first.result,
            spin=tuple(
                replace(value, score=20)
                if value.layer is SpinLayer.PROBLEM
                else replace(value, score=None)
                for value in first.result.spin
            ),
        ),
    )
    last = replace(
        last,
        result=replace(
            last.result,
            spin=tuple(
                replace(value, score=60)
                if value.layer is SpinLayer.PROBLEM
                else replace(value, score=None)
                for value in last.result.spin
            ),
        ),
    )
    member = TeamMember(uuid4(), "Ana")
    series = team_series((TeamAttempt(member, first), TeamAttempt(member, last)))[0]
    score = next(value for value in series.spin if value.layer is SpinLayer.PROBLEM)
    assert (score.score, score.evaluated_attempts, score.participants) == (40, 2, 1)
    assert series.spin[0].score is None and series.spin[0].evaluated_attempts == 0


def test_common_weakness_requires_two_people_accepted_cited_cases_and_deduplicates_feedback() -> (
    None
):
    first, last = attempt(), attempt()
    assert first.result and last.result
    citation = Citation(uuid4(), 1, Speaker.SDR, 0, 4, "Hola")
    feedback = Feedback(
        Criterion.OPENING, Grade.NEEDS_WORK, "Falta contexto", 90, (citation,), True
    )
    semantic = SemanticEvaluation(
        "ASSESSED",
        (feedback, feedback, replace(feedback, accepted=False), replace(feedback, citations=())),
        provider="compatible",
        model="m1",
    )
    first = replace(first, result=replace(first.result, semantic=semantic))
    last = replace(last, result=replace(last.result, semantic=semantic))
    member, peer = TeamMember(uuid4(), "Ana"), TeamMember(uuid4(), "Luis")
    assert (
        team_series((TeamAttempt(member, first), TeamAttempt(member, last)))[0].common_weaknesses
        == ()
    )
    weakness = team_series((TeamAttempt(member, first), TeamAttempt(peer, last)))[
        0
    ].common_weaknesses[0]
    assert (weakness.participants, weakness.attempts, len(weakness.examples)) == (2, 2, 2)
    assert weakness.examples[0].quote == "Hola"


def test_empty_active_and_pending_calls_do_not_become_scores_or_weaknesses() -> None:
    member = TeamMember(uuid4(), "Ana")
    assert team_series(()) == ()
    item = attempt()
    entries = (
        TeamAttempt(member, replace(item, result=None)),
        TeamAttempt(member, replace(item, status=SimulationStatus.RUNNING)),
        TeamAttempt(member, replace(item, needs_coach_resolution=True)),
    )
    assert team_series(entries) == () and peer_comparisons(entries) == ()
    assert sum(row.sampled_attempts for row in scenario_analytics(entries)) == 3
    assert all(row.series == () for row in scenario_analytics(entries))
