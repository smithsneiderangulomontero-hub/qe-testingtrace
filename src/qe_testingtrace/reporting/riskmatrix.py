"""Matriz de riesgo 3x3 (Impacto x Probabilidad) y quality gate, como HTML escapado."""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from qe_testingtrace.domain.matrix import (
    IMPACT_LABELS,
    LIKELIHOOD_LABELS,
    ZONE_STRATEGY,
    Zone,
    result_key,
    zone_for,
)

RISK_MATRIX_CSS = """
    .rmx { margin: 18px 0; }
    .rmx-gate { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 0 0 12px;
      padding: 10px 14px; border-radius: 8px; border: 1px solid #334155; font-size: .9rem; }
    .rmx-gate strong { font-size: 1rem; letter-spacing: .03em; }
    .gate-go { background: rgba(34,197,94,.12); border-color: rgba(34,197,94,.45); color: #22c55e; }
    .gate-nogo { background: rgba(239,68,68,.12); border-color: rgba(239,68,68,.5); color: #ef4444; }
    .gate-pending { background: rgba(245,158,11,.12); border-color: rgba(245,158,11,.5); color: #f59e0b; }
    .rmx-grid { display: grid; grid-template-columns: 90px repeat(3, minmax(150px, 1fr)); gap: 6px; }
    .rmx-axis { display: flex; align-items: center; justify-content: center; text-align: center;
      font-size: .74rem; color: #94a3b8; text-transform: uppercase; letter-spacing: .04em; padding: 4px; }
    .rmx-cell { min-height: 92px; border-radius: 8px; padding: 8px; border: 1px solid transparent; }
    .rmx-cell.zone-critica { background: rgba(239,68,68,.16); border-color: rgba(239,68,68,.4); }
    .rmx-cell.zone-vigilar { background: rgba(245,158,11,.13); border-color: rgba(245,158,11,.38); }
    .rmx-cell.zone-bajo { background: rgba(34,197,94,.10); border-color: rgba(34,197,94,.3); }
    .rmx-count { float: right; font-size: .72rem; color: #94a3b8; }
    .rmx-chips { display: flex; flex-wrap: wrap; gap: 4px; clear: both; padding-top: 2px; }
    .rmx-chip { display: inline-block; font-family: ui-monospace, monospace; font-size: .72rem;
      padding: 2px 6px; border-radius: 5px; background: #0b1220; color: #e8eef9; border-left: 3px solid #64748b; }
    a.rmx-chip:hover { text-decoration: none; background: #1a2744; }
    .rmx-chip.st-PASSED { border-left-color: #22c55e; }
    .rmx-chip.st-FAILED { border-left-color: #ef4444; background: rgba(239,68,68,.25); }
    .rmx-chip.st-UNTESTED { border-left-color: #64748b; opacity: .8; }
    .rmx-legend { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 8px;
      margin-top: 12px; font-size: .8rem; color: #94a3b8; }
    .rmx-legend b { color: #e8eef9; }
    .rmx-note { font-size: .78rem; color: #94a3b8; margin: 8px 0 0; }
    .zone-chip { display: inline-block; padding: 2px 8px; border-radius: 5px; font-size: .72rem; font-weight: 700; }
    .zchip-critica { background: rgba(239,68,68,.18); color: #ef4444; }
    .zchip-vigilar { background: rgba(245,158,11,.18); color: #f59e0b; }
    .zchip-bajo { background: rgba(34,197,94,.15); color: #22c55e; }
"""


@dataclass(frozen=True, slots=True)
class MatrixItem:
    key: str
    title: str
    impact: int
    likelihood: int
    status: str  # PASSED | FAILED | UNTESTED

    @property
    def zone(self) -> Zone:
        return zone_for(self.impact, self.likelihood)


def items_from_results(results: Sequence[Mapping[str, Any]]) -> list[MatrixItem] | None:
    """Items a partir de resultados almacenados; ``None`` si el registro no tiene matriz."""
    items = []
    for r in results:
        if not isinstance(r, dict) or not r.get("impact") or not r.get("likelihood"):
            return None
        status = "PASSED" if str(r.get("status", "")).upper() == "PASSED" else "FAILED"
        items.append(
            MatrixItem(
                result_key(r),
                str(r.get("title", "")),
                int(r["impact"]),
                int(r["likelihood"]),
                status,
            )
        )
    return items or None


def gate(items: Sequence[MatrixItem]) -> tuple[str, str]:
    """Quality gate: (go | nogo | pending, mensaje). Se basa solo en la zona crítica."""
    critical = [i for i in items if i.zone is Zone.CRITICAL]
    failed = [i for i in critical if i.status == "FAILED"]
    untested = [i for i in critical if i.status == "UNTESTED"]
    if failed:
        return "nogo", f"{len(failed)} caso(s) fallido(s) en zona crítica: " + ", ".join(
            i.key for i in failed
        )
    if untested:
        return "pending", f"{len(untested)} caso(s) crítico(s) sin ejecutar: " + ", ".join(
            i.key for i in untested
        )
    return "go", f"Sin fallos en zona crítica ({len(critical)} caso(s) crítico(s) verificados)."


def zone_chip(zone: Zone | str) -> str:
    value = zone.value if isinstance(zone, Zone) else str(zone)
    css = value if value in ("critica", "vigilar", "bajo") else "bajo"
    return f'<span class="zone-chip zchip-{css}">{html.escape(value)}</span>'


def render_risk_matrix(
    items: Sequence[MatrixItem], *, link: bool = False, title: str = "Matriz de riesgo"
) -> str:
    if not items:
        return ""
    code, message = gate(items)
    label = {"go": "GO", "nogo": "NO-GO", "pending": "PENDIENTE"}[code]
    banner = (
        f'<div class="rmx-gate gate-{code}"><strong>Quality gate: {label}</strong>'
        f"<span>{html.escape(message)}</span></div>"
    )

    cells = ['<div class="rmx-axis">Impacto ↓ / Probabilidad →</div>']
    cells += [f'<div class="rmx-axis">Prob. {LIKELIHOOD_LABELS[lk]}</div>' for lk in (1, 2, 3)]
    for impact in (3, 2, 1):
        cells.append(f'<div class="rmx-axis">Impacto {IMPACT_LABELS[impact]}</div>')
        for likelihood in (1, 2, 3):
            here = [i for i in items if i.impact == impact and i.likelihood == likelihood]
            zone = zone_for(impact, likelihood)
            chips = "".join(_chip(i, link) for i in sorted(here, key=lambda i: i.key))
            cells.append(
                f'<div class="rmx-cell zone-{zone.value}">'
                f'<span class="rmx-count">{len(here) or ""}</span>'
                f'<div class="rmx-chips">{chips}</div></div>'
            )

    counts = {z: sum(1 for i in items if i.zone is z) for z in Zone}
    legend = "".join(
        f"<div>{zone_chip(z)} <b>{counts[z]}</b> caso(s) · {html.escape(ZONE_STRATEGY[z])}</div>"
        for z in (Zone.CRITICAL, Zone.WATCH, Zone.LOW)
    )
    return (
        '<section class="rmx" aria-label="Matriz de riesgo">'
        f"<h2>{html.escape(title)}</h2>{banner}"
        f'<div class="rmx-grid">{"".join(cells)}</div>'
        f'<div class="rmx-legend">{legend}</div>'
        '<p class="rmx-note">Impacto = prioridad de negocio del caso. Probabilidad = historial reciente '
        "(fallos y racha estable). Borde rojo = fallido, verde = aprobado, gris = sin ejecutar.</p>"
        "</section>"
    )


def _chip(item: MatrixItem, link: bool) -> str:
    key = html.escape(item.key)
    tip = html.escape(f"{item.title} · {item.status}")
    cls = f"rmx-chip st-{item.status}"
    if link:
        return f'<a class="{cls}" title="{tip}" href="/cases/{quote(item.key, safe="")}">{key}</a>'
    return f'<span class="{cls}" title="{tip}">{key}</span>'
