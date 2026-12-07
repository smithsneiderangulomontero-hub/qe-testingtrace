"""Gráficos SVG/HTML sin dependencias: torta (donut), barra de progreso y tendencia.

Solo se usan atributos de presentación en el SVG y estilos de ancho en línea, de modo
que la consola funciona con una CSP estricta (sin scripts en línea).
"""

from __future__ import annotations

import html
from collections.abc import Sequence
from dataclasses import dataclass

COLOR_PASSED = "#22c55e"
COLOR_FAILED = "#ef4444"
COLOR_UNTESTED = "#64748b"
COLOR_WARN = "#f59e0b"
_RING = "#1e293b"


@dataclass(frozen=True, slots=True)
class Slice:
    label: str
    value: int
    color: str


def donut(slices: Sequence[Slice], title: str, *, center: str | None = None) -> str:
    """Gráfico de torta tipo donut con leyenda. ``center`` por defecto es el total."""
    total = sum(max(0, s.value) for s in slices)
    parts = [f'<circle cx="21" cy="21" r="15.9155" fill="none" stroke="{_RING}" stroke-width="6"/>']
    accumulated = 0.0
    if total > 0:
        for s in slices:
            if s.value <= 0:
                continue
            pct = s.value / total * 100
            parts.append(
                f'<circle cx="21" cy="21" r="15.9155" fill="none" stroke="{s.color}" '
                f'stroke-width="6" stroke-dasharray="{pct:.3f} {100 - pct:.3f}" '
                f'stroke-dashoffset="{25 - accumulated:.3f}"/>'
            )
            accumulated += pct
    label = html.escape(center if center is not None else str(total))
    parts.append(
        f'<text x="21" y="21" text-anchor="middle" dominant-baseline="central" '
        f'fill="#f1f5f9" font-size="8" font-weight="700">{label}</text>'
    )

    legend = "".join(
        f'<li><span class="dot" style="background:{s.color}"></span>'
        f"{html.escape(s.label)} <strong>{s.value}</strong>"
        f'<span class="legend-pct">{(s.value / total * 100 if total else 0):.0f}%</span></li>'
        for s in slices
    )
    summary = ", ".join(f"{s.label}: {s.value}" for s in slices)
    return (
        '<div class="card donut-card">'
        f"<h3>{html.escape(title)}</h3>"
        '<div class="donut-wrap">'
        f'<svg class="donut" viewBox="0 0 42 42" role="img" '
        f'aria-label="{html.escape(title)}. {html.escape(summary)}">{"".join(parts)}</svg>'
        f'<ul class="legend">{legend}</ul>'
        "</div></div>"
    )


def progress_bar(passed: int, failed: int, untested: int = 0) -> str:
    """Barra de progreso apilada (pass / fail / sin probar), estilo TestRail."""
    total = passed + failed + untested
    if total <= 0:
        return '<div class="progress"><div class="progress-track"></div></div>'

    def seg(value: int, cls: str, name: str) -> str:
        if value <= 0:
            return ""
        return (
            f'<span class="{cls}" style="width:{value / total * 100:.2f}%" '
            f'title="{html.escape(name)}: {value}"></span>'
        )

    done_pct = passed / total * 100
    return (
        '<div class="progress">'
        f'<div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" '
        f'aria-valuenow="{done_pct:.0f}">'
        f"{seg(passed, 'seg-pass', 'Passed')}{seg(failed, 'seg-fail', 'Failed')}"
        f"{seg(untested, 'seg-untested', 'Untested')}"
        "</div>"
        f'<div class="progress-label">{done_pct:.0f}% passed</div>'
        "</div>"
    )


def trend_bars(points: Sequence[tuple[str, float]], title: str) -> str:
    """Barras con el % de éxito de las últimas ejecuciones (de más antigua a más reciente)."""
    if not points:
        return ""
    width, height, pad = 520, 130, 22
    slot = (width - pad) / len(points)
    bar_w = min(34.0, slot * 0.62)
    bars = []
    for i, (label, pct) in enumerate(points):
        value = max(0.0, min(100.0, pct))
        h = (height - pad - 14) * value / 100
        x = pad + i * slot + (slot - bar_w) / 2
        y = height - pad - h
        color = COLOR_PASSED if value >= 90 else COLOR_WARN if value >= 60 else COLOR_FAILED
        bars.append(
            f"<g><title>{html.escape(label)}: {value:.0f}% passed</title>"
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(h, 1.5):.1f}" '
            f'rx="3" fill="{color}"/>'
            f'<text x="{x + bar_w / 2:.1f}" y="{y - 3:.1f}" text-anchor="middle" '
            f'fill="#cbd5e1" font-size="9">{value:.0f}</text>'
            f'<text x="{x + bar_w / 2:.1f}" y="{height - 6}" text-anchor="middle" '
            f'fill="#94a3b8" font-size="8">{i + 1}</text></g>'
        )
    axis = (
        f'<line x1="{pad}" y1="{height - pad}" x2="{width}" y2="{height - pad}" '
        'stroke="#334155" stroke-width="1"/>'
    )
    return (
        '<div class="card trend-card">'
        f"<h3>{html.escape(title)}</h3>"
        f'<svg class="trend" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{html.escape(title)}">{axis}{"".join(bars)}</svg>'
        "</div>"
    )
