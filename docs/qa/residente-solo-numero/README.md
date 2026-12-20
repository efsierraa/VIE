# Nueva visita del residente: solo número

Antes, si el residente escribía el número del documento en **Nueva visita**, la app le exigía escanear el código o tomar una foto de soporte. El residente normalmente no tiene el documento físico del visitante, solo su número, así que ese requisito bloqueaba el flujo.

## Cambios

- `/api/visits` acepta número sin código ni foto para el residente: guarda `id_metodo=manual` como referencia para portería. Si el residente aporta un código o foto real, se valida y conserva como evidencia como antes.
- El componente de identificación admite `solo_numero`: muestra solo tipo de documento y número, con el número editable, sin botones de escaneo, cámara ni foto.
- La nueva visita explica: «Opcional: escribe el número del documento si lo tienes. No necesitas escanear ni tomar foto; portería puede verificar el documento al ingresar. Si no lo tienes, deja el campo vacío.»
- El frontend ya no bloquea el envío por falta de evidencia cuando hay número.

## QA

- 390×844 y 1100×900: el formulario muestra solo tipo y número; los botones de escanear y foto no aparecen; el número es editable; el pase se genera con un número sin evidencia (`antes-formulario-390.png`, `despues-pase-390.png`, `despues-pase-1100.png`).
- API: `test_visita_residente_acepta_solo_numero_como_referencia`; el HTML: `test_residente_ve_campo_solo_numero_sin_escanear_ni_foto`.
- Pruebas relacionadas (documentos, configuración de cámara, ediciones, sintaxis JS): 89 en verde.
