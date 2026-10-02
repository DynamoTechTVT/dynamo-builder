---
name: bugs-agent
description: Use when writing a Claude Code skill usable by anyone with zero context, or reporting a DynamoForms bug to DynamoSupport via MCP into the factory. Part 1: SKILL.md documentation standard — English "Use when" frontmatter description, zero assumed context, verified literal examples, explicit gaps/anti-patterns, forms-builder as canonical reference. Part 2: DynamoForms defect-reporting path — "Solicitud de Soporte" form (form_id 7ee5fffd-0322-44c1-9978-99813c796516) via forms_submit_private_response, webhooked to ops-dynamo's intake endpoint, classified by ops.intake_field_mappings, auto-generating the factory chain for ticket_type bug/gap — plus an ops_add fallback with minimum fields (epica, repo, ticket_type, active sprint_id, acceptance criteria) to keep a ticket unblocked, and the rule that a non-factory, non-ticket-bot agent needs Daniel's explicit authorization before calling it.
---

# bugs-agent — documentar skills + reportar bugs de DynamoForms al factory

Dos mundos en un solo documento, porque el segundo es el caso de prueba del
primero:

1. **§A — Estándar de documentación de skills.** Qué hace que un `SKILL.md`
   sea usable por *cualquiera* sin contexto previo. Caso de referencia:
   `plugins/dynamo-builder/skills/forms-builder/SKILL.md`.
2. **§B — Reportar un bug de DynamoForms a DynamoSupport vía MCP** de forma
   que el ticket llegue bien formado al board de ops y **fluya solo al
   factory**, sin quedarse en `backlog` ni auto-bloquearse.

Todo lo de §B está **verificado contra el sistema vivo el 2026-09-15**
(código de `ops-dynamo`, board PROD vía el gateway `mcp.dynamotech.co`, y el
form real de PROD). Donde algo sale de un plan y no del sistema corriendo,
está marcado como tal.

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

## A.2 El frontmatter YAML — las dos únicas claves obligatorias

```yaml
---
name: forms-builder
description: Use when designing or building a form in DynamoForms (forms-dynamo) via MCP tools (forms_create_form, forms_update_form, ...) for any Dynamo client/project. Covers the full component catalog (26 field types), the 4 intake typologies ... For a zero-context agent building a production-quality, well-integrated form end-to-end.
---
```

Reglas, todas con motivo:

- **`description` va en INGLÉS y en tercera persona**, aunque el cuerpo esté
  en español. Es el texto contra el que el runtime decide *si carga esta
  skill*: es un problema de matching, no de lectura humana.
- **Empieza literal con `Use when ...`.** Después, y en este orden:
  1. **Disparadores concretos** — el verbo del usuario y los nombres propios
     (repo, producto, tools). `forms-builder` nombra `forms_create_form`,
     `forms_update_form`, … : si el agente ve esas tools, matchea.
  2. **Alcance** — qué cubre. Enumerar, no adjetivar: *"the full component
     catalog (~23 field types), the 4 intake typologies"*.
  3. **Anti-alcance** cuando hay riesgo real de confusión: *"general and
     cross-client, **not** scoped to one customer's instance"*.
  4. **Cierre con el público**: *"Use for a zero-context agent that needs
     to …"*.
- **Una sola oración larga o dos — nunca un párrafo con saltos de línea.**
  El frontmatter es YAML: un `:` suelto, unas comillas mal cerradas o un
  salto de línea sin indentar rompen la carga entera de la skill.
- **Nada de "helps you", "this skill provides", "powerful"**. Un verbo, un
  objeto, un contexto.
- **`name` y nada más** además de `description`. Sin `version`, `author`,
  `tags` inventados: claves no soportadas son ruido que nadie lee.

## A.3 Cero contexto asumido — las seis cosas que el cuerpo SIEMPRE abre

Mirá cómo lo hace `forms-builder` en sus primeras 30 líneas:

1. **Una línea de qué es y para quién** — "playbook GENERAL, cross-cliente,
   para un agente **sin ningún contexto previo** de este repo".
2. **Cómo cargar las tools**, literal y copiable:
   `ToolSearch({query: "forms_", max_results: 40})`. Una skill que asume que
   las tools ya están cargadas falla con `InputValidationError` en la primera
   llamada y el agente no sabe por qué.
3. **Chequeo de identidad/entorno antes de escribir nada** —
   `dynamo_session_status({})`, y **qué NO te dice** esa tool (no resuelve el
   `project_id`). Decir lo que una tool no hace vale tanto como decir lo que
   hace.
4. **Inventario tabulado de la superficie** — las 34 tools agrupadas por
   categoría, con el gotcha de cada grupo en la misma fila.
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
  `docs/clientes/<cliente>/`. Una skill de infraestructura compartida que
  filtra el caso de un cliente deja de ser reusable y además filtra datos.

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
  motivo no sobrevive a la primera presión de tiempo.
- **Callouts para lo irreversible.** `forms-builder` le dedica un bloque
  entero a `forms_delete_form` (única operación destructiva de 34): qué
  borra, qué no, qué segundo factor pide, cuál es la alternativa no
  destructiva, y la prohibición explícita de llamarla "por las dudas".
- **Tablas para todo lo enumerable** (tools, tipos, valores válidos, motivos
  de exclusión). Una tabla se escanea; tres párrafos no.

## A.6 Qué NO incluir

| No va | Por qué / dónde va |
|---|---|
| Historial de conversación, "Daniel pidió que…" | El prompt del sub-agente es un contrato aparte; la skill es atemporal |
| Doctrina global (tiers, branching, reglas de costo) | Vive en `~/.claude/rules/core.md`; acá se **referencia**, no se copia |
| Secretos: tokens, passwords, connection strings | Solo su **ubicación y política**. Un valor en un doc = valor rotado |
| Datos de un cliente puntual | `docs/clientes/<cliente>/` |
| Narrativa de cómo se descubrió algo | El hallazgo sí; la crónica no (eso es `docs/research/`) |
| Estado transitorio sin fecha ("hoy está roto") | Si va, va fechado y con la condición de salida |
| Resúmenes al final, "en conclusión" | Ruido: la skill se lee para ejecutar |

## A.7 Checklist antes de dar una skill por terminada

- [ ] `name` == nombre del directorio == kebab-case.
- [ ] `description` en inglés, arranca con `Use when`, nombra tools/repos
      concretos, cierra con el público objetivo, en 1–2 oraciones sin saltos.
- [ ] El cuerpo dice cómo **cargar las tools** y cómo **verificar identidad**
      antes del primer write.
- [ ] Hay un inventario de la superficie **y** una lista de gaps.
- [ ] Cada ejemplo usa literales reales verificados; ningún shape inventado
      sin marcarlo.
- [ ] Toda operación irreversible tiene callout, segundo factor y
      alternativa no destructiva.
- [ ] Hay playbook numerado y lista de anti-patrones.
- [ ] Cero secretos, cero datos de cliente, cero doctrina copiada.
- [ ] **Prueba final:** dáselo a un agente sin contexto y que lo ejecute. Si
      pregunta algo que la skill debería contestar, esa pregunta es el
      próximo párrafo.

---

# §B — Reportar un bug de DynamoForms al DynamoSupport vía MCP

## B.0 Antes de nada: contra qué board estás hablando

Hay **tres caminos distintos al "board de ops"** y no son intercambiables:

| Camino | Backend real |
|---|---|
| MCP `ops` por HTTP en el gateway `mcp.dynamotech.co` (tools `ops_*` de esta sesión) | **Board PROD real** ✅ |
| MCP `ops` por stdio local (`node server.js`, config dir `~/.claude`) | SQLite local **desactualizado** — devuelve data plausible y falsa ❌ |
| Conector `Dynamo` de claude.ai | PROD + dominios `forms_*`/`auth_*`/`analytics_*` ✅ |

Si tus tools `ops_*` vienen del gateway (namespace MCP del gateway, junto con
`forms_*`, `auth_*`, `analytics_*`), estás contra PROD. Cargalas primero:

```
ToolSearch({query: "ops_", max_results: 30})
ToolSearch({query: "forms_", max_results: 40})
```

## B.1 El pipeline real, de punta a punta

```
Solicitud de Soporte (form PROD de forms-dynamo, proyecto "Dynamo Support")
  └─ canal webhook de custom_form_notifications  (Function App func-forms-dynamo-prod)
      └─ POST https://ops.dynamotech.co/api/intake/support   [Bearer OPS_INTAKE_TOKEN]
          ├─ mapFormsEnvelope()      → title / description / priority_hint / repo / attachments
          ├─ ops.intake_field_mappings → project_id, epica, ticket_type, owner, repo
          ├─ itemAdd()               → raíz `[support] <título>`, status=backlog,
          │                            sprint activo del proyecto, links=[forms:response:<id>],
          │                            custom_fields.ticket_type → deriva dispatch_mode
          ├─ itemUpdate()            → custom_fields.origen='dynamosupport'
          │                            (paso aparte y fail-open, para no arrastrar
          │                             ticket_type si el proyecto no declara `origen`)
          └─ generateChainForRoot()  → subtasks status='todo' si ticket_type ∈ {bug, gap}
                                        └─ cola del factory (VM, poll cada 45 s)
```

Verificado en `ops-dynamo`: `ui/server.mjs` (`isFormsEnvelope` / `mapFormsEnvelope` /
`resolveIntakeMapping` y el handler de `POST /api/intake/support`) + `db.js`
(`deriveDispatchModeForTicketType`, `resolveChainPipelineType`,
`generateChainForRoot`, `factoryQueueSnapshot`). Del lado forms, el webhook
existe y está **activo** hoy: `custom_form_notifications` del form trae
`"Ops Intake — DynamoSupport"`, `channel_type: webhook`,
`target_url: https://ops.dynamotech.co/api/intake/support`
(comprobable con `forms_list_custom_notifications({ form_id })`).

Dos consecuencias que mandan sobre todo lo demás:

- **El intake NO clasifica por heurística.** Sale con `ticket_type` solo si
  hay una fila pre-configurada por Daniel en `ops.intake_field_mappings`
  (ADR-0131 §4). Sin `ticket_type` no hay cadena, y sin cadena el ticket es
  invisible para el dispatcher.
- **`going_to_dispatch` ya no existe** (migración `ops_45`; decisión en
  **ADR-0130** — el código y varios planes todavía la citan por su número
  viejo **ADR-0128**, purgado el 2026-08-28 y consolidado en 0130; el texto
  original vive en `docs/archive/purga-adrs-2026-08-28/`). La única superficie
  de intención es el custom field **`dispatch_mode`** (`factory` | `manual`),
  que se **deriva** de `ticket_type` cuando el alta lo setea. Cualquier doc
  que todavía diga `going_to_dispatch` está viejo.

## B.2 Camino canónico — enviar la "Solicitud de Soporte" vía MCP

Es el camino preferido: no pasa por `ops_add` (así que no choca con el gate de
escritura del worklist), deja trazabilidad `forms:response:<uuid>`, clasifica
solo y dedupea por ese link.

⚠️ **Lo que NO es: un atajo para saltear la autorización de Daniel.** El
resultado final es el mismo — un ticket en su board y, si clasifica a
`bug`/`gap`, una cadena de la fábrica corriendo. Que la puerta sea un
formulario no convierte el reporte en autorizado: mandá la solicitud cuando
Daniel te pidió reportar el defecto (o cuando es un bug que él mismo está
mirando con vos), no "porque tiene sentido". La regla de §B.3 es sobre el
efecto, no sobre qué tool lo produjo.

**Datos del form [verificado en vivo, versión 17, 2026-10-01]:**

| Campo | Valor |
|---|---|
| `form_id` | `7ee5fffd-0322-44c1-9978-99813c796516` |
| Título | `Solicitud de Soporte` |
| Proyecto | `Dynamo Support` — `68d1dd80-d6ba-43a6-888c-9faf791b2db7` |
| `is_public` | **`false`** → se envía con `forms_submit_private_response`, nunca con la pública |
| `status` | `active`, sin ventana de disponibilidad |

### Componentes exactos

| `component_id` | Tipo | Req. | Qué poner |
|---|---|---|---|
| `comp-support-01-cliente` | select | ✅ | Cliente/proyecto afectado. Valores: `Accione`, `AI Factory`, `ATEMPI`, `Ditransa`, `Dynamo Support`, `EGM`, `El Gregario`, `ESM`, `JV's management`, `Ops Comerciales`, `QA`, `Strategia`, `TVT Commercial`, `Vigilancia Fisica`, `Zoft Security`. Es el campo que **puede** mover el ticket a otro PROYECTO del board — pero el seed de `ops.intake_field_mappings` solo tiene fila exacta para `AI Factory` y `Ops Comerciales`: **todo lo demás (incluido `ESM`) cae en el catch-all → proyecto AI Factory**. Elegí el cliente real igual: queda en la descripción y es lo que Daniel usa para agregar la fila el día que ese cliente tenga proyecto propio. |
| `comp-support-02-app` | select (shared resource `5e5e99ab-d995-4cf1-b042-b260f14a899b`, columna `nombre_aplicativo`) | ✅ | `DynamoForms` para un bug de forms. **Define la ÉPICA** (`DynamoForms` → épica `forms`; sin match → épica `support`) **y es el respaldo del `repo`** (`ops_46`: `DynamoForms` → `forms-dynamo`). |
| `comp-support-03-titulo` | text | ✅ | Título. ≤ 300 chars (más largo → `400` del intake). Una línea, sin "no funciona". |
| `comp-support-04-tipo` | select | ✅ | `Bug` · `GAP` · `Soporte` · `Nueva_funcionalidad` (ojo el guión bajo). **Define `ticket_type` y por lo tanto si despacha.** `Mejora` ya **no existe** en la v17 (un valor fuera de las opciones no clasifica). |
| `comp-1787949041295` | select **oculto** (mismo shared resource, columna `url_repositorio`, `dynamicFilter` sobre `comp-support-02-app`) | — | URL del repo. Para forms: `https://github.com/DynamoTechTVT/forms-dynamo` [verificado: existe en el maestro]. **Pasalo explícito**: es `hidden` y su filtro dinámico es de UI, no corre en un submit por MCP. Ops lo normaliza a NOMBRE (`repoNameFromFormValue`) y guarda la URL cruda en `links`. Si lo omitís, el mapeo app→repo de `ops_46` rellena el campo para las 6 apps sembradas (ops, forms, auth, analytics, mcp, finance) — mandalo igual: lo declarado en el form GANA, y para una app sin fila el ticket nace sin `repo`. |
| `comp-support-05-prioridad` | select | ✅ | `P0` · `P1` · `P2`. Llega como *priority hint* a la nota; **no se aplica automáticamente** al campo `priority` del ticket. |
| `comp-support-06-descripcion` | textarea | ✅ | **El cuerpo entero del reporte.** Ver plantilla en §B.4. |
| `comp-support-08-solicitante` | radio | ✅ | `Andrés` · `Daniel` · `Julián` · `Samuel` · `Stevens`. |
| `comp-support-10-evidencia` | image_multiple (≤ 5) | — | Capturas. **No van en `response_data`** — ver abajo. Solo por `forms_begin/finish_attachment_upload` (el link de subida humana NO acepta `image_*`). |
| `comp-1788387712870` | file_multiple (≤ 20; pdf/docx/jpg/png/html/xlsx/txt/md) | — | Adjuntos. Ídem. **Es el campo a usar con el link de subida humana** (acepta también `.jpg`/`.png`, así que sirve para capturas). |

⚠️ **No existe un componente "Pasos" en la versión viva.** `ui/server.mjs`
todavía lista `comp-support-07-pasos` y `comp-support-10-repo` en su mapeo
(`SUPPORT_FORM_DESCRIPTION_FIELDS` / `SUPPORT_FORM_REPO_FIELD`, fallbacks
legacy), pero en la **v17 del form no están** — el id `comp-support-10-*` hoy
es *Evidencia* [verificado con `forms_get_form` el 2026-09-15]. Los pasos de
reproducción van **dentro de `comp-support-06-descripcion`**.

Y el texto bajo una clave que no está en el schema **se pierde en silencio**,
no es una hipótesis: el RPC de submit inserta `response_data` tal cual (no
valida claves), pero el trigger que arma el envelope del webhook **itera los
componentes del schema del form**, no las claves de `response_data` — una
clave huérfana queda guardada en `form_responses` y nunca viaja a ops. La
evidencia y los adjuntos (`image_multiple`/`file_multiple` — el catálogo real
es `image_single|image_multiple|file_single|file_multiple`, no `image`/`file`)
no van por `response_data` porque **suben a Storage** (`forms_begin/finish_attachment_upload`)
y viajan en `body.attachments` del envelope (`ui/server.mjs:3081`), no porque
el bucle los filtre. Lo que el bucle sí excluye por `NOT IN (...)` es
`signature`, `location` e `info_text`.

### La llamada

```js
forms_submit_private_response({
  form_id: "7ee5fffd-0322-44c1-9978-99813c796516",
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
- **Nunca** `skip_notifications: true` — ese flag (default `false`, y solo
  aceptado a un global-admin) silencia justamente el webhook que crea el
  ticket. Existe para migraciones/seeds M2M en loop, no para un envío real.
- **Adjuntos**: `response_data` **rechaza** un data URL de imagen crudo
  (`assertNoRawDataUrl`, regex `^data:image/` → `RAW_DATA_URL_REJECTED`) —
  **nunca** base64 en el payload. Primero se envía la respuesta; después se
  adjunta sobre ese `response_id` por UNA de dos vías (ver §B.2.1).

### B.2.1 Adjuntar evidencia al ticket

Un agente MCP **no puede mandar el archivo** dentro del request. Hay dos
vías, según si tu cliente tiene salida de red a `*.blob.core.windows.net`:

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
   Verificalo con `ops_notes({ id })` (el worker de notificaciones corre cada
   1 min). ⚠️ **La URL firmada de la nota vale 1 hora** (decisión de Daniel,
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

Para encontrar el ticket: `ops_list({ project: "AI Factory", epica: "forms" })`
devuelve >500 KB — el cliente lo vuelca a archivo; buscá ahí el título o
`forms:response:<response_id>` en vez de leerlo entero.

Si la nota `Adjunto:` no aparece en ~1 min: `forms_list_notifications({
project_id: "68d1dd80-d6ba-43a6-888c-9faf791b2db7", include_logs: true })`
— buscá la notificación webhook de tu `response_id` (un `429` reintentando es
normal unos segundos si el adjunto llegó antes que el ticket). Como último
recurso, poné el link firmado que te devuelve el paso 4 en una nota del
ticket — fallback, no sustituto.

### Cómo se traduce tu elección de "Tipo" a comportamiento del factory

Seed de `ops.intake_field_mappings` *(verificado en
`db/migrations/20260821120000_ops_38_intake_field_mappings.sql`; la tabla la
edita Daniel desde `/automations` → pestaña INTAKE, así que el mapeo vigente
puede diferir — verificá el resultado, no lo asumas)*:

| Tipo en el form | `ticket_type` | `dispatch_mode` derivado | Cadena |
|---|---|---|---|
| `Bug` | `bug` | `factory` | `full`: analyst → architect → implementor → tester → reviewer |
| `GAP` | `gap` | `factory` | `full` (fila agregada en `ops_53_intake_mapping_gap`) |
| `Soporte` | `gap` | `factory` | `full` (ADR-0137 eliminó el pipeline `lite`) |
| `Nueva_funcionalidad` | `feature` | `manual` (no hay `plan_ref` en un intake) | **ninguna** — queda en `backlog` esperando definición humana |
| (sin match) | `NULL` | ausente ⇒ `manual` | ninguna |

**Si querés que el reporte fluya solo al factory, el tipo tiene que resolver
a `bug` o `gap`.** Un defecto real = `Bug`. No disfraces una mejora de bug
para saltar el gate: el gate existe porque una feature sin definición humana
quema una cadena entera.

### Verificación obligatoria (no es opcional)

El canal ya falló **en silencio**: entre el 2026-08-30 y el 2026-08-31 cuatro
respuestas devolvieron `401 Unauthorized` por drift del `OPS_INTAKE_TOKEN`
entre los dos repos, y nadie se enteró hasta que Daniel las encontró a mano
(`docs/research/dynamosupport-401-intake-token-drift.md`). Después de enviar:

```js
ops_list({ project: "AI Factory", epica: "forms" })   // buscá links con forms:response:<tu response_id>
```

- **Aparece con subtasks** → listo, está encolado.
- **Aparece sin subtasks** → no se clasificó (`ticket_type` NULL) o es
  `feature`. Reportá eso, no lo "arregles" creando otro ticket.
- **No aparece** → el webhook falló. Diagnosticá con
  `forms_list_notifications({ project_id: "68d1dd80-d6ba-43a6-888c-9faf791b2db7", include_logs: true })`
  (mirá `status`, `attempts`, `error_message`) y **avisale a Daniel**: es un
  problema de token/infra, no algo que se resuelve reenviando el form.

## B.3 Fallback — crear el ticket directo con `ops_add`

> 🔒 **Regla no negociable.** `ops_add` lo usan libremente **solo**
> `ticket-bot` (invocado por Daniel) y los agentes del factory
> (`WORKLIST_FULLACCESS=1`). **Cualquier otro agente —incluido el padre/
> coordinador— DEBE pedir autorización explícita antes de llamarlo.** Forma
> correcta: *"¿Creo un ticket para X en lane Y?"* → esperar el sí de Daniel →
> crear. Sin autorización explícita: **no se crea**, por más sentido que
> tenga. `ops_update` / `ops_assign` / `ops_delete`: **prohibidos** para un
> agente interactivo.
>
> Quién hace cumplir qué, sin ilusiones: la regla "un agente interactivo pide
> permiso" es **doctrina de Daniel** (`~/.claude/rules/core.md` → *Worklist*),
> no un check del servidor. Lo que el servidor gatea es el **scope del token**
> (`mcp/tools.mjs`: `caps = { add, write, done }` — scope `read` no puede ni
> `ops_add` ni escribir; `write` sí puede ambas). O sea: si tu token tiene
> scope `write`, **nada mecánico te va a detener** — la regla la cumplís vos.
> Ese es exactamente el motivo por el que está escrita acá.

Usalo solo cuando el camino B.2 no aplica (el form está caído, o el hallazgo
salió de tu propio trabajo y Daniel te pidió tiquetearlo).

**Paso 1 — resolver el sprint activo del proyecto destino.** `ops_sprints`
no toma parámetros y lista los sprints de **todos** los proyectos: filtrá por
`project_id` y tomá el que tiene `is_active: true` (al 2026-09-15, AI Factory
`501d4653-…` → `id: 35`, 2026-09-14→20; **resolvelo cada vez**, ese número
cambia todas las semanas).
Omitir `sprint_id` con un sprint activo vigente ⇒ la subtask queda excluida
de la cola con motivo `sprint_mismatch`. El intake lo resuelve solo; a mano,
no.

**Paso 2 — crear la raíz.** Campos mínimos de un bug de forms bien formado:

```js
ops_add({
  project_id: "AI Factory",          // nombre o uuid 501d4653-dfbd-45ea-a987-f30f0bbc15b7
  epica:      "forms",               // épica, NO el proyecto
  title:      "[support] Vista Respuestas: la tabla no tiene scroll propio; se scrollea el lienzo entero",
  status:     "todo",                // OBLIGATORIO. Valores AI Factory: backlog|todo|wip|blocked|on_hold|to_be_human_reviewed|cancelled|done
  repo:       "forms-dynamo",        // NOMBRE del repo, no la URL — sin esto el analyst se bloquea en el primer paso
  priority:   "P1",                  // P0|P1|P2|P3
  sprint_id:  35,                    // el sprint ACTIVO del proyecto (paso 1)
  custom_fields: { ticket_type: "bug" },   // ⚠ NO pases dispatch_mode: dejá que se derive
  links: ["https://forms.dynamotech.co/...", "forms:response:<uuid> si existe"]
})
```

Por qué cada uno:

- **`repo`** — `automation/agents/analyst.md` bloquea en el paso 1 con
  `criterio: falta el campo repo en la subtask y en el padre` si no está. Es
  la causa #1 de tickets `[support]` auto-bloqueados históricamente.
- **`custom_fields.ticket_type`** — sin él no hay derivación, `dispatch_mode`
  queda ausente ⇒ fail-safe `manual` ⇒ `generateChainForRoot` responde
  `dispatch_mode=manual` y no genera nada.
- **No pasar `dispatch_mode`** — la derivación (`db.js`,
  `deriveDispatchModeForTicketType`) solo corre cuando el caller **no** lo
  mandó. Pasarlo explícito la suprime. Dos gates que tira duro a propósito:
  `new_development` + `factory`, y `feature` + `factory` sin `plan_ref` en la
  misma escritura.
- **`title`** — el prefijo `[support]` es convención del intake; a mano es
  opcional. Un tag literal `[bug]`/`[gap]` en el título sirve de red
  (triage Tier 0 lo infiere), pero **solo si la raíz está en `todo`**: no lo
  uses en lugar de `ticket_type`.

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
idempotente sobre una cadena viva. Si responde
`NO generada — dispatch_mode=manual`, te faltó el `ticket_type`. Si responde
`bloqueada (gate de definición de features)`, es un `feature` sin `plan_ref`:
correcto, no lo fuerces.

## B.4 Anatomía de un reporte que un agente puede ejecutar

Mismo texto sirva para `comp-support-06-descripcion` o para el `append_note`:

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
dejalo sin `done`: el no-reproduce se cierra en `to_be_human_reviewed` con la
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

## B.5 Por qué un ticket no despacha — tabla de diagnóstico

Elegibilidad **real** (`db.js: factoryQueueSnapshot`): candidatas son **solo
las subtasks** (`parent_id != null`) en `status='todo'`. Una raíz nunca entra
a la cola por sí misma.

| Motivo (ledger de exclusión) | Qué pasó | Arreglo |
|---|---|---|
| `dispatch_mode_manual` | Falta `ticket_type`, o es `feature`/`new_development` | Clasificar (autorización de Daniel para `ops_update`) |
| `sprint_mismatch` | El `sprint_id` (propio o heredado del root) ≠ sprint activo del proyecto | Asignar el sprint activo |
| `predecesor_abierto` | Una subtask previa del pipeline sigue abierta | Esperar — es el orden, no un fallo |
| `blocked` | Un sibling anterior quedó `blocked` | Leer su `blocker_note` |
| `decision_pendiente` | Predecesora cerrada con `decision_required=1` | Decide Daniel |
| `epica_archived` | La épica está archivada | Mover de épica |
| *(sin cadena)* | La raíz nunca pasó por `generateChainForRoot` | `ops_generate_chain({id})` |
| *(bloqueo del agente)* | Falta `repo`, faltan criterios, falta `plan_ref` en un `feature` | Completar el ticket |

Sin SSH: `ops_factory_diagnose` (solo lectura) devuelve el ledger de
exclusión y el último tick; `ops_factory_status` dice si la fábrica está
prendida. **Prender la fábrica es exclusivamente humano** (dos interruptores
independientes: power de la VM y "modo ejecutar"), y a propósito no tiene
tool MCP. Un ticket perfecto con la fábrica apagada no corre: eso no es un
bug del ticket.

## B.6 Reglas duras

- **Nunca cierres un ticket en `done`.** El techo de cualquier agente es
  `to_be_human_reviewed`; solo Daniel promueve a `done`. Hay enforcement
  server-side, pero **parcial y no es tu red**: solo en transporte HTTP, solo
  con scope distinto de `admin`, y solo sobre ítems **raíz** — una subtask sí
  la puede cerrar `done` un token `write`. La regla la cumplís vos.
- **`ops_add` sin autorización explícita de Daniel: prohibido** para un
  agente interactivo; `ops_update`/`assign`/`delete` también (§B.3 — doctrina,
  no un check del servidor).
- **No inventes el lane/proyecto.** Se deduce del contexto (repo Dynamo →
  lane `dynamo`); si hay duda genuina entre dos productos y el `$PWD` no
  resuelve, **bloqueá y preguntá**.
- **Un reporte duplicado es peor que ninguno.** Antes de crear, buscá:
  `ops_list({ project: "AI Factory", epica: "forms" })` y el
  `forms:response:<uuid>` si existe. El intake deduplica por ese link exacto;
  `ops_add` **no deduplica nada**.
- **Cerrá siempre con nota.** Todo trabajo sobre un ticket termina en
  `append_note` (qué se hizo, resultado, links a commits/PRs). Sin nota, el
  cierre es inválido.
- **Nunca pegues un token, password o connection string** en un ticket, una
  nota o una descripción de form. Solo su ubicación. Un valor en un
  transcript cuenta como expuesto y hay que rotarlo.

## B.7 Playbook de cierre (copiable)

1. Confirmá contra qué board hablás (§B.0) y cargá las tools.
2. Buscá duplicados (`ops_list`, o el `response_id` si ya reportaste).
3. Armá el cuerpo del reporte con la plantilla de §B.4 — con criterios de
   aceptación.
4. Enviá `forms_submit_private_response` con los 7 campos requeridos + la URL
   del repo oculta + el `form_version` recién leído (§B.2). Guardá el
   `response_id`.
5. Adjuntá evidencia sobre ese `response_id` (§B.2.1: link de subida humana
   con `forms_request_attachment_upload` + `forms_get_attachment_upload`, o
   PUT directo si tu cliente tiene egress a Blob) y verificá la nota
   `Adjunto:` en el ticket.
6. Verificá en el board que el ticket existe y **tiene subtasks**
   (§B.2 "Verificación obligatoria").
7. Si no apareció o no clasificó: diagnosticá con `forms_list_notifications`
   / `ops_factory_diagnose` y **reportáselo a Daniel**. No abras un segundo
   ticket por el mismo síntoma.
8. Solo si el camino del form no aplica y Daniel te autorizó: `ops_add` +
   `append_note` + `ops_generate_chain` (§B.3).

## B.8 Anti-patrones (cada uno pasó de verdad)

- **Llamar `ops_add` "porque tiene sentido"** sin autorización explícita. El
  worklist es de Daniel; un ítem no autorizado es ruido.
- **Usar el form como puerta de atrás al board.** Mismo efecto (ticket +
  cadena), misma regla: se reporta lo que Daniel pidió reportar.
- **Leer/escribir el board por el MCP stdio local** (`~/.claude`) y confiar
  en lo que devuelve: es SQLite viejo. No rompe: **miente**.
- **Mandar `comp-support-07-pasos`** (o cualquier id que no esté en el schema
  vivo) — ese texto se descarta y el reporte llega sin pasos.
- **Dejar el select oculto de "URL Repositorio" vacío y confiar en el mapeo**
  — hay red (`ops_46` mapea la app al repo) pero solo para 6 apps sembradas;
  para cualquier otra el ticket nace sin `repo` y el analyst se auto-bloquea
  en el primer paso.
- **Marcar `Nueva_funcionalidad` para "que se arregle rápido"**: mapea a
  `feature`, no despacha, y el ticket duerme en `backlog`. (`Mejora` ya no
  existe en el form.)
- **Mandar el archivo en base64 dentro del request**, o adjuntar con el link
  y no llamar `forms_get_attachment_upload`: el adjunto no se registra y
  nunca llega al ticket (§B.2.1).
- **Pasar `custom_fields.dispatch_mode: "factory"` a mano** creyendo que
  "empuja" el ticket: suprime la derivación y saltea el gate.
- **Crear la raíz sin `sprint_id`** con un sprint activo vigente →
  `sprint_mismatch`, invisible en la cola, sin error visible.
- **Escribir el ticket sin criterios de aceptación** y esperar que el agente
  "entienda": cierra `blocked` con `sistémico: Ticket insuficiente`.
- **Meter dos bugs en un ticket** — la cadena arregla uno y cierra.
- **Dar por enviado el reporte porque el form devolvió 200**: el webhook al
  intake es otro salto y ya falló 4 veces seguidas con `401` sin alerta.
- **Reenviar el form al no ver el ticket**: si el `response_id` es nuevo, el
  dedup no lo reconoce y vas a terminar con dos tickets cuando el token se
  arregle.
