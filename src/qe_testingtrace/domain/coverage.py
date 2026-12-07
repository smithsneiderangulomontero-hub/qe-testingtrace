"""Cobertura basada en riesgo, calculada sobre el JSON persistido de una ejecución.

Opera sobre diccionarios (la forma almacenada en ``runs.json``) y es tolerante con
registros antiguos que no tienen ``feature`` ni ``kind``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

RISK_ORDER = ("ALTO", "MEDIO", "BAJO")
KIND_ORDER = ("happypath", "unhappypath")


@dataclass(slots=True)
class Bucket:
    total: int = 0
    passed: int = 0

    @property
    def failed(self) -> int:
        return self.total - self.passed

    @property
    def pct(self) -> float:
        return round(self.passed / self.total * 100, 1) if self.total else 0.0

    def add(self, passed: bool) -> None:
        self.total += 1
        self.passed += int(passed)


@dataclass(slots=True)
class Coverage:
    total: int = 0
    passed: int = 0
    risk_weighted_pct: float = 0.0
    by_risk: dict[str, Bucket] = field(default_factory=dict)
    by_kind: dict[str, Bucket] = field(default_factory=dict)
    by_feature: dict[str, Bucket] = field(default_factory=dict)
    discovered_features: tuple[str, ...] = ()
    covered_features: tuple[str, ...] = ()
    verified_features: tuple[str, ...] = ()
    gaps: tuple[str, ...] = ()
    open_risks: tuple[dict[str, Any], ...] = ()

    @property
    def failed(self) -> int:
        return self.total - self.passed

    @property
    def feature_coverage_pct(self) -> float:
        if not self.discovered_features:
            return 0.0
        return round(len(self.covered_features) / len(self.discovered_features) * 100, 1)


def _is_passed(item: Mapping[str, Any]) -> bool:
    return str(item.get("status", "")).upper() == "PASSED"


def _score(item: Mapping[str, Any]) -> int:
    try:
        return max(0, int(item.get("risk_score", 50)))
    except (TypeError, ValueError):
        return 50


def compute_coverage(
    results: Sequence[Mapping[str, Any]], discovered: Sequence[str] | None = None
) -> Coverage:
    """Resume cuántos casos, riesgo y capacidades del sitio quedaron cubiertos.

    ``risk_weighted_pct`` pondera cada caso por su puntuación de riesgo: un fallo en
    un caso ALTO resta mucho más que uno BAJO.
    """
    cov = Coverage(
        by_risk={k: Bucket() for k in RISK_ORDER},
        by_kind={k: Bucket() for k in KIND_ORDER},
    )
    weight_total = weight_passed = 0
    feature_results: dict[str, list[bool]] = {}
    open_risks: list[dict[str, Any]] = []

    for item in results:
        passed = _is_passed(item)
        score = _score(item)
        cov.total += 1
        cov.passed += int(passed)
        weight_total += score
        weight_passed += score if passed else 0

        level = str(item.get("risk_level", "MEDIO")).upper()
        cov.by_risk.setdefault(level, Bucket()).add(passed)
        kind = str(item.get("kind") or "happypath")
        cov.by_kind.setdefault(kind, Bucket()).add(passed)
        feature = str(item.get("feature") or "login")
        cov.by_feature.setdefault(feature, Bucket()).add(passed)
        feature_results.setdefault(feature, []).append(passed)

        if not passed:
            open_risks.append(
                {
                    "case_key": str(item.get("case_key") or f"C{item.get('case_id', '')}"),
                    "title": str(item.get("title", "")),
                    "risk_level": level,
                    "risk_score": score,
                    "feature": feature,
                }
            )

    cov.risk_weighted_pct = round(weight_passed / weight_total * 100, 1) if weight_total else 0.0
    known = tuple(discovered) if discovered else tuple(feature_results)
    cov.discovered_features = known
    cov.covered_features = tuple(f for f in known if f in feature_results)
    cov.verified_features = tuple(
        f for f in known if feature_results.get(f) and all(feature_results[f])
    )
    cov.gaps = tuple(f for f in known if f not in feature_results)
    cov.open_risks = tuple(sorted(open_risks, key=lambda r: r["risk_score"], reverse=True))
    return cov
