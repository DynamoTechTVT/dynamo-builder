---
name: forms-pdf-builder
description: Use when designing or building a custom PDF for a DynamoForms (forms-dynamo) form — the "Plantillas PDF" tab of the form editor (generic layout or overlay over a base PDF), the overlay JSON ({version, overlays[]} with text/image overlays, value sources, repeater offsets), preparing a branded base PDF (client letterhead, palette, static labels), and wiring it to an email notification with include_pdf/pdf_template_id. Covers the MCP tools that now manage templates (forms_list/create/update_pdf_template, forms_begin/finish_pdf_template_upload for the base PDF, forms_update_custom_notification for pdf_template_id/subject/body), what is still UI-only (creating a notification, include_pdf, Preview), the verified overlay JSON shape and editor properties, the coordinate system, how repeaters and fixed "slot" groups map to a fixed-position PDF, and the playbook to reproduce a client's paper format. For a zero-context agent that must deliver a client-branded PDF of a form response.
---

# forms-pdf-builder — PDF personalizado de un formulario de DynamoForms

Playbook **general y para cualquier cliente**, pensado para un agente que no conoce este repo. Explica cómo pasar el formato en papel o Word de un cliente (membrete, logo, paleta y tabla) a una **plantilla PDF de DynamoForms**. Ese PDF se adjunta a las notificaciones del formulario.

Complementa a `forms-builder` §4.4 (notificaciones) y §4.5 (PDF). **No** cubre el diseño del formulario en sí ni los tableros (`analytics-builder`).

> **Regla de oro:** lo que no esté marcado `[verificado]` en esta skill se construye **una vez en la UI** y se lee (JSON del editor o el PDF de "Preview"). Nunca se inventa un shape ni una propiedad. Desde forms-mcp 1.41.1 (verificado en el schema de las tools el 2026-10-07) las plantillas PDF **sí se gestionan por MCP**; la UI sigue sirviendo para el editor visual y el Preview.

---

## 0. Superficie y gaps

| Qué | Dónde | Estado |
|---|---|---|
| Listar plantillas (con cuántas notificaciones usan cada una) | `forms_list_pdf_templates({ form_id, include_inactive? })` | MCP ✅ |
| Crear una plantilla | `forms_create_pdf_template({ form_id, name, template_type: "generic"\|"overlay", overlay_config?, field_visibility?, pdf_storage_path?, is_default? })`. `overlay` **exige** `pdf_storage_path`; `generic` lo prohíbe | MCP ✅ `[verificado en el schema, 2026-10-07]` |
| Subir el PDF base | `forms_begin_pdf_template_upload({ form_id, size_bytes, name })` → PUT del archivo al `upload_url` (headers `x-ms-blob-type: BlockBlob`, `Content-Type: application/pdf`) → `forms_finish_pdf_template_upload({ template_id, storage_path, expected_size_bytes })`. Sin `template_id` **crea** la plantilla overlay (queda inactiva hasta el finish); con `template_id` **reemplaza** el PDF de una existente | MCP ✅. El SAS es una credencial: no lo repitas. Requiere salida a `*.blob.core.windows.net` |
| Editar overlays, visibilidad, nombre, activo, default | `forms_update_pdf_template({ template_id, patch })` — PATCH; `template_type` no es editable | MCP ✅. Sin delete físico: baja = `is_active:false` |
| Editor visual y JSON manual | UI: modal de la plantilla → **Abrir editor visual** o **Ver / editar JSON manualmente** | UI; útil para ubicar coordenadas a ojo |
| Previsualizar | Botón **Preview**: descarga un PDF con **datos ficticios** ("Texto de ejemplo", "Opción seleccionada") | UI-only |
| Persistir (solo en la UI) | Los cambios hechos en la UI quedan **en memoria** hasta **Guardar** en la barra superior del formulario (modo edición). Las tools MCP escriben directo | ⚠️ En la UI, si no se guarda, se pierden |
| Asignar la plantilla a un correo | `forms_update_custom_notification({ notification_id, pdf_template_id })` (también `pdf_filename_template`, `subject`, `body_content`) | MCP ✅. **Crear** la notificación y prender `include_pdf` sigue siendo UI-only (`forms-builder` §4.4) |
| Diagnóstico de generación | `forms_list_notifications({ project_id, include_logs: true })` → `pdf_generation_status`, `pdf_error_detail` | MCP ✅ |
| Clonar | `forms_copy_form` copia las filas de plantilla pero **no** el PDF base en Storage (`pdf_storage_copies`) | Repará subiendo el base con `forms_begin_pdf_template_upload` + el `template_id` de la copia |

El `overlay_config` que aceptan las tools es `{ version: 1, overlays[] }` (máx 200) con
tres tipos: `text`, `image` y `shape` (`circle`/`cross`/`rect`/`check`, útil para marcar
casillas del formato del cliente). Cada overlay acepta `condition` opcional
(`equals`/`not_equals`/`contains`/`truthy`, combinables con `and`/`or`) y fuentes de
valor `literal`, `field`, `attachment`, `location` (`latlng`/`link`/`address`),
`submitter` (`name`/`email`) y `submitted_at` (`es`/`iso`). `[verificado en el schema de
la tool, 2026-10-07; el render de shape/condition no se probó aún con un PDF real]`

Cargar las tools: `ToolSearch({query: "forms_", max_results: 80})` y confirmar el ambiente con `dynamo_session_status({})` antes de tocar nada.

El PDF se genera **bajo demanda al enviar una notificación**. No hay tool para generarlo aparte.

---

## 1. Los dos tipos de plantilla `[verificado 2026-09-18]`

Todo formulario nace con **"PDF estándar"** (genérica, Default). **Nueva plantilla** ofrece dos tipos:

| Tipo | Qué hace | Úsalo cuando | Límites observados |
|---|---|---|---|
| **Genérica** | Layout automático con el contenido del formulario. Permite elegir qué campos mostrar (`field_visibility`). | Basta un comprobante limpio, sin formato del cliente | Tamaño **A4**. Cabecera y pie con el logo del proyecto. **Un campo por renglón** (etiqueta encima, valor debajo). Sin tablas. En el Preview los grupos condicionales salen todos (un formulario con 15 "espacios" dio 9 páginas). Un `info_text` sale con su Markdown crudo (`*(texto)*`). |
| **Overlay** | Se sube un **PDF base** (hasta 10 MB) y encima se "pintan" valores en posiciones fijas | Hay que reproducir un formato del cliente (membrete, tabla, firmas) | Posiciones fijas. Todas las páginas del base salen siempre. Solo texto e imagen, sin negrita. Hoy imprime values crudos en selects, radios y users (§2.3). |

Pendiente de verificar: si la genérica, con una respuesta **real**, oculta los grupos no visibles.

---

## 2. Overlay: editor y JSON

### 2.1 Editor visual `[verificado 2026-09-18]`

Barra superior: navegación de páginas del PDF base, tipo de overlay (**Texto** | **Imagen**) y **Agregar overlay** (luego se hace clic en el PDF). Panel derecho **Propiedades**:

| Propiedad | Nota |
|---|---|
| X / Y (pt) | Puntos PDF. **Origen abajo-izquierda**: en carta (612 × 792 pt), `y≈750` es arriba |
| Página | Página del PDF base (desde 1) |
| Fuente de valor | **Campo del formulario** · **Texto fijo** · **Remitente** · **Fecha de envío** · **Adjunto** · **Ubicación** |
| Campo | Si la fuente es "Campo del formulario": lista de componentes por **label** |
| Tamaño fuente | pt |
| Ancho máx (pt) | Salto de línea por ancho |
| Caracteres por línea | Salto por caracteres; **tiene prioridad** sobre el ancho máx |
| Color | HEX |
| **Repetir por grupo** | Grupo repetidor, ΔX, ΔY, ΔPág, **Inicio**, **Máx instancias** ("Auto"). Cada instancia se desplaza (ΔX, ΔY) y/o salta de página (ΔPág) |

**No se vio** control de negrita, de familia tipográfica ni de alineación. Todo lo que necesite estilo (títulos, etiquetas, barras de color, encabezados de tabla) va **impreso en el PDF base**.

### 2.2 Shape del JSON `[verificado 2026-09-18, leído del editor]`

```json
{
  "version": 1,
  "overlays": [
    { "id": "t1", "type": "text", "page": 1, "x": 54, "y": 646,
      "value": { "source": "field", "fieldId": "comp-numero" },
      "fontSize": 9.5, "color": "#222222", "maxWidth": 200, "maxCharsPerLine": 40 },
    { "id": "t2", "type": "text", "page": 1, "x": 54, "y": 700,
      "value": { "source": "literal", "value": "Texto fijo" }, "fontSize": 12, "color": "#144D85" },
    { "id": "t3", "type": "text", "page": 1, "x": 300, "y": 700,
      "value": { "source": "submitter", "attr": "name" }, "fontSize": 10, "color": "#222222" },
    { "id": "t4", "type": "text", "page": 1, "x": 58, "y": 471,
      "value": { "source": "field", "fieldId": "comp-item-nombre" }, "fontSize": 8.5, "color": "#222222",
      "repeater": { "groupId": "group-items", "offsetX": 0, "offsetY": -15, "offsetPage": 0, "maxInstances": 12 } },
    { "id": "i1", "type": "image", "page": 3, "x": 84, "y": 120,
      "value": { "source": "attachment", "fieldId": "comp-firma" }, "width": 150, "height": 50 }
  ]
}
```

| Pieza | Clave | Nota |
|---|---|---|
| Campo del formulario | `value: { source: "field", fieldId }` | |
| Texto fijo | `value: { source: "literal", value }` | |
| Remitente | `value: { source: "submitter", attr: "name" }` | Nombre de quien envió |
| Imagen (firma o foto) | `type: "image"`, `value: { source: "attachment", fieldId }`, `width`, `height` | **Firma verificada**: se pinta escalada a la caja |
| Ancho y caracteres | `maxWidth` (pt), `maxCharsPerLine` | `maxCharsPerLine` tiene prioridad; ambos hacen salto de línea |
| Repetidor | `repeater: { groupId, offsetX, offsetY, offsetPage, maxInstances? }` | "Inicio" = 1 es el default y **no se guarda**. La clave para otro inicio no se leyó |
| Coordenadas | `x`, `y` en pt | **Origen abajo-izquierda**; `y` es la **línea base** del texto y la **esquina inferior** de la imagen |

Sin leer todavía: `value` de *Fecha de envío*, *Adjunto* (en texto) y *Ubicación*, y la clave de "Inicio" distinto de 1.

### 2.3 Qué imprime cada tipo de campo `[verificado con una respuesta real, 2026-09-18]`

| Tipo | Imprime hoy | Nota |
|---|---|---|
| `text`, `textarea`, `auto_id`, `time` | El valor | ✅ |
| `info_text` visible | El texto persistido (ej. un dato del maestro) | ✅ Sirve para mostrar un label resuelto |
| `conditional` / `calculation` ocultos | Su valor | ✅ Persisten ocultos (`forms-builder` R14) |
| `select` (estático o `shared_resource`) | El **value**: NIT, id, cédula | ❌ No el label. Gap ops **#3982** |
| `radio` / `checkbox` | El **value** (`OPERATIVA`) | ❌ Gap #3982 |
| `user` | El **uuid** | ❌ Sin contorno desde el formulario. Gap #3982 |
| `role` | El id (inferido, no probado) | Gap #3982 |
| `date` | ISO `2026-09-18` | ❌ No respeta `dateFormat`. Gap #3982 |
| `signature` | La imagen, con overlay `image` | ✅ |
| Remitente (`submitter`) | Nombre del usuario | ✅ |

Mientras no salga #3982:
- Para un `select` de maestro: `info_text` **visible** con el label resuelto por `dynamicContent`, e imprimir ese.
- Para `radio`: usar values legibles ("Operativa") en formularios nuevos. Cambiarlos en uno con respuestas rompe filtros y datos.
- Para `user`: no hay contorno.

**Nombre del archivo adjunto:** hoy llega como `<response_id>.pdf`. No es configurable (gap ops **#3988**).

---

## 3. Mapear el formulario a un PDF de posiciones fijas

**Regla central:** el PDF base se imprime **completo siempre**. El overlay no oculta nada del base, pero un overlay cuyo valor está vacío no pinta nada. Para que lo **no usado no se vea** (filas de tabla, espacios, bloques), todo lo repetible debe salir del overlay, no del base.

| Estructura del formulario | Cómo llevarla al overlay |
|---|---|
| Campo suelto | Etiqueta impresa en el base + un overlay de valor |
| **Repetidor** (1–N filas) | En el base: solo la barra de sección y el encabezado de columnas, **sin franjas, grilla ni números**. Un overlay por columna con `repeater` (ΔY = alto de fila, `maxInstances` = filas que caben) |
| Repetidor con campos **condicionales por fila** (ej. "interno" → select; "externo" → texto) | Dos overlays en la misma celda, uno por campo; en cada fila solo uno tiene valor. ⚠️ En una prueba no se pintó la fila 2 de un campo cuyo array era `[null, "valor"]`. Verifica con 2+ filas mixtas antes de confiar |
| **"Espacios" numerados** (grupos `group-c1…cN`, no repetidores) | Un overlay por campo y espacio. Si está vacío no pinta, así que la fila no se ve. Para la columna "#": un `conditional` oculto por espacio (`"k"` si el campo principal no está vacío; `""` si no) e imprimir ese, en vez de números fijos en el base |
| Texto largo (`textarea`) | `maxCharsPerLine` + alto reservado. El overlay **no empuja** lo de abajo: si se pasa, se superpone. Ajusta el `maxLength` del formulario a la caja (≈ caracteres por línea × líneas) |
| Firmas | Overlay `image` con caja fija |
| Más filas de las que caben | Otra página del base con ΔPág, o limitar el repetidor (`repeaterMax`). Cada página del base sale siempre, aunque quede vacía: prefiere **limitar** antes que tener una página de continuación |

**Capacidad de referencia** (Helvetica, que es la fuente del overlay): ~4,6 pt por carácter a 9 pt. Ancho útil de carta con márgenes de 54 pt ≈ 504 pt ≈ 108 caracteres por línea a 9 pt. Interlineado ≈ 1,2 × tamaño.

---

## 4. Preparar el PDF base

1. Parte del **formato real del cliente** (Word o PDF) y de su **manual de marca**. Si discrepan (ej. un azul distinto), pregunta cuál manda.
2. Tamaño de página del formato del cliente (carta: 612 × 792 pt). Si hay membrete de página completa (imagen), úsalo de fondo en **todas** las páginas.
3. Imprime en el base lo estático: título, código y versión, etiquetas ("Fecha:"), barras de sección y encabezados de columnas, con la tipografía y los colores de marca. El overlay **no tiene negrita ni fuente propia**; lo que necesite estilo va en el base.
4. **Genera el base y el JSON con un script desde una sola definición de layout.** Así las X/Y del base y del JSON no se desalinean. Un generador en Python con `pymupdf` (fuentes TTF locales, `insert_image` para el membrete) puede escribir en la misma corrida:
   - el PDF base;
   - el JSON de overlays (convirtiendo `y` a origen abajo-izquierda);
   - un **preview local** que simule el overlay con datos de ejemplo.
5. Un solo PDF de ≤ 10 MB.
6. Si la fuente de marca no tiene licencia (ej. versiones *Trial*), usa una sustituta y dilo.

---

## 5. Playbook

1. Lee el schema del formulario (`forms_get_form`) y lista qué va en el PDF, con ids y tipos.
2. Lee el formato del cliente y fija con el responsable qué manda y de dónde sale cada dato (ej. "Elaborada por" = qué campo).
3. Elige el tipo: genérica si basta; overlay si hay que reproducir el formato.
4. Diseña con el generador (§4) y muestra el **preview local** al responsable **antes** de tocar Dynamo.
5. Ajusta el formulario a lo que el PDF exige, con aprobación y registrándolo:
   - `maxLength` según la caja;
   - `repeaterMax` según las filas;
   - `conditional` ocultos de numeración;
   - `info_text` visibles para labels.
6. Subí el base por MCP: `forms_begin_pdf_template_upload` (sin `template_id`, con `name`) → PUT → `forms_finish_pdf_template_upload`. Alternativa UI: *Plantillas PDF → Nueva plantilla → Overlay* → nombre → sube el base.
7. Cargá el JSON con `forms_update_pdf_template({ template_id, patch: { overlay_config } })` y releé con `forms_list_pdf_templates`. Alternativa UI: *Ver / editar JSON manualmente* → **Aplicar** → **Guardar** del formulario.
8. Reutilizá una notificación con *Adjunta PDF* y asignale la plantilla con `forms_update_custom_notification({ notification_id, pdf_template_id })`; si no existe ninguna con `include_pdf`, crearla es UI-only. `forms_list_custom_notifications` muestra `include_pdf` y `pdf_template_id`.
9. Envía una **respuesta real** con valores extremos (máximo de filas, textos al límite, filas mixtas) y revisa el PDF adjunto.
   - Si no llega: `forms_list_notifications({ project_id, include_logs: true })` → `pdf_generation_status`.
10. Reporta por DynamoSupport (skill `bugs-agent`) lo que el motor no hace. No lo tapes con contornos silenciosos.

---

## 6. Anti-patrones

- **Confiar en el Preview de la UI:** usa datos ficticios ("Opción seleccionada"), no muestra el value real de los selects ni la longitud real de los textos. La prueba es una notificación real.
- **Imprimir filas, números o grilla en el base para un repetidor:** salen siempre, aunque el formulario tenga 1 fila.
- **Cerrar sin "Guardar" del formulario:** la plantilla y el base quedan solo en memoria.
- **Poner títulos y etiquetas como overlays de texto fijo:** sin negrita ni fuente propia se ven planos.
- **Dejar `textarea` sin `maxLength` acorde a la caja:** el texto termina encima de la sección siguiente. Ojo: en una prueba se guardó un texto de ~2.600 caracteres en un campo con `maxLength: 150`. Verifica que el límite se cumpla.
- **Asumir que un select imprime su label:** hoy imprime el value (§2.3).
- **Usar la genérica para "cumplir" un formato de cliente:** A4, un campo por renglón, sin tablas.
- **Dar por UI-only lo que ya tiene tool:** plantillas y PDF base se gestionan por MCP desde forms 1.41.1. Lo único que sigue sin tool es crear una notificación (y su `include_pdf`) y el Preview.
