"""Persistencia local del historial de ejecuciones (``artifacts/runs.json``)."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from qe_testingtrace.storage.atomic import atomic_write_text

log = logging.getLogger(__name__)


class RunStore:
    def __init__(self, path: Path, max_runs: int = 500) -> None:
        self.path = path
        self.max_runs = max_runs

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            self._quarantine()
            return []
        if not isinstance(data, list):
            self._quarantine()
            return []
        return [item for item in data if isinstance(item, dict)]

    def append(self, record: dict[str, Any]) -> None:
        runs = self.load()
        runs.append(record)
        if self.max_runs > 0:
            runs = runs[-self.max_runs :]
        atomic_write_text(self.path, json.dumps(runs, indent=2, ensure_ascii=False))

    def drop_traces(self, run_ids: set[str]) -> int:
        """Quita la referencia a la traza de los runs indicados (el archivo ya no existe)."""
        if not run_ids:
            return 0
        runs = self.load()
        changed = 0
        for run in runs:
            if str(run.get("run_id", "")) not in run_ids:
                continue
            results = run.get("results", [])
            for item in results if isinstance(results, list) else []:
                if isinstance(item, dict) and item.get("trace"):
                    item["trace"] = None
                    changed += 1
        if changed:
            atomic_write_text(self.path, json.dumps(runs, indent=2, ensure_ascii=False))
        return changed

    def drop_screenshots(self, keep_run_ids: set[str]) -> int:
        """Quita la referencia a capturas de los runs que no están en ``keep_run_ids``.

        También descarta referencias del formato antiguo (sin carpeta de run), que ya no existen.
        """
        runs = self.load()
        changed = 0
        for run in runs:
            run_id = str(run.get("run_id", ""))
            results = run.get("results", [])
            for item in results if isinstance(results, list) else []:
                shot = item.get("screenshot") if isinstance(item, dict) else None
                if shot and (run_id not in keep_run_ids or "/" not in str(shot)):
                    item["screenshot"] = None
                    changed += 1
        if changed:
            atomic_write_text(self.path, json.dumps(runs, indent=2, ensure_ascii=False))
        return changed

    def latest(self) -> dict[str, Any] | None:
        runs = self.load()
        return runs[-1] if runs else None

    def _quarantine(self) -> None:
        """Conserva un archivo corrupto en lugar de sobrescribirlo (evita pérdida de datos)."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = self.path.with_name(f"{self.path.name}.corrupt-{stamp}")
        try:
            os.replace(self.path, backup)
            log.warning("%s ilegible; copia conservada en %s", self.path.name, backup.name)
        except OSError:
            log.exception("No se pudo apartar %s", self.path)
