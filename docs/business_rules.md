# Reglas de Negocio Aprendidas (QA Local Knowledge Base)

Este archivo se actualiza automáticamente tras cada ejecución para acumular conocimiento operativo y patrones de fallo entre corridas.

## Reglas Base

- **BR-01 (Authentication):** A valid user must reach the inventory page without errors; a locked user must receive an explicit locked-out error without accessing protected views.
- **BR-02 (Form Validation):** Submitting empty required fields or invalid credentials must block navigation and display a clear error message.
- **BR-03 (Risk & Evidence):** Any failed case or runtime exception must capture visual evidence (`artifacts/fail_*.png`) and be prioritized in subsequent risk-based runs.

## Reglas Aprendidas por Ejecución
- [local_20261207_230323_de37] Validado en SD-NEG-05 (SD-NEG-05 Protected inventory page requires an active session) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-neg-05]
- [local_20261207_230323_de37] Validado en SD-POS-01 (SD-POS-01 Valid login redirects to inventory) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-pos-01]
- [local_20261207_230323_de37] Validado en SD-NEG-01 (SD-NEG-01 Locked user sees error message) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-neg-01]
- [local_20261207_230323_de37] Validado en SD-POS-03 (SD-POS-03 Add product to cart updates the cart badge) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-pos-03]
- [local_20261207_230323_de37] Validado en SD-NEG-02 (SD-NEG-02 Invalid password rejects login) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-neg-02]
- [local_20261207_230323_de37] Validado en SD-POS-05 (SD-POS-05 Logout returns to the login page) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-pos-05]
- [local_20261207_230323_de37] Validado en SD-NEG-03 (SD-NEG-03 Empty credentials show required username error) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-neg-03]
- [local_20261207_230323_de37] Validado en SD-POS-06 (SD-POS-06 Inventory lists products with name and price) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-pos-06]
- [local_20261207_230323_de37] Validado en SD-NEG-04 (SD-NEG-04 Non-existent user shows authentication error) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-neg-04]
- [local_20261207_230323_de37] Validado en SD-POS-02 (SD-POS-02 Sort products by price low to high) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-pos-02]
- [local_20261207_230403_a669] Validado en SD-POS-04 (SD-POS-04 Complete purchase shows order confirmation) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-pos-04]
- [local_20261207_230403_a669] Validado en SD-NEG-06 (SD-NEG-06 Checkout without customer data shows validation error) sobre https://www.saucedemo.com: comportamiento estable confirmado. [caso:sd-neg-06]
