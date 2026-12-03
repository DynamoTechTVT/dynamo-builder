---
name: forms-pdf-builder
description: Use when designing or building a custom PDF for a DynamoForms (forms-dynamo) form, generic or overlay over a base PDF (the "Plantillas PDF" tab of the form editor). Covers the overlay JSON ({version, overlays[]} with text, image and shape overlays, value sources, conditions, repeater offsets), what each field type prints, preparing a branded base PDF, and wiring the template to an email notification with include_pdf/pdf_template_id/pdf_filename_template (include_pdf is set at creation or turned on/off later with forms_update_custom_notification). MCP tools covered - forms_list/create/update_pdf_template, forms_begin/finish_pdf_template_upload, forms_create/update/delete_custom_notification (create starts active and sends real emails). Still UI-only - the visual editor, Preview, "Abrir PDF" re-render. For a zero-context agent that must deliver a client-branded PDF of a form response.
---

# forms-pdf-builder — PDF personalizado de un formulario de DynamoForms

Playbook **general y para cualquier cliente**, pensado para un agente que no conoce este repo. Explica cómo pasar el formato en papel o Word de un cliente (membrete, logo, paleta y tabla) a una **plantilla PDF de DynamoForms**. Ese PDF llega en las notificaciones del formulario como un link **"Abrir PDF"** (no como archivo adjunto).

Complementa a `forms-builder` §4.4 (notificaciones) y §4.5 (PDF). **No** cubre el diseño del formulario en sí ni los tableros (`analytics-builder`).

> **Regla de oro:** lo que no esté marcado `[verificado]` en esta skill se construye **una vez en la UI** y se lee (JSON del editor o el PDF de "Preview"). Nunca se inventa un shape ni una propiedad. Desde fines de septiembre de 2026 (verificado contra forms-mcp 1.53.63 en PROD el 2026-11-18) las plantillas PDF **sí se gestionan por MCP**, igual que crear la notificación que las envía; la UI sigue sirviendo para el editor visual, el Preview y "Abrir PDF".

> **Versión de referencia (2026-11-18):** forms-mcp 1.53.63 en PROD / 1.53.69 en QA, analytics-mcp 0.105.22 / 0.105.24, auth-mcp 1.16.3, forms-dynamo main `d96f8248`. Esta skill se verificó contra el código de forms-dynamo main (motor de overlays, worker de notificaciones y tools de forms-mcp) y contra los schemas de las tools.

---

## 0. Superficie y gaps

Permisos: list/create/update de plantillas, admin del proyecto o menú delegado `forms-management` (RLS); begin/finish del PDF base, solo global-admin o admin del proyecto, más entitlement de forms (el menú delegado no basta y da 42501).

Superficie MCP que toca el PDF: **11 tools** (5 de plantillas, 4 de configuración de notificaciones y 2 de diagnóstico). `forms_get_form` y `forms_copy_form` sirven de apoyo.

| Qué | Dónde | Estado |
|---|---|---|
| Listar plantillas (con cuántas notificaciones usan cada una) | `forms_list_pdf_templates({ form_id, include_inactive? })` | MCP ✅ |
| Crear una plantilla | `forms_create_pdf_template({ form_id, name, template_type: "generic"\|"overlay", overlay_config?, field_visibility?, pdf_storage_path?, is_default?, is_active? })`. `overlay` **exige** `pdf_storage_path`; `generic` lo prohíbe. `is_default` es `false` e `is_active` es `true` por defecto | MCP ✅ `[verificado en el schema, 2026-10-12]` |
| Subir el PDF base | `forms_begin_pdf_template_upload({ form_id, size_bytes, name })` → PUT del archivo al `upload_url` (headers `x-ms-blob-type: BlockBlob`, `Content-Type: application/pdf`) → `forms_finish_pdf_template_upload({ template_id, storage_path, expected_size_bytes })`. Sin `template_id` **crea** la plantilla overlay (queda inactiva hasta el finish); con `template_id` **reemplaza** el PDF de una existente | MCP ✅. El SAS es una credencial: no lo repitas. Requiere salida a `*.blob.core.windows.net`. ⚠️ El MCP **no valida el tope de 10 MB**: un base más pesado sube y se activa, pero el render falla y los correos con PDF dejan de salir. Verifica `size_bytes ≤ 10 485 760` antes del begin |
| Editar overlays, visibilidad, nombre, activo, default | `forms_update_pdf_template({ template_id, patch })` — PATCH; `template_type` no es editable. `is_default:true` solo se aplica si la plantilla queda activa; `is_active:false` la deja sin default | MCP ✅. Sin delete físico: baja = `is_active:false`. ⚠️ Desactivar una plantilla asignada no da error: esas notificaciones pasan en silencio a la plantilla default del form (o a la genérica). Reasigna antes de dar de baja |
| Editor visual y JSON manual | UI: modal de la plantilla → **Abrir editor visual** o **Ver / editar JSON manualmente** | UI; útil para ubicar coordenadas a ojo |
| Previsualizar | Botón **Preview**: descarga un PDF con **datos ficticios** ("Texto de ejemplo", "Opción seleccionada") | UI-only. Para ver el PDF con datos reales usa **Abrir PDF** en Gestión de Notificaciones (fila siguiente) |
| Re-generar el PDF de una notificación ya enviada, con datos reales | UI: Gestión de Notificaciones → fila con PDF → **Abrir PDF**. Re-renderiza con la respuesta real y el `overlay_config` vigente | UI-only. Sobrescribe el PDF que abre el link del correo: el destinatario verá la versión nueva |
| Persistir (solo en la UI) | Los cambios hechos en la UI quedan **en memoria** hasta **Guardar** en la barra superior del formulario (modo edición). Las tools MCP escriben directo | ⚠️ En la UI, si no se guarda, se pierden |
| **Crear** la notificación que envía el PDF | `forms_create_custom_notification({ form_id, name, targets, subject, body_content, include_pdf: true, pdf_template_id, pdf_filename_template? })` (canal email; el canal webhook no adjunta PDF) | MCP ✅. ⚠️ **Nace activa** (`is_active` es `true` por defecto): dispara en cada respuesta nueva y manda correos reales. En pruebas apunta `targets` a tu casilla (ver ejemplo abajo) |
| Asignar o cambiar la plantilla de una notificación existente | `forms_update_custom_notification({ notification_id, pdf_template_id })` (también `pdf_filename_template`, `subject`, `body_content`, `targets` —reemplazo completo—, `is_active`). `pdf_template_id: null` la desasigna. `pdf_template_id` solo elige la plantilla; para activar el PDF mandá también `include_pdf: true` (puede ir en la misma llamada) | MCP ✅ |
| Borrar una notificación (p. ej. la de prueba) | `forms_delete_custom_notification({ notification_id, expected_name, force? })`. `expected_name` es el `name` exacto (léelo con `forms_list_custom_notifications`); borrado físico e irreversible | MCP ✅ (gateway PROD 1.53.63). Sin `force`, se rechaza si hay plantillas de tarea vinculadas. `force:true` las desvincula y pasan a mandar task_assigned + la custom por separado (doble email). Si no puedes ver todas las plantillas de tarea del proyecto (global admin, admin del proyecto o menú task-templates), se rechaza siempre. Alternativa: `is_active:false` |
| Prender `include_pdf` en una notificación que **ya existe** | `forms_update_custom_notification({ notification_id, include_pdf: true })` (con `false` lo apaga) | MCP ✅ (forms 1.53.12, PROD, 2026-10-24). ⚠️ Desde ese momento cada envío genera el PDF y, si falla, el correo no sale (ver Invariante abajo). Solo canal email: un webhook rechaza `include_pdf` con cualquier valor |
| Ver qué notificaciones llevan PDF | `forms_list_custom_notifications({ form_id })` → `include_pdf`, `pdf_template_id`, `pdf_filename_template`, `is_active` | MCP ✅ |
| Diagnóstico de generación | `forms_list_notifications({ project_id, include_logs: true })` → `pdf_generation_status`, `pdf_error_detail` | MCP ✅ |
| Obtener el token del link "Abrir PDF" de una respuesta | `forms_get_pdf_access_token({ form_response_id, notification_id? })` | Solo QA: depende de un flag apagado en PROD (devuelve `42501` aunque seas global-admin). No cuentes con ella |
| Clonar | `forms_copy_form` copia las filas de plantilla pero **no** el PDF base en Storage (`pdf_storage_copies`) | Repara subiendo el base con `forms_begin_pdf_template_upload` + el `template_id` de la copia |

Ejemplo de creación para pruebas (los ids y el correo van entre `<>`; reemplázalos):

```
forms_create_custom_notification({
  form_id: "<form_id>",
  name: "PDF de prueba",
  targets: [{ target_type: "static_email", target_config: { email: "<tu casilla>" } }],
  subject: "Acta {{form_title}}",
  body_content: "Se registró una nueva respuesta.",
  include_pdf: true,
  pdf_template_id: "<template_id>",
  pdf_filename_template: "Acta {{form_title}}"
})
```

La respuesta trae la fila creada (su `id` es el `notification_id`). Cuando el PDF esté aprobado, pasa a los destinatarios reales con `forms_update_custom_notification({ notification_id, targets: [...] })` (reemplazo completo, no merge) o borra la de prueba.

**Gaps explícitos:**

- No hay tool MCP para generar el PDF (gap conocido). El PDF se genera al enviarse la notificación o a demanda con **Abrir PDF** en la UI.
- El editor visual solo agrega overlays de **Texto** e **Imagen**; las formas (`shape`) y `fontFamily` se escriben por JSON o por MCP.

**Invariante (ADR-0004):** si el PDF de una notificación con `include_pdf` falla al generarse, el correo **no sale**. Un PDF roto es un correo perdido: prueba la plantilla antes de activarla en un form con tráfico real.

El `overlay_config` que aceptan las tools es `{ version: 1, overlays[] }` (máx 400; con 401 o más, zod lo rechaza antes de la red) con tres tipos: `text`, `image` y `shape` (`circle`/`cross`/`rect`/`check`, útil para marcar casillas del formato del cliente). Cada overlay acepta `condition` opcional (`equals`/`not_equals`/`contains`/`truthy`, combinables con `and`/`or`) y fuentes de valor `literal`, `field`, `attachment`, `location` (`latlng`/`link`/`address`), `submitter` (`name`/`email`), `submitted_at` (`es`/`iso`) y `georeference` (`latlng`/`link`/`geo_verificacion`, solo sobre un componente `georeference`). `[verificado en el schema de las tools y en el código del motor, 2026-10-12]` Las reglas de render (condiciones, imágenes, páginas fuera de rango) están en §2.4.

Cargar las tools: `ToolSearch({query: "forms_", max_results: 80})` y confirmar el ambiente con `dynamo_session_status({})` antes de tocar nada.

El PDF se genera **al enviar la notificación** (o con **Abrir PDF**). La notificación encolada guarda el `pdf_template_id` y el nombre de archivo del momento en que entró la respuesta; el contenido (los overlays) se lee al generar el PDF.

---

## 1. Los dos tipos de plantilla `[verificado 2026-09-18; actualizado contra el código 2026-10-12]`

Todo formulario nace con **"PDF estándar"** (genérica, Default). **Nueva plantilla** ofrece dos tipos:

| Tipo | Qué hace | Úsalo cuando | Límites observados |
|---|---|---|---|
| **Genérica** | Layout automático con el contenido del formulario. Permite elegir qué campos mostrar (`field_visibility`). | Basta un comprobante limpio, sin formato del cliente | Tamaño **A4**. Cabecera y pie con el logo PDF (`pdf_logo_url`) y el color de la organización. **Un campo por renglón** (etiqueta encima, valor debajo). Sin tablas. En el Preview (datos ficticios) los grupos condicionales salen todos (un formulario con 15 "espacios" dio 9 páginas). Un `info_text` sale con su Markdown crudo (`*(texto)*`). |
| **Overlay** | Se sube un **PDF base** (hasta 10 MB; lo valida la UI y el render, no el MCP, §0) y encima se "pintan" valores en posiciones fijas | Hay que reproducir un formato del cliente (membrete, tabla, firmas) | Posiciones fijas. Todas las páginas del base salen siempre. Texto (regular/bold/italic de Helvetica), imagen y formas. Imprime la etiqueta visible de selects, radios, users y roles (§2.3). |

Con una respuesta **real**, la genérica oculta los grupos y campos cuyo `conditionalDisplay` no se cumple; el Preview los muestra todos porque usa datos ficticios.

---

## 2. Overlay: editor y JSON

### 2.1 Editor visual `[verificado 2026-09-18]`

Barra superior: navegación de páginas del PDF base, tipo de overlay (**Texto** | **Imagen**) y **Agregar overlay** (luego se hace clic en el PDF). Panel derecho **Propiedades**:

| Propiedad | Nota |
|---|---|
| X / Y (pt) | Puntos PDF. **Origen abajo-izquierda**: en carta (612 × 792 pt), `y≈750` es arriba |
| Página | Página del PDF base (desde 1) |
| Fuente de valor | **Campo del formulario** · **Texto fijo** · **Remitente** · **Fecha de envío** · **Adjunto** · **Ubicación** · **Georreferencia** |
| Campo | Si la fuente es "Campo del formulario": lista de componentes por **label** |
| Tamaño fuente | pt (el editor limita a 6-72; el schema acepta hasta 100) |
| Ancho máx (pt) | Salto de línea por ancho |
| Caracteres por línea | Salto por caracteres; **tiene prioridad** sobre el ancho máx |
| **Alineación** | Izquierda (default) · Centro · Derecha · Justificado. Habilitada solo con **Ancho máx**; «Izquierda» no escribe la clave. Para justificar, deja vacío **Caracteres por línea** `[verificado en QA, 2026-11-24]` |
| Color | HEX |
| **Repetir por grupo** | Grupo repetidor, ΔX, ΔY, ΔPág, **Inicio**, **Máx instancias** ("Auto"). Cada instancia se desplaza (ΔX, ΔY) y/o salta de página (ΔPág) |

**En el editor visual no hay** control de negrita ni de familia (la alineación del texto sí, ver arriba). En el JSON sí existe `fontFamily: "regular" | "bold" | "italic"` (siempre Helvetica). La tipografía de marca, las barras de color y los encabezados de tabla van **impresos en el PDF base**.

### 2.2 Shape del JSON `[verificado 2026-10-12, schema de las tools y editor]`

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
    { "id": "t5", "type": "text", "page": 1, "x": 300, "y": 680,
      "value": { "source": "submitted_at", "format": "es" },
      "fontSize": 10, "color": "#222222", "fontFamily": "bold" },
    { "id": "t4", "type": "text", "page": 1, "x": 58, "y": 471,
      "value": { "source": "field", "fieldId": "comp-item-nombre" }, "fontSize": 8.5, "color": "#222222",
      "repeater": { "groupId": "group-items", "offsetX": 0, "offsetY": -15, "offsetPage": 0, "maxInstances": 12 } },
    { "id": "s1", "type": "shape", "page": 1, "x": 120, "y": 600, "shape": "check", "size": 10, "color": "#144D85",
      "condition": { "op": "equals", "fieldId": "comp-tipo", "value": "OPERATIVA" } },
    { "id": "i1", "type": "image", "page": 3, "x": 84, "y": 120,
      "value": { "source": "attachment", "fieldId": "comp-firma" }, "width": 150, "height": 50 }
  ]
}
```

| Pieza | Clave | Nota |
|---|---|---|
| Campo del formulario | `value: { source: "field", fieldId, instanceIndex? }` | Imprime según el tipo (§2.3) |
| Texto fijo | `value: { source: "literal", value }` | |
| Remitente | `value: { source: "submitter", attr: "name" \| "email" }` | Nombre o correo de quien envió |
| Imagen (firma o foto) | `type: "image"`, `value: { source: "attachment", fieldId, index? }`, `width`, `height` | **Firma verificada**: se pinta escalada a la caja. `index` elige el N-ésimo archivo de un campo con varios |
| Ancho y caracteres | `maxWidth` (pt), `maxCharsPerLine` | `maxCharsPerLine` tiene prioridad; ambos hacen salto de línea. Con `maxWidth` ninguna línea dibujada lo supera: si el texto no cabe, primero **reduce la fuente** en pasos de 0,5 pt hasta un mínimo de 4 pt o el 60 % de `fontSize`, lo que sea mayor, sin pasar de `fontSize` (nunca por debajo de 4 pt) y, solo si ni así cabe, corta duro por ancho sin perder texto. Un texto que ya cabe se dibuja igual que antes. Verificado en `functions/src/lib/pdf/overlayEngine.ts` (`forms-dynamo` `main`) |
| Alineación del texto | `textAlign: "left" \| "right" \| "center" \| "justify"` (opcional; ausente = `left`, igual que siempre) | Solo actúa con `maxWidth` (la caja). `right`/`center` alinean cada línea contra el ancho de la caja; `justify` reparte el espacio entre palabras para que cada línea termine exactamente en `x + maxWidth`, salvo la última línea de cada párrafo y las de una sola palabra, que quedan a la izquierda. No lo combines con `maxCharsPerLine` si quieres justificar. Medido en QA: 7 líneas no finales terminaron en `x + maxWidth` = 261,00 pt y la final en 253,84 (izquierda) |
| Texto: campos obligatorios | `fontSize` (≤ 100) y `color` (`#RGB` o `#RRGGBB`) | Sin ellos el schema rechaza el overlay |
| Repetidor | `repeater: { groupId, offsetX, offsetY, offsetPage, maxInstances?, startIndex? }` | `startIndex` es base 0: "Inicio" 1 = `startIndex` 0 (default, no se guarda); "Inicio" 3 = `startIndex: 2` |
| Coordenadas | `x`, `y` en pt | **Origen abajo-izquierda**; `y` es la **línea base** del texto y la **esquina inferior** de la imagen |
| Condición | `condition: { op, fieldId, value }` con `op` ∈ `equals`, `not_equals`, `contains`, `truthy` (sin `value`); `and`/`or` llevan `conditions: [...]` | Compara el **value guardado**, no la etiqueta (§2.4) |
| Georreferencia | `value: { source: "georeference", fieldId, format: "latlng" \| "link" \| "geo_verificacion", instanceIndex? }` | Solo pinta sobre un componente `georeference` del schema. `geo_verificacion` solo funciona con el componente en modo `read`; en los demás casos queda vacío y sin error |
| Fecha de envío | `value: { source: "submitted_at", format: "es" \| "iso" }` | `es` = fecha larga con hora, en hora de Bogotá; `iso` = el timestamp ISO |
| Ubicación | `value: { source: "location", fieldId, format: "latlng" \| "link" \| "address" }` | `address` NO es una dirección: imprime `lat, lng (±Nm)`. `link` es una URL de Google Maps: se pinta como ícono de link (§2.4) |
| Adjunto en texto | `value: { source: "attachment", fieldId, index? }` en un overlay `text` | Se pinta como ícono de link clicable, no como texto |
| Fila fija de un repetidor | `value: { source: "field", fieldId, instanceIndex }` | Sin `repeater`; útil para "slots" fijos |
| Marca de casilla | `{ type: "shape", shape: "check" \| "cross" \| "circle" \| "rect", size, color, strokeWidth?, filled? }` | Combínala con `condition`. Por defecto `circle` y `rect` van rellenos; `check` y `cross`, no |
| Negrita / cursiva | `fontFamily: "regular" \| "bold" \| "italic"` en overlays de texto | Solo por JSON o MCP; el editor no lo muestra |

### 2.3 Qué imprime cada tipo de campo `[verificado contra el código de PROD, 2026-10-12]`

El defecto por el que el overlay imprimía values crudos se corrigió el 2026-09-18 en el overlay y el 2026-09-19 en la genérica. Ya **no** hace falta deformar el formulario para que el PDF muestre etiquetas.

| Tipo | Imprime | Nota |
|---|---|---|
| `text`, `textarea`, `auto_id`, `time` | El valor | |
| `info_text` visible | El texto persistido | |
| `conditional` / `calculation` ocultos | Su valor | Persisten ocultos (`forms-builder` R14) |
| `select` estático, `radio` | La **etiqueta** de la opción | Sin etiqueta resuelta, imprime el value (nunca rompe el PDF) |
| `checkbox` / select múltiple | Las etiquetas separadas por coma | |
| `select` de `shared_resource` | El `labelField` del recurso | Requiere `dataSource.resourceId/valueField/labelField` |
| `user` | `Nombre (email)` | |
| `role` | Nombre del rol | |
| `date` | Según `dateFormat` (`DD/MM/YYYY`, `MM/DD/YYYY`); sin `dateFormat`, ISO | |
| `currency`, número con `displayFormat: percentage` | Formateado (p. ej. `25%`) | |
| `signature` | La imagen, con overlay `image` | |
| Remitente (`submitter`) | `name` o `email` | |

Las condiciones de un overlay (`condition`) comparan el **value** guardado, no la etiqueta (§2.4).

**Nombre del archivo:** se configura por notificación con `pdf_filename_template` (mismo motor de variables que `subject`/`body_content`, p. ej. `"Acta {{form_title}}"`); se sanea (sin `/ \ : * ? " < > |`, tope de 150 caracteres) y se le agrega `.pdf`. Vacío = `<response_id>.pdf`. Solo aplica si la notificación tiene `include_pdf`. El nombre actúa sobre la descarga del link "Abrir PDF", no sobre un adjunto.

### 2.4 Reglas del motor al renderizar `[verificado en el código del motor, 2026-10-12]`

- `condition` compara el **value guardado** con igualdad estricta (`"OPERATIVA"`, no "Operativa"); `contains` busca en texto o lista; `truthy` = no vacío. En un overlay con `repeater`, la condición mira el campo completo, no la fila: no sirve para condicionar fila por fila.
- Un texto que empieza con `http(s)://` se pinta como ícono de link (incluye `location` con `format: "link"` y `attachment` en un overlay de texto).
- Las imágenes (PNG o JPEG) se estiran a la caja `width × height`: respeta la proporción en la caja.
- Un overlay con `repeater.groupId` inexistente, o que apunta a un grupo que no es repetidor, se omite sin error. Si `maxInstances` es menor que las instancias reales, el sobrante no se pinta y solo queda un warn en el log del worker.
- Un overlay que cae en una página que el base no tiene (también por ΔPág) se omite sin error. Revisa que el base tenga las páginas que el repetidor necesita.
- Un error en un overlay se registra y el resto del PDF sale: se pierde solo ese overlay.
- Pon `maxWidth` o `maxCharsPerLine` a todo texto libre: así el texto pasa por el saneo de caracteres. Sin ellos, un emoji u otro carácter fuera de Latin-1 puede hacer caer ese overlay (inferido del código, no probado).

---

## 3. Mapear el formulario a un PDF de posiciones fijas

**Regla central:** el PDF base se imprime **completo siempre**. El overlay no oculta nada del base, pero un overlay cuyo valor está vacío no pinta nada. Para que lo **no usado no se vea** (filas de tabla, espacios, bloques), todo lo repetible debe salir del overlay, no del base.

| Estructura del formulario | Cómo llevarla al overlay |
|---|---|
| Campo suelto | Etiqueta impresa en el base + un overlay de valor |
| **Repetidor** (1–N filas) | En el base: solo la barra de sección y el encabezado de columnas, **sin franjas, grilla ni números**. Un overlay por columna con `repeater` (ΔY = alto de fila, `maxInstances` = filas que caben) |
| Repetidor con campos **condicionales por fila** (ej. "interno" → select; "externo" → texto) | Dos overlays en la misma celda, uno por campo; en cada fila solo uno tiene valor. No uses `condition` para esto: en un repetidor mira el campo completo, no la fila (§2.4). Desde la corrección del 2026-09-18 las filas 2..N de un repetidor manual se pintan; igual prueba con 2+ filas mixtas |
| **"Espacios" numerados** (grupos `group-c1…cN`, no repetidores) | Un overlay por campo y espacio. Si está vacío no pinta, así que la fila no se ve. Para la columna "#": un `conditional` oculto por espacio (`"k"` si el campo principal no está vacío; `""` si no) e imprimir ese, en vez de números fijos en el base |
| Texto largo (`textarea`) | `maxWidth` (+ `textAlign: "justify"` si el cliente lo exige) o `maxCharsPerLine` + alto reservado. El overlay **no empuja** lo de abajo: si se pasa, se superpone. Ajusta el `maxLength` del formulario a la caja (≈ caracteres por línea × líneas) |
| Firmas | Overlay `image` con caja fija |
| Casillas del formato del cliente | Overlay `shape` (`check`, `cross`) con `condition` sobre el **value** de la opción |
| Más filas de las que caben | Otra página del base con ΔPág, o limitar el repetidor (`repeaterMax`). Cada página del base sale siempre, aunque quede vacía: prefiere **limitar** antes que tener una página de continuación. Si el base no tiene la página a la que salta ΔPág, esas filas se omiten sin error |

**Capacidad de referencia** (Helvetica, que es la fuente del overlay): ~4,6 pt por carácter a 9 pt. Ancho útil de carta con márgenes de 54 pt ≈ 504 pt ≈ 108 caracteres por línea a 9 pt. Interlineado ≈ 1,2 × tamaño.

---

## 4. Preparar el PDF base

1. Parte del **formato real del cliente** (Word o PDF) y de su **manual de marca**. Si discrepan (ej. un azul distinto), pregunta cuál manda.
2. Tamaño de página del formato del cliente (carta: 612 × 792 pt). Si hay membrete de página completa (imagen), úsalo de fondo en **todas** las páginas.
3. Imprime en el base lo estático: título, código y versión, etiquetas ("Fecha:"), barras de sección y encabezados de columnas, con la tipografía y los colores de marca. El overlay solo usa Helvetica (regular, bold o italic vía `fontFamily`) y alinea a la izquierda salvo que declares `textAlign` con `maxWidth`; lo que necesite tipografía de marca va en el base.
4. **Genera el base y el JSON con un script desde una sola definición de layout.** Así las X/Y del base y del JSON no se desalinean. Un generador en Python con `pymupdf` (fuentes TTF locales, `insert_image` para el membrete) puede escribir en la misma corrida:
   - el PDF base;
   - el JSON de overlays (convirtiendo `y` a origen abajo-izquierda);
   - un **preview local** que simule el overlay con datos de ejemplo.
5. Un solo PDF de ≤ 10 MB (10 485 760 bytes). Compruébalo tú: el MCP no lo valida (§0).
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
   - `conditional` ocultos de numeración.
6. Sube el base por MCP: `forms_begin_pdf_template_upload` (sin `template_id`, con `name`; antes verifica `size_bytes ≤ 10 485 760`) → PUT → `forms_finish_pdf_template_upload`. Alternativa UI: *Plantillas PDF → Nueva plantilla → Overlay* → nombre → sube el base.
7. Carga el JSON con `forms_update_pdf_template({ template_id, patch: { overlay_config } })` y relee con `forms_list_pdf_templates`. Alternativa UI: *Ver / editar JSON manualmente* → **Aplicar** → **Guardar** del formulario.
8. Asigna la plantilla: si ya hay una notificación con *Adjunta PDF* (`forms_list_custom_notifications` muestra `include_pdf` y `pdf_template_id`), `forms_update_custom_notification({ notification_id, pdf_template_id })`. Si hay una notificación email sin *Adjunta PDF*, podés activarla en la misma llamada: `forms_update_custom_notification({ notification_id, pdf_template_id, include_pdf: true })`. Si no hay ninguna, créala por MCP con `forms_create_custom_notification({ ..., include_pdf: true, pdf_template_id })` (ejemplo en §0); nace activa y manda correos reales, así que empieza con `targets` = tu casilla.
9. Envía una **respuesta real** con valores extremos (máximo de filas, textos al límite, filas mixtas) y revisa el PDF desde el link "Abrir PDF" del correo.
   - Para iterar, no envíes otra respuesta: ajusta el overlay con `forms_update_pdf_template` y usa **Abrir PDF** sobre la misma notificación en Gestión de Notificaciones.
   - Si no llega: `forms_list_notifications({ project_id, include_logs: true })` → `pdf_generation_status`.
10. Pasa los `targets` a los destinatarios reales (`forms_update_custom_notification({ notification_id, targets })`, reemplazo completo) o borra la notificación de prueba.
11. Reporta a soporte de Dynamo lo que el motor no hace. No lo tapes con contornos silenciosos.

---

## 6. Anti-patrones

- **Confiar en el Preview de la UI:** usa datos ficticios ("Opción seleccionada"); no refleja las etiquetas ni la longitud reales de los textos, ni qué grupos condicionales ocultará la respuesta real. La prueba es una notificación real, o **Abrir PDF** sobre una ya enviada. Reenviar respuestas para iterar solo llena el formulario de datos de prueba.
- **Imprimir filas, números o grilla en el base para un repetidor:** salen siempre, aunque el formulario tenga 1 fila.
- **Cerrar sin "Guardar" del formulario:** la plantilla y el base quedan solo en memoria (aplica a la UI; las tools MCP escriben directo).
- **Poner títulos y etiquetas como overlays de texto fijo:** el overlay solo tiene Helvetica (con bold/italic por JSON) y sin fuente de marca; los títulos van en el base.
- **Dejar `textarea` sin `maxLength` acorde a la caja:** el texto termina encima de la sección siguiente. Ojo: en una prueba se guardó un texto de ~2.600 caracteres en un campo con `maxLength: 150`. Verifica que el límite se cumpla.
- **Texto libre sin `maxWidth` ni `maxCharsPerLine`:** no pasa por el saneo de caracteres; un emoji puede hacer que ese overlay no se pinte (inferido, §2.4).
- **Agregar `info_text` visibles o values "legibles" en radios para que el PDF muestre etiquetas:** ya no hace falta (corregido el 2026-09-18). Ensucia el formulario, y cambiar values en uno con respuestas rompe filtros y datos.
- **Escribir condiciones de overlay contra la etiqueta:** el texto impreso es la etiqueta, pero `condition` compara el value guardado.
- **Usar la genérica para "cumplir" un formato de cliente:** A4, un campo por renglón, sin tablas.
- **Crear la notificación con los destinatarios finales "para probar":** nace activa y manda correos reales en cada respuesta nueva. Empieza con tu casilla.
- **Dar de baja o desasignar una plantilla en uso sin reasignar:** no da error; las notificaciones pasan en silencio a la default del form o a la genérica, y el cliente recibe un PDF distinto.
- **Subir un base de más de 10 MB:** el MCP lo acepta y lo activa, pero cada PDF falla y, por la invariante, el correo no sale.
- **Dar por UI-only lo que ya tiene tool:** plantillas, PDF base y la creación de una notificación con `include_pdf` y su activación en una existente se hacen por MCP. Sin tool quedan: el editor visual, el Preview y **Abrir PDF**.
