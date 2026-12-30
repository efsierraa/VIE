---
name: optimizar-tests
description: "Ejecuta la pasada obligatoria de optimización de la suite de pytest al final de cada PR de VIE: mide duraciones, clasifica el cuello de botella, aplica un cambio a la vez y reporta el antes y el después sin debilitar la cobertura."
license: MIT
metadata:
  version: "0.1.0"
---

# Optimizar tests

Se usa al final de cada PR, cuando el cambio funcional ya está implementado y verificado
y antes de pedir revisión humana. El objetivo es reducir el tiempo de `pytest` sin
quitar aserciones, sin omitir pruebas y sin volver inestable la suite.

## Ciclo

1. **Medir la línea base.** Desde la raíz del repo:

   ```bash
   python -m pytest -q --durations=20 --durations-min=0.5
   ```

   Guarda el tiempo total y las entradas más lentas. Si la suite es grande, redirige la
   salida a un archivo temporal fuera del repo; no dejes archivos de medición versionados.

2. **Clasificar el top de duraciones.**

   | Señal | Causa probable | Revisa |
   | --- | --- | --- |
   | `setup` alto y repetido | fixture costoso con scope `function` | `tests/conftest.py` y fixtures de cada archivo |
   | `setup` alto una sola vez | inicialización de sesión o base de datos | `database`, imports pesados, código de arranque |
   | `call` alto con E/S | base de datos, SMTP, HTTP, disco, subprocesos | mocks deterministas, `monkeypatch`, fixtures compartidos |
   | `call` alto con esperas | `time.sleep` o reintentos reales | `freezegun` o sustituir la espera por un reloj controlado |
   | `call` alto repetido | cómputo redundante o datos recreados por prueba | parametrización, alcance mayor, datos de sesión |
   | `teardown` alto | limpieza de tablas, borrado de archivos, red | rollback de transacción, limpieza acotada |

3. **Aplicar un solo cambio.** Opciones permitidas, en orden de preferencia:

   - subir `scope` a `module` o `session` de un fixture inmutable que no comparta estado
     mutable entre pruebas;
   - quitar `autouse=True` de un fixture que no todas las pruebas necesitan, o acotar su
     alcance;
   - envolver cada prueba en una transacción con rollback en lugar de recrear tablas o
     hacer `DELETE`/`TRUNCATE` entre pruebas;
   - sustituir llamadas externas y esperas reales por dobles deterministas con
     `monkeypatch`/`mocker` y reloj controlado;
   - marcar como `slow` pruebas de integración para seleccionarlas en local
     (`-m "not slow"`), sin excluirlas del CI.

4. **Repetir y verificar.**

   ```bash
   python -m pytest -q --durations=20 --durations-min=0.5
   python -m pytest -q
   ```

   La suite completa debe pasar en SQLite. Si el entorno tiene PostgreSQL de pruebas
   (`VIE_TEST_DATABASE_URL` y `VIE_TEST_DB_RESET=1`), repite contra PostgreSQL. Correr la
   suite dos veces si hace falta comprobar que no aparecen fallos intermitentes.
   `pytest-xdist` (`-n auto`) solo se usa si cada worker tiene su propia
   base de datos y su propio estado aislado; en este repo los tests comparten
   `test_vie.db` en SQLite y el esquema de PostgreSQL, así que no está habilitado por
   defecto y no se agrega sin un issue que defina ese aislamiento.

5. **Reportar en la PR.** En la sección **Optimización de tests** escribe:

   - tiempo total base y comando usado;
   - tiempo total final y comando usado;
   - archivos y cambios aplicados;
   - pruebas ejecutadas y resultado;
   - si no hubo una mejora segura, la línea base y el motivo.

## Límites

- No borres ni comentes pruebas para acelerar la suite; no cambies una aserción por una
  más débil; no añadas `skip` ni `xfail` sin justificarlo en la PR.
- No cambies el comportamiento de producción durante esta pasada. Si el cuello de botella
  está en `app/`, abre un issue y una PR aparte.
- No agregues `pytest-xdist`, `pytest-testmon`, `pytest-cov` ni otro plugin sin actualizar
  `pyproject.toml` (y regenerar `uv.lock`), justificar la dependencia en el issue/PR y verificar CI.
- `--lf`, `--testmon`, `-x` y `-m` sirven para iterar en local; la verificación final y el
  CI siguen ejecutando la suite completa.
- Si la corrida no se puede completar en el entorno local, dilo en la PR con el tiempo
  medido hasta donde llegó y la salida relevante; no inventes tiempos.
- El detalle de la regla vive en `AGENTS.md`, sección «Optimización de tests al final de
  cada PR».
