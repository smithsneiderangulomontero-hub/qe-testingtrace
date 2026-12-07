"""Cálculo de riesgo (Risk-Based Testing) en escala 1-100."""

from __future__ import annotations

from collections.abc import Iterable

from qe_testingtrace.domain.models import RiskLevel, Scenario

HIGH_THRESHOLD = 75
MEDIUM_THRESHOLD = 50
MAX_LEARNED_BOOST = 20
BOOST_PER_FAILURE = 5


def learned_boost(consecutive_failures: int) -> int:
    """Incremento de riesgo por fallos consecutivos aprendidos de corridas previas."""
    return min(MAX_LEARNED_BOOST, max(0, consecutive_failures) * BOOST_PER_FAILURE)


def level_for(score: int) -> RiskLevel:
    if score >= HIGH_THRESHOLD:
        return RiskLevel.HIGH
    if score >= MEDIUM_THRESHOLD:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def compute_risk(scenario: Scenario, learned: int = 0) -> tuple[RiskLevel, int]:
    """Devuelve (nivel, puntuación) combinando riesgo base, prioridad, contexto e historial."""
    score = scenario.base_risk
    if scenario.priority_id == 1:
        score += 10
    elif scenario.priority_id == 3:
        score -= 5

    context = " ".join((*scenario.labels, scenario.title)).lower()
    if "login" in context or "locked" in context:
        score += 5

    score = min(100, max(1, score + learned))
    return level_for(score), score


def prioritize(
    scenarios: Iterable[Scenario],
    failure_streaks: dict[str, int] | None = None,
) -> list[tuple[Scenario, RiskLevel, int]]:
    """Ordena escenarios de mayor a menor riesgo (orden estable ante empates)."""
    streaks = failure_streaks or {}
    scored = []
    for scenario in scenarios:
        level, score = compute_risk(
            scenario, learned_boost(streaks.get(scenario.case_key.lower(), 0))
        )
        scored.append((scenario, level, score))
    scored.sort(key=lambda entry: entry[2], reverse=True)
    return scored
