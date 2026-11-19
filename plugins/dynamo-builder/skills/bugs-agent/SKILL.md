---
name: bugs-agent
description: Use when writing a Claude Code skill usable by anyone with zero context, or reporting a DynamoForms bug to DynamoSupport via MCP so it lands on the ops board ready for the factory. Covers the SKILL.md standard (English "Use when" description, zero assumed context, verified examples, explicit gaps and anti-patterns, plugin as single source with version bump and identical Contextos copy) and the "1 - Solicitud de Soporte" form (7ee5fffd-0322-44c1-9978-99813c796516) sent with forms_submit_private_response (global-admin or Dynamo Support admin, idempotency_key), webhooked to ops-dynamo's intake and classified by ops.intake_field_mappings; the bug/gap chain is generated in background and waits (root_not_todo) until Daniel moves the backlog root to todo; finding the ticket via forms_list_notifications, human upload link for attachments, forms_retry_notification, ops_intake_mapping_health, and an ops_add fallback (epica, repo, ticket_type, no reserved links, sprint active+1, acceptance criteria).
---

# bugs-agent — documentar skills + reportar bugs de DynamoForms al factory

Dos mundos en un solo documento, porque el segundo es el caso de prueba del
primero:

1. **§A — Estándar de documentación de skills.** Qué hace que un `SKILL.md`
   sea usable por *cualquiera* sin contexto previo, y cómo se publica sin
   que el plugin y Contextos se separen. Caso de referencia:
   `plugins/dynamo-builder/skills/forms-builder/SKILL.md`.
2. **§B — Reportar un bug de DynamoForms a DynamoSupport vía MCP** de forma
   que el ticket llegue bien formado al board de ops: clasificado
   (`ticket_type`), con `repo`, criterios de aceptación y su cadena generada.
   **Ningún reporte entra solo a la fábrica**: la raíz nace en `backlog` y sus
   subtasks quedan excluidas con `root_not_todo` hasta que Daniel pasa la
   raíz a `todo` (decisión del 2026-09-18: la ola la arma él;
   `ops-dynamo/db.js`, `factoryQueueSnapshot`).

Todo lo de §B está **revalidado el 2026-10-12** contra el código de
`origin/main` (= PROD) de `ops-dynamo`, `forms-dynamo` y `mcp-dynamo`, más
lecturas vivas del form por el gateway PROD. Donde algo sale de un plan, de la
IaC o de un comportamiento que no se pudo medir en el sistema corriendo, está
marcado como tal.

**Versión de referencia (2026-11-18):** gateway PROD (lock de mcp-dynamo `main`
7dc421e): forms-mcp 1.53.63 / analytics-mcp 0.105.22 / auth-mcp 1.16.3 /
ops-mcp 3.83.0. QA (mcp-dynamo `qa` bdf526a): forms-mcp 1.53.69 /
analytics-mcp 0.105.24 / ops-mcp 3.84.0. ops-dynamo `main` 3f6a49d5,
forms-dynamo `main` d96f8248 (la versión que sirve PROD en vivo no se
confirmó). Lo de §B usa solo forms, ops y el gateway; analytics y auth figuran
para que la referencia sea la misma en toda la suite.

---

# §A — Estándar de documentación de una skill de Claude Code

## A.1 Qué es una skill (y qué NO es)

Una skill es **un manual anti-tontos ejecutable por un agente sin memoria**.
El criterio de aceptación es uno solo:

> Un agente (o una persona) que nunca vio este repo, este producto ni esta
> conversación, lee el `SKILL.md`, ejecuta, y **ve funcionar el resultado**.

No es: un resumen de lo que hiciste, un changelog, un lugar para pegar el
chat, ni doctrina global duplicada.

**Ubicación y packaging** (una skill = un directorio = un archivo):

| Nivel | Ruta |
|---|---|
| Plugin (cross-repo, distribuible) | `plugins/<plugin>/skills/<nombre>/SKILL.md` |
| Global (cuenta del usuario) | `~/.claude/skills/<nombre>/SKILL.md` |
| Repo | `<repo-root>/.claude/skills/<nombre>/SKILL.md` |

`<nombre>` en kebab-case, **idéntico** al valor de `name:` del frontmatter y
al nombre del directorio. Archivos auxiliares (plantillas, scripts) van al
lado, en el mismo directorio, referenciados por ruta relativa.

**Fuente única y publicación de una skill del plugin `dynamo-builder`**
(además de escribir el `SKILL.md`). La regla: **el plugin es la fuente**; la
copia en Contextos es un **espejo idéntico** (`diff` vacío), nunca una versión
aparte que se edita por su cuenta.

- Subí `version` en `plugins/dynamo-builder/.claude-plugin/plugin.json` en
  **cada release**: sin bump, `claude plugin update` no refresca el cache.
- Si cambia el alcance, actualizá la `description` del plugin en `plugin.json`
  y en `.claude-plugin/marketplace.json` (idénticas, < 1024 caracteres), la
  tabla del `README.md` y la de
  `Contextos/apps/marca-tooling/dynamo-builder/CLAUDE.md`.
- Copiá el `SKILL.md` tal cual a
  `Contextos/apps/marca-tooling/dynamo-builder/skills/<nombre>/SKILL.md` en el
  mismo cierre: no se sincroniza solo. Verificá con `diff` entre las dos rutas
  (tiene que salir vacío).
- PR a `qa` (flujo `feature → qa → main` desde 2026-09-27, #5830). El
  marketplace sirve `main`: el cambio llega a los usuarios recién al promover
  `qa → main`, y cada sesión tiene que reiniciar Claude Code para verlo.

## A.2 El frontmatter YAML — las dos únicas claves obligatorias

```yaml
---
name: forms-builder
description: Use when designing or building a form in DynamoForms (forms-dynamo) through the forms_* MCP tools for any Dynamo client or project, covering the 29 field types in production, the 4 intake typologies, ... Systematizes ADR-20 "Dynamo Builder" and the 16 ADR-22 "Schema Maestro" rules for a zero-context agent building a production-quality form; ... XLSForm (ODK/KoBo/Smap) translation is NOT done here, use xlsform-translator.
---
```

(Extracto literal; `...` marca los cortes. La línea completa y vigente está
en el `SKILL.md` de `forms-builder`; tiene más de dos oraciones, así que
tomala como ejemplo de las cuatro piezas de abajo, no de largo.)

Reglas, todas con motivo:

- **`description` va en INGLÉS y en tercera persona**, aunque el cuerpo esté
  en español. Es el texto contra el que el runtime decide *si carga esta
  skill*: es un problema de matching, no de lectura humana.
- **Empieza literal con `Use when ...`.** Después, y en este orden:
  1. **Disparadores concretos** — el verbo del usuario y los nombres propios
     (repo, producto, tools). `forms-builder` nombra el repo (`forms-dynamo`),
     el prefijo `forms_*` y términos propios (`dyn_mt_`, `idempotency_key`,
     `client_local_id`): si el agente los ve, matchea.
  2. **Alcance** — qué cubre. Enumerar, no adjetivar: *"covering the 27 field
     types in production, the 4 intake typologies"*.
  3. **Anti-alcance** cuando hay riesgo real de confusión: *"XLSForm
     (ODK/KoBo/Smap) translation is NOT done here, use xlsform-translator"*.
     Junto con *"for any Dynamo client or project"* deja claro que la skill
     es general y cross-cliente, y qué trabajo vecino NO le toca.
  4. **Cierre con el público**: `forms-builder` dice *"for a zero-context
     agent building a production-quality form"*.
- **Pocas oraciones (idealmente 1-2) — nunca un párrafo con saltos de línea.**
  El frontmatter es YAML: un `:` suelto (dos puntos seguidos de espacio
  dentro del texto), unas comillas mal cerradas o un salto de línea sin
  indentar rompen la carga entera de la skill. Parseá el frontmatter con un
  parser YAML antes de publicar y medí el largo ahí (máximo 1023 caracteres),
  no a ojo.
- **Nada de "helps you", "this skill provides", "powerful"**. Un verbo, un
  objeto, un contexto.
- **`name` y nada más** además de `description`. Sin `version`, `author`,
  `tags` inventados: claves no soportadas son ruido que nadie lee.

## A.3 Cero contexto asumido — las seis cosas que el cuerpo SIEMPRE abre

Mirá cómo lo hace `forms-builder` en su apertura (antes del inventario de tools):

1. **Una línea de qué es y para quién** — "playbook GENERAL, cross-cliente,
   para un agente **sin ningún contexto previo** de este repo".
2. **Cómo cargar las tools**, literal y copiable:
   `ToolSearch({query: "forms_", max_results: 100})` (con 40 se cortan). Una
   skill que asume que las tools ya están cargadas falla con
   `InputValidationError` en la primera llamada y el agente no sabe por qué.
3. **Chequeo de identidad/entorno antes de escribir nada** —
   `dynamo_session_status({})`, y **qué NO te dice** esa tool (no resuelve el
   `project_id`). Decir lo que una tool no hace vale tanto como decir lo que
   hace.
4. **Inventario tabulado de la superficie** — las tools agrupadas por
   categoría, con el gotcha de cada grupo en la misma fila y con la fecha y la
   versión del conteo (la superficie crece cada semana). §B.0 de este
   documento es un ejemplo corto.
5. **Los gaps explícitos**: "no existe tool MCP para X, se hace en la UI".
   Sin esta lista, un agente inventa un workaround y rompe datos.
6. **La regla de oro para lo no confirmado**: *"cuando la forma exacta de un
   JSON no esté 100% confirmada, construilo una vez desde la UI y leelo con
   `forms_get_form` — nunca inventar un shape a ciegas"*.

## A.4 Ejemplos concretos, no descripciones abstractas

- **Literales reales, verificados.** `comp-support-03-titulo`,
  `7ee5fffd-0322-44c1-9978-99813c796516`, `501d4653-dfbd-45ea-a987-f30f0bbc15b7`.
  Un id verificado ahorra una sesión de arqueología; un id inventado cuesta
  dos.
- **Llamadas completas, copiables**, con el nombre de cada parámetro — nunca
  "hacé un POST" ni "llamá a la tool de crear".
- **Cada afirmación con su fuente**: la ruta del archivo o el ADR que la
  respalda (`db.js:resolveChainPipelineType()`, ADR-0130 §4). El lector que
  duda tiene dónde verificar; el que mantiene la skill sabe qué releer
  cuando el código cambia. Preferí la **ruta de código** al número de ADR: los
  ADRs de `ops-dynamo` se consolidan y los números viejos se purgan (0128 →
  0130, 0122 → 0133), así que una cita de ADR envejece antes que un símbolo.
- **Marcá el estado de cada hecho**: `[verificado en vivo]`,
  `[según el plan, no medido]`, `[gap de plataforma]`. `forms-builder` lo
  hace regla por regla (`— [accionable]`, `— [informativo, ya corregido]`).
- **Datos de negocio de un cliente puntual: prohibidos.** Los ejemplos de
  schema son genéricos e inventados a propósito; lo de un cliente vive en
  Contextos, `clientes/<cli>/<modulo>/`. Una skill de infraestructura
  compartida que filtra el caso de un cliente deja de ser reusable y además
  filtra datos.

## A.5 Estructura del cuerpo que funciona

```
# <nombre> — <una línea de qué hace>
<párrafo de alcance + a quién sirve + qué NO cubre>
<regla de oro para lo no confirmado>

## 0. Inventario de la superficie (tools/rutas/archivos) + gaps conocidos
## 1..N. El dominio, una sección por mecanismo
##       (cada una: qué es → cómo se llama → gotcha → ejemplo literal)
## N+1. Playbook end-to-end numerado (1..14, en orden de ejecución)
## N+2. Errores comunes / anti-patrones (lista, cada ítem = un error real)
```

- **El playbook es el corazón.** Pasos numerados, en orden, cada uno con la
  llamada concreta. Incluí siempre el paso *"validá el resultado real, no lo
  que creés que quedó"* y el paso final *"avisá lo que queda manual"*.
- **La lista de anti-patrones es la segunda mitad del valor.** Cada ítem es
  un error que alguien **ya cometió** y lo que cuesta. "No uses X" sin el
  motivo no sobrevive a la primera presión de tiempo. Si un ítem sale del
  código y no de un incidente, marcalo (`[por código]`).
- **Callouts para lo irreversible.** `forms-builder` le dedica un bloque
  entero a `forms_delete_form` (la operación más destructiva de la
  superficie): qué borra, qué no, qué segundo factor pide, cuál es la
  alternativa no destructiva, y la prohibición explícita de llamarla "por las
  dudas".
- **Tablas para todo lo enumerable** (tools, tipos, valores válidos, motivos
  de exclusión). Una tabla se escanea; tres párrafos no.

## A.6 Qué NO incluir

| No va | Por qué / dónde va |
|---|---|
| Historial de conversación, "Daniel pidió que…" | El prompt del sub-agente es un contrato aparte; la skill es atemporal |
| Doctrina global (tiers, branching, reglas de costo) | Vive en `~/.claude/rules/core.md`; acá se **referencia**, no se copia |
| Secretos: tokens, passwords, connection strings | Solo su **ubicación y política**. Un valor en un doc = valor rotado |
| Datos de un cliente puntual | `Contextos/clientes/<cli>/` (por módulo) |
| Narrativa de cómo se descubrió algo | El hallazgo sí; la crónica no (eso es `research/` de la app en Contextos: `apps/<grupo>/<app>/research/`) |
| Estado transitorio sin fecha ("hoy está roto") | Si va, va fechado y con la condición de salida |
| Resúmenes al final, "en conclusión" | Ruido: la skill se lee para ejecutar |

## A.7 Checklist antes de dar una skill por terminada

- [ ] `name` == nombre del directorio == kebab-case.
- [ ] `description` en inglés, arranca con `Use when`, nombra tools/repos
      concretos, cierra con el público objetivo, en pocas oraciones
      (idealmente 1–2) sin saltos,
      y refleja el alcance real tras tus cambios (tools que existen hoy, sin
      tools retiradas).
- [ ] El cuerpo dice cómo **cargar las tools** y cómo **verificar identidad**
      antes del primer write.
- [ ] Hay un inventario de la superficie **y** una lista de gaps.
- [ ] Cada ejemplo usa literales reales verificados; ningún shape inventado
      sin marcarlo.
- [ ] Toda operación irreversible tiene callout, segundo factor y
      alternativa no destructiva.
- [ ] Hay playbook numerado y lista de anti-patrones.
- [ ] Cero secretos, cero datos de cliente, cero doctrina copiada.
- [ ] `version` subida en `plugin.json`; `description` del plugin igual en
      `plugin.json` y `marketplace.json`.
- [ ] Copia en Contextos idéntica (`diff` vacío).
- [ ] **Prueba final:** dáselo a un agente sin contexto y que lo ejecute. Si
      pregunta algo que la skill debería contestar, esa pregunta es el
      próximo párrafo.

---

# §B — Reportar un bug de DynamoForms al DynamoSupport vía MCP

## B.0 Antes de nada: contra qué board estás hablando

Hay **un solo MCP vivo de ops**: el gateway. Los caminos que existían antes ya
no sirven:

| Camino | Backend real |
|---|---|
| Gateway `https://mcp.dynamotech.co/mcp` (conector `Dynamo` de claude.ai, `claude mcp add --transport http …`, o bearer `dyn_mt_`) | **Board PROD** ✅ + `forms_*`, `auth_*`, `analytics_*`, `pqrs_*`, `crm_*`, `dynamo_*` |
| Gateway `https://mcp-qa.dynamotech.co/mcp` | Board de QA |
| MCP `ops` por stdio local (`node server.js`, config dir `~/.claude`) | **Retirado de las máquinas el 2026-10-04**; no recrearlo. Si una sesión vieja todavía lo tiene, devuelve un SQLite desactualizado: data plausible y falsa ❌ |

- `https://ops.dynamotech.co/mcp` y `ops-qa…/mcp` **ya no existen** (ops #766:
  las rutas `/mcp` y `/mcp/tokens` se retiraron; `ops-dynamo/ui/server.mjs`).
  Si un config dir todavía los tiene, está viejo.
- Si tus tools `ops_*` vienen del gateway (mismo namespace que `forms_*`,
  `auth_*`, `analytics_*`), estás contra PROD. Confirmalo antes de escribir
  nada: `dynamo_session_status({})` → `ambiente: "PROD ⚠️"`.

### Inventario de la superficie de este playbook (21 tools, 2026-10-12)

| Grupo | Tools | # |
|---|---|---|
| Identidad (gateway) | `dynamo_session_status` | 1 |
| Preparar y diagnosticar el envío (forms) | `forms_get_form`, `forms_list_form_roles`, `forms_list_form_responses`, `forms_list_notifications`, `forms_list_custom_notifications` | 5 |
| Enviar y adjuntar (forms) | `forms_submit_private_response`, `forms_request_attachment_upload`, `forms_get_attachment_upload`, `forms_begin_attachment_upload`, `forms_finish_attachment_upload`, `forms_submit_attachment` | 6 |
| Reentregar el webhook (forms) | `forms_retry_notification` | 1 |
| Verificar en el board (ops, lectura) | `ops_list`, `ops_notes`, `ops_factory_diagnose`, `ops_factory_status`, `ops_intake_mapping_health` | 5 |
| Fallback (ops, escritura) | `ops_add`, `ops_update`, `ops_generate_chain` | 3 |
| **Total del playbook** | | **21** |

- **Opcionales de lectura de ops (3)**: `ops_sprints` (sin parámetros; lista los
  sprints de todos los proyectos, con `is_active`), `ops_factory_summary`
  (`running`/`queued`/`blocked` de AI Factory) y `ops_status_history` (quién
  movió qué status y cuándo). Están en PROD (ops-mcp 3.83.0); si tu sesión no
  las lista, es el catálogo cacheado de tu cliente: reiniciá o usá
  `ops_factory_diagnose` y `ops_notes`.
- **Existen y NO son de este playbook (4)**: `ops_attachments` (otra tabla,
  ver gaps) y `forms_create_custom_notification` /
  `forms_update_custom_notification` / `forms_delete_custom_notification`
  (administran el webhook: es infraestructura de Daniel, no se tocan para
  reportar un bug).
- **Tamaño del namespace** [verificado en `mcp-dynamo` `main`, `manifest.ts`]:
  el gateway compone **64 tools `ops_*`** (65 en `qa`) y **93 `forms_*`**
  (`compose.test.ts`). La fuente de verdad es lo que devuelve `ToolSearch`.

Cargalas primero. Con estos `max_results` entran enteros los dos namespaces:

```
ToolSearch({query: "ops_",   max_results: 70})   // el gateway compone 64 tools ops (65 en qa)
ToolSearch({query: "forms_", max_results: 100})  // 93 tools forms; con 40 o 80 se cortan
```

O cargá solo las de este playbook con `select:` y el nombre completo que
muestra tu sesión: `forms_get_form`, `forms_list_form_roles`,
`forms_list_form_responses`, `forms_list_notifications`,
`forms_list_custom_notifications`, `forms_submit_private_response`,
`forms_request_attachment_upload`, `forms_get_attachment_upload`,
`forms_begin_attachment_upload`, `forms_finish_attachment_upload`,
`forms_submit_attachment`, `forms_retry_notification`, `ops_list`,
`ops_notes`, `ops_factory_diagnose`, `ops_factory_status`,
`ops_intake_mapping_health`, `ops_add`, `ops_update`, `ops_generate_chain`,
`dynamo_session_status`.

### Gaps conocidos (no existe tool MCP; no inventes un workaround)

- **Leer o editar `ops.intake_field_mappings`.** Se edita en `/automations` →
  pestaña "INTAKE DE SOPORTE" (es de Daniel). Lo único que tenés es
  `ops_intake_mapping_health`, que lista los valores del form que llegaron sin
  fila.
- **Prender o apagar la fábrica**, ni rotar su cuenta: humano por diseño
  (`ops_factory_status` solo lee).
- **Re-firmar el link de un adjunto ya registrado** [verificado 2026-10-01]:
  re-consultar `forms_get_attachment_upload` sobre un upload `registered`
  devuelve `signed_url: null`.
- **Ver los adjuntos del form desde ops.** `ops_attachments` lista
  `ops.attachments` (archivos subidos desde la UI del board), no los del form:
  esos llegan como nota `Adjunto:` y marcador `forms:attachment:<id>` en `links`.
- **Buscar un ticket por link.** `ops_list` no filtra por `links`; el id del
  ticket sale de la notificación del webhook (§B.2, "Verificación obligatoria").

## B.1 El pipeline real, de punta a punta

```
Solicitud de Soporte (form PROD de forms-dynamo, proyecto "Dynamo Support")
  └─ canal webhook de custom_form_notifications  (Function App func-forms-dynamo-prod)
      └─ POST https://ops.dynamotech.co/api/intake/support   [Bearer OPS_INTAKE_TOKEN]
          ├─ body ≤ 10 240 bytes y título ≤ 300 chars (si no, 400)
          ├─ mapFormsEnvelope()      → title / description / priority_hint / repo / attachments
          ├─ ops.intake_field_mappings → project_id, epica, ticket_type, owner, repo
          ├─ itemAdd()               → raíz `[support] <título>`, status=backlog,
          │                            sprint activo del proyecto (si hay uno solo; si no, sin sprint),
          │                            links=[forms:response:<id>, URL del repo, forms:attachment:<id>…],
          │                            custom_fields.ticket_type → deriva dispatch_mode
          ├─ itemUpdate()            → custom_fields.origen='dynamosupport'
          │                            (paso aparte y fail-open, para no arrastrar
          │                             ticket_type si el proyecto no declara `origen`)
          ├─ noteAdd()               → nota base: descripción, mapeo aplicado, `Adjunto:`, criterios
          ├─ responde 202 {ok, id, chain:'pending'}   ← ANTES de generar la cadena (#7070)
          └─ en background: generateChainForRoot() → subtasks status='todo' si ticket_type ∈ {bug, gap}
                 + nota "Cadena generada automáticamente: <pipeline>, N subtasks"
                 └─ cola del factory: subtasks EXCLUIDAS (`root_not_todo`) mientras la raíz
                    siga en backlog. Entran cuando Daniel pasa la raíz a `todo` (VM, poll cada 45 s)
```

Verificado en `ops-dynamo`: `ui/server.mjs` (`isFormsEnvelope` / `mapFormsEnvelope` /
`resolveIntakeMapping`, el handler de `POST /api/intake/support` y
`scheduleIntakeChainWork` / `runIntakeChainWork`) + `db.js`
(`deriveDispatchModeForTicketType`, `resolveChainPipelineType`,
`generateChainForRoot`, `factoryQueueSnapshot`). Del lado forms, el webhook
existe y está **activo** hoy: `custom_form_notifications` del form trae
`"Ops Intake — DynamoSupport"`, `channel_type: webhook`,
`target_url: https://ops.dynamotech.co/api/intake/support`
(comprobable con `forms_list_custom_notifications({ form_id })`). Con
forms-mcp 1.52.13, que sumó `forms_delete_custom_notification`, el webhook se
administra entero por MCP: `forms_create_custom_notification` con
`channel_type: "webhook"` y `secret_ref: "OPS_INTAKE_TOKEN"` (la tool nació en
1.50.1 solo para email), `forms_update_custom_notification` y
`forms_delete_custom_notification`. Si la de borrado no figura en tu sesión, o
la de alta se describe como solo email, tu catálogo está cacheado o PROD va
detrás de `main`. Para reportar un bug no lo toques: es infraestructura de
Daniel.

Tres consecuencias que mandan sobre todo lo demás:

- **El intake NO clasifica por heurística.** Sale con `ticket_type` solo si
  hay una fila pre-configurada por Daniel en `ops.intake_field_mappings`
  (ADR-0131 §4). Sin `ticket_type` no hay cadena, y sin cadena el ticket es
  invisible para el dispatcher.
- **Ningún ticket del intake corre solo.** La raíz nace en `backlog` y la
  cola excluye toda subtask cuya raíz no esté en `todo` (`root_not_todo`).
  Lo que tu reporte consigue es un ticket clasificado y con cadena; que corra
  depende de que Daniel lo meta a la ola.
- **`going_to_dispatch` ya no existe** (migración `ops_45`; decisión en
  **ADR-0130** — el código y varios planes todavía la citan por su número
  viejo **ADR-0128**, purgado el 2026-08-28 y consolidado en 0130; el texto
  original vive en `docs/archive/purga-adrs-2026-08-28/`). La única superficie
  de intención es el custom field **`dispatch_mode`** (`factory` | `manual`),
  que se **deriva** de `ticket_type` cuando el alta lo setea. Cualquier doc
  que todavía diga `going_to_dispatch` está viejo.

## B.2 Camino canónico — enviar la "Solicitud de Soporte" vía MCP

Es el camino preferido: deja trazabilidad `forms:response:<uuid>` (un link que
`ops_add` ya no puede escribir, §B.3), clasifica solo por el mapeo y dedupea
por ese link. (En PROD el form se llama `1 - Solicitud de Soporte`; este
documento lo abrevia "Solicitud de Soporte".)

⚠️ **Lo que NO es: una puerta para tickets de ruido.** El resultado es el
mismo que un `ops_add`: un ticket en el board y, si clasifica a `bug`/`gap`,
una cadena generada. Mandá la solicitud por un defecto real, reproducido y sin
ticket previo.

**Datos del form [verificado en vivo, versión 17, 2026-10-12]:**

| Campo | Valor |
|---|---|
| `form_id` | `7ee5fffd-0322-44c1-9978-99813c796516` |
| Título | `1 - Solicitud de Soporte` |
| Proyecto | `Dynamo Support` — `68d1dd80-d6ba-43a6-888c-9faf791b2db7` |
| `is_public` | **`false`** → se envía con `forms_submit_private_response`, nunca con la pública |
| `status` | `active`, sin ventana de disponibilidad |
| Quién puede enviar | El form **no tiene `form_roles`** [verificado con `forms_list_form_roles` el 2026-10-12 → `[]`]: solo pasan global-admin y admins del proyecto `Dynamo Support` (o el asignado de una tarea que referencie el form). Cualquier otro recibe `NO_PERMISSION`. Antes de enviar, confirmá con `dynamo_session_status({})` que `68d1dd80-d6ba-43a6-888c-9faf791b2db7` está en `dominios.auth.admin_project_ids` o que `dominios.auth.is_global_admin` es `true`; si no, pedile a Daniel acceso, que el reporte lo mande alguien que lo tenga, o usá el fallback de §B.3. |

### Componentes exactos

| `component_id` | Tipo | Req. | Qué poner |
|---|---|---|---|
| `comp-support-01-cliente` | select | ✅ | Cliente/proyecto afectado. Valores: `Accione`, `AI Factory`, `ATEMPI`, `Ditransa`, `Dynamo Support`, `EGM`, `El Gregario`, `ESM`, `JV's management`, `Ops Comerciales`, `QA`, `Strategia`, `TVT Commercial`, `Vigilancia Fisica`, `Zoft Security`. Es el campo que **puede** mover el ticket a otro PROYECTO del board — pero el seed de `ops.intake_field_mappings` solo tiene fila exacta para `AI Factory` y `Ops Comerciales`: **todo lo demás (incluido `ESM`) cae en el catch-all → proyecto AI Factory**. Elegí el cliente real igual: queda en la descripción y es lo que Daniel usa para agregar la fila el día que ese cliente tenga proyecto propio. |
| `comp-support-02-app` | select (shared resource `5e5e99ab-d995-4cf1-b042-b260f14a899b`, columna `nombre_aplicativo`) | ✅ | `DynamoForms` para un bug de forms. **Define la ÉPICA** (`DynamoForms` → `forms`; sin match → `support`). El intake no crea épicas: si la mapeada no existe o está archivada, cae a `support` y deja `⚠ INTAKE_EPICA_FALLBACK` en la nota; si `support` tampoco es escribible, responde `422` sin crear ticket. Mapa vigente (`ops_121`): DynamoOps→ops, DynamoForms→forms, DynamoAuth→auth, DynamoAnalytics→analytics, DynamoTech→presentation, DynamoMCP→mcp, 'Dynamo PQRS'→pqrs, DynamoLegal→legal. **Y es el respaldo del `repo`** (`ops_46`: `DynamoForms` → `forms-dynamo`). |
| `comp-support-03-titulo` | text | ✅ | Título. ≤ 300 chars (más largo → `400` del intake). Una línea, sin "no funciona". |
| `comp-support-04-tipo` | select | ✅ | `Bug` · `GAP` · `Soporte` · `Nueva_funcionalidad` (ojo el guión bajo). **Define `ticket_type` y por lo tanto si despacha.** `Mejora` ya **no existe** en la v17 (un valor fuera de las opciones no clasifica). |
| `comp-1787949041295` | select **oculto** (mismo shared resource, columna `url_repositorio`, `dynamicFilter` sobre `comp-support-02-app`) | — | URL del repo. Para forms: `https://github.com/DynamoTechTVT/forms-dynamo` [verificado: existe en el maestro]. **Pasalo explícito**: es `hidden` y su filtro dinámico es de UI, no corre en un submit por MCP. Ops lo normaliza a NOMBRE (`repoNameFromFormValue`) y guarda la URL cruda en `links`. Si lo omitís, el mapeo app→repo rellena el campo para 8 apps (`ops_46`/`51`/`57`/`92`, tras `ops_121`): DynamoOps, DynamoForms, DynamoAuth, DynamoAnalytics, DynamoMCP, DynamoLegal, `DynamoTech` → `presentation-dynamo` y 'Dynamo PQRS' → `pqrs-dynamo`. DynamoFinance, DynamoCRM y DynamoAI están desactivadas — mandalo igual: lo declarado en el form GANA, y una app sin fila activa (la tabla se edita en vivo) nace sin `repo`. |
| `comp-support-05-prioridad` | select | ✅ | `P0` · `P1` · `P2`. Llega como *priority hint* a la nota; **no se aplica automáticamente** al campo `priority` del ticket. |
| `comp-support-06-descripcion` | textarea | ✅ | **El cuerpo entero del reporte.** Ver plantilla en §B.4. El envelope del webhook entero (todos los campos más los links firmados de los adjuntos ya registrados) tiene que pesar **≤ 10 240 bytes**: si no, el intake responde `400` y, tras 3 intentos, la notificación queda `failed` sin ticket. Mantené la descripción en unos pocos KB y mandá los logs largos como adjunto (§B.2.1). |
| `comp-support-08-solicitante` | radio | ✅ | `Andrés` · `Daniel` · `Julián` · `Samuel` · `Stevens`. |
| `comp-support-10-evidencia` | image_multiple (≤ 5) | — | Capturas. **No van en `response_data`** — ver abajo. Por `forms_begin/finish_attachment_upload` (o `forms_submit_attachment` si son archivos chicos; el link de subida humana NO acepta `image_*`). |
| `comp-1788387712870` | file_multiple (≤ 20; pdf/docx/jpg/png/html/xlsx/txt/md) | — | Adjuntos. Ídem. **Es el campo a usar con el link de subida humana** (acepta también `.jpg`/`.png`, así que sirve para capturas). |

⚠️ **No existe un componente "Pasos" en la versión viva.** `ui/server.mjs`
todavía lista `comp-support-07-pasos` y `comp-support-10-repo` en su mapeo
(`SUPPORT_FORM_DESCRIPTION_FIELDS` / `SUPPORT_FORM_REPO_FIELD`, fallbacks
legacy), pero en la **v17 del form no están** — el id `comp-support-10-*` hoy
es *Evidencia* [verificado con `forms_get_form` el 2026-10-12]. Los pasos de
reproducción van **dentro de `comp-support-06-descripcion`**.

Y el texto bajo una clave que no está en el schema **se pierde en silencio**,
no es una hipótesis: el RPC de submit inserta `response_data` tal cual (no
valida claves), pero el trigger que arma el envelope del webhook **itera los
componentes del schema del form**, no las claves de `response_data` — una
clave huérfana queda guardada en `form_responses` y nunca viaja a ops. La
evidencia y los adjuntos (`image_multiple`/`file_multiple` — el catálogo real
es `image_single|image_multiple|file_single|file_multiple`, no `image`/`file`)
no van por `response_data` porque **suben a Storage** (`forms_begin/finish_attachment_upload`)
y viajan en `attachments` del envelope (`mapFormsEnvelope`, `ops-dynamo/ui/server.mjs`).
El bucle del trigger excluye por `NOT IN (...)` todos los tipos de adjunto
(`image`, `file`, `image_single`, `image_multiple`, `file_single`,
`file_multiple`), `signature`, `location` e `info_text`, y salta todo
componente sin `label`
(`forms-dynamo/db/migrations/20261012000000_webhook_attachment_added_notification.sql`).

### La llamada

```js
forms_submit_private_response({
  form_id: "7ee5fffd-0322-44c1-9978-99813c796516",
  form_version:    17,                                // current_version leído recién con forms_get_form
  idempotency_key: "<un UUID v4 nuevo por reporte>",
  response_data: {
    "comp-support-01-cliente":     "ESM",
    "comp-support-02-app":         "DynamoForms",
    "comp-support-03-titulo":      "Link público de Registro de Asistencia: los selects de shared_resource muestran 'Sin resultados'",
    "comp-support-04-tipo":        "Bug",
    "comp-1787949041295":          "https://github.com/DynamoTechTVT/forms-dynamo",
    "comp-support-05-prioridad":   "P0",
    "comp-support-06-descripcion": "<el bloque de §B.4, como texto plano>",
    "comp-support-08-solicitante": "Daniel"
  }
})
```

- Devuelve el `response_id` → **guardalo**: es la clave de idempotencia
  (`forms:response:<response_id>` en `links` del ticket) y tu forma de
  encontrar el ticket después.
- **Mandá `form_version`**, leído recién de
  `forms_get_form({ form_id, include_schema: false }).current_version` (hoy
  `17`): activa el trigger de guarda de versión, que rechaza el envío si el
  schema cambió entre que leíste los `component_id` y que enviaste. Es la
  única defensa contra escribir contra una lista de componentes vieja.
- **Mandá `idempotency_key`** (16–128 caracteres, `^[A-Za-z0-9._:-]+$`; un UUID
  v4 nuevo por reporte). Si la llamada se corta por red y reintentás con la
  MISMA clave y el MISMO input dentro de 24 h, el gateway no crea una segunda
  respuesta: te devuelve el `response_id` ya registrado, o
  `IDEMPOTENCY_OUTCOME_UNKNOWN` (en ese caso verificá con
  `forms_list_notifications` o `forms_list_form_responses` antes de reintentar
  con otra clave). Los envíos por MCP no mandan `client_submission_id`: esta
  clave es su única idempotencia. Lo mismo vale para `ops_add`.
- Los valores de `select`/`radio` tienen que ser **exactamente** uno de la
  tabla. Si el servidor tiene la validación encendida, uno fuera de las
  opciones se rechaza con `FIELD_OPTION_INVALID` (P0014); si no, se guarda,
  pero no clasifica (§B.2 "Cómo se traduce tu elección de Tipo").
- **Nunca** `skip_notifications: true` — ese flag (default `false`, y solo
  aceptado a un global-admin) silencia justamente el webhook que crea el
  ticket. Existe para migraciones/seeds M2M en loop, no para un envío real.
- **Adjuntos**: `response_data` **rechaza** un data URL de imagen crudo
  (`assertNoRawDataUrl`, regex `^data:image/` → `RAW_DATA_URL_REJECTED`) —
  **nunca** base64 en el payload. Primero se envía la respuesta; después se
  adjunta sobre ese `response_id` (ver §B.2.1).

### B.2.1 Adjuntar evidencia al ticket

Un agente MCP **no debería** mandar dentro del request un archivo que no sea
trivialmente chico. Existe `forms_submit_attachment` (base64 en
`content_base64`, con `content_sha256` obligatorio si el base64 supera 512
caracteres), pero el costo es tuyo: tenés que emitir el archivo entero como
texto (un xlsx de 43 KB ≈ 36-44K tokens de salida). Reservala para archivos de
pocos KB (menos de ~20 KB). Para todo lo demás hay dos vías, según si tu
cliente tiene salida de red a `*.blob.core.windows.net`:

| Vía | Cuándo | Tools | Campos |
|---|---|---|---|
| **Link de subida humana** | Tu cliente NO tiene egress a Blob (claude.ai, Cowork, la mayoría de los conectores remotos) **o** el archivo lo tiene la persona, no vos | `forms_request_attachment_upload` → (persona sube) → `forms_get_attachment_upload` | solo `file_single`/`file_multiple` → en este form, `comp-1788387712870` |
| **PUT directo** | Tu cliente SÍ tiene egress y el archivo está en tu disco | `forms_begin_attachment_upload` → PUT a la SAS → `forms_finish_attachment_upload` | cualquier campo de adjunto, incl. `comp-support-10-evidencia` |

**Receta del link de subida humana** *[verificado E2E en PROD el 2026-10-01:
respuesta `2d6a5948-…` → ticket ops #7250; adjunto subido por el link 40 min
después del submit → nota `Adjunto:` en el ticket ~1 min después del poll]*:

```js
// 1. crear el ticket (§B.2 "La llamada") → response_id
// 2. pedir el link sobre esa respuesta
forms_request_attachment_upload({
  form_id: "7ee5fffd-0322-44c1-9978-99813c796516",
  form_response_id: "<response_id>",
  original_field_id: "comp-1788387712870"
})
// → { upload_id, upload_page_url, expires_in_seconds: 1800, max_files: 3, ... }
```

3. Pasale **`upload_page_url`** a la persona (no lo abras vos). Vence en
   **30 min**; acepta hasta **3 archivos** (≤ 50 MB c/u, extensiones del
   campo). Puede subirlos de a uno y avisar "terminé" desde la misma página.
4. Cuando te diga que terminó: `forms_get_attachment_upload({ upload_id })`.
   Ese poll hace el read-back real (tamaño + sha256 + mime contra el blob) y
   **recién ahí registra** el adjunto. Esperá `status: "registered"` e
   `integrity_verified: "size+sha256"` en cada `files[]`. `pending` = nadie
   subió aún (reintentá en unos segundos); `expired` = pedí otro link;
   `failed` = ese archivo no coincidió (el link sigue aceptando si quedan slots).
   **Sin este poll el adjunto no existe** — no te saltes el paso 4.
5. Al registrarse, forms emite por webhook `event: "attachment_added"` y ops
   **agrega una nota al ticket existente** con
   `Adjunto: <nombre> (<mime>) — <URL firmada>` y deja el marcador
   `forms:attachment:<attachment_id>` en `links` (re-entregas no duplican).
   Verificalo con `ops_notes({ id })` (el `id` del ticket sale de la
   notificación, ver "Verificación obligatoria"; el worker de notificaciones
   corre cada 1 min). ⚠️ **La URL firmada de la nota vale 1 hora** (decisión de Daniel,
   2026-10-01; forms la firma dentro de la vida de la user delegation key, así
   que abre la hora completa y ni un minuto más). Es para mirar el archivo al
   triar, **no es almacenamiento**: si el ticket se trabaja después, el adjunto
   sigue en la respuesta del form — pedile a una persona con acceso que lo
   abra desde DynamoForms. *(Hoy no hay tool MCP que re-firme un adjunto ya
   registrado: re-consultar `forms_get_attachment_upload` sobre un upload ya
   `registered` devuelve `signed_url: null` — verificado 2026-10-01.)* *(forms-dynamo #1518 + ops-dynamo
   #1080, 2026-10-01. Antes de eso, todo adjunto subido después del submit
   quedaba en la respuesta pero **nunca** llegaba al ticket.)*

Modo draft (`forms_request_attachment_upload` **sin** `form_response_id`):
sirve para diligenciar adjuntos antes de que exista la respuesta, pero las
referencias las tenés que poner vos en `response_data[original_field_id]` al
enviar. Para Solicitud de Soporte **usá el modo con `response_id`**: es el
que dispara la nota en ops.

Para encontrar el ticket **no barras `ops_list`**: devuelve como máximo 200
ítems por llamada (tope 1000), ordenados por id **ascendente**, y no filtra por
link; un ticket recién creado queda en la última página. El `#id` sale de la
notificación del webhook: paso 1 de "Verificación obligatoria" (más abajo).

Si la nota `Adjunto:` no aparece en ~1 min:
`forms_list_notifications({ project_id: "68d1dd80-d6ba-43a6-888c-9faf791b2db7", include_logs: true })`
— buscá la notificación webhook de tu `response_id` (un `429` reintentando es
normal unos segundos si el adjunto llegó antes que el ticket). Como último
recurso, poné el link firmado que te devuelve el paso 4 en una nota del
ticket — fallback, no sustituto.

### Cómo se traduce tu elección de "Tipo" a comportamiento del factory

Seed de `ops.intake_field_mappings` *(verificado en
`db/migrations/20260821120000_ops_38_intake_field_mappings.sql` y
`20260921120000_ops_53_intake_mapping_gap.sql`; la tabla la edita Daniel desde
`/automations` → pestaña "INTAKE DE SOPORTE" y **no hay tool MCP para leerla ni
escribirla**. Lo que sí tenés es
`ops_intake_mapping_health({ form_id: "7ee5fffd-0322-44c1-9978-99813c796516", since_days: 7 })`:
lista los valores del form que llegaron sin fila —`pending`/`resolved`, con los
`item_ids`—. Cada uno deja además la línea `⚠ INTAKE_UNMAPPED (ops_38) …` en la
nota del ticket)*:

| Tipo en el form | `ticket_type` | `dispatch_mode` derivado | Cadena |
|---|---|---|---|
| `Bug` | `bug` | `factory` | `full`: analyst → architect → implementor → tester → reviewer → deployer → qa-tester (7 roles con `OPS_CI_FLOW_LOCAL_FIRST=on` y `OPS_CI_SPLIT_DEPLOYER=on`, ambos `on` en la IaC de PROD —no verificado en el contenedor vivo—; 6 solo con local-first; 5 sin flags) |
| `GAP` | `gap` | `factory` | `full` (fila agregada en `ops_53_intake_mapping_gap`) |
| `Soporte` | `gap` | `factory` | `full` (ADR-0137 eliminó el pipeline `lite`) |
| `Nueva_funcionalidad` | `feature` | `manual` (no hay `plan_ref` en un intake) | **ninguna** — queda en `backlog` esperando definición humana |
| (sin match) | `NULL` | ausente ⇒ `manual` | ninguna |

El intake nunca trae `plan_ref`, así que `bug` y `gap` salen siempre en `full`.
Por `ops_add` (§B.3), un `gap` con `plan_ref` no vacío nace en `execution`
(implementor → tester [→ reviewer → deployer → qa-tester con local-first + split, que es lo que fija la IaC de PROD]) en vez de
`full`.

**Si querés que el reporte tenga cadena, el tipo tiene que resolver a `bug` o
`gap`.** Un defecto real = `Bug`. No disfraces una mejora de bug para saltar
el gate: el gate existe porque una feature sin definición humana quema una
cadena entera. Y aun con cadena, el ticket espera en `backlog` a que Daniel
pase la raíz a `todo` (§B.1).

### Verificación obligatoria (no es opcional)

El canal ya falló **en silencio**: entre el 2026-08-30 y el 2026-08-31 cuatro
respuestas devolvieron `401 Unauthorized` por drift del `OPS_INTAKE_TOKEN`
entre los dos repos, y nadie se enteró hasta que Daniel las encontró a mano
(`docs/research/dynamosupport-401-intake-token-drift.md`). Desde #5076 ops
puede leer el token desde el Key Vault de forms (una sola copia), pero su
activación en PROD no está verificada: hasta confirmarla, el riesgo de drift
sigue. Después de enviar:

1. **Encontrá el ticket por la notificación, no barriendo el board** (`ops_list`
   no filtra por link y el recién creado queda en su última página):
   `forms_list_notifications({ project_id: "68d1dd80-d6ba-43a6-888c-9faf791b2db7", include_logs: true })`
   → buscá la fila con `form_response_id` = tu `response_id` y `target_url` =
   `https://ops.dynamotech.co/api/intake/support`. Si no está entre las
   últimas 50, subí `limit` (tope 200). Si ya adjuntaste evidencia (§B.2.1),
   vas a ver **varias filas** para el mismo `response_id`: la del envío
   (`template_data.event` = `response_submitted`, o ausente) y una por cada
   adjunto (`event` = `attachment_added`). El `#id` del ticket es el mismo en
   todas.
2. **Leé lo que contestó ops** (`provider_response.body`, con
   `status: "sent"`): `{ok, id, chain:'pending'}` es un alta y `id` es el `#id`
   del ticket. `{ok, duplicate:true, id[, attachments_appended]}` es un
   reenvío del mismo `response_id` **o la fila de un adjunto** (ops lo agregó
   al ticket existente): no lo leas como un segundo envío. Si en cambio trae
   `skipped`, ops respondió 200 pero no hizo lo esperado, y depende de la fila:
   en la **del envío**, `{ok:true, skipped:true, reason:'REPLICA_MODE'}` = el
   proyecto destino está en modo réplica y **no se creó ticket**; en la **de un
   adjunto**, `{ok:true, skipped:'no_item_for_response'}` = ese adjunto no
   encontró ticket y no quedó en ninguno (no dice que el envío falló).
   Reportá cualquiera de los dos a Daniel.
3. **Mirá el ticket y su cadena**: `ops_list({ id: <id> })`,
   `ops_list({ parent_id: <id> })` y `ops_notes({ id: <id> })`.
   - **Aparece con subtasks y la nota `Cadena generada automáticamente: …`**
     → quedó bien: clasificado y con cadena. **Todavía no está encolado**:
     `ops_factory_diagnose` lo lista con `root_not_todo` hasta que Daniel pase
     la raíz a `todo`. Avisale el `#id`; no muevas la raíz vos.
   - **Aparece sin subtasks** → la cadena se genera en background después del
     `202`: esperá ~1 min y volvé a mirar. Si sigue sin subtasks y sin nota de
     cadena, es un no-op benigno: no se clasificó (`ticket_type` NULL: buscá
     la línea `⚠ INTAKE_UNMAPPED` en `ops_notes({ id })`) o es `feature`
     (`dispatch_mode=manual`). Si la nota dice `Cadena NO generada — …`, el
     motivo está ahí. Reportá eso, no lo "arregles" creando otro ticket.
4. **No aparece, o la notificación no está en `sent`** → el webhook falló.
   Mirá `status`, `attempts`, `error_message` y `provider_response` de la fila
   (y los `logs`): un `401` es token distinto, un `503` es intake sin token, un
   `400` es body > 10 KB o título > 300 chars, un `422` (code
   `EPICA_NOT_FOUND`/`EPICA_ARCHIVED`) es que ni la épica mapeada ni `support`
   son escribibles: lo resuelve un admin desde la UI de épicas y después se
   reenvía con `forms_retry_notification`. Un no-2xx reintenta cada
   10 min y queda `failed` al tercer intento. **Avisale a Daniel**: token/infra
   no se resuelve reenviando el form. Cuando lo arreglen, la recuperación es
   `forms_retry_notification({ notification_id: "<id de la fila en forms_list_notifications>", reset_attempts: true })`:
   reentrega el mismo `response_id` y el dedup de ops no lo duplica. Usá el
   campo `id` de la fila, **no** `template_data.notification_id` (ese es el id
   de la configuración del webhook, no el de la cola). Pide ser admin del
   proyecto o tener el menú `notifications-management`.

## B.3 Fallback — crear el ticket directo con `ops_add`

> 🔒 **Escritura en el board** (`~/.claude/rules/core.md` → *Worklist*,
> decisión de Daniel del 2026-09-17, que derogó la regla vieja): los agentes
> interactivos, `ticket-bot` incluido, **crean, actualizan, asignan y borran
> sin pedir permiso**. Lo que sigue en pie: nada de tickets de ruido, buscar
> duplicados antes, nunca `done` (techo `en_qa`) y confirmar
> antes un borrado masivo o difícil de revertir.
>
> El gate mecánico es el scope del token (`mcp-dynamo`
> `packages/mcp-gateway/src/caps.ts`: scope `read` no puede ni `ops_add` ni
> escribir; `write` puede ambas; `done` solo en `admin`, que no se ofrece por
> OAuth). La doctrina del resto la cumplís vos.

Usalo solo cuando el camino B.2 no aplica: el form está caído, no tenés
permiso de envío (§B.2, "Quién puede enviar"), o el hallazgo salió de tu propio
trabajo y no hay form que lo cubra. `ops_add` **no deduplica nada**: buscá
antes (§B.6).

**Paso 1 — el sprint: no lo mandes** salvo que Daniel te diga en cuál va.
Desde #4688 (decisión de Daniel, 2026-10-09) un alta de agente sin `sprint_id`
cae en el **siguiente** sprint planificable (activo + 1), para no inflar el
sprint en curso que arma él. Aplica a todo alta raíz con
`ticket_type: bug|gap` y a toda sesión OAuth o token de máquina. Si no hay
sprint activo, hay más de uno o no existe el siguiente, el alta **falla
visible** (`no se pudo asignar sprint_id a este ítem de agente`): pedile a
Daniel que cree el sprint. Pasar el activo explícito todavía funciona
("explícito gana"), pero mete el ticket en la ola en curso: solo con orden de
Daniel. Si necesitás ver los sprints, `ops_sprints` no toma parámetros y lista
los de **todos** los proyectos: filtrá por `project_id` (AI Factory
`501d4653-…`) y mirá `is_active`; ese id cambia todas las semanas, resolvelo
cada vez.

**Paso 2 — crear la raíz.** Campos mínimos de un bug de forms bien formado:

```js
ops_add({
  project_id: "AI Factory",          // nombre o uuid 501d4653-dfbd-45ea-a987-f30f0bbc15b7
  epica:      "forms",               // épica, NO el proyecto (alias legacy: `lane`)
  title:      "[support] Vista Respuestas: la tabla no tiene scroll propio; se scrollea el lienzo entero",
  status:     "backlog",             // OBLIGATORIO, sin default. La raíz la pasa a todo Daniel (root_not_todo). Valores AI Factory: backlog|todo|wip|blocked|on_hold|to_be_human_reviewed (decisión humana)|en_qa (techo fábrica)|cancelled|done
  repo:       "forms-dynamo",        // NOMBRE del repo, no la URL — sin esto el analyst se bloquea en el primer paso
  priority:   "P1",                  // P0|P1|P2|P3
  custom_fields: { ticket_type: "bug" },   // ⚠ NO pases dispatch_mode: dejá que se derive
  links: ["https://forms.dynamotech.co/..."],   // NUNCA forms:response:, forms:attachment: ni ado: → RESERVED_LINK
  idempotency_key: "<un UUID v4 nuevo por ticket>"
  // sin sprint_id a propósito: ver paso 1
})
```

Por qué cada uno:

- **`repo`** — `automation/agents/analyst.md` bloquea en el paso 1 con
  `criterio: falta el campo repo en la subtask y en el padre` si no está. Es
  la causa #1 de tickets `[support]` auto-bloqueados históricamente.
- **`custom_fields.ticket_type`** — sin él no hay pipeline. Lo que pasa sin él
  depende de quién llama. Una sesión del conector (token OAuth `dyn_at_`) o un
  token de máquina (`dyn_mt_`) es "caller de fábrica" (`isFactoryCaller`,
  `tokenSource === 'db'`; tu sesión lo dice en
  `dynamo_session_status({})` → `token.origen`): la raíz recibe `origen=agente`,
  `dispatch_mode=factory` y sprint activo + 1 aunque no mandes `ticket_type`, y
  la respuesta lo dice (`defaults de fábrica aplicados: …`).
  `ops_generate_chain` responde entonces
  `NO generada — raíz armada sin subtasks y sin ticket_type/pipeline_type declarado`.
  Una sesión JWT de Entra sin `ticket_type: bug|gap` no recibe defaults:
  `dispatch_mode` queda ausente ⇒ `manual`. (Que la lista blanca opcional
  `OPS_FACTORY_SERVICE_USER_IDS` esté vacía en PROD no se verificó en el
  runtime: con una lista no vacía, solo los user ids listados son callers de
  fábrica por token `db`.)
- **No pasar `dispatch_mode`** — la derivación (`db.js`,
  `deriveDispatchModeForTicketType`) solo corre cuando el caller **no** lo
  mandó. Pasarlo explícito la suprime. Dos gates que tira duro a propósito:
  `new_development` + `factory`, y `feature` + `factory` sin `plan_ref` en la
  misma escritura.
- **`status: "backlog"`** — es obligatorio (no hay default: es por proyecto).
  `backlog` es el freno de Daniel: una raíz en `todo` entra a la ola sin él y
  una raíz en `backlog` espera (`root_not_todo`). El alta de una raíz en
  `todo` solo con orden suya.
- **`links` sin prefijos reservados** — desde #9468 (2026-10-12) `ops_add`
  rechaza todo link que empiece con `forms:response:`, `forms:attachment:` o
  `ado:` (`RESERVED_LINK`, `ops-dynamo/db.js`, `RESERVED_LINK_PREFIXES`), y
  `ops_update` no puede agregarlos ni quitarlos. Son los marcadores de dedup
  del intake y solo los escribe el camino de máquina. Si el ticket viene de
  una respuesta del form, citá el `response_id` en la nota
  (`Response ID: <uuid>`), no en `links`.
- **`title`** — el prefijo `[support]` es convención del intake; a mano es
  opcional. Un tag literal `[bug]`/`[gap]` en el título sirve de red (triage
  Tier 0 lo infiere), pero **solo si la raíz está en `todo`**: con la raíz en
  `backlog` no corre. No lo uses en lugar de `ticket_type`.

**Paso 3 — la nota con contexto y criterios de aceptación** (§B.4). Se
escribe con `ops_update({ id, append_note: "..." })` — `ops_notes` es solo
lectura. **Sin criterios de aceptación el ticket es inejecutable:** el
contrato de los roles ejecutores exige que existan, y el agente cierra
`blocked` con `sistémico: Ticket insuficiente` sin tocar código.

**Paso 4 — generar la cadena.**

```js
ops_generate_chain({ id: <id de la raíz> })
```

Devuelve `{generated, pipelineType, chainIds, blocked, reason}`. Es
idempotente sobre una cadena viva, y **un hijo `blocked` cuenta como vivo**
(#5878): solo regenera si todos los hijos están `cancelled`. Para relanzar una
cadena bloqueada, cancelá antes sus hijos. Motivos de `NO generada`:

- `root_closed` (raíz `cancelled`/`done`/`en_qa`; TBHR = decisión pendiente, no cerrada).
- `root_status_not_open` (status fuera de
  `backlog|todo|wip|blocked|on_hold|delegated`).
- `dispatch_mode=manual` o
  `raíz armada sin subtasks y sin ticket_type/pipeline_type declarado`: te
  faltó el `ticket_type`.
- `ticket_type=<tipo> no genera cadena` (p. ej. `new_development`).
- `proyecto sin el campo agent_role (no es un proyecto de fábrica)`.
- `ya tiene subtasks`.
- Un `409` si el proyecto está en modo réplica.

`bloqueada (gate de definición de features)` es un `feature` sin `plan_ref`:
correcto, no lo fuerces. Esa respuesta además deja la raíz en `blocked` con
`blocker_note: "criterio: gate de definición de features — …"`.

## B.4 Anatomía de un reporte que un agente puede ejecutar

Mismo texto sirve para `comp-support-06-descripcion` o para el `append_note`:

```
## Contexto
Ambiente: PROD (forms.dynamotech.co) · Proyecto/cliente: ESM ·
Form: "Registro de Asistencia" (id d3cb5ed5-…) · Plataforma: Chrome 141 desktop / app Android 1.4.2
Desde cuándo: 2026-09-14 ~17:00 (funcionaba el 2026-09-13)

## Pasos para reproducir
1. Abrir el link público https://forms.dynamotech.co/public/forms/d3cb5ed5-…
2. Desplegar el select "Profesor"
3. Escribir cualquier letra

## Resultado esperado
El select lista los profesores del shared_resource "Docentes".

## Resultado observado
Muestra "Sin resultados". En la consola: 401 sobre /rest/v1/shared_resource_values.
(Evidencia: captura adjunta / URL del run / id de respuesta afectada)

## Alcance
Solo en links públicos; autenticado funciona. Afecta a los 3 selects del form.

## Criterios de aceptación
1. Reproducir el problema descrito arriba. Si NO reproduce contra el estado actual
   de qa/prod, cerrar con la evidencia del no-reproduce.
2. Corregir la causa raíz.
3. Test de regresión que fija el bug (falla sin el fix, pasa con él).
```

Ese bloque es el mismo que el intake auto-sintetiza para `bug`
(`INTAKE_ACCEPTANCE_CRITERIA_BY_TICKET_TYPE` en `ui/server.mjs`; para `gap`:
implementar lo descrito + test que cubre el comportamiento nuevo + verificar
que no rompe el flujo existente). **Una diferencia deliberada**: el texto del
intake dice *"cerrar `done` con la evidencia del no-reproduce"*, y eso choca
con el techo de §B.6 — ningún agente cierra `done`. Cuando lo escribas vos,
dejalo sin `done`: el no-reproduce se cierra en `en_qa` (`qa_verified=no_aplica`, «QA no aplica: no reproduce») con la
evidencia. Si creás el ticket a mano, este bloque lo escribís vos: nadie lo va
a poner después.

**Reglas de calidad del título y el cuerpo:**

- Título = **síntoma observable + dónde**, no diagnóstico ni solución.
  Bien: *"el select de Profesor no limpia su valor cuando cambia el
  Instrumento del que depende"*. Mal: *"arreglar dynamicFilter"*.
- **Un defecto por ticket.** Dos síntomas = dos reportes; si no, la cadena
  cierra a medias.
- Siempre: ambiente, id del form/proyecto afectado, plataforma, y desde
  cuándo. Un bug sin ambiente obliga al agente a adivinar contra qué probar.
- Si ya sabés el archivo/PR sospechoso, va en el cuerpo como **hipótesis**,
  nunca como instrucción — quien decide el fix es la cadena.
- **Corto y completo**: por el form, el reporte entero tiene que entrar en
  10 240 bytes junto con el resto del envelope (§B.2, fila de
  `comp-support-06-descripcion`). Los logs largos van como adjunto.

## B.5 Por qué un ticket no despacha — tabla de diagnóstico

Elegibilidad **real** (`ops-dynamo/db.js`, `factoryQueueSnapshot`): candidatas
son **solo las subtasks** (`parent_id != null`) en `status='todo'`. Una raíz
nunca entra a la cola por sí misma. Los motivos se evalúan en este orden y
gana el primero:

| Motivo (ledger de exclusión) | Qué pasó | Arreglo |
|---|---|---|
| `root_cancelled` | La raíz está `cancelled` | Nada: es una decisión cerrada |
| `root_not_todo` | La raíz no está en `todo` — **todo ticket del intake nace en `backlog`** | Lo decide Daniel: él arma la ola pasando la raíz a `todo`. No la muevas vos |
| `dispatch_mode_manual` | Falta `ticket_type`, o es `feature`/`new_development` | Clasificar (`ops_update` con `custom_fields.ticket_type`) |
| `epica_archived` | La épica está archivada | Mover de épica |
| `predecesor_abierto` | Una subtask previa del pipeline sigue abierta | Esperar — es el orden, no un fallo |
| `blocked` | Un sibling anterior quedó `blocked` | Leer su `blocker_note` |
| `decision_pendiente` | Predecesora cerrada con `decision_required=1` | Decide Daniel |
| `sprint_mismatch` | El `sprint_id` (propio o heredado del root) ≠ sprint activo del proyecto. Sin sprint activo, o con más de uno, no excluye. Las altas de agente caen en activo + 1: esperan a que ese sprint arranque | Esperar al sprint asignado; reasignar al activo solo con orden de Daniel |
| *(sin cadena)* | La raíz nunca pasó por `generateChainForRoot` | `ops_generate_chain({id})` |
| *(bloqueo del agente)* | Falta `repo`, faltan criterios, falta `plan_ref` en un `feature` | Completar el ticket |

Sin SSH: `ops_factory_diagnose` (solo lectura) devuelve el ledger de
exclusión y el último tick; `ops_factory_status` dice si la fábrica está
prendida. **Prender la fábrica es exclusivamente humano** (dos interruptores
independientes: power de la VM y "modo ejecutar"), y a propósito no tiene
tool MCP. Un ticket perfecto con la fábrica apagada no corre: eso no es un
bug del ticket. Si tu sesión las lista: `ops_factory_summary`
(running/queued/blocked de AI Factory) y `ops_status_history` (quién movió qué
y cuándo). Y no busques los adjuntos del form con `ops_attachments`: esos
llegan como nota `Adjunto:` y marcador `forms:attachment:<id>` en `links`;
`ops_attachments` lista otra tabla (`ops.attachments`, subida desde la UI del
board).

## B.6 Reglas duras

- **Nunca cierres un ticket en `done`.** El techo de cualquier agente es `en_qa` (`to_be_human_reviewed` = decisión humana); solo Daniel promueve a `done`. Hay enforcement
  server-side, pero **parcial y no es tu red**: solo en transporte HTTP, solo
  con scope distinto de `admin`, y solo sobre ítems **raíz** — una subtask sí
  la puede cerrar `done` un token `write`. La regla la cumplís vos.
- **La raíz espera a Daniel.** No la pases a `todo` ni la metas al sprint
  activo por tu cuenta: la ola la arma él (`root_not_todo`, decisión del
  2026-09-18). Tu trabajo termina cuando el ticket existe, está clasificado y
  tiene su cadena; avisale el `#id`. Solo con orden expresa suya se mueve.
- **Nada de tickets de ruido** (doctrina, §B.3): un defecto reproducido, con
  criterios, y después de buscar duplicados.
- **No inventes la épica ni el proyecto.** Un bug de forms va al proyecto
  `AI Factory`, épica `forms` (la misma que asigna el mapeo del intake para
  `DynamoForms`). El lane `dynamo` de la doctrina es el ruteo de la sesión, no
  la épica de un bug de forms: `lane` en `ops_add` es alias de `epica`. Ninguna
  tool crea épicas (#17495, `ops_120`): `ops_add`/`ops_update` con una épica
  inexistente o archivada fallan con `422` `EPICA_NOT_FOUND`/`EPICA_ARCHIVED`,
  sea cual sea el token. Las épicas solo se crean desde la UI: revisá el
  nombre exacto, que distingue mayúsculas. Si hay duda genuina entre dos productos, bloqueá y
  preguntá.
- **Un reporte duplicado es peor que ninguno.** Antes de crear, buscá con
  filtros que acoten (`ops_list({ project: "AI Factory", epica: "forms", status: "backlog" })`):
  devuelve hasta 200 ítems por página, en orden de id **ascendente**; si dice
  `⚠ ops_list truncado`, seguí con `after_id` (lo nuevo está en la última
  página). No filtra por link: buscá en el JSON el título o el
  `forms:response:<uuid>`. El intake deduplica por ese link exacto; `ops_add`
  **no deduplica nada**.
- **Cerrá siempre con nota.** Todo trabajo sobre un ticket termina en
  `append_note` (qué se hizo, resultado, links a commits/PRs). Sin nota, el
  cierre es inválido.
- **Nunca pegues un token, password o connection string** en un ticket, una
  nota o una descripción de form. Solo su ubicación. Un valor en un
  transcript cuenta como expuesto y hay que rotarlo.

## B.7 Playbook de cierre (copiable)

1. Confirmá contra qué board hablás (§B.0: `dynamo_session_status({})` →
   `ambiente: "PROD ⚠️"`) y cargá las tools.
2. Verificá que podés enviar el form: global-admin o admin del proyecto
   `Dynamo Support` (§B.2, "Quién puede enviar"). Si no, andá al paso 10.
3. Buscá duplicados (`ops_list` acotado y paginado, §B.6; o el `response_id` si
   ya reportaste).
4. Armá el cuerpo del reporte con la plantilla de §B.4 — con criterios de
   aceptación, y dentro de los 10 240 bytes.
5. Enviá `forms_submit_private_response` con los 7 campos requeridos
   (`comp-support-01-cliente`, `-02-app`, `-03-titulo`, `-04-tipo`,
   `-05-prioridad`, `-06-descripcion`, `-08-solicitante`) + la URL del repo
   oculta + el `form_version` recién leído + un `idempotency_key` nuevo
   (§B.2). Guardá el `response_id`.
6. Adjuntá evidencia sobre ese `response_id` (§B.2.1: link de subida humana
   con `forms_request_attachment_upload` + `forms_get_attachment_upload`, o
   PUT directo si tu cliente tiene egress a Blob) y verificá la nota
   `Adjunto:` en el ticket.
7. **Validá el resultado real, no lo que creés que quedó**: encontrá el
   ticket por `forms_list_notifications` (`provider_response.body.id`), mirá
   que tenga subtasks y la nota de cadena (§B.2, "Verificación obligatoria").
8. Si no apareció o no clasificó: diagnosticá con `forms_list_notifications` /
   `ops_factory_diagnose` / `ops_intake_mapping_health` y **reportáselo a
   Daniel**. Cuando el problema de token o infra esté arreglado, reentregá con
   `forms_retry_notification`; no abras un segundo ticket por el mismo
   síntoma.
9. **Avisá lo que queda manual**: el `#id`, que la raíz espera en `backlog` a
   que Daniel la pase a `todo`, y lo que dependa de una persona (la evidencia
   que todavía tiene que subir por el link).
10. Solo si el camino del form no aplica: `ops_add` + `append_note` +
    `ops_generate_chain` (§B.3), y después el mismo paso 9.

## B.8 Anti-patrones (cada uno pasó de verdad, salvo los marcados `[por código]`)

- **Crear tickets de ruido**: sin reproducir, sin buscar duplicados o sin
  criterios de aceptación. El board es de Daniel; un ítem sin contenido es
  trabajo para él.
- **Usar un MCP de ops que no sea el gateway** (stdio local u
  `ops.dynamotech.co/mcp`, ambos retirados): si una sesión vieja todavía lo
  tiene configurado, no es PROD. No rompe: **miente**.
- **Mandar `comp-support-07-pasos`** (o cualquier id que no esté en el schema
  vivo) — ese texto se descarta y el reporte llega sin pasos.
- **Dejar el select oculto de "URL Repositorio" vacío y confiar en el mapeo**
  — hay red (`ops_46`, `ops_51`, `ops_57` y `ops_92` mapean la app al repo) pero solo
  para 8 apps; cualquier app sin fila activa nace sin `repo` y el analyst se auto-bloquea en el primer paso.
- **Marcar `Nueva_funcionalidad` para "que se arregle rápido"**: mapea a
  `feature`, no despacha, y el ticket duerme en `backlog`. (`Mejora` ya no
  existe en el form.)
- **Mandar el archivo como data URL dentro de `response_data`** (se rechaza con
  `RAW_DATA_URL_REJECTED`), o en base64 por `forms_submit_attachment` si no es
  trivialmente chico, o adjuntar con el link y no llamar
  `forms_get_attachment_upload`: el adjunto no se registra y nunca llega al
  ticket (§B.2.1).
- **Pasar `custom_fields.dispatch_mode: "factory"` a mano** creyendo que
  "empuja" el ticket: suprime la derivación y saltea el gate.
- **Forzar `sprint_id` al sprint activo, o la raíz a `todo`, sin orden de
  Daniel**: saltea #4688 y `root_not_todo`. Dejá el default (activo + 1) y
  `backlog`. `[por código]`
- **Dar por encolado un ticket porque tiene subtasks**: sin la raíz en `todo`
  están excluidas con `root_not_todo`. `[por código]`
- **Buscar el ticket barriendo `ops_list`**: devuelve 200 ítems en orden de id
  ascendente y no filtra por link; el recién creado queda en la última página
  y "no aparece". El id está en la notificación del webhook (§B.2).
  `[por código]`
- **Poner `forms:response:`, `forms:attachment:` o `ado:` en `links` de
  `ops_add`/`ops_update`**: `RESERVED_LINK`, el alta no se crea. `[por código]`
- **Pegar logs enteros en la descripción**: pasar de 10 240 bytes hace que el
  intake responda `400`, forms reintenta 3 veces y la notificación queda
  `failed` sin ticket. `[por código]`
- **Escribir el ticket sin criterios de aceptación** y esperar que el agente
  "entienda": cierra `blocked` con `sistémico: Ticket insuficiente`.
- **Meter dos bugs en un ticket** — la cadena arregla uno y cierra.
- **Dar por enviado el reporte porque el form devolvió el `response_id`**: el
  webhook al intake es otro salto y ya falló 4 veces seguidas con `401` sin
  alerta.
- **Reenviar el form al no ver el ticket**: con un `response_id` nuevo el
  dedup no lo reconoce y vas a terminar con dos tickets cuando el token se
  arregle. La recuperación es `forms_retry_notification` sobre la misma
  notificación.
