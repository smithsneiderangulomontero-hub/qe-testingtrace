# Reglas de Negocio Aprendidas (QA Local Knowledge Base)

Este archivo se actualiza automáticamente tras cada ejecución para acumular conocimiento operativo y patrones de fallo entre corridas.

## Reglas Base

- **BR-01 (Authentication):** A valid user must reach the inventory page without errors; a locked user must receive an explicit locked-out error without accessing protected views.
- **BR-02 (Form Validation):** Submitting empty required fields or invalid credentials must block navigation and display a clear error message.
- **BR-03 (Risk & Evidence):** Any failed case or runtime exception must capture visual evidence (`artifacts/fail_*.png`) and be prioritized in subsequent risk-based runs.

## Reglas Aprendidas por Ejecución
