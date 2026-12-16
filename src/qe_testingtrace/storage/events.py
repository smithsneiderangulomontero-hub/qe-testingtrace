"""Log de observabilidad en JSON Lines (``artifacts/events.jsonl``).

Una línea JSON por evento (``run.start``, ``case.start``, ``step``, ``browser.*``,
``case.end``, ``run.end``). Pesa decenas de KB por corrida y se rota por tamaño.
Nunca se registran contraseñas ni query strings de URLs; los textos se acotan.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_MAX_TEXT = 500
_BASE_FIELDS = {"ts", "run_id", "event", "level"}


def _clip(value: Any) -> Any:
    if isinstance(value, str) and len(value) > _MAX_TEXT:
        return value[: _MAX_TEXT - 1] + "…"
    return value


class EventLog:
    def __init__(self, path: Path, run_id: str = "", max_bytes: int = 1_048_576) -> None:
        self.path = path
        self.run_id = run_id
        self.max_bytes = max_bytes
        self._warned = False
        self._lock = threading.Lock()

    @property
    def _rotated(self) -> Path:
        return self.path.with_name(self.path.name + ".1")

    def emit(self, event: str, level: str = "info", **fields: Any) -> None:
        """Añade un evento; un fallo de E/S nunca interrumpe la ejecución."""
        record = {
            "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "run_id": self.run_id,
            "event": event,
            "level": level,
            **{k: _clip(v) for k, v in fields.items() if v is not None},
        }
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), default=str)
        try:
            with self._lock:  # varios workers pueden emitir a la vez
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if self.path.exists() and self.path.stat().st_size >= self.max_bytes:
                    os.replace(self.path, self._rotated)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
        except OSError:
            if not self._warned:
                self._warned = True
                log.warning("No se pudo escribir el log de eventos en %s", self.path)

    def read(self, run_id: str | None = None, limit: int = 2000) -> list[dict[str, Any]]:
        """Eventos en orden cronológico (opcionalmente de un run); ignora líneas corruptas."""
        events: list[dict[str, Any]] = []
        for path in (self._rotated, self.path):
            if not path.exists():
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(item, dict) and (run_id is None or item.get("run_id") == run_id):
                    events.append(item)
        return events[-limit:] if limit > 0 else events

    def latest_run_id(self) -> str | None:
        for item in reversed(self.read(limit=500)):
            if item.get("run_id"):
                return str(item["run_id"])
        return None


def summarize(event: dict[str, Any], limit: int = 220) -> str:
    """Resumen legible de los campos de un evento (sin los campos base)."""
    parts = [f"{k}={v}" for k, v in event.items() if k not in _BASE_FIELDS and k != "case_key"]
    text = " · ".join(parts)
    return text if len(text) <= limit else text[: limit - 1] + "…"
