---
name: forms-pdf-builder
description: Use when designing or building a custom PDF for a DynamoForms (forms-dynamo) form — the "Plantillas PDF" tab of the form editor (generic layout or overlay over a base PDF), the overlay JSON ({version, overlays[]} with text/image overlays, value sources, repeater offsets), preparing a branded base PDF (client letterhead, palette, static labels), and wiring it to an email notification with include_pdf/pdf_template_id. Covers what is UI-only (there is no MCP tool to create or edit PDF templates), the verified overlay JSON shape and editor properties, the coordinate system, how repeaters and fixed "slot" groups map to a fixed-position PDF, and the playbook to reproduce a client's paper format. For a zero-context agent that must deliver a client-branded PDF of a form response.
---

# forms-pdf-builder — PDF personalizado de un formulario de DynamoForms

Playbook **general y para cualquier cliente**, pensado para un agente que no conoce este repo. Explica cómo pasar el formato en papel o Word de un cliente (membrete, logo, paleta y tabla) a una **plantilla PDF de DynamoForms**. Ese PDF se adjunta a las notificaciones del formulario.

Complementa a `forms-builder` §4.4 (notificaciones) y §4.5 (PDF). **No** cubre el diseño del formulario en sí ni los tableros (`analytics-builder`).

> **Regla de oro:** lo que no esté marcado `[verificado]` en esta skill se construye **una vez en la UI** y se lee (JSON del editor o el PDF de "Preview"). Nunca se inventa un shape ni una propiedad. Las plantillas PDF **no tienen tool MCP**: todo lo que diga "escribir" en este documento es pegar JSON o hacer clic en la UI.

---

## 0. Superficie y gaps

| Qué | Dónde | Estado |
|---|---|---|
| Crear, editar, borrar y marcar default una plantilla PDF | UI: *Gestión de Formularios → (form) → Editar → pestaña **Plantillas PDF*** | **UI-only**, sin tool MCP `[verificado 2026-09-18]` |
| Editar overlays | UI: modal de la plantilla → **Abrir editor visual** o **Ver / editar JSON manualmente** | UI-only; el JSON se puede pegar entero |
| Previsualizar | Botón **Preview**: descarga un PDF con **datos ficticios** ("Texto de ejemplo", "Opción seleccionada") | UI-only |
| Persistir | Los cambios quedan **en memoria** hasta **Guardar** en la barra superior del formulario (modo edición) | ⚠️ Si no se guarda, se pierden |
| Adjuntar el PDF a un correo | Notificación con `include_pdf` + `pdf_template_id` | **Crear** una notificación es UI-only (`forms-builder` §4.4). `forms_list_custom_notifications` muestra qué plantilla usa cada una |
| Diagnóstico de generación | `forms_list_notifications({ project_id, include_logs: true })` → `pdf_generation_status`, `pdf_error_detail` | MCP ✅ |
| Clonar | `forms_copy_form` copia las filas de plantilla pero **no** el PDF base en Storage (`pdf_storage_copies`) | Ver `forms-builder` §4.5 |

Cargar las tools de apoyo: `ToolSearch({query: "forms_", max_results: 40})` y confirmar el ambiente con `dynamo_session_status({})` antes de tocar nada.

El PDF se genera **bajo demanda al enviar una notificación**. No hay tool para generarlo aparte.

---

## 1. Los dos tipos de plantilla `[verificado 2026-09-18]`

Todo formulario nace con **"PDF estándar"** (genérica, Default). **Nueva plantilla** ofrece dos tipos:

| Tipo | Qué hace | Úsalo cuando | Límites observados |
|---|---|---|---|
| **Genérica** | Layout automático con el contenido del formulario. Permite elegir qué campos mostrar (`field_visibility`). | Basta un comprobante limpio, sin formato del cliente | Tamaño **A4**. Cabecera y pie con el logo del proyecto. **Un campo por renglón** (etiqueta encima, valor debajo). Sin tablas. En el Preview los grupos condicionales salen todos (un formulario con 15 "espacios" dio 9 páginas). Un `info_text` sale con su Markdown crudo (`*(texto)*`). |
| **Overlay** | Se sube un **PDF base** (hasta 10 MB) y encima se "pintan" valores en posiciones fijas | Hay que reproducir un formato del cliente (membrete, tabla, firmas) | Posiciones fijas. El PDF base define cuántas páginas hay. Solo texto e imagen. |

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
    {
      "id": "6d3ca4ac",
      "type": "text",
      "page": 1,
      "x": 52,
      "y": 753,
      "value": { "source": "field", "fieldId": "comp-numero" },
      "fontSize": 12,
      "color": "#000000",
      "repeater": { "groupId": "group-items", "offsetX": 0, "offsetY": -20, "offsetPage": 0 }
    }
  ]
}
```

- `repeater` es opcional. Sin él, el overlay se pinta una sola vez.
- `offsetY` negativo baja la siguiente instancia, por el origen abajo-izquierda.

**Pendiente de leer del editor** (constrúyelo una vez en la UI y copia el JSON; no adivines la clave):
- claves de *Ancho máx* y *Caracteres por línea*;
- *Inicio* y *Máx instancias* dentro de `repeater`;
- `value` para *Texto fijo*, *Remitente*, *Fecha de envío*, *Adjunto* y *Ubicación*;
- shape de `type: "image"` (tamaño y ajuste).

### 2.3 Qué imprime cada tipo de campo

**Pendiente de verificar con una respuesta real** (el Preview usa datos ficticios):
- si un `select` de maestro imprime el **value** (ej. un NIT o un id) o el **label**;
- si un `user` o `role` imprime el uuid o el nombre;
- cómo se ve un `date`;
- si `signature` e `image_*` se pintan con overlay **Imagen**.

Hasta verificarlo, un dato que el PDF deba mostrar legible conviene tenerlo también como `info_text` **visible** en el formulario (se persiste, `forms-builder` R14) con el label resuelto desde el maestro.

---

## 3. Mapear el formulario a un PDF de posiciones fijas

| Estructura del formulario | Cómo llevarla al overlay |
|---|---|
| Campo suelto | Un overlay, con su etiqueta impresa en el base |
| **Repetidor** (1–N filas) | Un overlay por columna, con `repeater.groupId` y ΔY = alto de fila. Límite = filas que caben (Máx instancias). Si hay más, ΔPág hacia una página de continuación del base |
| **"Espacios" numerados** (grupos `group-c1…cN`, no repetidores) | Un overlay por campo y por espacio. Los espacios vacíos deberían quedar en blanco (verificar) |
| Texto largo (`textarea`) | Ancho máx o caracteres por línea **y** un alto reservado en el base. El overlay **no empuja** lo que está debajo: si el texto excede la caja, se superpone. Limita `maxLength` en el formulario según la caja |
| Firmas y fotos | Overlay **Imagen** (verificar el shape) |
| Remitente y fecha de envío | Fuentes nativas; no hacen falta campos extra |

---

## 4. Preparar el PDF base

1. Parte del **formato real del cliente** (Word o PDF) y de su **manual de marca**. Si el formato y el manual discrepan (ej. un azul distinto), pregunta cuál manda.
2. Tamaño de página del formato del cliente (carta: 612 × 792 pt). Si hay membrete de página completa, úsalo como fondo de **todas** las páginas.
3. Imprime en el base todo lo estático, con la tipografía y los colores de marca: título, código y versión, etiquetas ("Fecha:", "Tema:"…), barras de sección, encabezados y grilla de tablas, cajas de firma.
4. Deja cajas vacías medidas en pt. Esas medidas son las X/Y del JSON.
5. Genera las páginas necesarias según los máximos del formulario (filas de repetidores, espacios). Un solo archivo PDF de ≤ 10 MB.
6. Si la fuente de marca no tiene licencia de uso (ej. versiones *Trial*), usa una sustituta y dilo.

---

## 5. Playbook

1. Lee el schema del formulario (`forms_get_form`) y lista qué va en el PDF, con ids y tipos.
2. Lee el formato del cliente y fija con el responsable qué manda (formato vs. manual) y de dónde sale cada dato.
3. Elige el tipo: genérica si basta; overlay si hay que reproducir el formato.
4. Arma el PDF base (§4) con las cajas medidas.
5. En la UI: *Plantillas PDF → Nueva plantilla → Overlay* → nombre → sube el base.
6. Crea **un overlay de cada tipo que vayas a usar** y copia el JSON para confirmar las claves (§2.2 pendientes).
7. Escribe el JSON completo y pégalo en *Ver / editar JSON manualmente* → **Aplicar**.
8. **Preview** y ajusta posiciones.
9. **Guardar** en la barra superior del formulario. Si no, se pierde todo.
10. Si es la que deben usar las notificaciones, márcala Default o asígnala en la notificación (UI).
11. Envía una **respuesta real** con valores extremos (máximo de filas, textos largos) y revisa el PDF adjunto. Si no llega: `forms_list_notifications(... include_logs: true)` → `pdf_generation_status`.
12. Avisa lo que queda manual.

---

## 6. Anti-patrones

- **Confiar en el Preview como prueba final:** usa datos ficticios y no muestra ni el value real de los selects ni la longitud real de los textos.
- **Cerrar el editor sin "Guardar" del formulario:** la plantilla y el PDF base quedan solo en memoria.
- **Poner títulos y etiquetas como overlays de texto fijo:** sin negrita ni fuente propia se ven planos. Van en el base.
- **Diseñar el base sin límite de caracteres en el formulario:** un `textarea` sin tope termina encima de la sección siguiente.
- **Usar la genérica para "cumplir" un formato de cliente:** no hace tablas ni respeta su membrete.
- **Buscar una tool MCP para plantillas PDF:** no existe. Tampoco para crear notificaciones.
