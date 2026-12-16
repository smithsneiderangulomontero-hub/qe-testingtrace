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

### Comandos de ejecución por consola

Activa primero el entorno virtual (`source .venv/bin/activate`; en Windows `.venv\Scripts\activate`).

| Comando                                                 | Descripción                                                    |
| ------------------------------------------------------- | -------------------------------------------------------------- |
| `qe-testingtrace run`                                   | Ejecuta la corrida completa con la configuración de `.env`     |
| `qe-testingtrace run --headed`                          | Igual, con el navegador visible                                |
| `qe-testingtrace run --headless`                        | Fuerza modo sin interfaz (ignora `QA_HEADLESS`)                |
| `qe-testingtrace -v run`                                | Corrida con logs detallados (`-v` va **antes** del subcomando) |
| `qe-testingtrace serve`                                 | Levanta TestSmeil en `http://127.0.0.1:8765`                   |
| `qe-testingtrace serve --port 9000`                     | TestSmeil en otro puerto                                       |
| `qe-testingtrace serve --host 127.0.0.1 --port 9000`    | Define host y puerto (por defecto solo loopback)               |
| `qe-testingtrace --version`                             | Muestra la versión instalada                                   |
| `qe-testingtrace --help` / `qe-testingtrace run --help` | Ayuda general / del subcomando                                 |
| `python -m qe_testingtrace run`                         | Equivalente a `qe-testingtrace run` sin instalar el script     |

Códigos de salida de `run`: `0` todos aprobados · `1` hay casos fallidos · `2` error de configuración o ejecución abortada (útil en CI).

Las variables de `.env` se pueden sobrescribir por ejecución desde la consola (Linux/macOS):

```bash
BASE_URL=https://www.saucedemo.com qe-testingtrace run          # URL bajo prueba
QA_WORKERS=1 qe-testingtrace run                                # secuencial
QA_WORKERS=4 QA_TIMEOUT_MS=30000 qe-testingtrace run --headless # paralelo con más timeout
QA_TRACE_RUNS=1 qe-testingtrace run                             # con traza de Playwright
QA_EVIDENCE_RUNS=1 qe-testingtrace run                          # conserva capturas solo de la última corrida
QA_HOME=/ruta/de/trabajo qe-testingtrace run                    # otra raíz de artifacts/ y docs/
```

En PowerShell: `$env:BASE_URL="https://www.saucedemo.com"; qe-testingtrace run`.

Flujo típico de auditoría: `qe-testingtrace run` → `qe-testingtrace serve` → abrir `http://127.0.0.1:8765`.

## Qué hace

1. **Inspecciona** `BASE_URL` con Playwright: formulario de login y, con una sesión válida, las capacidades reales del sitio (`login`, `inventory`, `sort`, `cart`, `checkout`, `logout`).
2. **Genera los casos** BDD/Gherkin _happy path_ y _unhappy path_ solo para las capacidades descubiertas; las demás se registran como omitidas.
3. **Prioriza por riesgo** y ejecuta los casos en paralelo (`QA_WORKERS`), cada uno en un contexto de navegador aislado; los de mayor riesgo arrancan primero.
4. **Mide la cobertura basada en riesgo** y genera el **informe ejecutivo**.
5. **Registra la observabilidad** en un log JSON Lines ligero (eventos, pasos y señales del navegador) que TestSmeil muestra en **Logs**.

| Capacidad | Happy path                             | Unhappy path                                                                                                  |
| --------- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| login     | SD-POS-01 login válido                 | SD-NEG-01 bloqueado · 02 password inválida · 03 vacío · 04 usuario inexistente · 05 ruta protegida sin sesión |
| inventory | SD-POS-06 catálogo con nombre y precio |                                                                                                               |
| sort      | SD-POS-02 orden por precio             |                                                                                                               |
| cart      | SD-POS-03 añadir al carrito            |                                                                                                               |
| checkout  | SD-POS-04 compra completa              | SD-NEG-06 checkout sin datos                                                                                  |
| logout    | SD-POS-05 cierre de sesión             |                                                                                                               |

## Rendimiento

Medido contra saucedemo.com con los 12 casos (8 núcleos), mediana de 3 corridas:

| Configuración               | Tiempo     |
| --------------------------- | ---------- |
| Secuencial (`QA_WORKERS=1`) | ~7,5 s     |
| 2 workers                   | ~5,3 s     |
| **3 workers (por defecto)** | **~4,0 s** |
| 4 workers                   | ~3,8 s     |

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

| Página                              | Qué muestra                                                                                                                                                                                       |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Overview** (`/`)                  | Nº de casos y runs, último run, cobertura por riesgo, riesgos abiertos; tortas (último run, estado de los casos, por tipo, por riesgo), tendencia de éxito y runs recientes con barra de progreso |
| **Test Cases** (`/cases`)           | Catálogo con filtros (texto, capacidad, tipo, riesgo, estado). Los casos definidos que aún no corrieron aparecen como `UNTESTED`                                                                  |
| **Detalle de caso** (`/cases/<ID>`) | Gherkin, último resultado, traza de pasos, evidencia e historial en todos los runs                                                                                                                |
| **Test Runs** (`/runs`)             | Todas las ejecuciones con barra de progreso apilada y % de éxito                                                                                                                                  |
| **Detalle de run** (`/runs/<id>`)   | Torta, progreso, cobertura basada en riesgo y resultados con traza de pasos, señales del navegador y capturas                                                                                     |
| **Logs** (`/logs`)                  | Eventos del log JSON de un run (filtro «solo avisos y errores»)                                                                                                                                   |

El informe ejecutivo de la última ejecución se genera aparte en `artifacts/latest_executive_report.html`.

## Observabilidad: log JSON ligero

Cada corrida añade eventos a `artifacts/events.jsonl` (una línea JSON por evento, ~20 KB por corrida, rotación por tamaño con `QA_LOG_MAX_KB`):

| Evento                                                                                           | Contenido                                                       |
| ------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| `run.start` / `run.inspect` / `run.discovery` / `run.skipped` / `run.end` / `run.abort`          | Ciclo de vida de la corrida, capacidades descubiertas y totales |
| `case.start` / `case.end` / `case.exception`                                                     | Por caso: riesgo, estado, duración en ms, detalle y captura     |
| `step`                                                                                           | Cada paso Gherkin con estado y milisegundos                     |
| `browser.console_error` / `browser.page_error` / `browser.request_failed` / `browser.http_error` | Señales ligeras del navegador (URLs sin query string)           |

```bash
tail -f artifacts/events.jsonl | jq -c .                         # en vivo
jq -c 'select(.level=="error")' artifacts/events.jsonl            # solo errores
```

Nunca se registran contraseñas; los textos se acotan a 500 caracteres. Además, **cada caso guarda una captura de evidencia**, agrupada por corrida: `artifacts/evidence/<run_id>/<CASO>_PASSED.jpg` (o `_FAILED.jpg` si falla; JPEG calidad 70, ~30 % menos que PNG con la URL legible).

**Evidencias (capturas) y trazabilidad del entorno.** Las capturas de Playwright no incluyen la barra de direcciones del navegador, por lo que cada imagen se genera con un **banner superior** que muestra la **URL de prueba** (sin query string), el **caso**, el **estado** y la **fecha/hora** de la captura:

```
URL de prueba: https://www.saucedemo.com/checkout-complete.html  |  Caso: SD-POS-04  |  PASSED  |  2026-12-16 21:05:54 CET
```

Así, ante una auditoría, cada evidencia indica por sí sola contra qué entorno se ejecutó. La imagen se toma al terminar el caso, de modo que la URL es la de la última página visitada. El banner solo se superpone en la imagen guardada; no modifica el resultado de la prueba.

Las evidencias se ven como miniatura en la columna **Evidencia** del informe ejecutivo (`artifacts/latest_executive_report.html`; clic para ampliar y **✕ Cerrar** para volver) y en el detalle de cada caso/run de TestSmeil. En el informe ejecutivo las imágenes van **incrustadas (base64) en el propio HTML**: es un único archivo autocontenido (~90 KB por caso, ~1 MB en total), se puede enviar o archivar solo y las capturas se ven únicamente al abrirlo, sin depender de los `.png` ni de ninguna ruta.

**Retención y limpieza.** Solo se conservan las carpetas de evidencia de las `QA_EVIDENCE_RUNS` corridas más recientes (por defecto **5**, ~12 imágenes cada una). Al terminar cada corrida se borran las carpetas más antiguas y se quita la referencia a la imagen en `runs.json`; los resultados del historial se conservan. Con `QA_EVIDENCE_RUNS=0` no queda ninguna imagen en disco: las capturas solo existen dentro del informe HTML de la última corrida. La estructura queda así:

```
artifacts/
├── latest_executive_report.html     # autocontenido, con las capturas incrustadas
├── runs.json · events.jsonl
└── evidence/
   └── local_20261216_211632_d068/  # una carpeta por corrida
       ├── SD-POS-01_PASSED.jpg
       └── …
```

Para auditoría basta con conservar una copia de `latest_executive_report.html` fuera de `artifacts/`, porque la siguiente corrida lo sobrescribe. La URL base de la corrida (`BASE_URL`) también queda registrada en `run.start` de `artifacts/events.jsonl`.

**Traza de Playwright (opcional, pesada).** Está desactivada por defecto (`QA_TRACE_RUNS=0`). Para depurar a fondo, pon `QA_TRACE_RUNS=1`: se guardará en `artifacts/traces/<run_id>/<CASO>.zip` (~4 MB por corrida, solo se conserva la última) y se abre con `playwright show-trace <archivo>`.

## Arquitectura

```
src/qe_testingtrace/
├── domain/      Modelos, riesgo, cobertura y catálogo de escenarios (puro, sin I/O)
├── pages/       Page Objects: selectores y acciones por pantalla (login, inventory, cart, checkout) y `Ui`
├── components/  Piezas reutilizables entre páginas (Header, ProductList)
├── runner/      browser.py (Playwright, descubrimiento, capturas, trazas) · flows.py (pasos Gherkin y aserciones) · service.py (corrida)
├── storage/     runs.json (atómico, con retención) · events.jsonl (observabilidad) · business_rules.md
├── reporting/   TestSmeil (páginas, gráficos, assets) + informe ejecutivo + componentes de cobertura/traza
├── web/         Servidor local de solo lectura con cabeceras de seguridad
├── settings.py  Configuración tipada y validada (.env + entorno)
└── cli.py       Comandos `run` y `serve`
```

### Patrón Page Object (POM)

La capa de UI está separada en tres responsabilidades:

| Capa                                     | Dónde                   | Responsabilidad                                                                                                                                                                   |
| ---------------------------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Dónde está cada elemento y cómo se opera | `pages/`, `components/` | Selectores, acciones (`login()`, `add_first_product()`) y estados (`cart_badge_text()`). **Sin aserciones de negocio** y sin importar `Scenario`, `StepRecorder` ni `CheckFailed` |
| Qué se verifica y cómo se narra          | `runner/flows.py`       | Pasos Gherkin, aserciones (`CheckFailed`) y detalle del resultado. **Sin selectores**: recibe un `Ui` (`ui.login`, `ui.inventory`, `ui.cart`, `ui.checkout`, `ui.header`)         |
| Qué casos existen                        | `domain/scenarios.py`   | Catálogo con Gherkin, riesgo y prioridad                                                                                                                                          |

Convenciones:

- Las acciones que cambian de pantalla devuelven la siguiente página (`LoginPage.login()` devuelve `InventoryPage`).
- `login_as(ui, scenario, rec)` es la tarea reutilizable de login y aprovecha la sesión guardada si existe.
- El descubrimiento de capacidades (`browser.discover_features`) también usa las páginas.
- Los textos de los pasos Gherkin y del detalle no se modifican, para que el historial y el informe sigan siendo comparables.

### Para añadir un caso

1. Declara el `Scenario` en `domain/scenarios.py` (Gherkin, riesgo, prioridad y el nombre del flujo).
2. Si el flujo ya existe en `FLOWS`, no hay nada más que hacer.
3. Si necesita un flujo nuevo, escribe la función en `runner/flows.py` (solo pasos y aserciones) y regístrala en `FLOWS`; añádela también a `AUTHENTICATED_FLOWS` si parte de una sesión iniciada.
4. Si hace falta un elemento o acción nuevos, añade el selector y el método a la página o componente correspondiente en `pages/` o `components/`, nunca en el flujo.
5. Cubre la página o componente nuevo con un test en `tests/test_pages.py` (HTML falso, sin red).

## Riesgo y aprendizaje

El riesgo combina riesgo base, prioridad, contexto (`login`, `locked`) y la **racha de fallos consecutivos** del caso (+5 por fallo, máx. +20), leída de `docs/business_rules.md` (`[caso:<case_key>]`). La racha se reinicia cuando el caso vuelve a pasar.

## Configuración (`.env`)

| Variable                                                    | Defecto                     | Descripción                                                                                                          |
| ----------------------------------------------------------- | --------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `BASE_URL`                                                  | `https://www.saucedemo.com` | Sitio bajo prueba (https; http solo en localhost)                                                                    |
| `SAUCE_VALID_USER` / `SAUCE_LOCKED_USER` / `SAUCE_PASSWORD` | usuarios demo               | Credenciales de prueba                                                                                               |
| `QA_HEADLESS`                                               | `true`                      | Navegador sin interfaz                                                                                               |
| `QA_TIMEOUT_MS`                                             | `15000`                     | Timeout por acción                                                                                                   |
| `QA_MAX_RUNS`                                               | `500`                       | Ejecuciones conservadas en `runs.json`                                                                               |
| `QA_WORKERS`                                                | `3`                         | Casos en paralelo (un navegador por worker). `1` = secuencial                                                        |
| `QA_REUSE_SESSION`                                          | `false`                     | Reutiliza la sesión iniciada en el descubrimiento en los casos autenticados (solo en memoria)                        |
| `QA_TRACE_RUNS`                                             | `0`                         | Trazas pesadas de Playwright: 0 = desactivadas; N = conserva las N últimas ejecuciones                               |
| `QA_EVIDENCE_RUNS`                                          | `5`                         | Corridas cuyas capturas se conservan en `artifacts/evidence/`. `0` = ninguna en disco (solo dentro del informe HTML) |
| `QA_LOG_MAX_KB`                                             | `1024`                      | Tamaño máximo de `events.jsonl` antes de rotar (se conserva un archivo anterior)                                     |
| `QA_HOME`                                                   | directorio actual           | Raíz de `artifacts/` y `docs/`                                                                                       |

## Seguridad

- Secretos fuera de `repr`/logs; `.env` ignorado por git.
- TestSmeil: escucha solo en loopback, valida cabecera `Host`, CSP sin scripts en línea (`script-src 'self'`), `nosniff`, solo sirve capturas `.png`/`.jpg` de `artifacts/evidence/<run_id>/` (sin subrutas ni otros tipos).
- Datos del historial y del sitio probado se escapan al renderizar y se sanean antes de escribirse en el markdown.
- Escrituras atómicas; un `runs.json` corrupto se aparta (`runs.json.corrupt-*`) en vez de sobrescribirse.

## Calidad

```bash
ruff check src tests && ruff format --check src tests
mypy
pytest                # unitarios (rápidos, sin red)
pytest -m e2e         # corrida real de los 12 casos contra SauceDemo (requiere red y Chromium)
pytest -m ui          # tests pytest-playwright sobre los mismos Page Objects (requiere red)
pytest -m ui --risk alto   # solo los de riesgo alto (alto, medio o bajo)
```

### Capa pytest-playwright (`tests/ui/`)

Segunda forma de ejecutar la UI, sobre las **mismas páginas** (`pages/`, `components/`) que usa el runner:

- **Fixtures** (`tests/ui/conftest.py`): `ui` (las páginas de la pestaña actual) y `logged_in` (catálogo con la sesión iniciada). El navegador y el contexto los aporta `pytest-playwright`, por lo que también valen `--headed` y `--browser`.
- **Evidencia automática**: tras cada test se guarda `artifacts/pytest_evidence/<test>_PASSED|FAILED.jpg`, con el mismo banner de URL que el runner (comparten `capture_evidence`).
- **Riesgo**: `@pytest.mark.risk("alto" | "medio" | "bajo")` ordena la ejecución de mayor a menor riesgo; `--risk alto` descarta los de menor riesgo.
- Los tests con `ui` no corren en `pytest` por defecto (usan red), igual que `e2e`.

Esta capa aún no alimenta `runs.json`, el informe ejecutivo ni TestSmeil: es una vía de ejecución complementaria al runner `qe-testingtrace run`.
