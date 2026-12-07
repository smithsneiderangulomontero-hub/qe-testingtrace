# qe-testingtrace · TestSmeil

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

## Qué hace

1. **Inspecciona** `BASE_URL` con Playwright: formulario de login y, con una sesión válida, las capacidades reales del sitio (`login`, `inventory`, `sort`, `cart`, `checkout`, `logout`).
2. **Genera los casos** BDD/Gherkin *happy path* y *unhappy path* solo para las capacidades descubiertas; las demás se registran como omitidas.
3. **Prioriza por riesgo** y ejecuta los casos en paralelo (`QA_WORKERS`), cada uno en un contexto de navegador aislado; los de mayor riesgo arrancan primero.
4. **Mide la cobertura basada en riesgo** y genera el **informe ejecutivo**.
5. **Registra la observabilidad** en un log JSON Lines ligero (eventos, pasos y señales del navegador) que TestSmeil muestra en **Logs**.

| Capacidad | Happy path | Unhappy path |
|---|---|---|
| login | SD-POS-01 login válido | SD-NEG-01 bloqueado · 02 password inválida · 03 vacío · 04 usuario inexistente · 05 ruta protegida sin sesión |
| inventory | SD-POS-06 catálogo con nombre y precio | |
| sort | SD-POS-02 orden por precio | |
| cart | SD-POS-03 añadir al carrito | |
| checkout | SD-POS-04 compra completa | SD-NEG-06 checkout sin datos |
| logout | SD-POS-05 cierre de sesión | |

## Rendimiento

Medido contra saucedemo.com con los 12 casos (8 núcleos), mediana de 3 corridas:

| Configuración | Tiempo |
|---|---|
| Secuencial (`QA_WORKERS=1`) | ~7,5 s |
| 2 workers | ~5,3 s |
| **3 workers (por defecto)** | **~4,0 s** |
| 4 workers | ~3,8 s |

Más de 4 workers no mejora: el tiempo fijo (arrancar el navegador, inspeccionar y descubrir) domina. Playwright síncrono no es seguro entre hilos, así que cada worker abre su propio navegador (~150 MB cada uno). `QA_REUSE_SESSION=true` ahorra solo ~0,1 s en total, por eso está desactivado por defecto.

## Matriz de riesgo y quality gate

El riesgo se muestra como una matriz 3×3 de **Impacto × Probabilidad de fallo** (Overview, detalle de cada run e informe ejecutivo):

- **Impacto:** prioridad de negocio del caso (1 → Alto, 2 → Medio, 3 → Bajo).
- **Probabilidad:** historial reciente del caso (últimas 10 ejecuciones). Último resultado fallido o ≥ 30 % de fallos → Alta; algún fallo → Media; sin datos → Media; ≥ 3 ejecuciones seguidas correctas → Baja.
- **Zona** (producto de ambos): `critica` (≥ 6), `vigilar` (3–4), `bajo` (≤ 2). Cada zona sugiere una estrategia: crítica = ejecutar en cada cambio y bloquear el release si falla; vigilar = en cada release o nightly; bajo = muestreo.
- **Quality gate:** `GO` si no hay fallos en zona crítica, `NO-GO` si hay alguno, `PENDIENTE` si hay casos críticos sin ejecutar.

La puntuación 1–100 sigue decidiendo el **orden de ejecución**; la matriz es la vista de gestión. La tabla de **Test Cases** permite filtrar por zona.

## Cobertura basada en riesgo

Cada caso tiene riesgo `ALTO ≥ 75`, `MEDIO ≥ 50`, `BAJO` (1–100). El informe calcula:

- **Cobertura ponderada por riesgo:** suma de puntuaciones de los casos aprobados / suma total. Un fallo en un caso ALTO pesa mucho más que uno BAJO.
- **Capacidades cubiertas:** capacidades descubiertas con al menos un caso, y cuáles están verificadas sin fallos. Una capacidad descubierta sin casos aparece como **brecha**.
- Desglose por **nivel de riesgo**, **capacidad** y **tipo** (happy/unhappy), más la lista de **riesgos abiertos** (casos fallidos ordenados por riesgo).

## TestSmeil: consola local tipo TestRail

```bash
qe-testingtrace serve            # http://127.0.0.1:8765  (--port para cambiarlo)
```

Servidor local de solo lectura, con auto-actualización cuando termina una corrida:

| Página | Qué muestra |
|---|---|
| **Overview** (`/`) | Nº de casos y runs, último run, cobertura por riesgo, riesgos abiertos; tortas (último run, estado de los casos, por tipo, por riesgo), tendencia de éxito y runs recientes con barra de progreso |
| **Test Cases** (`/cases`) | Catálogo con filtros (texto, capacidad, tipo, riesgo, estado). Los casos definidos que aún no corrieron aparecen como `UNTESTED` |
| **Detalle de caso** (`/cases/<ID>`) | Gherkin, último resultado, traza de pasos, evidencia e historial en todos los runs |
| **Test Runs** (`/runs`) | Todas las ejecuciones con barra de progreso apilada y % de éxito |
| **Detalle de run** (`/runs/<id>`) | Torta, progreso, cobertura basada en riesgo y resultados con traza de pasos, señales del navegador y capturas |
| **Logs** (`/logs`) | Eventos del log JSON de un run (filtro «solo avisos y errores») |

El informe ejecutivo de la última ejecución se genera aparte en `artifacts/latest_executive_report.html`.

## Observabilidad: log JSON ligero

Cada corrida añade eventos a `artifacts/events.jsonl` (una línea JSON por evento, ~20 KB por corrida, rotación por tamaño con `QA_LOG_MAX_KB`):

| Evento | Contenido |
|---|---|
| `run.start` / `run.inspect` / `run.discovery` / `run.skipped` / `run.end` / `run.abort` | Ciclo de vida de la corrida, capacidades descubiertas y totales |
| `case.start` / `case.end` / `case.exception` | Por caso: riesgo, estado, duración en ms, detalle y captura |
| `step` | Cada paso Gherkin con estado y milisegundos |
| `browser.console_error` / `browser.page_error` / `browser.request_failed` / `browser.http_error` | Señales ligeras del navegador (URLs sin query string) |

```bash
tail -f artifacts/events.jsonl | jq -c .                         # en vivo
jq -c 'select(.level=="error")' artifacts/events.jsonl            # solo errores
```

Nunca se registran contraseñas; los textos se acotan a 500 caracteres. Además, el fallo de un caso guarda una captura `fail_*.png` en `artifacts/`.

**Traza de Playwright (opcional, pesada).** Está desactivada por defecto (`QA_TRACE_RUNS=0`). Para depurar a fondo, pon `QA_TRACE_RUNS=1`: se guardará en `artifacts/traces/<run_id>/<CASO>.zip` (~4 MB por corrida, solo se conserva la última) y se abre con `playwright show-trace <archivo>`.

## Arquitectura

```
src/qe_testingtrace/
├── domain/      Modelos, riesgo, cobertura y catálogo de escenarios (puro, sin I/O)
├── runner/      browser.py (Playwright, descubrimiento, trazas) · flows.py (un flujo por escenario) · service.py (corrida)
├── storage/     runs.json (atómico, con retención) · events.jsonl (observabilidad) · business_rules.md
├── reporting/   TestSmeil (páginas, gráficos, assets) + informe ejecutivo + componentes de cobertura/traza
├── web/         Servidor local de solo lectura con cabeceras de seguridad
├── settings.py  Configuración tipada y validada (.env + entorno)
└── cli.py       Comandos `run` y `serve`
```

Para añadir un caso: declara el `Scenario` en `domain/scenarios.py` y, si necesita un flujo nuevo, regístralo en `FLOWS` (`runner/flows.py`).

## Riesgo y aprendizaje

El riesgo combina riesgo base, prioridad, contexto (`login`, `locked`) y la **racha de fallos consecutivos** del caso (+5 por fallo, máx. +20), leída de `docs/business_rules.md` (`[caso:<case_key>]`). La racha se reinicia cuando el caso vuelve a pasar.

## Configuración (`.env`)

| Variable                                                    | Defecto                     | Descripción                                       |
| ----------------------------------------------------------- | --------------------------- | ------------------------------------------------- |
| `BASE_URL`                                                  | `https://www.saucedemo.com` | Sitio bajo prueba (https; http solo en localhost) |
| `SAUCE_VALID_USER` / `SAUCE_LOCKED_USER` / `SAUCE_PASSWORD` | usuarios demo               | Credenciales de prueba                            |
| `QA_HEADLESS`                                               | `true`                      | Navegador sin interfaz                            |
| `QA_TIMEOUT_MS`                                             | `15000`                     | Timeout por acción                                |
| `QA_MAX_RUNS`                                               | `500`                       | Ejecuciones conservadas en `runs.json`            |
| `QA_WORKERS` | `3` | Casos en paralelo (un navegador por worker). `1` = secuencial |
| `QA_REUSE_SESSION` | `false` | Reutiliza la sesión iniciada en el descubrimiento en los casos autenticados (solo en memoria) |
| `QA_TRACE_RUNS` | `0` | Trazas pesadas de Playwright: 0 = desactivadas; N = conserva las N últimas ejecuciones |
| `QA_LOG_MAX_KB` | `1024` | Tamaño máximo de `events.jsonl` antes de rotar (se conserva un archivo anterior) |
| `QA_HOME`                                                   | directorio actual           | Raíz de `artifacts/` y `docs/`                    |

## Seguridad

- Secretos fuera de `repr`/logs; `.env` ignorado por git.
- TestSmeil: escucha solo en loopback, valida cabecera `Host`, CSP sin scripts en línea (`script-src 'self'`), `nosniff`, solo sirve capturas `.png` de `artifacts/`.
- Datos del historial y del sitio probado se escapan al renderizar y se sanean antes de escribirse en el markdown.
- Escrituras atómicas; un `runs.json` corrupto se aparta (`runs.json.corrupt-*`) en vez de sobrescribirse.

## Calidad

```bash
ruff check src tests && ruff format --check src tests
mypy
pytest                # unitarios (rápidos, sin red)
pytest -m e2e         # corrida real de los 12 casos contra SauceDemo (requiere red y Chromium)
```
