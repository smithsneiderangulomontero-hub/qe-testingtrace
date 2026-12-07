"""Piezas HTML compartidas por el informe ejecutivo y la consola web.

Todo valor dinámico se escapa con ``html.escape``. El CSS usa colores propios para
no depender de las variables de cada plantilla.
"""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence
from typing import Any

from qe_testingtrace.domain.coverage import Bucket, Coverage

COVERAGE_CSS = """
    .cov { margin: 18px 0; }
    .cov h2, .cov h3 { margin: 0 0 8px; }
    .cov h3 { font-size: 0.95rem; color: #cbd5e1; margin-top: 16px; }
    .cov-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; }
    .cov-kpi { background: rgba(148,163,184,0.08); border: 1px solid #334155; border-radius: 8px; padding: 10px 12px; }
    .cov-kpi-label { font-size: 0.74rem; color: #94a3b8; text-transform: uppercase; letter-spacing: .04em; }
    .cov-kpi-val { font-size: 1.5rem; font-weight: 700; margin-top: 2px; }
    .cov-kpi-sub { font-size: 0.76rem; color: #94a3b8; }
    .cov-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 16px; }
    .cov-grid > div { min-width: 0; overflow-x: auto; }
    .cov-table { width: 100%; border-collapse: collapse; font-size: 0.84rem; }
    .cov-table th, .cov-table td { padding: 6px 8px; border-bottom: 1px solid #334155; text-align: left; vertical-align: middle; }
    .cov-table th { color: #94a3b8; font-weight: 600; font-size: 0.74rem; text-transform: uppercase; }
    .cov-bar { height: 8px; min-width: 90px; background: #334155; border-radius: 4px; overflow: hidden; }
    .cov-bar > span { display: block; height: 100%; }
    .cov-ok { background: #22c55e; } .cov-mid { background: #f59e0b; } .cov-bad { background: #ef4444; }
    .cov-txt-ok { color: #22c55e; } .cov-txt-bad { color: #ef4444; } .cov-txt-warn { color: #f59e0b; }
    .cov-note { font-size: 0.8rem; color: #94a3b8; margin: 8px 0 0; }
    .cov-open li { margin: 3px 0; font-size: 0.84rem; }
    .kind-chip { display: inline-block; padding: 1px 7px; border-radius: 5px; font-size: 0.72rem; font-weight: 700; }
    .kind-happypath { background: rgba(34,197,94,.15); color: #22c55e; }
    .kind-unhappypath { background: rgba(245,158,11,.15); color: #f59e0b; }
    .steps { list-style: none; margin: 8px 0 2px; padding: 0; font-size: 0.8rem; }
    .steps li { display: flex; gap: 8px; align-items: baseline; padding: 3px 0; border-bottom: 1px dashed #334155; }
    .steps .st { font-weight: 700; min-width: 16px; }
    .steps .st-PASSED { color: #22c55e; } .steps .st-FAILED { color: #ef4444; }
    .steps .ms { margin-left: auto; color: #94a3b8; font-family: ui-monospace, monospace; }
    .signals { margin: 8px 0 2px; font-size: 0.8rem; }
    .signals summary { cursor: pointer; color: #f59e0b; font-weight: 600; }
    .signals li { margin: 3px 0; word-break: break-all; color: #cbd5e1; }
    .trace-hint { margin: 6px 0 2px; font-size: 0.78rem; color: #94a3b8; }
    .trace-hint code { user-select: all; }
"""


def _pct_class(pct: float) -> str:
    if pct >= 90:
        return "cov-ok"
    if pct >= 60:
        return "cov-mid"
    return "cov-bad"


def _txt_class(pct: float) -> str:
    return {"cov-ok": "cov-txt-ok", "cov-mid": "cov-txt-warn", "cov-bad": "cov-txt-bad"}[
        _pct_class(pct)
    ]


def _bar(pct: float) -> str:
    return (
        f'<div class="cov-bar"><span class="{_pct_class(pct)}" '
        f'style="width:{max(0.0, min(100.0, pct)):.1f}%"></span></div>'
    )


def _kpi(label: str, value: str, sub: str, pct: float | None = None) -> str:
    cls = f" {_txt_class(pct)}" if pct is not None else ""
    return (
        '<div class="cov-kpi">'
        f'<div class="cov-kpi-label">{html.escape(label)}</div>'
        f'<div class="cov-kpi-val{cls}">{html.escape(value)}</div>'
        f'<div class="cov-kpi-sub">{html.escape(sub)}</div>'
        "</div>"
    )


def _bucket_rows(buckets: Mapping[str, Bucket], *, skip_empty: bool = False) -> str:
    rows = []
    for name, b in buckets.items():
        if skip_empty and b.total == 0:
            continue
        rows.append(
            "<tr>"
            f"<td>{html.escape(name)}</td><td>{b.total}</td>"
            f'<td class="cov-txt-ok">{b.passed}</td>'
            f'<td class="{"cov-txt-bad" if b.failed else ""}">{b.failed}</td>'
            f"<td>{_bar(b.pct)}</td><td>{b.pct:.0f}%</td>"
            "</tr>"
        )
    return "".join(rows)


def _table(first_col: str, body: str) -> str:
    return (
        '<table class="cov-table"><thead><tr>'
        f"<th>{html.escape(first_col)}</th><th>Casos</th><th>Pass</th><th>Fail</th>"
        "<th>Avance</th><th>%</th></tr></thead>"
        f"<tbody>{body}</tbody></table>"
    )


def render_coverage(cov: Coverage, *, skipped: Sequence[str] = ()) -> str:
    """Panel de cobertura basada en riesgo: KPIs, matrices y riesgos abiertos."""
    if cov.total == 0:
        return '<section class="cov"><h2>Cobertura basada en riesgo</h2><p class="cov-note">Sin casos ejecutados.</p></section>'

    happy = cov.by_kind.get("happypath", Bucket())
    unhappy = cov.by_kind.get("unhappypath", Bucket())
    kpis = "".join(
        (
            _kpi(
                "Cobertura ponderada por riesgo",
                f"{cov.risk_weighted_pct:.1f}%",
                "peso = puntuación de riesgo de cada caso",
                cov.risk_weighted_pct,
            ),
            _kpi(
                "Capacidades cubiertas",
                f"{len(cov.covered_features)}/{len(cov.discovered_features)}",
                f"{cov.feature_coverage_pct:.0f}% descubiertas por inspección · "
                f"{len(cov.verified_features)} verificadas sin fallos",
                cov.feature_coverage_pct,
            ),
            _kpi(
                "Happy path",
                f"{happy.passed}/{happy.total}",
                f"{happy.pct:.0f}% aprobados",
                happy.pct if happy.total else None,
            ),
            _kpi(
                "Unhappy path",
                f"{unhappy.passed}/{unhappy.total}",
                f"{unhappy.pct:.0f}% aprobados",
                unhappy.pct if unhappy.total else None,
            ),
        )
    )

    feature_rows = _bucket_rows(cov.by_feature)
    gap_rows = "".join(
        f'<tr><td>{html.escape(f)}</td><td colspan="5" class="cov-txt-bad">Sin casos (brecha)</td></tr>'
        for f in cov.gaps
    )

    if cov.open_risks:
        items = "".join(
            f"<li><strong>{html.escape(str(r['case_key']))}</strong> · "
            f"{html.escape(str(r['title']))} · riesgo {html.escape(str(r['risk_level']))} "
            f"({r['risk_score']}) · {html.escape(str(r['feature']))}</li>"
            for r in cov.open_risks
        )
        open_html = f'<h3>Riesgos abiertos (casos fallidos)</h3><ul class="cov-open">{items}</ul>'
    else:
        open_html = (
            '<p class="cov-note cov-txt-ok">Sin riesgos abiertos: todos los casos aprobaron.</p>'
        )

    skipped_html = ""
    if skipped:
        skipped_html = (
            '<p class="cov-note">Casos omitidos porque la capacidad no se descubrió en el sitio: '
            f"{html.escape(', '.join(skipped))}.</p>"
        )

    return (
        '<section class="cov" aria-label="Cobertura basada en riesgo">'
        "<h2>Cobertura basada en riesgo</h2>"
        f'<div class="cov-kpis">{kpis}</div>'
        '<div class="cov-grid">'
        f"<div><h3>Por nivel de riesgo</h3>{_table('Riesgo', _bucket_rows(cov.by_risk, skip_empty=True))}</div>"
        f"<div><h3>Por capacidad del sitio</h3>{_table('Capacidad', feature_rows + gap_rows)}</div>"
        f"<div><h3>Por tipo de caso</h3>{_table('Tipo', _bucket_rows(cov.by_kind, skip_empty=True))}</div>"
        "</div>"
        f"{open_html}{skipped_html}"
        "</section>"
    )


def kind_chip(kind: object) -> str:
    value = str(kind or "happypath")
    safe = html.escape(value)
    css = value if value in ("happypath", "unhappypath") else "happypath"
    return f'<span class="kind-chip kind-{css}">{safe}</span>'


def render_steps(steps: object) -> str:
    """Traza paso a paso (Gherkin) de un caso, con estado y duración."""
    if not isinstance(steps, list) or not steps:
        return ""
    items = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        status = str(step.get("status", "")).upper()
        mark = "✓" if status == "PASSED" else "✗"
        css = status if status in ("PASSED", "FAILED") else "FAILED"
        items.append(
            f'<li><span class="st st-{css}">{mark}</span>'
            f"<span>{html.escape(str(step.get('name', '')))}</span>"
            f'<span class="ms">{html.escape(str(step.get("elapsed_ms", "")))} ms</span></li>'
        )
    if not items:
        return ""
    return (
        '<details class="bdd-accordion"><summary>Traza de pasos</summary>'
        f'<ol class="steps">{"".join(items)}</ol></details>'
    )


def render_signals(signals: object) -> str:
    """Señales del navegador (errores de consola, HTTP>=400, peticiones fallidas)."""
    if not isinstance(signals, list) or not signals:
        return ""
    items = []
    for sig in signals:
        if not isinstance(sig, dict):
            continue
        kind = html.escape(str(sig.get("type", "señal")))
        extra = " · ".join(
            f"{html.escape(str(k))}={html.escape(str(v))}" for k, v in sig.items() if k != "type"
        )
        items.append(f"<li><strong>{kind}</strong> {extra}</li>")
    if not items:
        return ""
    return (
        f'<details class="signals"><summary>Señales del navegador ({len(items)})</summary>'
        f'<ul class="plain">{"".join(items)}</ul></details>'
    )


def render_trace_hint(trace: object) -> str:
    """Comando para abrir la traza de Playwright (capturas, DOM y red del caso)."""
    if not trace:
        return ""
    rel = f"artifacts/traces/{trace}"
    return (
        '<div class="trace-hint">Traza Playwright: '
        f"<code>playwright show-trace {html.escape(rel)}</code></div>"
    )


def coverage_inputs(record: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    results = record.get("results", [])
    items = [r for r in results if isinstance(r, dict)] if isinstance(results, list) else []
    discovered = record.get("discovered_features", [])
    names = [str(f) for f in discovered] if isinstance(discovered, list) else []
    return items, names
