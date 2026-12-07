"""CSS y JS estáticos de TestSmeil (servidos como archivos, sin scripts en línea)."""

from __future__ import annotations

from qe_testingtrace.reporting.components import COVERAGE_CSS
from qe_testingtrace.reporting.riskmatrix import RISK_MATRIX_CSS

CSS = (
    """
:root {
  --bg: #0b1220; --sidebar: #0f172a; --card: #131c31; --card-2: #182340; --border: #25324d;
  --text: #e8eef9; --muted: #8a9bb8; --accent: #38bdf8;
  --ok: #22c55e; --fail: #ef4444; --warn: #f59e0b;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); line-height: 1.45;
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
code, .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.85em; }
.muted { color: var(--muted); }
.layout { display: flex; min-height: 100vh; }
.sidebar { width: 240px; flex-shrink: 0; background: var(--sidebar); border-right: 1px solid var(--border);
  padding: 22px 14px; display: flex; flex-direction: column; justify-content: space-between;
  position: sticky; top: 0; height: 100vh; }
.brand { font-size: 1.35rem; font-weight: 800; letter-spacing: .01em; }
.brand::first-letter { color: var(--accent); }
.brand-sub { font-size: .74rem; color: var(--muted); margin: 2px 0 20px; }
.nav { display: flex; flex-direction: column; gap: 6px; }
.nav-item { display: flex; justify-content: space-between; align-items: center; padding: 9px 12px;
  border-radius: 8px; color: var(--text); font-weight: 600; font-size: .92rem; border: 1px solid transparent; }
.nav-item:hover { background: var(--card); text-decoration: none; }
.nav-item.active { background: rgba(56,189,248,.12); border-color: rgba(56,189,248,.45); color: var(--accent); }
.nav-count { background: var(--card-2); border-radius: 999px; padding: 0 9px; font-size: .74rem; color: var(--muted); }
.side-foot { font-size: .72rem; color: var(--muted); }
.side-foot code { word-break: break-all; }
.live { color: var(--ok); }
.content { flex: 1; min-width: 0; padding: 26px 30px 60px; max-width: 1320px; }
.page-head { margin-bottom: 18px; }
.page-head h1 { margin: 2px 0 2px; font-size: 1.6rem; }
.h-sub { font-weight: 500; color: var(--muted); font-size: 1.05rem; margin-left: 6px; }
.sub { margin: 0; color: var(--muted); font-size: .9rem; }
.crumbs { font-size: .82rem; color: var(--muted); }
h2 { font-size: 1.05rem; margin: 26px 0 10px; }
h3 { font-size: .9rem; margin: 0 0 10px; color: #cbd5e1; }
.card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
.card.flush { padding: 0; overflow-x: auto; }
section.card { margin-bottom: 12px; }
.card h2 { margin-top: 0; }
.empty { color: var(--muted); text-align: center; padding: 34px; }
.kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 14px; }
.kpi-label { font-size: .72rem; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
.kpi-val { font-size: 1.9rem; font-weight: 800; margin: 2px 0; }
.kpi-sub { font-size: .78rem; color: var(--muted); }
.donut-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(235px, 1fr)); gap: 12px; margin-bottom: 14px; }
.donut-wrap { display: flex; align-items: center; gap: 12px; min-width: 0; }
.donut { width: 84px; height: 84px; flex-shrink: 0; transform: rotate(0deg); }
.legend { list-style: none; margin: 0; padding: 0; font-size: .8rem; display: grid; gap: 5px; flex: 1; min-width: 0; }
.legend li { display: flex; align-items: center; gap: 7px; }
.legend-pct { margin-left: auto; color: var(--muted); }
.dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
.trend { width: 100%; max-height: 170px; }
.more { margin: 8px 2px 0; font-size: .85rem; }
.table { width: 100%; border-collapse: collapse; font-size: .88rem; }
.table th { text-align: left; padding: 10px 12px; font-size: .72rem; text-transform: uppercase; letter-spacing: .04em;
  color: var(--muted); background: var(--card-2); border-bottom: 1px solid var(--border); white-space: nowrap; }
.table td { padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
.table tbody tr:hover { background: rgba(148,163,184,.05); }
.table tbody tr:last-child td { border-bottom: 0; }
.num { text-align: right; font-variant-numeric: tabular-nums; }
.bar-cell { min-width: 190px; }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
.toolbar input, .toolbar select { background: var(--card); color: var(--text); border: 1px solid var(--border);
  border-radius: 8px; padding: 8px 10px; font-size: .85rem; }
.toolbar input { min-width: 260px; flex: 1; }
.progress { display: flex; align-items: center; gap: 10px; }
.progress-track { flex: 1; height: 10px; background: #1e293b; border-radius: 5px; overflow: hidden; display: flex; min-width: 90px; }
.progress-track span { display: block; height: 100%; }
.seg-pass { background: var(--ok); } .seg-fail { background: var(--fail); } .seg-untested { background: #64748b; }
.progress-label { font-size: .76rem; color: var(--muted); white-space: nowrap; min-width: 70px; text-align: right; }
.badge { display: inline-block; padding: 2px 9px; border-radius: 5px; font-size: .72rem; font-weight: 700; }
.badge-pass { background: rgba(34,197,94,.15); color: var(--ok); }
.badge-fail { background: rgba(239,68,68,.15); color: var(--fail); }
.badge-warn { background: rgba(245,158,11,.15); color: var(--warn); }
.badge-untested { background: rgba(100,116,139,.2); color: #94a3b8; }
.risk-tag { display: inline-block; padding: 2px 8px; border-radius: 5px; font-size: .72rem; font-weight: 700; white-space: nowrap; }
.risk-high { background: rgba(239,68,68,.15); color: var(--fail); }
.risk-med { background: rgba(245,158,11,.15); color: var(--warn); }
.risk-low { background: rgba(148,163,184,.16); color: var(--muted); }
.chip { display: inline-block; padding: 2px 8px; border-radius: 5px; font-size: .74rem; background: var(--card-2); color: #cbd5e1; margin-right: 4px; }
a.chip:hover { text-decoration: none; background: #22305a; }
.chip-on { background: rgba(56,189,248,.18); color: var(--accent); }
.meta-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 14px; }
.bdd-accordion { margin-top: 6px; border: 1px solid var(--border); border-radius: 6px; padding: 5px 9px; background: #0e1628; }
.bdd-accordion summary { cursor: pointer; font-size: .8rem; font-weight: 600; color: var(--accent); }
.gherkin-box { margin: 6px 0 0; padding: 12px; background: #090e1a; border-radius: 6px; white-space: pre-wrap;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .82rem; color: #e2e8f0; }
.detail { margin: 6px 0; word-break: break-word; }
.detail-cell { font-family: ui-monospace, monospace; font-size: .8rem; color: #cbd5e1; max-width: 460px; word-break: break-word; }
.evidence img { max-width: 100%; border: 1px solid var(--border); border-radius: 6px; margin-top: 6px; }
.run-top { display: grid; grid-template-columns: minmax(300px, 1fr) minmax(300px, 2fr); gap: 12px; margin-bottom: 6px; }
.run-progress .progress { margin: 14px 0 6px; }
ul.plain { margin: 0; padding-left: 18px; }
ul.plain li { margin: 5px 0; font-size: .88rem; }
@media (max-width: 860px) {
  .layout { flex-direction: column; }
  .sidebar { width: 100%; height: auto; position: static; }
  .content { padding: 18px 14px 40px; }
  .run-top { grid-template-columns: 1fr; }
}
"""
    + COVERAGE_CSS
    + RISK_MATRIX_CSS
)

JS = """
(function () {
  'use strict';

  var table = document.querySelector('[data-filterable]');
  var controls = {
    search: document.getElementById('f-search'),
    feature: document.getElementById('f-feature'),
    kind: document.getElementById('f-kind'),
    risk: document.getElementById('f-risk'),
    zone: document.getElementById('f-zone'),
    status: document.getElementById('f-status')
  };

  function filtersActive() {
    return Object.keys(controls).some(function (k) { return controls[k] && controls[k].value; });
  }

  function applyFilters() {
    if (!table) return;
    var q = (controls.search.value || '').toLowerCase().trim();
    var shown = 0;
    table.querySelectorAll('tr[data-row]').forEach(function (row) {
      var ok = (!q || row.dataset.search.indexOf(q) !== -1) &&
        (!controls.feature.value || row.dataset.feature === controls.feature.value) &&
        (!controls.kind.value || row.dataset.kind === controls.kind.value) &&
        (!controls.risk.value || row.dataset.risk === controls.risk.value) &&
        (!controls.zone.value || row.dataset.zone === controls.zone.value) &&
        (!controls.status.value || row.dataset.status === controls.status.value);
      row.hidden = !ok;
      if (ok) shown += 1;
    });
    var counter = document.getElementById('f-count');
    if (counter) counter.textContent = shown + ' casos';
  }

  if (table) {
    Object.keys(controls).forEach(function (k) {
      if (controls[k]) {
        controls[k].addEventListener(k === 'search' ? 'input' : 'change', applyFilters);
      }
    });
  }

  var current = null;
  function openDetails() {
    return document.querySelector('details[open]') !== null;
  }
  async function poll() {
    try {
      var res = await fetch('/api/version', { cache: 'no-store' });
      if (!res.ok) return;
      var version = (await res.json()).version;
      if (current === null) { current = version; return; }
      if (version !== current && !filtersActive() && !openDetails()) {
        window.location.reload();
      }
    } catch (err) { /* servidor reiniciando: se reintenta */ }
  }
  poll();
  window.setInterval(poll, 2000);
})();
"""
