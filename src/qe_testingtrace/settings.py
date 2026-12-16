"""Configuración tipada, validada y sin efectos secundarios al importar.

Las variables se leen de ``<proyecto>/.env`` y del entorno (el entorno gana).
El directorio del proyecto es ``$QA_HOME`` o el directorio de trabajo actual.

"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from dotenv import dotenv_values

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigError(ValueError):
    """Configuración ausente o inválida."""


@dataclass(frozen=True, slots=True)
class Paths:
    root: Path

    @property
    def artifacts(self) -> Path:
        return self.root / "artifacts"

    @property
    def docs(self) -> Path:
        return self.root / "docs"

    @property
    def traces(self) -> Path:
        return self.artifacts / "traces"

    @property
    def evidence(self) -> Path:
        return self.artifacts / "evidence"

    @property
    def events_log(self) -> Path:
        return self.artifacts / "events.jsonl"

    @property
    def runs_file(self) -> Path:
        return self.artifacts / "runs.json"

    @property
    def latest_report(self) -> Path:
        return self.artifacts / "latest_executive_report.html"

    @property
    def business_rules(self) -> Path:
        return self.docs / "business_rules.md"


@dataclass(frozen=True, slots=True)
class TargetSettings:
    url: str = "https://www.saucedemo.com"
    valid_user: str = "standard_user"
    locked_user: str = "locked_out_user"
    password: str = field(default="secret_sauce", repr=False)


@dataclass(frozen=True, slots=True)
class RunnerSettings:
    headless: bool = True
    timeout_ms: int = 15_000
    max_runs: int = 500
    trace_runs: int = 0
    evidence_runs: int = 5
    workers: int = 3
    reuse_session: bool = False
    log_max_kb: int = 1024


@dataclass(frozen=True, slots=True)
class Settings:
    paths: Paths
    target: TargetSettings
    runner: RunnerSettings


def _int(env: Mapping[str, str], name: str, default: int | None) -> int | None:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ConfigError(f"{name} debe ser un entero, recibido {raw!r}") from None


def _non_negative(env: Mapping[str, str], name: str, default: int) -> int:
    value = _int(env, name, default)
    if value is None or value < 0:
        raise ConfigError(f"{name} debe ser un entero >= 0")
    return value


def _positive(env: Mapping[str, str], name: str, default: int) -> int:
    value = _int(env, name, default)
    if value is None or value < 1:
        raise ConfigError(f"{name} debe ser un entero >= 1")
    return value


def _bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ConfigError(f"{name} debe ser true/false, recibido {raw!r}")


def _validate_url(name: str, value: str, *, allow_http_local: bool = True) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(f"{name} no es una URL http(s) válida: {value!r}")
    if parsed.scheme == "http" and not (allow_http_local and parsed.hostname in _LOCAL_HOSTS):
        raise ConfigError(f"{name} debe usar https (http solo en localhost): {value!r}")
    return value.rstrip("/")


def load_settings(root: Path | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    """Carga la configuración. ``environ`` permite inyectar valores (tests)."""
    root = (root or Path(os.getenv("QA_HOME") or Path.cwd())).resolve()

    if environ is None:
        merged: dict[str, str] = {
            k: v for k, v in dotenv_values(root / ".env").items() if v is not None
        }
        merged.update(os.environ)
        env: Mapping[str, str] = merged
    else:
        env = environ

    defaults = TargetSettings()
    target = TargetSettings(
        url=_validate_url("BASE_URL", env.get("BASE_URL", "").strip() or defaults.url),
        valid_user=env.get("SAUCE_VALID_USER", "").strip() or defaults.valid_user,
        locked_user=env.get("SAUCE_LOCKED_USER", "").strip() or defaults.locked_user,
        password=env.get("SAUCE_PASSWORD") or defaults.password,
    )

    runner_defaults = RunnerSettings()
    runner = RunnerSettings(
        headless=_bool(env, "QA_HEADLESS", runner_defaults.headless),
        timeout_ms=_int(env, "QA_TIMEOUT_MS", runner_defaults.timeout_ms)
        or runner_defaults.timeout_ms,
        max_runs=_int(env, "QA_MAX_RUNS", runner_defaults.max_runs) or runner_defaults.max_runs,
        trace_runs=_non_negative(env, "QA_TRACE_RUNS", runner_defaults.trace_runs),
        evidence_runs=_non_negative(env, "QA_EVIDENCE_RUNS", runner_defaults.evidence_runs),
        workers=_positive(env, "QA_WORKERS", runner_defaults.workers),
        reuse_session=_bool(env, "QA_REUSE_SESSION", runner_defaults.reuse_session),
        log_max_kb=_non_negative(env, "QA_LOG_MAX_KB", runner_defaults.log_max_kb)
        or runner_defaults.log_max_kb,
    )

    return Settings(paths=Paths(root), target=target, runner=runner)
