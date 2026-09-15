---
name: forms-builder
description: Use when designing or building a form in DynamoForms (forms-dynamo) via its MCP tools (forms_create_form, forms_update_form, forms_set_form_pk, forms_set_form_mode, forms_create_shared_resource, forms_create_task_template, forms_set_form_consent_config, forms_set_form_analytics, etc.) for ANY Dynamo client/project — general and cross-client, not scoped to one customer's instance. Covers the full component catalog (~23 field types), the 4 intake typologies (public form, private form, bulk upload, task template), and every ecosystem integration (shared resources/master data, task templates, PK + activation/deactivation modes, notifications, PDF, attachments/storage, analytics, consent, form roles, blocking rules). Systematizes ADR-20 "Dynamo Builder" (agentic discovery philosophy) and the 16 ADR-22 "Schema Maestro" rules as an actionable checklist. Use for a zero-context agent that needs to build a production-quality, well-integrated form end-to-end.
---

# forms-builder — construir formularios de alta calidad en DynamoForms vía MCP (`forms_*`)

Playbook GENERAL, cross-cliente, para que un agente **sin ningún contexto previo** de
este repo use las tools MCP `forms_*` (server `forms-dynamo`, gateway
`mcp.dynamotech.co`) para diseñar y construir formularios de alta calidad en
DynamoForms — todos los tipos de componente, y su integración con el resto del
ecosistema: recursos compartidos, plantillas de tarea, PK/modos, notificaciones,
PDF, storage/adjuntos, analytics, consentimiento y roles. Es la sistematización de
la filosofía de **ADR-20 "Dynamo Builder"** (builder agéntico, no determinístico) +
las **16 reglas de ADR-22 "Schema Maestro"** (R1–R16), fuentes:
`docs/clientes/adr-20-dynamo-builder.md` y `docs/clientes/adr-22-forms-schema.md`
de este repo.

**Esta skill es de infraestructura compartida — cero contenido de un cliente
puntual.** Cualquier caso de negocio (nombres de proyecto, ids de componente
reales, reglas de un cliente específico) va en `docs/clientes/<cliente>/`, nunca
acá. Los ejemplos de schema de este documento son genéricos e inventados.

**Regla de oro si algo no calza:** cuando la forma exacta de un JSON no esté
100% confirmada por estas fuentes, la salida segura es construir ese pedazo una
vez desde la UI del form builder y leer el resultado con `forms_get_form` — nunca
inventar un shape a ciegas. Este documento marca explícitamente los puntos donde
eso aplica.

---

## 0. Inventario de tools MCP `forms_*` (34 tools) + `dynamo_session_status`

Cargalas con `ToolSearch({query: "forms_", max_results: 40})` al empezar. Antes de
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
| Form (CRUD) | `forms_create_form`, `forms_get_form`, `forms_list_forms`, `forms_update_form`, `forms_copy_form`, `forms_delete_form`, `forms_list_schema_versions` | `forms_update_form.patch` es whitelist estricta: `title, description, schema, is_public, status, folder_id, is_favorite`. Cualquier otro campo se **rechaza**, no se ignora. `forms_delete_form` es la ÚNICA operación destructiva/irreversible de las 34 — ver callout debajo de los gaps. |
| Modo y PK | `forms_set_form_mode`, `forms_set_form_pk` | Van por su propia tool — **NO** entran en el patch de `forms_update_form`. |
| Analytics | `forms_set_form_analytics` | Flag simple `forms.has_analytics`. |
| Consentimiento | `forms_list_consent_purposes`, `forms_set_form_consent_config`, `forms_get_consent_status`, `forms_list_consent_records`, `forms_record_client_attestation` | Catálogo cerrado de finalidades — no se crean finalidades nuevas por acá. |
| Recursos compartidos | `forms_create_shared_resource`, `forms_list_shared_resources`, `forms_check_shared_resource_values` | Solo catálogo — nunca vuelca el contenido de la tabla dinámica. |
| Plantillas de tarea | `forms_create_task_template`, `forms_update_task_template`, `forms_list_task_templates`, `forms_list_tasks` | Los 4 tabs (General/Asignación/Herencia/Filtros) en una sola llamada, con pre-vuelo de validación. |
| Notificaciones | `forms_list_custom_notifications`, `forms_update_custom_notification`, `forms_list_notifications`, `forms_retry_notification` | **Solo edita** destinatarios/activo de una notificación YA creada — no hay tool para crear una nueva (ver §4.4). |
| Respuestas | `forms_list_form_responses`, `forms_deactivate_responses` | Baja lógica, nunca borrado físico; sin operación inversa por MCP. |
| Envío de respuestas | `forms_submit_public_response`, `forms_submit_private_response`, `forms_submit_task_response` | Solo `response_data` — nunca adjuntos/firma/ubicación inline (se rechaza cualquier `data:` URL). |
| Adjuntos / storage | `forms_begin_attachment_upload` + `forms_finish_attachment_upload` (recomendada por defecto), `forms_submit_attachment` (solo archivos triviales) | Operan sobre una `form_response_id` **ya enviada**. |
| Sesión | `dynamo_session_status` | No es `forms_*` — vive en el namespace `dynamo_*`, cubre los 4 dominios. |

**Gaps conocidos de superficie MCP** (no inventar workarounds — avisar al usuario y,
si hace falta, que lo resuelva un admin desde la UI):

- **Roles de acceso a un form privado** (`form_roles`) — no existe tool MCP para
  asignarlos. Se configura en la UI (`FormRoleManager`, tab "Control de Acceso" de
  `/forms-management/:id`). Ver §4.9.
- **`offline_enabled` y la ventana de disponibilidad** (`window_start_date`,
  `window_end_date`, `window_start_time`, `window_end_time`, `window_weekdays`,
  `window_timezone`) — `forms_get_form` sí las devuelve como lectura, pero no hay
  tool para **escribirlas**. Estos campos no están en la whitelist de
  `forms_update_form.patch`.
- **Crear una notificación nueva** (condiciones, asunto, cuerpo, `include_pdf`,
  plantilla PDF) — solo existe tool para editar `targets`/`is_active` de una
  notificación que ya existe. La creación es UI-only (`CustomNotificationsManager`
  / `CustomNotificationForm`) hoy.
- **Plantillas PDF** (crear/editar overlay o `field_visibility`) — no hay tool.
  `forms_copy_form` clona las FILAS de `form_pdf_templates` al copiar un form pero
  NO copia el archivo base en Storage (`pdf_storage_copies` en la respuesta lista
  lo pendiente).
- **Repoblar un shared_resource** tras renombrar labels (R12) o backfillear filas
  existentes (R13) — no hay tool MCP para `update_shared_resource`. La vía real
  (confirmada en código: `src/pages/shared-resources/SharedResources.tsx`, modo
  edición del wizard → `SharedResourcesService.updateSharedResource()` →
  RPC `update_shared_resource`, que internamente llama a `populate_shared_resource`
  y repuebla) es abrir el recurso en la UI de "Recursos Compartidos" → editarlo
  (nombre/columnas/filtro) → guardar. Eso SÍ repuebla — no es una función SQL
  huérfana sin superficie.
- **Reglas de bloqueo** (`schema.blockingRules[]`) no tienen tool dedicada, pero SÍ
  viajan dentro del `schema` que aceptan `forms_create_form`/`forms_update_form` —
  se arman ahí.
- **`test_mode_enabled`** (toggle "Modo prueba" del tab "Información Básica" —
  desactiva la validación de campos obligatorios para poder probar un form sin
  llenarlo completo) — `forms_get_form` lo devuelve en lectura, pero no está en
  la whitelist de `forms_update_form.patch` ni tiene tool propia. Si el pedido lo
  necesita, avisá que es UI-only.

**⚠️ `forms_delete_form` — la única operación irreversible de las 34 tools.**
Borra FÍSICAMENTE un form (`forms_admin_delete_form`), en CASCADE: respuestas,
adjuntos, ubicaciones, versiones de schema, referencias a shared_resources y
clasificación de datos. No borra los blobs de Storage (los recoge el janitor
diario, no al instante) y NUNCA borra si el form tiene consentimientos
registrados (`CONSENT_LEDGER_BLOQUEA_BORRADO`) — para esos casos, la alternativa
no destructiva es `forms_update_form({ patch: { status: "closed" } })`. Pide
`expected_title` como segundo factor: tiene que ser el título EXACTO (sensible a
mayúsculas/acentos) del form que vas a borrar — leelo primero con
`forms_get_form` si no lo tenés a mano; no lo adivines ni lo reconstruyas de
memoria. **No hay flag de `force` y no hay operación inversa.** Nunca la llames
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
  verlo)? — recordá que hoy esto es UI-only (§4.9).

**No adivines PK, modo, o roles si el pedido no los especifica.** Preguntá. Un
`pk_field_id` mal elegido o un modo mal configurado es difícil de corregir después
sin dejar datos huérfanos (ver R10/R11).

### 1.2 Las 4 tipologías de ingreso — cuándo usar cada una

| Tipología | Tool de envío | Cuándo usarla |
|---|---|---|
| **Form público** (`is_public: true`) | `forms_submit_public_response` | Captura externa sin cuenta: encuestas, formularios de clientes/proveedores externos, landing de registro. Respuestas quedan `is_anonymous=true, user_id=NULL`. |
| **Form privado** | `forms_submit_private_response` | Operación interna con control de acceso: el caller necesita ser global-admin, project-admin, o tener un rol que el form exige en `form_roles`. ⚠️ Sobre "form sin roles" hay una **inconsistencia real entre ENVIAR y VER** un form privado — no asumas que se comporta igual en ambos sentidos, ver el callout en §4.9. |
| **Carga masiva (bulk upload)** | (UI/wizard — no hay tool MCP dedicada a bulk; ver `scripts/legacy-migration/` de este repo para el patrón de migración vía RPC directa) | Migrar histórico de un sistema legado, o cargar en lote datos que ya existen en otro formato. No soporta `signature`, `location`, `image_*`, `file_*`, `info_text`, `calculation`, `user`, `role`. |
| **Task template pre-cargado** | `forms_submit_task_response` | Flujo encadenado: una respuesta en el form A dispara automáticamente una tarea en el form B, heredando campos/grupos del A. Usalo cuando el negocio tiene un proceso de varios pasos (ej. "captura" → "revisión" → "aprobación"), no para forms independientes. |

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

### R2 — Un lookup condicionado a datos no se muestra vacío siempre — [accionable, con caveat de plataforma — ver R5]

Un `select` filtrado en vivo por `shared_resource` que solo aplica cuando hay
resultados no debe mostrarse siempre con estado vacío. Patrón: un componente
independiente y automático (que recalcula solo, sin interacción del usuario) actúa
de flag `conditional` (con `hidden: true`, por R1), y el select visible se
condiciona a ESE flag — nunca al valor del propio select (sería circular).

**Antes de implementarlo, leé R5**: el mecanismo "flag lee un `info_text` oculto"
tiene un gap de plataforma documentado que puede o no estar resuelto en tu
ambiente. Verificalo en vivo antes de asumir que funciona.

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

### R5 — GAP DE PLATAFORMA: un `conditional` no puede leer un `info_text` oculto salvo 2 excepciones — [informativo, verificar en vivo]

Un `info_text` **oculto** (`hidden: true`) solo resuelve su `dynamicContent` (y
por lo tanto solo "existe" para que algo lo lea) en 2 casos: (1) es el
`pk_field_id` del form, o (2) es referenciado como `dataSource`
(`sourceType: 'form_component'`) por OTRO `info_text` que sí está **visible**.

Un `info_text` oculto referenciado por un `type: "conditional"` vía su condición
**no está en la lista de excepciones** — nunca resuelve su `dynamicContent`, y
cualquier `conditional` que lo use como fuente lee "vacío" siempre. El síntoma es
traicionero: si el `defaultValue` del flag coincide por casualidad con lo correcto
(ej. "0"), el primer caso de prueba pasa sin probar nada.

**Esto es un gap de runtime (`forms-dynamo/src`), no un error de diseño de
schema.** Un fix de fondo se implementó en QA (2026-08-31, extiende la excepción
#2 para cubrir también una referencia desde `conditional.branches[].condition.fieldId`)
pero **verificá si ya llegó a `main`/producción de tu ambiente antes de asumir que
está resuelto** — el merge `qa→main` lo hace solo un humano. Si no está resuelto:
el único workaround que funciona es dejar el lookup (R2) siempre visible y que el
flag lea el VALOR del select en vez del `info_text`.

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

### R8 — Un `info_text` sin datos se OCULTA, no se muestra vacío — [accionable]

Un texto informativo sin nada que decir es ruido. Dos trampas del motor a
conocer:

- **El servicio devuelve el literal `'Sin datos'`**, no cadena vacía, cuando un
  `dynamicContent` alimentado por `shared_resource` no resuelve nada. El operador
  correcto para el flag de "¿hay datos?" es `not-equals` contra el literal
  `Sin datos` — `not-empty` siempre da verdadero acá.
- **El texto fijo del template cuenta como contenido.** Un template
  `"Rótulo: {{x}}"` nunca queda vacío porque el rótulo siempre está.

**Patrón correcto — separar rótulo de valor:** un `info_text` oculto hermano cuyo
`template` es SOLO `{{placeholder}}` (sin rótulo fijo). La bandera de "¿hay
datos?" evalúa contra ESE, nunca contra el `info_text` visible que el usuario ve.
El visible se condiciona (`conditionalDisplay`) contra esa misma bandera.

```json
{
  "id": "comp-ciudades-por-depto-raw",
  "type": "info_text",
  "label": "Interno — placeholder ciudades (raw)",
  "hidden": true,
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
  "id": "comp-ciudades-por-depto-visible",
  "type": "info_text",
  "label": "Ciudades disponibles",
  "content": "",
  "conditionalDisplay": { "controlledBy": "comp-ciudades-por-depto-raw", "showWhen": "not-equals", "value": "Sin datos" },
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

> Este shape sigue al pie de la letra lo que describe R8 (fuente ADR-22); si el
> comportamiento en tu ambiente no calza exacto, verificalo antes de asumir —
> construilo una vez en la UI y comparalo con `forms_get_form`.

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
| 4 | **Baja + reactivación** | Dos forms nuevos con `forms_set_form_mode(form_id, "deactivation" \| "activation", { targetFormId: <principal>, pkFieldId: <selector propio> })` |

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
- **`pk_prefill_enabled` y `offline_enabled` no combinan.** Según
  `.claude/commands/offline.md` (§1.2), el sistema offline solo soporta el modo
  de llenado normal — el prefill de PK queda fuera de lo soportado offline. Si
  el pedido arma un maestro con prefill (siguiendo este R10 al pie de la letra)
  Y además pide que ese mismo form principal funcione offline, avisá el
  conflicto explícitamente — no actives ambas cosas sin decirlo (y recordá que
  `offline_enabled` es de todos modos UI-only por MCP, §0).
- `form_mode` acepta un tercer valor, `"activation"` (dar de alta/reactivar un
  registro en otro form), simétrico a `"deactivation"` — mismo `form_mode_config`
  shape `{ targetFormId, pkFieldId }`.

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

### R13 — El maestro se sincroniza `AFTER INSERT`, nunca en `UPDATE` — [accionable — importa para backfills/migraciones]

El trigger que sincroniza el maestro corre solo en INSERT de `form_responses`.
Cualquier modificación de `response_data` en filas EXISTENTES (un patch, una
corrección puntual, un backfill de migración) **no llega al maestro**. Los datos
quedan correctos en `form_responses` y el maestro sigue con el valor viejo.

**Regla:** todo backfill sobre filas ya cargadas se cierra **repoblando el
maestro** (hoy solo desde la UI — ver gaps de §0) y se verifica contra la tabla
del maestro, no contra `form_responses`.

⚠️ Repoblar recrea las columnas con los labels ACTUALES — o sea que dispara R12.
Orden seguro: backfill → repoblar → reconciliar referencias → verificar contra el
maestro.

### R14 — Un campo interno calculado que es columna de maestro NO puede ser `info_text` oculto — [accionable]

La plataforma borra del `response_data` los `info_text` ocultos al enviar
(comportamiento correcto para un texto decorativo). Pero si ese componente está
mapeado como columna de un maestro, esa columna nunca se puede poblar desde la
UI: solo se llena en filas creadas por carga masiva.

Tipos que SÍ persisten estando ocultos: `conditional` y `calculation`.

**Regla:** un campo interno que alimenta una columna de maestro se modela como
`conditional` (o `calculation` si es numérico), nunca como `info_text` oculto.

**Límite conocido:** un `conditional` solo devuelve un valor estático o el de UN
campo — no concatena. Una clave compuesta (`{a}-{b}`) no se puede construir hoy en
ningún tipo que persista oculto (existe una excepción de persistencia extendida
para `info_text` oculto mapeado en `column_mapping` de un maestro específicamente
— pero seguí prefiriendo `conditional`/`calculation` por robustez, no dependas de
esa excepción).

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

Fuente: `FormComponent` (interfaz base) y la tabla de tipos de
`.claude/commands/components.md`. Todo componente comparte:
`id, type, label, required, hidden?, groupId?, conditionalDisplay?`.

### 3.1 Texto libre

**`text`** — Texto Normal. `maxLength` 300. Input de una línea.
```json
{ "id": "comp-nombre-completo", "type": "text", "label": "Nombre completo", "required": true, "maxLength": 300, "placeholder": "Ej: Juana Pérez" }
```

**`textarea`** — Texto Grande. `maxLength` 1000. Multilínea.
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
    "dynamicFilter": { "dependsOn": "comp-departamento", "field": "departamento_id", "filterMode": "exact" }
  }
}
```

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

**`signature`** — se guarda en `form_attachments` (`attachment_type='signature'`),
no en `response_data`. Vía MCP se diligencia con `forms_begin_attachment_upload`
+ `forms_finish_attachment_upload` usando `purpose: 'signature'` — ver §4.6.
```json
{ "id": "comp-firma-responsable", "type": "signature", "label": "Firma del responsable", "required": true }
```

**`location`** — se guarda en `form_locations`, no en `response_data`.
```json
{ "id": "comp-ubicacion-visita", "type": "location", "label": "Ubicación de la visita", "required": false }
```

**`biometric`** — reconocimiento facial 100% client-side (`face-api.js`), sin
Edge Function. Ver `biometricConfig` completo en §3.12. (El tipo `qr`, §3.13,
sigue el mismo patrón de "maestro vía shared_resource" — pero a diferencia de
`signature`/`location`/`biometric`, su valor SÍ vive en `response_data`, por eso
no está listado en este grupo.)

### 3.5 Texto informativo y gate de interacción

**`info_text`** — no recibe input. `content` estático o `dynamicContent` (ver
§4.1 para el shape completo de `dynamicContent.dataSources[]`). Elegible como
`pk_field_id` (su valor se limpia de markdown de imágenes/links al usarse como
PK). Aplican R1 y R8 (arriba).

Dos whitelists más angostas que las de un `dataSource` normal (§4.1), propias
de `dynamicContent.dataSources[]`:
- **`dynamicFilter.dependsOn` de UN `info_text`** solo acepta como controlador
  `select | radio | checkbox | user | text | date | number` — más angosta que
  el `dynamicFilter.dependsOn` de un `dataSource` normal (sin restricción de
  tipo). Un controlador fuera de esta lista no valida del lado del MCP; solo
  falla silenciosamente en runtime.
- **`sourceType: 'form_component'`** (leer el valor de OTRO componente del
  mismo form como fuente) solo acepta como fuente
  `select | radio | checkbox | user | text | textarea | number | currency |
  email | phone | date | time | calculation | conditional | info_text` —
  excluye `image_*`, `file_*`, `signature`, `location`, `biometric`,
  `auto_id`, `link_required`.

**`link_required`** — "Hipervínculo de Acción": gate por clic. Si `required:
true`, los componentes posteriores (en raíz o dentro del mismo grupo) quedan
ocultos hasta que el usuario hace clic en el enlace. `linkRequiredConfig: { url:
string; linkText: string }`.
```json
{ "id": "comp-terminos-servicio", "type": "link_required", "label": "Términos del servicio", "required": true,
  "linkRequiredConfig": { "url": "https://ejemplo.com/terminos", "linkText": "Leer términos y condiciones" } }
```
No soportado offline (§1.2 de `/offline`), ni en carga masiva, ni como
controlador elegible de blocking rules ni de `conditionalDisplay` (es
presence-only, no almacena valor comparable).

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
siempre único). No se hereda en task templates (cada respuesta nueva obtiene su
propio id).
```json
{
  "id": "comp-numero-expediente", "type": "auto_id", "label": "Número de expediente", "required": false,
  "autoIdConfig": { "pattern": "EXP-{YYYY}-{SEQ}", "sequencePadding": 4, "sequenceReset": "yearly" }
}
```
Tokens de `pattern`: `{SEQ}`, `{YYYY}`/`{YY}`, `{MM}`, `{DD}`.
`sequenceReset`: `never | yearly | monthly`.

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

### 3.10 Fecha y hora

**`date`** — con `dateFormat`: `YYYY-MM-DD | DD/MM/YYYY | MM/DD/YYYY`.
```json
{ "id": "comp-fecha-visita", "type": "date", "label": "Fecha de la visita", "required": true, "dateFormat": "DD/MM/YYYY" }
```

**`time`** — sin config adicional documentada.
```json
{ "id": "comp-hora-inicio", "type": "time", "label": "Hora de inicio", "required": false }
```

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
(condiciones reales), 0.75 (buena luz), 0.85+ (uso de seguridad crítico). No
soportado en carga masiva (requiere interacción física con cámara).

### 3.13 `qrConfig` completo (para el tipo `qr`) — "Código QR"

Estructuralmente calcado del patrón `biometric` de arriba: dos modos
independientes, con el mismo patrón de "maestro vía shared_resource".

| Modo | Propósito | Qué guarda |
|---|---|---|
| `generate` (default al agregar el componente) | Genera un token en vivo y lo renderiza como QR — el form ES el maestro | Un string en `response_data[fieldId]`: `"<payloadNamespace>:<token>"` (o solo `<token>` sin namespace) |
| `read` | Escanea un QR con la cámara y lo matchea contra un `shared_resource` | El string escaneado en `response_data[fieldId]` **+** el valor heredado (`idField` del recurso) en la clave hermana `response_data[fieldId__match_id]` |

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
**No confirmado en las fuentes revisadas:** su soporte exacto en carga masiva,
offline y herencia de task templates — no aparece mencionado en
`.claude/commands/bulk-load.md`, `/offline` ni `/tasks`. Si el pedido lo necesita
en alguna de esas tres tipologías, construilo una vez y verificá el
comportamiento real antes de prometerlo.

### 3.14 Grupos y repetidores (`FormGroup`)

No es un `type` de componente — es el contenedor. Todo componente puede tener
`groupId` apuntando a un `FormGroup`:

```typescript
interface FormGroup {
  id: string; title: string; description?: string; expanded?: boolean; hidden?: boolean;
  conditionalDisplay?: { controlledBy: string; showWhen: 'equals'|'not-equals'; value: string };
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

**Tope de columnas:** el wizard de la UI (`ColumnSelector`) limita
`selected_columns` a **10 por defecto** — convención de producto, no un límite
que `forms_create_shared_resource` valide server-side (la RPC solo exige un
array no vacío). Para mantener consistencia con lo que se puede editar después
desde la UI, no superes 10 columnas salvo que el pedido lo justifique
explícitamente.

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
Un valor `exists:false` sin `near_match` es un mapeo roto: la fila que lo use no
resolverá ninguna opción — detectalo ANTES de cargar, no después.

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
evalúan la respuesta origen). Editar: `forms_update_task_template(template_id,
patch)` — semántica PATCH, `project_id` no es editable (mover de proyecto es
cambio de frontera de tenant, se rechaza).

### 4.3 PK del formulario y modos

**Tools:** `forms_set_form_pk`, `forms_set_form_mode`.

```
forms_set_form_pk({ form_id, pk_field_id: "comp-cedula", pk_prefill_enabled: true })
forms_set_form_mode({ form_id: baja_form_id, form_mode: "deactivation",
  form_mode_config: { targetFormId: principal_form_id, pkFieldId: "comp-cedula-baja" } })
```

Estos NO van en el `patch` de `forms_update_form` — tienen tool propia porque no
están en su whitelist. Ver R10/R11 para el kit completo y las reglas de
consistencia (mismo campo PK en principal y en los forms de modo). `form_mode`
acepta `standard | deactivation | activation`.

### 4.4 Notificaciones

**Tools:** `forms_list_custom_notifications` (CONFIG — destinatarios, condición,
canal), `forms_update_custom_notification` (edita destinatarios/activo de una
existente), `forms_list_notifications` (COLA/log de envíos — diagnóstico de "¿por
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
destinatario-email, tiene una URL fija.

**Gap importante:** no hay tool para CREAR una notificación nueva (condiciones,
asunto/cuerpo, `include_pdf`, plantilla). Si el pedido requiere una notificación
que no existe todavía, avisá que ese paso es UI-only
(`CustomNotificationsManager` en el tab "Notificaciones" del form) — no lo
simules ni lo inventes por otra vía.

Diagnóstico de entrega: `forms_list_notifications({ project_id, status:
"failed", include_logs: true })` — `status` va `pending → processing → sent |
failed | retrying`; `forms_retry_notification({ notification_id, reset_attempts:
true })` para reintentar tras arreglar la causa raíz (`reset_attempts: true`
devuelve la tanda completa de reintentos; sin él, el contador de intentos queda
intacto y solo se gana UN intento más — usalo cuando arreglaste la causa raíz,
no para insistir contra un error que se va a repetir).

### 4.5 PDF

**Tool relacionada:** `forms_copy_form` (clona plantillas PDF al clonar un form,
pero NO el archivo base en Storage — devuelve `pdf_storage_copies` con lo
pendiente).

Todo form nace con una plantilla genérica default (trigger automático al
crearlo con `forms_create_form`). Crear/editar plantillas overlay o
`field_visibility` es **UI-only** hoy (`PdfTemplatesManager`) — no hay tool MCP.
El PDF se genera bajo demanda al enviar una notificación con `include_pdf: true`
(§4.4) — no se pre-genera ni hay tool para dispararlo standalone.

### 4.6 Storage / adjuntos (para respuestas ya enviadas)

**Tools:** `forms_begin_attachment_upload` + `forms_finish_attachment_upload`
(recomendada por defecto para cualquier archivo que no sea trivialmente chico),
`forms_submit_attachment` (solo archivos triviales — el transporte de
`content_base64` en una sola tool-call es documentadamente no-determinístico:
puede truncar o alterar bytes sin avisar, sin importar el tamaño).

**Ninguna de las tools de envío de respuesta acepta adjuntos inline** —
`forms_submit_public_response`/`forms_submit_private_response`/
`forms_submit_task_response` rechazan cualquier `data:` URL en `response_data`.
El flujo correcto:

1. Enviá la respuesta SIN el campo de adjunto/firma (`forms_submit_private_response`, etc.)
2. `forms_begin_attachment_upload({ form_response_id, original_field_id, file_name, mime_type, size_bytes, purpose: "attachment" | "signature" })`
   → devuelve una URL SAS de escritura (TTL 10 min); hacé el PUT del archivo real
   desde disco (nunca reproduzcas los bytes en la tool-call).
3. `forms_finish_attachment_upload({ form_response_id, original_field_id, storage_path, file_name, mime_type, expected_size_bytes, purpose })`
   → verifica contra Storage (mide el tamaño real, valida `content_sha256` si lo
   mandaste) y registra la fila en `form_attachments`.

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

| Bucket | Tamaño máx. | Mime types | Usado por |
|---|---|---|---|
| `formattachments` | 50 MB | jpeg, png, csv, pdf, txt, docx, xlsx | `image_single/multiple`, `file_single/multiple`, `signature`, biometría — adjuntos de respuestas |
| `form-content-images` | 5 MB | jpeg, png, gif, webp, svg, pdf | Imágenes embebidas en `info_text` + el archivo de `link_required` |

Un `file_multiple`/`image_multiple` con `acceptedFileTypes` fuera de esta lista
(o `maxFiles`/tamaño que la excede) no falla al diseñar el schema — falla recién
al subir, con un 413 (tamaño) o 415 (mime type) que el flujo de arriba no
traduce por vos.

### 4.7 Analytics

**Tool:** `forms_set_form_analytics(form_id, enabled)` — UPDATE directo al flag
`forms.has_analytics`, sin RPC. Desactivar es inocuo y reversible: no borra
dashboards ni datos ya calculados (eso lo dueña la app de Analytics, fuera de
este repo).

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
(default `"none"`). Parámetros opcionales adicionales, reales en la tool, poco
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

**No hay tool MCP para asignar roles** — se configura en la UI
(`FormRoleManager`, tab "Control de Acceso" de `/forms-management/:id`). Lo que sí
tenés que saber para diseñar bien el form:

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
| **Ver/listar** (RLS `SELECT` en `forms`, y `checkPrivateFormRoleAccess` del cliente) | Migración `20260530120000` (`.claude/commands/roles.md`) | **NO.** "Sin rol" = "nadie salvo admins (y asignados de tarea)". Es la regla de negocio implementada a propósito. |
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
de `components`/`groups`), no dentro de un componente. Notas:
- Si `conditions` está vacío o ausente, la regla se ignora (nunca dispara).
- Con varias reglas, se evalúan en orden y se muestra la **primera** que
  dispare — si el pedido tiene reglas solapadas, el orden en el array importa.
- Es validación **cliente-only**: se evalúa en el browser al renderizar, sin
  contraparte server-side. Para una regla verdaderamente crítica (no solo UX),
  avisá que hace falta replicarla en el backend — esta skill no cubre esa vía.
- No confundir con `conditionalDisplay` (oculta/muestra UN campo o grupo) ni con
  `conditional` (§3.9, calcula un valor) — `blockingRules` es la única de las
  tres que puede impedir el envío.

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
   componentes del catálogo (§3), decidir agrupamientos/repetidores, decidir si
   el form es un maestro (dispara el kit R10) y si compone una PK (dispara R11).
   Aplicar el checklist de §2 mientras lo armás, no como revisión posterior.
4. **Crear el form:**
   ```
   forms_create_form({ project_id, title, description?, schema, is_public: false })
   ```
   Nace en `status: "draft"` — no es visible para usuarios operativos todavía.
5. **Si es un maestro** (alimenta un `shared_resource`): aplicá el kit completo
   de R10 — `forms_set_form_pk`, y creá los dos forms de modo
   (`forms_set_form_mode`) apuntando al MISMO `pk_field_id`.
6. **Crear el shared_resource** si corresponde
   (`forms_create_shared_resource`), confirmando `selected_columns` reales con
   `forms_get_form` sobre el form origen primero.
7. **Conectar `dataSource`** en los forms consumidores (`forms_update_form` con
   el `schema` completo actualizado — leé el schema actual con `forms_get_form`
   antes de reemplazarlo, porque `schema` es reemplazo total, no merge).
8. **Task templates** si el flujo lo requiere (`forms_create_task_template`).
9. **Notificaciones:** si necesitás una nueva, avisá que ese paso es UI-only
   (§4.4); si solo hay que ajustar destinatarios de una existente, usá
   `forms_update_custom_notification`.
10. **Analytics** si aplica (`forms_set_form_analytics`).
11. **Consentimiento** si el form captura datos personales
    (`forms_set_form_consent_config`, tras confirmar que existe una política
    publicada).
12. **Publicar:** `forms_update_form({ form_id, patch: { status: "active" } })`.
13. **Validar el resultado real**, no lo que creés que quedó:
    `forms_get_form({ form_id })` para releer el schema final; si tiene sentido,
    un envío de prueba con `forms_submit_private_response`/
    `forms_submit_public_response`.
14. **Cerrar avisando lo que falta manualmente** — roles de acceso (§4.9),
    plantillas PDF custom, notificaciones nuevas, ventana de disponibilidad,
    `offline_enabled` — todo lo listado en los gaps de §0. No lo des por hecho.

---

## 6. Errores comunes / anti-patrones

- **Adivinar `pk_field_id`, `form_mode`, o a quién le llega el acceso** en vez de
  preguntar. Un PK o modo mal elegido genera datos huérfanos difíciles de
  corregir después.
- **Dejar visible un `conditional` o un `info_text`-solo-para-otro-componente**
  (viola R1).
- **Mostrar un lookup filtrado con estado vacío** en vez de condicionarlo a un
  flag automático (R2) — y asumir que el patrón "flag lee info_text oculto"
  funciona sin verificarlo primero (R5 es un gap de plataforma, no siempre
  resuelto).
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
  `conditional`/`calculation` (R14) — se pierde silenciosamente en cada envío
  vía UI.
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
  proyecto"** — es exactamente lo contrario (§4.9); y asumir que hay una tool
  MCP para asignarlos, cuando hoy es UI-only.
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
