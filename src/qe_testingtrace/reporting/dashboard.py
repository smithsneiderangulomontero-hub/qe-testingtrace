"""Consola web: renderizado HTML del historial de ejecuciones y catálogo de casos.

Todo texto proveniente de runs.json se escapa con ``html.escape`` antes de
insertarse en el HTML (los datos del historial no son de confianza).
"""

from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Any

from qe_testingtrace.domain.models import default_gherkin

EMPTY_CASES_HTML = '<p class="empty">Sin casos registrados.</p>'


def _format_timestamp(raw_ts: str) -> str:
    if not raw_ts:
        return ""
    return raw_ts.replace("T", " ").split(".", 1)[0]


def _resolve_gherkin(item: dict[str, Any], title: str) -> str:
    raw = item.get("bdd_scenario")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return default_gherkin(title)


def _render_labels(labels: object) -> str:
    if not isinstance(labels, list) or not labels:
        return ""
    chips = "".join(
        f'<span class="chip">{html.escape(str(lbl))}</span>' for lbl in labels if str(lbl).strip()
    )
    return f'<div class="chips">{chips}</div>' if chips else ""


def _render_progress_bar(passed: int, failed: int) -> str:
    total = passed + failed
    pct_pass = (passed / total) * 100.0 if total > 0 else 0.0
    pct_fail = (failed / total) * 100.0 if total > 0 else 0.0

    return (
        '<div class="progress-wrap">'
        '<div class="progress-top">'
        f'<span class="progress-pct">{pct_pass:.1f}%</span>'
        f'<span class="progress-counts">{passed} Pass · {failed} Fail</span>'
        "</div>"
        '<div class="progress-track" role="progressbar" '
        f'aria-valuenow="{pct_pass:.1f}" aria-valuemin="0" aria-valuemax="100">'
        f'<div class="progress-fill-pass" style="width: {pct_pass:.2f}%;"></div>'
        f'<div class="progress-fill-fail" style="width: {pct_fail:.2f}%;"></div>'
        "</div>"
        "</div>"
    )


def _render_pie_chart(passed: int, failed: int, label_prefix: str) -> str:
    total = passed + failed
    if total <= 0:
        pct_pass = 0.0
        pct_fail = 0.0
        svg_body = '<circle cx="60" cy="60" r="46" fill="#334155" />'
    else:
        pct_pass = (passed / total) * 100.0
        pct_fail = (failed / total) * 100.0

        if failed == 0:
            svg_body = '<circle cx="60" cy="60" r="46" fill="#22c55e" />'
        elif passed == 0:
            svg_body = '<circle cx="60" cy="60" r="46" fill="#ef4444" />'
        else:
            cx, cy, r = 60.0, 60.0, 46.0
            start_angle = -math.pi / 2.0
            sweep_pass = (passed / total) * 2.0 * math.pi
            end_angle = start_angle + sweep_pass

            x1 = cx + r * math.cos(start_angle)
            y1 = cy + r * math.sin(start_angle)
            x2 = cx + r * math.cos(end_angle)
            y2 = cy + r * math.sin(end_angle)
            large_arc = 1 if sweep_pass > math.pi else 0

            pass_path = (
                f"M {cx:.2f} {cy:.2f} L {x1:.2f} {y1:.2f} "
                f"A {r:.2f} {r:.2f} 0 {large_arc} 1 {x2:.2f} {y2:.2f} Z"
            )
            fail_path = (
                f"M {cx:.2f} {cy:.2f} L {x2:.2f} {y2:.2f} "
                f"A {r:.2f} {r:.2f} 0 {1 - large_arc} 1 {x1:.2f} {y1:.2f} Z"
            )
            svg_body = (
                f'<path d="{pass_path}" fill="#22c55e" /><path d="{fail_path}" fill="#ef4444" />'
            )

    safe_prefix = html.escape(label_prefix)
    return (
        '<div class="coverage-box">'
        f'<svg class="pie-svg" viewBox="0 0 120 120" width="112" height="112" role="img" '
        f'aria-label="Cobertura {safe_prefix}: {pct_pass:.1f}% pass">'
        f"{svg_body}"
        "</svg>"
        '<div class="coverage-stats">'
        f'<div class="coverage-pct">{pct_pass:.1f}% <span>Pass</span></div>'
        f'<div class="coverage-line"><span class="dot-pass"></span>Pass: <strong>{passed}</strong> ({pct_pass:.1f}%)</div>'
        f'<div class="coverage-line"><span class="dot-fail"></span>Fail: <strong>{failed}</strong> ({pct_fail:.1f}%)</div>'
        f'<div class="coverage-sub">Total casos: {total}</div>'
        "</div>"
        "</div>"
    )


def _collect_unique_test_cases(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extrae los casos creados/registrados a lo largo de las ejecuciones."""
    seen_keys: set[str] = set()
    catalog: list[dict[str, Any]] = []

    for run in reversed(runs):
        items = run.get("results", [])
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            raw_title = str(item.get("title", "")).strip()
            key = raw_title.lower() if raw_title else f"id-{item.get('case_id', '')}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            catalog.append(
                {
                    "case_id": item.get("case_id", ""),
                    "title": raw_title or f"Caso {item.get('case_id', '')}",
                    "labels": item.get("labels", []),
                    "risk_level": item.get("risk_level", "MEDIO"),
                    "risk_score": item.get("risk_score", 50),
                    "bdd_scenario": _resolve_gherkin(item, raw_title or "Caso"),
                    "last_status": str(item.get("status", "")).upper(),
                    "last_detail": str(item.get("detail", "")),
                    "run_id": str(run.get("run_id", "")),
                }
            )

    return catalog


def _render_test_cases_panel(catalog: list[dict[str, Any]]) -> str:
    if not catalog:
        return (
            '<div class="panel-header">'
            "<h2>Test Cases</h2>"
            '<p class="panel-sub">Casos creados y definidos en formato BDD / Gherkin</p>'
            "</div>"
            '<div class="empty-box">No hay casos creados todavía. Ejecuta <code>python scripts/inspect_and_run.py</code>.</div>'
        )

    cards: list[str] = []
    for idx, case in enumerate(catalog, start=1):
        case_id = html.escape(str(case.get("case_id", idx)))
        raw_title = str(case.get("title", ""))
        title = html.escape(raw_title)
        risk_level = html.escape(str(case.get("risk_level", "MEDIO")).upper())
        risk_score = html.escape(str(case.get("risk_score", 50)))
        last_status = html.escape(str(case.get("last_status", "")))
        last_detail = html.escape(str(case.get("last_detail", "")))
        gherkin_text = html.escape(_resolve_gherkin(case, raw_title))
        chips_html = _render_labels(case.get("labels"))

        risk_class = (
            "risk-high"
            if risk_level == "ALTO"
            else "risk-low"
            if risk_level == "BAJO"
            else "risk-med"
        )
        status_badge = ""
        if last_status:
            b_class = "badge-pass" if last_status == "PASSED" else "badge-fail"
            status_badge = f'<span class="badge {b_class}">Último: {last_status}</span>'

        search_blob = html.escape(
            f"{case_id} {raw_title} {risk_level} {gherkin_text} {last_detail}".lower()
        )

        cards.append(
            f'<article class="case-card case-item" data-status="{last_status}" data-search="{search_blob}">'
            '<div class="case-header">'
            '<div class="case-title-wrap">'
            f'<span class="case-id">#{idx} · C{case_id}</span>'
            f'<span class="case-title">{title}</span>'
            f'<span class="risk-tag {risk_class}">{risk_level} ({risk_score})</span>'
            f"{status_badge}"
            "</div>"
            "</div>"
            f'<div class="case-detail">{last_detail}</div>'
            f"{chips_html}"
            '<details class="bdd-accordion" open>'
            "<summary>Pasos BDD (Gherkin)</summary>"
            f'<pre class="gherkin-box">{gherkin_text}</pre>'
            "</details>"
            "</article>"
        )

    return (
        '<div class="panel-header">'
        f"<h2>Test Cases ({len(catalog)} creados)</h2>"
        '<p class="panel-sub">Catálogo de casos generados con sus escenarios BDD en formato Gherkin</p>'
        "</div>"
        '<div class="toolbar">'
        '<input type="search" id="caseSearchInput" class="search-input" '
        'placeholder="Buscar caso creado por ID, título, riesgo o Gherkin..." />'
        "</div>"
        f'<div class="cases-list">{"".join(cards)}</div>'
    )


def _render_test_executions_panel(runs: list[dict[str, Any]]) -> str:
    total_runs = len(runs)

    if not runs:
        return (
            '<div class="panel-header">'
            "<h2>Test Execution</h2>"
            '<p class="panel-sub">Haz clic en una ejecución para ver su gráfico de torta, cobertura y detalle de casos</p>'
            "</div>"
            '<div class="empty-box">No hay ejecuciones registradas en <code>artifacts/runs.json</code>.</div>'
        )

    rows: list[str] = []
    for idx, run in enumerate(reversed(runs), start=1):
        run_id = html.escape(str(run.get("run_id", f"run_{idx}")))
        run_name = html.escape(str(run.get("name", "Ejecución")))
        target_url = html.escape(str(run.get("target_url", "")))
        run_date = html.escape(_format_timestamp(str(run.get("timestamp", ""))))
        total_elapsed = html.escape(str(run.get("total_elapsed", "")))
        items = run.get("results", [])
        item_list = items if isinstance(items, list) else []

        run_passed = sum(1 for it in item_list if str(it.get("status", "")).upper() == "PASSED")
        run_failed = len(item_list) - run_passed
        run_pie = _render_pie_chart(run_passed, run_failed, run_id or run_name)
        progress_html = _render_progress_bar(run_passed, run_failed)

        cards: list[str] = []
        for item in item_list:
            case_id = html.escape(str(item.get("case_id", "")))
            raw_title = str(item.get("title", ""))
            title = html.escape(raw_title)
            status = html.escape(str(item.get("status", "UNKNOWN")).upper())
            elapsed = html.escape(str(item.get("elapsed", "")))
            detail = html.escape(str(item.get("detail", "")))
            executed_at = html.escape(_format_timestamp(str(item.get("executed_at", ""))))
            risk_level = html.escape(str(item.get("risk_level", "MEDIO")).upper())
            risk_score = html.escape(str(item.get("risk_score", 50)))
            gherkin_text = html.escape(_resolve_gherkin(item, raw_title))
            screenshot = item.get("screenshot")
            chips_html = _render_labels(item.get("labels"))

            is_passed = status == "PASSED"
            card_class = "case-card is-passed" if is_passed else "case-card is-failed"
            badge_class = "badge-pass" if is_passed else "badge-fail"
            risk_class = (
                "risk-high"
                if risk_level == "ALTO"
                else "risk-low"
                if risk_level == "BAJO"
                else "risk-med"
            )

            accordion_html = (
                '<details class="bdd-accordion">'
                "<summary>Ver pasos BDD (Gherkin)</summary>"
                f'<pre class="gherkin-box">{gherkin_text}</pre>'
                "</details>"
            )

            evidence_html = ""
            if screenshot:
                img_name = html.escape(Path(str(screenshot)).name)
                evidence_html = (
                    '<div class="evidence">'
                    f'<div class="evidence-label">Evidencia de fallo: <code>{img_name}</code></div>'
                    f'<a href="/artifacts/{img_name}" target="_blank" rel="noopener noreferrer">'
                    f'<img src="/artifacts/{img_name}" alt="Evidencia caso {case_id}" loading="lazy" />'
                    "</a></div>"
                )

            meta_right = " · ".join(part for part in (elapsed, executed_at) if part)
            cards.append(
                f'<article class="{card_class}">'
                '<div class="case-header">'
                '<div class="case-title-wrap">'
                f'<span class="badge {badge_class}">{status}</span>'
                f'<span class="risk-tag {risk_class}">{risk_level} ({risk_score})</span>'
                f'<span class="case-id">C{case_id}</span>'
                f'<span class="case-title">{title}</span>'
                "</div>"
                f'<span class="case-meta">{meta_right}</span>'
                "</div>"
                f'<div class="case-detail">{detail}</div>'
                f"{chips_html}"
                f"{accordion_html}"
                f"{evidence_html}"
                "</article>"
            )

        elapsed_part = f" · Duración: <code>{total_elapsed}</code>" if total_elapsed else ""
        url_part = f" · <code>{target_url}</code>" if target_url else ""

        rows.append(
            f'<details class="exec-row" data-run-key="{run_id}">'
            '<summary class="exec-summary">'
            '<div class="exec-info">'
            f'<div class="exec-name">{run_name} <span class="run-id">{run_id}</span></div>'
            f'<div class="exec-datetime">{run_date}{elapsed_part}{url_part}</div>'
            "</div>"
            f"{progress_html}"
            "</summary>"
            '<div class="exec-body">'
            '<div class="exec-coverage-header">'
            f"{run_pie}"
            '<div class="exec-summary-badges">'
            f'<span class="badge badge-pass">Pass: {run_passed}</span>'
            f'<span class="badge badge-fail">Fail: {run_failed}</span>'
            f'<span class="chip">Total casos: {len(item_list)}</span>'
            "</div>"
            "</div>"
            f'<div class="cases-list">{"".join(cards) or EMPTY_CASES_HTML}</div>'
            "</div>"
            "</details>"
        )

    return (
        '<div class="panel-header">'
        f"<h2>Test Execution ({total_runs} ejecuciones)</h2>"
        '<p class="panel-sub">Haz clic en cualquier ejecución para desplegar su gráfico de torta, cobertura y estado de casos</p>'
        "</div>"
        f'<div class="exec-list">{"".join(rows)}</div>'
    )


def render_dashboard(runs: list[dict[str, Any]]) -> str:
    catalog = _collect_unique_test_cases(runs)
    cases_panel_html = _render_test_cases_panel(catalog)
    executions_panel_html = _render_test_executions_panel(runs)

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>QA Trace Console</title>
  <style>
    :root {{
      --bg: #0f172a;
      --sidebar: #111827;
      --surface: #1e293b;
      --surface-2: #162032;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --pass: #22c55e;
      --pass-bg: rgba(34, 197, 94, 0.14);
      --fail: #ef4444;
      --fail-bg: rgba(239, 68, 68, 0.14);
      --warn: #f59e0b;
      --warn-bg: rgba(245, 158, 11, 0.14);
      --accent: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      line-height: 1.45;
    }}
    .layout {{
      display: flex;
      min-height: 100vh;
    }}
    .sidebar {{
      width: 250px;
      flex-shrink: 0;
      background: var(--sidebar);
      border-right: 1px solid var(--border);
      padding: 22px 14px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 20px;
    }}
    .brand-title {{
      margin: 0;
      font-size: 1.15rem;
      font-weight: 700;
    }}
    .brand-sub {{
      margin: 4px 0 18px;
      font-size: 0.78rem;
      color: var(--muted);
    }}
    .nav-list {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .nav-btn {{
      width: 100%;
      text-align: left;
      background: transparent;
      color: var(--text);
      border: 1px solid transparent;
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 0.92rem;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .nav-btn:hover {{
      background: rgba(148, 163, 184, 0.08);
    }}
    .nav-btn.active {{
      background: rgba(56, 189, 248, 0.14);
      border-color: rgba(56, 189, 248, 0.45);
      color: var(--accent);
    }}
    .nav-count {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.76rem;
      background: rgba(15, 23, 42, 0.75);
      padding: 2px 7px;
      border-radius: 999px;
      color: var(--muted);
    }}
    .live-pill {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      font-size: 0.76rem;
      color: var(--pass);
      background: var(--pass-bg);
      border: 1px solid rgba(34, 197, 94, 0.35);
      padding: 5px 10px;
      border-radius: 999px;
      font-weight: 600;
    }}
    .live-dot {{
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: var(--pass);
    }}
    .right-pane {{
      flex: 1;
      min-width: 0;
      padding: 26px 28px 56px;
      max-width: 1180px;
    }}
    .view-panel {{ display: none; }}
    .view-panel.active {{ display: block; }}
    .panel-header {{
      margin-bottom: 18px;
      padding-bottom: 12px;
      border-bottom: 1px solid var(--border);
    }}
    .panel-header h2 {{
      margin: 0 0 4px;
      font-size: 1.4rem;
    }}
    .panel-sub {{
      margin: 0;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .toolbar {{
      margin-bottom: 18px;
    }}
    .search-input {{
      width: 100%;
      max-width: 460px;
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 12px;
      font-size: 0.9rem;
    }}
    .search-input::placeholder {{ color: var(--muted); }}
    .exec-list {{
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .exec-row {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
    }}
    .exec-row[open] {{
      border-color: rgba(56, 189, 248, 0.5);
    }}
    .exec-summary {{
      list-style: none;
      cursor: pointer;
      padding: 14px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
    }}
    .exec-summary::-webkit-details-marker {{ display: none; }}
    .exec-summary:hover {{
      background: rgba(148, 163, 184, 0.05);
    }}
    .exec-info {{
      min-width: 0;
      flex: 1;
    }}
    .exec-name {{
      font-weight: 700;
      font-size: 1rem;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .exec-datetime {{
      color: var(--muted);
      font-size: 0.83rem;
      margin-top: 3px;
    }}
    .run-id {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.76rem;
      color: var(--accent);
      background: rgba(56, 189, 248, 0.12);
      padding: 2px 8px;
      border-radius: 6px;
      font-weight: 500;
    }}
    .progress-wrap {{
      width: 220px;
      flex-shrink: 0;
    }}
    .progress-top {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      font-size: 0.78rem;
      margin-bottom: 5px;
    }}
    .progress-pct {{
      font-weight: 700;
      color: var(--pass);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    .progress-counts {{
      color: var(--muted);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.74rem;
    }}
    .progress-track {{
      width: 100%;
      height: 8px;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.85);
      border: 1px solid var(--border);
      overflow: hidden;
      display: flex;
    }}
    .progress-fill-pass {{
      height: 100%;
      background: var(--pass);
    }}
    .progress-fill-fail {{
      height: 100%;
      background: var(--fail);
    }}
    .exec-body {{
      padding: 16px 18px 18px;
      border-top: 1px solid var(--border);
      background: rgba(15, 23, 42, 0.35);
    }}
    .exec-coverage-header {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 16px;
      margin-bottom: 16px;
      border-bottom: 1px solid var(--border);
    }}
    .exec-summary-badges {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }}
    .coverage-box {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 16px;
    }}
    .pie-svg {{
      flex-shrink: 0;
      border-radius: 50%;
      background: rgba(15, 23, 42, 0.5);
    }}
    .coverage-stats {{
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 0.86rem;
    }}
    .coverage-pct {{
      font-size: 1.25rem;
      font-weight: 700;
      color: var(--pass);
    }}
    .coverage-pct span {{
      font-size: 0.82rem;
      color: var(--muted);
      font-weight: 600;
    }}
    .coverage-line {{
      display: flex;
      align-items: center;
      gap: 7px;
      color: var(--text);
    }}
    .dot-pass {{
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: var(--pass);
      display: inline-block;
    }}
    .dot-fail {{
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: var(--fail);
      display: inline-block;
    }}
    .coverage-sub {{
      color: var(--muted);
      font-size: 0.78rem;
      margin-top: 2px;
    }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.84em;
      color: #e2e8f0;
    }}
    .cases-list {{
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .case-card {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-left: 4px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
    }}
    .case-card.is-passed {{ border-left-color: var(--pass); }}
    .case-card.is-failed {{ border-left-color: var(--fail); }}
    .case-header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }}
    .case-title-wrap {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .case-id {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-weight: 700;
      color: var(--accent);
    }}
    .case-title {{ font-weight: 600; }}
    .case-meta {{
      color: var(--muted);
      font-size: 0.8rem;
    }}
    .case-detail {{
      margin-top: 8px;
      padding: 8px 10px;
      background: rgba(15, 23, 42, 0.65);
      border-radius: 6px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.82rem;
      color: #cbd5e1;
      white-space: pre-wrap;
      word-break: break-word;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 5px;
      font-size: 0.74rem;
      font-weight: 700;
    }}
    .badge-pass {{ background: var(--pass-bg); color: var(--pass); }}
    .badge-fail {{ background: var(--fail-bg); color: var(--fail); }}
    .risk-tag {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 5px;
      font-size: 0.72rem;
      font-weight: 700;
    }}
    .risk-high {{ background: var(--fail-bg); color: var(--fail); }}
    .risk-med {{ background: var(--warn-bg); color: var(--warn); }}
    .risk-low {{ background: rgba(148, 163, 184, 0.16); color: var(--muted); }}
    .chips {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }}
    .chip {{
      font-size: 0.74rem;
      color: var(--muted);
      background: rgba(148, 163, 184, 0.12);
      padding: 2px 8px;
      border-radius: 6px;
    }}
    .bdd-accordion {{
      margin-top: 8px;
      background: rgba(15, 23, 42, 0.55);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 6px 10px;
    }}
    .bdd-accordion summary {{
      cursor: pointer;
      color: var(--accent);
      font-size: 0.8rem;
      font-weight: 600;
      user-select: none;
    }}
    .gherkin-box {{
      margin: 8px 0 2px;
      padding: 8px 10px;
      background: #090e1a;
      border-radius: 5px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.79rem;
      color: #e2e8f0;
      white-space: pre-wrap;
      word-break: break-word;
    }}
    .evidence {{
      margin-top: 10px;
    }}
    .evidence-label {{
      font-size: 0.8rem;
      color: var(--muted);
      margin-bottom: 6px;
    }}
    .evidence img {{
      max-width: 100%;
      width: 540px;
      border-radius: 6px;
      border: 1px solid var(--border);
      display: block;
    }}
    .empty-box, .empty {{
      color: var(--muted);
      padding: 18px;
      text-align: center;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    @media (max-width: 820px) {{
      .layout {{ flex-direction: column; }}
      .sidebar {{ width: 100%; border-right: none; border-bottom: 1px solid var(--border); }}
      .right-pane {{ padding: 20px 16px 44px; }}
      .exec-summary {{ flex-direction: column; align-items: stretch; }}
      .progress-wrap {{ width: 100%; }}
    }}
  </style>
</head>
<body>
  <div class="layout">
    <aside class="sidebar" aria-label="Navegación principal">
      <div>
        <h1 class="brand-title">QA Trace Console</h1>
        <p class="brand-sub">BDD · Riesgo · Cobertura</p>
        <nav class="nav-list">
          <button type="button" class="nav-btn active" data-view="test-cases">
            <span>Test Cases</span>
            <span class="nav-count">{len(catalog)}</span>
          </button>
          <button type="button" class="nav-btn" data-view="test-execution">
            <span>Test Execution</span>
            <span class="nav-count">{len(runs)}</span>
          </button>
        </nav>
      </div>
      <div>
        <span class="live-pill">
          <span class="live-dot"></span>Auto-sync activo
        </span>
      </div>
    </aside>

    <main class="right-pane">
      <section id="view-test-cases" class="view-panel active">
        {cases_panel_html}
      </section>
      <section id="view-test-execution" class="view-panel">
        {executions_panel_html}
      </section>
    </main>
  </div>

  <script>
    (() => {{
      const VIEW_KEY = "qa_trace_active_view";
      const SEARCH_KEY = "qa_trace_case_search";
      const OPEN_RUN_KEY = "qa_trace_open_run";
      const navButtons = Array.from(document.querySelectorAll(".nav-btn"));
      const panels = Array.from(document.querySelectorAll(".view-panel"));
      const caseSearchInput = document.getElementById("caseSearchInput");
      const caseItems = Array.from(document.querySelectorAll(".case-item"));
      const execRows = Array.from(document.querySelectorAll(".exec-row"));

      let activeView = sessionStorage.getItem(VIEW_KEY) || "test-cases";
      let openRunKey = sessionStorage.getItem(OPEN_RUN_KEY) || "";

      if (caseSearchInput) {{
        caseSearchInput.value = sessionStorage.getItem(SEARCH_KEY) || "";
      }}

      function selectView(viewName) {{
        activeView = viewName === "test-execution" ? "test-execution" : "test-cases";
        sessionStorage.setItem(VIEW_KEY, activeView);
        for (const btn of navButtons) {{
          btn.classList.toggle("active", btn.getAttribute("data-view") === activeView);
        }}
        for (const panel of panels) {{
          panel.classList.toggle("active", panel.id === "view-" + activeView);
        }}
      }}

      function filterCases() {{
        const q = (caseSearchInput ? caseSearchInput.value : "").trim().toLowerCase();
        if (caseSearchInput) {{
          sessionStorage.setItem(SEARCH_KEY, caseSearchInput.value);
        }}
        for (const item of caseItems) {{
          const hay = item.getAttribute("data-search") || "";
          item.style.display = !q || hay.includes(q) ? "" : "none";
        }}
      }}

      for (const row of execRows) {{
        const key = row.getAttribute("data-run-key") || "";
        if (openRunKey && key === openRunKey) {{
          row.open = true;
        }}
        row.addEventListener("toggle", () => {{
          if (row.open) {{
            openRunKey = key;
            sessionStorage.setItem(OPEN_RUN_KEY, openRunKey);
          }} else if (openRunKey === key) {{
            openRunKey = "";
            sessionStorage.removeItem(OPEN_RUN_KEY);
          }}
        }});
      }}

      for (const btn of navButtons) {{
        btn.addEventListener("click", () => {{
          selectView(btn.getAttribute("data-view") || "test-cases");
        }});
      }}

      if (caseSearchInput) {{
        caseSearchInput.addEventListener("input", filterCases);
      }}

      selectView(activeView);
      filterCases();

      let currentVersion = null;
      async function pollChanges() {{
        try {{
          const res = await fetch("/api/version", {{ cache: "no-store" }});
          if (!res.ok) return;
          const payload = await res.json();
          const nextVersion = String(payload.version || "");
          if (currentVersion === null) {{
            currentVersion = nextVersion;
          }} else if (nextVersion && nextVersion !== currentVersion) {{
            window.location.reload();
          }}
        }} catch (_err) {{
          // Ignora errores transitorios
        }}
      }}

      pollChanges();
      window.setInterval(pollChanges, 1500);
    }})();
  </script>
</body>
</html>"""
