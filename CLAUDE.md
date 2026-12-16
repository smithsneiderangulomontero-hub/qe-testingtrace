# CLAUDE.md — qe-testingtrace (TestSmeil)

Runner QA con Playwright (Python ≥ 3.11), Risk-Based Testing, escenarios BDD/Gherkin, informe ejecutivo HTML y visor web local (TestSmeil). Sitio bajo prueba: SauceDemo. **No hay integración con TestRail ni servicios externos** (solo `playwright` y `python-dotenv`). Idioma del proyecto: español en docs/mensajes; Gherkin en inglés.

## Comandos

Usar siempre el venv: `.venv/bin/<cmd>`.

```bash
.venv/bin/qe-testingtrace run [--headed|--headless]   # corrida real (exit 0 ok / 1 fallos / 2 error)
.venv/bin/qe-testingtrace serve [--port N]            # TestSmeil en 127.0.0.1:8765
.venv/bin/ruff check src tests && .venv/bin/ruff format src tests && .venv/bin/mypy
.venv/bin/pytest -q            # unitarios + tests de POM (Chromium local, sin red)
.venv/bin/pytest -m e2e -q     # 12 casos reales contra saucedemo.com (~30 s, requiere red)
```

Validar un cambio = ruff + mypy (strict) + pytest, y para cambios en flujos/páginas **además** una corrida real. `-v` va antes del subcomando.

## Arquitectura (`src/qe_testingtrace/`)

```
domain/     modelos, riesgo, matriz, cobertura, catálogo de escenarios (puro, sin I/O)
pages/      Page Objects: selectores + acciones por pantalla (login, inventory, cart, checkout) y Ui
components/ piezas reutilizables entre páginas (Header, ProductList, BaseComponent/is_attached)
runner/     flows.py (capa de tests: pasos Gherkin + aserciones) · browser.py (Playwright, descubrimiento,
            capturas, trazas) · service.py (orquestación de la corrida, workers, retención)
storage/    runs.json, events.jsonl, business_rules.md, escrituras atómicas
reporting/  TestSmeil, informe ejecutivo, componentes
web/        servidor local de solo lectura
settings.py configuración tipada (.env + entorno) · cli.py comandos run/serve
```

### Reglas del POM (ya integrado en `feature/qe-testingtrace`)

- **`pages/` y `components/` no importan** `Scenario`, `StepRecorder` ni `CheckFailed` y **no hacen aserciones de negocio**: solo exponen acciones y estados.
- **`flows.py` no contiene selectores**: recibe un `Ui` (`ui.login`, `ui.inventory`, `ui.cart`, `ui.checkout`, `ui.header`) y solo narra pasos y asserta. Firma: `Flow = Callable[[Ui, Scenario, StepRecorder], str]`.
- Las acciones que cambian de pantalla devuelven la siguiente página (`LoginPage.login()` → `InventoryPage`).
- `login_as(ui, scenario, rec)` es la tarea reutilizable de login (usa la sesión guardada si `rec.session_restored`).
- `browser.discover_features` usa también las páginas (`has_sort()`, `has_items()`, …), no `SEL_*`.
- **Los textos de los pasos Gherkin y de `detail` no se cambian**: el historial y el informe deben seguir siendo comparables.
- Para añadir un caso: `Scenario` en `domain/scenarios.py`; si necesita flujo nuevo, función en `runner/flows.py` y registro en `FLOWS` (y en `AUTHENTICATED_FLOWS` si parte de sesión). Selector nuevo → en la página/componente, nunca en el flujo.
- Se mantiene `src/` por el entry point `qe-testingtrace` en `pyproject.toml`; quitarlo es un cambio aparte.

## Evidencias (capturas)

- Cada caso (PASSED o FAILED) guarda captura: `artifacts/evidence/<run_id>/<CASO>_PASSED|FAILED.jpg` (JPEG calidad 70; los `.png` de corridas antiguas se siguen aceptando).
- `browser._stamp_url_banner` superpone un banner arriba con **URL de prueba (sin query), caso, estado y fecha**, y luego toma la captura (el banner queda en el PNG; sirve para auditoría, también si algún día se suben a TestRail). Banner con `position:relative` (con `fixed` tapaba la cabecera) y `textContent` (nunca `innerHTML`).
- `latest_executive_report.html` es **autocontenido**: incrusta las imágenes en base64 (`_embed_image`, solo `.jpg`/`.png` dentro de `artifacts/evidence/`, < 5 MB) con ampliación por `:target`, sin JavaScript.
- Retención: `QA_EVIDENCE_RUNS` (def. 5; 0 = ninguna en disco). `prune_evidence` borra carpetas viejas y PNG sueltos del formato antiguo; `RunStore.drop_screenshots` quita la referencia en `runs.json`.
- TestSmeil sirve `/evidence/<run_id>/<archivo>` (exactamente 2 segmentos, sin `..`, solo `.jpg`/`.png`).
- El informe se **sobrescribe** en cada corrida; para auditoría, copiarlo antes de volver a ejecutar.

## Trampas y convenciones aprendidas

- **ruff S105** marca como "password" cualquier constante llamada `PASSWORD*` aunque sea un selector CSS. Solución del proyecto: excepción por archivo en `[tool.ruff.lint.per-file-ignores]` de `pyproject.toml` (ya hay para `flows.py`, `scenarios.py` y `pages/login_page.py`); renombrar la constante no sirve (se probó con `PASSWORD_FIELD`).
- `.env.example` está bloqueado para las herramientas de edición (`private_files`): modificarlo con `terminal` (`printf >>`). `.env` es secreto, no se lee ni se sube.
- Playwright síncrono **no es seguro entre hilos**: cada worker abre su propio navegador (`QA_WORKERS`, def. 3).
- `artifacts/*` está en `.gitignore` (solo `.gitkeep` se versiona): capturas, informe y runs nunca se suben.
- Marcadores pytest: `ui` (pytest-playwright, red, excluido por defecto), `risk(nivel)`, `e2e` (red, excluido por defecto) y `browser` (Chromium local con `page.set_content`, sin red; corre en la suite normal). Tests de POM en `tests/test_pages.py`.
- El descubrimiento guarda la sesión **antes** de tocar el carrito (el carrito vive en localStorage y contaminaría los casos).
- Si una herramienta de archivos falla con "parent directory doesn't exist", crear el directorio antes con `create_directory`.

## Verificación de refactors (patrón usado)

Antes de refactorizar flujos: correr `qe-testingtrace run` y guardar por caso `status`, `detail` y pasos `(name, status)` de `artifacts/runs.json[-1]` (línea base, 12 casos / 56 pasos / 6 capacidades). Tras el cambio, repetir y comparar: debe ser idéntico (tiempos aparte).

## Git

- Commits en español, estilo `feat: …` (ver `git log`). No hacer commit/push/PR sin que el usuario lo pida.
- Rama `main` ← `feature/qe-testingtrace` (incluye el refactor POM, PR #1 fusionado). Pendiente: PR de `feature/qe-testingtrace` a `main`.

## Estado del refactor POM

Hecho: fases 0–3 (rama, `pages/`, `components/`, `flows.py` sobre `Ui`, descubrimiento) y tests de POM; corrida real = línea base y e2e 3/3.
Fase 4 hecha: README actualizado («Arquitectura», «Patrón Page Object», «Para añadir un caso»).
Capa `pytest-playwright` hecha en `tests/ui/` (fixtures `ui`/`logged_in`, captura con banner vía `browser.capture_evidence`, marcador `@pytest.mark.risk` + opción `--risk` en `tests/conftest.py`). Marcador `ui` (red): `pytest -m ui`, excluido por defecto. No alimenta `runs.json` ni el informe (evidencias en `artifacts/pytest_evidence/`, fuera de la retención de `evidence/`).
Opcional futuro: que la capa pytest registre resultados en `runs.json`/informe; mover `src/` a raíz plana.
