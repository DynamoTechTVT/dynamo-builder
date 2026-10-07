---
name: forms-builder
description: Use when designing or building a form in DynamoForms (forms-dynamo) via forms_* MCP tools for any Dynamo client/project, or translating an XLSForm (ODK/KoBo/Smap/KontrolID) into one — including pulldata/search() lookups mapped to shared resources. Covers the 27 field types, the 4 intake typologies (public, private, bulk upload, task template) and every integration: shared resources/master data, task templates, PK + activation/deactivation modes, notifications, PDF templates, attachments, analytics, consent, project roles and form access, folders, cross-form cascades, scheduled rules, blocking rules, conditional display, repeaters, offline. Systematizes ADR-20 "Dynamo Builder" and the 16 ADR-22 "Schema Maestro" rules as a checklist, for a zero-context agent building a production-quality form end-to-end.
---

# forms-builder — construir formularios de alta calidad en DynamoForms vía MCP (`forms_*`)

Playbook GENERAL, cross-cliente, para que un agente **sin ningún contexto previo** de
`forms-dynamo` use las tools MCP `forms_*` (server `forms-dynamo`, gateway
`mcp.dynamotech.co`) para diseñar y construir formularios de alta calidad en
DynamoForms — todos los tipos de componente, y su integración con el resto del
ecosistema: recursos compartidos, plantillas de tarea, PK/modos, notificaciones,
PDF, storage/adjuntos, analytics, consentimiento y roles. Es la sistematización de
la filosofía de **ADR-20 "Dynamo Builder"** (builder agéntico, no determinístico) +
las **16 reglas de ADR-22 "Schema Maestro"** (R1–R16), fuentes:
`docs/clientes/adr-20-dynamo-builder.md` y `docs/clientes/adr-22-forms-schema.md`
de `forms-dynamo`.

**Esta skill es de infraestructura compartida — cero contenido de un cliente
puntual.** Cualquier caso de negocio (nombres de proyecto, ids de componente
reales, reglas de un cliente específico) va en `docs/clientes/<cliente>/` de
`forms-dynamo`, nunca acá. Los ejemplos de schema de este documento son
genéricos e inventados.

**Regla de oro si algo no calza:** cuando la forma exacta de un JSON no esté
100% confirmada por estas fuentes, la salida segura es construir ese pedazo una
vez desde la UI del form builder y leer el resultado con `forms_get_form` — nunca
inventar un shape a ciegas. Este documento marca explícitamente los puntos donde
eso aplica.

---

## 0. Inventario de tools MCP `forms_*` (66 tools al 2026-10-07) + `dynamo_session_status`

**66 es la superficie del gateway** (`mcp.dynamotech.co`, `forms` 1.41.1 según
`dynamo_session_status().versiones.forms`, contada el 2026-10-07). La superficie crece
casi cada semana — **no confíes en este número ni en la tabla de abajo como lista
cerrada**: la fuente de verdad es lo que devuelve `ToolSearch`. Si una tool que
necesitás no aparece en la tabla, buscala igual antes de declarar un gap; y si esta
skill dice "UI-only" de algo que sí tiene tool, la skill está desfasada — usá la tool
y corregí la skill. El paquete `forms-mcp` exporta además `forms_session_status`, que
el gateway no sirve (`mcp-dynamo/packages/mcp-gateway/dist/manifest.js`). Si corrés el
server local en stdio (no por gateway) la tenés disponible, y a diferencia de
`dynamo_session_status` **sí recibe `project_id`** (`forms-dynamo/mcp/src/tools/write.ts`)
— respondiendo justo la pregunta "¿tengo permiso en el proyecto X?" que el párrafo de
abajo declara incontestable para quien entra por el gateway.

Cargalas con `ToolSearch({query: "forms_", max_results: 80})` al empezar (con 40 se
cortan). Antes de
escribir nada, `dynamo_session_status({})` te dice quién sos, en qué ambiente y qué
permisos tenés en los 4 dominios de Dynamo (ops/analytics/forms/auth) — corré esto
primero si no estás seguro de tu rol en el proyecto destino.

**`dynamo_session_status` NO recibe `project_id`** (su único parámetro es
`solo_gateway`, opcional) — no hay forma de pedirle "¿tengo permiso en el proyecto
X?" directamente. Lo que sí te da, bajo `dominios.auth.admin_project_ids`, es la
lista de UUIDs de los proyectos que administrás (sin título/nombre). Si el pedido
que te dieron no trae un `project_id` explícito, esa lista es tu único candidato
mecánico — **no adivines cuál UUID es "el proyecto correcto"**: si hay más de uno,
o si el nombre del proyecto no te lo dieron, preguntale a quien te pidió el form.
`dominios.forms.project_context` de esta tool siempre viene `null` (es el
agregado de gateway, no toma `project_id`); no confundirlo con el `project_id`
que sí reciben `forms_create_form`, `forms_create_shared_resource`, etc. — ese lo
tenés que tener resuelto ANTES de llamarlas.

| Categoría | Tools | Notas |
|---|---|---|
| Form (CRUD) | `forms_create_form`, `forms_get_form`, `forms_list_forms`, `forms_update_form`, `forms_copy_form`, `forms_delete_form`, `forms_list_schema_versions` | `forms_update_form.patch` es whitelist estricta: `title, description, schema, is_public, status, folder_id, is_favorite`. Cualquier otro campo se **rechaza**, no se ignora. `forms_create_form` además acepta `folder_id`, y rechaza un schema con `groups:[]` **y** `components:[]` ("Schema vacío no permitido"). `forms_list_schema_versions` lee los snapshots inmutables (`form_schema_versions`, escritos por trigger en cada UPDATE de `forms.schema`) — **no restaura**: restaurar es un `forms_update_form` explícito con el `schema_snapshot` que leíste. `forms_delete_form` es la única operación que borra un form — ver callout debajo de los gaps. `patch.schema` acepta además `systemManaged: { default? }` por componente: el campo SOLO lo escriben las cascadas (§4.12); exige que el form ya tenga PK. |
| Carpetas | `forms_list_folders`, `forms_create_folder`, `forms_update_folder`, `forms_delete_folder` | Mover un form a una carpeta: `forms_update_form({ patch: { folder_id } })`. `forms_delete_folder` pide `expected_name` y por defecto rechaza si no está vacía; con `force:true` el contenido SUBE un nivel (nunca borra forms). La UI ordena por nombre: prefijos `1.`, `2.` fijan el orden. En la raíz no hay unicidad de nombre: listá antes de crear para no duplicar al reintentar. |
| Modo y PK | `forms_set_form_mode`, `forms_set_form_pk` | Van por su propia tool — **NO** entran en el patch de `forms_update_form`. |
| Analytics | `forms_set_form_analytics` | Flag simple `forms.has_analytics`. |
| Consentimiento | `forms_list_consent_purposes`, `forms_set_form_consent_config`, `forms_get_consent_status`, `forms_list_consent_records`, `forms_record_client_attestation` | Catálogo cerrado de finalidades — no se crean finalidades nuevas por acá. |
| Recursos compartidos | `forms_create_shared_resource`, `forms_list_shared_resources`, `forms_check_shared_resource_values` | Solo catálogo — nunca vuelca el contenido de la tabla dinámica. |
| Plantillas de tarea | `forms_create_task_template`, `forms_update_task_template`, `forms_list_task_templates`, `forms_list_tasks` | Los 4 tabs (General/Asignación/Herencia/Filtros) en una sola llamada, con pre-vuelo de validación. Aceptan también `one_task_per_response`, `allow_submit_after_due`, `notify_on_assign`, `start_date`/`due_date` dinámicos y `auto_complete` (§4.2). |
| Notificaciones | `forms_list_custom_notifications`, `forms_update_custom_notification`, `forms_list_notifications`, `forms_retry_notification` | Edita una notificación de canal email YA creada: `targets`, `is_active`, `subject`, `body_content`, `pdf_template_id`, `pdf_filename_template`. **No** crea una nueva ni toca `include_pdf` ni las condiciones (§4.4). |
| Plantillas PDF | `forms_list_pdf_templates`, `forms_create_pdf_template`, `forms_update_pdf_template`, `forms_begin_pdf_template_upload` + `forms_finish_pdf_template_upload` | CRUD completo de plantillas genéricas y overlay, incluida la subida del PDF base. Sin delete físico: la baja es `is_active:false`. Detalle en la skill `forms-pdf-builder`. |
| Roles y accesos | `forms_list_project_roles`, `forms_create_project_role`, `forms_delete_project_role`, `forms_set_user_role`, `forms_list_form_roles`, `forms_set_form_role`, `forms_list_menu_access`, `forms_grant_menu_access`, `forms_set_responses_level` | Lo que antes era UI-only (pantalla "Roles del Proyecto" y tab "Control de Acceso" del form). Ver §4.9. |
| Cascadas entre forms | `forms_list_cascade_rules`, `forms_set_cascade_rule`, `forms_preview_cascade`, `forms_list_cascade_log` | Al guardar una respuesta del form A, versiona respuestas vivas del form B enlazadas. §4.12. |
| Reglas programadas | `forms_list_schedule_rules`, `forms_set_schedule_rule`, `forms_run_schedule_rules`, `forms_list_schedule_runs`, `forms_list_schedule_occurrences`, `forms_void_schedule_occurrence` | Motor diario (cadencias por fecha ancla o calendario). §4.13. |
| Respuestas | `forms_list_form_responses`, `forms_deactivate_responses` | Baja lógica, nunca borrado físico; sin operación inversa por MCP. `reason` es OBLIGATORIO (no vacío tras trim) y **efecto colateral no opcional**: las tareas vinculadas en "Pendiente"/"En Progreso" pasan a "Rechazado" en la misma transacción. `forms_list_form_responses` tiene tope duro de 500 (default 50) y devuelve `response_data` completo — paginá con `offset`/`since`, no vuelques PII de más al contexto. |
| Envío de respuestas | `forms_submit_public_response`, `forms_submit_private_response`, `forms_submit_task_response` | Solo `response_data` — nunca adjuntos/firma/ubicación inline (se rechaza cualquier `data:` URL). Los dos primeros aceptan `form_version` (leelo de `forms_get_form(...).current_version`): es el guard de staleness que rechaza el envío si el schema cambió entre que lo leíste y que enviaste. `forms_submit_task_response` recibe `task_id` (no `form_id`) y cierra la tarea como "Completado" en la MISMA transacción. |
| Adjuntos / storage | `forms_begin_attachment_upload` + `forms_finish_attachment_upload` (recomendada por defecto), `forms_submit_attachment` (solo archivos triviales), `forms_request_attachment_upload` + `forms_get_attachment_upload` (una persona sube por su navegador), `forms_get_attachment_delivered_links` | Las tres primeras operan sobre una `form_response_id` **ya enviada**. La vía de link humano sirve para clientes sin salida a `*.blob.core.windows.net` (p.ej. claude.ai) y admite modo borrador, antes de enviar (§4.6). |
| Diagnóstico QA | `forms_get_pdf_access_token` | Inerte en PROD (flag apagado): devuelve 42501 incluso a un global-admin. |
| Sesión | `dynamo_session_status` | No es `forms_*` — vive en el namespace `dynamo_*`, cubre los 4 dominios. |

**⚠️ `skip_notifications` en `forms_submit_private_response`** (default `false`, **solo
global-admin** — la RPC devuelve `NO_PERMISSION` si lo pedís sin serlo): existe por un
incidente real (2026-08-24: una carga de 18.129 respuestas sin el flag disparó 14.351
correos a clientes). **Si vas a cargar en loop —seed, migración, batch M2M— pasalo en
`true`**; para un envío humano normal, nunca.

**No es solo "silenciar correos" — apaga TRES cosas** (`submit_private_form_response`,
`db/migrations/20260912100600_consent_submit_rpcs.sql`), y las otras dos no son
deducibles del nombre:

1. Las notificaciones custom de ESA respuesta.
2. **La creación de tareas.** La RPC hace `set_config('app.bulk_skip_tasks','true')`,
   que hace early-return al trigger `create_tasks_on_form_response`: **ninguna
   `task_template` del form origen dispara** (§4.2). Es un flag propio, distinto de
   `app.bulk_upload`. Consecuencia directa para un builder: si acabás de armar una
   cadena de task templates y la probás con `skip_notifications: true`, **no vas a ver
   la tarea y la cadena NO está rota** — repetí el envío de prueba sin el flag (o mirá
   `forms_list_tasks`) antes de reportar un bug.
3. **El ledger de consentimiento.** La rama que escribe `consent_record` es
   `IF NOT p_skip_notifications` — una carga con el flag no deja registro de
   consentimiento por respuesta; se trata como "carga administrada" y la cobertura
   legal pasa a ser la atestación del cliente (`forms_record_client_attestation`,
   §4.8). No lo uses en loop sobre un form con consentimiento configurado sin haber
   registrado antes la atestación.

**Gaps conocidos de superficie MCP** (no inventar workarounds — avisar al usuario y,
si hace falta, que lo resuelva un admin desde la UI):

- **`offline_enabled` y la ventana de disponibilidad** (`window_start_date`,
  `window_end_date`, `window_start_time`, `window_end_time`, `window_weekdays`,
  `window_timezone`) — `forms_get_form` sí las devuelve como lectura, pero no hay
  tool para **escribirlas**. Estos campos no están en la whitelist de
  `forms_update_form.patch`.
- **Crear una notificación nueva** (y editar sus condiciones o `include_pdf`) —
  `forms_update_custom_notification` edita destinatarios, activo, asunto, cuerpo y
  plantilla PDF de una que YA existe, pero la creación sigue siendo UI-only
  (`CustomNotificationsManager` / `CustomNotificationForm`).
- **Copiar el PDF base al clonar un form** — `forms_copy_form` clona las FILAS de
  `form_pdf_templates` pero NO el archivo en Storage (`pdf_storage_copies` lista lo
  pendiente). Se repara subiendo el PDF otra vez con `forms_begin_pdf_template_upload`
  pasando el `template_id` de la copia.
- **Editar o repoblar un shared_resource** tras renombrar labels (R12) o backfillear
  filas existentes (R13) — **no hay tool MCP**: `forms_create_shared_resource` crea y
  `forms_list_shared_resources` lista, pero no se puede corregir uno existente desde el
  MCP (deuda declarada en `mcp/src/surface-catalog.ts`). La vía real es la UI de
  "Recursos Compartidos" → modo edición del wizard → guardar
  (`SharedResourcesService.updateSharedResource()` → RPC `update_shared_resource`).
  ⚠️ **Guardar NO siempre repuebla:** `update_shared_resource` solo llama a
  `populate_shared_resource` cuando **cambió el `conditional_filter`** o **se agregó al
  menos una columna** (`v_needs_repopulate := v_filter_changed or cardinality(v_cols_to_add) > 0`).
  Un rename de label sí entra (la columna vieja se dropea y la nueva se agrega), pero
  un **backfill puro sobre filas existentes, sin tocar columnas ni filtro, NO repuebla**:
  abrir y guardar sin cambios es un no-op. Para ese caso hay que forzar un delta real
  (quitar y volver a poner una columna, o tocar el filtro) o correr
  `populate_shared_resource(<resource_id>)` en base — no hay superficie de agente para
  eso, avisalo en vez de dar por hecho que el maestro quedó al día.
- **Reglas de bloqueo** (`schema.blockingRules[]`) no tienen tool dedicada, pero SÍ
  viajan dentro del `schema` que aceptan `forms_create_form`/`forms_update_form` —
  se arman ahí.
- **`test_mode_enabled`** (toggle "Modo prueba" del tab "Información Básica" —
  desactiva la validación de campos obligatorios para poder probar un form sin
  llenarlo completo) — `forms_get_form` lo devuelve en lectura, pero no está en
  la whitelist de `forms_update_form.patch` ni tiene tool propia. Si el pedido lo
  necesita, avisá que es UI-only.

**⚠️ `forms_delete_form` — la operación más destructiva de la superficie.**
Borra FÍSICAMENTE un form (`forms_admin_delete_form`), en CASCADE: respuestas,
adjuntos, ubicaciones, versiones de schema, referencias a shared_resources y
clasificación de datos. La auditoría biométrica (`biometric_audit`) **no** se borra:
queda huérfana por `SET NULL`. Tampoco borra los blobs de Storage (los recoge el
janitor diario de las 04:30 UTC, no al instante). NUNCA borra si el form tiene
consentimientos registrados (`CONSENT_LEDGER_BLOQUEA_BORRADO`: `consent_record` es
append-only por trigger y no tiene `ON DELETE` hacia `forms`) — para esos casos, la
alternativa no destructiva es `forms_update_form({ patch: { status: "closed" } })`.
Pide `expected_title` como segundo factor: tiene que ser el título EXACTO (sensible a
mayúsculas/acentos, solo se recorta whitespace de los extremos) — leelo primero con
`forms_get_form` si no lo tenés a mano; no lo adivines ni lo reconstruyas de memoria.
Ojo: **es un anti-typo del uuid, NO un selector** — dos forms del mismo proyecto
pueden compartir título, así que un `expected_title` que matchea **no prueba** que sea
EL form que pensás borrar. **No hay flag de `force` y no hay operación inversa.** Nunca la llames
sin que el usuario haya pedido explícitamente borrar ese form puntual (nombrado
por título o id) — nunca como "limpieza" o "por las dudas".

---

## 1. Filosofía (ADR-20 "Dynamo Builder")

**No es un pipeline determinístico.** Palabras de Daniel citadas en el ADR: *"builder
no es algo 100% determinista, tiene su capa agéntica, y fuerte."* La parte
determinística (schema válido, límites del motor, RPCs de carga) es una minoría
del trabajo. La mayoría — entender el negocio, decidir qué estructura de datos
representa mejor la realidad del cliente — es **juicio**, no cómputo. Este
documento te da el CÓMO técnico; el QUÉ lo decide una conversación con quien te
dio el pedido.

### 1.1 Marco de discovery — preguntas antes de diseñar cualquier form

Generalización derivada de ADR-20 (primera versión, sujeta a validarse con más
casos — no asumas que agota todo lo posible). Antes de tocar el MCP, si el pedido
no las responde ya, preguntá:

1. **¿Cuáles son las entidades/dimensiones maestras del negocio?** — las "personas"
   o activos base de los que todo lo demás cuelga.
2. **¿Qué asignaciones/relaciones existen entre esas entidades?**
3. **¿Qué eventos operativos del día a día se registran?**
4. **¿Qué eventos financieros se registran** (si aplica)?
5. **¿Cuál es LA pregunta de negocio final — el "para qué" de todo el sistema?**
   La más importante: sin ella, forms/carga/analytics no tienen norte.
6. **¿Qué NO tiene este negocio?** — evita sobre-construir capas que no aplican
   (si no hay flujo de tareas, no armes task templates "por si acaso").
7. **¿Qué tan grande es el dato?** (chico/mediano/grande) — condiciona decisiones
   como paginación o si vale la pena un shared_resource.

Preguntas operativas adicionales, específicas del form builder (no vienen de
ADR-20, pero son necesarias para no adivinar decisiones que ADR-22 exige que sean
explícitas — ver R10/R11 abajo):

- **¿A qué `project_id` pertenece este formulario?** TODAS las tools `forms_*`
  (incluida `forms_create_form`, la primera que vas a llamar) exigen `project_id`
  como input, y nada en la superficie `forms_*` lo resuelve por vos.
  `dynamo_session_status({})` (§0) no lo pide ni lo confirma — como mucho te da,
  bajo `dominios.auth.admin_project_ids`, una lista de UUIDs candidatos sin
  nombre. Si el pedido no trae el `project_id` (o el nombre del proyecto)
  explícito, preguntalo antes de seguir — no elijas un UUID de la lista a
  ciegas.
- ¿Quién completa el form? ¿Público sin cuenta, usuario logueado con rol
  específico, operador cargando en nombre de otro (bulk), o se dispara
  automáticamente desde otro form (task template)?
- ¿Este form va a alimentar un **shared_resource** que otros forms van a
  consultar como maestro? Si sí, aplica el kit completo de R10.
- ¿Necesita **PK lógica** (evitar duplicados / permitir editar por PK en vez de
  duplicar)? ¿Cuál(es) campo(s) la componen?
- ¿Debe adjuntar evidencia — fotos, firma, ubicación, archivos?
- ¿Dispara notificaciones? ¿A quién, bajo qué condición, con PDF adjunto?
- ¿Se integra con analytics (dashboards)?
- ¿Maneja datos personales que requieren consentimiento explícito?
- ¿Necesita reglas de bloqueo cross-field (no solo mostrar/ocultar, sino impedir
  el envío)?
- ¿Necesita control de acceso por rol (no cualquier usuario del proyecto debería
  verlo)? ¿Qué rol, y ese rol ya existe en el proyecto? (§4.9 — se configura por MCP).

**No adivines PK, modo, o roles si el pedido no los especifica.** Preguntá. Un
`pk_field_id` mal elegido o un modo mal configurado es difícil de corregir después
sin dejar datos huérfanos (ver R10/R11).

### 1.2 Las 4 tipologías de ingreso — cuándo usar cada una

| Tipología | Tool de envío | Cuándo usarla |
|---|---|---|
| **Form público** (`is_public: true`) | `forms_submit_public_response` | Captura externa sin cuenta: encuestas, formularios de clientes/proveedores externos, landing de registro. Respuestas quedan `is_anonymous=true, user_id=NULL`. |
| **Form privado** | `forms_submit_private_response` | Operación interna con control de acceso: el caller necesita ser global-admin, project-admin, o tener un rol que el form exige en `form_roles`. ⚠️ Sobre "form sin roles" hay una **inconsistencia real entre ENVIAR y VER** un form privado — no asumas que se comporta igual en ambos sentidos, ver el callout en §4.9. |
| **Carga masiva (bulk upload)** | (UI/wizard — no hay tool MCP dedicada a bulk; para un lote vía agente el camino es `forms_submit_private_response` en loop con `skip_notifications: true`) | Migrar histórico de un sistema legado, o cargar en lote datos que ya existen en otro formato. Ver la lista EXACTA de tipos excluidos abajo. |
| **Task template pre-cargado** | `forms_submit_task_response` | Flujo encadenado: una respuesta en el form A dispara automáticamente una tarea en el form B, heredando campos/grupos del A. Usalo cuando el negocio tiene un proceso de varios pasos (ej. "captura" → "revisión" → "aprobación"), no para forms independientes. |

**Tipos excluidos de la carga masiva, lista exacta** (`extractProcessableFields`,
`src/services/bulkUploadService.ts`): `signature`, `location`, `file_single`,
`file_multiple`, `image_single`, `image_multiple`, `info_text`, `link_required`,
`user`, `role`, `calculation`, `conditional`, `auto_id`. **Además se excluye
TODO componente con `hidden: true` y todo componente de un grupo `hidden`** — no
solo los tipos de la lista. `biometric` y `qr` **no** están excluidos por código
(aparecen como columna del template), lo que no los vuelve utilizables en la
práctica para `biometric` (necesita cámara); para `qr` ver §3.13.

> **[gap abierto, ops #5865]** `age` está excluido de la **validación** de las
> filas de un CSV ya subido (`src/utils/bulkUploadValidation.ts`), igual que
> `calculation`. Pero **no** está en el `excludedTypes` de
> `extractProcessableFields` (`src/services/bulkUploadService.ts`), así que la
> plantilla CSV descargable **sí genera una columna** para un campo `age`. Esa
> columna es un bug conocido, no una feature: lo que se escriba ahí se descarta,
> el servidor recalcula la edad al guardar. Atajo práctico: marcar el `age` como
> `hidden: true` lo excluye igual de la plantilla, porque esta sección ya excluye
> todo componente `hidden` — y `age` persiste estando oculto (R14), así que no se
> pierde el dato.

---

## 2. Checklist accionable — las 16 reglas de ADR-22 (R1–R16)

Los ejemplos citados en el ADR vienen de un solo cliente (fuente evidencial
archivada aparte); acá solo la regla generalizada. Cada una dice si es algo que
**vos construís** al armar el schema, o un **hecho de la plataforma** ya corregido
que conviene conocer (no accionable desde el builder).

### R1 — Campos internos siempre `hidden: true` — [accionable]

Todo componente `type: "conditional"` lleva `hidden: true` **siempre**, sin
excepción — es un cálculo puro que alimenta `conditionalDisplay` de otros campos,
nunca información para el usuario final. Lo mismo para cualquier `info_text` cuyo
único consumidor sea otro componente (aparece en
`dynamicContent.dataSources[].componentId` de otro campo, no como texto dirigido
al usuario).

Señales de que te olvidaste: el `label` dice "interno"/"referencia"/"bandera"; el
`content` sigue siendo un placeholder sin editar; otro componente lo referencia
como fuente de datos o de condición.

### R2 — Un lookup condicionado a datos no se muestra vacío siempre — [accionable; leé R5 para la forma exacta del flag]

Un `select` filtrado en vivo por `shared_resource` que solo aplica cuando hay
resultados no debe mostrarse siempre con estado vacío. Patrón: un componente
independiente y automático (que recalcula solo, sin interacción del usuario) actúa
de flag `conditional` (con `hidden: true`, por R1), y el select visible se
condiciona a ESE flag — nunca al valor del propio select (sería circular).

**El flag TIENE que ser un `type: "conditional"`, no el `info_text` oculto
directo** — ver R5: un `conditional` sí puede leer un `info_text` oculto (excepción
implementada y en `main`), pero un `conditionalDisplay` apuntado directo al
`info_text` oculto lee `undefined` para siempre.

### R3 — Los `groups` SÍ soportan `conditionalDisplay` — [accionable]

Para ocultar un **bloque completo** de campos, poné la condición en el `group`
(`FormGroup.conditionalDisplay`), no la repitas en cada componente del grupo. El
motor evalúa la condición del grupo y, si no se cumple, el grupo entero —título
incluido— no se renderiza. Esto es más limpio que desagrupar campos para poder
condicionarlos, y evita headers de grupo vacíos.

### R4 — Al ocultar un lookup (R2), todo flag que leía su valor manual debe re-apuntar a la fuente automática — [accionable]

Si volviste un `select` de lookup `conditionalDisplay`-dependiente de un flag
automático (R2), cualquier OTRO componente `conditional` que antes leía el VALOR
de ese select directamente queda roto: el select puede volverse visible sin que
el usuario haya tenido chance de elegir algo todavía, y el consumidor sigue
leyendo "vacío" justo cuando se vuelve visible.

**Fix:** todo flag que leía el valor del select manual debe re-apuntar a la MISMA
fuente automática que ya usa R2. Al revisar un schema: cualquier
`conditional.condition.fieldId` (o el equivalente que uses) que apunte a un
`select` que a su vez tiene `conditionalDisplay` es señal de que puede estar
leyendo un valor que todavía no tuvo chance de llenarse.

### R5 — Cuándo resuelve su `dynamicContent` un `info_text` OCULTO — [accionable; el gap original ya está resuelto en `main`]

Un `info_text` **oculto** (`hidden: true` o `hiddenOnMobile` en viewport móvil) NO
resuelve su `dynamicContent` por default: no se le pide nada al shared_resource y su
valor no existe para nadie. Resuelve **solo** en estos 4 casos (todos verificados en
`src/components/forms/form-renderer/FormRenderer.tsx`, `loadDynamicContent`):

1. Es el **`pk_field_id`** del form.
2. Es referenciado como `dataSource` (`sourceType: 'form_component'`) por OTRO
   `info_text` que sí está **visible** (#996).
3. Es referenciado como **`conditional.branches[].condition.fieldId`** de algún
   componente `type: "conditional"` (#2927).
4. Es **columna de un `shared_resource`** cuyo `source_form_id` es este form
   (`column_mapping`) — ver R14. **No aplica en forms públicos**: `master_data` no
   es legible por el rol anónimo, así que el fetch se saltea de entrada y el
   comportamiento cae, fail-closed, al de siempre (no resuelve).

**El caso 3 es el fix del gap histórico y YA ESTÁ EN `main`** (verificado contra
`origin/main` y `origin/qa`): un `conditional` SÍ puede leer un `info_text` oculto.
Una vez resuelto, el valor se espeja a `formData` (#2863), así que también lo ven
los `conditionalDisplay` y las `blockingRules`.

**Lo que sigue sin funcionar — el caso que hay que evitar al diseñar:** un
`info_text` oculto referenciado ÚNICAMENTE desde `conditionalDisplay.controlledBy`
(o desde la condición de una `blockingRule`) **no entra en ninguna de las 4
excepciones** → nunca resuelve → el consumidor lee `undefined` para siempre. El
síntoma es traicionero: con `not-equals "Sin datos"`, `undefined` da verdadero, así
que el campo queda SIEMPRE visible y el primer caso de prueba "pasa" sin probar
nada.

**Patrón correcto:** interponer un `type: "conditional"` (excepción 3) que lea el
`info_text` oculto, y condicionar la UI contra ESE `conditional` — nunca contra el
`info_text` oculto directo. Es exactamente el patrón de R2/R8.

> Y cuidado con la asimetría: para `blockingRules` el evaluador además exige que el
> controlador esté **visible ahora mismo** (`isComponentDisplayed`), con la excepción
> explícita de `calculation` y `conditional` (auto-calculados: su `hidden` se ignora).
> O sea: un `info_text` oculto **nunca** puede disparar una blocking rule, un
> `conditional` oculto **sí**. Ver §4.10.

### R6 — Bug de `.single()` en operaciones `first`/`last` — [informativo, ya corregido]

Un lookup `first`/`last` sin ninguna fila coincidente podía reventar en vez de
degradar con gracia (`.single()` lanza excepción con 0 filas; el fix cambió a
`.maybeSingle()`). No es algo que decidas al diseñar un schema — es un hecho de
plataforma ya corregido. Si ves un error crudo en un lookup `first`/`last` con 0
resultados, es la señal de que tu ambiente todavía no tiene el fix.

### R7 — El default de un flag automático no es lo mismo que "confirmado no" — [accionable]

Un flag `conditional` con `defaultValue` (ej. "0") representa DOS situaciones que
un consumidor no debe confundir: (a) "todavía no hay dato suficiente para
evaluar" y (b) "se evaluó y dio negativo de verdad". Ambas dan el mismo valor de
salida, pero solo (b) debería activar la rama negativa de la UI.

**Fix:** encadená un flag de precondición ("¿ya se completó el paso previo del
que depende esto?") y exigí AMBAS condiciones en el `conditionalDisplay` del
consumidor (`conditionsLogic: "AND"`, un elemento por precondición + el valor
negativo real). Si tu campo condicionado aparece ANTES de que el usuario complete
un paso previo, esta es la causa más probable.

**Mitigación parcial de plataforma, de alcance ACOTADO** (no te exime del fix de
arriba): el evaluador de `conditional` sabe dejar el resultado *pendiente*
(`undefined`, ni la rama ni el `defaultValue`) mientras el fetch del controlador
todavía no resolvió para la combinación de filtros vigente. Pero **solo** cubre el
caso de un controlador `info_text` con **exactamente UN** `dataSource` de tipo
`shared_resource` **con `dynamicFilter.dependsOn`, fuera de un repetidor**.
Multi-fuente, `sourceType: 'form_component'`, o dentro de un repetidor → devuelve
`null` ("no puedo huellar esto con confianza") y se evalúa como siempre, con el
default prematuro. Si esa combinación ya falló una vez (recurso borrado, RLS, sin
red) tampoco espera: cae al `defaultValue`.

### R8 — Un `info_text` sin datos se OCULTA, no se muestra vacío — [accionable]

Un texto informativo sin nada que decir es ruido. Dos trampas del motor a
conocer:

- **El servicio devuelve el literal `'Sin datos'`**, no cadena vacía, cuando un
  `dynamicContent` alimentado por `shared_resource` no resuelve nada. El operador
  correcto para el flag de "¿hay datos?" es `not-equals` contra el literal
  `Sin datos` — `not-empty` siempre da verdadero acá. (Se puede cambiar ese
  fallback por cadena vacía con `dynamicContent.emptyPlaceholderBehavior: "empty"`,
  config **por componente**, no por placeholder — pensado para PKs concatenadas
  donde el sobrante no debe ensuciar la clave. Si lo usás, el flag va contra
  `is-empty`/`not-empty`, no contra el literal.)
- **El texto fijo del template cuenta como contenido.** Un template
  `"Rótulo: {{x}}"` nunca queda vacío porque el rótulo siempre está.

**Patrón correcto — separar rótulo de valor, y leer el raw con un `conditional`:**
un `info_text` oculto hermano cuyo `template` es SOLO `{{placeholder}}` (sin rótulo
fijo), un `type: "conditional"` que evalúa contra ESE raw, y el `info_text` visible
condicionado contra el `conditional`.

⚠️ **No condiciones el visible contra el raw oculto directamente**: por R5, un
`info_text` oculto solo resuelve si algo de la lista de 4 excepciones lo referencia,
y `conditionalDisplay.controlledBy` **no** es una de ellas. El `conditional`
intermedio es lo que hace que el raw resuelva (excepción 3) — no es una capa
decorativa, es el mecanismo.

```json
{
  "id": "comp-ciudades-por-depto-raw",
  "type": "info_text",
  "label": "Interno — placeholder ciudades (raw)",
  "hidden": true,
  "required": false,
  "dynamicContent": {
    "template": "{{ciudades}}",
    "dataSources": [{
      "id": "ds-ciudades",
      "sourceType": "shared_resource",
      "resourceId": "<uuid-recurso-ciudades>",
      "operation": "list",
      "fields": ["nombre"],
      "dynamicFilter": { "dependsOn": "comp-departamento", "field": "departamento_id" },
      "placeholder": "ciudades"
    }]
  }
}
```

```json
{
  "id": "comp-flag-hay-ciudades",
  "type": "conditional",
  "label": "Interno — ¿hay ciudades para el depto elegido?",
  "hidden": true,
  "required": false,
  "conditional": {
    "branches": [{
      "id": "branch-hay",
      "condition": { "fieldId": "comp-ciudades-por-depto-raw", "operator": "not-equals", "compareValue": "Sin datos" },
      "value": { "type": "static", "staticValue": "1" }
    }],
    "defaultValue": { "type": "static", "staticValue": "0" },
    "outputType": "string"
  }
}
```

```json
{
  "id": "comp-ciudades-por-depto-visible",
  "type": "info_text",
  "label": "Ciudades disponibles",
  "required": false,
  "content": "",
  "conditionalDisplay": { "controlledBy": "comp-flag-hay-ciudades", "showWhen": "equals", "value": "1" },
  "dynamicContent": {
    "template": "Ciudades disponibles: {{ciudades}}",
    "dataSources": [{
      "id": "ds-ciudades-2",
      "sourceType": "shared_resource",
      "resourceId": "<uuid-recurso-ciudades>",
      "operation": "list",
      "fields": ["nombre"],
      "dynamicFilter": { "dependsOn": "comp-departamento", "field": "departamento_id" },
      "placeholder": "ciudades"
    }]
  }
}
```

> El `raw` oculto resuelve porque el `conditional` lo referencia (R5, excepción 3);
> el `conditional` se espeja a `formData` (#2863) y por eso el `conditionalDisplay`
> del visible lo ve. Si cambiás cualquiera de las tres piezas, verificá la cadena
> completa: construila una vez en la UI y comparala con `forms_get_form`.

Y nunca sobreviven en producción textos de prueba en el template — el valor real
sale de un `dataSource` con `operation: "label"` sobre el select de la entidad, y
el rótulo describe lo que el dato ES, no confundir "lo ya registrado" con "lo que
el usuario está eligiendo ahora".

### R9 — `operation: "last"` devuelve UNA fila; "todos los valores" es `"list"` — [accionable]

`dynamicContent.dataSources[].operation` acepta
`count | list | first | last | max | min | value | label`. `last` (como `first`,
`max`, `min`) devuelve UNA sola fila. Si necesitás mostrar TODOS los valores
coincidentes, usá `list` (concatena con `', '`).

Señal para detectarlo al revisar: un `info_text` y un `select` sobre el MISMO
recurso que se contradicen — el select lista N opciones, el texto muestra 1.

### R10 — Todo maestro lleva el KIT COMPLETO — [accionable, tool: `forms_set_form_pk` + `forms_set_form_mode`]

Un form que alimenta un `shared_resource` (un "maestro"/dimensión) no está
terminado hasta tener las CUATRO piezas:

| # | Pieza | Cómo vía MCP |
|---|---|---|
| 1 | **Principal** | El form de alta/edición — `forms_create_form` |
| 2 | **PK** | `forms_set_form_pk(form_id, pk_field_id)` — el componente cuyo valor identifica la fila |
| 3 | **Prefill** | `forms_set_form_pk(form_id, pk_field_id, pk_prefill_enabled: true)` — editar en vez de duplicar |
| 4 | **Baja + reactivación** | Dos forms nuevos con `forms_set_form_mode(form_id, "deactivation" \| "activation", { targetFormId: <principal>, pkFieldId: <selector propio> })`. El de reactivación muestra una lista nativa que ignora su schema — ver §4.3.1 para que esa lista sea legible |

Reglas derivadas:

- **`pkFieldId` NO es opcional en los forms de modo.** Un form de modo con
  `pkFieldId: null` "se ve bien" en la UI y recién falla al enviar, con
  "Configuración incompleta". Auditá por VALOR, no por presencia de la clave.
- **El PK del form de baja/reactivación debe ser el MISMO campo** que el
  `pk_field_id` del principal. Si apuntan a campos distintos, el valor enviado
  nunca matchea la fila destino: baja/reactivación quedan silenciosamente
  inertes.
- Un maestro sin el kit se degrada solo: sin PK/prefill se duplica en vez de
  corregirse; sin baja, lo retirado sigue ofreciéndose en todos los forms
  consumidores.
- **Los catálogos chicos NO son excepción.** Son maestros; llevan el kit igual.
- **`pk_prefill_enabled` y `offline_enabled` no combinan** — el sistema offline
  solo soporta el modo de llenado normal. Si el pedido arma un maestro con prefill
  (siguiendo este R10 al pie de la letra) Y además pide que ese mismo form
  principal funcione offline, avisá el conflicto explícitamente. Ver §4.11.
- `form_mode` acepta un tercer valor, `"activation"` (dar de alta/reactivar un
  registro en otro form), simétrico a `"deactivation"` — mismo `form_mode_config`
  shape `{ targetFormId, pkFieldId }`. Para volver a `"standard"` mandá
  `form_mode_config: null` explícito (es lo que hace la UI al cambiar de modo);
  para quitar la PK, `pk_field_id: null`.
- **`forms_set_form_pk` valida contra el schema real:** un `pk_field_id` que no sea
  un componente del form se rechaza ahí mismo (devuelve `updated:false` listando los
  componentes disponibles). Es la causa silenciosa #1 de "el prefill no hace nada",
  y por eso conviene setear la PK DESPUÉS de haber guardado el schema, no antes.

### R11 — Todo campo que compone el `pk_field_id` debe ser `required: true` — [accionable]

Si la PK del form es un concatenado de campos (ej. un `info_text` con
`dynamicContent` que arma `"{{cedula}} - {{producto}}"`) y alguno puede quedar
vacío al enviar, la PK sale malformada y el upsert de prefill (R10) deja de
matchear filas — se crean duplicados con PK basura. Todo campo que alimenta el
`pk_field_id`, directo o vía la rama activa de un `conditional`, va
`required: true`, sin excepción.

### R12 — El nombre de columna de un maestro se deriva del LABEL, no del `comp-id` — [accionable — auditar antes de renombrar]

Cuando un form alimenta un `shared_resource`, las columnas del maestro se nombran
a partir del **label** de cada componente. Renombrar un label —aunque sea solo
cosmético— cambia el nombre de columna la próxima vez que el recurso se repuebla,
y **toda referencia del schema que apunte al nombre viejo deja de resolver**:
`dataSource.dynamicFilter.field`, `labelField`, `valueField`, y los `fields[]` de
un `dynamicContent`.

El modo de fallar es silencioso: el lookup no da error, devuelve **0 filas**.

**Regla:** después de renombrar labels de un form que alimenta un maestro,
reconciliá TODAS las referencias del schema contra los nombres reales de columna
(`forms_list_shared_resources` te muestra el `column_mapping` actual). No alcanza
con revisar el componente que renombraste — hay que revisar quién lo *referencia*,
que suele ser otro componente o incluso otro form.

**Cómo leer `column_mapping`** (importa para no equivocar el lado): las **keys** son
los `comp-…` del form origen; los **values** son los nombres FÍSICOS de columna de la
tabla dinámica (snake_case sanitizado, derivado del label). Todo lo que apunta a
"una columna del recurso" —`dataSource.valueField`, `labelField`,
`dynamicFilter.field`, `dynamicContent.dataSources[].fields[]`, y el `column` de
`forms_check_shared_resource_values`— usa los **values**, nunca las keys.

`master_data` lleva además `field_labels` (mapping paralelo `field_id → label
humano`), agregado para que la UI no tenga que capitalizar el nombre de columna. **No
cambia nada de lo anterior**: el nombre físico de columna sigue derivándose del label
en cada repoblada, y un componente que ya no existe en el schema del form origen
aparece ahí como `"Campo eliminado del formulario"` — esa cadena en un
`field_labels` es señal directa de un `column_mapping` que apunta a un `comp-id`
muerto.

### R13 — El maestro se sincroniza `AFTER INSERT` (y solo en un UPDATE: la reactivación) — [accionable — importa para backfills/migraciones]

El trigger de sincronización (`sync_shared_resources`) corre **AFTER INSERT** de
`form_responses`. Cualquier modificación de `response_data` en filas EXISTENTES (un
patch, una corrección puntual, un backfill de migración) **no llega al maestro**. Los
datos quedan correctos en `form_responses` y el maestro sigue con el valor viejo.

**Única excepción real:** existe un segundo trigger,
`sync_shared_resources_on_reactivate`, **AFTER UPDATE OF `is_active`** — reactivar una
respuesta dada de baja la devuelve a la tabla dinámica del maestro. Es el único UPDATE
que sincroniza; **no** cubre cambios de `response_data`.

**La baja también se refleja (verificado en PROD, 2026-09-16):** tras
`forms_deactivate_responses` (o un form `deactivation`) la fila **sale** de TODOS los
shared_resources del form (comprobado con `forms_check_shared_resource_values`: el valor
pasa a `exists:false`). Y como el prefill por PK hace baja de la respuesta vieja +
inserción de la nueva, **reenviar con la misma PK sí actualiza el maestro** — es la vía
por MCP para corregir filas existentes sin repoblar desde la UI.

**Regla:** todo backfill sobre filas ya cargadas se cierra **repoblando el
maestro** (hoy solo desde la UI, y solo si el guardado dispara un delta real de
columnas o filtro — ver el gap corregido en §0) y se verifica contra la tabla
del maestro, no contra `form_responses`.

⚠️ Repoblar recrea las columnas con los labels ACTUALES — o sea que dispara R12.
Orden seguro: backfill → repoblar → reconciliar referencias → verificar contra el
maestro.

### R14 — Un campo interno calculado que es columna de maestro NO puede ser `info_text` oculto — [accionable]

La plataforma borra del `response_data` los `info_text` ocultos al enviar
(comportamiento correcto para un texto decorativo). Si ese componente está mapeado
como columna de un maestro, la columna queda vacía para siempre — sin ningún error:
el lookup que filtre por ella simplemente devuelve 0 filas.

Tipos que SÍ persisten estando ocultos: **`conditional`, `calculation` y `age`**
(el renderer los marca como auto-calculados y les ignora el `hidden`,
`conditionalDisplayUtils.ts:303`).

**Regla:** un campo interno que alimenta una columna de maestro se modela como
`conditional` (o `calculation` si es numérico), nunca como `info_text` oculto.

**La excepción existe, pero es frágil — no la elijas a propósito.** Hay un gate
`mustPersistHidden` que sí persiste un `info_text` oculto cuando es el `pk_field_id`
**o** cuando su `comp-id` está en el `column_mapping` de algún `shared_resource` cuyo
`source_form_id` es este form. Dos condiciones la anulan y las dos son silenciosas:
(a) **en un form público nunca se activa** — `shared_resources.master_data` no es
legible por el rol anónimo, así que el fetch ni se intenta; (b) ante cualquier error
(red, RLS) es **fail-closed**: vuelve al comportamiento viejo (no persiste). Además
es el ÚNICO camino: el wizard de carga masiva también excluye los componentes
`hidden` (§1.2), así que "se llena por bulk" no es una salida.

**Límite conocido:** un `conditional` solo devuelve un valor estático o el de UN
campo — no concatena. Una clave compuesta (`"{a}-{b}"`) no se puede construir hoy en
ningún tipo que persista oculto; el único armador de concatenaciones es
`info_text` + `dynamicContent` (con la fragilidad de arriba, o siendo el PK).

### R15 — El prefill revierte lo HEREDADO, nunca lo capturado por el usuario — [informativo, ya corregido]

Cuando un form con `pk_prefill_enabled` cambia a un PK que ya no matchea ningún
registro, hay que deshacer el prefill anterior sin tocar lo que el usuario ya
había capturado (incluidos los campos con los que buscó el registro). No es una
decisión de diseño de schema — es comportamiento de plataforma, ya corregido.
Mencionalo si ves un form que "se vacía" al cambiar de PK en medio del
diligenciamiento.

### R16 — Un multi-valor del legado entra como ARRAY, no como string — [accionable, aplica sobre todo en migraciones]

Los sistemas legados suelen guardar un multi-valor como un string con separador
(`"Rojo Verde Azul"`). El destino natural en DynamoForms es un `checkbox`
multi-select, que espera un **array**. Si entra el string crudo:

- un `dynamicFilter` sin `filterMode` compara por igualdad exacta — buscar
  `"Verde"` contra `"Rojo Verde Azul"` no matchea nunca, el desplegable
  dependiente sale vacío siempre, sin error;
- el consumidor necesita además `filterMode: "array-contains"`.

**Regla:** al migrar un multi-valor, partirlo a array en el pipeline y declarar
`filterMode: "array-contains"` en todo `dataSource.dynamicFilter` que filtre por
esa columna.

⚠️ `array-contains` compila a `LIKE '%"valor"%'` con comillas (serialización
jsonb): sirve para pertenencia a un array, **no** para matchear un prefijo de un
string plano.

---

## 3. Catálogo de tipos de componente

**Los 27 tipos, lista cerrada** (`src/types/formComponentTypes.ts`,
`FORM_COMPONENT_TYPES` — es la fuente única, con un guard de consistencia en CI que
valida los 4 sitios que la consumen):

```
text  textarea  number  currency  date  time  email  phone
select  radio  checkbox
image_single  image_multiple  file_single  file_multiple
signature  location  biometric  qr
info_text  calculation  conditional  link_required  auto_id  user  role  age
```

Cualquier `type` fuera de esa lista no existe — no lo inventes.

Todo componente comparte: `id, type, label, required, hidden?, hiddenOnMobile?,
groupId?, conditionalDisplay?, placeholder?, helpText?`.

**`hiddenOnMobile`** es un modificador poco conocido y muy útil: se comporta
EXACTAMENTE como `hidden` pero solo cuando el viewport es < 768px — no se renderiza,
se excluye de validación y no controla condicionales. Aplica también a `FormGroup`.
Ojo al combinarlo con una PK: un campo que alimenta el `pk_field_id` y está
`hiddenOnMobile` sí sigue persistiendo (misma excepción que `hidden`), justamente
para que el mismo form no dé una PK distinta en móvil.

### 3.1 Texto libre

**`text`** — Texto Normal. `maxLength` 300 por default del builder al agregar el
componente (`FormBuilder.tsx:410-417`) — editable, no es un tope de plataforma.
Input de una línea.
```json
{ "id": "comp-nombre-completo", "type": "text", "label": "Nombre completo", "required": true, "maxLength": 300, "placeholder": "Ej: Juana Pérez" }
```

`text` acepta además `textConfig` — validación por patrón, con máscara de entrada:
```json
{ "id": "comp-placa", "type": "text", "label": "Placa del vehículo", "required": true,
  "textConfig": { "presetId": "custom", "pattern": "^[A-Z]{3}[0-9]{3}$", "inputMask": "LLLNNN",
                  "validationMessage": "Formato esperado: 3 letras + 3 números", "examples": ["ABC123"] } }
```
`inputMask` usa `L` = letra y `N` = número. `presetId` apunta a un preset del builder
(o `"custom"`). Usalo en vez de validar a mano en un `conditional`.

**`textarea`** — Texto Grande. `maxLength` 1000 por default del builder
(`FormBuilder.tsx:410-417`) — editable, no es un tope de plataforma. Multilínea.
```json
{ "id": "comp-observaciones", "type": "textarea", "label": "Observaciones", "required": false, "maxLength": 1000 }
```

### 3.2 Selección

**`radio`** — Opción Única. Opciones estáticas (`options: [{label, value}]`). En la
práctica también soporta `dataSource` (ver "Camino B" en §4.1) aunque el toolbar
lo agrupa bajo "opciones estáticas".
```json
{ "id": "comp-tipo-visita", "type": "radio", "label": "Tipo de visita", "required": true,
  "options": [{ "label": "Programada", "value": "programada" }, { "label": "No programada", "value": "no_programada" }] }
```

**`checkbox`** — Opciones Múltiples. Estáticas o `dataSource`. El valor guardado es
siempre un **array**.
```json
{ "id": "comp-equipos-revisados", "type": "checkbox", "label": "Equipos revisados", "required": false,
  "options": [{ "label": "Extintor", "value": "extintor" }, { "label": "Botiquín", "value": "botiquin" }] }
```

**`select`** — Lista Desplegable. Soporta `selectionType: 'multiple'` y
`dataSource` (estático u origen shared_resource).
```json
{
  "id": "comp-ciudad", "type": "select", "label": "Ciudad", "required": true,
  "dataSource": {
    "type": "shared_resource", "resourceId": "<uuid-recurso-ciudades>",
    "valueField": "id", "labelField": "nombre",
    "optionsOrder": "label_asc",
    "dynamicFilter": { "dependsOn": "comp-departamento", "field": "departamento_id", "filterMode": "exact" }
  }
}
```

**Qué tipos aceptan `dataSource`** (más de los que sugiere el toolbar): `select`,
`radio`, `checkbox`, `user`, `number`, `email`, `currency`, `date`, `time`, `phone`.
Un `dataSource` sobre `number`/`date`/etc. reemplaza el input libre por un selector
contra el maestro.

`dataSource.optionsOrder` (`'source'` default = orden del recurso, `'label_asc'`,
`'label_desc'`) fija el orden de las opciones al renderizar — un maestro sin orden
propio se ve aleatorio para el usuario si no lo declarás.

`dataSource.dynamicFilter` tiene DOS modificadores independientes, no uno:
`filterMode` (`'exact'` default | `'array-contains'`, ver R16) y `matchMode`
(`'exact'` default | `'nit'`, match tolerante a NIT con o sin dígito de verificación).

### 3.3 Adjuntos e imágenes (Storage)

**`image_single` / `image_multiple`** — suben a Storage. `maxImages` (solo
multiple), `cameraOnly` (salta el diálogo galería/cámara y fuerza cámara trasera),
`includeText` (agrega descripción por imagen).
```json
{ "id": "comp-foto-evidencia", "type": "image_single", "label": "Foto de evidencia", "required": true, "cameraOnly": true, "includeText": false }
```

**`file_single` / `file_multiple`** — suben a Storage. `maxFiles`,
`acceptedFileTypes`.
```json
{ "id": "comp-soportes", "type": "file_multiple", "label": "Documentos de soporte", "required": false,
  "maxFiles": 5, "acceptedFileTypes": ["application/pdf", "image/jpeg", "image/png"] }
```

**Gotcha de UX:** `cameraOnly` solo respeta la cámara trasera en browsers mobile;
en desktop igual abre el selector de archivos estándar — es comportamiento normal
de la plataforma web, no un bug. Ninguno de los cuatro tipos es soportado en carga
masiva.

### 3.4 Captura especial (no viven en `response_data`)

**`signature`** — dibujada en la UI se guarda en `form_attachments`
(`attachment_type='signature'`), no en `response_data`. Vía MCP se diligencia con
`forms_begin_attachment_upload` + `forms_finish_attachment_upload` usando
`purpose: 'signature'`, que además escribe la URL en
`response_data[original_field_id]` — indistinguible de una firma dibujada. Ver §4.6.
```json
{ "id": "comp-firma-responsable", "type": "signature", "label": "Firma del responsable", "required": true }
```

**`location`** — se guarda en `form_locations`, no en `response_data`.
```json
{ "id": "comp-ubicacion-visita", "type": "location", "label": "Ubicación de la visita", "required": false }
```

`biometric` (§3.12) y `qr` (§3.13) comparten con estos el patrón de "maestro vía
shared_resource", pero **sus valores SÍ viven en `response_data`** — `biometric`
como objeto, `qr` como string plano + claves hermanas — por eso no están en este
grupo. `biometric` además escribe
una traza aparte en `biometric_audit` (que, ojo, **no** se borra en cascada al
borrar el form: queda huérfana por `SET NULL`).

### 3.5 Texto informativo y gate de interacción

**`info_text`** — no recibe input. `content` estático o `dynamicContent` (ver
§4.1 para el shape completo de `dynamicContent.dataSources[]`). Elegible como
`pk_field_id` (su valor se limpia de markdown de imágenes/links al usarse como
PK). Aplican R1, R5, R8 y R14 (arriba). Config propia además de `content`:
`showTitle` (mostrar el `label` al renderizar),
`dynamicContent.emptyPlaceholderBehavior` (`'sin_datos'` default | `'empty'`, por
componente) y `dynamicContent.dataSources[].isImage` (si el valor resuelto es una
URL de imagen, la auto-envuelve en `![alt](url)` antes de sustituir el placeholder,
sin que el autor escriba el markdown).

Dos whitelists más angostas que las de un `dataSource` normal (§4.1), propias
de `dynamicContent.dataSources[]`:
- **`dynamicFilter.dependsOn` de UN `info_text`** solo acepta como controlador
  `select | radio | checkbox | user | text | date | number | qr` — más angosta que
  el `dynamicFilter.dependsOn` de un `dataSource` normal (sin restricción de
  tipo). Un controlador fuera de esta lista no valida del lado del MCP; solo
  falla silenciosamente en runtime. Cuando el controlador es un `qr` en modo
  `read`, el motor **no** usa el string escaneado: redirige a la clave hermana
  `<fieldId>__match_id` (el `idField` heredado del maestro). Es lo que querés —
  pero explica por qué un filtro "por el QR" parece leer otra cosa.
- **`sourceType: 'form_component'`** (leer el valor de OTRO componente del
  mismo form como fuente) solo acepta como fuente
  `select | radio | checkbox | user | text | textarea | number | currency |
  email | phone | date | time | calculation | conditional | info_text` —
  excluye `image_*`, `file_*`, `signature`, `location`, `biometric`,
  `auto_id`, `link_required`, **y también `role`, `qr` y `age`** — que sí son
  válidos en otros contextos (`role` como controlador de `conditionalDisplay`,
  `qr` como `dynamicFilter.dependsOn`, los dos acá arriba; `age` como
  controlador, §3.9): no extrapoles de una whitelist a otra. Se excluye además
  el componente mismo, para evitar autorreferencia circular.

**`link_required`** — "Hipervínculo de Acción": gate por clic. Si `required:
true`, los componentes posteriores (en raíz o dentro del mismo grupo) quedan
ocultos hasta que el usuario hace clic en el enlace. `linkRequiredConfig: { url:
string; linkText: string }`.
```json
{ "id": "comp-terminos-servicio", "type": "link_required", "label": "Términos del servicio", "required": true,
  "linkRequiredConfig": { "url": "https://ejemplo.com/terminos", "linkText": "Leer términos y condiciones" } }
```
Es el **único tipo que bloquea offline** por completo (§4.11): un solo
`link_required` en el schema impide marcar el form como `offline_enabled`. Tampoco
se soporta en carga masiva, ni es controlador elegible de blocking rules ni de
`conditionalDisplay` (es presence-only, no almacena valor comparable).

### 3.6 Identidad y organización

**`user`** — selector de usuarios del proyecto (guarda un uuid). No confundir con
el control de acceso por rol del form (§4.9) — esto es un DATO de la respuesta.
```json
{ "id": "comp-responsable-asignado", "type": "user", "label": "Responsable asignado", "required": true }
```

**`role`** — selector de un rol del proyecto (`RoleSelector`) como DATO de la
respuesta — tampoco es el control de acceso del form.
```json
{ "id": "comp-rol-participante", "type": "role", "label": "Rol en la actividad", "required": false }
```

### 3.7 Autogenerado

**`auto_id`** — valor generado server-side al insertar la respuesta, según un
patrón configurable. Readonly para el usuario; excluido de validación y de bulk
upload (el server lo genera). Elegible como PK pero nunca dispara la dedup (es
siempre único).

**Herencia en task templates** [verificado en PROD 2026-09-18, forms-dynamo #923/#926]:
un `auto_id` del form ORIGEN se puede heredar a un campo `text` o `info_text` del
DESTINO — copia el valor ya generado (ej. `EXP-2026-0004`), típicamente protegido
(`isEditable: false`). **No** se hereda a otro `auto_id`: el destino genera su
propio consecutivo. Tampoco sirve como destino un `number` (el valor tiene prefijo y
guiones). Antes de ese cambio la UI y el pre-vuelo del MCP lo excluían como origen.
```json
{
  "id": "comp-numero-expediente", "type": "auto_id", "label": "Número de expediente", "required": false,
  "autoIdConfig": { "pattern": "EXP-{YYYY}-{SEQ}", "sequencePadding": 4, "sequenceReset": "yearly" }
}
```
Tokens de `pattern`: `{SEQ}`, `{YYYY}`/`{YY}`, `{MM}`, `{DD}`.
`sequenceReset`: `never | yearly | monthly`.

#### 3.7.1 Edad calculada (`age`) — [verificado contra código, 2026-09-27]

**Qué es:** años cumplidos, calculados server-side a partir de un campo `date`
de nacimiento. Reemplaza el patrón manual con `datediff` (ver §6) — ese patrón
redondea mal y `age` no.

```jsonc
{
  "id": "comp-edad",
  "type": "age",
  "label": "Edad",
  "required": false,
  "age": {
    "birthDateFieldId": "comp-fecha-nacimiento",
    "referenceDate": { "source": "submission" }
  }
}
```
Variante con fecha de corte propia: `"referenceDate": { "source": "field", "fieldId": "comp-fecha-corte" }`.

La clave del contrato es literal **`age`** (nunca `ageConfig`/`age_config`). No
hay `decimalPlaces`, no hay `unit`, no hay `format` — el shape es exactamente el
de arriba.

**Reglas del contrato:** `birthDateFieldId` es obligatorio y debe apuntar a un
componente `type: "date"` existente. Con `source: "field"`, el `fieldId` debe ser
otro `date` y **no puede ser el mismo** que el de nacimiento — el builder lo
rechaza.

**Cómo calcula:** `años = refY − birthY − (1 si (refM, refD) < (birthM, birthD))`
— truncado por aniversario de calendario, **nunca división ni redondeo**.

**Tipo del valor guardado:** número JSON entero (`34`, no `"34"`) — a diferencia
de `calculation`, que guarda string.

**`null` cuando:** el nacimiento está vacío/inválido, la referencia está
vacía/inválida, o el nacimiento es posterior a la referencia. Nacimiento ==
referencia → `0`.

**Fecha de referencia por defecto (`source: "submission"`):** `filled_at_local`
si la respuesta es offline, si no `created_at` de la fila; zona horaria
`forms.window_timezone` si es distinta de `'UTC'`, si no `America/Bogota`.
Editar una respuesta vieja **no** recalcula contra `now()` — la edad de la
persona no cambia por un UPDATE.

**`required` es siempre `false`** — lo genera el servidor, igual que `auto_id`;
el builder lo fuerza y tampoco se valida client-side (mismo trato que `auto_id`
en `FormRenderer`).

**Persiste estando `hidden: true`** (R14).

**El servidor manda:** el valor que se ve en builder/preview es una vista previa
(`shared/derivedFields/age.ts`); el motor autoritativo es SQL y recalcula al
guardar, pisando cualquier valor que mande el cliente — mismo principio que ya
aplica a `calculation`.

**El nombre de la clave es literal `age`.** Un typo (`ageConfig`) hoy se rechaza
antes de escribir — con `DERIVED_CONFIG_INVALID` desde MCP y con **SQLSTATE
22023** desde la RPC (`20261001090000_forms_validate_derived_components.sql`),
que es la frontera que ningún caller puede saltear. Antes de ese guard se
guardaba en silencio y el motor borraba la clave en cada envío (incidente real,
12 h de respuestas sin edad).

**Repeaters:** un nacimiento dentro del mismo repeater que el `age` da un valor
por instancia (array); una referencia escalar se difunde a todas las instancias
— mismo patrón que `calculation` (§3.8).

**Como controlador / operando:** elegible como controlador en ambas whitelists
de §3.9 (comparación numérica, ej. `< 18`). Como operando de `calculation`: el
motor lo computa si el schema lo referencia (vía MCP), pero el picker de
operandos del builder **no lo ofrece** (`FormComponentEditor.tsx:3049`) — igual
que pasa con `date`/`time` en operaciones aritméticas. No extrapoles de una
whitelist a otra (§3.5).

**Bulk upload:** ver §1.2 (gap #5865).

**Límite explícito:** `age` **no** es fuente elegible de
`dynamicContent.dataSources[].sourceType: 'form_component'` (§3.5) — el picker
no lo ofrece.

### 3.8 Numérico y cálculo

**`number`** — tres modos, no dos:

- **Manual (default):** input libre. Con `numberConfig.displayFormat: "percentage"`
  se muestra al usuario como `N%` pero se almacena `N/100` (0–1) — usalo cuando el
  dato conceptualmente es una proporción, no cuando el usuario espera ver "45".
- **Con `dataSource`:** renderiza un selector (Popover + Command) sobre un
  `shared_resource` en vez de input libre — igual que `select`.
- **Modo conteo (`numberConfig.mode: "count"`):** el campo se vuelve **readonly**
  y se autocalcula: cuenta cuántos valores tiene OTRO componente del mismo form
  (`countSourceComponentId`) — si la fuente es un array (checkbox/select múltiple),
  cuenta elementos; si es escalar no vacío, cuenta 1; vacío, cuenta 0. Útil para
  "cuántos ítems se seleccionaron arriba" sin que el usuario tenga que sumarlo a
  mano. `mode` y `dataSource` son mutuamente excluyentes en la práctica — no
  combines los dos en el mismo componente.

```json
{ "id": "comp-item-inventario", "type": "number", "label": "Ítem de inventario", "required": true,
  "dataSource": { "type": "shared_resource", "resourceId": "<uuid>", "valueField": "codigo", "labelField": "nombre" } }
```
```json
{ "id": "comp-cantidad-seleccionada", "type": "number", "label": "Cantidad seleccionada", "required": false,
  "numberConfig": { "mode": "count", "countSourceComponentId": "comp-items-elegidos" } }
```

**`currency`** — con `currencyConfig`.
```json
{ "id": "comp-valor-pagado", "type": "currency", "label": "Valor pagado", "required": true,
  "currencyConfig": { "code": "COP", "thousandSeparator": ".", "decimalSeparator": ",", "showSymbol": true } }
```

**`calculation`** — opera sobre otros campos numéricos. Persiste incluso
`hidden: true` (a diferencia de `info_text`) — ver R14.

**Autoritativo en el servidor (ADR-0169).** Lo que ves en el navegador mientras
llenás el form es solo una previsualización: el valor que efectivamente queda en
`response_data` lo recalcula el servidor a partir de `calculation.operation` +
`operands` en el momento del insert, no lo que mandó el cliente. Si un caller
manda un valor propio para un componente `calculation` — por
`forms_submit_public_response`, `forms_submit_private_response` o
`forms_submit_task_response`, sea API o MCP — ese valor se **ignora**: el
servidor siempre recalcula y sobreescribe con su propio resultado. No asumas que
podés inyectar o corregir a mano un total vía API/MCP — para cambiar el
resultado hay que corregir los `operands` (los campos de origen), nunca el
`calculation` en sí.
```json
{
  "id": "comp-total", "type": "calculation", "label": "Total", "required": false,
  "calculation": {
    "operation": "multiply",
    "operands": [{ "type": "field", "fieldId": "comp-cantidad" }, { "type": "field", "fieldId": "comp-precio-unitario" }],
    "decimalPlaces": 2
  }
}
```
`operation`: `add | subtract | multiply | divide | datediff | timediff`.
`operands[].type`: `static` (con `value`) o `field` (con `fieldId`). Para
`datediff` cada `value` estático es una fecha ISO `YYYY-MM-DD`; para `timediff`,
`HH:MM` 24h. `diffUnit` (`days | hours | minutes`, default `days`/`hours` según
operación) fija la unidad del resultado de `datediff`/`timediff`.
**Signo:** `datediff(a, b) = b − a` [verificado en PROD 2026-09-17]: con
`a = fecha límite` y `b = fecha de cierre`, un cierre 1 día tarde da `1`. Si un
operando está vacío, el resultado queda `""` (no `0`).
`displayFormat: 'currency'` reusa el `currencyConfig` del mismo componente para
mostrar el resultado formateado (el storage siempre queda crudo/canónico).

```json
{
  "id": "comp-dias-de-plazo", "type": "calculation", "label": "Días entre inicio y fin", "required": false,
  "calculation": {
    "operation": "datediff",
    "operands": [{ "type": "field", "fieldId": "comp-fecha-inicio" }, { "type": "field", "fieldId": "comp-fecha-fin" }],
    "diffUnit": "days"
  }
}
```

Para calcular una **edad en años** no se usa este patrón (`datediff` +
`divide(365.25)`) — existe el tipo nativo `age` (§3.7.1). Este ejemplo sigue
siendo la forma correcta para días transcurridos y plazos.

### 3.9 Lógica condicional

**`conditional`** — equivalente a un `CASE WHEN` SQL: evalúa `branches` en orden
y asigna el valor de la PRIMERA rama cuya condición matchea; si ninguna matchea,
asigna `defaultValue`. **Siempre `hidden: true`** (R1). Persiste oculto (a
diferencia de `info_text` — ver R14). Es el tipo más referenciado por el
checklist de ADR-22 (R1, R2, R4, R5, R7, R9, R14 giran sobre él).

```json
{
  "id": "comp-nivel-riesgo", "type": "conditional", "label": "Nivel de riesgo (interno)",
  "hidden": true, "required": false,
  "conditional": {
    "branches": [
      {
        "id": "branch-alto",
        "condition": { "fieldId": "comp-puntaje", "operator": "gte", "compareValue": "80" },
        "value": { "type": "static", "staticValue": "alto" }
      },
      {
        "id": "branch-medio",
        "condition": { "fieldId": "comp-puntaje", "operator": "gte", "compareValue": "50" },
        "value": { "type": "static", "staticValue": "medio" }
      }
    ],
    "defaultValue": { "type": "static", "staticValue": "bajo" },
    "outputType": "string"
  }
}
```

Shape completo (`FormComponent.conditional`):
- `branches[].condition`: `{ fieldId, operator, compareValue }`. `operator`
  acepta `equals | not-equals | contains | not-empty | greater-than | less-than
  | gte | lte | in` — `compareValue` es SIEMPRE string en la config (con `in`,
  una lista separada por comas que se castea del lado del evaluador).
- `branches[].value` y `defaultValue`: unión discriminada —
  `{ type: "static", staticValue: string | number }` o
  `{ type: "field", fieldId: string }` (copia el valor de otro campo).
- `outputType: "string" | "number"` — con `"number"`, `decimalPlaces` opcional
  redondea el resultado.
- **Límite conocido** (ver R14): una rama solo devuelve un valor estático o el
  de UN campo — no concatena. Para una clave compuesta (`"{a}-{b}"`) no alcanza
  con `conditional`.

⚠️ **Los DOS juegos de operadores del motor no son el mismo — es la confusión más
cara del schema:**

| Dónde | Campo | Operadores válidos |
|---|---|---|
| `conditional.branches[].condition` | `operator` | `equals · not-equals · contains · not-empty · greater-than · less-than · gte · lte · in` |
| `conditionalDisplay` y `blockingRules[].conditions[]` | `showWhen` | `equals · not-equals · contains · not-contains · not-empty · is-empty · greater-than · less-than · all-selected · not-all-selected` |

`gte`/`lte`/`in` existen SOLO en `conditional`; `not-contains`, `is-empty`,
`all-selected` y `not-all-selected` existen SOLO en `conditionalDisplay`/
`blockingRules`. Un operador del juego equivocado no valida en ningún lado: falla
en silencio en runtime. Los cuatro sin `value` (`is-empty`, `not-empty`,
`all-selected`, `not-all-selected`) se resuelven solos — `all-selected` lee las
`options` vivas del controlador. Para bloquear "salvo que estén TODAS marcadas" el
operador correcto es `not-all-selected`, no la negación manual de `all-selected`.

**Qué tipos pueden ser CONTROLADOR** — y ojo, **son DOS whitelists distintas, no
una**, y el código dice explícitamente que difieren a propósito:

| Dónde | Constante | Tipos elegibles |
|---|---|---|
| `conditionalDisplay` (campo o grupo) y `blockingRules[].conditions[]` → `controlledBy` | `ELIGIBLE_CONTROLLER_TYPES` (`ConditionalDisplayEditor.tsx`) | `select radio checkbox text textarea number currency email phone user` **`role`** `date time calculation conditional info_text* age` |
| `conditional.branches[].condition` → `fieldId` | `BRANCH_ELIGIBLE_CONTROLLER_TYPES` (`FormComponentEditor.tsx`) | los mismos **MENOS `role`** |

O sea: un componente `role` sirve para mostrar/ocultar un campo o para bloquear el
envío, pero **NO es elegible como controlador de una rama de `conditional`** — el
picker "SI el campo" no lo ofrece. Si tu diseño necesita ramificar por el `role`
capturado, interponé otro campo (o replicá la lógica en `conditionalDisplay`). La
divergencia es deliberada (residuo #2874, no se unificó en #2863); no asumas que se
va a corregir sola ni la "arregles" escribiendo el schema a mano por MCP sin probarlo.

`* info_text` solo cuenta, en AMBAS whitelists, si tiene `dynamicContent` configurado
(un `info_text` estático no tiene valor calculado que evaluar); ese filtro extra lo
aplica `isEligibleController`. **Excluidos a propósito de las dos**: `signature`,
`location`, `image_*`, `file_*`, `link_required`, `biometric` — y tampoco están `qr`
ni `auto_id`. Son presence-only o generados, y no sirven como disparadores de lógica
cross-field.

**Comparaciones de orden:** `greater-than`/`less-than` detectan fecha ISO
(`YYYY-MM-DD`) y hora 24h (`HH:MM[:SS]`) y las comparan como string (orden
lexicográfico = orden cronológico); cualquier otra cosa va por `parseFloat`. Por eso
comparar una fecha con formato `DD/MM/YYYY` en un `conditionalDisplay` no ordena:
el `dateFormat` es presentación, la comparación quiere el canónico.

### 3.10 Fecha y hora

**`date`** — con `dateFormat`: `YYYY-MM-DD | DD/MM/YYYY | MM/DD/YYYY`.
```json
{ "id": "comp-fecha-visita", "type": "date", "label": "Fecha de la visita", "required": true, "dateFormat": "DD/MM/YYYY" }
```

**`time`** — sin config de formato propia.
```json
{ "id": "comp-hora-inicio", "type": "time", "label": "Hora de inicio", "required": false }
```

Los dos aceptan **`defaultToNow: true`**: precargan fecha/hora actual al abrir el
form. Es la forma correcta de "fecha de registro" — no la pidas como campo
obligatorio que el usuario tipea.

Si lo que se necesita es la edad a partir de una fecha de nacimiento, el tipo es
`age` (§3.7.1), no un `calculation` sobre dos `date`.

### 3.11 Contacto

**`email`**, **`phone`** — sin config especial más allá de `required`/`maxLength`.
```json
{ "id": "comp-correo", "type": "email", "label": "Correo electrónico", "required": true }
{ "id": "comp-telefono", "type": "phone", "label": "Teléfono de contacto", "required": false }
```

### 3.12 `biometricConfig` completo (para el tipo `biometric`)

Dos modos independientes:

| Modo | Propósito | Qué guarda |
|---|---|---|
| `capture` | Registrar un rostro nuevo | `{ descriptor: number[128], photoUrl }` |
| `match` | Identificar contra un maestro de rostros | `{ matchedLabel, confidence, capturedPhotoUrl }` |

```json
{
  "id": "comp-captura-rostro", "type": "biometric", "label": "Registro facial", "required": true,
  "biometricConfig": { "mode": "capture" }
}
```
```json
{
  "id": "comp-identificacion-facial", "type": "biometric", "label": "Identificación facial", "required": true,
  "biometricConfig": {
    "mode": "match", "resourceId": "<uuid-recurso-rostros>",
    "descriptorField": "rostro", "labelField": "nombre", "confidenceThreshold": 0.65
  }
}
```

El "maestro de rostros" es un `shared_resource` normal creado a partir de un form
con un campo `text` (nombre) + un campo `biometric` en modo `capture` — no existe
un módulo separado. Umbral de confianza recomendado según escenario: 0.65 default
(condiciones reales), 0.75 (buena luz), 0.85+ (uso de seguridad crítico). Requiere
interacción física con cámara, así que no tiene sentido en carga masiva — ojo, el
código **no** lo excluye del template de bulk (§1.2): la columna aparece igual, no
la uses. Sí funciona **offline**: los modelos de `face-api` ya viven en
`/public/models` y el maestro va por shared_resource pre-descargado.

### 3.13 `qrConfig` completo (para el tipo `qr`) — "Código QR"

Estructuralmente calcado del patrón `biometric` de arriba: dos modos
independientes, con el mismo patrón de "maestro vía shared_resource".

| Modo | Propósito | Qué guarda |
|---|---|---|
| `generate` (default al agregar el componente) | Genera un token en vivo y lo renderiza como QR — el form ES el maestro | Un string en `response_data[fieldId]`: `"<payloadNamespace>:<token>"` (o solo `<token>` sin namespace) **+** la URL del PNG hi-res en la clave hermana `response_data["<fieldId>__qr_url"]` |
| `read` | Escanea un QR con la cámara y lo matchea contra un `shared_resource` | El string escaneado en `response_data[fieldId]` **+** el valor heredado (`idField` del recurso) en la clave hermana `response_data["<fieldId>__match_id"]` |

El valor del campo `qr` es **siempre un string plano**, nunca un objeto — convertirlo
rompería la validación, el `->>` del trigger de sincronización del maestro y el render
de Respuestas. Los sufijos `__qr_url` / `__match_id` se declaran en un solo lugar
(`src/utils/qrFieldKeys.ts`); **no los hardcodees** en ningún schema ni script. Esas
claves hermanas NO están en `column_mapping` (no son ids de componente), así que el
trigger del maestro las ignora sin efecto colateral.

```json
{
  "id": "comp-qr-activo", "type": "qr", "label": "Código del activo", "required": true,
  "qrConfig": { "mode": "generate", "payloadNamespace": "ACTIVO" }
}
```
```json
{
  "id": "comp-escaneo-activo", "type": "qr", "label": "Escanear activo", "required": true,
  "qrConfig": {
    "mode": "read", "payloadNamespace": "ACTIVO", "resourceId": "<uuid-recurso-activos>",
    "matchField": "codigo_qr", "idField": "activo_id"
  }
}
```

`payloadNamespace` es lo que hace automático el match entre un `generate` y su(s)
`read` correspondiente(s) — compartí el mismo namespace en ambos lados. El
"maestro" es, otra vez, un `shared_resource` normal creado a partir de un form
con un campo `qr` en modo `generate` (+ los demás campos descriptivos que
quieras exponer) — no hay módulo separado, igual que con `biometric`.
`required: true` en modo `read` exige que exista match (`fieldId__match_id`
poblado), no solo que se haya escaneado algo — un escaneo sin match no satisface
un campo obligatorio. A diferencia de `signature`/`location` (§3.4), el valor de
`qr` SÍ vive en `response_data` — no en `form_attachments` ni `form_locations`.
**Estado en las otras tipologías:** `qr` **no** está en la lista de exclusión de la
carga masiva ni en `OFFLINE_INCOMPATIBLE_TYPES`, así que ninguna de las dos lo bloquea
— pero tampoco está documentado ni cubierto por tests en ninguna de las dos, y el modo
`read` necesita cámara y el maestro pre-descargado. Trátalo como **no verificado**: si
el pedido lo necesita en bulk, offline o herencia de task template, construilo una vez
y medí el comportamiento real antes de prometerlo.

### 3.14 Grupos y repetidores (`FormGroup`)

No es un `type` de componente — es el contenedor. Todo componente puede tener
`groupId` apuntando a un `FormGroup`:

```typescript
interface FormGroup {
  id: string; title: string; description?: string; expanded?: boolean;
  hidden?: boolean; hiddenOnMobile?: boolean;
  // MISMO shape que el de un componente: forma legacy de 1 condición
  // { controlledBy, showWhen, value } o forma multi { conditions[], conditionsLogic }.
  // conditionsLogic acepta "AND" | "OR" (OR verificado en PROD: "visible si estado
  // = A o estado = B" con dos conditions sobre el mismo controlador).
  // `showWhen` acepta los 10 operadores de la tabla de §3.9, no solo equals/not-equals.
  conditionalDisplay?: ConditionalDisplayConfig;
  isRepeater?: boolean;
  repeaterMode?: 'static' | 'dynamic' | 'manual';
  repeaterCount?: number;             // si mode === 'static'
  repeaterCountFieldId?: string;      // si mode === 'dynamic'
  repeaterListCountMode?: 'selected' | 'unselected' | 'all';
  repeaterMin?: number; repeaterMax?: number;   // tope de sistema: 20 instancias
}
```

Un grupo `isRepeater: true` guarda los valores de sus campos como **arrays
paralelos** (`response_data[componentId][i]`), no como array de objetos. Modo
`dynamic`: el controlador (`repeaterCountFieldId`) puede ser
`number, checkbox, select, radio, text, textarea`; si su valor es un array (o
JSON-string de array) el count es `array.length`; si es checkbox/select múltiple,
el count sigue `repeaterListCountMode`; si es escalar numérico, `parseInt`.

```json
{
  "id": "group-actividades", "title": "Actividades realizadas", "isRepeater": true,
  "repeaterMode": "manual", "repeaterMin": 1, "repeaterMax": 10
}
```

El tope de sistema (`REPEATER_SYSTEM_MAX = 20`) manda sobre `repeaterMax`: no lo
superes en el schema, no se respeta.

### 3.15 `schema.layout` — el orden visual, que NO sale de `components[]`

El `FormSchema` completo es `{ components[], groups[], layout?, blockingRules? }`.

```typescript
layout?: Array<{ kind: 'group' | 'component'; id: string }>;
```

`layout` es la **mezcla ordenada** de grupos y componentes sueltos en la raíz — es lo
que decide el orden con que el usuario ve el formulario. Si lo omitís, el builder lo
reconstruye poniendo **todos los grupos primero** y después los componentes sin grupo,
que casi nunca es el orden que el negocio pidió.

**Regla al construir un schema por MCP:** si el form mezcla grupos con campos sueltos,
mandá `layout` explícito. Si es todo plano (sin grupos), podés omitirlo. Los
componentes DENTRO de un grupo se ordenan por su orden en `components[]`, no por
`layout` (`layout` solo lista el grupo como una unidad).

---

## 4. Integrabilidad — mecanismo por mecanismo

### 4.1 Recursos compartidos (Shared Resources)

**Tools:** `forms_create_shared_resource`, `forms_list_shared_resources`,
`forms_check_shared_resource_values`.

```
forms_create_shared_resource({
  project_id, source_form_id, name,
  selected_columns: ["comp-nombre", "comp-cedula", "comp-categoria"],
  conditional_filter: null
})
→ { resourceId: "<uuid>" }
```

`selected_columns` son los `comp-...` REALES del form origen — confirmalos con
`forms_get_form({ form_id: source_form_id })` antes de llamar, no los inventes.
`source_form_id` tiene que pertenecer al MISMO `project_id` (la RPC lo valida y
rechaza si no). El recurso se puebla con los datos YA existentes al crearlo —
después se sincroniza vía trigger **solo en INSERT** de respuestas nuevas al form
origen (R13: un backfill sobre filas existentes no lo actualiza automático).

**Tope de columnas:** el wizard de la UI (`ColumnSelector`, invocado con
`maxColumns={20}`) limita `selected_columns` a **20** — convención de producto, no un
límite que `forms_create_shared_resource` valide server-side (la RPC solo exige un
array no vacío). Para que el recurso siga siendo editable desde la UI después, no
superes 20 columnas.

`conditional_filter` (opcional, filtra qué respuestas del form origen entran al
recurso) tiene este shape, no un objeto libre:
```json
{ "field_id": "comp-estado", "field_label": "Estado", "operator": "equals", "value": "activo" }
```
`operator` acepta `equals | not-equals | contains | not-contains`. Excluí de
`field_id` los tipos no relacionales (firma, ubicación, imágenes) — no tienen
sentido como filtro.

**Consumir el recurso** en otro form, dentro de `dataSource`:
```json
"dataSource": {
  "type": "shared_resource", "resourceId": "<uuid-del-recurso>",
  "valueField": "id", "labelField": "nombre",
  "staticFilter": { "field": "activo", "value": "true" },
  "dynamicFilter": { "dependsOn": "comp-otro-campo", "field": "columna_del_recurso", "filterMode": "exact" }
}
```
`dynamicFilter.filterMode`: `'exact'` (default) o `'array-contains'` (columna
del recurso es un array jsonb — ver R16).

**Validar valores antes de una carga masiva/migración:**
```
forms_check_shared_resource_values({ resource_id, column: "cedula", values: ["123", "456"] })
→ [{ value: "123", exists: true }, { value: "456", exists: false, near_match: "465" }]
```
Hasta **100 valores** por llamada, y **nunca** devuelve el contenido del maestro:
vos aportás los candidatos, el server solo confirma cuáles existen. `column` tiene
que ser uno de los **values** de `column_mapping` (los nombres físicos de columna,
no los `comp-id` que son las keys — ver R12); una columna inválida se rechaza
listando las válidas. `near_match` es el único valor real cuya forma normalizada
(sin tildes, minúsculas, sin espacios/guiones) coincide — viene `null` si no hay
ninguno **o si hay más de uno**, para no ser ambiguo. Un valor `exists:false` sin
`near_match` es un mapeo roto: la fila que lo use no resolverá ninguna opción —
detectalo ANTES de cargar, no después. Un `resource_id` que no existe (o que RLS no
te deja ver) responde `exists:false` para todo: no confundas eso con "el maestro
está vacío".

**"Camino B" — `valueField` apuntando a una columna ARRAY:** un `radio`/`select`
single cuyo `valueField` apunta a una columna jsonb array del recurso guarda el
array completo como JSON-string en `formData`; otros componentes (grupo
repetidor, `info_text`) lo consumen para parametrizar su cantidad de instancias o
su contenido. Útil cuando "elegir una fila del maestro" implica "traer N
sub-ítems asociados a esa fila".

### 4.2 Plantillas de tarea (Task Templates)

**Tools:** `forms_create_task_template`, `forms_update_task_template`,
`forms_list_task_templates`, `forms_list_tasks`.

Los 4 tabs en un solo llamado:

```
forms_create_task_template({
  project_id, source_form_id, target_form_id, title: "Revisión de solicitud",
  description: "Se dispara al registrar una inscripción nueva",
  assignment: { type: "static_role", role_id: "<uuid-rol-revisor>" },
  due_days: 3, min_days: 0,
  inheritance_mapping: {
    "comp-nombre-destino": { sourceFieldId: "comp-nombre-origen", isEditable: false }
  },
  inheritance_group_mapping: {
    "group-detalle-destino": { sourceGroupId: "group-detalle-origen", isEditable: true }
  },
  filters: [{ field_id: "comp-estado-origen", operator: "equals", value: "pendiente" }]
})
```

`assignment` es una unión discriminada — elegí UNA forma:
- `{ type: "static", user_id }` — usuario fijo del proyecto.
- `{ type: "static_email", email }` — email externo fijo.
- `{ type: "static_role", role_id }` — rol fijo (pool, sin resolver a una
  persona puntual).
- `{ type: "dynamic", source_field_id, kind: "user"|"email"|"role" }` — resuelto
  por respuesta, desde un campo del form ORIGEN de tipo compatible con `kind`.

La tool valida en pre-vuelo (SIN escribir si falla) que `source_form_id`/
`target_form_id` existan, sean del mismo proyecto que la plantilla, que cada
clave de `inheritance_mapping` sea un componente real del form DESTINO y su
`sourceFieldId` uno del ORIGEN de tipo compatible, ídem `inheritance_group_mapping`
contra `groups`, y que cada `filters[].field_id` sea del form ORIGEN (los filtros
evalúan la respuesta origen). También valida que en `assignment.type: "dynamic"` el
`source_field_id` sea del tipo que corresponde al `kind`. Ninguno de esos ids es una
FK en la DB: sin este pre-vuelo, un mapeo roto solo se descubre en producción con
datos de cliente.

Parámetros que faltan en el ejemplo y conviene conocer: `is_active` (default `true`),
`folder_id`, y **`centralized_notification_id`** — tiene que apuntar a una
`custom_form_notifications` **del mismo `source_form_id`**; eso lo valida un trigger
de DB, no la tool. Ojo con el acople que genera: desactivar esa notificación
(`forms_update_custom_notification({ is_active: false })`) **también apaga la
notificación de la tarea** que la referencia — no es obvio desde ninguno de los dos
lados. `min_days <= due_days` es un CHECK de la tabla (`min_days_less_than_due_days`) y se
corta antes de la red.

⚠️ **Una respuesta enviada con `skip_notifications: true` NO dispara ninguna task
template** — la RPC prende `app.bulk_skip_tasks` y el trigger
`create_tasks_on_form_response` hace early-return (§0). Es lo correcto para una
migración (no querés inundar de tareas un histórico), pero vuelve inútil cualquier
envío de prueba que quiera verificar la cadena: para eso, envío sin el flag.

#### Cuándo se crea (y cuándo NO) una tarea — `one_task_per_response`

[verificado en PROD 2026-09-17/18, forms-dynamo #924]
- **Por defecto (`one_task_per_response: false`):** si ya existe una tarea
  **Pendiente de ESA plantilla para el mismo remitente** (quien envía el form
  origen), una respuesta nueva **no crea otra**, sin error visible. No bloquea a
  otras plantillas del mismo form origen. Síntoma típico: todas las pruebas las
  envía el mismo usuario y "de repente" dejan de salir tareas.
- **Activado (`true`):** cada respuesta que cumple los filtros crea su propia
  tarea, aunque el remitente ya tenga otra Pendiente; reprocesar la MISMA respuesta
  sigue dando una sola tarea. Es lo que necesita cualquier flujo donde un mismo
  responsable acumula ítems de varias respuestas (ej. ítems de varias actas o solicitudes).
- **Dónde se activa:** `one_task_per_response: true` en `forms_create_task_template`
  (default `false`) o en el `patch` de `forms_update_task_template` (si no lo mandás,
  conserva el valor). En la UI es el interruptor "Crear una tarea por cada respuesta"
  de la pestaña General. El gap de ops #3886 (MCP no lo aceptaba) quedó cerrado:
  verificado en el schema de la tool el 2026-10-07 (forms 1.41.1).

#### Otros parámetros de la plantilla (verificados en el schema de la tool, 2026-10-07)

- `allow_submit_after_due` (default `false`): permite responder una tarea vencida.
  Cambiarlo en un `patch` **propaga de inmediato** a las tareas ABIERTAS de la plantilla
  (desbloquea o vuelve a bloquear); las cerradas no se tocan.
- `notify_on_assign` (default `true`): aviso al asignado cuando nace la tarea.
- `start_date` / `due_date`: `{ mode: "static" }` (default) o
  `{ mode: "dynamic", source_field_id, offset_days }` — la fecha sale de un campo del
  form ORIGEN más un desplazamiento (−3650..3650 días), en vez de contarse desde la
  creación.
- `auto_complete`: cierre automático de la tarea contra pagos/registros de otro form
  (caso cobros). Contrato largo y específico: leé la descripción de la tool antes de
  usarlo; no lo armes de memoria.

#### Tipos compatibles en `inheritance_mapping` (origen → destino)

[verificado en la UI y el pre-vuelo, PROD 2026-09-17/18]

| Origen | Destino que funciona | Notas |
|---|---|---|
| `select` | `select`, `text` | `text` guarda el value, no el label |
| `radio`, `date`, `textarea`, `user`, `role` | el mismo tipo | |
| `info_text` | `info_text` | **Se recalcula** en el destino con su `dynamicContent`: hay que heredar también el campo del que depende su `dynamicFilter` (ej. la sede para la zona), o sale "Sin datos" |
| `info_text` | `text` | ❌ no compatible |
| `auto_id` | `text`, `info_text` | ver §3.7; nunca a `auto_id` |

La herencia se resuelve **al abrir la tarea**, no al crearla: el valor heredado
aparece en `response_data` recién cuando la tarea se responde.

#### Quién puede responder la tarea

- Asignada a un **usuario** (`static` o `dynamic kind:"user"`): **solo ese usuario**.
  Un global-admin tampoco puede ("No tienes permiso para diligenciar esta tarea"),
  ni por la UI ni por `forms_submit_task_response` (la RPC valida el assignee).
  Para probar la cadena sin la persona asignada, usá asignación por rol o una
  respuesta directa al form destino.
- Asignada a un **rol** (pool): cualquier miembro con ese rol; al responderla,
  `assigned_to` pasa a ser quien la tomó y `assigned_role_id` se conserva.
- El campo `user` como selector solo lista miembros del proyecto que **no** son
  global-admin.

#### Labels repetidos: el editor de plantillas solo muestra el label

En los selectores de la plantilla (campo usuario/rol de Asignación, Campo Origen de
Herencia, Campo de Filtros) se ve el **label** (y el tipo), nunca el id ni el grupo.
Si el form origen repite labels — p. ej. N "espacios" numerados
`comp-c{k}-responsable` todos con label "Responsable" — la lista muestra N
"Responsable" indistinguibles. Poné el índice en el label (`Responsable (C1)`…);
cambiar el label no toca los ids ni las respuestas guardadas.

Editar: `forms_update_task_template(template_id, patch)` — semántica PATCH, un patch
vacío se rechaza, `project_id` no es editable (mover de proyecto es cambio de
frontera de tenant, se rechaza). El pre-vuelo se repite solo si el patch toca
`source_form_id`/`target_form_id`/`inheritance_*`/`filters`/`assignment`. Un
`template_id` inexistente y uno que RLS no te deja ver dan la MISMA respuesta
(`{ updated:false, note }`) — por diseño, no hay forma de distinguirlos.

### 4.3 PK del formulario y modos

**Tools:** `forms_set_form_pk`, `forms_set_form_mode`.

```
forms_set_form_pk({ form_id, pk_field_id: "comp-cedula", pk_prefill_enabled: true })
forms_set_form_mode({ form_id: baja_form_id, form_mode: "deactivation",
  form_mode_config: { targetFormId: principal_form_id, pkFieldId: "comp-cedula-baja" } })
```

Estos NO van en el `patch` de `forms_update_form` — tienen tool propia porque no
están en su whitelist (mandarlos en el patch es un ERROR, no un no-op). Ver R10/R11
para el kit completo y las reglas de consistencia (mismo campo PK en principal y en
los forms de modo). `form_mode` acepta `standard | deactivation | activation`.

Ambas son UPDATE directo a `forms` gateado por RLS, no pasan por RPC admin. Si la
fila no se toca devuelven `{ updated: false, note }` en vez de fallar — **leé el
`updated`**, no asumas éxito por ausencia de excepción. Causas típicas: el `form_id`
no existe, RLS no te deja escribirlo, o (en `forms_set_form_pk`) el `pk_field_id` no
es un componente del schema. Para limpiar: `pk_field_id: null` quita la PK,
`form_mode_config: null` acompaña la vuelta a `"standard"`.

#### 4.3.1 El form `activation` NO usa su schema: muestra una lista nativa — [verificado en PROD, 2026-09-16]

Observado en UI y verificado por MCP (proyecto ACCIONE; revisión de solo lectura en ESM):

- **El schema del form de reactivación no se renderiza para elegir el registro.** La UI
  muestra una lista propia ("Selecciona los registros dados de baja que quieres
  reactivar"): buscador "por clave o contenido", casillas, "Seleccionar todos" y botón
  "Dar de Alta (N)". Un `select` sobre el shared_resource del maestro en ese form **no se
  usa** — y no podría ofrecer el registro: la baja lo saca del recurso (ver nota en R13).
  El `pkFieldId` igual es obligatorio (R10); un componente simple (`text`) alcanza.
- **Qué lista:** las respuestas **inactivas** del `targetFormId`, **una por
  `logical_pk_value`** (la más reciente). Se **ocultan** las PK que tienen una respuesta
  activa (así no aparecen las copias que deja el prefill al editar) y **no aparecen** las
  respuestas con `logical_pk_value` null (p.ej. cargas masivas hechas antes de setear la PK).
- **Qué muestra cada ítem:** título = `logical_pk_value`; subtítulo = los **2 primeros
  valores no-PK de `response_data` en orden de claves JSONB** (clave más corta primero;
  a igual largo, orden byte a byte). NO usa labels ni columnas. Un maestro con ids
  `comp-<timestamp>` puede terminar mostrando RH, un día, un UUID de `user` o el texto de
  un `info_text` en vez del nombre.
- **"Dar de Alta (N)" reactiva todo lo marcado de una vez.** Un clic en "Seleccionar
  todos" o una casilla de más reactiva registros que no se querían (pasó en PROD con un
  registro de prueba). Verificá por MCP después de cada reactivación masiva.

**Patrón — subtítulo legible (`comp-a` / `comp-b`).** En el form principal del maestro
agregá dos componentes ocultos con ids cortos (6 caracteres, quedan primeros en JSONB):

```json
{ "id": "comp-a", "type": "conditional", "label": "Interno — nombre (resumen para reactivación)",
  "hidden": true, "required": false,
  "conditional": {
    "branches": [{ "id": "branch-a", "condition": { "fieldId": "comp-nombre", "operator": "not-empty", "compareValue": "" },
                   "value": { "type": "field", "fieldId": "comp-nombre" } }],
    "defaultValue": { "type": "static", "staticValue": "" }, "outputType": "string" } }
```

`comp-b` igual, copiando el segundo dato útil (razón social, cargo, contacto). Si el dato
viene de un lookup y no de un campo del form, `comp-b` tiene que ser un `info_text`
**visible** (un `info_text` oculto no persiste — R14). Solo aplica a respuestas nuevas o
reenviadas: las existentes se reenvían con la misma PK (prefill = baja de la vieja +
inserción nueva) para que tomen los campos.

**Patrón — marcar registros que nunca deben reactivarse** (p.ej. IDs reemplazados en una
migración; no hay borrado físico por MCP): por cada PK vieja enviá una respuesta con esa
misma PK y `comp-a` = "⚠ ID ANTIGUO - NO REACTIVAR", `comp-b` = "Usar ID <nuevo>", sin los
campos que la harían aparecer en filtros de consumidores (p.ej. el id del padre vacío), y
dala de baja enseguida (`forms_deactivate_responses`). Como la lista muestra la más
reciente por PK, queda solo el aviso.

### 4.4 Notificaciones

**Tools:** `forms_list_custom_notifications` (CONFIG — destinatarios, condición,
canal, asunto, cuerpo, plantilla PDF), `forms_update_custom_notification` (edita
`targets`, `is_active`, `subject`, `body_content`, `pdf_template_id` y
`pdf_filename_template` de una existente), `forms_list_notifications` (COLA/log de envíos — diagnóstico de "¿por
qué no llegó?"), `forms_retry_notification`.

```
forms_list_custom_notifications({ form_id })
→ [{ id, name, is_active, channel_type: "email"|"webhook", targets: [...],
     conditions: [...], conditions_logic, include_pdf, pdf_template_id, target_url? }]
```

```
forms_update_custom_notification({
  notification_id,
  targets: [
    { target_type: "static_email", target_config: { email: "contacto@ejemplo.com" } },
    { target_type: "profile_user", target_config: { user_id: "<uuid>" } },
    { target_type: "form_field", target_config: { field_id: "comp-email-solicitante", field_type: "email" } }
  ]
})
```
Los tres `target_type` válidos, exhaustivo:

| `target_type` | `target_config` | Resolución |
|---|---|---|
| `static_email` | `{ email }` | Dirección fija, no depende de la respuesta |
| `profile_user` | `{ user_id }` | Un usuario puntual del proyecto (uuid) |
| `form_field` | `{ field_id, field_type?: "email" \| "user" }` | Se lee del `response_data` de la respuesta que disparó la notificación |

`targets` es **reemplazo completo**, nunca merge — lo que no mandás se pierde.
Tope 20 destinatarios (rechazado en validación antes de tocar la red). Un canal
`webhook` rechaza `targets` (solo `is_active` es editable ahí) — no tiene
destinatario-email, tiene una URL fija. Sin `targets` NI `is_active` la tool no toca
la fila (`updated:false`). La respuesta trae `previous` (targets/is_active ANTES) y
`actor` (tu identidad): **no hay tabla de auditoría de escrituras en este dominio**,
así que ese es el único rastro que queda — guardalo si el cambio importa.

⚠️ **`is_active: false` puede apagar de rebote las notificaciones de TAREA** que
referencian esa fila por `centralized_notification_id` en `task_templates` (§4.2).
No es deducible desde el nombre de la tool.

Más campos editables de una notificación email (verificados en el schema, 2026-10-07):

- `subject` (1–500) y `body_content` (1–20000): **no** aceptan `null` ni `""` (un CHECK
  exige ambos en canal email). Usan el mismo motor de variables que el nombre del PDF
  (`{{form_title}}`, `{{<label_normalizado_de_un_campo>}}`).
- `pdf_template_id`: qué plantilla PDF usa; `null` explícito vuelve a la default del
  form. Se valida que sea del MISMO form. **Asignarla no activa el adjunto**: eso es
  `include_pdf`, que esta tool no toca.
- `pdf_filename_template` (≤500): nombre de descarga del PDF; `""` se guarda como NULL
  (vuelve a `<response_id>.pdf`).

**Gap vigente:** no hay tool para CREAR una notificación nueva, ni para editar sus
`conditions` o su `include_pdf`. Si el pedido requiere una notificación que no
existe todavía, avisá que ese paso es UI-only (`CustomNotificationsManager` en el tab
"Notificaciones" del form) y, una vez creada, terminá de configurarla por MCP — no la
simules ni la inventes por otra vía.

Diagnóstico de entrega: `forms_list_notifications({ project_id, status:
"failed", include_logs: true })` — `status` va `pending → processing → sent |
failed | retrying`; `forms_retry_notification({ notification_id, reset_attempts:
true })` para reintentar tras arreglar la causa raíz (`reset_attempts: true`
devuelve la tanda completa de reintentos; sin él, el contador de intentos queda
intacto y solo se gana UN intento más — usalo cuando arreglaste la causa raíz,
no para insistir contra un error que se va a repetir). **El reintento NO envía en el
acto**: deja la fila en `pending` con `scheduled_at = ahora` y la toma el worker en
su próxima corrida (el trigger de envío inmediato solo existe para INSERT). Con
`include_logs: true`, `notification_logs` es donde vive la respuesta real del
proveedor (delivered/bounced/rate_limited) y el estado de generación del PDF.

### 4.5 PDF

**Tool relacionada:** `forms_copy_form` (clona plantillas PDF y notificaciones al
clonar un form, pero NO el archivo base en Storage — devuelve `pdf_storage_copies`
con lo pendiente; si viene no vacío, las plantillas de la copia apuntan a paths que
no existen: no lo trates como una clonación completa). La copia **nace con el título
del original** — la RPC no acepta renombrar en el mismo paso; encadená
`forms_update_form` sobre el `new_form_id` devuelto.

Todo form nace con una plantilla genérica default (trigger automático al
crearlo con `forms_create_form`). Las plantillas se gestionan por MCP:
`forms_list_pdf_templates`, `forms_create_pdf_template` (genérica u overlay; `overlay`
exige `pdf_storage_path`), `forms_update_pdf_template` (PATCH: `overlay_config`,
`field_visibility`, `is_active`, `is_default`, `name`) y la subida del PDF base en dos
pasos `forms_begin_pdf_template_upload` → PUT → `forms_finish_pdf_template_upload`.
No hay delete físico (baja = `is_active:false`). El contrato completo del overlay y el
playbook de diseño viven en la skill `forms-pdf-builder`.
El PDF se genera bajo demanda al enviar una notificación con `include_pdf: true`
(§4.4) — no se pre-genera ni hay tool para dispararlo standalone.

### 4.6 Storage / adjuntos (para respuestas ya enviadas)

**Tools:** `forms_begin_attachment_upload` + `forms_finish_attachment_upload`
(recomendada por defecto para cualquier archivo que no sea trivialmente chico),
`forms_submit_attachment` (solo archivos triviales — el transporte de
`content_base64` en una sola tool-call es documentadamente no-determinístico:
puede truncar o alterar bytes sin avisar, sin importar el tamaño).

**Si tu cliente no tiene salida a `*.blob.core.windows.net`** (p.ej. claude.ai):
`forms_request_attachment_upload({ form_id, original_field_id, form_response_id? })`
devuelve un `upload_page_url` para que **una persona** suba hasta `max_files` archivos
desde su navegador (vence en 30 min); después `forms_get_attachment_upload({ upload_id })`
re-mide tamaño, sha256 y mime real del blob antes de registrarlo. Sin
`form_response_id` funciona en modo borrador: vos ponés la referencia devuelta en
`response_data[original_field_id]` al enviar. Solo campos `file_single`/`file_multiple`
(no `image_*`). `forms_get_attachment_delivered_links` muestra el link de un adjunto que
ya salió por correo (no acuña uno nuevo).

**Ninguna de las tools de envío de respuesta acepta adjuntos inline** —
`forms_submit_public_response`/`forms_submit_private_response`/
`forms_submit_task_response` rechazan cualquier `data:` URL en `response_data`.
El flujo correcto:

1. Enviá la respuesta SIN el campo de adjunto/firma (`forms_submit_private_response`, etc.)
2. `forms_begin_attachment_upload({ form_response_id, original_field_id, file_name, mime_type, size_bytes, purpose: "attachment" | "signature" })`
   → devuelve `upload_url` (SAS de escritura, TTL 10 min) y `storage_path`. Hacé el
   PUT del archivo real desde disco (nunca reproduzcas los bytes en la tool-call).
   **Headers obligatorios en ese PUT**: `x-ms-blob-type: BlockBlob` y el
   `Content-Type` declarado. Recomendado: `Content-MD5` (base64) calculado antes del
   PUT — Azure rechaza el PUT con 400 si no coincide, cerrando la corrupción en
   tránsito antes de que el paso 3 tenga que detectarla.
3. `forms_finish_attachment_upload({ form_response_id, original_field_id, storage_path, file_name, mime_type, expected_size_bytes, purpose })`
   → lee el blob DE VUELTA desde Storage (nunca confía en lo declarado), mide el
   tamaño real y registra la fila en `form_attachments`.
   **`expected_size_bytes` es OBLIGATORIO acá** (a diferencia de
   `forms_submit_attachment`): es el único ancla de integridad que queda cuando el
   servidor nunca vio pasar los bytes. Un mismatch falla con `STORED_SIZE_MISMATCH`
   y **no registra ninguna fila** — tu PUT se truncó. `content_sha256` es opcional y
   se verifica contra el blob real (`STORED_SHA256_MISMATCH`).

**El SAS es una credencial:** no lo loguees ni lo repitas en texto — vale 10 minutos,
solo para ese blob, solo escritura.

**Requisito de red del llamador:** `upload_url` apunta DIRECTO a
`stdynamoforms<env>.blob.core.windows.net` — ese PUT lo hacés vos, no pasa por el MCP
ni por el gateway. Si tu agente corre con allowlist de salida, ese host tiene que
estar habilitado o el PUT se rechaza **antes** de llegar a Azure. Es un bloqueo de red
tuyo, no un error de la tool: confundirlo con "no hay vía para diligenciar `signature`
por API" ya costó una sesión entera de diagnóstico.

**Para verificar lo que subiste usá `signed_url`, NO `public_url`.** El container es
privado: `public_url` es solo el identificador estable que se persiste en
`form_attachments` y da 404 para cualquiera. `signed_url` es una URL firmada de
lectura con TTL de 15 min. Si viene `null`, mirá `signed_url_error`: el archivo y la
fila YA existen — **no reintentes, duplicarías el adjunto**; lo único que falló fue
emitir la URL de verificación.

**Limitación conocida v1 de las tres tools de adjunto:** no soportan un campo dentro
de un **grupo repetidor** (`form_attachments` no tiene `instance_index`). No está
validado, solo documentado: si el pedido pone un `image_*`/`file_*`/`signature`
dentro de un repeater, avisá que por MCP no se puede diligenciar.

`purpose: "signature"` (para diligenciar un campo `signature` por API) exige
`mime_type: "image/png"` y `storage_path` empezando con `"signatures/"`; además
de la fila en `form_attachments`, escribe la URL en
`response_data[original_field_id]` — indistinguible de una firma dibujada en la
UI. Gate de autorización: dueño de la respuesta, assignee de una tarea vinculada,
o admin del proyecto.

**Límites reales por bucket** (fuente de verdad: `functions/src/lib/uploadValidation.ts`,
`UPLOAD_POLICY` — storage está en Azure Blob, no en `storage.buckets` de
Supabase; no ajustables desde el MCP) — útiles para configurar `acceptedFileTypes`/`maxFiles` con
expectativas realistas o para diagnosticar un 413/415 del flujo de arriba:

| Container | Tamaño máx. | Mime types | Usado por |
|---|---|---|---|
| `formattachments` | 50 MB | `image/jpeg`, `image/png`, `text/csv`, `application/pdf`, `text/plain`, `text/markdown`, docx, xlsx | `image_single/multiple`, `file_single/multiple`, `signature`, biometría — adjuntos de respuestas |
| `form-content-images` | 5 MB | `image/jpeg`, `image/png`, `image/gif`, `image/webp`, `image/svg+xml`, `application/pdf` | Imágenes embebidas en `info_text` + el archivo de `link_required` |
| `form-pdf-templates` | (sin tope declarado) | `application/pdf` | Archivo base de una plantilla PDF overlay |

`text/html` está deliberadamente FUERA de las tres allowlists. `text/markdown` existe
solo para clientes no-browser (el MCP): el frontend normaliza sus `.md` a
`text/plain` antes de subir.

Un `file_multiple`/`image_multiple` con `acceptedFileTypes` fuera de esta lista
(o `maxFiles`/tamaño que la excede) no falla al diseñar el schema — falla recién
al subir, con un 413 (tamaño) o 415 (mime type) que el flujo de arriba no
traduce por vos.

### 4.7 Analytics

**Tool:** `forms_set_form_analytics(form_id, enabled)` — UPDATE directo al flag
`forms.has_analytics`, sin RPC. Desactivar es inocuo y reversible: no borra
dashboards ni datos ya calculados (eso lo dueña la app de Analytics, fuera de
`forms-dynamo`).

### 4.8 Consentimiento

**Tools:** `forms_list_consent_purposes` (catálogo cerrado — no se crean
finalidades nuevas acá), `forms_set_form_consent_config`, `forms_get_consent_status`
(por respuesta), `forms_list_consent_records` (ledger/auditoría),
`forms_record_client_attestation` (para cargas por lote donde el operador no es
el titular).

```
forms_list_consent_purposes({})
→ [{ code: "client.service", controller: "client", nature: "necesaria", active, requires_legal_signoff }, ...]
```
En la fase actual el catálogo tiene 4 finalidades, todas `controller: "client"`:
`client.service`, `client.marketing`, `platform.necessary`, `platform.marketing`.
**`nature` es lo que decide si algo bloquea:** `necesaria` puede bloquear un envío,
`accesoria` NUNCA lo bloquea. Leé el catálogo con esta tool antes de configurar — no
hardcodees códigos.
```
forms_set_form_consent_config({
  form_id, client_policy_id: "<uuid-politica-publicada>",
  purposes: [{ purpose_code: "client.service", display_order: 1 }],
  age_gate: "none", respondent_is_subject: true
})
```
`client_policy_id` es obligatorio y tiene que ser una política YA publicada para
el proyecto (esta tool no crea políticas — son datos legales que entran por
migración). `age_gate` acepta `none | attest_adult | representative_required`
(default `"none"`). `respondent_is_subject` es **`false` por default** — si el que
llena el form ES el titular (el caso normal de un form público de captura), hay que
mandarlo explícito en `true`. Cada entrada de `purposes` acepta además `locale`
opcional; el label vigente lo resuelve el server, no lo mandes.
El gate de esta tool es ESTRICTO: global-admin o project-admin + entitlement, **sin**
el fallback de delegación de menú que sí tienen otras. Parámetros opcionales adicionales, reales en la tool, poco
usados hoy: `dynamo_policy_id` (uuid, política cuando alguna finalidad es
`controller: "dynamo"`) y `client_contract_allows_dynamo_purposes` (boolean,
default `false`). En la fase actual el catálogo solo tiene finalidades
`controller: "client"` — ninguna `controller: "dynamo"` existe todavía (bloqueado
por validación legal), así que el bloqueo duro sobre finalidades sensibles/
menores/sin gate de edad hoy no aplica en la práctica salvo que se intente forzar
una que no existe. Si el catálogo suma finalidades `controller: "dynamo"` en el
futuro, `dynamo_policy_id`/`client_contract_allows_dynamo_purposes` dejan de ser
opcionales-en-la-práctica — revisar antes de asumir que siguen sin usarse.

Para migraciones/cargas masivas donde el operador que carga los datos NO es el
titular:
```
forms_record_client_attestation({
  form_id, reference: "<dónde/cómo el cliente obtuvo la autorización>",
  scope_purposes: ["client.service"],
  sensitive_categories_declared: [],
  valid_until: "2027-01-01T00:00:00Z"
})
```
`reference` es la única obligatoria además de `form_id`, y es auditada — no es
evidencia observada por el servidor, es la palabra del cliente. `scope_purposes`
(array de `purpose_code`, default `[]`), `sensitive_categories_declared` (default
`[]`) y `valid_until` (timestamp ISO, opcional — sin él la atestación no
expira) acotan el alcance de la atestación cuando el pedido lo especifica.

### 4.9 Roles de formulario (control de acceso)

**Tools** (verificadas en el schema el 2026-10-07; antes esto era UI-only):

| Qué | Tool | Gate |
|---|---|---|
| Ver roles del proyecto y quién los tiene | `forms_list_project_roles` | RLS del caller |
| Crear / borrar un rol | `forms_create_project_role`, `forms_delete_project_role` | **Estricto**: global-admin o project-admin. Borrar falla si el rol está en uso (usuarios, `form_roles`, tareas o plantillas) |
| Dar o quitar un rol a un usuario | `forms_set_user_role({ project_id, user_id, role_id, assigned })` | Estricto. El usuario tiene que ser miembro del proyecto |
| Exigir un rol en un form ("Control de Acceso") | `forms_list_form_roles`, `forms_set_form_role({ form_id, role_id, assigned })` | `forms-management` (un delegado también puede) |
| Delegar un menú de administración | `forms_list_menu_access`, `forms_grant_menu_access` | Estricto. Keys: `forms-management`, `task-templates`, `tasks-management`, `notifications-management`, `shared-resources` |
| Nivel de Respuestas | `forms_set_responses_level` (`none` = solo lo propio · `viewer` = ve todo · `general` = ve, descarga CSV y desactiva) | Estricto |

Todas son idempotentes (`assigned:true` dos veces no falla). Lo que tenés que saber
para diseñar bien el form:

- Un **no-admin** accede a un form privado solo si comparte AL MENOS un rol entre
  los que tiene en el proyecto (`user_roles`) y los que el form exige
  (`form_roles`).
- Los **admins** (global o de proyecto) siempre hacen bypass total, sin depender
  de roles.
- **Un usuario asignado a una TAREA sobre ese form también pasa, aunque no
  comparta ningún rol.** La RLS de `forms` otorga SELECT adicionalmente vía
  `user_has_task_for_form(id, auth.uid())` (`tasks.assigned_to = auth.uid()` con
  `form_id`/`source_form_id` apuntando al form) — necesario para que
  `TaskFormView`/`TaskFormInitializer` funcionen. No adviertas "sin rol → no
  puede completarlo" si el usuario en cuestión tiene una tarea asignada.
- El tipo de componente `role` (§3.6) es un campo de DATO en la respuesta — no
  tiene relación con este control de acceso.

**⚠️ Inconsistencia real confirmada — "form sin roles" NO se comporta igual al
VER que al ENVIAR.** Son dos mecanismos distintos, verificados ambos contra el
código vivo del repo en 2026-09-15:

| Acción | Mecanismo | Form privado SIN `form_roles` → ¿accede un no-admin (sin tarea asignada)? |
|---|---|---|
| **Ver/listar** (RLS `SELECT` en `forms`, y `checkPrivateFormRoleAccess` del cliente) | Migración `20260530120000_forms_select_role_based.sql` (RLS + `user_has_task_for_form`) | **NO.** "Sin rol" = "nadie salvo admins (y asignados de tarea)". Es la regla de negocio implementada a propósito. |
| **Enviar vía MCP** (`forms_submit_private_response` → RPC `submit_private_form_response`) | `db/migrations/20260912100600_consent_submit_rpcs.sql` (última redefinición vigente; heredada sin cambio desde `20260805120000`) | **SÍ.** La RPC arma `v_has_access` con `pu.is_admin = TRUE OR NOT EXISTS (SELECT 1 FROM form_roles fr WHERE fr.form_id = p_form_id) OR EXISTS (...)` — si el form no tiene NINGUNA fila en `form_roles`, esa segunda cláusula es `TRUE` y **cualquier miembro del proyecto pasa**, sin ser admin. |

No resuelvas esto por vos mismo asumiendo que un lado está "más actualizado" —
es una divergencia real y vigente entre la RLS de `forms` y la RPC de submit, no
un error de documentación. Consecuencias prácticas:

- Si te preguntan "¿puede el usuario X **ver/abrir** este form privado sin rol?"
  → la respuesta es NO (salvo admin o tarea asignada).
  Si preguntan "¿puede X **enviar una respuesta** a través de `forms_submit_private_response`
  a ese mismo form?" → hoy, técnicamente SÍ, aunque X no vea el form en la UI ni
  tenga rol — porque la RPC de submit no replica el mismo check que la RLS de
  lectura.
  Sí conviene avisarlo cuando construís algo sensible.

Cuando termines de construir un form privado, si el pedido implica que ciertos
usuarios deben poder verlo, avisá explícitamente que asignar roles es un paso
manual (UI) — no lo des por hecho ni lo simules con otra tool.

### 4.10 Reglas de bloqueo (`schema.blockingRules`)

**No hay tool MCP dedicada**, pero viajan dentro del mismo `schema` que ya
aceptan `forms_create_form`/`forms_update_form` — se arman ahí, sin necesitar la
UI. Son reglas a nivel de TODO el formulario (no por campo): si alguna se
dispara, el botón "Enviar" queda deshabilitado y se muestra `message` al
usuario. Reusan el mismo shape de condición que `conditionalDisplay`.

```json
{
  "id": "block-requisito-incumplido",
  "label": "Requisito no cumplido (interno)",
  "message": "Este registro no cumple el requisito mínimo para enviarse.",
  "conditions": [
    { "controlledBy": "comp-categoria", "showWhen": "equals", "value": "riesgo_alto" },
    { "controlledBy": "comp-autorizado", "showWhen": "equals", "value": "no" }
  ],
  "conditionsLogic": "AND"
}
```

Esto va en `schema.blockingRules: [...]` (array a nivel raíz del schema, hermano
de `components`/`groups`/`layout`), no dentro de un componente. Notas:
- Si `conditions` está vacío o ausente, la regla se ignora (nunca dispara).
- Con varias reglas, se evalúan en orden y se muestra la **primera** que
  dispare — si el pedido tiene reglas solapadas, el orden en el array importa.
- **Un controlador que NO está visible ahora mismo nunca contribuye al bloqueo**
  (`isComponentDisplayed`): la condición se evalúa como no cumplida, con el criterio
  de "el usuario no puede actuar sobre un campo que no ve". **Excepción explícita:
  `calculation` y `conditional`** son auto-calculados y su `hidden` se ignora. O
  sea: un `conditional` oculto (R1) SÍ es un controlador válido de blocking rule;
  un `info_text` oculto NO lo es nunca. Es la diferencia práctica más importante
  entre las dos formas de armar un flag.
- `showWhen` usa el juego de 10 operadores de `conditionalDisplay` (tabla de §3.9),
  no el de `conditional`.
- Es validación **cliente-only**: se evalúa en el browser al renderizar, sin
  contraparte server-side. Para una regla verdaderamente crítica (no solo UX),
  avisá que hace falta replicarla en el backend — esta skill no cubre esa vía.
- No confundir con `conditionalDisplay` (oculta/muestra UN campo o grupo) ni con
  `conditional` (§3.9, calcula un valor) — `blockingRules` es la única de las
  tres que puede impedir el envío.

### 4.11 Compatibilidad offline (si el form va a usarse en campo sin red)

`offline_enabled` **no tiene tool MCP** (§0) — lo activa un admin desde la UI. Pero
la decisión de si el form PUEDE ser offline se toma al diseñar el schema, así que
te toca a vos:

- **El único tipo que hoy bloquea offline es `link_required`**
  (`OFFLINE_INCOMPATIBLE_TYPES` en `src/utils/offlineCompatibilityUtils.ts`). Basta
  UN componente de ese tipo para que el form entero no pueda marcarse offline.
- Todo el resto del catálogo funciona offline, incluidos `signature` (canvas local),
  `image_*`/`file_*`, `biometric` (modelos ya empaquetados) y los lookups por
  `shared_resource` (se pre-descargan con el form). `location` funciona pero **sin
  mapa** — el GPS del navegador anda offline, los tiles de Leaflet no se cachean.
- **`pk_prefill_enabled` NO funciona offline**: el sistema offline solo soporta el
  modo de llenado normal. Si el pedido arma un maestro con prefill (R10) Y pide que
  ese mismo form principal funcione offline, **avisá el conflicto** en vez de
  activar las dos cosas.
- Cambiar el schema de un form ya descargado no llega solo a los dispositivos: los
  componentes nuevos "no se renderizan" offline hasta que el cliente refresque el
  schema cacheado. Tenelo en cuenta antes de prometer un cambio urgente en campo.

### 4.12 Cascadas entre formularios (`forms_set_cascade_rule`)

[verificado en el schema de las tools, 2026-10-07] Cuando se guarda una respuesta VIVA
del form origen que cumple `when` (misma forma que `conditionalDisplay`), el servidor
**versiona** (edición con historia, no UPDATE en sitio) cada respuesta viva del form
destino enlazada por `link` que cumple `target_filter`, aplicando `set`. Es la pieza
para "cuando pase X en el form A, actualizá el registro del form B" (retiros, cambios
de estado, alta/baja en cascada) — algo que una plantilla de tarea no hace.

- `link`: `{ target_field_id, source: "logical_pk" | { field_id } }` — el campo del
  destino se compara contra la PK lógica del origen (caso típico) u otro campo.
- `set`: `[{ field_id, value }]`, con `value` = `{ static }` | `{ source_field }` |
  `{ source_date_part: { field_id, part: "month"|"year" } }`. **No** puede tocar la PK
  del destino, un `calculation`/`conditional`/`age` ni un `info_text` (22023).
- Sin cadenas: un destino habilitado no puede ser origen de otra regla habilitada.
- **Fail-closed:** si la cascada no puede versionar una fila destino, se **rechaza el
  guardado del origen** entero.
- Patrón seguro: crear con `enabled:false` → `forms_preview_cascade({ rule_id,
  source_response_id, include_diff:true })` sobre 2–3 casos reales → habilitar.
  `forms_list_cascade_log` muestra después qué filas versionó.
- Un campo del destino marcado `systemManaged` (§0, `forms_update_form`) solo lo
  escriben las cascadas: un envío humano que lo cambie se rechaza.

### 4.13 Reglas programadas (`forms_set_schedule_rule`)

[verificado en el schema de las tools, 2026-10-07] Motor diario sobre un form
(`source_form_id`): una **cadencia** decide qué fechas vencen y una **acción** qué
pasa en cada vencimiento (caso de origen: cobros mensuales). Cadencias:
`rolling_months`/`rolling_days` (fecha ancla del registro + cada N),
`calendar_month` (día N de cada mes, `months` opcional) y `reconcile_sweep`. Las claves
de `cadence` son lista blanca por tipo: un typo se rechaza con 22023.

- **Siempre** `forms_run_schedule_rules({ project_id, rule_id, dry_run: true })` antes
  de dejarla correr (es el default). En PROD, una fecha `as_of` distinta de hoy solo se
  acepta en `dry_run`.
- Historial: `forms_list_schedule_runs` (conteos) y `forms_list_schedule_occurrences`
  (ocurrencias, sin PII). `forms_void_schedule_occurrence` anula una para que la
  próxima corrida la regenere.
- El contrato de `action`/`value_from`/`source_filter` es largo: leé la descripción de
  la tool antes de armarlo; no lo inventes.

---

## 5. Playbook end-to-end

1. **Discovery.** Si el pedido no responde las preguntas de §1.1, preguntalas —
   empezando por el `project_id` (o el nombre del proyecto): sin eso no podés
   llamar ni la primera tool. No adivines PK, modo, ni a quién debería llegar
   el acceso.
2. **Chequeo de identidad.** `dynamo_session_status({})` — confirmá tu rol
   (global-admin / project-admin) antes de escribir nada. No resuelve el
   `project_id` por vos (§0) — eso ya lo tenés que traer del paso 1.
3. **Diseñar el schema en memoria** (o en un archivo local de trabajo): elegir
   componentes del catálogo (§3), decidir agrupamientos/repetidores, declarar
   `layout` si mezclás grupos con campos sueltos (§3.15), decidir si
   el form es un maestro (dispara el kit R10) y si compone una PK (dispara R11).
   Aplicar el checklist de §2 mientras lo armás, no como revisión posterior.
4. **Crear el form:**
   ```
   forms_create_form({ project_id, title, description?, schema, is_public: false, folder_id? })
   ```
   Nace en `status: "draft"` — no es visible para usuarios operativos todavía. Un
   schema con `groups: []` **y** `components: []` a la vez se rechaza.
5. **Si es un maestro** (alimenta un `shared_resource`): aplicá el kit completo
   de R10 — `forms_set_form_pk` (después de tener el schema guardado: la tool valida
   el `pk_field_id` contra los componentes reales), y creá los dos forms de modo
   (`forms_set_form_mode`) apuntando al MISMO `pk_field_id`.
6. **Crear el shared_resource** si corresponde
   (`forms_create_shared_resource`), confirmando `selected_columns` reales con
   `forms_get_form` sobre el form origen primero.
7. **Conectar `dataSource`** en los forms consumidores (`forms_update_form` con
   el `schema` completo actualizado — leé el schema actual con `forms_get_form`
   antes de reemplazarlo, porque `schema` es reemplazo total, no merge).
8. **Task templates** si el flujo lo requiere (`forms_create_task_template`).
9. **Notificaciones:** si necesitás una nueva, avisá que crearla es UI-only
   (§4.4); destinatarios, asunto, cuerpo y plantilla PDF de una existente se
   ajustan con `forms_update_custom_notification`.
9b. **Acceso:** si el form es privado y lo usan no-admins, `forms_set_form_role`
   con el rol que corresponde (§4.9). Sin rol, solo lo ven los admins.
10. **Analytics** si aplica (`forms_set_form_analytics`).
11. **Consentimiento** si el form captura datos personales
    (`forms_set_form_consent_config`, tras confirmar que existe una política
    publicada).
12. **Publicar:** `forms_update_form({ form_id, patch: { status: "active" } })`.
13. **Validar el resultado real**, no lo que creés que quedó:
    `forms_get_form({ form_id })` para releer el schema final; si tiene sentido,
    un envío de prueba con `forms_submit_private_response`/
    `forms_submit_public_response`, mandando `form_version` = el `current_version`
    que acabás de leer. Si vas a hacer más de un envío de prueba, o cualquier
    carga en loop, pasá `skip_notifications: true` (§0) para no disparar correos
    reales a los destinatarios configurados — pero **si lo que estás verificando es
    una cadena de task templates, ese envío va SIN el flag**: con él no se crea
    ninguna tarea (§0, §4.2) y la cadena parece rota sin estarlo.
14. **Cerrar avisando lo que falta manualmente** — notificaciones nuevas, ventana
    de disponibilidad, `offline_enabled`, modo prueba — todo lo listado en los gaps
    de §0. No lo des por hecho.

---

## 6. Errores comunes / anti-patrones

- **Adivinar `pk_field_id`, `form_mode`, o a quién le llega el acceso** en vez de
  preguntar. Un PK o modo mal elegido genera datos huérfanos difíciles de
  corregir después.
- **Dejar visible un `conditional` o un `info_text`-solo-para-otro-componente**
  (viola R1).
- **Mostrar un lookup filtrado con estado vacío** en vez de condicionarlo a un
  flag automático (R2).
- **Apuntar un `conditionalDisplay` (o la condición de una `blockingRule`) directo
  a un `info_text` OCULTO** — nunca resuelve, lee `undefined` para siempre y el
  campo queda visible siempre (R5). Interponé un `conditional`.
- **Usar un operador del juego equivocado** — `gte`/`lte`/`in` solo existen en
  `conditional.branches`; `is-empty`/`not-contains`/`all-selected`/
  `not-all-selected` solo en `conditionalDisplay`/`blockingRules` (§3.9). Falla en
  silencio.
- **Mandar un schema con grupos + campos sueltos sin `layout`** — el orden que ve
  el usuario no es el de `components[]`: sin `layout` van todos los grupos primero
  (§3.15).
- **Cargar en loop sin `skip_notifications: true`** — ya costó 14.351 correos
  reales a clientes en un solo incidente (§0).
- **Y el error espejo: creer que `skip_notifications` solo calla correos.** También
  apaga la creación de TAREAS y la escritura del ledger de consentimiento (§0). Dos
  diagnósticos falsos que salen de ahí: "la task template no funciona" (probaste con
  el flag) y "el form no exige consentimiento" (la carga administrada lo deriva a
  `forms_record_client_attestation`).
- **Enviar sin `form_version`** cuando otro agente o un humano puede estar
  editando el mismo form: es el guard de staleness que evita escribir contra un
  schema que ya cambió (§0).
- **Dar por repoblado un maestro porque "guardé el recurso en la UI"** — solo
  repuebla si cambió el filtro o se agregó una columna (§0, R13).
- **Dejar un flag apuntando al valor manual de un select** que ya pasó a estar
  `conditionalDisplay`-ado (R4).
- **Usar `operation: "last"`** cuando el requerimiento es "todos los valores"
  (usar `"list"`, R9).
- **Crear un maestro sin el kit completo** — sin PK, sin prefill, o sin los
  forms de baja/reactivación (R10). Los catálogos chicos NO son excepción.
- **Dejar opcional un campo que compone una PK concatenada** (R11).
- **Renombrar labels de un form-maestro sin reconciliar referencias** contra el
  `column_mapping` real (R12) ni repoblar el recurso después (R13).
- **Modelar una columna de maestro como `info_text` oculto** en vez de
  `conditional`/`calculation` (R14) — la excepción que lo salva no corre en forms
  públicos y es fail-closed ante cualquier error: la columna queda vacía sin que
  nada avise.
- **Calcular una EDAD en años con `datediff` (días) → `divide` por `365.25` →
  `decimalPlaces: 0`.** Está mal por dos motivos concretos: el redondeo convierte
  5 años 8 meses en 6, y `365.25` es una aproximación que además se equivoca por
  un día cerca del cumpleaños. Usá el tipo nativo `age` en su lugar (§3.7.1).
  **Esto no es un anti-patrón contra `datediff` en general** — `datediff` sigue
  siendo lo correcto para días transcurridos y plazos (§3.8, ejemplo
  `comp-dias-de-plazo`).
- **Migrar un multi-valor de legado como string plano** en vez de array +
  `filterMode: "array-contains"` (R16).
- **Intentar mandar adjuntos/firma/ubicación DENTRO de `response_data`** en el
  mismo submit — se rechaza siempre; primero se envía la respuesta, después se
  adjunta (§4.6).
- **Usar `forms_submit_attachment` para archivos grandes** en vez de
  `forms_begin_attachment_upload` + `forms_finish_attachment_upload` — el
  transporte base64 en una sola tool-call es no-determinístico documentadamente,
  sin tamaño "seguro".
- **Confundir `forms_list_notifications` (cola de envíos) con
  `forms_list_custom_notifications` (configuración)** — son preguntas distintas
  ("¿por qué no llegó?" vs "¿a quién le llega?").
- **Reemplazar el `schema` completo con `forms_update_form` sin leerlo primero**
  con `forms_get_form` — `schema` es reemplazo total, no merge; se pierden
  componentes que no incluiste.
- **Mandar `has_analytics`, `form_mode`/`form_mode_config`, `pk_field_id`, o los
  campos de ventana de disponibilidad dentro del `patch` de `forms_update_form`**
  — se RECHAZAN explícitamente (no están en su whitelist); cada uno tiene su
  propia tool, o no tiene tool todavía (§0).
- **Dar por hecho que "sin roles asignados" significa "abierto a todo el
  proyecto"** — es exactamente lo contrario (§4.9). Los roles se asignan por MCP
  (`forms_set_form_role`); no cierres un form privado sin hacerlo o sin avisar.
- **Inventar el shape exacto de `conditional.branches[]` o `link_required`** sin
  haberlo confirmado — construir una vez en la UI y leer con `forms_get_form` es
  la salida segura (§3.9, §3.5).
- **Llamar `forms_delete_form` sin que te lo hayan pedido explícitamente para
  ESE form puntual** (por título o id) — es borrado físico, en cascada,
  irreversible, y sin `force`. No lo uses como "limpieza" de forms de prueba ni
  lo ofrezcas de forma proactiva; si el objetivo es solo que deje de recibir
  respuestas, `forms_update_form({ patch: { status: "closed" } })` no destruye
  nada (§0).
- **Elegir un `project_id` de la lista `admin_project_ids` de
  `dynamo_session_status` a ciegas** cuando el pedido no lo especificó — esa
  lista no trae nombres; adivinar el proyecto equivocado escribe en el
  workspace de otro cliente (§1.1).

---

## 7. Traducir un XLSForm (ODK / KoBo / Smap / KontrolID) a DynamoForms

Caso típico: el cliente entrega un `.xlsx` con hojas `survey`, `choices` y `settings`
(columnas como `relevant`, `calculation`, `choice_filter`, `appearance`). Si además
trae columnas `key`/`key_policy`, `data_survey`, `pdfmapsource…` o `role::<rol>`, es
**Smap/KontrolID**. Esta sección es el mapa de traducción para hacerlo bien **form
por form**. Para muchos forms, o si además hay datos históricos que cargar, el camino es
la skill `forms-legacy-migration` (etapa 0.5, `extract-schema.mjs`), que automatiza la
parte mecánica y deja en avisos lo que pide criterio.

**Regla:** la traducción mecánica (tipos, textos, opciones, grupos) es la parte fácil.
Lo que define si el form queda bien son las **referencias externas** (`pulldata`,
`search()`, `choice_filter`), la lógica (`relevant`, `calculate`, `constraint`) y las
inconsistencias del XLS de origen. Esas tres cosas se deciden, no se traducen a ciegas.

### 7.1 Tipos (`survey.type`)

| XLSForm | DynamoForms | Nota |
|---|---|---|
| `text` | `text` (`textarea` si `appearance: multiline`) | `maxLength` 300/1000 por default del builder |
| `integer`, `decimal`, `range` | `number` | |
| `select_one L` | `radio` (pocas opciones) o `select` (`appearance: minimal/autocomplete`, o muchas) | value = `name`, label = `label` (ver 7.4) |
| `select_multiple L` | `checkbox` | guarda **array** (R16) |
| `select_one` con `search('X')` o `select_one_from_file X.csv` | `select` con `dataSource` sobre un shared_resource | ver 7.3 |
| `date` / `time` | `date` / `time` | |
| `dateTime` | `date` + `time` (no hay tipo fecha-hora) | `defaultToNow: true` si era "fecha de registro" |
| `image` | `image_single` (`appearance: new` → `cameraOnly: true`) | |
| `image` con `appearance: signature` | `signature` | |
| `image` con `annotate`/`draw` | `image_single` | se pierde el dibujo; avisar |
| `file` | `file_single` | |
| `audio`, `video` | sin equivalente utilizable | el container de adjuntos no admite audio/video (§4.6) |
| `geopoint` | `location` | `geotrace`/`geoshape`: sin equivalente |
| `barcode` | `qr` en modo `read` solo si el código matchea un maestro (§3.13); si no, `text` | |
| `note` | `info_text` (`content` estático) | con `${x}` en el texto → `dynamicContent` (`sourceType: form_component`) o un lookup (7.3) |
| `calculate` | `calculation` (aritmética), `conditional` (`if()`), lookup `info_text` (`pulldata`), o se descarta | ver 7.2 |
| `acknowledge` | `radio` de una opción, o `link_required` si el "acepto" depende de abrir un enlace | |
| `begin group` / `end group` | `FormGroup` | `field-list` no aplica; mandá `layout` (§3.15) |
| `begin repeat` | `FormGroup` con `isRepeater: true` | `repeat_count` → `repeaterMode: dynamic/static`; tope 20 instancias (§3.14) |
| `start`, `end`, `today`, `deviceid`, `username`, `audit` | se descartan | la plataforma ya guarda fecha, usuario y versión de la respuesta |
| `rank`, `trigger` | sin equivalente | avisar |

### 7.2 Columnas

| XLSForm | DynamoForms |
|---|---|
| `required: yes` | `required: true` (`required_message` no tiene equivalente) |
| `hint` | `helpText` |
| `label` con `${x}` | sin interpolación en labels: mostrá el valor con un `info_text` |
| `relevant` | `conditionalDisplay` (campo o grupo, R3). `${x}='v'` → `equals`; `selected(${x},'v')` → `contains`; `${x}!=''` → `not-empty`; varias condiciones → `conditions[]` + `conditionsLogic` AND/OR. XPath con aritmética, `count()` o mezcla de and/or anidados → interponé un `conditional` que calcule el flag y condicioná contra él (R2/R5) |
| `constraint` | `text`: `textConfig.pattern` (regex). Rangos numéricos o reglas cruzadas → `blockingRules` (§4.10, **solo cliente**). `constraint_message` → `message` |
| `choice_filter` | `dataSource.dynamicFilter` (`dependsOn` + `field`) sobre un shared_resource. Con opciones estáticas filtradas hace falta un maestro (7.3) |
| `default` | `today()`/`now()` → `defaultToNow: true`. Un default estático: no verificado — construilo una vez en la UI y leelo |
| `readonly: yes` | en un `note`, nada. En un campo de captura no hay "solo lectura" genérico: heredado de una tarea (`isEditable: false`), calculado, o `systemManaged` (§0). Un `select` de solo lectura del XLS suele ser un error del XLS: preguntá |
| `appearance` | `minimal`/`autocomplete`/`search` → `select`; `likert`/`horizontal` → `radio`; `multiline` → `textarea`; `new` → `cameraOnly` |
| `settings.instance_name` | sin equivalente (si identifica el registro, es candidato a `auto_id` o PK) |
| `settings.key` / `key_policy` (Smap) | PK lógica + prefill: `forms_set_form_pk` (R10/R11) |
| `role::<rol>` (Smap, permisos por fila/campo) | solo hay control de acceso **por form** (`forms_set_form_role`, §4.9); el filtro por fila o por campo no tiene equivalente — avisar |

### 7.3 `pulldata`, `search()` y referencias a otros formularios

En ODK/Smap un form "lee" datos ajenos de dos formas: un **CSV adjunto** al form
(`pulldata('lista','col','col_llave',${llave})`, `search('lista')`) o, en Smap, **otro
formulario** del mismo servidor (fuentes `linked_s…`). **DynamoForms no tiene CSV
adjuntos: toda fuente de consulta es un form + su shared_resource.** El patrón es
siempre el mismo:

```
form FUENTE (maestro) ──trigger──▶ shared_resource (tabla espejo, columnas elegidas)
                                         │
             ┌───────────────────────────┼─────────────────────────────┐
             ▼                           ▼                             ▼
  select con dataSource        info_text con dynamicContent      conditional que lee
  (= search / choice_filter)   (= pulldata + note)               ese info_text (= pulldata
                                                                  usado en relevant)
```

**Pasos:**

1. **Identificá la fuente** de cada `pulldata`/`search` (el primer argumento).
   - ¿Es otro formulario que también se migra? Ese form se vuelve **maestro**: se
     migra PRIMERO y lleva el kit completo (R10: PK, prefill, baja y reactivación).
   - ¿Es un CSV estático (catálogo, padrón)? Se crea un form maestro con esas columnas,
     se carga el CSV (en loop con `skip_notifications: true`, §0) y se le pone el kit.
   - ¿Ya existe en Dynamo? `forms_list_shared_resources({ project_id })` y buscalo por
     columnas, no solo por nombre.
2. **Creá el shared_resource** (`forms_create_shared_resource`) con la columna llave
   + todas las columnas que los `pulldata` leen.
3. **Traducí los nombres de columna.** El nombre en Dynamo sale del **label** del
   componente del maestro (R12), no del encabezado del CSV: `Documento_key` puede
   llamarse `identificacion`. Usá los values de `column_mapping`. Para comprobar que las
   llaves existen: `forms_check_shared_resource_values`.
4. **Traducí cada consumidor:**

| XLSForm | DynamoForms |
|---|---|
| `select_one L` + `appearance: search('lista')` | `select` con `dataSource: { type: "shared_resource", resourceId, valueField: <llave>, labelField: <columna legible> }` |
| `choice_filter: col = ${otro}` | `dataSource.dynamicFilter: { dependsOn: "comp-otro", field: "<col>" }` |
| `calculate = pulldata('lista','Nombre','llave',${sel})` + `note "Nombre: ${Nombre}"` | UN `info_text` visible con `dynamicContent`: `dataSources[{ sourceType: "shared_resource", resourceId, operation: "first", fields: ["nombre"], dynamicFilter: { dependsOn: "comp-sel", field: "llave" }, placeholder: "nombre" }]`, `template: "Nombre: {{nombre}}"`. Varios `pulldata` de la misma fila = varios `dataSources` en el mismo `info_text` |
| `pulldata` usado en un `relevant` | `info_text` oculto (raw) + `conditional` que lo lee + `conditionalDisplay` contra el `conditional` (R5 caso 3, R8) |
| `pulldata` que tiene que quedar **guardado** como dato | `info_text` **visible** con template solo `{{x}}`. Oculto no se persiste (R14); que el visible sí quede en `response_data` se infiere de R14 — confirmalo con `forms_list_form_responses` en el primer envío |
| contar o traer el último registro de otro form | `info_text` con `operation: "count"` / `"last"` sobre su shared_resource (R9) |

5. **No es `pulldata` aunque lo parezca:**
   - Llevar datos de un form a otro en un **flujo** (la respuesta de A abre una tarea en
     B ya precargada) → plantilla de tarea con `inheritance_mapping` (§4.2).
   - **Modificar** registros de otro form cuando se guarda este → cascada (§4.12).
   - Editar un registro existente buscándolo por llave → PK + prefill (R10).

6. **Con muchos forms, primero el grafo.** Listá todas las fuentes que aparecen en
   `pulldata`/`search`/`choice_filter` de todos los XLS, y migrá en orden: maestros
   sin dependencias → maestros que dependen de otros → forms operativos. Una fuente
   que no existe en Dynamo bloquea a todos sus consumidores.

### 7.4 Decisiones que no se traducen solas

- **Value de las opciones:** si se van a cargar datos históricos, usá el `name` del XLS
  como `value` (es lo que guarda el legado) y el `label` como texto. Si el form nace
  sin histórico, el value puede ser legible, pero decidilo una sola vez por proyecto.
- **XLS inconsistente** (1 de 26 ítems obligatorio, un select en solo lectura, errores
  de tipeo): no lo copies en silencio ni lo "arregles" en silencio. Listalo y que el
  dueño decida; con muchos forms, fijá una **política** (ej. "todo ítem de inspección
  es obligatorio") en vez de preguntar form por form.
- **Metadatos** (`start`, `end`, `deviceid`): descartalos y decí que la plataforma ya
  los registra.
- **Verificá lo construido**, no solo el schema: un envío de prueba (o la vista
  previa) con una llave real para ver que el lookup resuelve. Un `dynamicFilter.field`
  mal escrito no da error: devuelve "Sin datos".
