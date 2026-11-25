---
name: forms-builder
description: Use when designing or building a form in DynamoForms (forms-dynamo) through the forms_* MCP tools for any Dynamo client or project, covering the 29 field types in production, the 4 intake typologies, shared resources, task templates and tasks, PK and activation modes, custom notifications (create, update, delete), PDF templates, attachments, consent, roles and form access, cross-form cascades, scheduled rules (the "automatic forms" M1 engine), blocking rules, conditional display, repeaters, offline, and machine-to-machine loading (dyn_mt_ tokens, Entra client_credentials, idempotency_key, client_local_id, skip_notifications). Systematizes ADR-20 "Dynamo Builder" and the 16 ADR-22 "Schema Maestro" rules for a zero-context agent building a production-quality form; organization, project and user setup comes first through the client-onboarding skill. Reference forms-mcp 1.53.63 (PROD) / 1.53.69 (QA). XLSForm (ODK/KoBo/Smap) translation is NOT done here, use xlsform-translator.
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

**Versión de referencia (2026-10-22).** Verificada contra producción (`origin/main`):
`forms-mcp` **1.53.3** (gateway PROD, `mcp.dynamotech.co`: la fija el lockfile de `mcp-dynamo` main
`ae7a367`, junto con `analytics-mcp` 0.105.3 y `auth-mcp` 1.14.0) contra `forms-dynamo` main `a83f51e5`.
El salto de 1.52.14 a 1.53.3 se verificó por diff de los tarballs publicados (nombres, descripciones y
parámetros de las tools) y contra el código de `forms-dynamo`; el resumen está en §0 («Qué cambió entre
`forms-mcp` 1.52.14 y 1.53.3») y cada cambio está aplicado en la sección que cita. **Lo que esta skill dice
de Analytics, Auth, Ops y del resto de los repos NO se re-verificó el 2026-10-22**: sigue como en la
auditoría del 2026-10-12 (`analytics-mcp` 0.73.0, `auth-mcp` 1.11.0; `analytics-dynamo` main `91c298f1`,
`mcp-dynamo` main `9abc28a`, `ops-dynamo` main `6cde33e`, `auth-dynamo` main `ef528e6`).

**Actualización 2026-11-18 (auditoría de fábrica S14/S15).** Versiones verificadas en los lockfiles de `mcp-dynamo`
(`package-lock.json`): el gateway PROD (`main`) sirve `forms-mcp` **1.53.63** y el gateway QA (`qa`), **1.53.69**; el
último publicado en el registro del paquete era 1.53.71. `package.json` de `forms-dynamo/mcp` no sirve de referencia
(dice 1.53.0: las versiones las sube el CI al publicar). Lo agregado desde 1.53.3, con la sección donde está
aplicado (versión mínima medida por diff de tarballs publicados, con la última versión donde NO estaba):
- `forms_get_attachment_link_ttl`, `forms_set_attachment_link_ttl`, `forms_get_org_attachment_link_ttl`,
  `forms_set_org_attachment_link_ttl` (vigencia de links de adjuntos; presentes ya en 1.53.40): §4.6.
- `forms_backfill_qr` y `forms_export_qr` (QR en lote; presentes ya en 1.53.40): §3.13.
- `forms_submit_incidents` con columnas de subida y red (`uploadPhase`, `fileSizeBucket`, `fileKind`, `networkType`,
  `networkEffective`, `online`; presentes en 1.53.41, ausentes en 1.53.40): §4.6.
- `scan_filter_warnings` en `forms_create_form`/`forms_update_form` (presente en 1.53.45): §3.13.
- `repeaterSummary` y `REPEATER_SUMMARY_INVALID` (presentes en 1.53.60, ausentes en 1.53.58): §3.14.
- `calculation.operation: "timediff_previous"` (§3.8), `reject_message` de las cascadas (§4.12) y
  `DATE_FORMAT_INVALID` (§3.10): presentes en 1.53.63, ausentes en 1.53.60.
- `{{variable|fecha_larga}}` en notificaciones (presente en 1.53.65, ausente en 1.53.63): §4.4.
- `warnings` en notificaciones custom y variables `{{campo:<id>}}` (presentes en 1.53.67, ausentes en 1.53.66): §4.4.
- Rechazos `P0021` y `P0022` de `forms_submit_*` (nota en las descripciones desde 1.53.67; los emite la base según el flag, con cualquier versión del MCP): §0 (validación de servidor).
El conteo de tools de §0 (93) es el del gateway al 2026-11-18 (`FORMS_TOOLS`); cuéntalo en tu sesión.

**Actualización 2026-11-03 (ola Sprint 14 C, PROD): `forms-mcp` 1.53.45 y `analytics-mcp` 0.105.19.** El
resto de la skill se verificó contra 1.53.3; lo que cambió con esa ola y afecta lo que armás está en §3.3
(`maxImages` hasta 50, con una restricción vigente) y §3.9 (comparaciones numéricas con negativos).

**La fase 1.2 ya está en PROD (2026-10-19).** Los tipos `barcode` y `georeference`, las claves nuevas de
`qrConfig`/`biometricConfig`, la revalidación de lecturas en el servidor y los códigos
`P0011`–`P0013`/`P0016`–`P0018` llegaron a `main` de `forms-dynamo` con el release #1892 (2026-10-19): el commit de la
integración (`e75e11b0`, #11642) es ancestro de `main`, `FORM_COMPONENT_TYPES` de `main` lista 29 tipos y los
workflows «Deploy to Production» y «Deploy Forms DB» de ese merge terminaron en verde. `forms-mcp` 1.53.3
trae su validación (`validateScanConfig`, `validateGeoReferenceConfig`). §3.13.1 y §3.13.2 se escribieron el
2026-10-12 contra la rama `feature/fase-1-2-integracion`; el 2026-10-22 se contrastaron con ese validador
(claves de cada modo, enums, topes y códigos de regla) y con las notas de envío de las tools `forms_submit_*`,
sin diferencias, pero no se re-auditaron línea por línea contra `main`. Lo que depende de un interruptor del
servidor (`capture_read_guard`, `FORMS_GEO_ENFORCEMENT_ENABLED`) no se verificó en vivo.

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

## 0. Inventario de tools MCP `forms_*` (93 en el gateway al 2026-11-18) + `dynamo_session_status`

**93 es la superficie del gateway** (`mcp.dynamotech.co`: `FORMS_TOOLS` de
`mcp-dynamo/packages/mcp-gateway/src/manifest.ts` lista 93 el 2026-11-18, igual en `main` con `forms-mcp` 1.53.63
(PROD) y en `qa` con 1.53.69; el valor en vivo lo da `dynamo_session_status().versiones.forms`). El paquete `forms-mcp` define 82 y el
gateway no sirve `forms_session_status`. En 1.52.14 eran 72 en el gateway: 1.53 suma 9 tools (lista en «Qué
cambió entre `forms-mcp` 1.52.14 y 1.53.3», más abajo).
La superficie crece casi cada semana — **no confíes en este número ni en la tabla de abajo como lista
cerrada**: la fuente de verdad es lo que devuelve `ToolSearch`. Si una tool que
necesitás no aparece en la tabla, buscala igual antes de declarar un gap; y si esta
skill dice "UI-only" de algo que sí tiene tool, la skill está desfasada — usá la tool
y corregí la skill. **Listado cacheado:** si tu `ToolSearch` muestra una tool más vieja de lo que
describe esta skill (por ejemplo `forms_create_custom_notification` solo para email, sin
`conditions` ni `channel_type`) o no lista `forms_delete_custom_notification`, tu cliente tiene el
listado en caché (o no lista alguna de las 9 tools de 1.53): confirmá
`dynamo_session_status().versiones.forms` (≥ 1.53.3) y abrí una sesión nueva.

El paquete `forms-mcp` define además `forms_session_status` (acepta `project_id` y devuelve
`is_project_admin` y `delegated_menu_keys`), pero el gateway no la sirve y el modo stdio local está
deprecado desde 1.0.0: el server sale con error al arrancar. **No hay forma de usarla.** Si la nota de
error de una tool te la recomienda, ignorala y usá `dynamo_session_status`.

Cargalas con `ToolSearch({query: "forms_", max_results: 100})` al empezar (con 80 se
corta la última; con 40, la mitad). Antes de
escribir nada, `dynamo_session_status({})` te dice quién sos, en qué ambiente y, en `dominios`, tu
identidad en analytics/forms/auth (más un resumen de ops aparte y las `versiones` de cada paquete) —
corré esto primero si no estás seguro de tu rol en el proyecto destino.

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
| Form (CRUD) | `forms_create_form`, `forms_get_form`, `forms_list_forms`, `forms_update_form`, `forms_copy_form`, `forms_delete_form`, `forms_list_schema_versions`, `forms_restore_schema_version`, `forms_export_data_dictionary` | `forms_update_form.patch` es whitelist estricta: `title, description, schema, is_public, status, folder_id, is_favorite`. Cualquier otro campo se **rechaza**, no se ignora (`offline_enabled`/`test_mode_enabled` van por `forms_set_form_flags`). `forms_create_form` además acepta `folder_id`, y rechaza un schema con `groups:[]` **y** `components:[]` ("Schema vacío no permitido"). `forms_list_schema_versions` lee los snapshots inmutables (`form_schema_versions`, escritos por trigger en cada UPDATE de `forms.schema`) — **no restaura**: restaurar es `forms_restore_schema_version` (con `dry_run:true` primero), que crea una versión nueva (§4.15). `forms_export_data_dictionary` devuelve el diccionario de campos de la versión vigente (§4.15). `forms_delete_form` es la única operación que borra un form — ver callout debajo de los gaps. `patch.schema` acepta además, por componente, `systemManaged: { default? }` (§3.9.2) y `clearWhenHidden: true` (§3.9.1). Ambos se validan en la tool; `systemManaged` exige que el form ya tenga PK, así que **no se puede declarar en `forms_create_form`**: el orden es `forms_create_form` (sin `systemManaged`) → `forms_set_form_pk` → `forms_update_form` con `systemManaged`. `patch.schema` acepta también `partitionRules`/`membershipRules` (§3.15), reglas de servidor que se validan en cada envío. `forms_create_form`/`forms_update_form` devuelven `conditional_config_warnings` cuando un `conditional` quedó mal armado: leé esa clave (§3.9). Desde 1.53, `forms_update_form` rechaza (`22023`) un `schema` que AGREGA una referencia rota (#10996): un `resourceId` de otro proyecto o inexistente, una columna que no está en el recurso, o un id de componente o grupo que no existe en el schema; las referencias rotas que el form ya tenía no bloquean. `forms_copy_form` nace como `"Copy Of …"` (§4.5). |
| Carpetas | `forms_list_folders`, `forms_create_folder`, `forms_update_folder`, `forms_delete_folder` | Mover un form a una carpeta: `forms_update_form({ patch: { folder_id } })`. `forms_delete_folder` pide `expected_name` y por defecto rechaza si no está vacía; con `force:true` el contenido SUBE un nivel (nunca borra forms). La UI ordena por nombre: prefijos `1.`, `2.` fijan el orden. Dos carpetas no pueden llamarse igual en el mismo nivel, **ni en la raíz** (`23505 "Ya existe una carpeta llamada …"`): un reintento falla, no duplica. La carpeta (y el padre) tiene que ser del mismo proyecto (`42501`, indistinguible de "inexistente"), y no se puede mover dentro de sí misma (`22023`). `force:true` en delete también da `23505` si al subir el contenido choca un nombre. |
| Modo, PK y flags | `forms_set_form_mode`, `forms_set_form_pk`, `forms_set_form_flags` | Van por su propia tool — **NO** entran en el patch de `forms_update_form`. `forms_set_form_flags` fija `offline_enabled` y/o `test_mode_enabled` (§4.11; antes de 1.53 no había tool para ellos). Un form en modo `deactivation`/`activation` se *ejecuta* por MCP con tools propias, no con `forms_submit_private_response` (§4.3.2). |
| Analytics | `forms_set_form_analytics` | Flag `forms.has_analytics`: es la llave de todo lo que Analytics hace con el form. Analytics además lee las TAREAS de tus plantillas (`query.source:"tasks"`, §4.7). |
| Consentimiento | `forms_list_consent_purposes`, `forms_set_form_consent_config`, `forms_get_consent_status`, `forms_list_consent_records`, `forms_record_client_attestation` | Catálogo cerrado de finalidades — no se crean finalidades nuevas por acá. |
| Recursos compartidos | `forms_create_shared_resource`, `forms_list_shared_resources`, `forms_check_shared_resource_values`, `forms_set_shared_resource_readers`, `forms_update_shared_resource` | Solo catálogo — nunca vuelca el contenido de la tabla dinámica. `read_role_ids` (en create y en `forms_set_shared_resource_readers`, reemplazo completo; `null` reabre, `[]` se rechaza) limita qué roles del proyecto leen las **filas** del recurso (además de los admins). Con roles lectores, los selectores de los forms que usan el recurso quedan **vacíos** para quien no tenga el rol y para anónimos de un form público: antes de ponerla, listá qué forms lo usan como `dataSource` y qué roles los llenan. Crear un recurso exige ser project-admin (un delegado `forms-management` no alcanza, aunque la descripción de la tool diga lo contrario). `forms_update_shared_resource` (desde 1.53) edita nombre, columnas y filtro de un recurso existente; no lo borra. §4.1. |
| Plantillas de tarea | `forms_create_task_template`, `forms_update_task_template`, `forms_list_task_templates`, `forms_list_tasks`, `forms_list_task_template_skips` | Los 4 tabs (General/Asignación/Herencia/Filtros) en una sola llamada, con pre-vuelo de validación. Aceptan también `one_task_per_response`, `allow_submit_after_due`, `notify_on_assign`, `start_date`/`due_date` dinámicos, `auto_complete`, `complete_on_submit`, `group_by`, `title_template`, `enforce_inheritance` (la herencia la impone el servidor y el form destino pasa a ser **solo por tarea**), `reassign_overdue_role_id` (barrido diario que pasa las vencidas a un rol) y `token_rc_components` (opciones de recursos compartidos para tareas por enlace), §4.2. `forms_list_task_template_skips` explica por qué una respuesta NO generó tarea. `forms_list_tasks` devuelve `is_overdue` e `is_started` por fila y filtra con `overdue` y `started` (habilitadas vs próximas, desde 1.53.0; §4.2). Si tu `ToolSearch` no muestra los últimos parámetros, tu listado está cacheado. |
| Notificaciones | `forms_list_custom_notifications`, `forms_create_custom_notification`, `forms_update_custom_notification`, `forms_delete_custom_notification`, `forms_list_notifications`, `forms_retry_notification`, `forms_webhook_timeout_report` | Crear (email o webhook, con condiciones), editar (nombre, destinatarios, activo, condiciones, asunto, cuerpo, plantilla PDF y `include_pdf`) y borrar (con `expected_name`). `is_active` nace en **`true`** al crear: manda correos reales desde la próxima respuesta que cumpla las condiciones, así que creala apagada y probala. `forms_webhook_timeout_report` mide los timeouts de webhooks y su desenlace (§4.4). |
| Plantillas PDF | `forms_list_pdf_templates`, `forms_create_pdf_template`, `forms_update_pdf_template`, `forms_begin_pdf_template_upload` + `forms_finish_pdf_template_upload` | CRUD completo de plantillas genéricas y overlay, incluida la subida del PDF base. Sin delete físico: la baja es `is_active:false`. Detalle en la skill `forms-pdf-builder`. |
| Roles y accesos | `forms_list_project_roles`, `forms_create_project_role`, `forms_delete_project_role`, `forms_set_user_role`, `forms_list_form_roles`, `forms_set_form_role`, `forms_list_menu_access`, `forms_grant_menu_access`, `forms_set_responses_level` | Lo que antes era UI-only (pantalla "Roles del Proyecto" y tab "Control de Acceso" del form). Ver §4.9. |
| Cascadas entre forms | `forms_list_cascade_rules`, `forms_set_cascade_rule`, `forms_preview_cascade`, `forms_list_cascade_log` | Al guardar una respuesta del form A, versiona respuestas vivas del form B enlazadas. §4.12. |
| Reglas programadas | `forms_list_schedule_rules`, `forms_set_schedule_rule`, `forms_run_schedule_rules`, `forms_list_schedule_runs`, `forms_list_schedule_occurrences`, `forms_void_schedule_occurrence` | Motor M1 ("formularios automáticos"): crea respuestas o versiones solas por fecha. Corre al guardar un registro (`cadence.on_submit`, desde 1.53), en el job diario de las 05:00 Bogotá (todas las reglas) y en una corrida de cierre a las 23:30 Bogotá (solo `weekly`/`once`); el job de cada 10 minutos se retiró. `forms_list_schedule_runs` distingue el origen de cada corrida (`origin`). Sin UI: solo MCP. §4.13. |
| Respuestas | `forms_list_form_responses`, `forms_deactivate_responses`, `forms_list_deactivated_responses`, `forms_submit_deactivation`, `forms_submit_activation` | Baja lógica, nunca borrado físico. `forms_deactivate_responses` (por `response_ids`) no tiene inversa por ids; un registro dado de baja se reactiva POR CLAVE con `forms_submit_activation`, y la baja por clave se ejecuta con `forms_submit_deactivation` (los tres, §4.3.2). `reason` es OBLIGATORIO (no vacío tras trim) y **efecto colateral no opcional**: las tareas vinculadas en "Pendiente"/"En Progreso" pasan a "Rechazado" en la misma transacción. `forms_list_form_responses` tiene tope duro de 500 (default 50) y devuelve `response_data` completo — paginá con `offset`/`since`, no vuelques PII de más al contexto. **Lo que ves depende de tu nivel de Respuestas** (§4.9): sin nivel `viewer`/`general` solo ves las TUYAS (`none` = solo lo propio; salvo que tengas el menú `forms-management` o `tasks-management`, que leen todas las respuestas del proyecto aunque el nivel sea `none`), así que un conteo bajo puede ser falta de permiso y no falta de datos. `only_active` (default `true`); `only_active:false` incluye las dadas de baja. |
| Envío de respuestas | `forms_submit_public_response`, `forms_submit_private_response`, `forms_submit_task_response` | Solo `response_data` — que tiene que ser un **objeto JSON** (un array, un escalar o `null` se rechaza con `22023 RESPONSE_DATA_NOT_OBJECT`) — nunca adjuntos/firma/ubicación inline (se rechaza cualquier `data:` URL). Los dos primeros aceptan `form_version` (leelo de `forms_get_form(...).current_version`): es el guard de staleness que rechaza el envío si el schema cambió entre que lo leíste y que enviaste. `forms_submit_task_response` recibe `task_id` (no `form_id`), cierra la tarea como "Completado" en la MISMA transacción, devuelve `submitted_after_due` y **no valida la ventana de disponibilidad del form**. Los dos primeros rechazan con `FORM_MODE_NOT_SUBMITTABLE` un form con `form_mode` `deactivation`/`activation` (§4.3.2). Qué calcula y qué NO valida el servidor en estos envíos: ver el bloque "Envío por MCP/API" debajo. |
| Adjuntos / storage | `forms_begin_attachment_upload` + `forms_finish_attachment_upload` (recomendada por defecto), `forms_submit_attachment` (solo archivos triviales), `forms_request_attachment_upload` + `forms_get_attachment_upload` (una persona sube por su navegador), `forms_get_attachment_delivered_links` | Las tres primeras operan sobre una `form_response_id` **ya enviada**. La vía de link humano sirve para clientes sin salida a `*.blob.core.windows.net` (p.ej. claude.ai) y admite modo borrador, antes de enviar (§4.6). |
| Diagnóstico de envíos | `forms_submit_incidents`, `forms_orphan_attachments` | Lecturas (pese al nombre, `forms_submit_incidents` no escribe). Responden "¿por qué no se guardó el envío de este form, tal día?": `forms_submit_incidents({ form_id \| project_id, from?, to?, class?, stage?, limit? })` une lo que reportó el navegador, el servidor y el MCP (default últimas 24 h, máx. 90 días; la ingesta tarda 1–5 min; nunca devuelve valores ni PII). `forms_orphan_attachments({ form_id })` lista los adjuntos que el janitor borró porque su envío nunca se completó (`lostAttachment: true` = pérdida real; hoy solo asocia el blob al form cuando la ruta lo trae, o sea la cola offline). Gate: admin del proyecto o global-admin. Usalas antes de reportar un bug de envío. |
| Bandeja personal | `forms_list_my_inbox` | La «campanita» de QUIEN LLAMA en un proyecto: tareas abiertas asignadas a vos o al pool de un rol tuyo y correos que te llegaron. Solo lectura, no marca nada como leído (§4.15). |
| Diagnóstico QA | `forms_get_pdf_access_token` | Inerte en PROD (flag apagado): devuelve 42501 incluso a un global-admin. |
| Reacciones (rx), `forms-mcp` ≥1.53.54 | `forms_get_response_reactions`, `forms_wait_reactions`, `forms_list_reactions`, `forms_reactions_health` (lectura), `forms_retry_reaction` (escritura, acepta `idempotency_key`) | Motor de reacciones asíncrono: espera con `forms_wait_reactions`, diagnostica con `forms_get_response_reactions`/`forms_list_reactions`/`forms_reactions_health` y reintenta una fallida con `forms_retry_reaction`. |
| Sesión y tokens | `dynamo_session_status`, `dynamo_token_mint`, `dynamo_token_list`, `dynamo_token_revoke` | No son `forms_*` — viven en el namespace `dynamo_*`. `dynamo_session_status` trae probes de analytics, forms y auth y un resumen de ops. Los tokens de máquina `dyn_mt_` son para cargas por script (§4.14). |

**Qué cambió entre `forms-mcp` 1.52.14 y 1.53.3** [verificado por diff de los tarballs publicados de
`@dynamotechtvt/forms-mcp` y contra el código de `forms-dynamo` main, 2026-10-22]. 1.53.4 está publicada
pero su `dist/` es idéntico al de 1.53.3. Esta lista es lo que **cambió respecto de la versión anterior de la
skill**; el detalle vive en la sección que se indica. Todo lo de la lista falta en 1.52.14 y está en 1.53.3, pero
llegó en versiones intermedias (1.52.15 a 1.52.29 y 1.53.0 a 1.53.3): en el resto de la skill «desde 1.53» quiere
decir «ausente en 1.52.14, presente en 1.53.3», no que la tool haya nacido en 1.53.0; la versión exacta se ve
comparando los tarballs. Los números `#NNNN` son los de los tickets del board de ops o de las PRs de forms-dynamo
que la skill cita para poder rastrear cada cambio.

- **9 tools nuevas (72 → 81 en el gateway):** `forms_set_form_flags` (`offline_enabled`/`test_mode_enabled`,
  §4.11), `forms_update_shared_resource` (editar un recurso compartido, §4.1), `forms_restore_schema_version`,
  `forms_export_data_dictionary` y `forms_list_my_inbox` (§4.15), `forms_webhook_timeout_report` (§4.4) y las
  tres de baja y alta por clave: `forms_submit_deactivation`, `forms_list_deactivated_responses` y
  `forms_submit_activation` (§4.3.2).
- **Tareas (1.53.0, #1894):** `forms_list_tasks` suma el parámetro `started` y el campo `is_started`; «Mis
  tareas» oculta por defecto las tareas abiertas que todavía no empiezan (§4.2).
- **Reglas programadas (#11679):** `cadence.on_submit` (la regla corre al guardar, encadenada hasta 4
  saltos), corrida de cierre a las 23:30 Bogotá, retiro del job de 10 minutos, `cadence.horizon:"year_end"` con
  `action.vigente_field_id`, y `forms_list_schedule_runs` con `origin`, `duration_ms`, `chain_depth`,
  `parent_run_id` y `source_response_id` (§4.13).
- **Filtros de orden sobre `currency` formateado (#11539):** `greater-than`/`less-than` en `source_filter` de M1 y
  `target_filter` de cascadas comparan el número de «COP 75.000» (§4.12, §4.13).
- **Fase 1.2 en PROD:** 29 tipos (`barcode`, `georeference`), claves nuevas de `qrConfig`/`biometricConfig`,
  revalidación de lecturas en el servidor, `P0011`–`P0013` y `P0016`–`P0018` (§3.13); las plantillas de tarea con
  `enforce_inheritance` heredan lectores `qr`/`barcode` del mismo maestro (§4.2); las plantillas PDF suman la
  fuente `georeference` (skill `forms-pdf-builder`).
- **Validaciones nuevas al guardar:** `forms_update_form` rechaza referencias rotas nuevas (#10996);
  `forms_set_form_mode` valida `form_mode_config` y acepta `reasonFieldId` (§4.3); `forms_set_form_pk` rechaza un
  maestro de códigos con `pk_conflict_mode:"version"` cuando la PK es el campo del código (§4.3);
  `forms_create_shared_resource` rechaza ids de columna inexistentes (`RC_COLUMNA_INEXISTENTE`, §4.1).
- **Envíos:** `forms_submit_public_response` y `forms_submit_private_response` rechazan un form de modo con
  `FORM_MODE_NOT_SUBMITTABLE` (§4.3.2).
- **Historial de versiones:** `forms_list_schema_versions` suma `restored_from_version` y `backfilled` (§4.15).
- **Borrado:** `forms_delete_form` rechaza un form con cualquier respuesta, activa o anulada, donde el bloqueo
  está activo (`FORM_CON_RESPUESTAS_BLOQUEA_BORRADO`, callout de más abajo).
- **Ya no son gaps:** escribir `offline_enabled`/`test_mode_enabled`, editar un recurso compartido, ejecutar los
  forms de baja/alta y reactivar por clave, y restaurar una versión del schema.

**Paginación.** Los `forms_list_*` paginan. `forms_list_forms` (`limit` 1-200, default 50; `offset`)
devuelve `has_more`/`next_offset` y corta cada página a ~1 MiB (`truncated_by_bytes: true`, no es
error): **seguí mientras `has_more` sea `true`**, aunque la página traiga menos filas que `limit`; por
default **no trae el `schema`** (`include_schema: true`, o `forms_get_form`, que sí lo trae). En los demás,
si el resultado llega exacto al límite, pedí la página siguiente antes de concluir. Topes:
`forms_list_task_templates` y `forms_list_tasks` default 50 / tope 200 (filtros `folder_id`/`is_active`/
`source_form_id`/`target_form_id` y `overdue`); `forms_list_schema_versions` default 20 / tope 100
(`include_snapshot`, `version_number`, `offset`); `forms_list_consent_records` tope 500;
`forms_list_cascade_log` tope 200; `forms_list_schedule_occurrences` tope 500
(`include_voided`); `forms_list_schedule_runs` tope 200; `forms_list_task_template_skips` default 100.
`forms_list_form_responses` acepta además `until` (rango `[since, until)`) y `user_id`. `forms_list_my_inbox` no pagina: devuelve hasta 50 no leídas por lista y `tasks_unread_more`/`notifications_unread_more` dicen cuántas quedaron afuera. `forms_list_deactivated_responses` no tiene parámetros de paginación (solo `form_id`).

**Reintentos e `idempotency_key`.** El gateway agrega a toda tool de escritura un parámetro opcional
`idempotency_key` (16-128 caracteres `[A-Za-z0-9._:-]`, ventana 24 h; recomendado un UUID v4 por intento
lógico). Con la misma clave y el mismo input no vuelve a ejecutar: devuelve el resultado registrado, o
`IDEMPOTENCY_OUTCOME_UNKNOWN` (verificá el recurso leyéndolo); la misma clave con otro input da
`IDEMPOTENCY_KEY_REUSED`. Usalo en todo `forms_submit_*`, `forms_create_*` y carga en loop: un error de red
en una escritura **no prueba** que no se aplicó. No lo aceptan las tools que devuelven credenciales
(`forms_begin_attachment_upload`, `forms_begin_pdf_template_upload`, `forms_request_attachment_upload`), el sondeo
`forms_get_attachment_upload` ni `forms_run_schedule_rules` (que con `dry_run:false` sí escribe) ni `forms_export_qr` (URLs firmadas de 15 min). Una
respuesta de más de 16 MiB no llega: en una lectura acotá la consulta; en una escritura el mensaje avisa que
**ya se ejecutó** y que no reintentes a ciegas.

**⚠️ `skip_notifications` en `forms_submit_private_response`** (default `false`, **solo
global-admin** — la RPC devuelve `NO_PERMISSION` si lo pedís sin serlo): existe por un
incidente real (2026-08-24: una carga de 18.129 respuestas sin el flag disparó 14.351
correos a clientes). **Si vas a cargar en loop —seed, migración, batch M2M— pasalo en
`true`** (y un `idempotency_key` distinto por fila, §4.14); para un envío humano normal, nunca.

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

**Envío por MCP/API (`forms_submit_*`): qué hace el servidor y qué NO.** Un agente que
envía por MCP no pasa por el navegador, así que todo lo que el navegador hacía por él
tiene que hacerlo él mismo:

- **Recalcula y PISA** en todo envío (UI, MCP, API o carga masiva) los `calculation`,
  `conditional` y `age`: el valor que mandes para esos tipos se ignora (§3.8, §3.9).
- **El `dynamicContent` de un `info_text` (lookups a shared_resource, `form_component`) no lo resuelve el
  servidor por defecto.** Existe un motor server-side (#6805, Fases 1 y 2) que lo recalcula **solo** si la
  clave del `info_text` viene ausente, lo consume un `conditional`/`calculation` o es la PK, y el flag
  `info_text_dynamic_server_recompute` está encendido para ese form; los flags nacen apagados y su estado en
  PROD no está verificado, y quedan fuera `isImage`, la operación `label` y los repetidores sin el sub-flag.
  Regla práctica: si el form tiene un `conditional`, un `calculation` o una PK que lee un `info_text`
  dinámico, **mandá vos el valor ya resuelto** en `response_data` (con la clave presente el servidor nunca la
  pisa); si no, el derivado cae a su `defaultValue`/0 y la PK sale vacía, sin error mientras `forms_runtime_flags.derived_unresolved_enforcement` esté apagado (nace apagado). Encendido, el trigger `b_derived_unresolved_guard` rechaza el envío con `P0020` `DERIVED_UNRESOLVED`, salvo canal app, cascadas, reglas programadas, auto-completado y carga masiva. Un `info_text`
  **estático** ausente sí se completa desde `schema.content`, y los `info_text` `form_component`/`value` de
  filas nacidas de una cascada (§4.12) sí se recalculan. `[no verificado en vivo]`: probalo en QA antes de
  prometerlo.
- **Validación de servidor de `required` y `blockingRules` (#18053): existe, pero NACE APAGADA.** Un trigger
  (`trg_validate_form_response_required`) rechaza con **`P0021` `REQUIRED_FIELD_MISSING`** un envío que omite un
  campo `required` visible (el mensaje lista las etiquetas y, en un repetidor, la fila) y con **`P0022`
  `BLOCKING_RULE_VIOLATED`** uno que dispara una regla de bloqueo (el mensaje es el de la regla). Cada una tiene su
  interruptor (`forms_runtime_flags.required_enforcement` y `blocking_rules_enforcement`) y ambos nacen en `false`:
  con el interruptor apagado el servidor sigue sin validar, así que **tampoco hoy puedes confiar en él**: manda
  todos los obligatorios y respeta las reglas de bloqueo por tu cuenta. Estado al 2026-11-17 (nota del ticket
  #18064): cuatro de los nueve flags de enforcement (`required`, `blocking_rules`, `pattern`, `option`; allowlist de `enforcement-flags.sql`) estaban apagados en
  PROD y el encendido es una decisión pendiente de Daniel; consulta el estado real antes de asumir. Con el
  interruptor encendido: respeta ocultos y condicionales, es solo-hacia-adelante (en UPDATE cuentan solo los
  required cuyo valor cambió), y **exime** las cargas con `skip_notifications` (M2M) y la carga masiva, las cascadas,
  las reglas programadas y el auto-completado. Tipos que valida como required: text, textarea, number, date, time,
  select, radio, checkbox y shared_resource. Por MCP el rechazo llega como error del `forms_submit_*` y no guarda
  nada. Fuente: migración `20270127100053_forms_required_blocking_enforcement.sql` y nota de las tools
  (`REQUIRED_BLOCKING_SUBMIT_NOTE`) en `forms-dynamo` `main`; `db/audits/required-blocking-enforcement-2026-11/`
  mide cuántos envíos existentes violarían cada regla.
- **SÍ valida**: la forma de `response_data` (objeto), `maxLength` (`P0005`) y `minValue` (`P0008`)
  (§3.1, §3.8), `systemManaged` (§3.9.2), `partitionRules`/`membershipRules` (§3.15), la versión del
  schema si mandás `form_version` (`P0004`) y aplica `clearWhenHidden` (§3.9.1). Detrás de kill-switches
  que **nacen apagados** (estado en PROD no verificado): el tipo numérico de `number` (`P0010`), un valor
  fuera de las `options` estáticas de `select`/`radio`/`checkbox` sin `dataSource` (`P0014`) y
  `textConfig.pattern` (`P0015`). Códigos en §6.1.
- **NO resuelve la herencia de una tarea** al responderla por `forms_submit_task_response`: sin
  `enforce_inheritance`, mandá vos los campos heredados (§4.2).
- **NO puede registrar el consentimiento del titular**: las tools `forms_submit_*` no aceptan
  `p_consent`; en un form con finalidades `necesaria` un envío por MCP se rechaza (§4.8).

**Gaps conocidos de superficie MCP** (no inventar workarounds — avisar al usuario y,
si hace falta, que lo resuelva un admin desde la UI):

- **La ventana de disponibilidad** (`window_start_date`,
  `window_end_date`, `window_start_time`, `window_end_time`, `window_weekdays`,
  `window_timezone`) — `forms_get_form` sí las devuelve como lectura, pero no hay
  tool para **escribirlas**. Estos campos no están en la whitelist de
  `forms_update_form.patch`. (`offline_enabled` y `test_mode_enabled` ya no son gap: desde 1.53 se
  escriben con `forms_set_form_flags`, §4.11.)
- **El cambio de canal, `target_url` o `secret_ref`** de una notificación existente —
  `forms_update_custom_notification` no los toca; se fijan al crear con `forms_create_custom_notification`
  o desde la UI (§4.4).
- **Copiar el PDF base al clonar un form** — `forms_copy_form` clona las FILAS de
  `form_pdf_templates` pero NO el archivo en Storage (`pdf_storage_copies` lista lo
  pendiente). Se repara subiendo el PDF otra vez con `forms_begin_pdf_template_upload`
  pasando el `template_id` de la copia.
- **Repoblar un shared_resource sin cambio de columnas ni de filtro** (el backfill de R13).
  Editar un recurso existente ya tiene tool desde 1.53, `forms_update_shared_resource` (§4.1), pero
  repuebla **solo** cuando **cambia el filtro** o **se agregan columnas**; solo quitar columnas no repuebla, y la
  tool exige al menos un cambio, así que un **backfill puro sobre filas existentes NO se repuebla** por acá.
  El delta forzado que sirve (`remove_columns` + `add_columns` de la misma columna, o tocar el filtro) lo
  frena el guard de consumidores si algún form usa esa columna (`RC_COLUMNA_EN_USO`) —
  `[inferido de la descripción de la tool, no probado]`. Correr `populate_shared_resource(<resource_id>)` en base
  no tiene superficie de agente: avisalo en vez de dar por hecho que el maestro quedó al día.
- **Operaciones sin superficie de agente** (deuda declarada en `forms-dynamo/mcp/src/surface-catalog.ts`; no
  inventes workarounds): la carga masiva CSV (wizard de la UI); **clonar una plantilla de tarea o una tarea y
  reasignar una tarea a mano** (recreá con `forms_create_task_template`, o reasigná desde la UI); y
  **exportar CSV** (exento: la alternativa es `forms_list_form_responses` paginado).
- **Reglas de bloqueo** (`schema.blockingRules[]`) no tienen tool dedicada, pero SÍ
  viajan dentro del `schema` que aceptan `forms_create_form`/`forms_update_form` —
  se arman ahí.
- **`test_mode_enabled`** (toggle "Modo prueba" del tab "Información Básica" —
  desactiva la validación de campos obligatorios para poder probar un form sin
  llenarlo completo) — desde 1.53 se escribe con `forms_set_form_flags` (no con el patch de
  `forms_update_form`). Además de los obligatorios, también desactiva el gate de `link_required` (§3.5).
  Apagalo antes de salir a producción (§4.11).

**⚠️ `forms_delete_form` — la operación más destructiva de la superficie.**
Borra FÍSICAMENTE un form (`forms_admin_delete_form`), en CASCADE: respuestas,
adjuntos, ubicaciones, versiones de schema, plantillas PDF, notificaciones, `form_roles`, **todas las
plantillas de tarea donde el form es origen o destino y sus tareas**, **el recurso compartido que nace de
este form** (y con él, las opciones de todos los forms que lo consultan), la clasificación de datos y, del
lado de Analytics, los dashboards del form. La auditoría biométrica (`biometric_audit`)
también se borra (su FK `form_id` es `ON DELETE CASCADE`; el `SET NULL` de `form_response_id` no la salva):
la descripción de la tool en 1.53 lo lista entre lo que arrastra el CASCADE. Si el form participa en una regla
de cascada o programada, el borrado falla por la FK (`23503`; también lo dice la descripción de la tool):
deshabilitá o borrá la regla antes. Tampoco
borra los blobs de Storage (los recoge el janitor diario de las 04:30 UTC, no al instante). NUNCA borra si el form tiene
consentimientos registrados (`CONSENT_LEDGER_BLOQUEA_BORRADO`: `consent_record` es
append-only por trigger y no tiene `ON DELETE` hacia `forms`) — para esos casos, la
alternativa no destructiva es `forms_update_form({ patch: { status: "closed" } })`.
**Desde 1.53, en los ambientes con el bloqueo de borrado activo, un form con CUALQUIER respuesta —activa o
anulada— se rechaza con `FORM_CON_RESPUESTAS_BLOQUEA_BORRADO`**: un trigger de la base lo impide para todo
camino (esta tool, la UI y el borrado del proyecto entero), no es un error de permisos, no hay flag para
forzarlo y anular respuestas (`forms_deactivate_responses`) no lo habilita (una respuesta anulada sigue siendo
una respuesta). Donde el bloqueo no está activo rige el CASCADE de arriba, así que **antes de borrar mirá con
`forms_list_form_responses` que no tenga respuestas**; si las tiene, `status:"closed"`.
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

**Qué NO se construye con esta skill.** La radicación de PQRS (peticiones, quejas, reclamos y
sugerencias, con SLA, radicado y canales públicos con QR) **no es un form de DynamoForms**: tiene su
propio formulario público y sus tablas, y se configura con las tools `pqrs_*` (`pqrs_initialize_project`,
`pqrs_list_form_fields`/`pqrs_update_form_field`, `pqrs_upsert_sla_policy`, …). Si el pedido es "radicación
de PQRS", no armes un form acá: son productos distintos que cuelgan del mismo proyecto de auth.

**Antes de construir: organización, proyecto, usuarios y apps.** Todo form vive en un `project_id` que ya
tiene que existir, con la app `forms` habilitada y sus miembros adentro. Ese alta
(`auth_create_organization`, `auth_create_project`, `auth_set_project_app`, `auth_add_project_member` /
`auth_invite_user`, y después el acceso a las demás apps) no es de esta skill: vive en la skill
**`client-onboarding`** del mismo plugin. Si el cliente o el proyecto son nuevos, hacé eso primero y volvé
acá con el `project_id`.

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
  ciegas. Un global-admin sí resuelve nombre → `project_id` con `auth_list_projects` (filtro por
  organización); si el proyecto todavía no existe, es `client-onboarding`.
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
  poder enviarlo; ojo: el schema lo lee cualquier miembro con la app `forms`)? ¿Qué rol, y ese rol ya
  existe en el proyecto? (§4.9 — se configura por MCP).

**No adivines PK, modo, o roles si el pedido no los especifica.** Preguntá. Un
`pk_field_id` mal elegido o un modo mal configurado es difícil de corregir después
sin dejar datos huérfanos (ver R10/R11).

### 1.2 Las 4 tipologías de ingreso — cuándo usar cada una

| Tipología | Tool de envío | Cuándo usarla |
|---|---|---|
| **Form público** (`is_public: true`) | `forms_submit_public_response` | Captura externa sin cuenta: encuestas, formularios de clientes/proveedores externos, landing de registro. Respuestas quedan `is_anonymous=true, user_id=NULL`. |
| **Form privado** | `forms_submit_private_response` | Operación interna con control de acceso: el caller necesita ser global-admin, project-admin, tener un rol que el form exige en `form_roles`, o tener una tarea asignada sobre ese form. Un form privado **sin `form_roles`** ya no acepta a cualquier miembro del proyecto al enviar (§4.9); su definición (el `schema`) sí la lee cualquier miembro con la app `forms`. La "tarea asignada" cuenta solo si es directa (`assigned_to`), no de pool por rol. Si el form es destino de una plantilla con `enforce_inheritance`, `forms_submit_private_response` lo rechaza (`22023`): solo se responde por `forms_submit_task_response` (§4.2). |
| **Carga masiva (bulk upload)** | (UI/wizard — no hay tool MCP de carga masiva. Por agente: `forms_submit_private_response` en loop con `skip_notifications: true` (solo global-admin) y un `idempotency_key` por fila; para migrar un legado con idempotencia por `client_local_id`, la API M2M de §4.14 y la skill `forms-legacy-migration`) | Migrar histórico de un sistema legado, o cargar en lote datos que ya existen en otro formato. Ver la lista EXACTA de tipos excluidos abajo. |
| **Task template pre-cargado** | `forms_submit_task_response` | Flujo encadenado: una respuesta en el form A dispara automáticamente una tarea en el form B, heredando campos/grupos del A. Usalo cuando el negocio tiene un proceso de varios pasos (ej. "captura" → "revisión" → "aprobación"), no para forms independientes. |

**Un form público con Turnstile (Cloudflare) se prueba en Claude in Chrome, no por MCP.** `forms_submit_public_response` no ejercita el widget, así que no valida lo que ve una persona. Daniel abre el link público en Chrome; Claude llena, envía y verifica la respuesta con `forms_list_form_responses`. En PROD Cloudflare suele pasar sin desafío: el estado «verificación pendiente» no se reproduce ahí y se prueba en QA (EGM Solicitud de ingreso `862e9e43`, #14134, 2-nov-2026).

**Tipos excluidos de la carga masiva en PROD, lista exacta** (`extractProcessableFields`,
`src/services/bulkUploadService.ts`, forms-dynamo `main`): `signature`, `location`, `georeference`,
`file_single`, `file_multiple`, `image_single`, `image_multiple`, `info_text`, `link_required`, `user`, `role`,
`calculation`, `conditional`, `auto_id`. **Además se excluye TODO componente con `hidden: true` y todo
componente de un grupo `hidden`** — no solo los tipos de la lista. `biometric` y `qr` **no** están
excluidos por código (aparecen como columna del template), lo que no los vuelve utilizables en la práctica:
`biometric` necesita cámara y el modo `read` de `qr` necesita escanear (§3.13); `barcode` tampoco está
excluido por código y le pasa lo mismo. `georeference` (§3.13.2) sí está excluido, y una lectura nueva nunca
entra por carga masiva: el servidor la rechaza con `P0012`.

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
directo** — ver R5: un `conditional` sí puede leer un `info_text` oculto (R5, caso 4),
pero un `conditionalDisplay` apuntado directo al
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

### R5 — Cuándo resuelve (y cuándo persiste) su `dynamicContent` un `info_text` OCULTO — [accionable]

Un `info_text` **oculto** (`hidden: true` o `hiddenOnMobile` en viewport móvil) NO
resuelve su `dynamicContent` por default: no se le pide nada al shared_resource y su
valor no existe para nadie. Resuelve **solo** en estos 6 casos (verificados en código,
`FormRenderer.tsx`, `loadDynamicContent`):

1. Es el **`pk_field_id`** del form.
2. Es **columna de un `shared_resource`** cuyo `source_form_id` es este form
   (`column_mapping`). **No aplica en forms públicos**: `master_data` no es legible por
   el rol anónimo, así que el fetch se saltea de entrada y cae, fail-closed, al
   comportamiento de siempre (no resuelve).
3. Es referenciado como `dataSource` (`sourceType: 'form_component'`) por OTRO
   `info_text` que sí está **visible** (#996).
4. Es referenciado como **`conditional.branches[].condition.fieldId`** de un componente
   `type: "conditional"` (#2927).
5. Es **operando `field` de un `calculation`**.
6. Es el **`value` o el `defaultValue` de tipo `field`** de un `conditional` (#5892).

**Persistencia.** En los casos 1, 2, 4, 5 y 6 el `info_text` oculto, además de resolver,
**se persiste** en `response_data` (el gate se llama `mustPersistHidden` y se calcula del
schema: `isPkComponent || isSharedResourceColumn || isDerivedValueSource`). El caso 3
resuelve pero NO persiste. Los casos 4, 5 y 6 no dependen de ningún fetch, así que corren
también en forms públicos; el caso 2 no.

Una vez resuelto, el valor se espeja a `formData` (#2863), así que también lo ven los
`conditionalDisplay` y las `blockingRules`.

**Lo que sigue sin funcionar — el caso que hay que evitar al diseñar:** un
`info_text` oculto referenciado ÚNICAMENTE desde `conditionalDisplay.controlledBy`
(o desde la condición de una `blockingRule`) **no entra en ninguno de los 6 casos** →
nunca resuelve ni persiste → el consumidor lee `undefined` para siempre. El síntoma es
traicionero: con `not-equals "Sin datos"`, `undefined` da verdadero, así que el campo
queda SIEMPRE visible y el primer caso de prueba "pasa" sin probar nada.

**Patrón correcto:** interponer un `type: "conditional"` (caso 4) que lea el `info_text`
oculto, y condicionar la UI contra ESE `conditional` — nunca contra el `info_text`
oculto directo. Es exactamente el patrón de R2/R8.

> `[no verificado en vivo]` En un form PÚBLICO, el lookup de opciones de un `select` (y todo
> `dynamicContent`) contra un `shared_resource` puede fallar: el rol anónimo no lee
> `master_data` (caso 2). Probalo antes de prometerlo.
>
> `[no verificado en vivo]` La lista de 6 casos y la persistencia salen de leer el
> renderer, no de una prueba en QA. Antes de apoyar un diseño en los casos 5 y 6 (o en la
> persistencia en un form público), armá el caso mínimo, envialo desde la UI y leé con
> `forms_list_form_responses` que el `info_text` oculto quedó en `response_data`.

> Y cuidado con la asimetría: para `blockingRules` el evaluador además exige que el
> controlador esté **visible ahora mismo** (`isComponentDisplayed`), con la excepción
> explícita de `calculation`, `conditional` y `age` (auto-calculados: su `hidden` se
> ignora). O sea: un `info_text` oculto **nunca** puede disparar una blocking rule, un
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
`info_text` oculto solo resuelve si algo de la lista de 6 casos lo referencia,
y `conditionalDisplay.controlledBy` **no** es uno de ellos. El `conditional`
intermedio es lo que hace que el raw resuelva (R5, caso 4) — no es una capa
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

> El `raw` oculto resuelve porque el `conditional` lo referencia (R5, caso 4);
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
| 4 | **Baja + reactivación** | Dos forms nuevos con `forms_set_form_mode(form_id, "deactivation" \| "activation", { targetFormId: <principal>, pkFieldId: <selector propio>, displayFields: [...] })`. El de reactivación muestra una lista nativa que ignora su schema — ver §4.3.1: `displayFields` hace que esa lista sea legible |

Reglas derivadas:

- **`pkFieldId` es un campo DEL FORM DE BAJA/ALTA** (no del destino): su valor se busca contra la PK
  (`pk_field_id`) del principal. En `deactivation` es obligatorio: sin él, el envío se rechaza con
  "Configuración de baja incompleta". En `activation` la lista de la UI no lo exige, pero configuralo igual
  (lo usa el alta unitaria y la auditoría). Un form de modo con `pkFieldId: null` "se ve bien" en la UI y
  recién falla al enviar: auditá por VALOR, no por presencia de la clave. Desde 1.53 el servidor lo valida al
  guardar cuando el form está en `status:"active"` (§4.3), pero en borrador se puede dejar incompleto: auditalo
  antes de activar.
- Ese campo tiene que capturar **el mismo dato** que la PK del principal (mismo formato): si no, el valor
  enviado nunca matchea la fila destino y la baja/reactivación quedan silenciosamente inertes.
- Un maestro sin el kit se degrada solo: sin PK cada envío es una fila nueva
  (duplica en vez de corregirse); sin prefill el usuario no ve los datos
  existentes al tipear la clave; sin baja, lo retirado sigue ofreciéndose en todos
  los forms consumidores.
- **Con PK configurada, un alta con una clave que ya existe activa NO duplica:
  reemplaza la fila vieja** (la da de baja), **haya o no prefill**, por cualquier
  camino (UI, MCP, M2M, offline, carga masiva); y **rechaza** (`Rechazado`) las
  tareas `Pendiente`/`En Progreso` que colgaban de la versión vieja. Un valor de PK
  vacío no versiona. `pk_prefill_enabled` solo decide si el formulario precarga los
  datos existentes al tipear la clave. La política de conflicto se elige con
  `pk_conflict_mode` (§4.3).
- **Los catálogos chicos NO son excepción.** Son maestros; llevan el kit igual.
- **`pk_prefill_enabled` y `offline_enabled` no combinan** — el sistema offline
  solo soporta el modo de llenado normal. Si el pedido arma un maestro con prefill
  (siguiendo este R10 al pie de la letra) Y además pide que ese mismo form
  principal funcione offline, avisá el conflicto explícitamente. Ver §4.11.
- `form_mode` acepta un tercer valor, `"activation"` (dar de alta/reactivar un
  registro en otro form), simétrico a `"deactivation"` — mismo `form_mode_config`
  shape `{ targetFormId, pkFieldId, displayFields? }` (§4.3.1; la baja suma `reasonFieldId?`, §4.3.2). Para volver a `"standard"` mandá
  `form_mode_config: null` explícito (es lo que hace la UI al cambiar de modo);
  para quitar la PK, `pk_field_id: null`.
- **`forms_set_form_pk` valida contra el schema real:** un `pk_field_id` que no sea
  un componente del form se rechaza ahí mismo (devuelve `updated:false` listando los
  componentes disponibles). Es la causa silenciosa #1 de "el prefill no hace nada",
  y por eso conviene setear la PK DESPUÉS de haber guardado el schema, no antes. Tampoco acepta como PK un
  `calculation`, `image_*`, `file_*`, `signature` o `location`, ni un campo con `clearWhenHidden`/
  `systemManaged` (`updated:false` con nota; el servidor lo rechaza con `22023`). Al revés no hay red: si un
  `forms_update_form` borra el componente que es la PK, el servidor no avisa y el `pk_field_id` queda
  huérfano (el guard es solo del builder de la UI) — revisá la PK después de cada reemplazo de schema.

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

**No existe una columna `id` utilizable.** Las columnas disponibles son SOLO los values de
`column_mapping`: la tabla espejo tiene un `id` uuid interno, pero el servicio lo rechaza
("Campo 'id' no disponible en el recurso") y además cambiaría en cada repoblado o reenvío
por PK. Para el `valueField` usá la columna de negocio estable, normalmente la del
`pk_field_id` del maestro (p. ej. `"codigo"`).

En `column_mapping` ignorá la clave `_truncated_info`: indica que algún nombre de columna
se truncó por longitud. Un label muy largo produce una columna truncada: preferí labels
cortos en los maestros.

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
pasa a `exists:false`). Y como un alta con una PK ya activa hace baja de la respuesta vieja +
inserción de la nueva (con o sin prefill, R10), **reenviar con la misma PK sí actualiza el maestro** — es la vía
por MCP para corregir filas existentes sin repoblar desde la UI.

**Regla:** todo backfill sobre filas ya cargadas se cierra **repoblando el
maestro** (con `forms_update_shared_resource` o desde la UI, y solo si el cambio
dispara un delta real de columnas o filtro — ver el gap en §0) y se verifica contra la tabla
del maestro, no contra `form_responses`.

⚠️ Repoblar recrea las columnas con los labels ACTUALES — o sea que dispara R12.
Orden seguro: backfill → repoblar → reconciliar referencias → verificar contra el
maestro.

### R14 — Qué persiste estando oculto, y cómo modelar un campo interno que es columna de maestro o clave compuesta — [accionable]

El `response_data` no guarda los `info_text` ocultos (son texto decorativo), salvo los
que entran en los casos de persistencia de R5 (PK, columna de maestro, o fuente de un
derivado: controlador/valor/default de un `conditional` u operando de un `calculation`).
Un `info_text` oculto que NO está en esa lista y se mapea como columna de un maestro deja
la columna vacía para siempre, sin ningún error: el lookup que filtre por ella devuelve 0
filas.

Tipos que persisten estando `hidden: true` **siempre**: **`conditional`, `calculation` y `age`**
(el renderer los marca como auto-calculados y les ignora el `hidden`,
`conditionalDisplayUtils.ts`, `isAutoComputed`). Distinto es `conditionalDisplay`: si el propio
`conditional` o `calculation` tiene uno que no se cumple, el servidor **borra su clave** (§3.9, c). No le
pongas `conditionalDisplay` a un derivado que alimenta un maestro.

**Regla por defecto:** un campo interno que alimenta una columna de maestro se modela
como `conditional` (o `calculation` si es numérico), no como `info_text` oculto.

**Clave compuesta oculta (`"{a}-{b}"`).** Un `conditional` solo devuelve un valor estático
o el de UN campo — no concatena; el único armador de concatenaciones es `info_text` +
`dynamicContent`. Pero como un `info_text` oculto leído por un `conditional` resuelve y
persiste (R5, caso 6), la clave compuesta oculta SÍ se puede armar: un `info_text` oculto
con `template: "{{a}}-{{b}}"` y un `conditional` con
`defaultValue: { "type": "field", "fieldId": "<info_text>" }`. Persisten los dos.
`[no verificado en vivo]`: está deducido del código; probalo en QA (envío desde la UI y
lectura con `forms_list_form_responses`, también en un form público si aplica) antes de
darlo por bueno. Y si la clave compuesta es la PK, rige R11 (campos `required`).

**La vía "columna de maestro" (caso 2 de R5) es frágil — no la elijas a propósito.** Dos
condiciones la anulan y las dos son silenciosas: (a) **en un form público nunca se
activa** — `shared_resources.master_data` no es legible por el rol anónimo, así que el
fetch ni se intenta; (b) ante cualquier error (red, RLS) es **fail-closed**: vuelve al
comportamiento viejo (no persiste). Además el wizard de carga masiva también excluye los
componentes `hidden` (§1.2), así que "se llena por bulk" no es una salida.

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

**Los 29 tipos en producción, lista cerrada** (`src/types/formComponentTypes.ts`,
`FORM_COMPONENT_TYPES` de forms-dynamo `main` — es la fuente única, con un guard de consistencia en CI que
valida los 4 sitios que la consumen):

```
text  textarea  number  currency  date  time  email  phone
select  radio  checkbox
image_single  image_multiple  file_single  file_multiple
signature  location  biometric  qr  barcode  georeference
info_text  calculation  conditional  link_required  auto_id  user  role  age
```

Cualquier `type` fuera de esa lista no existe en producción — no lo inventes.

`barcode` y `georeference` (§3.13.1, §3.13.2) son de la fase 1.2 y **llegaron a PROD el 2026-10-19** (release
#1892 de forms-dynamo; `FORM_COMPONENT_TYPES` de `main` `a83f51e5` los lista, así que el catálogo pasó de 27 a 29
tipos). Antes de ese release el servidor no validaba el `type` y un `barcode` se guardaba sin error. Hoy el
servidor valida la configuración de los dos al guardar (`22023`); lo que sigue mostrando «Tipo de componente no
soportado» es una app o PWA **vieja**, sin actualizar (§3.13.1, §3.13.2).

Todo componente comparte: `id, type, label, required, hidden?, hiddenOnMobile?,
groupId?, conditionalDisplay?, placeholder?, helpText?`.

Propiedades adicionales reales (fuente: `FormComponent` en `FormBuilder.tsx`), cada una
explicada en el tipo que corresponde:
- `clearWhenHidden` (§3.9.1) y `systemManaged` (§3.9.2): validados en servidor.
- `minValue` (solo `number`) y `maxLength` (`text`, `textarea`, `number`): validados en
  servidor (§3.1, §3.8).
- `selectionType: 'single' | 'multiple'`: el builder lo fija en `'multiple'` para
  `checkbox`; en `select` habilita la selección múltiple.
- `includeText`: aplica a `image_*` y también a `file_*`.
- `currencyConfig.code` ∈ `'COP' | 'USD'` (§3.8).
- `dataSource.filters` y `dynamicContent.dataSources[].filters` / `.staticFilter`:
  filtros compuestos (§4.1).
- `content` en `link_required`: texto del componente además de `linkRequiredConfig`.
- `required` se fuerza a `false` en `auto_id` y `age` (los genera el servidor).

**`hiddenOnMobile`** es un modificador poco conocido y muy útil: se comporta
EXACTAMENTE como `hidden` pero solo cuando el viewport es < 768px — no se renderiza,
se excluye de validación y no controla condicionales. Aplica también a `FormGroup`.
Ojo al combinarlo con una PK: un campo que alimenta el `pk_field_id` y está
`hiddenOnMobile` sí sigue persistiendo (misma excepción que `hidden`), justamente
para que el mismo form no dé una PK distinta en móvil.

### 3.1 Texto libre

**`text`** — Texto Normal. `maxLength` 300 por default del builder al agregar el
componente (`FormBuilder.tsx:472-480`, `FormComponentEditor.tsx:100-104`) — editable, no es un tope de plataforma.
Input de una línea.
```json
{ "id": "comp-nombre-completo", "type": "text", "label": "Nombre completo", "required": true, "maxLength": 300, "placeholder": "Ej: Juana Pérez" }
```

`text` acepta además `textConfig` — patrón (aviso visual en el navegador; el rechazo del servidor depende de un kill-switch, ver abajo) y máscara de referencia:
```json
{ "id": "comp-placa", "type": "text", "label": "Placa del vehículo", "required": true,
  "textConfig": { "presetId": "custom", "pattern": "^[A-Z]{3}[0-9]{3}$", "inputMask": "LLLNNN",
                  "validationMessage": "Formato esperado: 3 letras + 3 números", "examples": ["ABC123"] } }
```
`inputMask` usa `L` = letra y `N` = número, pero **solo se muestra como placeholder**: no
enmascara ni restringe lo que se tipea. `presetId` apunta a un preset del builder (o
`"custom"`).

**Cómo se evalúa `pattern`:** `new RegExp(pattern).test(valor)` en el navegador
(`FormRenderer.tsx:3285-3321`) y `~` en SQL, sin flags y **sin anclar** en los dos — `"[A-Z]{3}"` acepta
`"xxABCxx"`; si querés match del valor completo, escribí `^…$` vos. En el navegador es un aviso visual
(texto rojo bajo el campo) que no bloquea el envío. `forms_create_form`/`forms_update_form` rechazan un
`pattern` que no compila (`TEXT_PATTERN_INVALID`). En el servidor existe el rechazo `P0015
FIELD_PATTERN_VIOLATED` (envío online, MCP y carga masiva), pero detrás del kill-switch
`pattern_enforcement`, que **nace apagado**; su estado en PROD no está verificado. Con el kill-switch
encendido, un patrón con `\b`, `\B` o `\k` no se aplica en SQL (fail-open). Si la regla tiene que impedir el
envío hoy, sumá una `blockingRule` (§4.10, solo cliente).

**`textarea`** — Texto Grande. `maxLength` 1000 por default del builder
(`FormBuilder.tsx:477-480`) — editable, no es un tope de plataforma. Multilínea.
```json
{ "id": "comp-observaciones", "type": "textarea", "label": "Observaciones", "required": false, "maxLength": 1000 }
```

**`maxLength` lo valida el SERVIDOR** (error `P0005 FIELD_MAX_LENGTH_EXCEEDED`, también por
MCP) en `text`/`textarea` (caracteres) y en `number` (**dígitos**; default del builder: 10).
En `phone` solo trunca en el navegador (si el schema trae `maxLength`) y en `email` no
aplica. `minValue` (solo `number`) también se valida en el servidor (`P0008`); **no existe
`maxValue`**. Otras validaciones de valor del servidor (tipo numérico de `number`, valor fuera de las
`options` estáticas) están detrás de kill-switches apagados: §0, "Envío por MCP/API".

### 3.2 Selección

**Autoselección (renderer, #15226, #15279) [verificado en `FormRenderer.tsx` y `autoSelectVisibility.ts`, `forms-dynamo` `main`].**
Si un campo con opciones queda con **exactamente 1 opción disponible**, el formulario la pre-selecciona solo.
Aplica a `select`/`radio` (opciones estáticas o `dataSource`, incluso de recurso compartido y con filtros dinámicos
que reducen a 1) y a cualquier otro tipo con `dataSource` propio o heredado; vale también para un campo oculto por
`hidden` estático (select oculto que se llena por QR). **No** aplica a: un `checkbox` (nunca se autoselecciona, aunque
tenga 1 opción: no marcar es información), un campo o fila de repetidor oculto por `conditionalDisplay` propio o del
grupo, ni a `role`/`user` (prefiltros). Es del renderer: un envío por MCP no autoselecciona nada, manda el valor.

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
    "valueField": "codigo", "labelField": "nombre",
    "optionsOrder": "label_asc",
    "dynamicFilter": { "dependsOn": "comp-departamento", "field": "departamento_id", "filterMode": "exact" }
  }
}
```

`valueField` y `labelField` tienen que ser **values de `column_mapping`** (nombres físicos
de columna derivados del label, R12): no existe una columna `id` utilizable (R12). El
ejemplo usa `"codigo"` como el value estable de negocio (normalmente la columna del
`pk_field_id` del maestro).

**Qué tipos aceptan `dataSource`** (más de los que sugiere el toolbar): `select`,
`radio`, `checkbox`, `number`, `email`, `currency`, `date`, `time`, `phone`, y además
`user` y `role` (con otra semántica, ver abajo). En los primeros, un `dataSource`
reemplaza el input libre por un selector contra el maestro: es la **fuente de opciones**.

**En `user` y `role`, `dataSource` es un PREFILTRO**, no la fuente de opciones: restringe
qué usuarios o roles del proyecto se ofrecen según un shared_resource (`valueField` = la
columna que contiene el uuid). El campo sigue guardando el uuid del usuario o del rol,
nunca un valor del maestro.

`selectionType` en `checkbox` es siempre `"multiple"` (el builder lo fija); en `select`
es opcional.

`dataSource.optionsOrder` (`'source'` default = orden del recurso, `'label_asc'`,
`'label_desc'`) fija el orden de las opciones al renderizar — un maestro sin orden
propio se ve aleatorio para el usuario si no lo declarás.

`dataSource.dynamicFilter` tiene DOS modificadores independientes, no uno:
`filterMode` (`'exact'` default | `'array-contains'`, ver R16) y `matchMode`
(`'exact'` default | `'nit'`, match tolerante a NIT con o sin dígito de verificación).

### 3.3 Adjuntos e imágenes (Storage)

**`image_single` / `image_multiple`** — suben a Storage. `maxImages` (solo
multiple), `cameraOnly` (salta el diálogo galería/cámara y fuerza cámara trasera),
`includeText` (agrega descripción por imagen; también aplica a `file_*`). Defaults del
builder al agregar el componente: `maxImages` 1 en `image_single` y 5 en `image_multiple`.

`maxImages` de `image_multiple` acepta de **1 a 50** (desde 2026-11-03, forms #14806; antes el tope era 10);
`image_single` sigue fijo en 1. La cola offline web guarda hasta 100 MB por usuario (unas 96 fotos de ~1 MB:
menos de dos envíos de 50). El PDF genérico muestra las 50 fotos como cajas de enlace sin paginar (#14817
abierto) y el tope también en el servidor sigue abierto (#14815).
⚠️ **Restricción vigente: NO configures `maxImages` > 10 en el form de un cliente** hasta que el build nativo
nuevo (Play `versionCode` 401, hoy en borrador) se pruebe en un Android de gama baja con señal débil: el build
400 trae la cola de 20 MB y sin tope de concurrencia (decisión C4 de STAFF, 2026-11-03). Lo de 11 a 50 es
capacidad de la plataforma, no permiso para usarla todavía.
```json
{ "id": "comp-foto-evidencia", "type": "image_single", "label": "Foto de evidencia", "required": true, "cameraOnly": true, "includeText": false }
```

**`file_single` / `file_multiple`** — suben a Storage. `maxFiles` (default del builder: 1 en
`file_single`, 5 en `file_multiple`), `acceptedFileTypes`.
```json
{ "id": "comp-soportes", "type": "file_multiple", "label": "Documentos de soporte", "required": false,
  "maxFiles": 5, "acceptedFileTypes": [".pdf", ".jpg", ".png"] }
```

**`acceptedFileTypes` es una lista de EXTENSIONES con punto**, en minúscula (`[".pdf",
".jpg", ".png"]`), **no de MIME types**. El validador del cliente arma `'.' + extensión`
del nombre del archivo y exige que esté en la lista: con MIME types ahí, **todo archivo se
rechaza** ("Tipo de archivo no permitido"). Default del builder: `[".pdf", ".docx",
".jpg", ".png"]`. La allowlist de MIME de los containers (§4.6) es un límite aparte, del
lado del upload.

**Gotcha de UX:** `cameraOnly` solo respeta la cámara trasera en browsers mobile;
en desktop igual abre el selector de archivos estándar — es comportamiento normal
de la plataforma web, no un bug. Ninguno de los cuatro tipos es soportado en carga
masiva.

### 3.4 Captura especial (no viven en `response_data`)

**`signature`** — dibujada en la UI se guarda en `form_attachments`
(`attachment_type='signature'`), no en `response_data`. Vía MCP se diligencia con
`forms_begin_attachment_upload` + `forms_finish_attachment_upload` usando
`purpose: 'signature'`, que además escribe la URL en
`response_data[original_field_id]` — indistinguible de una firma dibujada. (Con
`purpose: 'attachment'` el finish también escribe en `response_data`, ver §4.6.)
```json
{ "id": "comp-firma-responsable", "type": "signature", "label": "Firma del responsable", "required": true }
```

**`location`** — se guarda en `form_locations`, no en `response_data`.
```json
{ "id": "comp-ubicacion-visita", "type": "location", "label": "Ubicación de la visita", "required": false }
```

`biometric` (§3.12) y `qr` (§3.13) comparten con estos el patrón de
"maestro vía shared_resource", pero **sus valores SÍ viven en `response_data`** — `biometric` como objeto,
`qr` como string plano + claves hermanas — por eso no están en este grupo. (`barcode` y `georeference`,
de la fase 1.2, siguen la misma lógica: §3.13.1, §3.13.2.) `biometric` además
escribe una traza aparte en `biometric_audit` (que, según el DDL, **sí** se borra en cascada al borrar el
form: §0).

### 3.5 Texto informativo y gate de interacción

**Variable `{{<placeholder>|fecha}}` en `dynamicContent.template` (#15489) [verificado en los vectores de
`shared/derivedFields/__fixtures__/info-text-dynamic-content-vectors.json`].** Con el sufijo `|fecha`, un placeholder
que viene de un campo `date` se muestra con el `dateFormat` de ese campo (`DD/MM/YYYY` o `MM/DD/YYYY`); si el campo no
trae `dateFormat` sale tal cual (identidad), y con valor ausente sale «Sin datos». Sin el sufijo el placeholder sale
como siempre. Es el sufijo de los `info_text` dinámicos; el de las notificaciones es `|fecha_larga` (§4.4).

**`info_text`** — no recibe input. `content` estático o `dynamicContent` (ver
§4.1 para el shape completo de `dynamicContent.dataSources[]`). Elegible como
`pk_field_id` (su valor se limpia de markdown de imágenes/links al usarse como
PK). Aplican R1, R5, R8 y R14 (arriba). Config propia además de `content`:
`showTitle` (mostrar el `label` al renderizar),
`dynamicContent.emptyPlaceholderBehavior` (`'sin_datos'` default | `'empty'`, por
componente) y `dynamicContent.dataSources[].isImage` (si el valor resuelto es una
URL de imagen, la auto-envuelve en `![alt](url)` antes de sustituir el placeholder,
sin que el autor escriba el markdown).

**Marcado de `content` y de `dynamicContent.template`:**
- `**negrita**`
- `[texto]{small|large|xlarge}` (tamaño)
- `[[texto|url]]` (link en pestaña nueva)
- `![alt](url){tokens}`, con tokens de tamaño `small|medium|large|full|Npx`, posición
  `left|center|right` y `float-left|float-right`
- `{left|center|right|justify}` al inicio de una línea (alineación)

Al usarse como PK o valor plano se le quita el marcado (`extractInfoTextPkValue`). El PDF
de layout custom **no** renderiza `info_text`.

**Formato moneda y orden de las operaciones.** `{{placeholder|cop}}` en el `template` pinta `$ 337.500`
(miles con punto, sin decimales; un valor que no es un número plano se deja tal cual, p. ej. `Sin datos`);
en `list`/`first`/`last` también vale por campo en `fields` (`"valor|cop"`). Un sufijo desconocido
(`|usd`) no se interpreta y ese campo se descarta. **Orden determinístico:** `first` toma la fila de menor
`id`; `list` ordena por el primer campo y luego por `id`; `max`/`min` evalúan hasta 1000 filas filtradas
(con más, el motor del servidor devuelve error en vez de agregar sobre un recorte).

**Persistencia:** un `info_text` **visible** se guarda en `response_data` con su texto
(estático o ya resuelto): cuenta para el tamaño de la respuesta y aparece en las
exportaciones. Un `info_text` oculto solo se guarda en los casos de R5.

**Filtros dentro de un `info_text`:** `dynamicContent.dataSources[]` acepta `staticFilter`
y `filters` (compuestos, §4.1). Su `dynamicFilter` es solo `{ dependsOn, field }` (igualdad
exacta, sin `filterMode`/`matchMode`): para `array_contains` o NIT dentro de un
`info_text` usá `filters`.

Dos whitelists más angostas que las de un `dataSource` normal (§4.1), propias
de `dynamicContent.dataSources[]`:
- **`dynamicFilter.dependsOn` de UN `info_text`** solo acepta como controlador
  `select | radio | checkbox | user | text | date | number | qr` — más angosta que
  el `dynamicFilter.dependsOn` de un `dataSource` normal (sin restricción de
  tipo). Un controlador fuera de esta lista no valida del lado del MCP; solo
  falla silenciosamente en runtime. Cuando el controlador es un `qr` en modo
  `read` (el `barcode` se comporta igual), el motor **no** usa el string escaneado: redirige a la clave hermana
  `<fieldId>__match_id` (el `idField` heredado del maestro). Es lo que querés —
  pero explica por qué un filtro "por el QR" parece leer otra cosa.
- **`sourceType: 'form_component'`** (leer el valor de OTRO componente del
  mismo form como fuente) solo acepta como fuente
  `select | radio | checkbox | user | text | textarea | number | currency |
  email | phone | date | time | calculation | conditional | info_text` —
  excluye `image_*`, `file_*`, `signature`, `location`, `biometric`,
  `auto_id`, `link_required`, **y también `role`, `qr` y `age`** (y `barcode`) — que sí son
  válidos en otros contextos (`role` como controlador de `conditionalDisplay`,
  `qr` como `dynamicFilter.dependsOn`, los dos acá arriba; `age` como
  controlador, §3.9): no extrapoles de una whitelist a otra. Se excluye además
  el componente mismo, para evitar autorreferencia circular.

**`link_required`** — "Hipervínculo de Acción": gate por clic. Si `required:
true`, los componentes posteriores (en raíz o dentro del mismo grupo) quedan
ocultos hasta que el usuario hace clic en el enlace. `linkRequiredConfig: { url:
string; linkText: string }`; además acepta `content` (texto del componente).
```json
{ "id": "comp-terminos-servicio", "type": "link_required", "label": "Términos del servicio", "required": true,
  "linkRequiredConfig": { "url": "https://ejemplo.com/terminos", "linkText": "Leer términos y condiciones" } }
```
Es el **único tipo que bloquea offline** por completo (§4.11): un solo
`link_required` en el schema impide marcar el form como `offline_enabled`. Tampoco
se soporta en carga masiva (y el modo prueba, `test_mode_enabled`, también apaga su
gate), ni es controlador elegible de blocking rules ni de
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
que vale para todo camino por RPC (MCP incluido); el builder de la UI guarda con un UPDATE directo
que solo avisa mientras el kill-switch `derived_components_enforcement` esté apagado. Antes de ese guard se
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

**`number`** — tres modos, no dos (`numberConfig.mode`: `'manual' | 'count'`;
`numberConfig.displayFormat`: `'plain' | 'percentage'`). Además `maxLength` (dígitos,
default 10) y `minValue`, ambos validados en servidor (§3.1):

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

**`currency`** — con `currencyConfig` (`code` solo `'COP' | 'USD'`).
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
`operation`: `add | subtract | multiply | divide | datediff | timediff`, más `timediff_previous` (abajo).
`operands[].type`: `static` (con `value`) o `field` (con `fieldId`). Para
`datediff` cada `value` estático es una fecha ISO `YYYY-MM-DD`; para `timediff`,
`HH:MM` 24h. `diffUnit` (`days | hours | minutes`, default `days`/`hours` según
operación) fija la unidad del resultado de `datediff`/`timediff`.
**Signo:** `datediff(a, b) = b − a` [verificado en PROD 2026-09-17]: con
`a = fecha límite` y `b = fecha de cierre`, un cierre 1 día tarde da `1`. En
`datediff`/`timediff`, si un operando está vacío el resultado queda `""` (no `0`); solo
aceptan `YYYY-MM-DD` y `HH:MM` (sin segundos).
**`timediff_previous` (#17297, forms-mcp ≥1.53.63): tiempo desde la respuesta anterior.**
`calculation: { operation: "timediff_previous", operands: [ {type:"field", fieldId:<hora FIN, se lee de la respuesta
ANTERIOR>}, {type:"field", fieldId:<hora INICIO de ESTA respuesta>} ], previous: { dateFieldId:<campo date>,
partitionBy: [{fieldId} | {source:"submitter"}] (1 a 3 claves de «misma persona») }, diffUnit: "minutes" (default) |
"hours", decimalPlaces? }`. Los dos operandos son campos `time` y la fecha un campo `date`, todo fuera de
repetidores, y ningún otro derivado puede usarlo como entrada. Lo calcula **solo el servidor** al guardar: inicio de
esta − fin de la respuesta activa anterior del mismo form con la misma fecha y claves (la de mayor fin ≤ inicio), y
`""` si no hay (primera del día, clave vacía o solapamiento). Se recalcula en las posteriores si llega una desordenada,
se edita una hora fin o se desactiva/borra una anterior; agregarlo a un form con respuestas no rellena las ya
guardadas. Fuente: descripción de `forms_create_form` en `forms-dynamo` `main`.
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

**Vacíos, división y agregación (aritmética):**
- En `add`/`subtract`/`multiply`/`divide`, un operando vacío o no numérico vale **0**
  (`currency` se parsea con sus separadores). Un operando oculto por `conditionalDisplay`
  también vale 0.
- Dividir por 0 deja el resultado parcial como estaba (no da error ni infinito).
- **Agregación sobre repetidores:** un `calculation` FUERA de un repetidor cuyo operando
  vive DENTRO de uno **suma todas las instancias** — así se arma un "total" de ítems.
  Dentro del mismo repetidor se calcula por instancia (array). En la agregación, un `info_text` estático
  ausente usa su `content` en cada instancia.
- Validación al guardar el schema (servidor): se rechaza un `calculation` sin `operands`,
  con un `fieldId` inexistente o con la config bajo `calcConfig` u otra clave parecida
  (la clave es literal `calculation`).
- Si lo envía un agente por MCP, el valor del `calculation` se ignora y se recalcula; no
  hace falta (ni sirve) mandarlo (§0, "Envío por MCP/API").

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
  de UN campo — no concatena. Para una clave compuesta (`"{a}-{b}"`) el
  `conditional` solo no alcanza: se arma con un `info_text` oculto + `conditional`
  con `defaultValue` `type: "field"` (R14).

⚠️ **Hay CINCO vocabularios de operadores y no son intercambiables** — guion
(`not-equals`) vs guion bajo (`not_equals`) vs abreviado (`neq`). Es la confusión más
cara del schema. Usá el de la tabla según DÓNDE vaya la condición:

| Dónde | Operadores válidos (grafía exacta) |
|---|---|
| 1. `conditionalDisplay` (campo o grupo), `blockingRules[].conditions[]` (campo `showWhen`) y `when` de una cascada | `equals · not-equals · contains · not-contains · not-empty · is-empty · greater-than · less-than · all-selected · not-all-selected` |
| 2. `conditional.branches[].condition.operator` | `equals · not-equals · contains · not-empty · greater-than · less-than · gte · lte · in` |
| 3. Task template `filters[].operator` y condiciones de notificación custom (esta última, por MCP con `forms_create_custom_notification`/`forms_update_custom_notification`, §4.4) — **guion bajo** | `equals · not_equals · contains · not_contains · greater_than · less_than · greater_than_or_equal · less_than_or_equal · is_empty · is_not_empty` |
| 4. `dataSource.filters[]` y `dynamicContent.dataSources[].filters[]` (§4.1) | `eq · neq · array_contains · is_empty · is_not_empty` |
| 5. `forms_create_shared_resource.conditional_filter.operator` (§4.1) | `equals · not-equals · contains · not-contains` (`contains` = ILIKE) |

Las reglas programadas (`source_filter`) y el `target_filter` de las cascadas usan el
vocabulario con guiones de la fila 1 (más `related`: `lt`/`gte`/`not_exists`; ver la
descripción de la tool, §4.12-§4.13).

Qué pasa con un operador del juego equivocado depende de dónde: los zod de las tools de
task template rechazan uno con guion en vez de guion bajo; `conditional_filter` de un
shared_resource, en cambio, **cae a `equals` en silencio**; en `conditionalDisplay` falla en
silencio en runtime. En `conditional`, `forms_create_form`/`forms_update_form` **guardan igual** pero
devuelven `conditional_config_warnings: [{ component_id, rule, message }]` (la clave solo aparece si hay
avisos) para operador desconocido, `fieldId` inexistente, rama sin `condition`, `compareValue` que no es
string, `value`/`defaultValue` mal formado, `outputType` inválido, `staticValue` no numérico con
`outputType:"number"` y `decimalPlaces` que no sea entero de 0 a 20 (este último rompe **todo** envío del
form). **Leé siempre esa clave en la respuesta y corregí antes de seguir.** Con el kill-switch
`conditional_components_enforcement` encendido (nace apagado), el servidor rechaza con `22023`.

`gte`/`lte`/`in` existen SOLO en `conditional`; `not-contains`, `is-empty`,
`all-selected` y `not-all-selected` existen SOLO en `conditionalDisplay`/`blockingRules`.
Los cuatro sin `value` (`is-empty`, `not-empty`, `all-selected`, `not-all-selected`) se
resuelven solos — `all-selected` lee las `options` vivas del controlador. Para bloquear
"salvo que estén TODAS marcadas" el operador correcto es `not-all-selected`, no la
negación manual de `all-selected`.

**Semántica fina (casos borde que cambian resultados):**
- `equals` distingue mayúsculas; `contains` (subcadena) e `in` no.
- Sobre un array (checkbox/multi-select), en `conditionalDisplay`: `equals` = "la
  selección incluye exactamente ese value" y `not-equals` = "no lo incluye";
  `contains` = "algún value contiene ese texto" (subcadena, da falsos positivos). Para el
  `selected(${x},'v')` de ODK usá `equals`, no `contains`.
- Con un controlador vacío, en `conditionalDisplay`: `equals`, `contains`, `greater-than`
  y `less-than` dan `false`; `not-equals` y `not-contains` dan `true`.
- En `conditional`, `not-equals` sobre un array vacío da `false` (en `conditionalDisplay`
  da `true`); `not-empty` sobre un array exige algún elemento no vacío.
- "Vacío" (`is-empty`/`not-empty` y el vacío de los derivados) recorta todo el whitespace
  de JS (tab, salto de línea), no solo espacios: un valor `"\n"` cuenta como vacío.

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
`location`, `image_*`, `file_*`, `link_required`, `biometric` — y tampoco están `qr` ni
`auto_id` (ni `barcode`). Son presence-only o generados, y no sirven como disparadores de lógica
cross-field.

**Comparaciones de orden — NO son iguales en los dos motores:**
- En `conditionalDisplay` y `blockingRules`, `greater-than`/`less-than` detectan fecha ISO
  (`YYYY-MM-DD`) y hora 24h (`HH:MM[:SS]`) y las comparan como string (orden
  lexicográfico = orden cronológico); cualquier otra cosa va por `parseFloat`. Por eso
  comparar una fecha con formato `DD/MM/YYYY` no ordena: el `dateFormat` es
  presentación, la comparación quiere el canónico.
- **Negativos y exponentes (desde 2026-11-03, forms #14794):** las comparaciones `greater-than`/`less-than` del
  servidor (`when` de cascadas, `target_filter`, `source_filter` de M1, `blockingRules` evaluadas en el
  servidor) ahora coinciden con el `parseFloat` del cliente: `forms_parse_float_prefix` conserva el signo y el
  exponente. Antes de esa fecha `'-3'` se evaluaba como 3 en el servidor. Los workarounds por texto
  (`contains "-"`) siguen funcionando pero ya no hacen falta: comparás el número directo.
- En `conditional.branches`, `greater-than`/`less-than`/`gte`/`lte` comparan **SOLO
  números** (`Number()`): una fecha u hora nunca matchea (`Number("2026-01-01")` es
  `NaN`), la rama se saltea y se cae al `defaultValue`. Para ramificar por fecha,
  calculá antes un `calculation` `datediff` y comparás su resultado numérico.

**Motor de `conditional`: reglas que no se deducen del shape.** Es autoritativo en el
servidor (como `calculation`: recalcula y pisa en todo envío; el SQL tiene paridad con el
evaluador del cliente).
- (a) Si el controlador de una rama está oculto por `conditionalDisplay` (propio o de su
  grupo), esa rama se SALTEA y se evalúa la siguiente (no se evalúa como vacío).
  `hidden:true` NO cuenta como oculto ahí. Excepción: un controlador `info_text`.
- (b) Un `value`/`defaultValue` `type:"field"` que apunta a un campo oculto por
  `conditionalDisplay` resuelve `""`. En un repetidor, un `type:"field"` que apunta
  fuera del mismo repetidor toma el índice 0.
- (c) Si el PROPIO `conditional` tiene un `conditionalDisplay` que no se cumple, no se
  calcula ni se guarda (la clave desaparece de `response_data`). **No le pongas
  `conditionalDisplay` a un flag interno.**

#### 3.9.1 `clearWhenHidden` — que un valor viejo no sobreviva a un cambio de rama

`clearWhenHidden: true` (por componente). Si al GUARDAR el campo queda oculto por su
`conditionalDisplay` (o la de su grupo), el **servidor** quita su clave de `response_data`,
en todo camino (UI, MCP, API, carga masiva). Nunca escribe 0 ni null. Se aplica en cadena
hasta un punto fijo. Caso típico: "motivo de retiro" cuando el estado vuelve a "activo".
UI: checkbox "Borrar el valor cuando el campo queda oculto".

Reglas validadas al guardar el schema (`CLEAR_WHEN_HIDDEN_INVALID` / `22023`):
- El componente tiene que tener `conditionalDisplay` **propio** (el del grupo no alcanza).
- No puede ser `info_text` ni un derivado (`calculation`/`conditional`/`age`).
- No puede ser el `pk_field_id` (`forms_set_form_pk` lo rechaza).
- No puede estar dentro de un repetidor.

Sin el flag, el cliente igual omite los campos ocultos al enviar desde la UI, pero un
envío por MCP o API conserva lo que mandes.

#### 3.9.2 `systemManaged` — un campo que el usuario no puede cambiar

`systemManaged: { default?: "<texto>" }`. El servidor copia el valor vivo si el envío lo
omite, **rechaza (`22023`) un envío que lo modifique** y pone `default` en un alta. El
renderer precarga el `default`; el builder no lo edita (solo muestra una insignia). Lo
escriben las **cascadas** (§4.12) y las **reglas programadas** `create`/`reversion`
(§4.13), que son las únicas que se saltan el trigger.

Reglas (validadas, `schemaValidation`):
- Solo en un campo de captura (no `info_text` ni derivado).
- No en la PK ni dentro de un repetidor.
- **No `required`.**
- El form tiene que tener PK. Si el campo tiene `options`, `default` debe ser una de ellas.

Por eso no se puede declarar en `forms_create_form`: crear → `forms_set_form_pk` →
`forms_update_form` con `systemManaged`. Efectos a conocer: con un campo `systemManaged`
en el form, **todo envío sin valor de PK se rechaza**; y los mensajes de rechazo tienen
**redacción fija** heredada del primer caso de uso ("…formularios de Retiro y
Reingreso…") aunque tu caso sea otro: avisale al usuario que es el texto genérico del
motor.

### 3.10 Fecha y hora

**`date`** — con `dateFormat`: `YYYY-MM-DD | DD/MM/YYYY | MM/DD/YYYY` (ausente = `YYYY-MM-DD`). Cualquier otro valor
lo rechaza `forms_create_form`/`forms_update_form` con **`DATE_FORMAT_INVALID`** (#17394, forms-mcp ≥1.53.63) antes de
escribir.
```json
{ "id": "comp-fecha-visita", "type": "date", "label": "Fecha de la visita", "required": true, "dateFormat": "DD/MM/YYYY" }
```

**`time`** — sin config de formato propia.
```json
{ "id": "comp-hora-inicio", "type": "time", "label": "Hora de inicio", "required": false }
```

Los dos aceptan **`defaultToNow: true`**: precargan fecha/hora actual al abrir el
form. Es la forma correcta de "fecha de registro" — no la pidas como campo
obligatorio que el usuario tipea. Se siembra con la hora local del dispositivo al abrir el
form y solo si el campo está vacío. **No existe un default estático** para un campo de
captura (no hay `defaultValue` fuera de `conditional`); `systemManaged.default` no sirve
como sustituto: exige PK y bloquea la edición humana del campo (§3.9.2).

Con `defaultToNow: true` (y solo ahí: en otro caso `forms_create_form`/`forms_update_form`
rechazan con `NOW_FIELD_INVALID:`) hay dos propiedades más. Si no las mandás, el campo se
comporta como siempre; el editor web no las escribe cuando quedan en su valor por defecto.

| Propiedad | Valores | Ausente = | Qué hace |
|---|---|---|---|
| `nowTimestamp` | `"open"` \| `"submit"` | `"open"` | Cuándo se toma la hora: al abrir el form o al tocar **Enviar** |
| `nowEditable` | `true` \| `false` | `true` | `false` = el usuario no la puede cambiar (visible = solo lectura) |

- **`"submit"` = hora del toque de Enviar**, también al enviar un borrador retomado y al
  encolar sin señal (la cola guarda esa hora, no la de la sincronización). Es la hora del
  **dispositivo**: el servidor no la valida.
- El campo igual se siembra al abrir (valor provisorio visible) y se reescribe al enviar en
  lo que viaja. Las `blockingRules`/`conditionalDisplay` que lean ese campo ven el valor
  provisorio de la apertura.
- Edición manual: con `"submit"`, un campo **oculto** o con `nowEditable: false` siempre se
  estampa; uno **visible y editable** que el usuario cambió (o vació) a mano viaja con su
  valor. El borrador no guarda la hora sembrada de un campo `"submit"` que no se tocó.
- No se estampa un campo heredado protegido (manda el valor del form de origen) ni uno
  ocultado por `conditionalDisplay` (sigue sin viajar).
- `"submit"` **no se admite dentro de un grupo repetidor** (`defaultToNow` ahí escribe un
  escalar, deuda conocida); `nowEditable: false` sí.
- En un form público con captcha, la hora es la de la reanudación del envío tras el
  captcha (segundos después del toque).
- Después de configurarlo: abrí el form con señal una vez en cada teléfono (un schema
  cacheado offline sigue con el comportamiento anterior hasta refrescar), y la app
  Android necesita un build que incluya el bundle web con esta capacidad.

```json
{ "id": "comp-marca-hora", "type": "time", "label": "Hora de marcación", "hidden": true, "defaultToNow": true, "nowTimestamp": "submit", "nowEditable": false }
```

Si lo que se necesita es la edad a partir de una fecha de nacimiento, el tipo es
`age` (§3.7.1), no un `calculation` sobre dos `date`.

### 3.11 Contacto

**`email`**, **`phone`** — sin config especial más allá de `required` (el builder no les
da `maxLength`; en `phone` solo trunca en el navegador si el schema lo trae, y en `email`
no aplica — §3.1).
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

### 3.13 `qrConfig` (tipo `qr`) — "Código QR"

Estructuralmente calcado del patrón `biometric` de arriba: dos modos
independientes, con el mismo patrón de "maestro vía shared_resource". Hasta la fase 1.2 `qrConfig` aceptaba
únicamente `mode`, `payloadNamespace`, `resourceId`, `matchField` e `idField`, y el match de un `qr` en
`read` lo validaba solo el cliente; **desde el release del 2026-10-19 el servidor valida además las claves
nuevas (`masterSource`, `uniqueCode`, `allowManualEntry`, `displayFields`, …) y revalida cada lectura nueva
contra el maestro** (§3.13.1). Los dos modos de la tabla de abajo son los de siempre.

| Modo | Propósito | Qué guarda |
|---|---|---|
| `generate` (default al agregar el componente) | Genera un token en vivo y lo renderiza como QR — el form ES el maestro | Un string en `response_data[fieldId]`: `"<payloadNamespace>:<token>"` (sin `payloadNamespace` el cliente usa `PUESTO`: el valor queda `PUESTO:<token>`, nunca el token solo) **+** la URL del PNG hi-res en la clave hermana `response_data["<fieldId>__qr_url"]` |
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
(Esta sección describe los dos modos de siempre del `qr`; `barcode`, `masterSource`, `uniqueCode` y las
lecturas de terceros están en §3.13.1.)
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

#### 3.13.1 `barcode`, códigos de terceros y los dos roles (maestro / lectura) — [fase 1.2, en PROD desde 2026-10-19]

> Liberado a PROD con el release #1892 de forms-dynamo (2026-10-19). Esta sección se escribió el 2026-10-12 contra la rama `feature/fase-1-2-integracion`; el 2026-10-22 se contrastó con `validateScanConfig` y con las notas de envío de `forms-mcp` 1.53.3 (modos, `masterSource`, `uniqueCode`, `formats`, `displayFields` ≤ 2, la regla de la PK y los códigos `P0011`–`P0013`/`P0016`) y no se encontraron diferencias. Una app o PWA **vieja** (sin actualizar) sigue mostrando «Tipo de componente no soportado» en un `barcode`. Antes del release, PROD aceptaba en `qrConfig` solo `mode`, `payloadNamespace`, `resourceId`, `matchField` e `idField`, no revalidaba el match en el servidor y no emitía `P0011`–`P0013`/`P0016`.

Desde la fase 1.2 existe el tipo **`barcode`** (código de barras 1D) y `qr` y `barcode` comparten el
mismo bloque de configuración. Sirven para **códigos de terceros** (un QR o una barra que ya viene
impreso en el equipo, el producto o la placa), no solo para códigos que genera el propio formulario.
Un campo de código juega UNO de dos roles:

| Rol | `mode` | Qué hace | Cuándo |
|---|---|---|---|
| **Maestro** (el formulario ES la lista de códigos) | `"generate"` (el nombre no cambió, para no migrar los `qr` viejos) | Genera un código, o captura uno que ya existe, y lo registra como un elemento de la lista | Alta del inventario: el equipo, el producto, la placa |
| **Lectura** (el formulario USA la lista) | `"read"` | Escanea o digita un código y **solo lo acepta si existe una sola vez** en el maestro (un `shared_resource`) | Inspecciones, entregas, conteos |

**Configuración (todas las claves son de `qrConfig` o `barcodeConfig` según el tipo).** Estos tres
ejemplos están verificados contra `validateScanConfig` (`shared/derivedFields/schemaValidation.ts`):
no devuelven errores ni avisos.

```json
{
  "id": "comp-codigo", "type": "barcode", "label": "Código", "required": true,
  "barcodeConfig": {
    "mode": "generate",
    "masterSource": "capture",
    "uniqueCode": true,
    "formats": ["code_128", "ean_13"]
  }
}
```
```json
{
  "id": "comp-qr-equipo", "type": "qr", "label": "Código del equipo", "required": true,
  "qrConfig": {
    "mode": "generate",
    "masterSource": "generate_or_capture",
    "payloadNamespace": "EQUIPO",
    "uniqueCode": true,
    "allowManualEntry": true
  }
}
```
```json
{
  "id": "comp-lectura", "type": "barcode", "label": "Código", "required": true,
  "barcodeConfig": {
    "mode": "read",
    "resourceId": "<uuid-del-shared_resource-maestro>",
    "matchField": "codigo",
    "idField": "equipo_id",
    "displayFields": ["nombre"],
    "formats": ["code_128", "ean_13"],
    "allowManualEntry": true
  }
}
```

| Clave | Aplica a | Significado |
|---|---|---|
| `mode` | `qr`, `barcode` | `"generate"` = maestro, `"read"` = lectura. Cualquier otro valor se rechaza (`22023`), no se degrada a un default |
| `masterSource` | maestro | `"generate"` (el formulario inventa el código), `"capture"` (el operario escanea o digita un código que ya existe) o `"generate_or_capture"` (elige en cada registro). En `qr` ausente = `generate` (como siempre); en `barcode` es **obligatorio** |
| `uniqueCode` | maestro | `true` = el servidor no deja dos elementos vivos con el mismo código. **Obligatorio** si `masterSource` es `capture` o `generate_or_capture`, y en todo `barcode` maestro. Un campo por formulario, fuera de repetidores. Solo `qr`/`barcode` (no lo uses en `text`: el lugar de la clave no está definido) |
| `payloadNamespace` | maestro | Prefijo del valor **generado** (`EQUIPO:<token>`; en barras `<NS>-<12 caracteres>`). Solo se exige a valores generados: un código capturado de terceros no lleva prefijo. Se ignora en `read` |
| `allowManualEntry` | ambos | `true` por defecto: botón «Digitar código» dentro del diálogo (sirve también para pistolas tipo teclado, que escriben y mandan Enter). `false` = solo cámara |
| `formats` | solo `barcode` | Subconjunto de `code_128`, `code_39`, `ean_13`, `ean_8`, `upc_a`, `itf`. Ausente = los 6. Pedí solo los que de verdad se imprimen: menos formatos, menos lecturas falsas. Un valor fuera de la lista se rechaza (`22023`) |
| `resourceId` | `read` | Id del `shared_resource` maestro (mismo proyecto que el formulario). Obligatorio |
| `matchField` | `read` | Columna del recurso que contiene el código. Obligatorio, y tiene que estar en el `column_mapping` del recurso |
| `idField` | `read` | Columna del recurso con el **id inmutable** del elemento. Obligatorio. Usá un `auto_id` del maestro: el texto del código puede cambiar (placa dañada), el `auto_id` no. Si es igual a `matchField`, el validador avisa (warning) |
| `displayFields` | `read` | 0 a 2 columnas del recurso que se muestran para confirmar visualmente que es el elemento correcto (p. ej. `nombre`). Más de 2 se rechaza |

**Qué guarda la respuesta.** `<id>` es un **string plano** (nunca un objeto) y las claves hermanas
son planas; en un grupo repetidor cada clave es un **arreglo alineado por índice**, igual que el resto
de los tipos. Los sufijos se declaran una sola vez en `shared/scan/scanConfig.ts` (`SCAN_KEY_SUFFIX`):
no los hardcodees.

| Clave | Valor |
|---|---|
| `<id>` | Lectura: el valor de `matchField` de la fila del maestro que hizo match, tal cual. Maestro: el código canónico (generado o capturado) |
| `<id>__raw` | Lo leído, solo si difiere de `<id>` |
| `<id>__format` | `qr_code`, `code_128`, `code_39`, `ean_13`, `ean_8`, `upc_a`, `itf` o `manual` (digitado) |
| `<id>__origin` | `generated`, `captured` (maestro) o `found` (lectura) |
| `<id>__match_id` | Valor de `idField` del elemento leído (lectura). Lo verifica el servidor |
| `<id>__qr_url` / `<id>__code_url` | URL del PNG generado (QR maestro / Code 128 maestro), solo con `origin = generated` |

Ninguna clave hermana entra al `column_mapping` de un recurso ni se pivotea en Fabric. Un código
**capturado** no tiene PNG ni «Etiqueta»: solo los generados.

**`scan_filter_warnings` (#14231, forms-mcp ≥1.53.45).** `forms_create_form`/`forms_update_form` **no rechazan** un
filtro dependiente de un lector que apunta al `matchField` en vez del `idField`: guardan igual y la respuesta trae
`scan_filter_warnings: [{component_id, rule, path, message}]` (la clave solo aparece si hay avisos). Léela: ese filtro
da cero filas.

**Tools de QR en lote (forms-mcp ≥1.53.40; verificadas en `forms-dynamo` `main`).**
`forms_backfill_qr({form_id, field_id?, dry_run?})` genera el QR maestro que falta en los registros **activos** de un
form (campo `qr` en modo `generate` con `masterSource` `"generate"` o ausente, fuera de repetidores). Solo admin del
proyecto o global (si no, `42501`); idempotente; nunca toca un token existente ni registros inactivos; procesa hasta
5.000 registros por llamada (repite mientras `remaining > 0`); **`dry_run` es `true` por defecto** (solo cuenta): pasa
`dry_run:false` para escribir. El PNG lo adjunta el barrido del servidor en ~1–2 min. `forms_export_qr({form_id,
field_id?, format:"zip"|"pdf"|"both", name_field_id?})` descarga los QR de los registros activos que ves (RLS): ZIP de
PNG nombrados por la PK y/o PDF A4 con 12 QR por página; devuelve URL firmadas de 15 minutos; más de 5.000 registros →
`QR_EXPORT_TOO_LARGE`, ninguno con QR → `QR_EXPORT_EMPTY` (corre antes `forms_backfill_qr`).

**Consumidores de un lector (`dependsOn` a un `qr`/`barcode` en `read`) filtran por la columna del `idField`.** El motor resuelve el `dependsOn` con `<id>__match_id` (el `idField`), nunca con el código escaneado (`resolveScanAwareDependValue`, `src/utils/scanFieldKeys.ts`). Un `dataSource.dynamicFilter`, `filters[]` dinámico o `dynamicContent.dataSources[].dynamicFilter` que filtra por la columna del `matchField` (cuando ≠ `idField`) da cero filas: el select oculto no se autoselecciona, no viaja en el envío y la tarea que lo hereda nace vacía, online y offline. Caso real: EGM Marcación `3a774833` hasta v21 (#14231, corregido en v22); auditoría del patrón: #14258.

**Receta del maestro de códigos (dos pasos que no se pueden saltar):**
1. Creá el formulario maestro con el campo de código en modo `generate` (`uniqueCode: true`; con
   `masterSource: "capture"` si los códigos ya vienen impresos por un tercero).
2. Dale al maestro una **PK `auto_id`** con `forms_set_form_pk` (R10/R11) y dejá el código como un campo
   normal con `uniqueCode`. Así cambiar el código de un elemento (placa dañada) es una **versión nueva
   del mismo elemento** y conserva su historia. Si, en cambio, la PK ES el campo del código, el servidor
   exige `pk_conflict_mode = "reject_unless_edit"` (si no, `22023` `pk_conflict_mode_required`).
Después creá el `shared_resource` desde ese formulario (§4.1) y apuntá el `resourceId` de los
formularios de lectura a él.

**Cómo se identifica un código (clave canónica).** Cámara, digitado y servidor convergen en la misma
clave: se recortan espacios y saltos, se normaliza Unicode, se rechaza vacío, controles o más de 512
caracteres, y un número de 8, 12, 13 o 14 dígitos con dígito verificador GS1 válido se compara como
GTIN-14 (así `012345678905` y `12345678905` son el mismo código). Todo lo demás se compara tal cual,
distinguiendo mayúsculas. Implicación para vos: **no cargues códigos con espacios o ceros "a mano" en
el maestro esperando que se normalicen en la lectura**; cargalos como vienen impresos.

**Lectura: reglas que el builder tiene que conocer.**
- Un código que no está en el maestro → «no está en la lista» y no hay acción de crear ni vincular.
- Un código que aparece **dos o más veces** en el maestro → «repetido en la lista», sin match. Nunca se
  elige uno. Arreglalo en el maestro (con `uniqueCode` esto ya no debería poder pasar).
- `required: true` en `read` exige match, no solo "algo escaneado".
- **El servidor revalida cada lectura nueva contra el maestro** al guardar (lista viva, un solo
  elemento, `__match_id` igual a su `idField`, y el lector con permiso de leer el recurso). Un cliente
  manipulado o una lista que cambió mientras el operario estaba sin red NO pasa: ver errores abajo.
- Sin red funciona si el maestro se precacheó (el formulario declara el `resourceId`). La validación del
  servidor igual corre al sincronizar.
- Dentro de un repetidor el mismo código puede repetirse (p. ej. el mismo EAN en dos filas); el cliente
  solo avisa «ya está en la fila N».

**Biometría (`biometric` en `match`) — claves nuevas opcionales de la fase 1.2** (`§3.12`):
```json
{
  "id": "comp-rostro", "type": "biometric", "label": "Rostro",
  "biometricConfig": {
    "mode": "match", "resourceId": "<uuid-recurso-rostros>",
    "descriptorField": "rostro", "labelField": "nombre",
    "confidenceThreshold": 0.65,
    "thresholdField": "umbral",
    "idField": "persona_id"
  }
}
```
`thresholdField` = columna numérica (0 a 1) del maestro con el umbral **por elemento**;
`confidenceThreshold` queda de respaldo y debe estar en (0, 1]. `idField` = id inmutable del elemento
(sin él se identifica por etiqueta y el validador avisa). El valor guardado suma `matchId`,
`thresholdApplied` y `thresholdSource` (`element` o `component`): estas dos últimas las **escribe el
servidor**, lo que mande el cliente se descarta. Si el puntaje no alcanza el umbral que calculó el
servidor, rechaza con `P0013` `below_threshold`.

**Códigos de error de la fase (solo `message` llega al cliente; formato
`<TOKEN>[:<motivo>]:<component_id> — <texto>`).** Un agente que arma o prueba un formulario los ve al
enviar respuestas por las tools `forms_submit_*`:

| SQLSTATE | Token | Cuándo | Qué hacer |
|---|---|---|---|
| `P0011` | `MASTER_CODE_EXISTS` | Se intenta guardar en un maestro con `uniqueCode` un código que ya existe vivo (también si solo choca por la forma sin ceros de un GTIN) | No se duplicó nada. Usá otro código o editá el elemento existente. Terminal |
| `P0012` | `CAPTURE_CHANNEL_REQUIRED` | Una **lectura nueva** (`qr`/`barcode` en `read`, `biometric` en `match`, `georeference` en `read`) llegó sin la marca de canal de la app | Es la regla, no un fallo: **un agente MCP, una carga masiva o una integración NO pueden crear lecturas**; solo la app o el navegador con sesión humana. Dejá el campo vacío o que lo llene una persona |
| `P0013` | `READ_NOT_VALIDATED:<motivo>` | La lectura no cruza con el maestro. Motivos: `not_found`, `duplicate`, `match_id_mismatch`, `not_readable`, `below_threshold` | Revisá que el código siga en el maestro, que esté una sola vez, que `__match_id` sea el `idField` de esa fila y que quien envía pueda leer el recurso. Terminal |
| `P0016` | `CLIENT_UPDATE_REQUIRED` | Una app vieja (APK o PWA sin actualizar) mandó un maestro solo-captura con un código inventado, o un `barcode` obligatorio y visible vacío (solo en INSERT). **Por MCP aparece en dos casos**: (a) un `barcode` obligatorio y visible llega vacío; (b) un maestro con `masterSource: "capture"` recibe el código sin `<id>__origin: "captured"` | Actualizar la app, o corregir el envío por MCP: en (a), si el `barcode` es de **lectura** el form no se puede enviar por MCP (llenarlo es `P0012`, omitirlo es `P0016`; que lo responda una persona desde la app), y si es **maestro** mandá el código; en (b) mandá `<id>__origin: "captured"`. No es un error de configuración ni siempre «app vieja» |
| `22023` | — | Configuración inválida al guardar el formulario (`mode`, `masterSource`, `formats`, `uniqueCode`, `resourceId`/`matchField`/`idField` ausentes o fuera del `column_mapping`, maestro dentro de un repetidor…) | Corregí el schema; nunca se guarda un formulario con una config rota |

**Lo que un agente SÍ puede hacer por MCP en un maestro de códigos** es CAPTURAR: un campo `qr`/`barcode` en
modo `generate` con `masterSource` `capture` o `generate_or_capture` acepta el código en `<id>` (más
`<id>__origin: "captured"`); el servidor lo canonicaliza y, con `uniqueCode`, rechaza un duplicado con `P0011`
(no se duplicó nada: usá otro código o editá el elemento existente). Una LECTURA nueva, en cambio, nunca
(`P0012`). `P0012`, `P0013` y `P0016` dependen del interruptor `capture_read_guard` (sin fila = encendido; su
estado en PROD no se verificó).

(`P0014` y `P0015` son otra cosa: opciones y patrón de texto; `P0017` y `P0018` son de la georreferencia,
§3.13.2.) Una app **vieja** que ve un
`barcode` solo muestra «Tipo de componente no soportado» en ese campo; si es obligatorio y visible,
ese formulario no se puede enviar desde esa app hasta que se actualice.

**Qué NO hacer.**
- No pongas un `qr`/`barcode` en `read` sin `idField` (el campo no funciona y el formulario no se puede
  volver a guardar hasta completarlo).
- No filtres los consumidores de un lector (`dependsOn` a un `qr`/`barcode` en `read`) por la columna del
  `matchField` cuando ≠ `idField`: el motor resuelve el `dependsOn` con `<id>__match_id` y el filtro da cero
  filas (EGM Marcación `3a774833` v21, #14231; auditoría #14258).
- No uses `mode: "generate"` con `masterSource: "capture"` y esperes que el formulario invente códigos:
  captura = el operario escanea uno que ya existe.
- No intentes "cargar" lecturas con `forms_submit_*`, carga masiva o migración: se rechazan con `P0012`
  a propósito (garantía de que alguien realmente escaneó). Podés cargar el resto de los campos.
- No uses un `qr`/`barcode` maestro dentro de un grupo repetidor (la unicidad es por elemento).

#### 3.13.2 `georeference` — georreferencia con geocerca contra un maestro (IN3) — [fase 1.2, en PROD desde 2026-10-19]

> Liberado a PROD con el release #1892 de forms-dynamo (2026-10-19). Se escribió contra la rama `feature/fase-1-2-integracion`; el 2026-10-22 se contrastó con `validateGeoReferenceConfig` de `forms-mcp` 1.53.3 (claves de `geoConfig` por modo, las tres formas `allowGps`/`allowAddress`/`allowCoordinates`, `thresholdMeters` 5..1000, `dynamicFilter` y las reglas de configuración) y con la fuente `georeference` de las plantillas PDF (`latlng`, `link`, `geo_verificacion`): sin diferencias. Una app o PWA **vieja** muestra «Tipo de componente no soportado» en el campo. Antes del release, un `georeference` guardado en PROD salía «Tipo de componente no soportado» y no existían `geoConfig`, la verificación de la geocerca ni los códigos `P0017`/`P0018`.

Desde la fase 1.2 existe el tipo **`georeference`** («Georreferencia»). Sirve para **no dejar enviar un
formulario si el operario no está donde dice estar**: el formulario de ronda le pide que declare en qué
puesto está y solo lo deja responder si el GPS de su teléfono cae dentro del radio de ese puesto. No es
`location` (§3.4): `location` solo guarda una coordenada en `form_locations` y nunca verifica nada.
Como `qr`/`barcode`, juega UNO de dos roles según `geoConfig.mode`:

| Rol | `mode` | Qué hace | Cuándo |
|---|---|---|---|
| **Maestro** (el formulario ES la lista de puntos) | `"master"` | Fija el punto de UN elemento, con la forma (o las formas) que permita el constructor: GPS tomado en el sitio, una dirección que Azure Maps convierte en coordenadas y que el administrador confirma en un mapa, o la **latitud y la longitud escritas** (grados decimales) | Alta de los puestos de control, sedes, equipos fijos |
| **Lectura** (el formulario USA la lista) | `"read"` | Captura el GPS del teléfono y lo mide contra el maestro; **solo deja enviar si `distancia + precisión ≤ umbral`** | La ronda, la visita, el reporte de campo |

**Configuración.** Estos ejemplos están verificados contra el validador TS de la integración
(`validateGeoReferenceConfig`, `shared/derivedFields/schemaValidation.ts`) y contra su espejo SQL
(`forms_validate_geo_config`) con un recurso compartido real: no devuelven errores ni avisos. Los
nombres de columna son los de TU recurso compartido (se derivan del label, R12) y `resourceId` es su uuid.

```json
{
  "id": "comp-ubicacion-puesto", "type": "georeference", "label": "Ubicación del puesto", "required": true,
  "geoConfig": { "mode": "master", "allowGps": true, "allowAddress": true, "addressCountry": "CO" }
}
```
Maestro con las **tres formas** de fijar el punto (GPS en el sitio, dirección y coordenadas escritas). Quien carga un
elemento elige entre las que permitas; si el punto ya se conoce (un levantamiento, otro sistema) basta
`{ "mode": "master", "allowCoordinates": true }`:
```json
{
  "id": "comp-ubicacion-puesto", "type": "georeference", "label": "Ubicación del puesto", "required": true,
  "geoConfig": { "mode": "master", "allowGps": true, "allowAddress": true, "allowCoordinates": true, "addressCountry": "CO" }
}
```
Lectura **sin prefiltro** (busca el puesto dentro del radio):
```json
{
  "id": "comp-ubicacion-ronda", "type": "georeference", "label": "Ubicación en el puesto", "required": true,
  "geoConfig": {
    "mode": "read",
    "resourceId": "<uuid-del-shared_resource-maestro>",
    "idColumn": "id_del_puesto",
    "labelColumn": "nombre_del_puesto",
    "locationColumn": "ubicacion_del_puesto",
    "thresholdMeters": 50
  }
}
```
Lectura **con prefiltro** (el operario elige el puesto en una lista y se mide solo contra ese; el ancla va
en el mismo formulario, antes o después):
```json
{ "id": "comp-puesto", "type": "select", "label": "Puesto de la ronda", "required": true,
  "dataSource": { "type": "shared_resource", "resourceId": "<uuid-del-shared_resource-maestro>",
                  "valueField": "codigo_del_puesto", "labelField": "nombre_del_puesto" } }
```
```json
{
  "id": "comp-ubicacion-ronda", "type": "georeference", "label": "Ubicación en el puesto", "required": true,
  "geoConfig": {
    "mode": "read", "resourceId": "<uuid-del-shared_resource-maestro>",
    "idColumn": "id_del_puesto", "labelColumn": "nombre_del_puesto", "locationColumn": "ubicacion_del_puesto",
    "thresholdMeters": 50,
    "dynamicFilter": { "dependsOn": "comp-puesto", "field": "codigo_del_puesto" }
  }
}
```
Dentro de un **repetidor** (una medición por fila, cada una contra su propia ancla): los dos componentes
anteriores con `"groupId": "grp-ronda"` y el grupo `{ "id": "grp-ronda", "isRepeater": true, ... }`; el
ancla tiene que estar en el mismo repetidor (o en la raíz).

| Clave de `geoConfig` | Modo | Significado |
|---|---|---|
| `mode` | ambos | `"master"` o `"read"`. Cualquier otro valor se rechaza (`22023`), no se degrada a un default |
| `allowGps`, `allowAddress`, `allowCoordinates` | maestro | Las **tres formas de fijar el punto**. Booleanos (ausente o `null` = `false`); **al menos una en `true`** (`allow_none`). `allowGps`: GPS tomado en el sitio. `allowAddress`: el flujo «dirección → Azure Maps → mapa de confirmación». `allowCoordinates`: dos campos, latitud y longitud, en grados decimales (punto o coma; se guardan 7 decimales y, si se escriben más, se redondea; la pantalla avisa 0,0, un punto fuera del país y menos de 5 decimales, y no bloquea). **No hay geocodificación inversa**: la dirección es solo una entrada para llegar a las coordenadas. Puestos rurales o mineros: nunca por dirección, sino GPS en el sitio o coordenadas escritas. El editor crea el componente con GPS y dirección y **sin** `allowCoordinates`, así que ese es el default efectivo. `allowCoordinates` en un componente `read` es un error (`key_not_of_mode`): el modo lectura sigue exigiendo GPS |
| `addressCountry` | maestro | País de las direcciones, ISO-3166 alfa-2 en mayúsculas. Ausente = `CO`. Con cualquier país distinto de `CO` ninguna dirección se acepta directo: siempre pide confirmar el pin en el mapa. Con coordenadas permitidas sirve además para avisar si el punto cae fuera del país (hoy solo `CO`) |
| `resourceId` | lectura | Uuid del recurso compartido del maestro, **del mismo proyecto** que el formulario |
| `idColumn` | lectura | Columna con el **id inmutable** del elemento (se guarda en `<id>__match_id`). Usá el `auto_id` del maestro o su PK; con otra columna el validador avisa (warning `id_column_unstable`) |
| `labelColumn` | lectura | Columna con el nombre que se le muestra al operario y queda en la evidencia |
| `locationColumn` | lectura | Columna con el punto del elemento. Tiene que salir de un componente `georeference` en `master` del formulario origen del recurso |
| `thresholdMeters` | lectura | Radio de tolerancia: **entero entre 5 y 1000**. Ausente = 50 |
| `dynamicFilter` | lectura | Opcional: **solo** `{dependsOn, field}` (comparación exacta; nada de `filterMode`, `matchMode` ni `filters`). `dependsOn` = un `select` o `radio` de selección única, o un `qr`/`barcode` en lectura. `field` = columna del recurso que se compara con el valor del ancla |

**Reglas de configuración que el builder tiene que conocer** (todas rechazan con `22023` al guardar con
`forms_create_form` / `forms_update_form`; el mensaje dice cuál):
- Las claves de un modo no se mezclan con las del otro (`thresholdMeters` en un maestro es error, y `allowCoordinates` en un `read` también).
- Un maestro necesita **al menos una de las tres formas** (`allowGps`, `allowAddress` o `allowCoordinates`) en `true`: con las tres en `false`
  o ausentes el servidor rechaza con `22023`. Cada una, si está, es un booleano (`"true"` o `1` se rechazan, no se degradan).
- `allowCoordinates` es **configuración de la pantalla, no un control del servidor**: el servidor acepta los cuatro orígenes
  (`gps_en_sitio`, `direccion`, `direccion_ajustada`, `coordenadas`) con cualquier configuración del maestro, así que un agente
  que carga puntos con `origin: "coordenadas"` no depende de que la clave esté en `true`. Tampoco es una restricción de
  seguridad: no la presentes como si impidiera cargar coordenadas.
- **Un solo maestro por formulario y fuera de repetidores**: una columna del recurso es un valor por respuesta.
- `idColumn`, `labelColumn`, `locationColumn` y `dynamicFilter.field` tienen que estar en el `column_mapping` del
  recurso; un nombre mal escrito NO se convierte en «sin filtro», es un error.
- Un `read` **obligatorio** no puede tener `conditionalDisplay`, `hidden: true` ni `hiddenOnMobile: true`, ni en el
  componente, ni en su grupo, ni en su ancla: el cliente nunca exige un campo oculto y el servidor sí.
- El recurso se vuelve a validar en **cada envío**: si el maestro cambia después (se borra el recurso, se saca la
  columna del punto), el envío siguiente cae con `22023` `GEO_CONFIG_INVALID`, no con un error de base de datos.

**Qué guarda la respuesta.** El valor del maestro es un objeto (números JSON, nunca texto); en una lectura
`<id>` es la medición del teléfono y las hermanas son planas (en un repetidor, arreglos alineados por índice,
como el resto de los tipos). Los sufijos salen de `src/utils/scanFieldKeys.ts`: no los hardcodees.

| Clave | Valor | Quién lo decide |
|---|---|---|
| `<id>` (maestro) | `{latitude, longitude, lat, lng, origin, accuracy?, address_input?, geocode?, threshold_m?}`. `origin`: `gps_en_sitio` (con `accuracy` > 0 y ≤ 50), `direccion`, `direccion_ajustada` o `coordenadas` (sin `accuracy`; es lo que guarda la pestaña «Coordenadas» y lo que cargan los agentes). `threshold_m` = umbral propio del elemento, entero 5..1000. Si vienen las dos parejas de coordenadas tienen que ser iguales. Una clave que no está en esta lista → `22023` | Quien llena el maestro; el servidor valida la forma |
| `<id>` (lectura) | `{latitude, longitude, lat, lng, accuracy, capture_method: "gps"}` | El teléfono (la medición) |
| `<id>__match_id` | Valor de `idColumn` del elemento elegido | El cliente lo propone; el servidor lo valida |
| `<id>__geo` | `{status: "verified", element_id, element_label, distance_m, accuracy_m, threshold_m, threshold_source: "element" \| "component", element_point, element_threshold_m, verified_by: "server" \| "client"}` | **El servidor lo reescribe entero**: lo que mande el cliente se descarta |

La hora de la evidencia es la de la respuesta. El valor de una lectura **no se arrastra** de otra respuesta
(el prefill por PK lo descarta): una versión nueva de un registro exige medir de nuevo en el sitio.

**La regla de la geocerca.**
- Pasa solo si `distancia + precisión ≤ umbral`, sin redondear. `precisión` es la que reporta el GPS del
  teléfono: a 30 m con un GPS de ±35 m no pasa un umbral de 50, y el operario ve el mensaje de margen.
- **Umbral** = el `threshold_m` del propio elemento del maestro, si lo trae; si no, `thresholdMeters` del
  componente; si no, 50 (`threshold_source` dice cuál se usó). Sirve para el puesto de monte que necesita 30 m
  en un maestro de 50.
- **Con prefiltro** se mide solo contra el elemento cuyo `field` es igual al ancla de esa fila; un ancla vacía
  nunca amplía el universo. **Sin prefiltro** se buscan los elementos cuyo radio contiene al operario; si hay
  dos o más, el operario elige (cualquier candidato válido es aceptable).
- El servidor no le cree al teléfono: vuelve a buscar el elemento vivo por `idColumn`, lee su punto y su umbral
  y recalcula la distancia. Un `__geo` o un `__match_id` manipulados terminan con los valores del servidor o
  rechazados. La geocerca prueba **consistencia**, no verdad: un simulador de GPS no se detecta.
- Si el punto de un elemento cambia mientras el operario está sin red, el servidor lo rechaza al sincronizar
  (`P0018`). Un cambio solo del umbral no es un rechazo: el servidor recalcula con el vigente.

**Qué puede y qué no puede hacer un agente (MCP).**
- **Puede** definir el componente (`forms_create_form` / `forms_update_form`; `forms_get_form` devuelve el
  `geoConfig`), crear el recurso compartido (§4.1) y **cargar los elementos del maestro** con
  `forms_submit_private_response`, dando el punto con `origin: "coordenadas"` (también es el origen que guarda la
  pestaña «Coordenadas» de la pantalla cuando el maestro la permite; el servidor no distingue un punto tipeado en la
  pantalla de uno que cargó un agente, y la vista lo rotula «Coordenadas cargadas, sin medición»). Escribir en el
  maestro no es una lectura: no lleva marca de canal.
```json
{ "comp-ubicacion-puesto": { "latitude": 6.2482625, "longitude": -75.588032, "lat": 6.2482625, "lng": -75.588032,
                              "origin": "coordenadas", "threshold_m": 30 } }
```
- **No puede** hacer lecturas: es la regla `P0012` de §3.13.1, también para `georeference` en `read`. Y un
  formulario con la georreferencia **obligatoria** no se puede enviar por MCP **a propósito**: sin el valor, el
  servidor responde `GEO_REQUIRED`. Para probarlo, pedile a una persona que lo llene desde la app.
- **No puede** geocodificar direcciones: la geocodificación asistida y el mapa son de la pantalla del maestro
  (la carga del maestro en v1 es uno a uno). Para un agente, las coordenadas.

**Receta (en este orden).**
1. Formulario maestro: un `georeference` en `master`, un `auto_id` y los campos descriptivos (código, nombre).
   Recomendado: la PK del código con `forms_set_form_pk` (R10/R11), así corregir un punto es volver a enviar el
   mismo código y la versión nueva reemplaza a la vieja. El elemento nuevo trae otro `auto_id`: quien midió
   contra el viejo (por ejemplo, sin red) cae con `GEO_ELEMENT_UNAVAILABLE` y vuelve a medir.
2. `forms_create_shared_resource` desde ese formulario con las columnas que vas a usar: el `auto_id`, el
   código, el nombre y **el componente `georeference`** (su columna publica el punto como JSON en texto).
3. Cargá los puestos (por la UI uno a uno —con GPS, dirección o coordenadas escritas, según lo que permita el maestro—, o por MCP
   como arriba). La semilla de desarrollo de forms-dynamo (`db/dev-seed/20_in3.sql`) arma un ejemplo completo con 6 puestos
   públicos, rondas con y sin prefiltro y con repetidor, y un maestro con las tres formas (clave = código, `offline_enabled`) con su ronda
   de lectura por código.
4. Creá los formularios de lectura. Con prefiltro, el ancla es una lista (`select`) cuyo `valueField` es la
   misma columna que `dynamicFilter.field`.
5. Probá el flujo con una persona y un teléfono en el sitio (o con la ubicación simulada de las opciones de
   desarrollador del teléfono, solo en desarrollo).

**Errores (solo `message` llega al cliente; formato `GEO_<MOTIVO>:<component_id>[:<N>]: <texto>`, con `N` = la
fila del repetidor contada desde 1; nunca llevan coordenadas).** Un agente que arma o prueba un formulario
los ve al enviar con las tools `forms_submit_*`:

| SQLSTATE | Token | Cuándo | Qué hacer |
|---|---|---|---|
| `P0012` | `CAPTURE_CHANNEL_REQUIRED` | Una lectura nueva sin la marca de canal de la app (un agente, una integración o la credencial M2M) | Es la regla (§3.13.1). Que la llene una persona desde la app |
| `P0017` | `GEO_REQUIRED` | Obligatorio y sin valor | Terminal. Medir de nuevo en el sitio |
| `P0017` | `GEO_NOT_VERIFIED` | La lectura no es un GPS válido (`capture_method` distinto de `gps`, precisión ausente o ≤ 0), no trae `__match_id`, o el ancla de la fila está vacía o no coincide con el elemento medido | Terminal. Elegir el puesto y medir de nuevo |
| `P0017` | `GEO_OUT_OF_RANGE` | `distancia + precisión` supera el umbral | Terminal. Acercarse al puesto, o salir a cielo abierto si el GPS tiene mucho margen |
| `P0017` | `GEO_MASTER_UNREADABLE` | El que envía no puede leer el recurso del maestro (también un enlace de tarea anónimo contra un recurso que no es público) | Dar acceso al recurso, o no usar la georreferencia en ese formulario |
| `P0017` | `GEO_ELEMENT_AMBIGUOUS` | El `idColumn` está repetido en el maestro | Arreglar el maestro: el id tiene que ser único |
| `P0017` | `GEO_ELEMENT_NO_POINT` | El elemento no tiene un punto legible, o su `threshold_m` está fuera de 5..1000 | Corregir el elemento en el maestro |
| `P0018` | `GEO_ELEMENT_UNAVAILABLE` | El elemento elegido ya no está vivo en el maestro | Terminal. Medir de nuevo (refresca el maestro) |
| `P0018` | `GEO_ELEMENT_CHANGED` | El punto del elemento cambió desde que el teléfono lo descargó | Terminal. Medir de nuevo en el sitio |
| `22023` | `GEO_CONFIG_INVALID` / `GEO_MASTER_INVALID` | La configuración dejó de ser válida, o el valor del maestro tiene mala forma (`origin` desconocido, latitud fuera de rango, coordenadas como texto, parejas distintas, `accuracy` en un origen que no la lleva, clave extra) | Corregir el schema o el valor |

`P0017` y `P0018` son terminales: el cliente móvil no ofrece «Reintentar» (el único camino es descartar y volver
a llenar el registro en el sitio). Una app **vieja** (APK o PWA sin actualizar) muestra «Tipo de componente no
soportado» en el campo y, si es obligatorio, el servidor le responde `GEO_REQUIRED` con «necesita la versión
nueva de la app».

**Dónde se ve la evidencia (v1).**
- **Respuestas:** una insignia por lectura, por fila en los repetidores: «Verificado por el servidor · Puesto 8 ·
  12 m · ±8 m · umbral 50 m (del elemento)»; «Verificado en el dispositivo» si `verified_by` es `client`. El
  maestro muestra las coordenadas, el origen («GPS en sitio ±6 m», «Dirección», «Dirección ajustada», «Coordenadas
  cargadas, sin medición») y «Ver ubicación».
- **CSV:** `"lat, lng"` y, solo en formularios que tienen el tipo, las columnas `<etiqueta> (elemento)`,
  `(distancia m)`, `(precisión m)`, `(umbral m)` y `(verificación)`. El CSV de los demás formularios no cambia.
- **PDF genérico y plantillas con overlay** (`forms-pdf-builder`): fuente `georeference` con los formatos
  `latlng`, `link` y `geo_verificacion` («Verificado: Puesto 8 · 12 m · ±8 m · umbral 50 m»). Este último solo
  existe para un componente en `read`.
- **Fabric y Analytics** no tienen todavía las columnas de evidencia: el tipo llega al pivote como texto.

**Sin red.** Funciona si el maestro se precacheó (el formulario declara el `resourceId`): el teléfono mide contra
la copia local, encola, y el servidor revalida al sincronizar. Sin copia y sin red, el campo bloquea con «No hay
datos del maestro en este dispositivo». Escribir un punto en el maestro funciona sin red (la pestaña «Coordenadas» no llama a nada y el valor se
encola como cualquier otro; sin red no hay mapa ni búsqueda por dirección). Carga masiva: `georeference` está excluido (no existe carga masiva de
puntos ni de lecturas), así que uno obligatorio deja cada fila de la plantilla en «Campo requerido».

**Sensibilidad.** El valor de una lectura es el GPS de una persona: el diccionario de campos lo clasifica
`alto_riesgo` / `ubicacion`, igual que `location`. No cambia la operación del cliente: la exigencia de
consentimiento (§4.8) depende de la configuración del formulario, no de esa clase.

**Interruptor de emergencia.** Existe en el servidor (`FORMS_GEO_ENFORCEMENT_ENABLED` en `private.app_config`,
sin tool MCP, se cambia con una migración): apagado, el servidor deja la medición como vino y rotula la evidencia
«Verificado en el dispositivo». No apaga la regla de canal ni la forma del maestro. Es una decisión de
emergencia de Daniel; nunca la propongas como parte de un formulario.

**Qué NO hacer.**
- No pongas un `georeference` en `read` sin `idColumn`, `labelColumn` y `locationColumn`: el formulario no se
  puede guardar. Y no apuntes `locationColumn` a una columna que no sea el punto de un `georeference` maestro.
- No uses `thresholdMeters` en un maestro, ni un umbral de 0 o de miles de metros: una geocerca de 5 a 1000 m.
- No marques `required` un `read` (ni su ancla) con `conditionalDisplay` o `hidden`.
- No uses un `georeference` maestro dentro de un repetidor, ni dos maestros en el mismo formulario.
- No cargues coordenadas con `origin: "gps_en_sitio"` ni `accuracy` si no las midió un teléfono en el sitio:
  para un agente el origen honesto es `coordenadas`.
- No dejes un maestro con las tres formas en `false`, ni pongas `allowCoordinates` en un componente `read`: el servidor rechaza los dos
  con `22023`. Para verificar en el sitio la lectura exige GPS, nunca coordenadas escritas.
- No le prometas a quien carga puntos otros formatos de coordenada: la pantalla acepta solo grados decimales (`-75.56359` o
  `-75,56359`), no `1.234,5`, `75.5 W`, grados-minutos-segundos, UTM ni MGRS.
- No prometas verificar por MCP, por carga masiva ni por integración: las lecturas las hace una persona con la app.
- No uses la georreferencia como prueba de presencia fuerte: detecta lo trivial (responder desde la casa, un
  agente), no un GPS simulado.

### 3.14 Grupos y repetidores (`FormGroup`)

No es un `type` de componente — es el contenedor. Todo componente puede tener
`groupId` apuntando a un `FormGroup`:

```typescript
interface FormGroup {
  id: string; title: string; description?: string;
  // Estado inicial del grupo en el FORMULARIO. Ausente = COLAPSADO. Mandá `true` en los
  // grupos que el usuario debe ver abiertos (casi siempre el primero, o todos en forms
  // cortos). `expanded` (sin `start`) es solo el estado de la tarjeta en el builder y no
  // afecta al formulario: no lo uses para esto. (Verificado en código: el renderer hace
  // `group.startExpanded ?? false`, FormRenderer.tsx:5128, con test propio.)
  startExpanded?: boolean;
  expanded?: boolean;
  hidden?: boolean; hiddenOnMobile?: boolean;
  // MISMO shape que el de un componente: forma legacy de 1 condición
  // { controlledBy, showWhen, value } o forma multi { conditions[], conditionsLogic }.
  // conditionsLogic acepta "AND" | "OR" (OR verificado en PROD: "visible si estado
  // = A o estado = B" con dos conditions sobre el mismo controlador).
  // `showWhen` acepta los 10 operadores del vocabulario 1 de §3.9, no solo equals/not-equals.
  conditionalDisplay?: ConditionalDisplayConfig;
  isRepeater?: boolean;
  repeaterMode?: 'static' | 'dynamic' | 'manual';
  repeaterCount?: number;             // si mode === 'static'
  repeaterCountFieldId?: string;      // si mode === 'dynamic'
  repeaterListCountMode?: 'selected' | 'unselected' | 'all';
  repeaterMin?: number; repeaterMax?: number;   // tope de sistema: 100 instancias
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

El tope de sistema es `REPEATER_SYSTEM_MAX = 100` instancias (`src/config/environment.ts`)
y manda sobre `repeaterMax` en el navegador: no lo superes en el schema, no se respeta. **El tope y
`repeaterMin`/`repeaterMax` los aplica solo el navegador**: un envío por MCP puede traer arrays de cualquier
largo, y el servidor cuenta las instancias como el **máximo** largo entre los arrays hermanos del grupo
(mandá todos los arrays del repetidor del mismo largo). También lo usa la expansión de columnas `__i` de
la carga masiva. `[no verificado en vivo]`: el tope sale
del código; rendimiento y PDF con un repetidor de más de 20 instancias no se midieron.
Los campos `image_*`/`file_*`/`signature` dentro de un repetidor no se pueden diligenciar por MCP (§4.6).
En Analytics, cada instancia de un repetidor es una fila, y desde #19058 `sum_by_category` suma al grano
ítem (p. ej. la cantidad entregada por elemento y talla de un saldo de inventario, `analytics-builder` §4.12).

**Vista resumen de un repetidor: `group.repeaterSummary` (#14957, forms-mcp ≥1.53.60).** En un grupo con
`isRepeater: true`: `repeaterSummary: { enabled: boolean, columns?: string[] }`. Es solo presentación del renderer (no
cambia `response_data`). `columns` son ids de componentes del **mismo grupo**, sin repetir, de **2 a 5** (o ninguno: usa
los primeros 3); tipos permitidos: text, textarea, auto_id, age, select, radio, checkbox, number, currency, date, time,
email, phone, calculation, conditional, qr, barcode (multimedia, ubicación, enlaces y usuario/rol no). Se valida aunque
`enabled` sea `false`. `forms_create_form`/`forms_update_form` rechazan con **`REPEATER_SUMMARY_INVALID`** (lista cada
problema) un `repeaterSummary` que no sea objeto con `enabled` booleano, en un grupo que no es repetidor, o con
columnas inválidas. Fuente: `validateRepeaterSummary` en `shared/derivedFields/schemaValidation.ts`.

### 3.15 `schema.layout` — el orden visual, que NO sale de `components[]`

El `FormSchema` completo es `{ components[], groups[], layout?, blockingRules?, partitionRules?, membershipRules? }`.
Las dos últimas son reglas de servidor que configura Dynamo por MCP (el builder las conserva pero no las
edita): `partitionRules` exige que varias listas (checkbox / selección múltiple) repartan **exactamente** un
universo tomado de un recurso compartido (sin repetidos, sin valores ajenos, sin dejar nada sin cubrir);
`membershipRules` exige que una tupla de campos exista en una fila viva de un recurso compartido. Las dos
rechazan el envío con `22023`, y su `when` tiene la forma de `conditionalDisplay` (`{conditions,
conditionsLogic}`), no `{field, operator}`. Forma literal: descripción de `forms_update_form`. Como `schema`
se reemplaza entero, **un schema reescrito sin estas claves las borra en silencio**: leelo con
`forms_get_form` y conservalas.

```typescript
layout?: Array<{ kind: 'group' | 'component'; id: string }>;
```

`layout` es la **mezcla ordenada** de grupos y componentes sueltos en la raíz — es lo
que decide el orden con que el usuario ve el formulario. Si lo omitís, el renderer lo
deriva del orden de `components[]` (cada grupo aparece donde está su primer componente;
`FormRenderer.tsx:5371-5391`), pero **el builder**, al abrir el form, lo reconstruye con
**todos los grupos primero** y después los componentes sin grupo
(`FormBuilder.tsx:422-428`) y eso es lo que queda guardado en la próxima edición desde la
UI — casi nunca el orden que el negocio pidió.

**Regla al construir un schema por MCP:** si el form mezcla grupos con campos sueltos,
mandá `layout` explícito. Si es todo plano (sin grupos), podés omitirlo. Los
componentes DENTRO de un grupo se ordenan por su orden en `components[]`, no por
`layout` (`layout` solo lista el grupo como una unidad).

Si mandás un `layout` **incompleto** (no vacío), el renderer pinta **solo** lo listado:
un grupo o componente suelto de la raíz que no esté en `layout` **no se muestra**
(`FormRenderer.tsx:5393-5430`). Lo de "agregar al final lo que falta"
(`formLayoutUtils.ts:43-53`) solo reordena `components[]` al guardar desde el builder; no
lo hace visible. Listá todo.

---

## 4. Integrabilidad — mecanismo por mecanismo

### 4.1 Recursos compartidos (Shared Resources)

**Tools:** `forms_create_shared_resource`, `forms_list_shared_resources`,
`forms_check_shared_resource_values`, `forms_set_shared_resource_readers`,
`forms_update_shared_resource` (editar uno existente, desde forms-mcp 1.53).

```
forms_create_shared_resource({
  project_id, source_form_id, name,
  selected_columns: ["comp-nombre", "comp-cedula", "comp-categoria"],
  conditional_filter: null
})
→ { resourceId: "<uuid>" }
```

`selected_columns` son los `comp-...` REALES del form origen — confirmalos con
`forms_get_form({ form_id: source_form_id })` antes de llamar, no los inventes. Cada id tiene que existir en el
schema del form origen y no repetirse: si no, la RPC falla con `22023` `RC_COLUMNA_INEXISTENTE` (con la lista de ids
inexistentes) o `ids duplicados en p_selected_columns`, sin crear nada (desde 1.53 ya no se crean columnas vacías
rotuladas «Campo eliminado del formulario»). `source_form_id` tiene que pertenecer al MISMO `project_id` (la RPC lo valida y
rechaza si no). El recurso se puebla con los datos YA existentes al crearlo —
después se sincroniza vía trigger **solo en INSERT** de respuestas nuevas al form
origen (R13: un backfill sobre filas existentes no lo actualiza automático).

**Quién lee las filas del recurso:** `forms_set_shared_resource_readers({ resource_id, read_role_ids:
["<rol>"] | null })` (también `read_role_ids` al crear). Es reemplazo completo; `null` reabre a todos los
miembros con la app; `[]` se rechaza (por MCP lo frena la validación de la tool; la RPC también lo rechaza
con `22023`). Con lista, solo leen las filas los admins y quienes tengan uno de esos roles, y deja de
aplicar la excepción de lectura pública por form público. El catálogo (`forms_list_shared_resources`) sigue
visible. Antes de restringir, revisá qué forms usan el recurso como `dataSource` y qué roles los llenan:
sus selectores quedan vacíos para quien no esté en la lista (y una plantilla con `token_rc_components`
tiene que nombrar uno de esos roles, §4.2). Gate de `forms_set_shared_resource_readers`: admin o
`forms-management`. Crear el recurso, en cambio, exige ser admin del proyecto, aunque la descripción de la
tool diga que alcanza con un delegado `[inferido del código, no probado]`.

**Tope de columnas:** el wizard de la UI (`ColumnSelector`, invocado con
`maxColumns={20}`) limita `selected_columns` a **20** — convención de producto, no un
límite que `forms_create_shared_resource` valide server-side (la RPC solo exige un
array no vacío). Para que el recurso siga siendo editable desde la UI después, no
superes 20 columnas.

**Editar un recurso existente: `forms_update_shared_resource`** (desde forms-mcp 1.53; antes solo la UI)
[verificado en el paquete 1.53.3]. Cambia nombre, columnas y filtro condicional de un recurso que ya existe;
NO lo borra (el borrado sigue siendo de la UI, decisión pendiente #11160).
- **Omitido = no cambia.** Mandá solo lo que querés cambiar, y al menos uno de `name`, `selected_columns`,
  `add_columns`, `remove_columns`, `conditional_filter` (si no, error). `conditional_filter: null` QUITA el filtro;
  omitirlo lo conserva (un cambio de solo `name` nunca borra el filtro). El filtro es `{ field_id, operator, value }` con
  `field_id` del form origen, `operator` ∈ `equals | not-equals | contains | not-contains` y `value` string
  (`RC_FILTRO_INVALIDO` si no).
- **Columnas:** preferí `add_columns` / `remove_columns` (ids `comp-…` del form origen): agregan al final y quitan sin
  reordenar lo demás. `selected_columns` es REEMPLAZO COMPLETO y no se combina con add/remove. El orden importa: los
  nombres físicos de columnas con el mismo label se desambiguan con sufijo `_1`, `_2`… según el orden, así que
  reordenar puede intercambiar nombres (= renombre, R12). Cada id de la lista final tiene que existir en el schema
  del form origen (`RC_COLUMNA_INEXISTENTE`, con los ids). Si el recurso ya trae columnas fantasma (ids que el
  form ya no tiene), cualquier edición falla hasta quitarlas: primero `remove_columns: [<ids fantasma>]` (quitar
  siempre funciona).
- **Guard de consumidores (sin override):** quitar o renombrar —porque cambió el label del campo en el form
  origen— una columna que algún form usa (`dataSource`, `dynamicContent`, `qrConfig`, `biometricConfig` apuntando a
  este recurso) falla con `23503` `RC_COLUMNA_EN_USO`, listando form/componente/columna y sin tocar nada: corregí
  primero esos forms con `forms_update_form`. El guard también consulta a los dominios que implementan el contrato
  de consumidores externos de RC (`<schema>.rc_column_consumers(uuid, text[])`, p. ej. dashboards de Analytics): esos
  usos llegan con `source` distinto de `"forms"` (`owner_id`/`owner_name`/`ref`) y se corrigen en su dominio antes
  de reintentar. Agregar columnas nunca rompe consumidores.
- **`dry_run:true` PRIMERO:** valida todo y devuelve el diff (columnas agregadas/quitadas/renombradas, `columnMapping`
  nuevo, filtro final, `willReload`, filas actuales, consumidores afectados con su `source`, `consumerProviders` y
  `blocked`) sin escribir. `consumerProviders` dice qué dominios se consultaron: si viene vacío, ningún consumidor
  fuera de Forms fue consultado.
- **Al aplicar:** cuando cambia el filtro o se agregan columnas, la tabla dinámica se vacía y se repuebla con las
  respuestas activas del form origen (TRUNCATE + populate bajo ACCESS EXCLUSIVE; si un lector la tiene tomada más de
  10 s falla con `55P03` y no cambia nada). Solo quitar columnas no repuebla. Renombrar el recurso NO renombra la
  tabla física y los consumidores siguen apuntando por `resourceId`.
- **Gate:** admin del proyecto, global admin o menú delegado `forms-management` o `shared-resources`; repoblar la
  tabla exige admin del proyecto. Un `resource_id` que no existe da `42501`, el mismo código que «no autorizado».

`conditional_filter` (opcional, filtra qué respuestas del form origen entran al
recurso) tiene este shape, no un objeto libre:
```json
{ "field_id": "comp-estado", "field_label": "Estado", "operator": "equals", "value": "activo" }
```
`operator` acepta `equals | not-equals | contains | not-contains` (vocabulario 5 de §3.9;
un operador desconocido **cae a `equals` en silencio**). `contains` es ILIKE (sin
distinguir mayúsculas). `not-equals` usa `response_data->>field != valor`, así que deja
AFUERA las respuestas donde el campo no existe (NULL). Excluí de `field_id` los tipos no
relacionales (firma, ubicación, imágenes) — no tienen sentido como filtro.

**Consumir el recurso** en otro form, dentro de `dataSource`:
```json
"dataSource": {
  "type": "shared_resource", "resourceId": "<uuid-del-recurso>",
  "valueField": "codigo", "labelField": "nombre",
  "staticFilter": { "field": "activo", "value": "true" },
  "dynamicFilter": { "dependsOn": "comp-otro-campo", "field": "columna_del_recurso", "filterMode": "exact" }
}
```
`valueField`, `labelField`, `staticFilter.field`, `dynamicFilter.field` y los `field` de
`filters` son **values de `column_mapping`** (R12). No existe una columna `id` utilizable
(el servicio lo rechaza y quedan cero opciones): para el value usá la columna de negocio
estable, normalmente la del `pk_field_id` del maestro.

`dynamicFilter.filterMode`: `'exact'` (default) o `'array-contains'` (columna
del recurso es un array jsonb — ver R16).

Por MCP podés mandar `staticFilter` y `dynamicFilter` juntos (se aplican con AND). El
builder de la UI solo permite uno de los dos: si el form se vuelve a editar en la UI, al
tocar el filtro se pierde el otro (`[no verificado en vivo]`: qué hace el builder al abrir
ese componente y guardar, ¿descarta uno?). Para N condiciones usá `filters`.

**Filtros compuestos.** `dataSource.filters` (y `dynamicContent.dataSources[].filters`)
acepta N condiciones:
```json
"filters": [
  { "field": "<columna>", "operator": "eq", "source": "static", "value": "x" },
  { "field": "<columna>", "operator": "eq", "source": "dynamic", "dependsOn": "comp-otro",
    "logic": "AND", "matchMode": "nit" }
]
```
- `operator`: `eq | neq | array_contains | is_empty | is_not_empty` (vocabulario 4 de §3.9;
  distinto de los demás).
- `source`: `static` (con `value`) o `dynamic` (con `dependsOn`). Si una condición `dynamic`
  todavía no tiene valor, no se consulta (las opciones quedan pendientes).
- `matchMode: "nit"` solo con `eq`. `logic: "AND" | "OR"` combina CADA condición con el
  acumulado anterior (fold secuencial, no un árbol; se ignora en la primera).
- Si `filters` está presente y no vacío, `staticFilter`/`dynamicFilter` **se ignoran**. En el
  builder los tres modos son mutuamente excluyentes.
- Un `field` fuera de `column_mapping` lanza "Campo de filtro … no disponible".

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
`forms_list_task_templates`, `forms_list_tasks`, `forms_list_task_template_skips`.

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

**`filters[]`** (evalúan la respuesta ORIGEN): `{ field_id, operator, value?, logical_operator? }`.
`operator` es el vocabulario 3 de §3.9, con **guion bajo**: `equals | not_equals |
contains | not_contains | greater_than | less_than | greater_than_or_equal |
less_than_or_equal | is_empty | is_not_empty` (el zod rechaza uno con guion).
`value` admite string, number, boolean o null; `logical_operator` es `AND | OR`;
`array_scope: "any" | "all"` decide cómo se evalúa un campo multi-valor del origen.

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
- **Por defecto (`one_task_per_response: false`):** una respuesta nueva **no crea
  tarea** si el mismo remitente (quien envía el form origen) ya tiene una tarea **abierta**
  (Pendiente o En Progreso, activa) de ESA plantilla nacida de ese mismo form origen, sin
  error visible. Una tarea **Completado no bloquea**: al completarse, `tasks.form_response_id`
  se pisa con la respuesta del form DESTINO (`20261017000000_task_templates_auto_complete.sql:1212-1214`)
  y el dedup busca por respuestas del form ORIGEN
  (`20260919150100_tasks_allow_submit_after_due_behavior.sql:245-255`) — salvo el caso
  raro origen = destino. En la práctica: UNA tarea abierta por usuario y plantilla a la
  vez. Los envíos anónimos (form público, `user_id` NULL) no deduplican. No bloquea a otras
  plantillas del mismo form origen. Síntoma típico: todas las pruebas las envía el mismo
  usuario sin cerrar la tarea anterior y "de repente" dejan de salir tareas.
- **Activado (`true`):** cada respuesta que cumple los filtros crea su propia
  tarea, aunque el remitente ya tenga otra Pendiente; reprocesar la MISMA respuesta
  sigue dando una sola tarea. Es lo que necesita cualquier flujo donde un mismo
  responsable acumula ítems de varias respuestas (ej. ítems de varias actas o solicitudes).
- **Resolución del destinatario:** rol > email > usuario en las formas estáticas. Un email que coincide
  con un miembro del proyecto se convierte en tarea interna de ese usuario; un email externo genera un
  link `/public/tasks/<token>` (se responde con captcha: por MCP no se puede). Sin destinatario resoluble,
  o con un email mal formado, **no nace tarea**.
- **¿Por qué no nació la tarea?** `forms_list_task_template_skips({ template_id | form_response_id })`
  lista las omisiones con motivo: `duplicate_chain` (el dedup de arriba), `no_recipient`,
  `invalid_recipient_email`. Gate: admin o `forms-management`. Una omisión por `skip_notifications` o carga
  administrada NO deja fila: si no hay ni tarea ni fila de skip, revisá ese flag.
- **Dónde se activa:** `one_task_per_response: true` en `forms_create_task_template`
  (default `false`) o en el `patch` de `forms_update_task_template` (si no lo mandás,
  conserva el valor). En la UI es el interruptor "Crear una tarea por cada respuesta"
  de la pestaña General. El gap de ops #3886 (MCP no lo aceptaba) quedó cerrado:
  verificado en el schema de la tool el 2026-10-07; sigue vigente en forms 1.53.3.

#### Otros parámetros de la plantilla (verificados en el código, 2026-10-12)

- `allow_submit_after_due` (default `false`): permite responder una tarea vencida.
  Cambiarlo en un `patch` **propaga de inmediato** a las tareas ABIERTAS de la plantilla
  (desbloquea o vuelve a bloquear); las cerradas no se tocan.
- `notify_on_assign` (default `true`): aviso al asignado cuando nace la tarea.
- `start_date` / `due_date`: `{ mode: "static" }` (default) o
  `{ mode: "dynamic", source_field_id, offset_days }` — la fecha sale de un campo del
  form ORIGEN más un desplazamiento (−3650..3650 días), en vez de contarse desde la
  creación.
- **Plazo (`due_days`):** por MCP toda plantilla tiene plazo (`due_days` entero, default
  7; el zod no acepta `null`). Una tarea "sin plazo" (`due_date` NULL, nunca vence) solo
  se puede configurar desde la UI. `min_days <= due_days` se exige siempre.
- **Reglas de fechas** (`start_date`/`due_date`):
  - En `static`, `start_date` queda siempre NULL y `min_days` ya no retrasa el inicio:
    solo es el piso del vencimiento de respaldo (`GREATEST(due_days, min_days)`).
  - En `dynamic`, el campo origen tiene que ser `type:"date"` y estar **fuera de
    repetidores**. Si viene vacío o no es ISO, el vencimiento cae al cálculo estático y el
    inicio queda NULL.
  - Si el inicio resuelve después del vencimiento, se anula el inicio.
  - Horas fijas: inicio 00:00 y vencimiento 23:59:59, en UTC-5 fijo.
  - Una fecha dinámica ya pasada hace que la tarea nazca vencida.
- `auto_complete`: cierre automático de la tarea contra pagos/registros de otro form
  (caso cobros). Contrato largo y específico: leé la descripción de la tool antes de
  usarlo; no lo armes de memoria. Lo que sí hay que saber: claves obligatorias
  `on_form_id`, `link_field_id`, `source_key_field_id`, `value_field_id`,
  `paid_value_field_id`, `match`, `write_back` (`advance` es opcional y exige
  `period_pattern`); el form origen (cobros) tiene que tener PK y `source_key_field_id`
  tiene que SER esa PK. **Efecto colateral:** al activarlo, el form de pagos
  (`on_form_id`) queda con un validador y un pago de tipo "adelanto" mal formado se
  RECHAZA al enviarse: avisalo antes de activarlo sobre un form de pagos que ya está en uso.
- `title_template` (default null): título con tokens `{{component_id}}` del form ORIGEN y
  `{{component_id|mes_corto}}` ("2026-10" → "oct-2026"); `{{_n}}` = cantidad de respuestas de una tarea
  agrupada. Se resuelve al crear cada tarea (envío, regla programada, recordatorio); si un token no
  resuelve, la tarea nace con `title`. Recorte a 255. Analytics no proyecta el título (§4.7).
- `group_by` (default null): 1..5 component_ids del ORIGEN; exige PK en el origen. Mientras haya una tarea
  abierta de la plantilla con esa clave, cada respuesta nueva del grupo se SUMA a ella en vez de crear otra;
  la versión nueva de una respuesta que ya es del grupo rechaza la abierta y abre otra. Si a una respuesta
  le falta un campo del grupo, su tarea nace sola. Con `group_by`, una fila de tarea representa N
  respuestas (cómo se ve en Analytics: §4.7).
- `complete_on_submit` (default false, solo con `auto_complete`): el envío del form de la tarea también la
  completa; gana lo primero (pago o envío).
- `enforce_inheritance` (default false): el SERVIDOR pisa, al enviar la tarea, cada heredado no editable
  con el valor del origen (o borra la clave si el origen no la tiene). El form destino pasa a ser "solo por
  tarea": cualquier otro envío —privado, offline, INSERT directo— se rechaza con `22023`, salvo reglas
  programadas y cascadas. Un destino no mezcla plantillas con y sin el flag. `inheritance_group_mapping` no
  se aplica en el servidor. Un destino `qr`/`barcode` en modo lectura (lector de códigos) solo se hereda no
  editable desde un lector `qr`/`barcode` del MISMO maestro (mismo `resourceId`, `matchField` e `idField`, fuera de
  un repetidor): el servidor copia con el código sus claves `__match_id`, `__raw`, `__format` y `__origin`. Con
  otro origen, la tool lo rechaza en el pre-vuelo —el trigger de la base espeja la regla— y pide marcar el campo como
  editable (`isEditable:true`) o sacarlo del mapeo. Va de la mano de `link.source:"task_source"` (§4.12) y de
  `schema.partitionRules` (§3.15).
- `reassign_overdue_role_id` (default null): rol del mismo proyecto. Un barrido diario (05:15 Bogotá) pasa
  al pool de ese rol las tareas vencidas Pendiente/En Progreso de una plantilla activa: una sola vez, sin
  correo, invalidando el link externo. No hay tool para el barrido; interruptor
  `FORMS_REASSIGN_OVERDUE_ENABLED`.
- `token_rc_components` (default `[]`, máx. 20): componentes de recurso compartido del form DESTINO cuyas
  opciones puede leer la tarea EXTERNA por link (`/public/tasks/<token>`); sin esto, esos selectores le
  quedan vacíos al externo. El filtro del componente tiene que salir de campos heredados; tope 500
  opciones (si se excede devuelve 0); vive hasta `due_date + 6 h`; si el recurso tiene `read_role_ids`
  (§4.1), la plantilla tiene que nombrar uno de esos roles.
- Gate de las plantillas: admin del proyecto o menú delegado `task-templates` (sin policy propia de
  entitlement).

#### Habilitadas y próximas: `started` / `is_started` (forms-mcp 1.53.0, #1894)

[verificado en el paquete 1.53.3 y en `src/pages/tasks/Tasks.tsx` de forms-dynamo `main`] Una plantilla con
`start_date` dinámico (arriba) puede hacer nacer tareas con inicio futuro, y una tarea no se puede responder hasta
que llega su inicio (bloqueo «Tarea aún no iniciada» de `forms_submit_task_response`). Desde 1.53.0 eso se distingue
también en la lectura:

- **Habilitada** = `start_date` vacía o `start_date <= ahora`. **Próxima** = `start_date > ahora`.
- **`forms_list_tasks`** devuelve `is_started` en cada fila (se calcula en la tool, no es una columna: `true` si
  `start_date` es NULL o ya llegó; un `start_date` ilegible cuenta como iniciada, fail-open) y acepta el parámetro
  `started`: `true` = solo habilitadas, `false` = solo próximas, omitido = todas (como antes). Se combina con
  `status`, `overdue` y el resto de los filtros. `is_started` es independiente del status: una tarea cerrada con
  `start_date` futura también sale `is_started:false`.
- **«Mis tareas» (la UI)** muestra por defecto solo las habilitadas y las ya cerradas: oculta las tareas ABIERTAS
  (Pendiente/En Progreso) con inicio futuro; Completadas, Rechazadas y Fuera de tiempo no cambian. El interruptor
  **«Ver próximas (N)»** las muestra, y N —las abiertas ocultas, contadas con los mismos filtros de la lista— está
  siempre visible; con el interruptor apagado y N > 0 la lista avisa «Hay N próximas ocultas».
- **Ojo al comparar la UI con el MCP:** `started:true` filtra por `start_date` sin mirar el status, así que NO
  reproduce exacto la lista por defecto de la UI: una tarea cerrada con `start_date` futura la muestra la UI y la
  excluye `started:true`. Si alguien dice «no veo mi tarea», mirá `is_started` antes de buscar un bug.

#### Tipos compatibles en `inheritance_mapping` (origen → destino)

[verificado en la UI y el pre-vuelo, PROD 2026-09-17/18]

| Origen | Destino que funciona | Notas |
|---|---|---|
| `select` | `select`, `text` | `text` guarda el value, no el label |
| `radio`, `date`, `textarea`, `user`, `role` | el mismo tipo | |
| `info_text` | `info_text` | **Se recalcula** en el destino con su `dynamicContent`: hay que heredar también el campo del que depende su `dynamicFilter` (ej. la sede para la zona), o sale "Sin datos" |
| `info_text` | `text` | ❌ no compatible |
| `auto_id` | `text`, `info_text` | ver §3.7; nunca a `auto_id` |

La herencia la resuelve el NAVEGADOR al abrir la tarea, no el servidor al crearla: el valor heredado
aparece en `response_data` recién cuando la tarea se responde. **Por MCP (`forms_submit_task_response`)
no hay navegador:** sin `enforce_inheritance`, el servidor guarda el payload tal cual, así que tenés que
mandar vos los campos heredados (leé la respuesta origen: `source_form_response_id` de `forms_list_tasks`).
Con `enforce_inheritance:true`, el servidor pisa los heredados no editables con el valor del origen.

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
- Con `reassign_overdue_role_id`, una tarea vencida pasa al pool de ese rol: desde ahí la responde
  cualquier miembro del rol, no el asignado original.
- **Sin superficie de agente:** clonar una plantilla o una tarea y reasignar una tarea a mano (§0).
  Recreá con `forms_create_task_template`, o reasigná desde la UI.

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
forms_set_form_pk({ form_id, pk_field_id: "comp-cedula", pk_prefill_enabled: true,
  pk_conflict_mode: "reject_unless_edit", pk_edit_field_id: "comp-registro-a-modificar",
  pk_conflict_message: "Esa cédula ya existe; para corregirla usá 'Registro a modificar'." })
forms_set_form_mode({ form_id: baja_form_id, form_mode: "deactivation",
  form_mode_config: { targetFormId: principal_form_id, pkFieldId: "comp-cedula-baja" } })
```

**Política de conflicto de PK** (`forms_set_form_pk`; ninguno de estos parámetros entra en el
patch de `forms_update_form`). `forms_get_form` los devuelve.
- `pk_conflict_mode: "version"` (default): un envío con una PK que ya existe activa
  reemplaza la fila vieja (la da de baja e inserta la nueva), sin preguntar (R10).
- `"reject_unless_edit"`: ese envío se rechaza con **`P0007`**, salvo que sea una edición
  legítima. Es lo que querés en un maestro donde dar de alta dos veces la misma clave es un
  error del usuario y no una corrección.
- `pk_edit_field_id` (solo con `reject_unless_edit`; tiene que ser un componente del
  schema): si su valor es igual a la PK que se escribe, el envío cuenta como modificación.
  Típicamente es el selector "registro a modificar". Sin él, todo choque se rechaza.
- `pk_conflict_message` (≤300 caracteres o `null`): el texto que ve el usuario (viaja en el
  error `P0007`, como MESSAGE `PK_CONFLICT: <texto>` y como HINT;
  `20261014000000_forms_schedule_rules.sql:2759-2775`). Sin mensaje propio usa uno genérico
  ("Ya existe un registro activo con esta clave…").

- **Maestro de códigos** (`qr`/`barcode` con `uniqueCode`, §3.13.1): lo recomendado es una PK `auto_id` y el código
  como campo aparte con `uniqueCode:true` (cambiar el código de un elemento queda como una versión nueva del
  mismo elemento, con su historia). Si en cambio `pk_field_id` ES el campo del código y su `uniqueCode` está
  encendido, `pk_conflict_mode` tiene que ser `"reject_unless_edit"`: con `"version"` la propia llamada a
  `forms_set_form_pk` se rechaza (trigger sobre `forms`, `22023`).

`forms_set_form_pk` rechaza como PK un campo con `clearWhenHidden` o `systemManaged`
(§3.9.1, §3.9.2).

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

**`form_mode_config` se valida al guardar (desde 1.53, #10996).** `targetFormId` es el form destino (mismo
proyecto) y `pkFieldId` es el id de un componente DE ESTE form (el de baja o de alta) cuyo valor se compara con la
PK lógica del destino. El servidor lo valida al guardar (`22023`): con el form en `status:"active"`,
`deactivation` exige `targetFormId` **y** `pkFieldId`, y `activation` exige `targetFormId` (`pkFieldId` es
opcional en alta); en borrador se puede guardar incompleto (se configura por pasos), pero activarlo sin completar
falla. En cualquier status, un `pkFieldId` de un form `deactivation` que no sea un componente de este form se
rechaza. `form_mode_config.reasonFieldId` (#10968, opcional, solo `deactivation`) es el id de un componente DE
ESTE form cuyo valor (string recortado) se guarda como `deactivation_reason` del registro dado de baja; sin él,
o con el valor vacío, se guarda una referencia a la fila de auditoría. `forms_set_form_mode` lo valida contra el
schema de este form: un id que no sea componente, o `reasonFieldId` en otro modo, se rechaza con `updated:false`
sin escribir. `displayFields` sigue validándose contra el schema del destino (§4.3.1). Por MCP el modo se
EJECUTA con tools propias (§4.3.2).

#### 4.3.1 El form `activation` NO usa su schema: muestra una lista nativa — [verificado en PROD, 2026-09-16]

Observado en UI y verificado por MCP (la ejecución por MCP, sin la lista, está en §4.3.2):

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

**Subtítulo legible: `form_mode_config.displayFields`.** En el form `activation`,
`form_mode_config: { targetFormId, pkFieldId, displayFields: ["comp-nombre", "comp-cargo"] }`
(ids de componentes del form **destino**, en el orden a mostrar) define el resumen de cada
registro en la lista "Dar de Alta". Se valida contra el schema del destino: un id inválido
da `updated:false`. Sin `displayFields` rige el algoritmo genérico de arriba (2 primeros
valores no-PK en orden JSONB). No son elegibles `calculation`, `image_*`, `file_*`,
`signature`, `location` ni un `info_text` que no persista (R5).

**Patrón — marcar registros que nunca deben reactivarse** (p.ej. IDs reemplazados en una
migración; no hay borrado físico por MCP): por cada PK vieja enviá una respuesta con esa
misma PK y los dos campos de `displayFields` = "⚠ ID ANTIGUO - NO REACTIVAR" y "Usar ID <nuevo>", sin los
campos que la harían aparecer en filtros de consumidores (p.ej. el id del padre vacío), y
dala de baja enseguida (`forms_deactivate_responses`). Como la lista muestra la más
reciente por PK, queda solo el aviso.

#### 4.3.2 Ejecutar los forms de baja y de alta por MCP — [forms-mcp 1.53; verificado en el paquete 1.53.3]

Antes de 1.53 solo la UI ejecutaba un form de modo. La configuración sigue siendo `forms_set_form_mode`; la
ejecución tiene tres tools:

| Tool | Qué hace | Gate |
|---|---|---|
| `forms_submit_deactivation({ form_id, response_data })` | Ejecuta un form de baja: da de baja (`is_active:false`) los registros ACTIVOS del form destino (`targetFormId`) cuya clave lógica coincide con `response_data[pkFieldId]` (el `pkFieldId` sale del `form_mode_config` del form de baja: leelo con `forms_get_form`) y deja una fila de auditoría en el form de baja, con `response_data` tal cual y firmada por tu usuario. Devuelve `{ deactivated, matched, logical_pk_value, audit_response_id, note }`. Si no había ningún registro activo con esa clave: `matched:false` («SIN COINCIDENCIA»), no se da de baja nada y la fila de auditoría igual se registra | entitlement de la app forms; form de baja en `status:"active"`; `form_mode:"deactivation"` con `targetFormId` y `pkFieldId`; destino del MISMO proyecto; global-admin, admin del proyecto o miembro con rol sobre ESE form de baja |
| `forms_list_deactivated_responses({ form_id })` | Lista lo que un form de ALTA puede reactivar. `form_id` es el del **form de alta**, no el del maestro. Devuelve, por cada clave lógica, el último registro inactivo que NO tiene un hermano activo: `{ response_id, logical_pk_value, summary, deactivated_at, created_at }`. `summary` sale de `displayFields` del form de alta o del algoritmo por default (§4.3.1). `deactivated_at` lo llenan las bajas admin y las bajas por modo; en bajas por modo anteriores a #10968 viene `null`. Con un form que no es `activation`, la RPC rechaza | entitlement de la app forms; global-admin, admin del proyecto o miembro con rol sobre el form de alta |
| `forms_submit_activation({ form_id, pk_values })` | Reactiva POR CLAVE LÓGICA. Por cada clave de `pk_values` (1..500 strings no vacíos) toma la versión inactiva MÁS RECIENTE del registro, la deja `is_active:true` y limpia `deactivation_reason`/`deactivated_at`/`deactivated_by`. Las claves que ya tienen un registro activo, o que no tienen ninguno inactivo, se saltan (`skipped_keys`) sin error. Cada clave reactivada deja una fila de auditoría nueva en el form de alta, firmada por tu usuario (y desactiva la auditoría previa de esa clave en ese form). Devuelve `{ activated, skipped, activated_keys, skipped_keys, note }`. Las claves se descubren con `forms_list_deactivated_responses` sobre el MISMO form de alta | entitlement de la app forms; form de alta en `status:"active"`; `form_mode:"activation"` con `targetFormId` (`pkFieldId` opcional); destino del mismo proyecto; mismo gate de rol que el listado |

- **Un form de modo ya no se envía con `forms_submit_private_response` / `forms_submit_public_response`:** las dos
  lo rechazan con `FORM_MODE_NOT_SUBMITTABLE`, porque un envío estándar guardaría la fila sin dar de baja ni
  reactivar nada, con un `response_id` que parecía éxito. El mensaje nombra el modo, el `targetFormId` y la tool
  correcta. Es un fast-fail de la tool (lee `form_mode` con tu usuario); si no podés leer la fila, el envío sigue a la
  RPC como siempre y es ella quien rechaza. `forms_submit_task_response` no lleva este chequeo.
- **Qué escribe la baja en el registro destino** (#10968): `deactivated_at`, `deactivated_by` (tu usuario) y
  `deactivation_reason` (el valor del campo `reasonFieldId` del form de baja, o una referencia a la fila de
  auditoría si no está configurado o viene vacío). A diferencia de `forms_deactivate_responses`, **NO toca las
  tareas** vinculadas.
- **Dos bajas distintas:** `forms_deactivate_responses` (por `response_ids`, con `reason` obligatoria y tareas
  rechazadas) no tiene inversa por ids. La inversa es por CLAVE: `forms_submit_activation`, que reactiva
  cualquier registro inactivo del form destino, lo haya dado de baja quien sea, **pero solo si existe un form de
  alta apuntando a ese destino**; sin form de alta configurado, reactivar se hace desde la UI. Las tareas que la
  baja por ids pasó a «Rechazado» no vuelven.
- **Errores propios** (los traduce el MCP): `Este formulario no está configurado como formulario de…` (pasaste el
  form maestro en vez del de baja o de alta), `Configuración de baja incompleta` / `Configuración de alta
  incompleta` (falta `targetFormId` o `pkFieldId`: `forms_set_form_mode`), `No tienes permiso para dar de baja / de
  alta registros` o `…para ver los registros de este formulario` (hace falta global-admin, admin del proyecto o un
  rol sobre ESE form: `forms_set_form_role`), `Formulario destino no encontrado` (inexistente, no es uuid o es de otro
  proyecto: las tres dan el mismo error a propósito) y `El campo clave no puede estar vacío` (`response_data[pkFieldId]`
  ausente o vacío).
- Después de una baja o una reactivación masiva, verificá el resultado leyendo el destino (`forms_list_form_responses`
  con `only_active:false`): el picker de la UI y esta tool reactivan todo lo que reciban.

### 4.4 Notificaciones

**Tools:** `forms_create_custom_notification` (crea email o webhook, con condiciones),
`forms_update_custom_notification` (edita una existente), `forms_delete_custom_notification` (borrado
físico con segundo factor), `forms_list_custom_notifications` (CONFIG — destinatarios, condiciones, canal,
asunto, cuerpo, plantilla PDF), `forms_list_notifications` (COLA/log de envíos — diagnóstico de "¿por qué
no llegó?"), `forms_retry_notification` y `forms_webhook_timeout_report` (timeouts de webhooks, al final de esta sección). `forms_create_custom_notification` existe desde forms-mcp 1.50.1,
pero en esa versión solo creaba email: `conditions`, el canal webhook y `forms_delete_custom_notification`
llegaron en 1.52.13 (§0, "Listado cacheado"). Gate: admin del proyecto o menú delegado
`notifications-management`/`forms-management`.

```
forms_create_custom_notification({
  form_id, name: "Aviso a coordinación",         // único por form
  channel_type: "email",                          // default; o "webhook"
  targets: [{ target_type: "static_email", target_config: { email: "coordinacion@ejemplo.com" } }],
  subject: "Nueva respuesta en {{form_title}}",
  body_content: "Revisá la respuesta de {{nombre_completo}}.",
  conditions: [{ field_id: "comp-estado", operator: "equals", value: "urgente" }],
  conditions_logic: "AND",
  is_active: false                                // creala apagada, probala, y después activala
})
```
- `project_id` no se manda: sale del form. **`is_active` default `true`**: con `true` dispara en CADA
  respuesta nueva que cumpla las condiciones y manda correos reales.
- **Email:** `targets` (1–20), `subject` (1–500) y `body_content` (1–20000) obligatorios;
  `target_url`/`secret_ref` se rechazan.
- **Webhook:** `target_url` (solo `https://*.dynamotech.co`) y `secret_ref` obligatorios; el MCP solo
  acepta `secret_ref: "OPS_INTAKE_TOKEN"`. Se rechazan `targets`, `subject`, `body_content`, `pdf_*` e
  `include_pdf:true`. Un webhook activo manda cada respuesta nueva (envelope JSON) a `target_url` con ese
  secreto como Bearer: creá los de prueba con `is_active:false` (`include_pdf:false` sí pasa al crear; al
  editar, un webhook rechaza `include_pdf` con cualquier valor).
- `include_pdf` se fija al crear y también se edita con `forms_update_custom_notification` (`true`/`false`;
  ver más abajo). ⚠️ Con `include_pdf:true` cada envío genera el PDF y, si falla, el correo no sale.
- **`conditions`** (0–20, default `[]` = dispara en toda respuesta): `{ field_id, operator, value }` con el
  vocabulario de guion bajo (`equals | not_equals | contains | not_contains | greater_than | less_than |
  greater_than_or_equal | less_than_or_equal | is_empty | is_not_empty`); `value` obligatorio salvo en
  `is_empty`/`is_not_empty`. `conditions_logic` (`AND` default | `OR`) es GLOBAL: `logical_operator` por
  condición se rechaza (si copiás condiciones creadas por la UI, quitáselo). `contains`/`not_contains` son
  ILIKE (`%` y `_` son comodines); los cuatro comparadores numéricos exigen un número. Cada `field_id` tiene
  que existir en el schema vigente y estar fuera de un repetidor; si después borrás el campo, la condición
  queda muda sin error.
- **Variables de campo en `subject`, `body_content` y `pdf_filename_template`:** si la etiqueta se repite
  (p. ej. tras «Duplicar grupo»), `{{<etiqueta>}}` trae los valores respondidos unidos con ` / `. Para
  apuntar a un campo concreto usá `{{campo:<component_id>}}` o `{{<grupo>/<etiqueta>}}` (adjuntos: sufijo
  `_link`). La respuesta de éxito trae `warnings` (no bloquea; la clave se omite si no hay avisos). Formas,
  regla y contrato completos: skill `forms-dynamo:automatizacion-forms` § Notificaciones custom y webhooks.
- **`warnings` (forms-mcp ≥1.53.67; solo QA hoy: el gateway PROD sirve 1.53.63):** `[{ variable, motivo: "ambigua"|"estandar"|"reservada", campos: [{id, label,
  grupo}], sugerencia: ["{{…}}"] }]`. Salta si `subject`, `body_content` o `pdf_filename_template` usan una variable
  que varios campos comparten o que coincide con una variable estándar/reservada. **No bloquea** la escritura. En
  `forms_update_custom_notification` se calcula solo si mandas alguno de esos tres campos. Léelo siempre tras
  crear o editar una notificación: el correo sale igual y con la variable equivocada.
- **Fechas legibles `{{<variable>|fecha_larga}}` (forms-mcp ≥1.53.65; lo resuelve el worker de notificaciones, así que funciona también en PROD; solo la mención en la descripción de la tool exige ≥1.53.65):** convierte una fecha ISO (AAAA-MM-DD) en
  «sábado 14 de noviembre» (minúsculas, sin año); cualquier otro valor sale igual que `{{<variable>}}`. Es opt-in:
  sin el sufijo la variable sale como antes.

`forms_delete_custom_notification({ notification_id, expected_name, force? })` — borrado físico e
irreversible. `expected_name` es el nombre EXACTO (leelo con `forms_list_custom_notifications`). Si alguna
plantilla de tarea la usa como `centralized_notification_id`, se rechaza listándolas salvo `force:true` (las
desvincula: vuelven a salir dos correos, el de asignación y la custom por separado); sin visibilidad sobre
TODAS las plantillas del proyecto se rechaza siempre. Para apagar sin borrar:
`forms_update_custom_notification({ is_active:false })`.

**Cuándo se encola una notificación custom:** en cada INSERT en `form_responses` del form, o sea en toda
versión nueva — también el reenvío por PK (editar = versión nueva = notificación otra vez) y las filas que
crea una regla programada (§4.13, salvo antes de `tasks_from`). NO se encola en: envíos con
`skip_notifications:true`, la carga masiva CSV, las versiones que una cascada escribe en el destino (§4.12) y
el write-back de `auto_complete`. Todo sale por el worker de la Function App, que consulta la cola cada
minuto.

```
forms_list_custom_notifications({ form_id })
→ [{ id, name, is_active, channel_type: "email"|"webhook", targets: [...],
     conditions: [...], conditions_logic, include_pdf, pdf_template_id, subject, body_content,
     pdf_filename_template, target_url? }]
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
`webhook` rechaza `targets`, `subject`, `body_content`, `pdf_template_id`, `pdf_filename_template` **e
`include_pdf` con cualquier valor** (también `false`) → `updated:false`: ahí son editables `name`,
`is_active`, `conditions` y `conditions_logic` (`target_url`/`secret_ref` no: borrala y recreala). Sin
ninguno de los diez campos editables (`name`, `targets`, `is_active`, `conditions`, `conditions_logic`,
`subject`, `body_content`, `pdf_template_id`, `pdf_filename_template`, `include_pdf`) la tool no toca
la fila (`updated:false`). `conditions` también es reemplazo completo: omitido no se toca, `[]` borra todas
y la notificación pasa a disparar en toda respuesta. La respuesta trae `previous` (los diez campos ANTES) y
`actor` (tu identidad): **no hay tabla de auditoría de escrituras en este dominio**, así que ese es el
único rastro que queda — guardalo si el cambio importa.

⚠️ **`is_active: false` puede apagar de rebote las notificaciones de TAREA** que
referencian esa fila por `centralized_notification_id` en `task_templates` (§4.2).
No es deducible desde el nombre de la tool.

Más campos editables de una notificación email (verificados en el código, 2026-10-12; `include_pdf` y
`name`, 2026-10-24):

- `subject` (1–500) y `body_content` (1–20000): **no** aceptan `null` ni `""` (un CHECK
  exige ambos en canal email). Usan el mismo motor de variables que el nombre del PDF
  (`{{form_title}}`, `{{<label_normalizado_de_un_campo>}}`).
- `pdf_template_id`: qué plantilla PDF usa; `null` explícito vuelve a la default del
  form. Se valida que sea del MISMO form. **Asignarla no activa el PDF**: eso es
  `include_pdf:true`, que puede ir en la misma llamada.
- `pdf_filename_template` (≤500): nombre de descarga del PDF; `""` se guarda como NULL
  (vuelve a `<response_id>.pdf`).
- `include_pdf` (boolean): `true` activa el PDF, `false` lo desactiva, omitido no se toca. ⚠️ Activarlo
  hace que cada envío genere el PDF y, si falla, el correo no sale (invariante del dominio): medí el
  impacto antes, como con `is_active`. Verificado en PROD (forms 1.53.12) el 2026-10-24.
- `name` (1-255, con trim): renombra; es único por form y sensible a mayúsculas; un nombre ya usado en
  el form devuelve `updated:false` sin tocar la fila. Editable también en webhook.

**Webhook, adjuntos y condiciones:**
- **Webhook:** solo a `https://*.dynamotech.co` (CHECK en DB); `secret_ref` es el nombre del
  secreto. Recibe `event:"response_submitted"` y, por cada adjunto que se registre DESPUÉS
  del envío (p. ej. por `forms_finish_attachment_upload`), un `event:"attachment_added"`
  (uno por adjunto, con las mismas condiciones). No se manda email por adjunto.
- **Variables de adjunto en el cuerpo de un email:** `{{<label_normalizado_del_campo>_link}}`
  inserta el link de los adjuntos de un campo `image_*`/`file_*` ("Sin archivo adjunto" si no
  hay).
- **Condiciones:** por MCP (`conditions`/`conditions_logic`, al crear y al editar) o desde la UI;
  vocabulario con guion bajo (vocabulario 3 de §3.9).

**Gap vigente (acotado):** el canal, `target_url` y `secret_ref` de una existente no se editan (borrala y
recreala). Un webhook con un secreto distinto de `OPS_INTAKE_TOKEN` es UI.

Diagnóstico de entrega: `forms_list_notifications({ project_id, status:
"failed", include_logs: true })` — `status` va `pending → processing → sent |
failed | retrying`; `forms_retry_notification({ notification_id, reset_attempts:
true })` para reintentar tras arreglar la causa raíz (`reset_attempts: true`
devuelve la tanda completa de reintentos; sin él, el contador de intentos queda
intacto y solo se gana UN intento más — usalo cuando arreglaste la causa raíz,
no para insistir contra un error que se va a repetir). **El reintento NO envía en el
acto**: deja la fila en `pending` con `scheduled_at = ahora` y la toma el worker en
su próxima corrida (no hay envío inmediato para nada: todo sale por el worker de la Function App, que
consulta la cola cada minuto; la mención de un "trigger de envío inmediato" en la descripción de la tool
está desactualizada). Con
`include_logs: true`, `notification_logs` es donde vive la respuesta real del
proveedor (delivered/bounced/rate_limited) y el estado de generación del PDF.

**Timeouts de webhooks: `forms_webhook_timeout_report`** (forms-mcp 1.52.17, ops #9528) [verificado en el paquete
1.53.3]. Un webhook que hizo timeout y se recuperó en el reintento queda `sent` con `error_message` vacío en
`notifications`: la huella solo vive en `notification_logs` (`forms_list_notifications` con `include_logs:true`).
Para medir la tasa: `forms_webhook_timeout_report({ project_id?, days?, since?, until? })` (`days` 1..90, default
30; `since`/`until` son fechas ISO con offset y `since` tiene que ser anterior a `until`; con `since` explícito `days`
se ignora). Denominador `webhooks_total` = notificaciones webhook DISTINTAS con `created_at` en `[since, until)` (de
cada una se miran todos los logs, aunque el reintento caiga después de `until`); numerador `with_timeout` =
notificaciones distintas con al menos un log timeout (`timeout_log_rows` cuenta las filas, aparte). `by_outcome`:
`recovered_duplicate` (el reintento recibió `duplicate:true`: el POST que hizo timeout sí creó el ticket),
`recovered_new` (el ticket lo creó el reintento), `pending_retry` (en cola), `dead_letter` (agotó intentos) y
`unclassified` (no encaja; debería ser 0). `rate` y `trigger.*` en `null` significan «no se pudo medir» (lectura
truncada o 0 filas visibles por RLS), **nunca 0**. `trigger` evalúa la regla de reapertura de #7068 (>= 1 % o algún
`recovered_duplicate`) y pide anclar `since` al despliegue de #7070 en PROD; reabrir el timeout lo decide Daniel.
Es una lectura bajo tu RLS: no devuelve destinatarios ni payloads.

### 4.5 PDF

**Tool relacionada:** `forms_copy_form` (clona plantillas PDF y notificaciones al
clonar un form, pero NO el archivo base en Storage — devuelve `pdf_storage_copies`
con lo pendiente; si viene no vacío, las plantillas de la copia apuntan a paths que
no existen: no lo trates como una clonación completa). La copia nace como **`"Copy Of <título original>"`**, en `status:"draft"` y en la misma carpeta (la
descripción de la tool dice otra cosa y está desactualizada). Renombrala con `forms_update_form` sobre el
`new_form_id`. Copia schema, `is_public`, plantillas PDF (filas) y notificaciones custom **con su
`is_active`, sus destinatarios e `include_pdf` originales**: si las notificaciones estaban activas, la copia
también las dispara. De las notificaciones NO copia `pdf_filename_template` ni el canal webhook
(`channel_type`/`target_url`/`secret_ref`): una notificación webhook se insertaría como email sin asunto ni
cuerpo, y el CHECK `custom_form_notifications_email_fields_check` haría fallar la copia entera `[inferido
del código, no probado]`. Si el original tiene un webhook, borralo antes de copiar y recrealo después. NO
copia `form_roles` (una copia privada nace sin roles), PK y política de conflicto, `form_mode`,
`has_analytics`, ventana de disponibilidad, offline, modo prueba, consentimiento, cascadas, reglas
programadas, plantillas de tarea ni recursos compartidos.

Todo form nace con una plantilla genérica default (trigger automático al
crearlo con `forms_create_form`). Las plantillas se gestionan por MCP:
`forms_list_pdf_templates`, `forms_create_pdf_template` (genérica u overlay; `overlay`
exige `pdf_storage_path`), `forms_update_pdf_template` (PATCH: `overlay_config`,
`field_visibility`, `is_active`, `is_default`, `name`) y la subida del PDF base en dos
pasos `forms_begin_pdf_template_upload` → PUT → `forms_finish_pdf_template_upload`.
No hay delete físico (baja = `is_active:false`). El contrato completo del overlay y el
playbook de diseño viven en la skill `forms-pdf-builder`.
El PDF se genera bajo demanda cuando el worker envía una notificación con `include_pdf: true`
(§4.4). El correo lleva un **link "Abrir PDF"** con token, no un archivo adjunto. **Si el PDF falla, el
correo no sale** (invariante del producto): la notificación vuelve a `pending` para reintentar y, agotados los
intentos, queda `failed`; `forms_list_notifications({ include_logs:true })` muestra el estado de
generación del PDF en el log. Si el renderer no está disponible, se reagenda sin gastar intento. No hay tool
para generar un PDF suelto; en la UI, "Gestión de notificaciones" tiene un botón "Abrir PDF" a demanda.

### 4.6 Storage / adjuntos (para respuestas ya enviadas)

**Tools:** `forms_begin_attachment_upload` + `forms_finish_attachment_upload`
(recomendada por defecto para cualquier archivo que no sea trivialmente chico),
`forms_submit_attachment` (solo archivos triviales). **`forms_submit_attachment` no corrompe
bytes**: su límite es que el agente tiene que **emitir** el archivo entero como base64 dentro
de la tool-call, lo cual es lento y frágil fuera de archivos triviales. Exige `content_sha256`
si el base64 supera 512 caracteres (`INTEGRITY_REQUIRED`); errores `BASE64_INVALID` y
`SHA256_MISMATCH`; límite 50 MB. `.html`/`.htm`/`.md` se normalizan a `text/plain`
(`mime_type_normalized:true`) y un `text/html` explícito se rechaza. Con salida a
`*.blob.core.windows.net` usá begin/finish; sin ella, `forms_request_attachment_upload`.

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
fila YA existen; lo único que falló fue emitir la URL de verificación. Reintentar con el
MISMO `storage_path` es idempotente (no duplica); un `storage_path` que ya pertenece a OTRA
respuesta da `ATTACHMENT_PATH_CONFLICT`.

**`purpose: "attachment"` también escribe `response_data`.** El finish deja en
`response_data[original_field_id]` el objeto `{"files":["<public_url>"]}` (reemplaza en
`*_single`, acumula con deduplicación en `*_multiple`). Es un no-op silencioso — pero la
fila de adjunto SÍ se crea — si el campo es `signature`/`biometric`, no está en el schema
vigente o ya es un array de repetidor.

**Editar por PK:** al reenviar una respuesta por PK sin re-subir, los adjuntos existentes
pasan solos a la versión nueva (las filas de `form_attachments` se re-apuntan): no hay que
re-subirlos.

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
expectativas realistas o para diagnosticar un rechazo de upload del flujo de arriba:

| Container | Tamaño máx. | Mime types | Usado por |
|---|---|---|---|
| `formattachments` | 50 MB | `image/jpeg`, `image/png`, `text/csv`, `application/pdf`, `text/plain`, `text/markdown`, docx, xlsx | `image_single/multiple`, `file_single/multiple`, `signature`, biometría — adjuntos de respuestas |
| `form-content-images` | 5 MB | `image/jpeg`, `image/png`, `image/gif`, `image/webp`, `image/svg+xml`, `application/pdf` | Imágenes embebidas en `info_text` + el archivo de `link_required` |
| `form-pdf-templates` | (sin tope declarado) | `application/pdf` | Archivo base de una plantilla PDF overlay |

`text/html` está deliberadamente FUERA de las tres allowlists. `text/markdown` existe
solo para clientes no-browser (el MCP): el frontend normaliza sus `.md` a
`text/plain` antes de subir.

Un `file_multiple`/`image_multiple` con extensiones en `acceptedFileTypes` cuyo MIME está
fuera de esta lista (o `maxFiles`/tamaño que la excede) no falla al diseñar el schema —
falla recién al subir, con **HTTP 400** y el motivo en el cuerpo (no 413/415), que el
flujo de arriba no traduce por vos. Recordá que `acceptedFileTypes` lleva extensiones con
punto, no MIME (§3.3).

**Prueba de upload (`ATTACHMENT_UPLOAD_UNPROVEN`).** Con el kill-switch
`forms_runtime_flags.attachment_upload_proof_enforcement` encendido (estado en PROD no verificado), todo
INSERT en `form_attachments` sin prueba de subida —un grant del SAS que emitió la Function App, un ticket
o un link redimido— falla con `ATTACHMENT_UPLOAD_UNPROVEN` (`42501`) y aborta la transacción entera. Las
tools `forms_begin/finish_attachment_upload` cumplen; un cliente M2M propio que sube el blob por otra vía,
o que re-registra blobs de antes del ledger, no (§4.14).

**Vigencia (TTL) de los links públicos de adjuntos (forms-mcp ≥1.53.40; descripciones de las tools en `forms-dynamo` `main`).**
El link `/public/attachment/<token>` (correo `{{<campo>_link}}` e ícono del adjunto en el PDF) usa UN token por adjunto,
y su vigencia por defecto son **30 días**. Jerarquía: valor del **proyecto** (aunque sea menor) > valor de la
**organización** > 30 días.
- `forms_get_attachment_link_ttl({project_id})`: vigencia efectiva `{ttl_days, source: "project"|"organization"|"default",
  is_default, project_ttl_days, organization_ttl_days, updated_at}`. Gate: admin del proyecto o global admin.
- `forms_set_attachment_link_ttl({project_id, ttl_days})`: 1..1096 días; `ttl_days: null` borra el valor propio y el
  proyecto vuelve a heredar. Mismo gate. Fuera de rango: `22023`; sin permiso o proyecto inexistente: `42501` (mismo error).
- `forms_get_org_attachment_link_ttl({organization_id})` y `forms_set_org_attachment_link_ttl({organization_id,
  ttl_days})`: nivel organización (`overridden_projects` = cuántos proyectos tienen valor propio y no la siguen).
  **Solo global admin**: ser admin de todos los proyectos de la organización no alcanza.
- Aplica desde el **siguiente** envío o render. **NO acorta** links ya entregados (el minteo usa el mayor entre el
  vencimiento actual y el nuevo): para cortar uno ya entregado usa `forms_revoke_attachment_tokens` (irreversible
  para los links entregados). Los PDFs generados antes de que el PDF imprimiera el token conservan su link SAS de ~7
  días. La UI equivalente está en Dynamo Auth (global admin). Falta un ejemplo verificado en QA con una organización
  sintética: pruébalo antes de prometerle una vigencia a un cliente.

**Diagnóstico de envíos y adjuntos (lecturas):** `forms_submit_incidents({ project_id | form_id, from?, to?,
class?, stage?, limit? })` une lo que reporta el navegador, lo que rechaza el servidor y lo que rechaza el MCP
para cada envío fallido (pese al nombre, no escribe; nunca devuelve datos ni PII; la ingesta tarda 1–5 min;
ventana máxima 90 días; forms-mcp ≥1.53.41 suma las columnas `uploadPhase` (`sas` pedido del SAS, `put` PUT al
blob, `link` enlace post-guardado), `fileSizeBucket` (`lt1mb|1to5mb|5to20mb|gt20mb`), `fileKind`, `networkType`,
`networkEffective` y `online` —solo las trae el navegador; `networkType`/`networkEffective` son best-effort y salen
`unknown` en iOS/Safari—. En `main` además `cascadeRuleId` (la regla de cascada que rechazó; únelo con
`forms_list_cascade_rules`) y `userId`, que con `source=browser` lo declara el cliente y NO está verificado). `forms_orphan_attachments({ form_id, … })` muestra adjuntos que el janitor diario
borró sin quedar asociados a una respuesta (hoy, sobre todo la cola offline). Ambas exigen admin del
proyecto o global.

**Sin superficie de agente:** exportar el CSV de respuestas (§4.9). La alternativa es
`forms_list_form_responses` paginado.

### 4.7 Analytics

**Tool (lado Forms):** `forms_set_form_analytics(form_id, enabled)` — UPDATE directo al flag
`forms.has_analytics` (RLS: admin o `forms-management`), sin RPC. Es la llave de todo lo demás: Analytics
solo crea dashboards, adjunta datasets y normaliza respuestas de forms con el flag en `true`. Los
dashboards se construyen con las tools `analytics_*` (skill `analytics-builder`), no desde acá.

**Qué habilita y qué apaga el flag** (todo vive en analytics-dynamo):
- Encendido: `analytics_create_dashboard`/`analytics_create_additional_dashboard` y
  `analytics_attach_dataset` aceptan el form (además exigen que quien llama sea admin o tenga un rol del
  form, `form_roles`); `analytics_list_analytics_forms` lo lista; el normalizador (cada 5 min) procesa sus
  respuestas.
- Apagado: **no borra nada**, pero oculta de inmediato los dashboards del form en
  `analytics_list_dashboards`, impide crear dashboards o adjuntarlo como dataset y congela la
  normalización. `[inferido, no verificado]`: al re-encender, si el form ya tenía filas normalizadas solo se
  reprocesa la ventana reciente; las respuestas creadas mientras estuvo apagado pueden quedar sin
  normalizar.
- `forms_copy_form` no copia el flag (la copia nace con `has_analytics:false`).

**Analytics lee TAREAS** (`query.source:"tasks"`). Un tablero puede listar las tareas que generan tus
plantillas (§4.2), con columnas propias (`task_id, status, priority, due_date, created_at, completed_at,
is_overdue, assigned_email, assigned_role, source_form_id, template_id`) y con campos "heredados" del acta
que las originó, resueltos en tiempo de consulta (no se copian a `tasks`). Para que funcione, lo que
construís en Forms tiene que cumplir:
1. La plantilla de tarea está **activa** y su `inheritance_mapping` tiene las claves que se quieren
   mostrar. Cada columna heredada del tablero se pide por la CLAVE de `inheritance_mapping` (el field_id
   del form DESTINO), no por el `sourceFieldId` ni por un nombre semántico. Analytics las descubre con
   `analytics_list_task_template_fields(project_id)` (filas `template_id, source_form_id, target_form_id,
   target_field_id, source_field_id, is_editable`).
2. El form **ORIGEN** de la plantilla (el "acta") tiene `has_analytics:true` y el tablero está creado sobre
   ese form o lo tiene adjunto como dataset: el motor solo devuelve tareas activas cuyo `source_form_id`
   está entre los forms del tablero, y los heredados se leen de las respuestas normalizadas del acta. Un
   tablero sobre otro form del mismo proyecto no ve esas tareas.
3. Un heredado dentro de un repetidor solo toma la primera instancia.

Del lado de Analytics (skill `analytics-builder`): componente `data-table` con `spec_version:"2.0"`,
`query.source:"tasks"`, `inherited_columns` (≤8), `group_by` (1..4, con la pseudo-columna `count`),
`filters` sin `gte`/`lte`, `limit` 1..2000. Las tareas no responden a la barra de filtros ni al
cross-filter, nunca se cachean y nunca se sirven por link público. No consumen cupo de datasets (4) ni de
relaciones (3).

**Límites de las tareas en Analytics** (verificados 2026-10-12; no verificado que un tablero real los
sufra):
- **`assigned_email` sale vacío para tareas de usuarios internos.** El trigger lo deja NULL cuando el
  destinatario es un usuario (estático, campo `user` o un email que coincide con un miembro del
  proyecto) y Analytics proyecta la columna cruda; `assigned_to` existe en la vista de Forms pero no está en
  el vocabulario de Analytics. Efecto: "tareas vencidas por responsable" solo funciona con destinatarios
  externos o pools por rol (`assigned_role`).
- **Con una plantilla `group_by` (§4.2), una fila de tarea representa N respuestas.** Los
  `inherited_columns` salen de `source_form_response_id` (el primer miembro del grupo), el `count` cuenta
  grupos y no respuestas, y aparecen tareas `Rechazado` cuando la versión nueva de un miembro reabrió el
  grupo. `group_key` y los miembros del grupo no se exponen.
- **`title` no se proyecta**: un `title_template` no se ve en Analytics. `start_date` tampoco.

**Acoples Forms → Analytics que no son el flag:**
- Los **roles de Forms** son el único principal de grupo de Analytics: los grants de dashboard por rol y la
  herencia `inherit_form_roles` usan `public.roles`/`form_roles`. Borrar un rol con
  `forms_delete_project_role` revoca en silencio sus grants de dashboards (FK `ON DELETE CASCADE`, §4.9).
- `forms_delete_form` borra en cascada los dashboards del form, sus datasets y sus valores normalizados.
- Lo que crean las reglas programadas (§4.13) y las cascadas (§4.12) se ve en Analytics como cualquier
  respuesta; las tareas que nacen de esas filas, por `source:"tasks"`.

#### 4.7.1 Form de movimientos de inventario (ingresos/ajustes) para un saldo en Analytics

Cuando el cliente quiere ver la existencia por elemento y talla (Σ ingresos − Σ entregas), el form de
Entrega ya existe (uno o dos repetidores con elemento, talla y cantidad) y falta el de **Ingresos**. El
widget del saldo se arma en `analytics-builder` §4.12: no copies acá su gramática. Del lado de Forms:

- **Un elemento y una talla por registro**, a grano respuesta, **sin repetidor**. En un mismo widget, el
  primario y cada miembro del `union` van a un solo grano (respuesta, o un mismo repetidor), y es la forma
  decidida para el primer caso real (D27 de ACCIONE). Un ingreso de 3 elementos son 3 respuestas.
- **`elem`**: `select` con `dataSource` al **mismo** recurso compartido y el **mismo** `valueField` que el
  elemento de la Entrega (§4.1). **`talla`**: exactamente las mismas opciones (las mismas **llaves**) que
  la talla de la Entrega. El cruce entre los dos forms es por texto: una llave distinta (`"m"` vs `"M"`,
  otro `valueField`) abre una fila o columna aparte en el saldo.
- **`cant`**: `number` (§3.8). El ajuste negativo (merma, conteo físico menor) se registra como cantidad
  negativa: el motor suma el valor sin tipo de movimiento. Verificado en QA el 2026-11-20 (#19284): un
  `number` sin `minValue` aceptó `-2` y el saldo de esa celda bajó en 2. Con `minValue` ≥ 0 el ajuste
  negativo lo rechaza el servidor (§3.8): no lo declares en `cant`.
- **Saldo inicial = el primer ingreso con el conteo físico.** Sin él, el saldo arranca negativo con la
  primera entrega.
- **`forms_set_form_analytics` en los dos forms** (Ingresos y Entrega). `forms_copy_form` no copia el flag.
- **El form de Entrega no cambia.** Sus repetidores se leen tal cual; mantener **obligatorio** el elemento
  evita la fila `__null__` (entregas sin elemento) en el saldo.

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

El gate de `forms_set_form_consent_config` es ESTRICTO: global-admin o project-admin + entitlement, **sin**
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

⚠️ **Envío por MCP sobre un form con consentimiento configurado.** Las tools `forms_submit_*` no aceptan
`p_consent` ni pueden registrar el consentimiento del titular (la evidencia solo la pone el borde HTTP). Si
la configuración tiene al menos una finalidad `nature: "necesaria"`, un envío por MCP sin
`skip_notifications` no deja `consent_record` y el trigger lo rechaza al confirmar con `CONSENT_REQUIRED`
(`42501`) `[inferido del código, no probado en vivo]`. Para cargas administradas:
`forms_record_client_attestation` vigente + `skip_notifications:true` (global-admin). Para probar el form
tal como lo vive el titular, usá la UI.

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

- Un **no-admin** puede ENVIAR un form privado solo si comparte AL MENOS un rol entre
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
- **Crear un rol asigna automáticamente a todos los project-admins actuales** (trigger); un admin
  promovido después no recibe los roles que ya existían. Esas membresías automáticas no cuentan para "rol
  en uso".
- **Borrar un rol revoca en silencio sus grants de dashboards en Analytics**: los grants por rol y la
  herencia `inherit_form_roles` son el único acceso por grupo de Analytics (§4.7). Antes de borrar, revisá
  `analytics_list_dashboard_principals`.
- **Qué abre cada menú delegado:** `forms-management` gestiona forms, carpetas, `form_roles`, recursos
  compartidos (salvo crearlos), PDF y notificaciones, lee todas las respuestas y desactiva;
  `tasks-management` gestiona tareas y lee todas las respuestas; `task-templates` gestiona plantillas;
  `notifications-management` gestiona notificaciones y PDF; `shared-resources` edita filas de recursos por
  RLS pero no abre las tools MCP de recursos.

**Un form privado sin `form_roles` solo lo pueden ENVIAR global-admin, project-admin y el asignado directo
de una tarea sobre ese form** (UI, `forms_submit_private_response` y sync offline usan el mismo gate,
`public.user_has_form_access`, migración `20260917120000_form_responses_object_gate.sql`, #3770): ya NO
acepta a cualquier miembro del proyecto. **La definición del form no es secreta:** cualquier miembro del
proyecto con la app `forms` lee el `schema` (`forms_get_form`, data plane) tenga o no roles; que la lista
operativa de la UI lo oculte es solo UX. No pongas datos sensibles en el schema (labels, `content`,
opciones). Un miembro del pool de un rol con tarea pendiente responde por la tarea
(`forms_submit_task_response`), no por el form directo. Si no-admins deben diligenciarlo, asigná el rol con
`forms_set_form_role` (rol exigido por el form) y `forms_set_user_role` (rol a cada usuario). Sin eso, solo lo
envían los admins y los asignados de tarea.
Cuando termines de construir un form privado, avisá qué roles dejaste asignados (o que no
asignaste ninguno).

**Nivel de Respuestas y export.** `forms_set_responses_level` decide qué ve cada usuario en
`forms_list_form_responses` (`none` = solo lo propio). El export CSV de respuestas es solo
admin, sin delegación, con un máximo de 100 ids por llamada, y **no tiene tool MCP**.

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
  `calculation`, `conditional` y `age`** son auto-calculados y su `hidden` se ignora. O
  sea: un `conditional` oculto (R1) SÍ es un controlador válido de blocking rule;
  un `info_text` oculto NO lo es nunca. Es la diferencia práctica más importante
  entre las dos formas de armar un flag.
- `showWhen` usa el vocabulario 1 de §3.9 (los 10 operadores de `conditionalDisplay`),
  no el de `conditional`.
- Con un controlador DENTRO de un repetidor, el evaluador recibe un `instanceIndex`
  opcional; sin índice, el array se evalúa como multi-select (`some`). `[no verificado en
  vivo]`: el comportamiento real no se midió; evitá controladores dentro de repetidores en
  una regla crítica.
- Es validación **cliente-only**: se evalúa en el browser al renderizar, sin
  contraparte server-side (cero referencias en las migraciones). Un envío por
  `forms_submit_*` NO la aplica (§0). Para una regla verdaderamente crítica (no solo UX),
  avisá que hace falta replicarla en el backend — esta skill no cubre esa vía.
- No confundir con `conditionalDisplay` (oculta/muestra UN campo o grupo) ni con
  `conditional` (§3.9, calcula un valor) — `blockingRules` es la única de las
  tres que puede impedir el envío.

### 4.11 Compatibilidad offline (si el form va a usarse en campo sin red)

`offline_enabled` se escribe con `forms_set_form_flags` (desde 1.53; antes lo activaba un admin
desde la UI, ver más abajo). La decisión de si el form PUEDE ser offline se toma al diseñar
el schema, así que te toca a vos:

- **El único tipo que hoy bloquea offline es `link_required`**
  (`OFFLINE_INCOMPATIBLE_TYPES` en `src/utils/offlineCompatibilityUtils.ts`). Basta
  UN componente de ese tipo para que el form entero no pueda marcarse offline.
- Todo el resto del catálogo funciona offline, incluidos `signature` (canvas local),
  `image_*`/`file_*`, `biometric` (modelos ya empaquetados), `georeference` en lectura —
  mide contra el maestro precacheado y el servidor revalida al
  sincronizar, §3.13.2— y los lookups por
  `shared_resource` (se pre-descargan con el form). `location` funciona pero **sin
  mapa** — el GPS del navegador anda offline, los tiles de Leaflet no se cachean.
- **`pk_prefill_enabled` NO funciona offline**: el sistema offline solo soporta el
  modo de llenado normal. Si el pedido arma un maestro con prefill (R10) Y pide que
  ese mismo form principal funcione offline, **avisá el conflicto** en vez de
  activar las dos cosas.
- **Offline solo existe en forms PRIVADOS** (marcar un form público apaga `offline_enabled`
  y el toggle queda bloqueado) y **no cubre el diligenciamiento de TAREAS**
  (`TaskFormView`). Los borradores automáticos de respuesta tienen la misma restricción:
  solo forms privados, sin tarea, sin preview.
- Cambiar el schema de un form ya descargado no llega solo a los dispositivos: los
  componentes nuevos "no se renderizan" offline hasta que el cliente refresque el
  schema cacheado. Tenelo en cuenta antes de prometer un cambio urgente en campo.

**`forms_set_form_flags({ form_id, offline_enabled?, test_mode_enabled? })`** (desde 1.53) [verificado en el paquete
1.53.3]. Mandá al menos uno de los dos flags (sin ninguno no se toca el form: `updated:false`). Es un UPDATE directo
gateado por RLS —no pasa por la RPC de `forms_update_form`, porque estos campos no están en su whitelist—, con el
mismo permiso que la pantalla de edición: admin del proyecto, o menú delegado `forms-management`, con la app
forms habilitada en el proyecto.
- **Encender offline se valida antes de escribir**, con las reglas de la UI: se rechaza si el form es público
  (offline solo aplica a forms privados; pasalo primero a privado con `forms_update_form`) o si tiene componentes
  `link_required` en el primer nivel del schema (la respuesta trae `incompatible_components`). El `UPDATE` lleva
  `is_public=false` en el WHERE, así que «lo hicieron público entre el SELECT y el UPDATE» tampoco pasa. Apagar
  offline nunca se valida.
- **Es todo o nada:** si mandás los dos flags y el de offline se rechaza, no se escribe ninguno.
- `test_mode_enabled:true` marca las respuestas nuevas como prueba y relaja la obligatoriedad de los campos en las
  vistas privada y de tarea: **apagalo antes de salir a producción**. Leé el estado con `forms_get_form` o `forms_list_forms`.

### 4.12 Cascadas entre formularios (`forms_set_cascade_rule`)

[verificado en el código, 2026-10-12] Cuando se guarda una respuesta VIVA del form origen que cumple
`when` (misma forma que `conditionalDisplay`), el servidor **versiona** (edición con historia, no UPDATE en
sitio) cada respuesta viva del form destino enlazada por `link` que cumple `target_filter`, aplicando
`set`. Es la pieza para "cuando pase X en el form A, actualizá el registro del form B" (retiros, cambios
de estado, alta/baja en cascada) — algo que una plantilla de tarea no hace. Con `on_match:"reject"` la
regla es en cambio una **guarda**: no escribe nada y rechaza el guardado del origen si encuentra
coincidencias.

- **`link`**: `{ target_field_id, source: "logical_pk" | { field_id } | "task_source" }` — el campo del
  destino se compara contra la PK lógica del origen (`"logical_pk"`, el caso típico), contra otro campo del
  origen (`{ field_id }`) o contra la respuesta de la que nació la tarea (`"task_source"`, detalle abajo).
- **`set`**: `[{ field_id, value }]`, con `value` = `{ static }` | `{ source_field }` |
  `{ source_date_part: { field_id, part: "month"|"year" } }` | `{ today: true }` (detalle abajo). **No**
  puede tocar la PK del destino, un `calculation`/`conditional`/`age` ni un `info_text` (`22023`).
- Sin cadenas: un destino habilitado no puede ser origen de otra regla habilitada.
- **Fail-closed:** si la cascada no puede versionar una fila destino, se **rechaza el guardado del
  origen** entero.
- ⚠️ **Al CREAR, `enabled` omitido = `true`**: la regla actúa en el próximo guardado del origen. Patrón
  seguro: crear con `enabled:false` explícito → `forms_preview_cascade({ rule_id, source_response_id,
  include_diff:true })` sobre 2–3 casos reales → habilitar. `forms_list_cascade_log` muestra después qué
  filas versionó.
- Un campo del destino marcado `systemManaged` (§3.9.2) solo lo escriben las cascadas y las reglas
  programadas: un envío humano que lo cambie se rechaza.
- **Forma real de los parámetros** (`forms_set_cascade_rule`):
  - `when = { conditions: [{ controlledBy, showWhen, value }], conditionsLogic }` (vocabulario 1 de
    §3.9). Con `on_match:"apply"` (default) **exige al menos una condición válida**: vacío,
    `{conditions:[]}` o un operador desconocido → `22023` (también al editar, sobre el `when` efectivo).
  - `on_match: "apply" | "reject"`. Con `"reject"` la regla es una **guarda**: si tras `link` +
    `target_filter` hay ≥1 fila que coincide, el guardado del origen se rechaza (`22023`, nombra la regla)
    antes de escribir nada; `set` es opcional y el destino no necesita PK. Una guarda que se evalúa en
    cada guardado usa `when: { always: true }` (solo con `reject`, excluyente con condiciones).
  - `require_target: true`: si el `link` no encuentra NINGUNA fila viva en el destino (o la llave viene
    vacía), el guardado del origen se rechaza.
  - `link.source: "task_source"`: el origen es el form de una TAREA y la regla actúa sobre la respuesta
    del destino de la que nació esa tarea (`tasks.source_form_response_id`); exige una plantilla de tarea
    que vaya del destino de la regla al origen, y sin tarea en curso no hace nada.
    `forms_preview_cascade` siempre da 0 coincidencias en estas reglas.
  - `target_filter = { conditions: [{ field_id, op, value }], logic } | null`, con `value` = `{ static }` |
    `{ source_field, part?: "year"|"month" }` | `{ submitter: true }` (quien envía: solo ops
    `equals`/`not-equals` sobre un campo `user` del destino; sin usuario → `42501`). `op` acepta además
    `in-source-list` (el valor del destino está en una lista —checkbox o selección múltiple— del origen;
    lista vacía = nadie coincide). Patrón "solo el responsable que envía": `target_filter` campo-user
    `not-equals {submitter:true}` + `on_match:"reject"`. `greater-than`/`less-than` leen un `currency` formateado
    («COP 75.000» se compara como 75000; #11539, nota de monedas en §4.13): antes ese valor no se podía leer y
    el filtro excluía la fila destino sin dejar rastro.
  - `{ today: true }` en `set`: fecha Bogotá del envío; solo en campos `date`; con el interruptor
    `CASCADE_TODAY_ENABLED` apagado se rechaza guardar la regla y también el envío del origen.
  - `target_label_field_id` es recomendado: es el texto del mensaje de rechazo (sin él, mensaje genérico;
    nunca la PK).
  - **`reject_message`** (forms-mcp ≥1.53.63, #16540; solo reglas `on_match:"reject"`): texto fijo que ve quien envía en
    lugar del mensaje estándar «No se pudo guardar: la regla «…» rechaza este envío.». Sin interpolación ni datos
    del envío, 1..200 caracteres, una línea (sin saltos ni caracteres de control); `""` lo borra; con `apply` se
    rechaza, y si la regla pasa a `apply` el mensaje se borra solo. `{ id, reject_message }` sin más cambia solo el
    mensaje. Viaja por una RPC aparte (`forms_admin_set_cascade_reject_message`): si la segunda escritura falla, el
    error dice qué quedó guardado. `forms_list_cascade_rules` lo devuelve (`null` = mensaje estándar).
  - Con `id` (edición parcial), lo que no mandás se conserva y la regla **nunca** se re-habilita sola.
    `{ id, enabled:false }` sin otro campo deshabilita siempre, aunque la config vieja ya no valide. Para
    borrar el filtro hay que mandar `target_filter: {}` (omitirlo no lo borra). Cambiar
    `project_id`/`source_form_id`/`target_form_id` con `id` da `42501`.
  - `forms_preview_cascade` acepta reglas deshabilitadas (`rule_id`) y exige admin del proyecto o
    `forms-management` siempre, con o sin `include_diff` (desde 2026-10-10). Un `22023` en el preview
    significa que el envío real se rechazaría.
- **Validaciones de la RPC** (`forms_admin_set_cascade_rule`, la misma por UI y por MCP): rechaza
  llaves de tipos incompatibles, `source:"logical_pk"` en un origen sin PK, `part` desde un
  campo que no es `date`, un valor fijo del `set` fuera de las `options` de un radio/select, y
  **habilitar** una regla `apply` con un destino sin PK.
- **Efectos:** solo dispara en el INSERT de una respuesta viva. La versión que la cascada escribe
  en el destino NO dispara notificaciones ni plantillas de tarea del destino (la del origen sí
  sale), y una fila nacida de cascada no dispara otra.
- Las cascadas también se configuran desde la UI (tab Cascadas).

### 4.13 Reglas programadas — motor M1 ("formularios automáticos")

[verificado en el código, 2026-10-12] Es lo que en negocio se llama **"formularios automáticos"**:
respuestas que nacen solas en un form, o versiones nuevas de un registro, cuando vence una fecha (caso de
origen: cobros mensuales). En el código es el motor M1 (tabla `form_schedule_rules`); no existe otro
mecanismo de Forms con ese nombre. No lo confundas con las plantillas de tarea (§4.2: crean TAREAS al
enviar), las cascadas (§4.12: versionan otro form al enviar) ni con `auto_complete` (cierra tareas por
pagos). **No tiene UI: se configura solo por MCP.**

⚠️ **No lo confundas con las automatizaciones de ops.** `ops_automation_*` (`ops_automation_list`,
`ops_automation_set`, `ops_automation_run`, …) son del board de ops: publican el plan del cliente y mandan
el correo semanal del planner, sin ninguna relación con Forms. Y su default es el **opuesto**: una
automatización de ops nace **apagada** ("New automations start OFF"); una regla M1 o una cascada creada sin
`enabled` nace **habilitada**. Si el pedido dice "automatizá X" o "formularios automáticos", confirmá qué
producto es antes de llamar nada: `forms_set_schedule_rule` (Forms) o `ops_automation_set` (planner de ops).
Aplicar el default de uno al otro deja apagado lo que creías encendido o, peor, enciende una regla que manda
correos o crea tareas reales.

**Tools:** `forms_set_schedule_rule` (crea/edita), `forms_run_schedule_rules` (corrida manual, `dry_run:true`
por default), `forms_void_schedule_occurrence` (anula una ocurrencia para que se regenere),
`forms_list_schedule_rules` (cualquier miembro con la app), `forms_list_schedule_runs` y
`forms_list_schedule_occurrences` (admin o `forms-management`). Escribir: admin del proyecto o
`forms-management`.

`forms_list_schedule_runs` (desde #11679, forms-mcp 1.53) acepta el filtro `origin` (`cron | manual | submit | chain |
closing`) y cada fila trae: `origin` (NULL = fila anterior a #11679, sin distinguir), `duration_ms` (en `submit`,
`chain` y `closing`: ms dentro del guardado o de la corrida de cierre; sin PII), `chain_depth` (0 = el guardado,
1–4 = eslabón encadenado, 5 = fila de corte por tope), `parent_run_id` (la corrida que creó el registro que disparó
el eslabón; de mejor esfuerzo: puede no tener fila) y `source_response_id` (uuid de la respuesta que disparó la regla,
sin PII). Una corrida por guardado solo deja fila cuando hubo novedad (creó, anuló, revivió) o un error. En una regla
`once`, cada elemento de `errors` de una fila de corte o de error trae `fecha` (la de la ocurrencia que no se creó;
informativa). **Toda fila de HOY con `origin` `submit` o `chain` y un error que no sea un aviso del motor** (lookup
con 0 o 2+ coincidencias, día de la semana inválido, fecha única inválida o ausente, más de 200 co-titulares)
**puede ser una pérdida** aunque la fecha sea futura o la regla tenga `catchup_days >= 1`: un descendiente suyo con
`catchup_days = 0` no llegó a correr y no deja fila. Esas filas las atiende sola la corrida de cierre (abajo), salvo en
las reglas cuyo form destino tiene notificaciones activas.

**Cuándo corre** [verificado en el paquete 1.53.3 y en la migración `20261122000000` de forms-dynamo, #11679;
cada corrida deja su `origin` en `forms_list_schedule_runs`]:
- **Al guardar** (`origin:"submit"`; `"chain"` para los eslabones encadenados): una regla con `cadence.on_submit:true`
  corre TAMBIÉN para el registro recién guardado, en el MISMO guardado («Disparo por envío», abajo). Opt-in por regla.
- **Job diario** `forms-run-schedule-rules-daily`, 10:00 UTC (05:00 Bogotá), `origin:"cron"`: todas las reglas
  habilitadas, en orden de cadena. Es la red de seguridad y la que mueve lo que depende del reloj.
- **Corrida de cierre** `forms-run-schedule-rules-closing`, 04:30 UTC (23:30 Bogotá), `origin:"closing"`: solo las
  `weekly`/`once` habilitadas de todos los proyectos, con la fecha de HOY, en orden de cadena; crea lo del día que no
  nació al guardar (idempotente: lo que ya existe da `exists`). **No corre las reglas cuyo form destino tiene
  notificaciones custom activas** (email o webhook; las notificaciones de asignación de tarea no cuentan como «avisa»;
  fail-closed: si el chequeo falla, o si RLS filtra `custom_form_notifications` para el rol del job, tampoco corre), para
  que una carga con `skip_notifications` / Excel nunca mande el aviso a las 23:30; esas reglas dejan una fila «regla que
  avisa: el cierre no la corre». Deja UNA fila por regla y por noche, aunque no haya creado nada.
- **Corrida manual** (`forms_run_schedule_rules`, `origin:"manual"`): ver «Probar y operar».
- **Ya no existe** el job `forms-run-schedule-rules-calendar` de cada 10 minutos: #11679 lo retiró
  (`cron.unschedule`). Una regla de calendario nueva ya no «empieza a escribir en minutos»: escribe al guardar (con
  `on_submit`), a las 23:30 o a las 05:00.
- Tope: 1000 ocurrencias realmente nuevas por regla y corrida; lo que falte sale en la corrida siguiente (la de cierre
  repite la pasada de una regla mientras quede incompleta por ese tope). Una regla que falla no frena a las demás.

**Cadencias (`cadence.type`) — lista blanca de claves por tipo (una clave desconocida da `22023`):**

| Tipo | Genera | Claves |
|---|---|---|
| `rolling_months` / `rolling_days` | ancla del registro + k·`every` meses/días (`every` > 0) | `every, first_k, anchor_field_id, anchor_override_field_id, anchor_fallback_field_id, until_field_id, until_inclusive, until_required_filter, override_skip_open_cycle, align_weekday`, y `horizon` (solo `rolling_months`; `rolling_days` lo rechaza) |
| `calendar_month` | día `day` (1..28) de cada mes; `months` opcional (1..12) | `day, months, first_k, horizon` |
| `reconcile_sweep` | sin ocurrencias: barre y corrige un valor | `period_field_id, compare_field_id, first_k` |
| `weekly` | una ocurrencia por fecha de la ventana cuyo día coincide con `weekday_field_id` (lunes..domingo o 1..7) | `weekday_field_id, lookahead_days, catchup_days, offset_days, reconcile_future` |
| `once` | una ocurrencia en la fecha de `date_field_id` si cae en la ventana | `date_field_id, lookahead_days, catchup_days, offset_days, reconcile_future` |

- **Calendario (`weekly`/`once`):** exigen `starts_on` y `action.type:"create"`. Ventana =
  `[max(starts_on, hoy − catchup_days), hoy + lookahead_days]` (enteros 0..60, default 0 = sin catch-up).
  `offset_days` (−60..60) corre la fecha de la ocurrencia. `reconcile_future: { status_field_id,
  live_value, void_value, max_void_per_run? }` (exige destino con PK y `lookahead_days ≥ 1`) anula las
  entradas futuras que ya no se esperan y revive las que vuelven. `action.for_each: { field_id }` crea una
  fila por elemento de una lista (máx. 200; el ítem de la PK del destino lleva `{"each":true}`).
- `cadence.on_submit` (booleano) vale además en `rolling_*`, `calendar_month`, `weekly` y `once`: ver «Disparo por
  envío» abajo. `cadence.horizon` + `action.vigente_field_id`: ver «Generar hasta fin de año».
- `align_weekday` (solo `rolling_days` con `every:7`), el lookup encadenado `{"resolved":"<field_id>"}` y
  `{"run_date":true}` dependen del interruptor `FORMS_SCHEDULE_M1_EXT_ENABLED`: apagado, no se guardan y las
  reglas que los usan no corren (lo dice `errors`).

**Disparo por envío (`cadence.on_submit`, #11679)** [verificado en el paquete 1.53.3 y en la migración]:
- `cadence.on_submit` (booleano JSON; ausente o `false` = la regla corre solo en las corridas de arriba) hace que la
  regla corra TAMBIÉN para el registro recién guardado, **en el MISMO guardado** (trigger de base): las ocurrencias
  de un registro nuevo (su primer cobro, su agenda) existen apenas el usuario guarda, sin esperar a las 05:00. Vale en
  `rolling_months`, `rolling_days`, `calendar_month`, `weekly` y `once` (`reconcile_sweep` lo rechaza) y SOLO con
  `action.type:"create"`, un `action.target_form_id` distinto del form origen y un form origen NO público (`22023` si
  no). Procesa solo ESE candidato; en `weekly`/`once` con `reconcile_future` recalcula lo futuro solo de sus entradas
  y cuida a los co-titulares que comparten la entrada (más de 200: no anula nada y avisa).
- **No dispara** con cargas administradas (`skip_notifications`, también el de la ruta M2M; carga por Excel;
  `app.schedule_on_submit = off` en SQL), con envíos anónimos a un form público (ni con las cascadas de esos envíos), ni
  cuando una respuesta se desactiva o reactiva por UPDATE (eso lo cubre la corrida diaria). **Sí dispara** con una versión
  nacida de una cascada (reingreso, retiro) cuando el envío original no era una carga.
- **Encadenado:** lo que crea una regla `on_submit` al guardar dispara, en el MISMO guardado, las reglas `on_submit`
  cuyo form origen es el form escrito, hasta 4 saltos. Se corta si la regla ya corrió en esa cadena sobre OTRO
  registro o pasadas 40 corridas encadenadas con trabajo real. Cada eslabón es independiente: un error nunca impide
  guardar ni deshace lo del eslabón anterior. Dentro de cada salto corren primero las reglas que escriben la fuente de
  otras (el **orden de cadena**, el mismo de la corrida diaria y de la manual; las reglas que forman un ciclo se
  ordenan como un bloque). Una regla sin nada que hacer para ese registro (fuera de su `source_filter`, o una `once`
  sin `reconcile_future` con la fecha más el offset fuera de la ventana) se salta sin lock, sin fila y sin contar.
- **Un error NUNCA impide guardar al usuario:** queda en `forms_list_schedule_runs` (`origin:"submit"`, `error_count`,
  `errors`, `source_response_id`, `duration_ms`). La corrida diaria sigue como red de seguridad y es idempotente con
  el guardado.
- **Lo que SÍ se pierde** (lo recupera, a lo sumo, la corrida de cierre): cargas con `skip_notifications` / Excel /
  `app.schedule_on_submit = off`, un envío por enlace con token (P-token) a un form privado, una versión de cascada de
  un envío anónimo a un form público, un error, un corte, un lock no obtenido o el presupuesto agotado (visibles como
  errores en el log; un lote grande en un solo statement los produce) y la reactivación por UPDATE. **Con
  `catchup_days = 0` (el default) una ocurrencia con fecha de HOY que no se creó al guardar SE PIERDE** si tampoco la
  toma la corrida de cierre: la ventana de la corrida de mañana es `[max(starts_on, mañana − catchup_days), mañana +
  lookahead_days]`. Solo es demora (hasta un día) si la fecha de la ocurrencia es posterior a hoy (entra por
  `lookahead_days`) o si `catchup_days >= 1`; si la regla no puede perder la ocurrencia de hoy, configurale
  `catchup_days >= 1` (en una regla de agenda eso crearía también la clase de ayer). En las reglas cuyo form destino
  tiene notificaciones activas el cierre no corre: lo de fecha futura lo crea la diaria de las 05:00 y lo de hoy que
  no nació al guardar no lo crea nadie.
- **`cadence` se REEMPLAZA entera** al editar (`p_cadence`): reenviá la cadence COMPLETA, con `on_submit`.
  `action.target_form_id` se guarda en forma canónica (uuid en minúsculas con guiones).
- **Qué hizo la migración de #11679:** dejó `on_submit:true` en TODA regla `weekly`/`once` habilitada de todos los
  proyectos y retiró el job de 10 minutos. Las demás (`rolling_*`, `calendar_month`) NO se prenden solas: se
  encienden regla por regla con `forms_set_schedule_rule`, y con orden del dueño del cobro o la agenda.
- **Interruptores sin release** (`private.app_config`, sin tool MCP): `FORMS_SCHEDULE_ON_SUBMIT_ENABLED` (todo el
  disparo por envío; solo `"true"` lo enciende) y `FORMS_SCHEDULE_CHAIN_ENABLED` (solo la cadena). Con la cadena
  apagada, lo que no encadena lo toma la corrida de cierre de las 23:30.

**Generar hasta fin de año (`cadence.horizon:"year_end"`, opt-in)** [verificado en el paquete 1.53.3 y en la migración]:
- `cadence.horizon:"year_end"` (único valor válido) SOLO con `cadence.type` `calendar_month` o `rolling_months` y
  `action.type:"create"` (`weekly`/`once`/`reconcile_sweep`/`rolling_days`/`reversion` lo rechazan, `22023`). El tope de
  generación pasa de `as_of` al 31/12: en `calendar_month` con `period_filter`, el 31/12 del año del candidato (el valor
  de `period_filter.field_id`) si ese año es el de `as_of` o el siguiente (otro año = sin horizonte, solo hasta
  `as_of`); en `calendar_month` sin `period_filter` y en `rolling_months`, el 31/12 del año de `as_of`.
  `until_field_id`, `starts_on`, `months`, el salto por valor 0 (la ocurrencia no se registra y nace en la corrida
  siguiente, cuando aparece la tarifa), `exists_pk` y el tope de 1.000 por corrida se aplican igual.
- **`action.vigente_field_id`** (campo del form DESTINO; OBLIGATORIO con `horizon`, `22023` si falta o no existe en el
  destino): al crear, una ocurrencia con fecha > `as_of` nace con ese campo = `"No"` y SIN tarea ni notificaciones
  (`genera_tarea_field_id` = `"No"`); una con fecha <= `as_of` nace con `"Sí"` (y `genera_tarea` según `tasks_from`,
  como siempre). El motor NUNCA cambia el vigente de un cobro ya nacido: eso lo hace otra regla (p. ej. una
  `reversion` el día de la fecha del cobro).
- El summary de la corrida separa los futuros: `would_create_future` en `dry_run`, `created_future` en la corrida real;
  `created` los incluye.

**Acción (`action`):** el contrato de `action`/`value_from`/`source_filter` es largo: leé la descripción de
la tool antes de armarlo; no lo inventes. Lo que hay que saber:
- `create`: respuesta NUEVA en `action.target_form_id` con `action.set = [{ field_id, value }]`. Si la PK
  destino ya tiene una fila viva, no inserta (`exists_pk`). Si el destino tiene `systemManaged` y el `set` no
  resuelve la PK, falla cerrado. Un `create` no puede escribir en el form de pagos (`on_form_id`) de un
  `auto_complete`.
  - `genera_tarea_field_id` (opcional): si la ocurrencia cae antes de `tasks_from`, ese campo del destino
    se fuerza a "No". Sirve cuando las plantillas de tarea del destino filtran por un campo "¿Genera
    tarea?" y no querés tareas retroactivas en una migración inicial.
  - `allow_empty_value:true` (solo `create`): la ocurrencia nace aunque `value_from` no resuelva valor.
- `reversion` (exige PK en el origen): re-versiona el propio registro; `mode:"reminder"` rechaza la tarea
  vieja y nace una nueva, `mode:"reconcile"` re-versiona solo si el valor cambió y conserva la tarea.
  `reconcile_sweep` solo admite `reversion` + `reconcile`.
- Valores de `set`: `{static}`, `{source_field}`, `{value_from:true}`, `{occurrence_date:true}`,
  `{occurrence_period:true}` ("YYYY-MM"), `{occurrence_year:true}`, `{logical_pk:true}`,
  `{occurrence:"index"}`, `{concat:[…], separator?}` (arma una PK compuesta en el form destino),
  `{increment_field}` y `{threshold:{…}}` (`reversion`), `{lookup:{form_id, match[1..5], take}}` (solo
  `weekly`/`once`; exactamente 1 coincidencia, si no escribe vacío y avisa en `errors`),
  `{"resolved":"<field_id>"}`, `{"run_date":true}`.
- `value_from`: `{field_id}` | `{by_period:{"1".."12"}, related?}` | `{constant:n}` (solo
  `reconcile_sweep`); `skip_unresolved:true` (solo `reconcile_sweep`, nunca con `constant`; si no, 22023): un valor resuelto NULL o <=0 no se escribe y se cuenta en `skipped`, también en `dry_run` (#12449). Un valor 0 o vacío hace que `create` salte la ocurrencia y la reintente después,
  salvo `action.allow_empty_value:true`.
- `source_filter` (`{conditions:[…], logic}`, operadores con guion más `related`/`related_date`) decide qué
  registros son candidatos; `period_filter` solo con `calendar_month`.
- `starts_on`: antes de esa fecha no nace nada. `tasks_from`: antes de esa fecha nace sin tarea y sin
  notificaciones.

**Efectos colaterales:** lo que crea M1 es un INSERT normal con `user_id` NULL: dispara las plantillas de
tarea y las notificaciones del form destino (salvo antes de `tasks_from`), puede escribir en forms "solo por
tarea" (`enforce_inheritance`) y en campos `systemManaged`. `[no verificado]`: si el destino es origen de una
cascada habilitada, la cascada se dispararía. Lo que genera se ve en Analytics como cualquier respuesta o
tarea (§4.7).

**Probar y operar:**
- ⚠️ **Al CREAR, `enabled` omitido = `true`.** Creá con `enabled:false`, corré
  `forms_run_schedule_rules({ project_id, rule_id, dry_run: true })`, revisá el summary (`created`,
  `reverted`, `skipped`, `superseded`, `skipped_open_cycle`, `would_void`/`would_revive`,
  `created_future`/`would_create_future`, `errors`) y recién ahí `enabled:true`. En PROD, un `as_of` distinto de hoy solo se acepta en `dry_run`.
- `forms_run_schedule_rules` con `dry_run:false` escribe, pero el gateway no le ofrece `idempotency_key`: su
  idempotencia es la clave única de ocurrencias (`rule_id, source_key, occurrence_key`). Si el cron tiene la
  regla tomada, responde `55P03`.
- Ocurrencias: `result ∈ created | reverted | exists_pk | superseded | skipped_open_cycle | revived |
  annulled` (la descripción de la tool omite las dos últimas). `forms_void_schedule_occurrence` marca una
  como anulada y la corrida siguiente la regenera.
- Los `errors` de una corrida traen `response_id` y mensaje, nunca la PK lógica.
- **La corrida manual completa lo que el guardado no dispara** (cargas con `skip_notifications` o Excel, reactivación por
  UPDATE, envíos anónimos a forms públicos y sus cascadas, errores o cortes del guardado) y es idempotente con él: no
  duplica lo que el guardado ya creó. Sin `rule_id` y con `dry_run:false` corre todas las reglas del proyecto en orden de
  cadena; es un solo statement y, si pasa el `statement_timeout` del gateway, se aborta entera sin escribir nada:
  entonces va una corrida por regla (`rule_id`, `dry_run:false`) en orden de cadena, por nivel y dentro del nivel por
  antigüedad. **A diferencia de la corrida de cierre, la manual SÍ corre las reglas cuyo form destino tiene
  notificaciones activas**: corrida el mismo día después de una carga con `skip_notifications`, crea los avisos de hoy
  que el cierre no crea. Las reglas que dispara el reloj y no un guardado (recordatorios, renovaciones, la fecha nueva
  que entra a la ventana de una agenda, la conciliación) siguen corriendo solo en la corrida diaria.
- Moneda: "COP 150.000", "COP 75.000,50" y "180.000" se leen; formas ambiguas ("COP 1.50") quedan vacías
  (nunca infla) y la ocurrencia se salta.
- **Filtros de orden sobre moneda formateada (#11539):** en el `source_filter` de M1 (y en el `target_filter` de las
  cascadas, §4.12) los operadores `greater-than`/`less-than` comparan el número de un `currency` formateado («COP
  75.000» frente a 50000). Antes ese valor no se podía leer y el filtro excluía el registro sin dejar rastro. Solo
  cambió el orden: `equals`, `contains`, fechas y periodos siguen igual, y `conditionalDisplay`/`calculation` no se
  tocaron. Un valor sin prefijo (`"180.000"`) se sigue leyendo como número plano (180), no como 180.000 pesos.
- Edición parcial con `id`: lo omitido se conserva (`enabled` no se re-habilita solo);
  `clear_source_filter | clear_period_filter | clear_starts_on | clear_tasks_from` es la única forma de
  pasar a NULL; `project_id`/`source_form_id` no se cambian.

#### Aviso de stock mínimo: cadencia `balance_sweep` — [forms-dynamo#2345, forms-mcp 1.53.79; verificado en QA 2026-11-24]

Para avisar por correo cuando el saldo de un (elemento, talla) queda bajo su mínimo (bodega, dotación, EPP). No hay tools
nuevas: son `forms_set_schedule_rule` y `forms_run_schedule_rules`. El saldo se calcula en la base de forms con la misma
aritmética de la matriz de inventario de Analytics (§4.7.1) y paridad probada contra ella.

- **Cadencia:** `{type:"balance_sweep", period:"day"|"week", item_field_id, size_field_id?, sources:[{form_id, item_field_id,
  size_field_id?, qty_field_id, sign:1|-1}]}` (1 a 10 fuentes). `item_field_id`/`size_field_id` de la cadencia son campos del
  form ORIGEN (`source_form_id` = el form de **mínimos**, una fila viva por elemento y talla). Sin `size_field_id` el mínimo
  es por elemento y ninguna fuente puede declarar talla; con él, todas. Una clave desconocida, `on_submit`, `period_filter`,
  `horizon`, `for_each` o `genera_tarea_field_id` se rechazan con 22023.
- **Fuentes:** forms del mismo proyecto, distintos del origen y del destino. `sign:1` suma (ingresos), `sign:-1` resta
  (entregas). Los campos de una fuente van todos a nivel respuesta o todos en el MISMO repetidor (varios repetidores del mismo
  form = una fuente por repetidor). Cantidad ilegible o vacía no aporta. Cuentan solo las respuestas vivas; las que nacen de una
  cascada o de una carga por Excel cuentan igual (el saldo se calcula, no se dispara por evento).
- **Mínimo y acción:** `value_from` solo `{field_id}` = el campo del mínimo. `action.type` solo `create` hacia el form de
  **alertas**. El valor nuevo `{balance:true}` en `action.set` escribe el saldo (solo con esta cadencia; con otra, 22023);
  `{value_from:true}` escribe el mínimo.
- **Cuándo avisa:** solo si `saldo < mínimo` (estricto: justo en el mínimo no avisa). Un mínimo vacío, 0 o negativo no avisa.
  Crea UNA respuesta de alerta por par y período; la clave de ocurrencia lleva el período (`day` = la fecha, `week` = la semana
  ISO), así que corrida repetida el mismo período da `created:0` (no re-avisa) y al período siguiente vuelve a avisar si
  sigue bajo el mínimo.
- **Errores visibles, nunca silencio:** fila de mínimos sin elemento (`mínimo sin elemento`) y par con más de una fila viva
  (`par con más de un mínimo vivo`) quedan en `errors` de la corrida con el `response_id`; el par duplicado no se evalúa.
- **Cuándo corre:** la diaria de las 05:00 Bogotá (`origin:"cron"`) y la corrida manual. No corre al guardar (`on_submit` se
  rechaza) ni en la corrida de cierre de las 23:30. Su `dry_run` suma al summary `below` (hasta 50 `{response_id, balance,
  minimum, exists}` con el `response_id` de la fila de MÍNIMOS, sin valores de elemento ni de talla) y `below_count`.
- **Receta:** (1) form «Mínimos de bodega» con elemento y talla con las mismas opciones que la entrega, mínimo numérico y PK
  (elemento, talla); (2) form «Alertas de stock» (elemento, talla, saldo, mínimo, fecha); (3) `forms_create_custom_notification`
  sobre el form de alertas con los responsables (es esa notificación la que manda el correo: una respuesta nacida de M1 la
  dispara como cualquier otra); (4) `forms_set_schedule_rule` con `enabled:false`; (5) `forms_run_schedule_rules`
  `dry_run:true` y revisar `below`; (6) `enabled:true`. Una regla nace habilitada si omitís `enabled`: con la notificación ya
  activa, la primera corrida manda correos reales.
- **Verificado en QA** (proyecto scratch, datos sintéticos): Ingresos Camisa/M 20 y Gorra/S 5, Entregas Camisa/M 8 y Gorra/S 3,
  mínimos 10 y 4 → `dry_run` con `below_count:1` (Gorra S, saldo 2 < 4), corrida real crea la alerta con
  `{saldo:2, minimo:4, fecha:hoy}`, la notificación custom queda `sent` por ACS y la segunda corrida da `created:0`.

### 4.14 Carga por API (M2M), tokens de máquina e idempotencia

[verificado en el código, 2026-10-12] Hay dos credenciales de máquina para dos puertas distintas. Ninguna es
una API key: en forms no existen API keys ni `x-functions-key`.

**A. Token de máquina del gateway MCP (`dyn_mt_…`)** — scripts, CI o la fábrica que llaman tools `forms_*`
por `https://mcp.dynamotech.co/mcp`.
- Se acuña con `dynamo_token_mint({ user_id, scope: "read"|"write"|"admin", label?, expires_at })`: solo un
  **global-admin**, `expires_at` obligatorio y ≤ 90 días, nunca con más poder que la sesión que lo pide (un
  OAuth `read` no acuña nada). El valor se muestra UNA vez. `dynamo_token_list` lista metadatos;
  `dynamo_token_revoke({ id })` lo revoca (`id` numérico, el de la lista).
- El token actúa **como su usuario dueño en todos los dominios**. En forms no hay gate por scope: la
  autorización es la RLS/RPC de ese `user_id` (admin, `form_roles`, tareas). Un token `read` NO impide
  escribir en forms. Elegí un dueño con los permisos mínimos.
- En PROD el gate de entitlement `mcp` de los tokens está en `observe` (audita, no deniega); en QA,
  `enforce`.
- Llamada (el `Accept` dual es obligatorio; la respuesta puede venir como JSON o como evento SSE):
  ```
  POST https://mcp.dynamotech.co/mcp
  Authorization: Bearer dyn_mt_<token>
  Content-Type: application/json
  Accept: application/json, text/event-stream

  {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"forms_submit_private_response",
   "arguments":{"form_id":"<uuid>","response_data":{"comp-x":"valor"},"skip_notifications":true,
                "idempotency_key":"<uuid v4 por fila>"}}}
  ```

**B. Bearer de Entra `client_credentials` contra la Function App**
(`https://func-forms-dynamo-<env>.azurewebsites.net/api/rpc/<rpc>` y `/api/data`) — la vía de la migración
de datos de legado; el pipeline completo vive en la skill `forms-legacy-migration`. El service principal
existe para forms solo si está ligado a un perfil interno con membresía y la app `forms`; la autorización es
la misma que la de una persona. El body son los parámetros planos de la RPC (no `{"args":…}`). La carga
idempotente usa `submit_offline_form_response_with_outcome` con un `p_client_local_id` determinístico
(idempotente por `client_local_id` + usuario + form; devuelve `created | reactivated | noop`). Body de una
fila (el que arma `scripts/legacy-migration/load.mjs`):
```
POST https://func-forms-dynamo-<env>.azurewebsites.net/api/rpc/submit_offline_form_response_with_outcome
Authorization: Bearer <token de Entra client_credentials>
Content-Type: application/json

{"p_form_id":"<uuid>","p_client_local_id":"<uuid determinístico>","p_response_data":{"comp-x":"valor"},
 "p_form_version":null,"p_filled_at_local":"2026-10-12T09:00:00-05:00","p_skip_notifications":true,
 "p_reactivate_if_inactive":true}
```
`submit_public_form_response` y `submit_task_form_with_token` exigen captcha a cualquier caller: una
máquina no puede usarlas por HTTP.

**Idempotencia y reintentos por MCP:**
- Los `forms_submit_*` por MCP no mandan `client_local_id` ni `client_submission_id`: su única idempotencia
  es el `idempotency_key` que el gateway agrega a toda tool de escritura (§0: 16–128 caracteres, ventana
  24 h; misma clave + mismo input = devuelve el resultado guardado sin re-ejecutar; otro input =
  `IDEMPOTENCY_KEY_REUSED`). En un loop, mandá **una clave por fila**: sin ella, un reintento tras un corte
  de red puede duplicar la respuesta (salvo que la PK la versione).
- Un error de red en una escritura no prueba que no se aplicó: verificá leyendo antes de reintentar. Si el
  resultado supera el tope de tamaño, el gateway responde "YA SE EJECUTÓ… no reintentes a ciegas".
- `forms_run_schedule_rules`, `forms_export_qr` (URLs firmadas de 15 min) y las tools que devuelven credenciales (`forms_begin_*_upload`,
  `forms_request_attachment_upload`, `dynamo_token_mint`) no aceptan `idempotency_key`.

**`skip_notifications` por camino:** en `forms_submit_private_response` solo lo puede pedir un
global-admin; en la RPC `submit_offline_form_response(_with_outcome)` alcanza con ser admin del proyecto.
Los tres efectos de §0 (correos, tareas, ledger de consentimiento) son los mismos.

**Adjuntos en una carga M2M:** pedí siempre el SAS a la Function App (`/api/storage/upload-url`) o usá
`forms_begin_attachment_upload` + `forms_finish_attachment_upload`. Con el kill-switch
`attachment_upload_proof_enforcement` encendido, un blob subido por otra vía, o un re-registro de blobs
anteriores al ledger, falla con `ATTACHMENT_UPLOAD_UNPROVEN` (§4.6).

**Ritmo.** El gateway no tiene rate limit sobre `/mcp` `tools/call` (sus limiters cubren registro, token,
revocación y login): un bucle sin freno no lo frena nadie del lado del servidor. Elegí vos el ritmo —serie
o concurrencia baja, un lote canario primero, pausas— y cortá el loop ante errores repetidos. Un `23505`,
`23503` o `23514` llega con `details:null` (sin columna ni valor): releé el recurso antes de reintentar.

**Sin superficie de agente:** la carga masiva CSV (wizard de la UI) (§0). Las bajas y altas de los forms en
modo `deactivation`/`activation` y la reactivación por clave sí tienen tools desde 1.53 (§4.3.2).

### 4.15 Historial de versiones, diccionario de campos y bandeja personal (forms-mcp 1.53)

[verificado en el paquete 1.53.3; las tres tools son de la fase 1.2]

**Restaurar una versión del schema: `forms_restore_schema_version({ form_id, version_number, expected_current_version, dry_run? })`.**
- La lista de versiones sigue siendo `forms_list_schema_versions` (solo lectura). Desde 1.53 cada fila trae
  `restored_from_version` (la versión de origen si esa fila nació de una restauración; `null` = edición normal) y
  `backfilled` (`true` = la reconstruyó la migración del historial: fecha aproximada y sin autor); los números que
  el sistema nunca guardó simplemente no aparecen.
- **Crea una versión NUEVA** con el schema de la elegida (restaurar la 7 con la 10 vigente crea la 11): no borra nada,
  ni versiones ni respuestas, y se puede volver a la 10 restaurándola igual. Restaura **solo el `schema`**: título,
  campo clave (PK), modo, ventanas, offline, notificaciones, plantillas PDF, roles y cascadas NO se versionan ni se tocan.
- **Gate:** `forms-management` sobre el proyecto DEL formulario (el mismo conjunto que puede editarlo); un form
  inexistente o ajeno da `42501` con el mismo mensaje. **El schema pasa por TODAS las validaciones vigentes del
  servidor, sin bypass**: una versión vieja que hoy no cumple una regla no se restaura.
- **`expected_current_version` es obligatorio** (concurrencia optimista): la versión vigente que viste, la de
  `forms_get_form` (`current_version`). Si alguien guardó mientras tanto responde `FORM_VERSION_CHANGED` (`P0001`) y
  no toca nada: releé y reintentá.
- **Corré primero con `dry_run:true`:** hace todas las comprobaciones, incluido el trigger de validación, sin escribir, y
  devuelve `{ dry_run, can_restore, blocking:[{code,message,ids}], warnings:[{code,message,ids}], next_version,
  removed_component_ids }`. Sin `dry_run` (default `false`) restaura y devuelve `{ form_id, version_number (la nueva),
  restored_from_version, warnings }`.
- **Errores** (el primero que aplique): `FORM_VERSION_NOT_FOUND` (la versión no existe o es de otro form),
  `RESTORE_SCHEMA_VACIO` (la versión no tiene componentes), `RESTORE_SIN_CAMBIOS` (es igual al schema vigente),
  `RESTORE_PK_AUSENTE` (la versión no tiene el campo clave vigente: cambiá el campo clave antes de restaurar),
  `RESTORE_RECURSO_INEXISTENTE` (la versión AGREGARÍA una referencia a un recurso compartido que no existe en el
  proyecto), `RESTORE_CASCADA_ROTA` (una regla de cascada habilitada usa un campo que la versión no tiene:
  deshabilitala o ajustala con `forms_set_cascade_rule` antes de restaurar) o el mensaje (`22023`) de la regla vigente
  que la versión no cumple. **Avisos que no bloquean:** `AVISO_RECURSO_ALIMENTADO` (un recurso compartido que se
  alimenta de este form deja de recibir campos que la versión quita) y `AVISO_CAMPOS_QUITADOS` (ids de componentes
  que la versión no tiene: las respuestas no se borran, sus datos dejan de verse en Respuestas y vuelven si
  restaurás una versión que los tenga; revisá plantillas de tarea y PDF que los usen).

**Diccionario de campos: `forms_export_data_dictionary({ form_id, include_raw? })`.** Devuelve en JSON legible lo mismo
que descarga el botón «Diccionario» de la edición del form (HTML y Excel), armado por el mismo código, **solo de la
versión vigente** (la ficha del form muestra SIEMPRE la configuración actual, no la de una versión restaurada; para el
diccionario de una versión anterior, restauralá primero con `forms_restore_schema_version` y volvé a llamar). Incluye
la ficha (estado, modo, llave, sin conexión, disponibilidad, analítica), una entrada por campo en orden visual (tipo,
qué se guarda, obligatorio, opciones o lista maestra, fórmula, condiciones de visibilidad, llave, validaciones, valor
inicial, unidad, sensibilidad), las explicaciones por tipo de campo (`type_docs`), los catálogos de opciones fijas,
las listas maestras que usa y que alimenta (solo el catálogo: nombre, form origen, columnas, filtro y quién lee las
filas), las relaciones con otros forms, las reglas y las observaciones (`REF_FIELD_MISSING`,
`RESOURCE_NOT_IN_PROJECT`, …). **Estructura, nunca datos:** no devuelve respuestas ni filas de las listas maestras.
`include_raw:true` suma a cada campo `raw` (el componente tal cual está en el schema; pesado en forms grandes). Gate:
poder EDITAR el form (admin del proyecto, global-admin o `forms-management`); un id inexistente y uno de otro
proyecto dan el mismo error de permiso. Para leer el schema crudo completo sigue siendo `forms_get_form`.

**Bandeja personal: `forms_list_my_inbox({ project_id })`.** La «campanita» de QUIEN LLAMA en UN proyecto (solo
lectura, **no marca nada como leído**): las TAREAS abiertas (Pendiente/En Progreso) asignadas a vos directamente o al
pool de un rol tuyo, y las NOTIFICACIONES por correo que te LLEGARON (enviadas, personalizadas, dirigidas a vos por el
id de usuario que se resolvió al encolar el correo, no por el email de hoy). El sujeto es siempre la identidad del
llamador: aunque seas admin del proyecto NO ves lo de otros (para diagnosticar la cola de correos, `forms_list_notifications`;
para tareas de cualquiera, `forms_list_tasks`). Devuelve `unread_count` (exacto), `tasks_unread[]`/`tasks_read[]` (id,
title, status, due_date, start_date, form_id, form_response_id, source_form_response_id, `role_name` solo si es de
pool, created_at, read_at), `notifications_unread[]`/`notifications_read[]` (id, sent_at, form_title,
subject_template, body_template, vars, read_at) y `tasks_unread_more`/`notifications_unread_more` (cuántas no leídas
quedaron fuera del tope de 50 por lista). «Leídas» son las que la persona ya abrió en la app, de los últimos 30 días.
De cada notificación sale el MENSAJE, no la respuesta del form: `subject_template`/`body_template` traen
`{{variables}}` y `vars` solo las referenciadas; un `{{...}}` que no esté en `vars` (links de adjuntos, PDF) solo se
resuelve en el correo real. Gates en la base: sesión, proyecto no nulo y entitlement de la app forms en el proyecto.

---

## 5. Playbook end-to-end

1. **Discovery.** Si el pedido no responde las preguntas de §1.1, preguntalas —
   empezando por el `project_id` (o el nombre del proyecto): sin eso no podés
   llamar ni la primera tool. Si el cliente, el proyecto o sus usuarios todavía no
   existen, primero la skill `client-onboarding` (§1). No adivines PK, modo, ni a
   quién debería llegar el acceso.
2. **Chequeo de identidad.** `dynamo_session_status({})` — confirmá tu rol
   (global-admin / project-admin) antes de escribir nada. No resuelve el
   `project_id` por vos (§0) — eso ya lo tenés que traer del paso 1.
3. **Diseñar el schema en memoria** (o en un archivo local de trabajo): elegir
   componentes del catálogo (§3), decidir agrupamientos/repetidores, declarar
   `layout` si mezclás grupos con campos sueltos (§3.15), decidir si
   el form es un maestro (dispara el kit R10) y si compone una PK (dispara R11).
   Aplicar el checklist de §2 mientras lo armás, no como revisión posterior. Mandá
   `startExpanded: true` en los grupos que deben verse abiertos (§3.14) y `valueField`/
   `labelField` que sean values reales de `column_mapping` (R12).
4. **Crear el form:**
   ```
   forms_create_form({ project_id, title, description?, schema, is_public: false, folder_id? })
   ```
   Nace en `status: "draft"` — no es visible para usuarios operativos todavía. Un
   schema con `groups: []` **y** `components: []` a la vez se rechaza. Si el schema trae
   `conditional`, leé `conditional_config_warnings` en la respuesta y corregí antes de seguir (§3.9).
5. **Si es un maestro** (alimenta un `shared_resource`): aplicá el kit completo
   de R10 (y decidí `pk_conflict_mode`, §4.3) — `forms_set_form_pk` (después de tener el schema guardado: la tool valida
   el `pk_field_id` contra los componentes reales), y creá los dos forms de modo
   (`forms_set_form_mode`) apuntando al MISMO `pk_field_id`.
6. **Crear el shared_resource** si corresponde
   (`forms_create_shared_resource`), confirmando `selected_columns` reales con
   `forms_get_form` sobre el form origen primero.
6b. **Campos `systemManaged`** (si aplica): recién ahora, con la PK ya puesta,
   `forms_update_form` con el schema que los incluye (§3.9.2).
7. **Conectar `dataSource`** en los forms consumidores (`forms_update_form` con
   el `schema` completo actualizado — leé el schema actual con `forms_get_form`
   antes de reemplazarlo, porque `schema` es reemplazo total, no merge).
8. **Task templates** si el flujo lo requiere (`forms_create_task_template`, §4.2). Si las tareas van a
   verse en un tablero, dejá en `inheritance_mapping` los campos que Analytics va a mostrar (§4.7).
8b. **Cascadas** (§4.12) y **reglas programadas / formularios automáticos** (§4.13), si el flujo las pide:
   crealas con `enabled:false`, previsualizá (`forms_preview_cascade` / `forms_run_schedule_rules` con
   `dry_run:true`) y recién ahí habilitá.
9. **Notificaciones:** `forms_create_custom_notification` (email o webhook, con `conditions`), creada con
   `is_active:false` hasta probarla; ajustes con `forms_update_custom_notification` (§4.4).
9b. **Acceso:** si el form es privado y lo usan no-admins, `forms_set_form_role` con el rol que
   corresponde (§4.9). Sin rol, solo lo envían los admins y los asignados de tarea.
10. **Analytics** si aplica: `forms_set_form_analytics` sobre cada form que vaya a un tablero, incluido el
    form ORIGEN de las plantillas cuyas tareas se quieran ver (§4.7). El tablero se arma con la skill
    `analytics-builder`.
11. **Consentimiento** si el form captura datos personales (`forms_set_form_consent_config`, tras
    confirmar que existe una política publicada). Un envío de prueba por MCP sobre un form con finalidad
    necesaria se rechaza (§4.8): probalo por la UI.
12. **Publicar:** `forms_update_form({ form_id, patch: { status: "active" } })`.
13. **Validar el resultado real**, no lo que creés que quedó:
    `forms_get_form({ form_id })` para releer el schema final; si tiene sentido,
    un envío de prueba con `forms_submit_private_response`/
    `forms_submit_public_response`, mandando `form_version` = el `current_version`
    que acabás de leer. Si vas a hacer más de un envío de prueba, o cualquier
    carga en loop, pasá `skip_notifications: true` (§0) para no disparar correos
    reales a los destinatarios configurados — pero **si lo que estás verificando es
    una cadena de task templates, ese envío va SIN el flag**: con él no se crea
    ninguna tarea (§0, §4.2) y la cadena parece rota sin estarlo. Si la tarea no
    aparece, `forms_list_task_template_skips` dice por qué (§4.2). Si el form tiene
    derivados sobre un `info_text` dinámico, el envío de prueba tiene que mandar ese
    valor ya resuelto (§0, "Envío por MCP/API").
13b. **Carga de datos** (si el pedido trae histórico): por MCP en loop con `skip_notifications:true` y un
    `idempotency_key` por fila, o por la API M2M y la skill `forms-legacy-migration` (§4.14).
14. **Cerrar avisando lo que falta manualmente** — ventana de disponibilidad y todo lo listado en los
    gaps de §0. `offline_enabled` y el modo prueba se fijan con
    `forms_set_form_flags` (§4.11): decidí si el form va offline y dejá el modo prueba apagado antes de
    publicar. No lo des por hecho.

---

## 6. Errores comunes / anti-patrones

- **Adivinar `pk_field_id`, `form_mode`, o a quién le llega el acceso** en vez de
  preguntar. Un PK o modo mal elegido genera datos huérfanos difíciles de
  corregir después.
- **Dejar visible un `conditional` o un `info_text`-solo-para-otro-componente**
  (viola R1).
- **Ponerle `conditionalDisplay` a un `conditional` interno** — si no se cumple, el valor no
  se guarda (§3.9).
- **Mostrar un lookup filtrado con estado vacío** en vez de condicionarlo a un
  flag automático (R2).
- **Apuntar un `conditionalDisplay` (o la condición de una `blockingRule`) directo
  a un `info_text` OCULTO** — nunca resuelve, lee `undefined` para siempre y el
  campo queda visible siempre (R5). Interponé un `conditional`.
- **Usar un operador del vocabulario equivocado** — hay cinco (§3.9): `gte`/`lte`/`in` solo
  existen en `conditional.branches`; `is-empty`/`not-contains`/`all-selected`/
  `not-all-selected` solo en `conditionalDisplay`/`blockingRules`; los de task template van con
  guion bajo; `filters` de un `dataSource` usa `eq`/`neq`. Falla en silencio, cae a
  `equals` o, en `conditional`, aparece en `conditional_config_warnings`.
- **Esperar que una rama de `conditional` compare fechas** con `greater-than`/`less-than`:
  solo compara números (§3.9); la rama nunca matchea y cae al default.
- **`valueField: "id"` en un `dataSource`** — no existe esa columna: el select queda sin
  opciones. Usá un value de `column_mapping` (R12).
- **`acceptedFileTypes` con MIME types** — son extensiones con punto (`".pdf"`); con MIME
  se rechaza todo archivo (§3.3).
- **Grupos sin `startExpanded`** — arrancan colapsados (§3.14).
- **Enviar por `forms_submit_*` un form con derivados sobre un `info_text` dinámico sin mandar
  su valor resuelto**, o contar con que el servidor valide `required`/`blockingRules` (§0).
- **Declarar `systemManaged` en `forms_create_form`** — se rechaza siempre (el form nace sin
  PK); el orden es crear → PK → `forms_update_form` (§3.9.2).
- **Mandar un schema con grupos + campos sueltos sin `layout`** — el orden que ve
  el usuario depende de quién reconstruya el `layout` (el builder pone todos los grupos
  primero), y un `layout` incompleto **oculta** lo que no lista (§3.15).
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
- **Dar por repoblado un maestro porque "guardé el recurso"** (en la UI o con
  `forms_update_shared_resource`) — solo repuebla si cambió el filtro o se agregó una columna (§0, §4.1, R13).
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
  `conditional`/`calculation` (R14) — la vía "columna de maestro" no corre en forms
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
  `forms_begin_attachment_upload` + `forms_finish_attachment_upload` — no corrompe bytes,
  pero obliga al agente a emitir todo el base64 como texto (lento y frágil; §4.6).
- **Confundir `forms_list_notifications` (cola de envíos) con
  `forms_list_custom_notifications` (configuración)** — son preguntas distintas
  ("¿por qué no llegó?" vs "¿a quién le llega?").
- **Reemplazar el `schema` completo con `forms_update_form` sin leerlo primero**
  con `forms_get_form` — `schema` es reemplazo total, no merge; se pierden
  componentes que no incluiste.
- **Mandar `has_analytics`, `form_mode`/`form_mode_config`, `pk_field_id`,
  `offline_enabled`/`test_mode_enabled`, o los
  campos de ventana de disponibilidad dentro del `patch` de `forms_update_form`**
  — se RECHAZAN explícitamente (no están en su whitelist); cada uno tiene su
  propia tool, o no tiene tool todavía (§0).
- **Dar por hecho que "sin roles asignados" significa "abierto a todo el
  proyecto"**: al ENVIAR es exactamente lo contrario, porque solo envían los admins y los asignados de tarea
  (§4.9). La definición (`schema`), en cambio, la lee cualquier miembro con la app `forms`, así que no pongas
  datos sensibles en ella. Los roles se asignan por MCP (`forms_set_form_role`); no cierres un form privado
  sin hacerlo o sin avisar.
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
- **Usar `barcode`, `georeference` o las claves nuevas de `qrConfig`/`biometricConfig` sin avisar de las apps
  viejas** — son de la fase 1.2 (en PROD desde 2026-10-19): una app o PWA sin actualizar muestra el campo como
  «Tipo de componente no soportado» y, si es obligatorio y visible, ese form no se puede enviar desde ella
  (§3.13.1, §3.13.2).
- **Crear una regla programada o una cascada sin `enabled:false`** — en las dos, `enabled` omitido al crear
  es `true`: la regla queda viva en PROD (una regla programada escribe en la próxima corrida —al guardar si lleva
  `cadence.on_submit`, a las 23:30 o a las 05:00—; una cascada actúa en el próximo guardado). Creala apagada, probala con `dry_run`/preview y recién ahí habilitala
  (§4.12, §4.13).
- **Confundir las "automatizaciones" de Forms con las de ops** — `forms_set_schedule_rule` (M1, nace
  habilitada) y `ops_automation_set` (planner del board, nace apagada) no tienen relación y sus defaults
  son opuestos (§4.13).
- **Crear una notificación custom sin `is_active:false`** — nace activa y manda correos reales desde la
  próxima respuesta que cumpla las condiciones (§4.4).
- **Enviar una tarea por MCP sin los campos heredados** — sin `enforce_inheritance`, el servidor no los
  completa (§4.2).
- **Reintentar en loop una escritura sin `idempotency_key`** — un corte de red no prueba que no se aplicó;
  con la clave, el reintento devuelve el resultado guardado (§0, §4.14).
- **Probar por MCP un form con consentimiento configurado** y concluir que "está roto" por
  `CONSENT_REQUIRED` — es el comportamiento esperado (§4.8).
- **Borrar un rol sin mirar Analytics** — revoca en silencio sus grants de dashboards (§4.9).
- **Esperar que Analytics muestre al responsable de una tarea interna** (`assigned_email` vacío) o que
  cuente respuestas en una plantilla `group_by` (cuenta grupos) — §4.7.

### 6.1 Códigos de error que vas a ver (MCP y API HTTP, producción)

Por MCP solo llega el mensaje (con el código SQLSTATE o el token); el MCP traduce por substring del mensaje.
Dos filas son del camino HTTP público y **no se emiten por MCP** (`P0009` y `23505`; se marcan en la tabla).
Los códigos de la fase 1.2 (`P0011`–`P0013`, `P0016`–`P0018`) están en §3.13.1 y §3.13.2 y se emiten desde el
release del 2026-10-19 (salvo que su interruptor esté apagado; el estado en PROD no se verificó).

| Código | Mensaje / clave | Cuándo | Qué hacer |
|---|---|---|---|
| `P0004` | `FORM_VERSION_STALE` | `form_version` ≠ `forms.current_version` (el schema cambió desde que lo leíste) | Releé con `forms_get_form`, revisá el cambio y reenviá |
| `P0005` | `FIELD_MAX_LENGTH_EXCEEDED` | `text`/`textarea` (caracteres) o `number` (dígitos) pasan `maxLength` | Acortá el valor |
| `P0006` | `AUTO_ID_EXHAUSTED` | `auto_id` sin valor libre tras 1000 intentos (o patrón sin `{SEQ}` ya ocupado) | Corregí `autoIdConfig.pattern` |
| `P0007` | `PK_CONFLICT: <mensaje>` | PK repetida con `pk_conflict_mode:"reject_unless_edit"` | Editá el registro existente (§4.3) |
| `P0008` | `FIELD_MIN_VALUE_VIOLATED` | `number` menor que `minValue` | Corregí el valor |
| `P0009` | `CAPTCHA_REUSED` | Captcha reutilizado en un envío público o por token (el HTTP responde 403 `CAPTCHA_FAILED`). Solo camino HTTP, §4.14: por MCP el hash de captcha llega NULL | Pedí un captcha nuevo; una máquina no puede usar esas RPCs (§4.14) |
| `P0010` | `FIELD_NUMBER_TYPE_INVALID` | Valor no numérico en `number` (solo con `number_type_enforcement`) | Mandá un número |
| `P0020` | `DERIVED_UNRESOLVED` | `info_text` derivado sin resolver (solo con `derived_unresolved_enforcement`, §0) | Mandá el valor resuelto |
| `P0021` | `REQUIRED_FIELD_MISSING` | Falta un campo `required` visible (solo con `required_enforcement`, §0) | Mandá todos los obligatorios |
| `P0022` | `BLOCKING_RULE_VIOLATED` | Se dispara una regla de bloqueo (solo con `blocking_rules_enforcement`, §0) | Respetá la regla |
| `P0014` | `FIELD_OPTION_INVALID` | Valor fuera de las `options` estáticas (solo con `option_enforcement`) | Usá un `value` de `options` |
| `P0015` | `FIELD_PATTERN_VIOLATED` | Texto que no cumple `textConfig.pattern` (solo con `pattern_enforcement`) | Corregí el valor o el patrón |
| `22023` | varios (`RESPONSE_DATA_NOT_OBJECT`, `systemManaged`, `partitionRules`, `membershipRules`, "solo por tarea", config de schema, cascadas, referencia rota nueva en un `schema` —#10996—, `RC_COLUMNA_INEXISTENTE`, `form_mode_config` incompleto en un form activo) | Regla de dominio o schema inválido | Leé el mensaje: dice la regla y el campo |
| `23503` | `RC_COLUMNA_EN_USO:` + lista JSON de usos | `forms_update_shared_resource` quita o renombra una columna que usa otro form (`source:"forms"`) u otro dominio (p. ej. un dashboard de Analytics) | No hay override: corregí primero los consumidores y reintentá (§4.1) |
| (MCP) | `FORM_MODE_NOT_SUBMITTABLE` | `forms_submit_private_response`/`forms_submit_public_response` sobre un form con `form_mode` `deactivation`/`activation` | Usá `forms_submit_deactivation` o `forms_list_deactivated_responses` + `forms_submit_activation` (§4.3.2) |
| (MCP) | `FORM_CON_RESPUESTAS_BLOQUEA_BORRADO` | `forms_delete_form` sobre un form con respuestas (activas o anuladas), con el bloqueo activo | No se puede forzar: `forms_update_form({ patch: { status: "closed" } })` (§0, callout de `forms_delete_form`) |
| `23505` | `CLIENT_SUBMISSION_ID_CONFLICT` | Envío público cuyo `client_submission_id` choca con una respuesta autenticada del mismo form (bug de cliente; solo camino HTTP público, §4.14). Un reintento del mismo llenado anónimo no da error: devuelve la fila ya guardada | Generá un uuid nuevo por llenado |
| `42501` | `NO_PERMISSION`, `forbidden: …`, `CONSENT_REQUIRED`, `ATTACHMENT_UPLOAD_UNPROVEN` | Sin acceso al form/proyecto o sin la app `forms`; consentimiento faltante (§4.8); adjunto sin prueba de subida (§4.6) | Revisá roles (§4.9) y entitlement (`auth_set_app_access`) |
| `28000` | `NO_AUTH` | Sesión sin identidad | Reconectá el conector |
| (gateway) | `IDEMPOTENCY_KEY_REUSED`, `IDEMPOTENCY_IN_PROGRESS`, `IDEMPOTENCY_OUTCOME_UNKNOWN` | Misma `idempotency_key` con otro input, con la primera llamada aún corriendo, o sin resultado registrado | Usá una clave nueva por intento lógico; ante `OUTCOME_UNKNOWN`, verificá el recurso leyéndolo (§0) |
| (MCP) | `RAW_DATA_URL_REJECTED`, `DERIVED_CONFIG_INVALID`, `TEXT_PATTERN_INVALID`, `CLEAR_WHEN_HIDDEN_INVALID`, `SYSTEM_MANAGED_INVALID`, `PARTITION_RULES_INVALID`, `MEMBERSHIP_RULES_INVALID` | Fast-fail antes de llamar a la base | Corregí el payload o el schema |

Un `23505`, `23503` o `23514` llega con `details:null` (el gateway no devuelve columna ni valor): releé el
recurso antes de reintentar.

---

## 7. Traducir un XLSForm / ODK / KoBo / Smap a DynamoForms

**La traducción XLSForm/ODK/KoBo/Smap → DynamoForms vive en la skill `xlsform-translator`.**
Esta skill (forms-builder) es el DESTINO: define qué se puede construir y cómo. Para armar
la traducción, `xlsform-translator` consulta de acá:

- Catálogo de tipos y su config: §3 (qué tipo equivale a qué, `acceptedFileTypes`, `maxLength`).
- Lógica: `conditionalDisplay` y los cinco vocabularios de operadores (§3.9), `conditional`
  y `calculation` (§3.8, §3.9), `age` (§3.7.1), `blockingRules` (§4.10, solo cliente).
- Lookups (`pulldata`, `search()`, `choice_filter`): shared resources (§4.1, R12, R13) e
  `info_text` con `dynamicContent` (§3.5, R5, R8, R9).
- Grupos, repetidores y orden: §3.14 (tope 100 instancias) y §3.15 (`layout`).
- Identidad del registro, tareas y cascadas: PK y modos (R10, R11, §4.3), plantillas de
  tarea (§4.2), cascadas (§4.12), roles y acceso (§4.9).
- Límites de la plataforma: adjuntos (§4.6), exclusiones de la carga masiva (§1.2), offline
  (§4.11), y qué valida el servidor en un envío por MCP (§0).
- Verificación de lo construido: playbook (§5).
- Datos del legado (registros, adjuntos, inactivos): no los traduce ni los carga esta skill — van por la API
  M2M (§4.14) con la skill `forms-legacy-migration`. Si el formulario de origen tenía cálculos de
  vencimiento o recordatorios periódicos, su equivalente de destino son las reglas programadas (§4.13), no un
  campo del schema.

Si una skill de traducción necesita un dato de destino que esta no tiene, es un hueco de
esta skill: corregilo acá, no lo dupliques en la skill de traducción.
