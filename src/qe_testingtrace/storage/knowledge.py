"""Base de conocimiento aprendida (``docs/business_rules.md``).

Cada caso se identifica por su ``case_key`` (``[caso:sd-pos-01]``). El riesgo
aprendido se calcula con la racha de fallos consecutivos desde la última
validación exitosa, de modo que un caso corregido deja de penalizarse y el
archivo no crece con entradas "estables" repetidas.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from qe_testingtrace.domain.models import ScenarioResult
from qe_testingtrace.storage.atomic import atomic_write_text

_CASE_TAG = re.compile(r"\[caso:([a-z0-9_-]+)\]")
_FAIL_MARK = "fallo observado"
_PASS_MARK = "Validado en"  # noqa: S105
_MAX_DETAIL = 300
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]+")

INITIAL_TEXT = """# Reglas de Negocio Aprendidas (QA Local Knowledge Base)

Este archivo se actualiza automáticamente tras cada ejecución para acumular conocimiento operativo y patrones de fallo entre corridas.

## Reglas Base

- **BR-01 (Authentication):** A valid user must reach the inventory page without errors; a locked user must receive an explicit locked-out error without accessing protected views.
- **BR-02 (Form Validation):** Submitting empty required fields or invalid credentials must block navigation and display a clear error message.
- **BR-03 (Risk & Evidence):** Any failed case or runtime exception must capture visual evidence (`artifacts/fail_*.png`) and be prioritized in subsequent risk-based runs.

## Reglas Aprendidas por Ejecución
"""


def _sanitize(text: str) -> str:
    """Una sola línea, sin caracteres de control y acotada (el texto viene de la web probada)."""
    clean = _CONTROL_CHARS.sub(" ", text).strip()
    return clean if len(clean) <= _MAX_DETAIL else clean[: _MAX_DETAIL - 1] + "…"


class KnowledgeBase:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _read(self) -> str:
        return self.path.read_text(encoding="utf-8") if self.path.exists() else ""

    @staticmethod
    def _state(content: str) -> tuple[dict[str, int], set[str]]:
        streaks: dict[str, int] = {}
        validated: set[str] = set()
        for line in content.splitlines():
            if not line.startswith("- "):
                continue
            match = _CASE_TAG.search(line)
            if not match:
                continue
            key = match.group(1)
            if _FAIL_MARK in line:
                streaks[key] = streaks.get(key, 0) + 1
            elif _PASS_MARK in line:
                streaks[key] = 0
                validated.add(key)
        return streaks, validated

    def load(self) -> tuple[int, dict[str, int]]:
        """Devuelve (nº de reglas, racha de fallos consecutivos por case_key)."""
        content = self._read()
        rules = sum(1 for line in content.splitlines() if line.startswith("- "))
        streaks, _ = self._state(content)
        return rules, {k: v for k, v in streaks.items() if v > 0}

    def record(self, run_id: str, target_url: str, results: Iterable[ScenarioResult]) -> int:
        """Añade reglas de la ejecución; devuelve cuántas líneas nuevas escribió."""
        content = self._read() or INITIAL_TEXT
        streaks, validated = self._state(content)
        lines: list[str] = []

        for res in results:
            key = res.case_key.lower()
            if not res.passed:
                lines.append(
                    f"- [{run_id}] Riesgo {res.risk_level.value} en {res.case_key} "
                    f"({res.title}) sobre {target_url}: {_FAIL_MARK} -> "
                    f"{_sanitize(res.detail)} [caso:{key}] "
                    f"[riesgo:{res.risk_level.value.lower()}]"
                )
            elif key not in validated or streaks.get(key, 0) > 0:
                lines.append(
                    f"- [{run_id}] {_PASS_MARK} {res.case_key} ({res.title}) sobre "
                    f"{target_url}: comportamiento estable confirmado. [caso:{key}]"
                )

        if lines:
            separator = "" if content.endswith("\n") else "\n"
            atomic_write_text(self.path, content + separator + "\n".join(lines) + "\n")
        elif not self.path.exists():
            atomic_write_text(self.path, content)
        return len(lines)
