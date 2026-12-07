# qe-testingtrace

Runner de pruebas con **Playwright** y **Python**, enfoque **Risk-Based Testing**, escenarios **BDD/Gherkin**, base de conocimiento local y un **visor web de trazabilidad**. Sin dependencias de servicios externos.

## Instalación

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
cp .env.example .env        # opcional: ajusta usuarios/URL
```

## Uso

```bash
qe-testingtrace run             # inspecciona, prioriza por riesgo, ejecuta y registra (exit 1 si hay fallos)
qe-testingtrace run --headed    # con navegador visible
qe-testingtrace serve           # visor en http://127.0.0.1:8765
```

Equivalente sin instalar el script: `python -m qe_testingtrace run`.

## Arquitectura

```
src/qe_testingtrace/
├── domain/      Modelos, cálculo de riesgo y escenarios BDD (puro, sin I/O)
├── runner/      browser.py (Playwright) · service.py (orquestación de una corrida)
├── storage/     runs.json (atómico, con retención) · business_rules.md (conocimiento)
├── reporting/   HTML del informe ejecutivo y del visor (todo dato escapado)
├── web/         Servidor local de solo lectura con cabeceras de seguridad
├── settings.py  Configuración tipada y validada (.env + entorno)
└── cli.py       Comandos `run` y `serve`
```

Flujo de una corrida: `settings → inspect_dom → escenarios → prioritize (riesgo + historial) → run_scenario (contexto aislado) → knowledge + runs.json + informe`.

## Riesgo y aprendizaje

Cada escenario recibe nivel `ALTO ≥ 75`, `MEDIO ≥ 50`, `BAJO` (1–100) según riesgo base, prioridad, contexto (`login`, `locked`) y **racha de fallos consecutivos** del caso (+5 por fallo, máx. +20). La racha se lee de `docs/business_rules.md` (`[caso:<case_key>]`) y se reinicia cuando el caso vuelve a pasar; los casos estables no se vuelven a registrar en cada corrida.

## Configuración (`.env`)

| Variable                                                    | Defecto                     | Descripción                                       |
| ----------------------------------------------------------- | --------------------------- | ------------------------------------------------- |
| `BASE_URL`                                                  | `https://www.saucedemo.com` | Sitio bajo prueba (https; http solo en localhost) |
| `SAUCE_VALID_USER` / `SAUCE_LOCKED_USER` / `SAUCE_PASSWORD` | usuarios demo               | Credenciales de prueba                            |
| `QA_HEADLESS`                                               | `true`                      | Navegador sin interfaz                            |
| `QA_TIMEOUT_MS`                                             | `15000`                     | Timeout por acción                                |
| `QA_MAX_RUNS`                                               | `500`                       | Ejecuciones conservadas en `runs.json`            |
| `QA_HOME`                                                   | directorio actual           | Raíz de `artifacts/` y `docs/`                    |

## Seguridad

- Secretos fuera de `repr`/logs; `.env` ignorado por git.
- Visor: escucha solo en loopback, valida cabecera `Host`, CSP estricta, `nosniff`, solo sirve capturas `.png` de `artifacts/`.
- Datos del historial y del sitio probado se escapan al renderizar y se sanean antes de escribirse en el markdown.
- Escrituras atómicas; un `runs.json` corrupto se aparta (`runs.json.corrupt-*`) en vez de sobrescribirse.

## Calidad

```bash
ruff check src tests && ruff format --check src tests
mypy
pytest                # unitarios (rápidos, sin red)
pytest -m e2e         # corrida real contra SauceDemo (requiere red y Chromium)
```
