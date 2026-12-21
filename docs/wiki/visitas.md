**Idioma / Language:** Español | [English](visitas-en) | [Português](visitas-pt) | [Français](visitas-fr)

# Visitas QR

Módulo de control de visitantes: el residente genera un pase de un solo uso, portería lo valida y la administración supervisa el historial. El rol del visitante solo clasifica la visita; no concede permisos ni cambia el flujo del pase.

## Flujo

```mermaid
sequenceDiagram
  participant R as Residente
  participant V as Visitante
  participant G as Guarda
  participant A as Administración
  R->>R: Crea la visita y elige vigencia
  R-->>V: Comparte pase por WhatsApp (QR o código de barras y código corto)
  V->>G: Llega a portería
  G->>G: Escanea con lector USB o cámara, o digita el código corto (Entrada)
  G->>G: Segundo escaneo en modo Salida (opcional)
  A->>A: Supervisa y filtra en /admin/historial
```

## Estados

| Estado | Significado | Cómo llega | Qué se puede hacer |
|---|---|---|---|
| `pendiente` | Pase emitido, aún sin entrada. | Al crear la visita. | Entrar antes de `expires_at`; cancelar; reemitir o re-mostrar el pase; editar si es manual y tiene menos de 1 hora. |
| `dentro` | El visitante ingresó. | Entrada registrada. | Marcar salida; re-mostrar o reemitir el pase; editar si es manual y tiene menos de 1 hora. |
| `finalizada` | La visita terminó. | Salida marcada o salida automática al vencer. | Solo consultar; queda congelada. |
| `cancelada` | La visita no se usó. | Cancelación de una visita `pendiente`. | Solo consultar; queda congelada. |

Una visita `dentro` cuyo pase vence pasa a `finalizada` automáticamente, con hora de salida igual a la expiración y la nota «salida automática». Los estados terminales (`finalizada` y `cancelada`) se purgan a los 12 meses; `pendiente` y `dentro` no se purgan.

## Crear y compartir el pase

El residente crea la visita en `/residente` con estos requisitos:

- Nombres y apellidos del visitante separados, asunto y **celular del visitante obligatorio**: debe ser un móvil con WhatsApp, porque es el canal del pase.
- Rol del visitante: Visitante, Amigo o familiar, Domiciliario o mensajero, Trabajador o técnico, Servicio doméstico, Proveedor, Salud o cuidador, Paseador de mascotas u **Otro**. Con «Otro» el campo **Especifica el rol** es obligatorio, acepta hasta 60 caracteres y se guarda como detalle.
- Identificación opcional: tipo de documento y número. En la nueva visita del residente el número puede quedar como referencia manual (`manual`) sin pedir código ni foto. Ver [Documentos de identidad](documentos-de-identidad).
- Vigencia: 1, 2, 4, 8, 12 o 24 horas; visitas extendidas de 2, 7, 15 o 30 días para familia de visita o remodelaciones.

El pase se comparte por WhatsApp con imagen y texto, e incluye un **código corto de 6 caracteres** y un QR o código de barras según el formato del conjunto. El pase se puede re-mostrar mientras la visita esté `pendiente` (vigente) o `dentro`; una visita `pendiente` vencida responde «Pase expirado».

### Formato del código

- El **código de barras** Code128 es el predeterminado. Lleva `CODIGO-TIMESTAMP` y es una alternativa válida para digitar o escanear.
- Solo la **administración del conjunto** puede elegir entre **código de barras** y **QR** en **Mi perfil** (`/cuenta`). El QR lleva un token firmado con HMAC. El formato se guarda en el conjunto y aplica a todos los pases que se crean, reemiten, comparten o descargan, sin importar el rol.
- Los visores de portería aceptan siempre ambos formatos sin importar la configuración actual: QR con la cámara y código de barras con lector USB o cámara.

## Registrar entrada y salida

En `/guarda` el guarda elige el modo **Entrada** o **Salida** y usa el lector USB (predeterminado), la cámara o el código corto digitado.

- **Pendiente + entrada:** pasa a `dentro` y guarda la hora y el guarda de entrada. Si el pase ya venció responde «Pase expirado». Si se intenta salida antes de entrar: «El visitante aún no ha ingresado».
- **Dentro + salida:** pasa a `finalizada`, guarda la hora y el guarda de salida y muestra la duración. Si se intenta una nueva entrada: «El visitante ya ingresó; usa el modo salida».
- **Finalizada o cancelada:** se rechaza el escaneo («Visita ya finalizada» o «Visita cancelada»).
- **Lector USB:** lee pases de visita y reclamos de paquete; reconoce código corto, código de barras con marca de tiempo y el token QR. Si la cámara está abierta, se detiene al recibir la lectura.
- **Cámara:** al leer un código válido se cierra y el resultado queda a la vista. Si el servidor rechaza el código (4xx), la cámara se cierra y el error queda a la vista; solo un fallo de red o del servidor (5xx) la deja abierta para reintentar.

Las visitas activas (`pendiente` y `dentro`) se consultan en `/guarda` con buscador y paginación.

## Ingreso manual en portería

El guarda registra ingresos manuales desde `/guarda`:

- Nombres y apellidos, asunto, celular del visitante obligatorio (móvil con WhatsApp), rol del visitante y torre y apartamento de destino.
- Identificación con tipo de documento. Sin código legible del documento, la foto de soporte es obligatoria; el número digitado solo no basta. El cotejo con firma aplica a evidencias capturadas en portería o administración.
- El guarda puede editar sus propios ingresos manuales mientras estén `pendiente` o `dentro` y dentro de la primera hora. Una visita manual con salida registrada o cancelada queda congelada y no se puede editar.
- En visitas históricas sin celular, el número sigue consultable y se puede completar al editar una visita activa.

## Administración e historial

En `/admin/historial` → **Ingresos**, administración filtra por fecha, estado, texto o torre y exporta a Excel. Puede:

- Reemitir el pase de visitas `pendiente` o `dentro` con envío por WhatsApp y descarga desde una sola tarjeta.
- Editar ingresos manuales con las mismas reglas de identidad; el control de ediciones registra qué cambió, quién y cuándo.
- Consultar el rol legible del visitante en tablas y Excel.

Los formularios, pases, filtros y exportación de visitas usan las etiquetas configuradas para torre y apartamento. Si el conjunto no usa torre, los formularios ocultan el campo de torre y las visitas nuevas se registran solo con apartamento; las visitas históricas conservan y muestran su torre cuando existe. Ver [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).

Detalles técnicos para desarrollo: [`docs/roles-visitante.md`](https://github.com/efsierraa/VIE/blob/main/docs/roles-visitante.md), [`docs/codigos-generados.md`](https://github.com/efsierraa/VIE/blob/main/docs/codigos-generados.md) y [`docs/escaneo-barras.md`](https://github.com/efsierraa/VIE/blob/main/docs/escaneo-barras.md).
