---
name: ops-planner-builder
description: Use when setting up or operating a client's work plan in the Dynamo Ops planner (ops-dynamo) through the ops_* MCP tools for any client — internal operations project as the single source, a client project in REPLICA MODE (ops_replica_mode_get/set), configuration copied from a template (ops_project_config_copy), stages, fields, status semantics and sprints (ops_stage_list/upsert/archive, ops_custom_field_upsert, ops_status_semantics_set, ops_sprint_series_add, ops_planner_config_get/set), the replica rule (ops_sync_rule_add/update/preview/resync, ops_sync_runs), publishing the plan to Dynamo Presentation (ops_plan_snapshot, ops_client_publish/unpublish, ops_client_publication_get/list), white-label branding (auth_set_organization_branding) and the weekly progress email (ops_email_template_*, ops_automation_*). Each step has its check, common errors and safety limits (irreversible replica mode, no client users with ops, no emails without a human order). For a zero-context agent with the Dynamo MCP connector.
---

# ops-planner-builder — montar y operar el plan de trabajo de un cliente en el planner de Ops

Playbook **general y para cualquier cliente**, pensado para un agente que nunca vio ops-dynamo
ni esta conversación y que solo tiene el conector MCP de Dynamo. Cubre el ciclo completo:

**proyecto interno (origen) → proyecto cliente en modo réplica → etapas, campos, estados y sprints →
regla de réplica → publicación en Presentation → informe semanal por correo.**

No cubre: operar la AI Factory (`ops_factory_*`, `ops_generate_chain`), reportar bugs (`bugs-agent`),
ni lo operativo de Dynamo como plataforma (deploys, flags de proceso, IaC, scripts de reseteo). Eso
vive en el runbook interno, citado en §8.

> **Regla de oro:** lo que no esté marcado `[verificado]` se prueba primero con el `dry_run` o el
> preview de la tool, y se lee la respuesta. Nunca inventes un shape ni un valor de catálogo:
> leelo con `ops_planner_config_get`, `ops_taxonomy_list` o `ops_stage_list`. Si algo de acá
> contradice a la descripción de la tool, **gana la tool** (`mcp/tools.mjs` de ops-dynamo es el contrato).

Superficie verificada contra ops-dynamo `main` 3.85.0 (68 tools en `mcp/tools.mjs`, 65 sin `ops_token_*`), 2026-11-18. Gateway: PROD ops-mcp 3.83.0 (64 `ops_*`, sin `ops_epic_list`); QA 3.84.0 (65, suma `ops_epic_list`).

---

## 0. Antes de la primera llamada

### 0.1 Cargar las tools

Las tools del conector son diferidas. Sin cargarlas, la primera llamada falla con `InputValidationError`:

```
ToolSearch({ query: "+ops_", max_results: 80 })
ToolSearch({ query: "+auth_", max_results: 30 })
```

Si no aparecen `ops_replica_mode_get/set`, `ops_stage_*` o `ops_plan_snapshot`, el conector de
claude.ai tiene **cacheada** una lista vieja: desconectalo y reconectalo, o abrí una sesión nueva
`[verificado 2026-10-12]`. `ops_projects` muestra `replica_mode` aunque la lista esté vieja.

### 0.2 Ambiente e identidad

| | QA | PROD |
|---|---|---|
| Endpoint MCP (gateway) | `https://mcp-qa.dynamotech.co/mcp` | `https://mcp.dynamotech.co/mcp` |
| UI de ops | `https://ops-qa.dynamotech.co` | `https://ops.dynamotech.co` |
| Presentation (lo que ve el cliente) | `https://www.qa.dynamotech.co/app` | `https://www.dynamotech.co/app` |

1. `dynamo_session_status({})` — confirmá **a qué ambiente** apunta el conector y con qué usuario.
   **QA primero, siempre.** PROD solo con orden explícita del humano.
2. `ops_projects({})` — los proyectos que ves, cada uno con `replica_mode`.
3. Toda escritura exige un token con scope `write`. Con scope `read` la respuesta es
   `[ops] scope 'read' cannot call <tool> — requires a write token`. Para explorar sin riesgo,
   pedí scope `read` al consentir el conector.

### 0.3 Permisos (quién puede qué)

| Nivel | Qué es | Alcanza para |
|---|---|---|
| **miembro** | Tiene la app `ops` en el proyecto | Leer: `ops_plan_snapshot` (vista interna), `ops_stage_list`, `ops_planner_config_get`, `ops_replica_mode_get` |
| **PA** (project-admin) | `is_admin` del proyecto (un GA cuenta como PA) | Toda la Configuración: etapas, campos, estados, sprints, `ops_planner_config_set`, publicar, envíos programados, `ops_project_config_copy` (PA de **los dos** proyectos) |
| **GA** (global-admin) | Admin de la plataforma | Crear organización y proyecto, habilitar apps, **modo réplica**, **reglas de réplica** (`kind: "replica"`), interruptor del outbox |

Sin el nivel pedido, la tool falla cerrada con un mensaje explícito (nunca devuelve "vacío").
Un project-admin no puede crear la regla de réplica ni activar el modo réplica: pedíselo a un GA.

### 0.4 `project_id`: siempre el uuid

Casi todas las tools aceptan nombre o uuid, y si **omitís** `project_id` caen a un proyecto por
defecto del servidor. Pasá **siempre el uuid** explícito: hay proyectos con nombres parecidos
(un mismo cliente puede tener un proyecto de PQRS y otro de plan de trabajo) y un nombre equivocado
escribe en el proyecto equivocado. `ops_replica_mode_*` y las tools `auth_*` solo aceptan uuid.

---

## 1. Modelo mental

1. Jerarquía: **proyecto** (auth) › **épica** (tema o cliente) › **ítem** (árbol por `parent_id`).
2. Tres dimensiones **independientes** del plan:
   - **Épica** — de qué cliente o tema es la tarea.
   - **Etapa** — la entrega comprometida. Máximo 2 niveles (Etapa › Fase). Su `target_date` **es** el objetivo.
   - **Sprint** — la cadencia (p. ej. semanal). Un sprint **nunca** es una fase.
3. **Hito** = un ítem con `is_milestone: true`, dibujado como ◆ en su fecha de fin efectiva. No hay tabla de
   hitos: `ops_milestone_*` y `phase_field` están **retirados**.
4. Un ítem sin `start_date`/`end_date` **hereda** las de su sprint. Su etapa efectiva es la propia o la de su ancestro.
5. **El equipo trabaja en un solo lugar:** el proyecto interno de operación (en Dynamo, «Dynamo Operations»),
   con **una épica por cliente**.
6. Una **regla de réplica** (solo GA) copia esa épica, filtrada por un tag de visibilidad, a **una** épica del
   **proyecto cliente**.
7. El proyecto cliente está en **modo réplica**: su contenido lo escribe solo la regla. La configuración
   (estados, campos, etapas, publicación, envíos) sigue editable.
8. Todo es motor genérico + configuración por proyecto, **apagado por defecto** (sin configuración = planner apagado).
9. **Ops calcula y genera** un HTML autocontenido, versionado e inmutable. **Presentation solo lo muestra**
   en `/app/c/<projectId>/plan` a los usuarios con la app `presentation` en ese proyecto.
10. **El cliente nunca tiene la app `ops` ni es project-admin.** Ve solo Presentation.

```
 Proyecto interno (origen)                       Proyecto cliente (destino, MODO RÉPLICA)
 └─ Épica «<cliente>» ── tareas reales           └─ Épica destino ── clones de solo lectura
        │  tag de visibilidad = visible                     ▲
        └────────── regla de réplica (GA) ──────────────────┘
                                                            │ ops_client_publish
                                                            ▼
                                     HTML versionado ──► Presentation /app/c/<projectId>/plan
                                                            │ ops_automation_* (runner del servidor)
                                                            ▼
                                     Informe semanal por correo (apagado hasta orden humana)
```

---

## 2. Inventario de la superficie

| Grupo | Tools | Permiso | Gotcha |
|---|---|---|---|
| Leer el plan | `ops_projects`, `ops_plan_snapshot`, `ops_list`, `ops_status_history` | miembro (`view: "client"` exige PA) | `ops_plan_snapshot {view:"client"}` es la previa de publicar: trae `client.publishable` y `client.blockers` |
| Configuración del planner | `ops_planner_config_get`, `ops_planner_config_set`, `ops_status_semantics_set` | get: miembro · set: PA | `excluded_words` **reemplaza** la lista: mandá la unión |
| Campos y catálogos | `ops_custom_field_upsert`, `ops_custom_field_archive`, `ops_taxonomy_list`, `ops_taxonomy_upsert`, `ops_taxonomy_archive` | PA | `value_type` (`catalog`/`text`/`number`) es **inmutable** una vez creado |
| Etapas | `ops_stage_list`, `ops_stage_upsert`, `ops_stage_archive` | list: miembro · resto: PA | Renombrar es seguro (todo se ancla por id) |
| Alta desde plantilla | `ops_project_config_copy`, `ops_sprint_series_add` (las épicas no: las épicas las crea un humano en la UI; por MCP solo se renombran con id, y su `id` sale de `ops_epic_list`) | PA (copy: de los dos) | `ops_project_config_copy` tiene `dry_run` **default false**: pasá `true` primero |
| Épicas y sprints | `ops_epic_list` (cualquier miembro; solo en QA 3.84.0, no en PROD 3.83.0), `ops_epic_upsert` (PA; solo renombra o mueve con `id`, nunca crea), `ops_epic_archive` (PA; `archived:false` reactiva), `ops_sprints` (lectura, sin parámetros), `ops_sprint_add/update/delete` (miembro del proyecto con escritura) | ver Tools | `ops_sprint_delete` solo con 0 ítems. `ops_sprint_activate` está deprecada y no hace nada: el sprint activo sale de las fechas |
| Modo réplica | `ops_replica_mode_get`, `ops_replica_mode_set` | get: miembro · set: **GA** | **Irreversible.** `dry_run` default **true** |
| Réplica | `ops_sync_rule_add/update/list/preview/resync`, `ops_sync_runs`, `ops_sync_rule_revisions`, `ops_sync_link_list`, `ops_sync_engine_switch` | **GA** para todo lo `kind: "replica"`; runs/revisions también PA del origen | Una regla `replica` nace **inactiva** (borrador) |
| Publicación | `ops_client_publish`, `ops_client_unpublish`, `ops_client_publication_get`, `ops_client_publication_list` | PA (+ write) | `ops_client_publish` tiene `dry_run` **default false**: pasá `true` primero |
| Correo | `ops_email_template_upsert/get/archive`, `ops_automation_list/get/set/run/test_send/runs` | PA (+ write para escribir o encolar) | Ninguna tool envía: **encolan**; el servidor envía |
| Organización y acceso | `auth_list_organizations`, `auth_create_organization`, `auth_set_organization_branding`, `auth_create_project`, `auth_set_project_app`, `auth_add_project_member`, `auth_invite_user`, `auth_set_app_access`, `auth_list_project_apps`, `auth_list_project_app_access`, `auth_list_project_members` | GA (salvo `auth_set_app_access`: también PA) | `auth_create_organization` y `auth_create_project` **no son idempotentes**: listá antes |

### 2.1 Gaps conocidos (no los inventes por otro camino)

| Gap | Qué hacer |
|---|---|
| Logo, favicon y otros assets de marca de la organización | No hay tool: `auth_set_organization_branding` solo cambia `primary_color` / `primary_color_dark`. El logo se carga en la consola de auth (staff Dynamo). Sin logo, el plan sale con los colores de la organización o la marca de Dynamo |
| Ver el plan "como lo ve el cliente" | Presentation no tiene MCP. Usá `ops_client_publication_get {include_html: true}` (lo servido) u `ops_client_publish {dry_run: true, include_html: true}` (lo que se publicaría) |
| Vista previa en pestaña nueva (`/plan-preview/<ticket>`) | Solo UI de ops |
| Vaciar un destino que ya tiene clones para poder activarle el modo réplica | No hay tool. Es un script interno de ops-dynamo con orden expresa de Daniel (§8) |
| Apagar el modo réplica | **No existe** en ningún camino (ni tool, ni ruta, ni consola) |
| Enviar correo "ya" | No hay envío síncrono: `ops_automation_run {dry_run:false}` y `ops_automation_test_send` encolan y el runner del servidor envía |

---

## 3. Reglas de producto que no se negocian

1. **Modo réplica: se configura una sola vez y no se desactiva.** Solo se activa con el proyecto en **0 ítems**
   (de cualquier estado, incluidos archivados). Orden obligatorio: **proyecto vacío → configurar → activar modo réplica → regla**.
2. **En un proyecto en modo réplica no se crean tareas** ni se edita estado, fechas, épica, etapa, notas,
   adjuntos ni vínculos. Todo eso responde `409 REPLICA_MODE_READONLY`, **también para un GA**. Se edita el
   **origen** y la regla lo replica. Lo que sí se edita en el destino es **configuración**: estados y su
   semántica, campos personalizados, etapas, palabras excluidas, publicación y envíos.
3. **El cliente nunca recibe la app `ops`, ni `auth`, ni `is_admin`.** Otorgar `auth` lo **promueve** a project-admin.
   El único acceso de un usuario del cliente es `presentation`.
4. **Nunca invites usuarios del cliente ni enciendas envíos sin orden explícita del humano** responsable,
   en esa conversación. "Seguro lo quiere" no es una orden.
5. **Correo:** en QA y desarrollo solo sale a la allowlist de dominios internos (`@dynamotech.co`); cualquier
   otro destinatario se descarta en silencio. En PROD **no hay allowlist**: encender una automatización allá
   manda correo real al cliente.
6. **Marca blanca:** el plan publicado y el correo salen con la marca de la **organización** del proyecto
   (auth). Colores: `auth_set_organization_branding`. No hay literales de cliente en el código.
7. **Las automatizaciones no son de solo lectura.** Hay dos cosas que se llaman parecido y ninguna es inocua:
   - **⚡ AUTOMATION** en la UI de ops (`/automation`) es el **panel de control de la AI Factory**: solo aparece
     en proyectos de la fábrica (los que tienen el campo `dispatch_mode`) y sus interruptores mueven la fábrica real.
     **No es** el lugar de los envíos al cliente. No lo toques.
   - **Envíos programados** (`ops_automation_*`, pestaña de la Configuración, solo PA) publican el plan y mandan
     correo. `ops_automation_run {dry_run:false}`, `ops_automation_test_send` y `ops_automation_set {enabled:true}`
     **escriben y encolan**.
8. **Nunca modo réplica** en un proyecto con datos, en un proyecto de la AI Factory ni en el proyecto interno.
   Nunca "para probar".
9. **Sin secretos ni datos de cliente** en notas, PRs ni logs: solo ubicación y política.

---

## 4. Playbook: alta de un cliente nuevo (en QA primero)

Necesitás antes: nombre y `slug` de la organización (únicos en la plataforma) y sus colores; nombre del
proyecto cliente; un **proyecto plantilla** (con DRIs genéricos, sin nombres de personas); el proyecto
interno de origen y la épica del cliente; fecha de inicio, duración y cantidad de sprints; las etapas
comprometidas con sus fechas objetivo; quién del staff administra el proyecto.

En los ejemplos: `<ORG_UUID>`, `<CLIENTE_UUID>` (proyecto cliente), `<ORIGEN_UUID>` (proyecto interno),
`<PLANTILLA_UUID>`, `<EPICA_ORIGEN_ID>` y `<EPICA_DESTINO_ID>` (enteros), `<STAGE_*_UUID>`. Son placeholders:
reemplazalos por lo que te devuelvan las tools.

### Paso 1 — Organización y marca blanca (GA)

```
auth_list_organizations({})                                   // ¿ya existe? no dupliques
auth_create_organization({ name: "Cliente Ejemplo S.A.S.", slug: "cliente-ejemplo",
                           primary_color: "#1F4E79", primary_color_dark: "#0B2740" })
auth_set_organization_branding({ organization_id: "<ORG_UUID>", primary_color: "#1F4E79" })   // retoque posterior
```

**Verificá:** `auth_list_organizations` devuelve la organización con su `id` y sus colores. Anotá `<ORG_UUID>`.
Un `slug` repetido falla con `23505`.

### Paso 2 — Proyecto cliente, apps y staff (GA)

```
auth_list_projects({})                                        // ¿ya existe el nombre en esa organización?
auth_create_project({ name: "Cliente Ejemplo · Plan de trabajo", organization_id: "<ORG_UUID>" })
auth_set_project_app({ project_id: "<CLIENTE_UUID>", app: "ops", enabled: true })
auth_set_project_app({ project_id: "<CLIENTE_UUID>", app: "presentation", enabled: true })
auth_add_project_member({ ... })  /  auth_invite_user({ email: "<staff>@dynamotech.co", project_id: "<CLIENTE_UUID>",
                                                        apps: ["ops"], is_admin: true })   // SOLO staff
```

El proyecto nace sin apps y con los GA como project-admin. Habilitar una app en el proyecto no le da acceso a nadie más.
Una app no habilitada se **saltea en silencio** al invitar.

**Verificá:** `auth_list_project_apps` → `ops` y `presentation` habilitadas; `auth_list_project_members` → solo staff.

### Paso 3 — Configuración desde la plantilla (PA de los dos)

```
ops_project_config_copy({ from_project: "<PLANTILLA_UUID>", to_project: "<CLIENTE_UUID>", dry_run: true })
```

Partes (`parts`, default todas): `statuses` (estados + semántica), `fields` (campos y catálogos), `dri`,
`planner_config`, `excluded_words` (unión), `stages` (estructura **sin fechas**).
**Nunca** copia ítems, sprints, reglas, automatizaciones ni los campos reservados de la fábrica
(`dispatch_mode`, `ticket_type`, `qa_verified`, `triage_sugerido`, `ci_flow`), ni `enabled`,
`client_publish_enabled` o `client_reply_to`.

Leé el reporte entero: `dri.created` no debe traer nombres de personas; `fields.skipped` debe listar los
reservados de la fábrica; `conflicts` vacío en un proyecto nuevo. Si está bien, repetí con `dry_run: false`.
Es atómica e idempotente. `overwrite: true` solo para **pisar** valores distintos del destino (un conflicto de
`value_type` nunca se pisa).

**Verificá:** `ops_planner_config_get({ project_id: "<CLIENTE_UUID>" })` → `configured: true`, `enabled: false`;
`ops_taxonomy_list({ project_id: "<CLIENTE_UUID>" })` trae estados, DRIs y `custom_fields`; una segunda corrida
da `created: 0` y `conflicts: 0`.

### Paso 4 — Campos personalizados y tag de visibilidad

La regla de réplica decide qué viaja por un **campo catálogo del ORIGEN** (p. ej. `visible_cliente` con valores
`si`/`no`). Sin tag o con un valor desconocido, la tarea **no** viaja (fail-closed). Si la plantilla no lo trae:

```
ops_custom_field_upsert({ project_id: "<ORIGEN_UUID>", field_key: "visible_cliente", label: "Visible al cliente",
                          value_type: "catalog" })
ops_taxonomy_upsert({ project_id: "<ORIGEN_UUID>", kind: "cf:visible_cliente", value: "si", label: "Sí" })
ops_taxonomy_upsert({ project_id: "<ORIGEN_UUID>", kind: "cf:visible_cliente", value: "no", label: "No" })
```

Los campos de entregable, cantidad, peso, código y título visibles al cliente se mapean en la configuración
del planner del **proyecto cliente** (`deliverable_field`, `quantity_field`, `weight_field`, `code_field`,
`title_field`, `client_visible_field` + `client_visible_value`/`client_hidden_value`; también `dependency_field` (texto con códigos de predecesoras), `client_text_fields` (hasta 3 campos de texto con etiqueta para el cliente), `client_views`/`client_panels`, `compliance_thresholds` y `health_rule`). Un campo mapeado debe
existir, estar activo y tener el `value_type` correcto (catálogo para entregable y visibilidad, número para
cantidad y peso, texto para título). Si el cliente mapea `client_visible_field`, los clones tienen que traer
ese tag: incluilo en el `field_map` de la regla (paso 9) y confirmalo con el `dry_run` de publicar, que bloquea
"tareas sin tag de visibilidad".

**Verificá:** `ops_taxonomy_list({ project_id: "<ORIGEN_UUID>" })` → en `custom_fields`, `visible_cliente` con sus dos valores
(la tool solo acepta `project_id`: trae estados, DRIs, roles y todos los campos con su catálogo).

### Paso 5 — Estados: semántica y etiqueta para el cliente (PA)

Cada estado del proyecto cliente necesita `client_label` (publicar se bloquea si falta) y su rol en el cálculo:

```
ops_status_semantics_set({ project_id: "<CLIENTE_UUID>", statuses: [
  { status_value: "todo",        progress_pct: 0,   status_role: "open",    client_label: "Por iniciar" },
  { status_value: "in_progress", progress_pct: 50,  status_role: "active",  client_label: "En curso" },
  { status_value: "done",        progress_pct: 100, status_role: "done",    client_label: "Completado" },
  { status_value: "blocked",     progress_pct: 0,   status_role: "blocked", client_label: "Detenido" }
]})
```

Los `status_value` son los del proyecto (leelos en `status` de `ops_taxonomy_list({ project_id })`); los de arriba son ilustrativos.
`status_role` ∈ `open, active, review, done, on_hold, blocked, at_risk, excluded, archived`; `excluded` no cuenta para nada.

**Verificá:** `ops_planner_config_get` → la semántica de cada estado con su `client_label`.

### Paso 6 — Serie de sprints (PA)

```
ops_sprint_series_add({ project_id: "<CLIENTE_UUID>", start_date: "2026-01-05", duration_days: 7,
                        count: 12, name_pattern: "Sprint {n}", first_number: 1 })
```

Fin inclusivo (`start + duración − 1`), sin huecos. Atómica: si uno se solapa con un sprint existente, no crea
ninguno (409 con el que choca). Máximo 60. El origen necesita sprints que se solapen con los del destino: el clon
cae en el sprint del destino que se solapa con sus fechas efectivas (`sprint_mode: "overlap"`).

**Verificá:** `ops_sprints({ project_id: "<CLIENTE_UUID>" })` → N sprints contiguos desde `start_date`.

### Paso 7 — Etapas y palabras excluidas (PA, en los dos proyectos)

Las etapas existen en el origen (las usa el equipo) **y** en el destino (las ve el cliente); la regla las une por id.

```
ops_stage_upsert({ project_id: "<CLIENTE_UUID>", name: "Etapa 1", client_label: "Implementación",
                   sort: 1, start_date: "2026-01-05", target_date: "2026-02-27" })      // → stage.id
ops_stage_upsert({ project_id: "<CLIENTE_UUID>", name: "E1.F1", parent_id: "<STAGE_E1_UUID>",
                   sort: 1, start_date: "2026-01-05", target_date: "2026-01-30" })
ops_stage_upsert({ id: "<STAGE_UUID>", sort: 2 })                                        // reordenar / renombrar
```

- Poné `target_date` **propia en cada etapa raíz**: sin ella el objetivo se deriva de sus fases y, si ninguna tiene,
  queda "Sin fecha objetivo" en el semáforo.
- Las fechas de una fase deben caber en las de su etapa (`STAGE_DATES`). Máximo 2 niveles (`STAGE_DEPTH`).
- En el proyecto interno, que tiene varios clientes, pasá `epica_id` para que la etapa sea de **esa** épica.
- Si el paso 3 copió `stages`, solo poné las fechas (`ops_stage_upsert` con `id`).

Palabras excluidas (bloquean publicar si aparecen en texto visible al cliente; mínimo 4 letras, sin distinguir
mayúsculas ni tildes). **Reemplaza** la lista: leela y mandá la unión. Incluí nombres de otros clientes, de
personas del staff y términos internos (precios, costos).

```
ops_planner_config_get({ project_id: "<CLIENTE_UUID>" })                  // leé excluded_words actual
ops_planner_config_set({ project_id: "<CLIENTE_UUID>", excluded_words: ["<existentes...>", "<nuevas...>"] })
```

**Verificá:** `ops_stage_list({ project_id })` → árbol con `target_date` en cada raíz y `dates_derived.target: false`;
`ops_planner_config_get` → `excluded_words` completo.

### Paso 8 — Épica destino y MODO RÉPLICA (GA, irreversible)

> **Callout irreversible.** `ops_replica_mode_set {dry_run:false}` no se puede deshacer por ningún camino.
> Hacelo solo sobre el proyecto cliente **recién creado y vacío**, con orden del humano. Alternativa no destructiva:
> no hay; si dudás, no lo actives y preguntá.

1. Pedile a un humano que cree la épica destino **antes**, en la UI (Configuración del proyecto; el motor nunca crea épicas
   en un destino en modo réplica): las épicas las crea un humano en la UI; por MCP solo se renombran con id. `ops_epic_upsert` sin `id` rechaza la llamada (ops-mcp 3.82.0).
   Verificá que existe con `ops_list({ project: "<CLIENTE_UUID>", epica: "Plan de trabajo" })` y anotá su id → `<EPICA_DESTINO_ID>`.
   El `id` también sale de `ops_epic_list({ project_id: "<CLIENTE_UUID>", include_archived?: true })` (solo lectura, cualquier miembro;
   devuelve `{id, name, archived, project_id}`; lo trae ops-mcp 3.84.0, QA: el gateway PROD estaba en 3.83.0 al 2026-11-13, sin la tool).
   Una épica archivada se reactiva con `ops_epic_archive({ id, archived: false })`, no con `ops_epic_upsert`.
2. Preflight: `ops_replica_mode_set({ project_id: "<CLIENTE_UUID>", dry_run: true })` →
   debe dar `item_count: 0`, `factory_project: false`, `conflicts: []`.
3. Activar: `ops_replica_mode_set({ project_id: "<CLIENTE_UUID>", dry_run: false })` → `{ applied: true }`.
   Repetirla da `{ applied: false, already: true }`. No existe `enabled`: pasarlo es error de validación.

**Verificá:** `ops_replica_mode_get({ project_id: "<CLIENTE_UUID>" })` → `replica_mode: true`, `enabled_by`, `enabled_at`;
`ops_projects` lo muestra con `replica_mode: true`.

### Paso 9 — Regla de réplica (GA)

```
ops_sync_rule_add({
  name: "Cliente Ejemplo → plan",
  kind: "replica",
  source_project_id: "<ORIGEN_UUID>",  source_epica: "<EPICA_ORIGEN_ID>",
  target_project_id: "<CLIENTE_UUID>", target_epica: "<EPICA_DESTINO_ID>",
  visibility:    { field_key: "visible_cliente", visible_value: "si", hidden_value: "no" },
  status_policy: { map: { "todo": "todo", "in_progress": "in_progress", "done": "done", "descartado": "$hide" },
                   on_unmapped: "hold" },
  field_map: [
    { to: "title",        from: ["title"] },
    { to: "start_date",   from: ["$eff_start"] },
    { to: "end_date",     from: ["$eff_end"] },
    { to: "is_milestone", from: ["is_milestone"] },
    { to: "cf:visible_cliente", from: ["cf:visible_cliente"] }
  ],
  owner_map:    { "<dri origen visible>": "<dri destino>" },
  target_owner: "<dri genérico del destino>",
  sprint_mode:  "overlap",
  stage_map:    { "<STAGE_ORIGEN_UUID>": "<STAGE_DESTINO_UUID>" },
  stage_policy: { on_unmapped: "none" }
})
```

Vocabulario cerrado `[verificado contra el schema de la tool]`:

| Clave | Reglas |
|---|---|
| `visibility` | Obligatoria. `hidden_value` oculta la tarea **y todo su subárbol** |
| `status_policy.map` | Obligatorio. Estado sin entrada **no viaja**; `"$hide"` retira el clon. `on_unmapped` solo admite `"hold"` |
| `field_map[].to` | `title`, `priority`, `seq_order`, `start_date`, `end_date`, `is_milestone`, `cf:<field_key>`. Nunca `owner`/`status` (van por `owner_map`/`status_policy`). Lo no listado **no viaja**; `is_milestone` solo si lo declarás |
| `field_map[].from` | Fuentes en orden, gana la primera no vacía: las mismas de `to` más `$eff_start`, `$eff_end`, `$const:<valor>` |
| `field_map[].value_map` | `{origen: destino}` por entrada, para destinos catálogo o texto |
| `filters` | Solo réplica: `[{field: status\|priority\|cf:<k>, op: in\|not_in, values, applies_to: root (default)\|any}]`; en update reemplaza la lista |
| `owner_map` / `target_owner` | El responsable **nunca** viaja salvo que esté mapeado; el resto recibe `target_owner` |
| `stage_map` | `{uuid etapa origen: uuid etapa destino}` por id (leé ambos con `ops_stage_list`) |
| `stage_policy.on_unmapped` | `"none"` (viaja sin etapa, con aviso) o `"hold"` (no viaja) |

Los DRIs que el cliente puede ver con su nombre se marcan **a mano** en el destino:
`ops_taxonomy_upsert({ project_id: "<CLIENTE_UUID>", kind: "dri", value: "<dri>", client_visible: true })`
(la marca no se copia desde la plantilla).

Después, en este orden:

```
ops_sync_rule_preview({ rule_id: <id> })           // sin estados sin mapeo, stages.unmapped vacío, sin inválidos
ops_sync_rule_update({ id: <id>, active: true })   // te registra como approved_by
ops_sync_rule_resync({ rule_id: <id> })            // pasada completa (idempotente)
```

**Verificá:** `ops_sync_rule_list({ target_project_id: "<CLIENTE_UUID>" })` → `ACTIVA`, `pendientes=0`;
`ops_sync_runs({ rule_id })` → `created` = tareas visibles de la épica origen y `errors: 0`;
`ops_sync_link_list({ rule_id })` → el mismo conteo; `ops_plan_snapshot` del cliente da los mismos `kpis` y `stages` que
`ops_plan_snapshot({ project_id: "<ORIGEN_UUID>", epica_id: <EPICA_ORIGEN_ID> })`.
Si `created` es 0, mirá el interruptor: `ops_sync_engine_switch({})` debe decir outbox PRENDIDO (solo un GA lo prende).

### Paso 10 — Encender el planner y publicar (PA)

```
ops_planner_config_set({ project_id: "<CLIENTE_UUID>", enabled: true, client_publish_enabled: true,
                         client_reply_to: "<buzón del equipo>" })        // nunca el correo personal de quien configura
ops_plan_snapshot({ project_id: "<CLIENTE_UUID>", view: "client" })       // client.publishable: true, blockers vacío
ops_client_publish({ project_id: "<CLIENTE_UUID>", dry_run: true })       // blockers_total: 0 + lista de project-admins
ops_client_publish({ project_id: "<CLIENTE_UUID>" })                      // escribe: "PUBLICADA versión N"
```

El `dry_run` bloquea y lista cada caso de: palabra excluida, referencia `#N` a una tarea interna, estado sin
`client_label`, tarea sin tag de visibilidad. Mismo contenido que la versión vigente → `unchanged: true` (sin versión nueva).
Publicar exige el planner encendido, `client_publish_enabled` y el ambiente habilitado; si no:
`publicación al cliente deshabilitada en este ambiente`. **Nunca envía correo.**

**Verificá:** `ops_client_publication_list` → `serving_version: N`; `ops_client_publication_get` → `current: true`,
`serving: true`, `sha256`. En Presentation, un usuario con la app `presentation` en ese proyecto ve
`/app/c/<CLIENTE_UUID>/plan`; sin acceso o sin publicación, el mensaje es siempre el mismo `plan de trabajo no disponible`.

### Paso 11 — Informe semanal por correo (PA; se deja APAGADO)

```
ops_email_template_upsert({ project_id: "<CLIENTE_UUID>", name: "Informe semanal",
  subject: "{{report_title}} — {{project_name}}", html: "<p>Etapa actual: {{current_stage}}</p> ...", dry_run: true })
ops_automation_set({ project_id: "<CLIENTE_UUID>", kind: "email_digest", name: "Informe semanal",
  cadence: "weekly", weekdays: [1], at_time: "07:00", tz: "America/Bogota",
  template: "Informe semanal", publish_first: true })                     // nace enabled: false
ops_automation_run({ project_id: "<CLIENTE_UUID>", id: <id> })            // dry_run default true: renderiza, no envía
ops_automation_test_send({ project_id: "<CLIENTE_UUID>", id: <id> })      // encola una prueba SOLO a quien llama
ops_automation_runs({ project_id: "<CLIENTE_UUID>", automation_id: <id> }) // trigger: test, status: succeeded
```

- La plantilla es segura (`{{var}}`, `{{#if}}`, `{{#each lista limit=N}}`) y se valida antes de guardar: variable
  desconocida (el error la nombra), HTML inseguro (`<script>`, `on*=`, `javascript:`, imágenes de hosts no permitidos) o >100 KB
  son error, nunca se limpia en silencio. Probá siempre con `dry_run: true`. Variables: `report_title`, `project_name`,
  `org_name`, `as_of_label`, `sprint_label`, `next_sprint_label`, `current_stage`, `plan_url`, `health_label`,
  `compliance_*`, `tasks_total`, `late_count`, los tokens de marca (`brand_*`, `logo_header_url`, `logo_avatar_url`) y una
  lista por cada `key` de las listas de la automatización (lista completa: descripción de la tool).
- `lists` (≤8) son las secciones del correo (si las omitís al crear, salen las cinco por defecto), con filtros (`role_in`, `owner_in`, `epica_in`, `sprint`, `stage`,
  `stage_id`, `changed_to_role_in_sprint`, `late`, `has_code`, `has_field`). Reemplaza el set entero.
- Destinatarios: `recipient_user_ids` (≤10) son **user ids** con la app `presentation` en el proyecto, nunca emails libres.
  Candidatos: `ops_automation_get({ project_id, id, include_candidates: true })`.
- `publish_first: true` (default): si publicar se bloquea, no sale correo.
- Encender (`ops_automation_set({ id, enabled: true, recipient_user_ids: [...] })`) exige planner + publicación habilitados
  y ≥1 destinatario. **Solo con orden explícita del humano.** Límites: 1 corrida manual por minuto, 50 correos/día/proyecto.

**Verificá:** `ops_automation_list({ project_id })` → la automatización existe, `enabled: false`, próxima corrida calculada.

### Paso 12 — Verificación final de acceso (obligatoria)

1. `auth_list_project_app_access({ project_id: "<CLIENTE_UUID>" })` → ningún usuario del cliente con `ops` (los GA no aparecen: son staff).
2. `auth_list_project_members({ project_id: "<CLIENTE_UUID>" })` → ningún usuario del cliente con `is_admin: true`.
3. `ops_client_publish({ project_id: "<CLIENTE_UUID>", dry_run: true })` → la lista de project-admins coincide con (2) y es solo staff.

Si falla: `auth_set_app_access({ project_id, app: "ops", granted: false, email })` o `auth_remove_project_member` y
re-invitar sin admin. Cuando el humano ordene dar acceso al cliente:
`auth_invite_user({ email, project_id: "<CLIENTE_UUID>", apps: ["presentation"], is_admin: false })` — y repetí este paso.

Avisá al humano lo que queda manual: logo de la organización (consola), destinatarios y encendido del correo,
invitación de usuarios del cliente, y el paso a PROD.

---

## 5. Operación del día a día

| Necesidad | Cómo |
|---|---|
| Cambiar una tarea, su estado, fechas o etapa | En el **origen** (`ops_update` sobre la tarea del proyecto interno). El clon cambia en ≤ 1 tick |
| Asignar etapa u hito | `ops_update({ id, stage_id })` / `ops_update({ id, is_milestone: true })` en el origen. El hito necesita fecha de fin efectiva para dibujarse |
| Agregar una etapa nueva | Crearla en los dos proyectos (paso 7) y sumar el par a `stage_map` con `ops_sync_rule_update({ id, stage_map: {...todo el mapa...}, expected_version })` — el mapa se **reemplaza** entero |
| Archivar una etapa | `ops_stage_archive({ id, reassign_to: "<otra>" \| null })`. Si está en un `stage_map` → 409 `PLANNER_REFERENCED`: sacala del mapa primero |
| Republicar | `ops_client_publish {dry_run:true}` → sin `dry_run`. Se guardan las últimas 20 versiones |
| **Pánico**: el cliente ve algo que no debía | `ops_client_unpublish({ project_id })` → Presentation responde "no disponible" al instante. Corregí en el origen y republicá (versión nueva) |
| "¿Por qué no viaja esta tarea?" | `ops_sync_rule_preview({ rule_id, item_id: <id origen> })` → motivo. Causas típicas: tag de visibilidad ≠ visible (o oculto en un ancestro), estado sin mapeo, etapa sin `stage_map` con `hold`, sin sprint que se solape |
| Historial de una tarea en la réplica | `ops_sync_runs({ item_id })`; corridas: `ops_sync_runs({ rule_id })`; detalle: `ops_sync_runs({ run_id })` |
| Quién cambió la regla | `ops_sync_rule_revisions({ rule_id })` |
| Salud de la regla | `ops_sync_rule_list({ target_project_id })` → `health.pending`, `health.degraded`, `paused_reason` (`authority_revoked`: quien la aprobó perdió permisos; `writer_unavailable`: problema de plataforma, escalá) |

---

## 6. Errores comunes

| Síntoma | Causa | Qué hacer |
|---|---|---|
| `409 REPLICA_MODE_READONLY` al crear o editar tareas en el cliente | Es el comportamiento: el destino lo escribe la regla | Editá el origen |
| `409 REPLICA_MODE_NOT_EMPTY` (con el conteo) | El proyecto tiene ítems | En un proyecto nuevo, revisá qué se creó de más. Un destino con clones solo se vacía con el procedimiento interno (§8), por orden de Daniel |
| `409 REPLICA_MODE_PREFLIGHT` | Proyecto de fábrica, origen de otra réplica, mirror, intake o regla sin épica destino | Resolvé el conflicto que lista el reporte |
| `409 REPLICA_MODE_REQUIRED` al activar la regla | El destino no está en modo réplica | Paso 8 antes del 9 |
| `REPLICA_MODE_TARGET_EPICA_REQUIRED` | La regla no tiene `target_epica` | Creá la épica destino y pasala |
| `422 EPICA_NOT_FOUND` al crear o mover un ítem (`ops_add`/`ops_update`, intake, sync) | La épica por nombre no existe en ESE proyecto: ningún camino de escritura crea épicas | El mensaje lista las épicas activas; pedile a un humano que la cree en la UI (Configuración del proyecto) o usá una de la lista |
| `422 EPICA_ARCHIVED` | La épica está archivada: no admite ítems nuevos ni movimientos (un ítem que ya vive ahí puede mandar su mismo nombre sin que cuente como movimiento) | Reactivala con `ops_epic_archive({ id, archived: false })` (id por `ops_epic_list({ include_archived: true })`) |
| `409 EPICA_DUPLICATE` al renombrar con `ops_epic_upsert` | Ya existe una épica con ese nombre en el proyecto (el mensaje avisa si la existente está archivada) | Elegí otro nombre o reactivá la existente |
| `REPLICA_VERSION_CONFLICT` | Alguien cambió la regla después de tu lectura | Releé con `ops_sync_rule_list` y reintentá con el `expected_version` nuevo |
| `... requiere ser administrador de ESE proyecto (project-admin)` | Sos miembro, no PA | Pedí PA a un GA |
| `[ops] <tool>: solo un global-admin ... una réplica` | La réplica es de GA | Pedíselo a un GA |
| `phase_field_retired` / `retired_view_key` | Claves viejas (`phase_field`, `grid`, `timeline`, `charts`, `goals`, `by_phase`) | Usá Etapas y `table`, `gantt`, `dashboard`, `stages`, `by_stage` |
| `ops_milestone_upsert` no existe | Retirado | `ops_stage_upsert` con `target_date`, o `is_milestone` en la tarea |
| `STAGE_DATES` / `STAGE_DEPTH` / `STAGE_NAME_DUP` / `STAGE_EPICA` | Fase fuera de las fechas de su etapa, 3 niveles, nombre repetido, épica distinta | Corregí el dato |
| `STAGE_IN_USE` / `STAGE_HAS_CHILDREN` / `PLANNER_REFERENCED` al archivar | Tiene tareas, fases activas o la usa una regla | `reassign_to`, archivá las fases antes, o quitala del `stage_map` |
| Publicar bloqueado (`blockers_total > 0`) | Palabra excluida, `#N` interno, estado sin `client_label`, tarea sin tag | El reporte dice cuál y dónde: corregí en el origen o en la configuración |
| `publicación al cliente deshabilitada en este ambiente` | El ambiente no tiene publicación encendida | Escalá al staff de plataforma; no hay workaround por MCP |
| Aviso `logo_not_configured` | La organización no tiene logo cargado | Consola de auth; no es un permiso |
| La regla no crea clones (`created: 0`) | Outbox apagado, tareas sin tag visible, estados sin mapeo | `ops_sync_engine_switch({})`, luego `ops_sync_rule_preview` con `item_id` |
| Un mismo UPDATE devuelve `changes: 0` sin error | El ítem es de un proyecto fuera de tu acceso (RLS) | Verificá el `project_id` y tus permisos |
| `auth_invite_user` no dejó la app | La app no estaba habilitada en el proyecto (se saltea en silencio) | Paso 2 y `auth_list_project_app_access` |
| No ves `ops_replica_mode_*` | Lista de tools cacheada por el conector | Reconectá el conector (§0.1) |

---

## 7. Qué NO hacer

- No activar el modo réplica en un proyecto con datos, de la AI Factory, en el interno, ni "para probar".
- No crear ni editar contenido en el proyecto cliente: se edita el origen. No crear reglas mirror ni intakes hacia un proyecto en modo réplica.
- No invitar usuarios del cliente, ni darles `ops`, `auth` o `is_admin`, sin orden explícita.
- No encender automatizaciones ni encolar envíos reales (`enabled: true`, `ops_automation_run {dry_run:false}`) sin orden explícita. En PROD es correo real.
- No publicar ni des-publicar en PROD sin orden explícita. En QA, preferí `dry_run`.
- No usar el panel ⚡ AUTOMATION de la UI de ops para nada de esto: controla la AI Factory.
- No elegir proyecto por nombre: siempre uuid.
- No copiar configuración desde una plantilla con DRIs que sean personas reales.
- No pegar valores de secretos ni datos del cliente en notas, PRs o logs.

---

## 8. Lo operativo de Dynamo (no está en esta skill)

Para staff de Dynamo, con acceso a Contextos (`~/dev/Dynamo/Contextos`, rama `qa`):

- Runbook interno del alta: `apps/productos/ops-dynamo/skills/alta-cliente-planner/SKILL.md`.
- Decisión y motores (réplica, publicación, envíos, D1–D58): `apps/productos/ops-dynamo/adrs/personalizados/motores-planeacion-replica-y-publicacion.md`.
- Flags de proceso, despliegues, IaC, credenciales de prueba (`credenciales-qa`, `credenciales-prod`) y scripts
  (`setup-planner-projects.mjs`, `import-backlog-xlsx.mjs`, `replica-destination-reset.mjs`): `apps/productos/ops-dynamo/CLAUDE.md`
  y el repo ops-dynamo (`docs/manuals/setup-planner-projects-qa.md`).
- Contrato de las tools: `mcp/tools.mjs` de ops-dynamo; paridad UI ↔ MCP ↔ HTTP: `ROUTE_GATES` en `ui/server.mjs`.
