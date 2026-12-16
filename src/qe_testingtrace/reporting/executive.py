"""Informe ejecutivo HTML de una única ejecución (autocontenido y escapado)."""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any

from qe_testingtrace.domain.coverage import compute_coverage
from qe_testingtrace.reporting.components import (
    COVERAGE_CSS,
    coverage_inputs,
    kind_chip,
    render_coverage,
    render_steps,
    render_trace_hint,
)
from qe_testingtrace.reporting.riskmatrix import (
    RISK_MATRIX_CSS,
    items_from_results,
    render_risk_matrix,
)

_MAX_EMBED_BYTES = 5 * 1024 * 1024
# Formatos de evidencia aceptados (los PNG son de corridas anteriores al paso a JPEG).
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg"}


def _embed_image(evidence_dir: Path | None, screenshot: object) -> str | None:
    """Devuelve la captura como data URI (el informe queda autocontenido) o ``None``."""
    if evidence_dir is None or not screenshot:
        return None
    base = evidence_dir.resolve()
    path = (base / str(screenshot).replace("\\", "/")).resolve()
    mime = IMAGE_MIME.get(path.suffix.lower())
    if not path.is_relative_to(base) or mime is None or not path.is_file():
        return None
    try:
        if path.stat().st_size > _MAX_EMBED_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def render_executive_report(run_record: dict[str, Any], evidence_dir: Path | None = None) -> str:
    """Genera el informe HTML. Con ``evidence_dir`` las capturas se incrustan en el propio HTML."""
    run_id = html.escape(str(run_record.get("run_id", "")))
    run_name = html.escape(str(run_record.get("name", "Ejecución QA")))
    target_url = html.escape(str(run_record.get("target_url", "")))
    timestamp = html.escape(str(run_record.get("timestamp", "")).replace("T", " ").split(".", 1)[0])
    total_elapsed = html.escape(str(run_record.get("total_elapsed", "")))
    learned_count = int(run_record.get("learned_rules_added", 0))

    summary = run_record.get("summary", {})
    total = int(summary.get("total", 0)) if isinstance(summary, dict) else 0
    passed = int(summary.get("passed", 0)) if isinstance(summary, dict) else 0
    failed = int(summary.get("failed", 0)) if isinstance(summary, dict) else 0
    pass_rate = f"{(passed / total * 100):.1f}%" if total > 0 else "0.0%"

    is_healthy = failed == 0 and total > 0
    verdict_text = "SIN FALLOS — EJECUCIÓN ESTABLE" if is_healthy else "INCIDENCIAS DETECTADAS"
    verdict_class = "verdict-ok" if is_healthy else "verdict-fail"

    results = run_record.get("results", [])
    rows: list[str] = []

    if isinstance(results, list):
        for item in results:
            if not isinstance(item, dict):
                continue
            case_id = html.escape(str(item.get("case_id", "")))
            title = html.escape(str(item.get("title", "")))
            status = html.escape(str(item.get("status", "UNKNOWN")).upper())
            elapsed = html.escape(str(item.get("elapsed", "")))
            detail = html.escape(str(item.get("detail", "")))
            risk_level = html.escape(str(item.get("risk_level", "MEDIO")).upper())
            risk_score = html.escape(str(item.get("risk_score", 50)))
            bdd_text = html.escape(str(item.get("bdd_scenario", "")))
            screenshot = item.get("screenshot")
            labels = item.get("labels", [])

            labels_text = ""
            if isinstance(labels, list) and labels:
                clean_labels = ", ".join(str(lbl) for lbl in labels if str(lbl).strip())
                if clean_labels:
                    labels_text = f'<div class="sub-tags">{html.escape(clean_labels)}</div>'

            data_uri = _embed_image(evidence_dir, screenshot)
            if data_uri:
                anchor = f"ev-{case_id}"
                evidence_cell = (
                    f'<figure class="ev" id="{anchor}">'
                    f'<a class="ev-close" href="#ev-none">✕ Cerrar</a>'
                    f'<a class="ev-open" href="#{anchor}" title="Clic para ampliar">'
                    f'<img src="{data_uri}" alt="Evidencia {title}"></a>'
                    f'<figcaption class="muted">Clic para ampliar</figcaption></figure>'
                )
            elif screenshot:
                evidence_cell = '<span class="muted">Captura no disponible</span>'
            else:
                evidence_cell = '<span class="muted">—</span>'

            badge_class = "badge-pass" if status == "PASSED" else "badge-fail"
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
                f'<pre class="gherkin-box">{bdd_text}</pre>'
                "</details>"
            )

            rows.append(
                "<tr>"
                f'<td class="mono">C{case_id}</td>'
                f'<td><div class="case-name">{title}</div>'
                f"{kind_chip(item.get('kind'))}{labels_text}{accordion_html}"
                f"{render_steps(item.get('steps'))}{render_trace_hint(item.get('trace'))}</td>"
                f'<td><span class="risk-tag {risk_class}">{risk_level} ({risk_score})</span></td>'
                f'<td><span class="badge {badge_class}">{status}</span></td>'
                f'<td class="mono">{elapsed}</td>'
                f'<td class="detail-cell">{detail}</td>'
                f"<td>{evidence_cell}</td>"
                "</tr>"
            )

    cov_items, discovered = coverage_inputs(run_record)
    skipped_raw = run_record.get("skipped", [])
    coverage_html = render_coverage(
        compute_coverage(cov_items, discovered),
        skipped=[str(s) for s in skipped_raw] if isinstance(skipped_raw, list) else [],
    )

    matrix_html = render_risk_matrix(items_from_results(cov_items) or [])

    table_rows = (
        "".join(rows)
        if rows
        else '<tr><td colspan="7" class="empty-row">No se registraron casos en esta ejecución.</td></tr>'
    )

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Informe Ejecutivo QA — {run_name}</title>
  <style>
    :root {{
      --bg: #0b1120;
      --card: #111827;
      --card-2: #1f2937;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --ok: #22c55e;
      --ok-bg: rgba(34, 197, 94, 0.15);
      --fail: #ef4444;
      --fail-bg: rgba(239, 68, 68, 0.15);
      --warn: #f59e0b;
      --warn-bg: rgba(245, 158, 11, 0.15);
      --accent: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      line-height: 1.5;
    }}
    .page {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 32px 20px 56px;
    }}
    .header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 24px;
    }}
    .kicker {{
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent);
      font-weight: 700;
      margin-bottom: 6px;
    }}
    h1 {{
      margin: 0 0 6px 0;
      font-size: 1.65rem;
      letter-spacing: -0.02em;
    }}
    .meta-line {{
      color: var(--muted);
      font-size: 0.88rem;
    }}
    .verdict {{
      padding: 8px 14px;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 700;
      letter-spacing: 0.03em;
    }}
    .verdict-ok {{ background: var(--ok-bg); color: var(--ok); border: 1px solid rgba(34, 197, 94, 0.35); }}
    .verdict-fail {{ background: var(--fail-bg); color: var(--fail); border: 1px solid rgba(239, 68, 68, 0.35); }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(155px, 1fr));
      gap: 12px;
      margin-bottom: 24px;
    }}
    .kpi {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi-label {{
      color: var(--muted);
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}
    .kpi-val {{
      font-size: 1.45rem;
      font-weight: 700;
      margin-top: 4px;
    }}
    .kpi-val.ok {{ color: var(--ok); }}
    .kpi-val.fail {{ color: var(--fail); }}
    .context-box {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
      margin-bottom: 24px;
      font-size: 0.9rem;
      color: var(--muted);
    }}
    .context-box strong {{ color: var(--text); }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      color: #e2e8f0;
      font-size: 0.85em;
    }}
    .table-wrap {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      text-align: left;
    }}
    th {{
      background: var(--card-2);
      color: var(--muted);
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      padding: 12px 14px;
      border-bottom: 1px solid var(--border);
    }}
    td {{
      padding: 12px 14px;
      border-bottom: 1px solid rgba(51, 65, 85, 0.55);
      vertical-align: top;
      font-size: 0.88rem;
    }}
    tr:last-child td {{ border-bottom: none; }}
    .mono {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      white-space: nowrap;
    }}
    .case-name {{ font-weight: 600; }}
    .sub-tags {{
      color: var(--muted);
      font-size: 0.76rem;
      margin-top: 3px;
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
    .risk-tag {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 5px;
      font-size: 0.74rem;
      font-weight: 700;
      white-space: nowrap;
    }}
    .risk-high {{ background: var(--fail-bg); color: var(--fail); }}
    .risk-med {{ background: var(--warn-bg); color: var(--warn); }}
    .risk-low {{ background: rgba(148, 163, 184, 0.16); color: var(--muted); }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 5px;
      font-size: 0.74rem;
      font-weight: 700;
    }}
    .badge-pass {{ background: var(--ok-bg); color: var(--ok); }}
    .badge-fail {{ background: var(--fail-bg); color: var(--fail); }}
    .detail-cell {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.8rem;
      color: #cbd5e1;
      max-width: 340px;
      word-break: break-word;
    }}
    .ev {{ margin: 0; }}
    .ev-open img {{
      width: 220px;
      max-width: 100%;
      border: 1px solid var(--border);
      border-radius: 6px;
      display: block;
      cursor: zoom-in;
    }}
    .ev figcaption {{ font-size: 0.74rem; margin-top: 3px; }}
    .ev-close {{ display: none; }}
    .ev:target {{
      position: fixed;
      inset: 0;
      z-index: 1000;
      background: rgba(2, 6, 23, 0.94);
      overflow: auto;
      padding: 48px 24px 24px;
    }}
    .ev:target .ev-close {{
      display: block;
      position: fixed;
      top: 12px;
      right: 20px;
      color: var(--text);
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 4px 12px;
      text-decoration: none;
      font-weight: 700;
    }}
    .ev:target .ev-open img {{ width: auto; max-width: 100%; margin: 0 auto; cursor: default; }}
    .ev:target figcaption {{ display: none; }}
    .muted {{ color: var(--muted); }}
    .empty-row {{ text-align: center; color: var(--muted); padding: 20px; }}
{COVERAGE_CSS}
{RISK_MATRIX_CSS}
  </style>
</head>
<body>
  <div class="page">
    <header class="header">
      <div>
        <div class="kicker">Informe Ejecutivo de Calidad · Risk-Based Testing</div>
        <h1>{run_name}</h1>
        <div class="meta-line">Run ID: <code>{run_id}</code> · Fecha: {timestamp} · Duración total: <code>{total_elapsed}</code></div>
      </div>
      <div class="verdict {verdict_class}">{verdict_text}</div>
    </header>

    <section class="kpi-grid" aria-label="Indicadores clave">
      <div class="kpi">
        <div class="kpi-label">Casos ejecutados</div>
        <div class="kpi-val">{total}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Aprobados (PASSED)</div>
        <div class="kpi-val ok">{passed}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Fallidos (FAILED)</div>
        <div class="kpi-val fail">{failed}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Tasa de éxito</div>
        <div class="kpi-val">{pass_rate}</div>
      </div>
    </section>

    <section class="context-box">
      <strong>Entorno / URL objetivo:</strong> <code>{target_url}</code> ·
      <strong>Reglas aprendidas añadidas:</strong> <code>+{learned_count}</code> en <code>docs/business_rules.md</code> ·
      <strong>Nota:</strong> Este informe contiene exclusivamente la última ejecución.
    </section>

    {matrix_html}
    {coverage_html}

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Caso de prueba y BDD (Gherkin)</th>
            <th>Riesgo</th>
            <th>Estado</th>
            <th>Duración</th>
            <th>Resultado / Observación</th>
            <th>Evidencia</th>
          </tr>
        </thead>
        <tbody>
          {table_rows}
        </tbody>
      </table>
    </div>
  </div>
</body>
</html>"""
