"""TestSmeil: consola web local de gestión y trazabilidad de pruebas (estilo TestRail).

Páginas renderizadas en servidor: Overview, Test Cases (+ detalle), Test Runs (+ detalle).
Todo dato proveniente del historial se escapa con ``html.escape``; no hay scripts en línea.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, unquote

from qe_testingtrace import APP_NAME, __version__
from qe_testingtrace.domain.coverage import compute_coverage
from qe_testingtrace.domain.matrix import IMPACT_LABELS, LIKELIHOOD_LABELS
from qe_testingtrace.domain.models import Scenario
from qe_testingtrace.reporting.charts import (
    COLOR_FAILED,
    COLOR_PASSED,
    COLOR_UNTESTED,
    COLOR_WARN,
    Slice,
    donut,
    progress_bar,
    trend_bars,
)
from qe_testingtrace.reporting.components import (
    coverage_inputs,
    kind_chip,
    render_coverage,
    render_signals,
    render_steps,
    render_trace_hint,
)
from qe_testingtrace.reporting.data import (
    CaseView,
    build_cases,
    case_key,
    find_run,
    format_timestamp,
    run_stats,
    short_title,
    status_of,
)
from qe_testingtrace.reporting.riskmatrix import (
    MatrixItem,
    items_from_results,
    render_risk_matrix,
    zone_chip,
)
from qe_testingtrace.storage.events import summarize

Runs = Sequence[Mapping[str, Any]]
_RISK_COLORS = {"ALTO": COLOR_FAILED, "MEDIO": COLOR_WARN, "BAJO": COLOR_UNTESTED}
_NAV = (
    ("overview", "/", "Overview"),
    ("cases", "/cases", "Test Cases"),
    ("runs", "/runs", "Test Runs"),
    ("logs", "/logs", "Logs"),
)


@dataclass(frozen=True, slots=True)
class Page:
    status: int
    body: str


def _e(value: object) -> str:
    return html.escape(str(value))


def _href(*parts: str) -> str:
    return "/" + "/".join(quote(p, safe="") for p in parts)


def _status_badge(status: str) -> str:
    cls = {"PASSED": "badge-pass", "FAILED": "badge-fail"}.get(status, "badge-untested")
    return f'<span class="badge {cls}">{_e(status)}</span>'


def _risk_tag(level: str, score: object) -> str:
    cls = {"ALTO": "risk-high", "BAJO": "risk-low"}.get(level, "risk-med")
    return f'<span class="risk-tag {cls}">{_e(level)} ({_e(score)})</span>'


def _layout(title: str, active: str, body: str, runs: Runs, case_count: int) -> str:
    latest = runs[-1] if runs else {}
    target = _e(latest.get("target_url", "")) if latest else ""
    counts = {"cases": case_count, "runs": len(runs)}
    nav = "".join(
        f'<a class="nav-item{" active" if key == active else ""}" href="{path}">'
        f"<span>{label}</span>"
        f"{f'<span class=nav-count>{counts[key]}</span>' if key in counts else ''}</a>"
        for key, path, label in _NAV
    )
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_e(title)} · {APP_NAME}</title>"
        '<link rel="stylesheet" href="/static/testsmeil.css"></head><body>'
        '<div class="layout"><aside class="sidebar"><div>'
        f'<div class="brand">{APP_NAME}</div>'
        '<div class="brand-sub">QA local · riesgo · trazabilidad</div>'
        f'<nav class="nav">{nav}</nav></div>'
        f'<div class="side-foot">v{_e(__version__)}'
        f"{f'<br>Objetivo: <code>{target}</code>' if target else ''}"
        '<br><span class="live">● auto-actualización</span></div></aside>'
        f'<main class="content">{body}</main></div>'
        '<script src="/static/testsmeil.js" defer></script></body></html>'
    )


def _header(title: str, subtitle: str = "", crumbs: str = "") -> str:
    return (
        f'<header class="page-head">{crumbs}<h1>{title}</h1>'
        f"{f'<p class=sub>{subtitle}</p>' if subtitle else ''}</header>"
    )


def _kpi(label: str, value: object, sub: str = "", cls: str = "") -> str:
    return (
        f'<div class="card kpi"><div class="kpi-label">{_e(label)}</div>'
        f'<div class="kpi-val {cls}">{_e(value)}</div>'
        f'<div class="kpi-sub">{_e(sub)}</div></div>'
    )


def _empty(message: str) -> str:
    return f'<div class="card empty">{message}</div>'


# ---------------------------------------------------------------- Overview


def _run_row(run: Mapping[str, Any]) -> str:
    st = run_stats(run)
    run_id = str(run.get("run_id", ""))
    return (
        "<tr>"
        f'<td><a href="{_href("runs", run_id)}">{_e(run.get("name", "Run"))}</a>'
        f'<div class="muted mono">{_e(run_id)}</div></td>'
        f"<td>{_e(format_timestamp(str(run.get('timestamp', ''))))}</td>"
        f'<td class="mono">{_e(run.get("total_elapsed", ""))}</td>'
        f'<td class="num">{st.total}</td>'
        f'<td class="num cov-txt-ok">{st.passed}</td>'
        f'<td class="num {"cov-txt-bad" if st.failed else ""}">{st.failed}</td>'
        f'<td class="bar-cell">{progress_bar(st.passed, st.failed)}</td>'
        "</tr>"
    )


def _runs_table(runs: Runs) -> str:
    head = (
        "<thead><tr><th>Test Run</th><th>Fecha</th><th>Duración</th><th>Casos</th>"
        "<th>Pass</th><th>Fail</th><th>Progreso</th></tr></thead>"
    )
    return f'<table class="table">{head}<tbody>{"".join(_run_row(r) for r in runs)}</tbody></table>'


def _overview(runs: Runs, cases: list[CaseView]) -> str:
    if not cases and not runs:
        return _header("Overview") + _empty(
            "Aún no hay casos ni ejecuciones. Ejecuta <code>qe-testingtrace run</code>."
        )

    latest = runs[-1] if runs else None
    st = run_stats(latest) if latest else None
    cov = None
    if latest:
        items, discovered = coverage_inputs(latest)
        cov = compute_coverage(items, discovered)

    n_pass = sum(1 for c in cases if c.status == "PASSED")
    n_fail = sum(1 for c in cases if c.status == "FAILED")
    n_untested = len(cases) - n_pass - n_fail
    happy = sum(1 for c in cases if c.kind == "happypath")

    kpis = "".join(
        (
            _kpi("Test Cases", len(cases), f"{happy} happy · {len(cases) - happy} unhappy"),
            _kpi("Test Runs", len(runs), "ejecuciones registradas"),
            _kpi(
                "Último run",
                f"{st.pass_pct:.0f}%" if st else "—",
                f"{st.passed}/{st.total} aprobados" if st else "sin ejecuciones",
                "cov-txt-ok" if st and not st.failed else "cov-txt-bad" if st else "",
            ),
            _kpi(
                "Cobertura por riesgo",
                f"{cov.risk_weighted_pct:.0f}%" if cov else "—",
                f"{len(cov.covered_features)}/{len(cov.discovered_features)} capacidades"
                if cov
                else "",
            ),
            _kpi(
                "Riesgos abiertos",
                len(cov.open_risks) if cov else 0,
                "casos fallidos del último run",
                "cov-txt-bad" if cov and cov.open_risks else "cov-txt-ok",
            ),
        )
    )

    kinds = [
        Slice("happypath", happy, COLOR_PASSED),
        Slice("unhappypath", len(cases) - happy, COLOR_WARN),
    ]
    risks = [
        Slice(level, sum(1 for c in cases if c.risk_level == level), _RISK_COLORS[level])
        for level in ("ALTO", "MEDIO", "BAJO")
    ]
    donuts = [
        donut(
            [
                Slice("Passed", n_pass, COLOR_PASSED),
                Slice("Failed", n_fail, COLOR_FAILED),
                Slice("Untested", n_untested, COLOR_UNTESTED),
            ],
            "Estado actual de los casos",
        )
    ]
    if st:
        donuts.insert(
            0,
            donut(
                [
                    Slice("Passed", st.passed, COLOR_PASSED),
                    Slice("Failed", st.failed, COLOR_FAILED),
                ],
                "Último Test Run",
                center=f"{st.pass_pct:.0f}%",
            ),
        )
    donuts += [donut(kinds, "Casos por tipo"), donut(risks, "Casos por riesgo")]

    recent = list(reversed(runs[-5:]))
    recent_html = (
        f'<section><h2>Test Runs recientes</h2><div class="card flush">{_runs_table(recent)}</div>'
        f'<p class="more"><a href="/runs">Ver todos los runs →</a></p></section>'
        if recent
        else ""
    )
    trend_points = [
        (
            f"{r.get('name', '')} · {format_timestamp(str(r.get('timestamp', '')))}",
            run_stats(r).pass_pct,
        )
        for r in runs[-12:]
    ]
    open_html = ""
    if cov and cov.open_risks:
        items_html = "".join(
            f'<li><a href="{_href("cases", r["case_key"])}"><strong>{_e(r["case_key"])}</strong></a>'
            f" · {_e(r['title'])} · {_risk_tag(r['risk_level'], r['risk_score'])}</li>"
            for r in cov.open_risks
        )
        open_html = f'<section><h2>Riesgos abiertos</h2><div class="card"><ul class="plain">{items_html}</ul></div></section>'

    return (
        _header("Overview", "Resumen de casos, ejecuciones y riesgo")
        + f'<div class="kpi-row">{kpis}</div>'
        + render_risk_matrix(
            [MatrixItem(c.key, c.title, c.impact, c.likelihood, c.status) for c in cases],
            link=True,
        )
        + f'<div class="donut-row">{"".join(donuts)}</div>'
        + trend_bars(trend_points, "Tendencia de éxito (últimos runs)")
        + recent_html
        + open_html
    )


# ---------------------------------------------------------------- Cases


def _options(values: Sequence[str]) -> str:
    return "".join(f'<option value="{_e(v)}">{_e(v)}</option>' for v in values)


def _cases_page(cases: list[CaseView]) -> str:
    if not cases:
        return _header("Test Cases") + _empty(
            "No hay casos. Ejecuta <code>qe-testingtrace run</code>."
        )
    features = sorted({c.feature for c in cases})
    rows = []
    for c in cases:
        blob = f"{c.key} {c.title} {c.feature} {c.kind} {c.risk_level} {' '.join(c.labels)}".lower()
        rows.append(
            f'<tr data-row data-feature="{_e(c.feature)}" data-kind="{_e(c.kind)}" '
            f'data-risk="{_e(c.risk_level)}" data-status="{_e(c.status)}" data-zone="{c.zone.value}" '
            f'data-search="{_e(blob)}">'
            f'<td class="mono"><a href="{_href("cases", c.key)}">{_e(c.key)}</a></td>'
            f'<td><a href="{_href("cases", c.key)}">{_e(short_title(c.key, c.title))}</a></td>'
            f"<td>{_e(c.feature)}</td><td>{kind_chip(c.kind)}</td>"
            f"<td>{_risk_tag(c.risk_level, c.risk_score)}</td>"
            f"<td>{zone_chip(c.zone)}</td>"
            f"<td>{_status_badge(c.status)}</td></tr>"
        )
    filters = (
        '<div class="toolbar">'
        '<input id="f-search" type="search" placeholder="Buscar por ID, título, etiqueta…">'
        f'<select id="f-feature"><option value="">Capacidad: todas</option>{_options(features)}</select>'
        f'<select id="f-kind"><option value="">Tipo: todos</option>{_options(["happypath", "unhappypath"])}</select>'
        f'<select id="f-risk"><option value="">Riesgo: todos</option>{_options(["ALTO", "MEDIO", "BAJO"])}</select>'
        f'<select id="f-zone"><option value="">Zona: todas</option>{_options(["critica", "vigilar", "bajo"])}</select>'
        f'<select id="f-status"><option value="">Estado: todos</option>{_options(["PASSED", "FAILED", "UNTESTED"])}</select>'
        f'<span class="muted" id="f-count">{len(cases)} casos</span></div>'
    )
    head = "<thead><tr><th>ID</th><th>Título</th><th>Capacidad</th><th>Tipo</th><th>Riesgo</th><th>Zona</th><th>Estado</th></tr></thead>"
    return (
        _header("Test Cases", f"{len(cases)} casos · ordenados por riesgo")
        + filters
        + f'<div class="card flush"><table class="table" data-filterable>{head}<tbody>{"".join(rows)}</tbody></table></div>'
    )


def _evidence(last: Mapping[str, Any]) -> str:
    shot = last.get("screenshot")
    if not shot:
        return ""
    parts = str(shot).replace("\\", "/").split("/")
    url = "/evidence/" + "/".join(quote(p, safe="") for p in parts)
    failed = str(last.get("status", "")).upper() == "FAILED"
    label = "Evidencia de fallo" if failed else "Evidencia (incluye URL de prueba)"
    return (
        f'<div class="evidence"><div class="muted">{label}</div>'
        f'<a href="{url}" target="_blank" rel="noopener noreferrer">'
        f'<img src="{url}" alt="Captura del caso" loading="lazy"></a></div>'
    )


def _case_detail(c: CaseView) -> str:
    crumbs = '<div class="crumbs"><a href="/cases">Test Cases</a> / </div>'
    meta = (
        f"{_status_badge(c.status)} {kind_chip(c.kind)} {_risk_tag(c.risk_level, c.risk_score)} "
        f"{zone_chip(c.zone)} "
        f'<span class="chip">Impacto {IMPACT_LABELS[c.impact]} · Prob. {LIKELIHOOD_LABELS[c.likelihood]}</span>'
        f'<span class="chip">{_e(c.feature)}</span>'
        + "".join(
            f'<span class="chip">{_e(lbl)}</span>'
            for lbl in c.labels
            if lbl not in (c.kind, c.feature)
        )
    )
    last = c.last
    if last is not None:
        result = (
            f'<section class="card"><h2>Último resultado</h2>'
            f'<p class="mono detail">{_e(last.get("detail", ""))}</p>'
            f'<p class="muted">Run <a href="{_href("runs", c.last_run_id)}">{_e(c.last_run_id)}</a> · '
            f"{_e(format_timestamp(str(last.get('executed_at', ''))))} · {_e(last.get('elapsed', ''))}</p>"
            f"{render_steps(last.get('steps'))}{render_signals(last.get('signals'))}"
            f"{render_trace_hint(last.get('trace'))}{_evidence(last)}"
            "</section>"
        )
    else:
        result = '<section class="card"><h2>Último resultado</h2><p class="muted">Este caso aún no se ha ejecutado (UNTESTED).</p></section>'

    hist_rows = "".join(
        "<tr>"
        f'<td><a href="{_href("runs", h["run_id"])}">{_e(h["run_id"])}</a></td>'
        f"<td>{_e(format_timestamp(h['timestamp']))}</td>"
        f"<td>{_status_badge(h['status'])}</td><td class='mono'>{_e(h['elapsed'])}</td>"
        f"<td class='detail-cell'>{_e(h['detail'])}</td></tr>"
        for h in c.history
    )
    history = (
        '<section><h2>Historial de ejecuciones</h2><div class="card flush"><table class="table">'
        "<thead><tr><th>Run</th><th>Fecha</th><th>Estado</th><th>Duración</th><th>Detalle</th></tr></thead>"
        f"<tbody>{hist_rows}</tbody></table></div></section>"
        if c.history
        else ""
    )
    return (
        _header(
            f"{_e(c.key)} <span class='h-sub'>{_e(short_title(c.key, c.title))}</span>",
            crumbs=crumbs,
        )
        + f'<div class="meta-row">{meta}</div>'
        + f'<section class="card"><h2>Escenario BDD (Gherkin)</h2><pre class="gherkin-box">{_e(c.gherkin)}</pre></section>'
        + result
        + history
    )


# ---------------------------------------------------------------- Runs


def _runs_page(runs: Runs) -> str:
    if not runs:
        return _header("Test Runs") + _empty(
            "No hay ejecuciones. Ejecuta <code>qe-testingtrace run</code>."
        )
    total = sum(run_stats(r).total for r in runs)
    passed = sum(run_stats(r).passed for r in runs)
    return (
        _header(
            "Test Runs", f"{len(runs)} ejecuciones · {passed}/{total} resultados aprobados en total"
        )
        + f'<div class="card flush">{_runs_table(list(reversed(runs)))}</div>'
    )


def _result_row(item: Mapping[str, Any]) -> str:
    key = case_key(item)
    status = status_of(item)
    body = (
        f'<p class="mono detail">{_e(item.get("detail", ""))}</p>'
        f"{render_steps(item.get('steps'))}{render_signals(item.get('signals'))}"
        f"{render_trace_hint(item.get('trace'))}{_evidence(item)}"
    )
    return (
        "<tr>"
        f'<td class="mono"><a href="{_href("cases", key)}">{_e(key)}</a></td>'
        f"<td>{_e(short_title(key, str(item.get('title', ''))))}"
        f'<details class="bdd-accordion"><summary>Detalle y traza</summary>{body}</details></td>'
        f"<td>{_e(item.get('feature', '—'))}</td><td>{kind_chip(item.get('kind'))}</td>"
        f"<td>{_risk_tag(str(item.get('risk_level', 'MEDIO')).upper(), item.get('risk_score', 50))}</td>"
        f"<td>{_status_badge(status)}</td><td class='mono'>{_e(item.get('elapsed', ''))}</td></tr>"
    )


def _run_detail(run: Mapping[str, Any]) -> str:
    st = run_stats(run)
    items, discovered = coverage_inputs(run)
    skipped_raw = run.get("skipped", [])
    skipped = [str(s) for s in skipped_raw] if isinstance(skipped_raw, list) else []
    crumbs = '<div class="crumbs"><a href="/runs">Test Runs</a> / </div>'
    sub = (
        f"{_e(format_timestamp(str(run.get('timestamp', ''))))} · duración "
        f"{_e(run.get('total_elapsed', ''))} · <code>{_e(run.get('target_url', ''))}</code>"
    )
    head = "<thead><tr><th>ID</th><th>Título</th><th>Capacidad</th><th>Tipo</th><th>Riesgo</th><th>Estado</th><th>Tiempo</th></tr></thead>"
    rows = "".join(_result_row(i) for i in items)
    return (
        _header(f"{_e(run.get('name', 'Run'))}", sub, crumbs)
        + '<div class="run-top">'
        + donut(
            [Slice("Passed", st.passed, COLOR_PASSED), Slice("Failed", st.failed, COLOR_FAILED)],
            "Resultados",
            center=f"{st.pass_pct:.0f}%",
        )
        + f'<div class="card run-progress"><h3>Progreso</h3>{progress_bar(st.passed, st.failed)}'
        f'<p class="muted mono">{_e(run.get("run_id", ""))}</p></div></div>'
        + render_risk_matrix(items_from_results(items) or [], link=True)
        + render_coverage(compute_coverage(items, discovered), skipped=skipped)
        + f'<section><h2>Resultados</h2><div class="card flush"><table class="table">{head}<tbody>{rows}</tbody></table></div></section>'
    )


# ---------------------------------------------------------------- Logs

_LEVEL_CLASS = {"error": "badge-fail", "warn": "badge-warn", "info": "badge-untested"}


def _logs_page(
    events: Sequence[Mapping[str, Any]], runs: Runs, run_id: str, only_issues: bool
) -> str:
    shown = [e for e in events if not only_issues or e.get("level") in ("warn", "error")]
    run_links = "".join(
        f'<a class="chip{" chip-on" if str(r.get("run_id")) == run_id else ""}" '
        f'href="/logs?run={quote(str(r.get("run_id", "")), safe="")}">{_e(r.get("run_id", ""))}</a>'
        for r in reversed(runs[-6:])
    )
    toggle = (
        f'<a class="chip{" chip-on" if not only_issues else ""}" href="/logs?run={quote(run_id, safe="")}">Todos</a>'
        f'<a class="chip{" chip-on" if only_issues else ""}" '
        f'href="/logs?run={quote(run_id, safe="")}&level=warn">Solo avisos y errores</a>'
    )
    rows = []
    for e in shown:
        level = str(e.get("level", "info"))
        ts = str(e.get("ts", ""))
        time_part = ts[11:23] if len(ts) >= 23 else ts
        rows.append(
            "<tr>"
            f'<td class="mono">{_e(time_part)}</td>'
            f'<td><span class="badge {_LEVEL_CLASS.get(level, "badge-untested")}">{_e(level)}</span></td>'
            f'<td class="mono">{_e(e.get("event", ""))}</td>'
            f'<td class="mono">{_e(e.get("case_key", ""))}</td>'
            f'<td class="detail-cell">{_e(summarize(dict(e)))}</td></tr>'
        )
    head = "<thead><tr><th>Hora</th><th>Nivel</th><th>Evento</th><th>Caso</th><th>Detalle</th></tr></thead>"
    table = (
        f'<div class="card flush"><table class="table">{head}<tbody>{"".join(rows)}</tbody></table></div>'
        if rows
        else _empty("No hay eventos para este filtro.")
    )
    return (
        _header(
            "Logs",
            f"{len(shown)} eventos · fuente: <code>artifacts/events.jsonl</code> (JSON Lines)",
        )
        + f'<div class="meta-row">{run_links}</div><div class="meta-row">{toggle}</div>'
        + table
    )


# ---------------------------------------------------------------- Router


def _not_found(runs: Runs, case_count: int) -> Page:
    body = _header("No encontrado") + _empty(
        'El recurso no existe. <a href="/">Volver al Overview</a>'
    )
    return Page(404, _layout("No encontrado", "", body, runs, case_count))


def render_route(
    path: str,
    runs: Runs,
    definitions: Sequence[Scenario] = (),
    *,
    events: Callable[[str | None], Sequence[Mapping[str, Any]]] | None = None,
    query: Mapping[str, str] | None = None,
) -> Page | None:
    """Devuelve la página para ``path`` o ``None`` si no es una ruta del visor."""
    clean = "/" + path.strip("/")
    segments = [s for s in clean.split("/") if s]
    cases = build_cases(runs, definitions)

    if clean in ("/", "/index.html"):
        return Page(200, _layout("Overview", "overview", _overview(runs, cases), runs, len(cases)))
    if segments and segments[0] not in ("cases", "runs", "logs"):
        return None

    if segments == ["logs"]:
        q = query or {}
        wanted_run = q.get("run") or (str(runs[-1].get("run_id", "")) if runs else "")
        loaded = events(wanted_run or None) if events is not None else []
        body = _logs_page(loaded, runs, wanted_run, q.get("level") == "warn")
        return Page(200, _layout("Logs", "logs", body, runs, len(cases)))

    if segments == ["cases"]:
        return Page(200, _layout("Test Cases", "cases", _cases_page(cases), runs, len(cases)))
    if segments == ["runs"]:
        return Page(200, _layout("Test Runs", "runs", _runs_page(runs), runs, len(cases)))
    if len(segments) == 2 and segments[0] == "cases":
        wanted = unquote(segments[1])
        case = next((c for c in cases if c.key == wanted), None)
        if case is None:
            return _not_found(runs, len(cases))
        return Page(200, _layout(case.key, "cases", _case_detail(case), runs, len(cases)))
    if len(segments) == 2 and segments[0] == "runs":
        run = find_run(runs, unquote(segments[1]))
        if run is None:
            return _not_found(runs, len(cases))
        return Page(
            200, _layout(str(run.get("name", "Run")), "runs", _run_detail(run), runs, len(cases))
        )
    return _not_found(runs, len(cases))
