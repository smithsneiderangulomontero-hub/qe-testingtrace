"""Matriz de riesgo 3x3: Impacto x Probabilidad de fallo (puro, sin I/O).

* **Impacto** (1-3): cuánto daña un fallo al negocio; sale de la prioridad del caso.
* **Probabilidad** (1-3): cuán probable es que falle; sale del historial reciente.
* **Zona**: producto de ambos (>=6 crítica, 3-4 vigilar, <=2 bajo).

La puntuación 1-100 de ``risk.py`` sigue decidiendo el orden de ejecución; la matriz es
la vista de gestión y alimenta el quality gate.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any

WINDOW = 10  # resultados recientes que se consideran
FAIL_RATE_HIGH = 0.3
MIN_STABLE_RUNS = 3  # ejecuciones consecutivas OK para considerar la probabilidad baja

IMPACT_LABELS = {3: "Alto", 2: "Medio", 1: "Bajo"}
LIKELIHOOD_LABELS = {1: "Baja", 2: "Media", 3: "Alta"}


class Zone(StrEnum):
    CRITICAL = "critica"
    WATCH = "vigilar"
    LOW = "bajo"


ZONE_STRATEGY = {
    Zone.CRITICAL: "Ejecutar en cada cambio. Un fallo bloquea el release.",
    Zone.WATCH: "Ejecutar en cada release o nightly; revisar su tendencia.",
    Zone.LOW: "Muestreo periódico; candidatos a retirar si llevan mucho tiempo estables.",
}


def result_key(item: Mapping[str, Any]) -> str:
    """Identificador estable de un caso en un resultado almacenado (tolera registros viejos)."""
    key = str(item.get("case_key") or "").strip()
    if key:
        return key
    title = str(item.get("title") or "").strip()
    return title.split()[0] if title else f"C{item.get('case_id', '?')}"


def impact_from_priority(priority_id: int) -> int:
    return {1: 3, 2: 2}.get(priority_id, 1)


def impact_from_risk_level(level: str) -> int:
    return {"ALTO": 3, "MEDIO": 2}.get(level.upper(), 1)


def likelihood_from_history(statuses_newest_first: Sequence[str]) -> int:
    """Probabilidad de fallo a partir de los últimos resultados (el más reciente primero).

    Sin datos no se asume que sea seguro (Media); la confianza sube con evidencia estable.
    """
    window = [s.upper() for s in statuses_newest_first[:WINDOW]]
    if not window:
        return 2
    failures = sum(1 for s in window if s != "PASSED")
    if window[0] != "PASSED" or failures / len(window) >= FAIL_RATE_HIGH:
        return 3
    if failures:
        return 2
    return 1 if len(window) >= MIN_STABLE_RUNS else 2


def zone_for(impact: int, likelihood: int) -> Zone:
    score = impact * likelihood
    if score >= 6:
        return Zone.CRITICAL
    if score >= 3:
        return Zone.WATCH
    return Zone.LOW


def status_history(runs: Sequence[Mapping[str, Any]], limit: int = WINDOW) -> dict[str, list[str]]:
    """Estados por caso, el más reciente primero, a partir de runs.json."""
    history: dict[str, list[str]] = {}
    for run in runs:  # cronológico
        results = run.get("results", [])
        for item in results if isinstance(results, list) else []:
            if isinstance(item, dict):
                status = "PASSED" if str(item.get("status", "")).upper() == "PASSED" else "FAILED"
                history.setdefault(result_key(item), []).insert(0, status)
    return {k: v[:limit] for k, v in history.items()}
