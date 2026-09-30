---
name: analytics-builder
description: Use when building a dashboard in Dynamo Analytics (analytics-dynamo) via MCP tools analytics_* (analytics_create_dashboard, analytics_attach_dataset, analytics_set_dashboard_relation, analytics_get_spec_format, analytics_check_spec, analytics_set_dashboard_spec, analytics_edit_component, analytics_preview_widget_query, analytics_run_widget_query, analytics_grant_dashboard_access, analytics_set_presence_config, etc.) for any Dynamo client/project. Covers the dashboard lifecycle (create, attach datasets, declare relations, author the spec, run/preview the engine, configure access, presence/branding, publication state), 12 creatable component types over 11 query sources, the presentation layer (design v2 `theme`/`style`, lint severities, mobile overrides with `analytics_preview_layout`, layered cross-filters), and the dashboard↔dataset↔form and authorization models (project entitlement, dashboard roles, access groups, inherited Forms roles, project-grain grants). For a zero-context agent building a production-quality dashboard.
---

# analytics-builder — construir dashboards de alta calidad en Dynamo Analytics vía MCP (`analytics_*`)

Playbook GENERAL, cross-cliente, para que un agente **sin ningún contexto previo**
de este repo use las tools MCP `analytics_*` (server `analytics-dynamo`, gateway
`mcp.dynamotech.co`) para diseñar y construir dashboards de alta calidad en
Dynamo Analytics — el ciclo de vida completo, el catálogo de componentes y de
fuentes de datos, y su integración con el resto del ecosistema: datasets
secundarios, relaciones entre forms, motor de queries, presencia, branding,
publicación y el modelo de acceso entero.

**Analytics es `dashboard-as-data`:** un tablero NO es código ni un archivo de
BI — es **un documento JSON** (`dashboard_spec`) guardado en
`analytics.dashboard_specs`, validado por un JSON-Schema canónico
(`db/spec/dashboard_spec.v1.schema.json`) y por la función server-side
`analytics.validate_dashboard_spec`, y ejecutado por un motor de queries en la
DB (`run_widget_query` / `preview_widget_query`). Todo lo que hacés con estas
tools es **escribir y ejecutar ese documento**.

**No existe un ADR único equivalente al "Dynamo Builder" (ADR-20) de forms.**
La doctrina de autoría de analytics está repartida, y estas son las fuentes que
sistematiza este documento (registro central `ops-dynamo/docs/adr/`):

| ADR central | Qué fija |
|---|---|
| **ADR-0090** | Catálogo de componentes CERRADO: una cara nueva del mismo dato es una `style.variant`, **no** un tipo nuevo |
| **ADR-0151** | El catálogo se parte en **MOTORES** (tipos que el gate SQL discrimina) y **PRESETS** (entradas del drawer); `distribution-pie`/`numeric-stats` dejan de ser tipos |
| **ADR-0089** | Rename parcial `widget`→`component`: el **protocolo DB queda congelado** (`p_widget_id`, `widget_*` en errores) |
| **ADR-0091** | `ComponentPresentation` es título-scoped, no card-scoped |
| **ADR-0023** | Producto en dos capas: consola de transacciones (capa 1) y "PowerBI-en-React" (capa 2) |
| **ADR-0164** | Un form puede tener **N dashboards**; el auto-create find-or-create resuelve siempre el DEFAULT. **Supersede a ADR-0043**, que fijaba lo contrario (1 dashboard ↔ 1 form, N diferido) y está marcado `superseded` en el índice central — citá 0164, no 0043 |
| **ADR-0040** | Net presence: cómputo on-the-fly + configuración **explícita** |
| **ADR-0150** | Modelo de lectura **no realtime**: refresco periódico y la UI declara su frescura — es el ADR detrás de los ~10 min de staleness y del envelope `as_of`/`ingested_through` (§1.2 Q9, R5) |
| **ADR-0147** | El canje de `source:"attachment"` vive en el sidecar `server/` de analytics, que firma su propio User Delegation SAS sobre el storage de forms |
| **ADR-0039** | RLS deny-all sin `FORCE` en `analytics.*` |
| **ADR-0019** | Frontera Forms↔Analytics: Forms provee `has_analytics` + handoff; Analytics es dueña del tablero |
| **ADR-0149** | Acceso: herencia de roles de Forms (se LEE, nunca se copia) + grupos propios + grano doble proyecto/dashboard |
| **ADR-0148** | Modelo de seguridad del modo público: 5 capas, doble acknowledgment, acto humano |
| **ADR-0041 / ADR-0101** | El MCP **actúa como el usuario** (cero service-role) y **falla cerrado** |
| **ADR-0060** | Prefijo `analytics_` obligatorio en toda tool |
| **ADR-0046** | Retiro del camino legacy de datos para widgets `metric` |
| **ADR-0168** | Matriz real: `query.group_by` sobre dos campos |
| **ADR-0044 / ADR-0008** | El whitelabel lo hereda de la **organización**, no lo define el tablero |

> ⚠️ Los comentarios del código de `mcp/src/` citan la numeración **local
> pre-consolidación** de analytics (ej. "ADR-0020" = modo público, "ADR-0021" =
> acceso, "ADR-0023" = motores y presets). El mapeo viejo → central está en
> `analytics-dynamo/docs/archive/adr-preconsolidacion/README.md`. Cuando leas un
> número en un comentario de código, traducilo antes de citarlo.

**Esta skill es de infraestructura compartida — cero contenido de un cliente
puntual.** Cualquier caso de negocio (nombres de proyecto, `field_key` reales,
tableros de un cliente) va en los docs del repo, nunca acá. Los ejemplos de spec
de este documento son genéricos.

**Regla de oro si algo no calza:** cuando la forma exacta de un pedazo del spec
no esté 100% confirmada, la salida segura es **preguntársela al sistema**, no
inventarla: `analytics_get_spec_format({})` devuelve el JSON-Schema REAL vigente
en tu ambiente más ejemplos, y `analytics_check_spec` valida forma sin escribir
nada. Un spec que "debería andar" pero no pasa el ajv de tu ambiente es un spec
inválido, no un ambiente desactualizado.

---

## 0. Inventario de tools MCP `analytics_*` (62 por el gateway)

Cargalas con `ToolSearch({query: "analytics_", max_results: 62})` al empezar.
Antes de escribir nada, `dynamo_session_status({})` te dice quién sos, contra qué
ambiente corrés y qué permisos tenés en los 4 dominios (ops/analytics/forms/auth).

**Conteo real, medido:** el repo define **65 tools** (10 readonly + 16 write +
7 authoring + 4 motor + 8 acceso-lectura + 12 acceso-escritura + 3 publicación +
3 consola tx + 2 pbix) y el gateway sirve **62**: excluye las 2
`analytics_pbix_*` (stdio-only, ADR-0057) y `analytics_session_status` (reporta
el archivo de sesión LOCAL del proceso stdio, que en el gateway no existe — su
reemplazo es `dynamo_session_status`). El `CLAUDE.md` del repo todavía dice
"59 tools, 56 por el gateway": quedó desactualizado. **Contá la superficie real
de tu sesión, no la de un doc.**

| Categoría | Tools | Notas |
|---|---|---|
| Dashboard (ciclo de vida) | `analytics_create_dashboard`, `analytics_create_additional_dashboard`, `analytics_list_dashboards`, `analytics_set_dashboard_name`, `analytics_move_dashboard`, `analytics_delete_dashboard` | `create_dashboard` es find-or-create del dashboard **DEFAULT** del form; `create_additional_dashboard` SIEMPRE inserta uno nuevo (ADR-0164). `delete_dashboard` es **soft-delete**. |
| Descubrimiento del form | `analytics_list_analytics_forms`, `analytics_get_form_components`, `analytics_get_shared_resource_columns`, `analytics_get_form_metrics`, `analytics_get_field_config` | `list_analytics_forms` da los forms con `has_analytics=true` del proyecto y si ya tienen dashboard. |
| Spec (autoría) | `analytics_get_spec_format`, `analytics_generate_spec_draft`, `analytics_check_spec`, `analytics_get_dashboard_spec`, `analytics_set_dashboard_spec`, `analytics_edit_component`, `analytics_delete_dashboard_spec`, `analytics_preview_layout` | `check_spec` es **ajv + lint de estilo, client-side** (§7.9): no valida invariantes server-side ni que los `field_key` existan. `analytics_preview_layout` (≥ 0.40.0, solo lectura) muestra el orden y el ancho mobile de cada componente (§7.11); los conteos de arriba son previos a esta tool. |
| Datasets y relaciones | `analytics_attach_dataset`, `analytics_detach_dataset`, `analytics_list_datasets`, `analytics_get_dataset_components`, `analytics_set_dashboard_relation`, `analytics_drop_dashboard_relation`, `analytics_list_dashboard_relations` | El alias (`dataset_key`) es lo único que viaja al spec — el `form_id` real **nunca**. |
| Motor de datos | `analytics_preview_widget_query`, `analytics_run_widget_query`, `analytics_get_widget_drill_rows` | Cierran el lazo escribir → validar → **ejecutar**: verificás las cifras sin abrir el browser. |
| Presencia | `analytics_set_presence_config`, `analytics_get_dashboard_presence_config`, `analytics_get_dashboard_presence_detail` | Única fuente `live` (sin drift) del producto. |
| Branding | `analytics_get_dashboard_branding` | **Solo lectura.** El whitelabel es de la organización (ADR-0044); lo único editable por tablero es `spec.theme`. |
| Acceso — lectura (8) | `analytics_list_dashboard_principals`, `analytics_list_dashboard_access_groups`, `analytics_list_dashboard_access_group_members`, `analytics_list_dashboard_grantable_roles`, `analytics_list_dashboard_inherited_readers`, `analytics_list_project_dashboards_grants`, `analytics_list_project_member_candidates`, `analytics_list_project_dashboards_grantable_principals` | Las 8 devuelven identidades de terceros, pero **no comparten un solo gate** (`mcp/src/tools/access-read.ts`): `analytics_list_dashboard_access_groups`, `analytics_list_dashboard_access_group_members`, `analytics_list_project_dashboards_grants`, `analytics_list_project_member_candidates` y `analytics_list_project_dashboards_grantable_principals` exigen `analytics.can_admin_project_access` (gate de proyecto); `analytics_list_dashboard_grantable_roles`, `analytics_list_dashboard_inherited_readers` y `analytics_list_dashboard_principals` exigen rol **admin del dashboard**. Un dashboard-admin que no es project/global-admin recibe `forbidden` en las 5 primeras. |
| Acceso — escritura (15 tools) | `analytics_grant_dashboard_access`, `analytics_revoke_dashboard_access`, `analytics_invite_dashboard_by_email`, `analytics_grant_dashboard_group_access`, `analytics_revoke_dashboard_group_access`, `analytics_grant_dashboard_role_access`, `analytics_revoke_dashboard_role_access`, `analytics_grant_project_dashboards_access`, `analytics_revoke_project_dashboards_access`, `analytics_create_dashboard_access_group`, `analytics_update_dashboard_access_group`, `analytics_delete_dashboard_access_group`, `analytics_add_dashboard_access_group_member`, `analytics_remove_dashboard_access_group_member`, `analytics_set_dashboard_inherit_form_roles` | Ninguna puede otorgar `admin` salvo `grant_dashboard_access` (persona × dashboard). **Ojo con el reparto por módulo:** 12 viven en `mcp/src/tools/access-write.ts`, pero `grant_dashboard_access`, `revoke_dashboard_access` e `invite_dashboard_by_email` viven en `write.ts` y cuentan en las 16 write del desglose de arriba. |
| Publicación (solo lectura) | `analytics_get_dashboard_publish_state`, `analytics_list_dashboard_affected_links`, `analytics_get_dashboard_link_audit` | Publicar/rotar/revocar **no tienen tool a propósito** — ver gaps. |
| Consola de transacciones | `analytics_list_tx_scope`, `analytics_get_org_tx_summary`, `analytics_get_project_tx_summary` | Capa 1 del producto (ADR-0023): volumen, no tableros. |
| Legacy | `analytics_set_field_config` | **[DEPRECADO]** — falla con `legacy_field_config_retired` si el dashboard ya tiene spec. |

**Gaps conocidos de superficie MCP** (no inventar workarounds — avisar al
usuario y, si hace falta, que lo resuelva un humano desde la UI):

- **Publicar / rotar / revocar un link público** (`publish_dashboard_link`,
  `rotate_dashboard_link`, `revoke_dashboard_link`) — `exempt` a propósito en
  `mcp/src/surface-catalog.ts`: exponer datos a internet **sin sesión** es
  control plane, acto humano con doble acknowledgment (`p_identity_ack`,
  `p_dataset_ack`), kill-switch cerrado por default (ADR-0148). Vos podés
  **leer** el estado (`analytics_get_dashboard_publish_state`) y auditarlo, nada
  más. No ofrezcas publicar; ofrecé dejarlo listo para que un humano publique.
- **Las 7 RPCs `get_public_*`** (el camino por token de link) no se exponen: el
  MCP actúa siempre como el usuario (ADR-0041), y esas son el único camino del
  producto que no pasa por RLS por usuario.
- **`min_cell` / configuración de protección del modo público** y
  `analytics.console_config` (`org_rollup_enabled`) — sin tool.
- **Reordenar libremente** un dashboard: solo `analytics_move_dashboard` un
  puesto arriba/abajo, orden plano sin carpetas.
- **Whitelabel de la organización** (logos, colores, símbolo) — solo lectura por
  acá; se administra en su dominio.
- **Los `analytics_pbix_*`** (extraer un PBIX y proponer un spec) existen pero
  son **stdio-only** (ADR-0057): por el gateway no están.
- **Deshacer un `analytics_delete_dashboard`** — no hay tool inversa a propósito.
- **`query.group_by` (matriz, ADR-0168), `count_field_key` y `resolve_label`**
  son **MCP-only** en v1: el drawer y el panel de propiedades de la UI no los
  ofrecen. Un tablero que los use solo se puede editar desde acá.

**⚠️ Las operaciones que destruyen algo, y qué tan reversibles son:**

| Tool | Qué hace | Reversible |
|---|---|---|
| `analytics_delete_dashboard` | **Soft-delete** (`is_active=false`). Desaparece de toda lectura al instante; la auditoría de quién borró sobrevive (`analytics.dashboard_model_audit`) | **No por MCP** |
| `analytics_delete_dashboard_spec` | "Restablecer diseño": borra el spec vigente, el tablero vuelve al render legacy. **No** borra `dashboard_spec_history` | Reescribiendo el spec (`base_version:0`) |
| `analytics_delete_dashboard_access_group` | **CASCADA**: se lleva toda la membresía y TODOS los grants del grupo, a los dos granos | No |
| `analytics_detach_dataset` | Quita un dataset secundario. **El `dataset_key` queda quemado**: no se puede reusar en un attach posterior de ese dashboard | No |
| `analytics_drop_dashboard_relation` | Retira una relación. **El `relation_key` queda quemado** igual | No |
| `analytics_set_dashboard_inherit_form_roles({value:false})` | Puede sacarle el acceso a gente, y **tumbar links públicos vivos** (recalcula el `dataset_fingerprint`) | Volviendo a `true`, pero los links caídos no resucitan |

Ninguna se llama "por las dudas" ni como limpieza. Antes de cualquiera de las
tres últimas, **leé primero**: `analytics_list_dashboard_principals`,
`analytics_list_dashboard_inherited_readers`,
`analytics_list_dashboard_affected_links`.

---

## 1. Filosofía

### 1.1 El catálogo es cerrado — y esa es la parte importante (ADR-0090, ADR-0151)

Daniel lo puso así: *"no es crear y crear widgets, es montar motores
parametrizables que me permitan reutilizar… muy powerbi-mindset pero mejor"*.

La consecuencia práctica para vos: **cuando el pedido es "quiero que se vea
como X", la respuesta casi nunca es un tipo nuevo — es una `query` distinta o
una `style.variant` sobre un motor existente.** La regla de admisión, medida y
con test de guardia (`app/src/spec/__tests__/duplicity.test.ts`): dos tipos que
producen la MISMA `query` y que el gate SQL no discrimina **son el mismo
componente con dos nombres**. La diferencia es la cara, y la cara es `style`.

Corolario: no te vas a topar con un tipo que falte. Te vas a topar con que no
supiste qué `query` pedirle al motor. Por eso §3.2 (las 11 fuentes) importa más
que §3.1 (los 12 tipos).

### 1.2 Marco de discovery — preguntas antes de diseñar cualquier tablero

Si el pedido no las responde ya, preguntá **antes** de llamar la primera tool:

1. **¿Cuál es el `project_id`?** Casi toda tool de proyecto lo exige y nada en
   la superficie `analytics_*` lo resuelve por vos. Si no te lo dieron,
   `analytics_list_tx_scope({})` te da el scope visible (organización + proyecto
   + volumen) — pero **no elijas un proyecto a ciegas**: escribir en el
   workspace del cliente equivocado no se deshace con una tool.
2. **¿Cuál es el form PRIMARIO del tablero?** Un dashboard nace SIEMPRE atado a
   un form (`dashboards.form_id`). `analytics_list_analytics_forms({project_id})`
   lista los candidatos (`has_analytics=true`) y dice cuáles ya tienen tablero.
3. **¿El form tiene `has_analytics=true`?** Si no, no hay dashboard posible: se
   activa **desde Forms** (`forms_set_form_analytics`), no desde acá (ADR-0019).
4. **¿La pregunta de negocio es de UN form o cruza varios?** Si cruza, definí ya
   cuáles son los secundarios y **por qué campo se relacionan** — eso es §4.2
   (datasets) + §4.3 (relaciones), y condiciona el `spec_version` y hasta el
   modelo de acceso (`inherit_form_roles` es incompatible con multi-dataset).
5. **¿Qué cifras exactas tiene que mostrar, y contra qué se validan?** Una cifra
   sin fuente de verdad contra la que compararla no es un criterio de
   aceptación. El motor te deja verificarla (§4.5) — usalo.
6. **¿Es un tablero de conteo/distribución, de serie temporal, de proyección
   fila a fila, o de presencia en vivo?** Cada uno es una FUENTE distinta y
   tiene topes distintos (§3.2).
7. **¿Quién tiene que verlo, y quién NO?** El modelo de acceso tiene 6 caminos
   distintos (§4.7) y "el que administra el proyecto" no es el mismo conjunto
   que "el que ve el tablero".
8. **¿Va a ser público (link sin sesión)?** Entonces hay decisiones de identidad
   que un agente no toma: cambia el diseño del spec (las superficies de
   identidad), y publicar es acto humano (§4.8).
9. **¿Cuánta frescura necesita?** El producto **no es tiempo real por diseño**
   (ADR-0150: refresco periódico, la UI declara su frescura): cron 5 min + caché
   5 min ⇒ hasta ~10 min de staleness. Si el pedido dice "en vivo", la única
   fuente realmente fresca es `presence` (ADR-0040).

**No adivines el form primario, el `dataset_key`, ni a quién le llega el
acceso.** Un dataset mal adjuntado quema el alias para siempre (§0) y un grant
de grano proyecto alcanza dashboards que todavía no existen.

### 1.3 Las 4 formas de que exista un tablero — cuándo usar cada una

| Forma | Cómo | Cuándo |
|---|---|---|
| **Sin spec (render legacy)** | `analytics_create_dashboard` y nada más | El tablero auto-derivado de las métricas del form. Es el piso, no un entregable. Cualquier pedido real termina con spec. |
| **Draft generado** | `analytics_generate_spec_draft` → revisar → `analytics_set_dashboard_spec` | Punto de partida honesto: arma header + bloque de presencia (si está configurada) + un componente por `field_key` visible, 3 por fila. **No escribe nada** por sí solo. Un tablero nuevo sin presence sale en diseño v2; con presence, en v1 (§7.1). |
| **Spec autoral** | `analytics_get_spec_format` → diseñar → `analytics_check_spec` → `analytics_preview_widget_query` → `analytics_set_dashboard_spec` | El camino normal para un tablero de verdad. Es el 90% de esta skill. |
| **Réplica de un PBIX** | `analytics_pbix_*` (**stdio-only**, ADR-0057) | Migrar un informe Power BI existente. Por el gateway no está disponible: si el pedido es ese, avisá que necesita una sesión stdio del MCP. |

---

## 2. Checklist accionable — las reglas del builder de analytics (R1–R16)

Cada regla dice si es algo que **vos decidís** al armar el tablero, o un
**hecho de la plataforma** que conviene conocer. La fuente de cada una está
citada: son reglas medidas, no preferencias.

### R1 — El `spec_version` del documento y el `base_version` de la fila son DOS cosas distintas — [accionable]

- **`spec.spec_version`** es un **string** (`"1.0" | "1.1" | "1.2" | "1.3" |
  "2.0"`): la versión del FORMATO, o sea qué features del spec podés usar.
- **`base_version`** (parámetro de `analytics_set_dashboard_spec` /
  `analytics_edit_component`) es un **entero**: el locking optimista de la fila
  `analytics.dashboard_specs`. `0` = "todavía no hay spec, creá el primero".

Confundirlas es el error más caro del principiante: mandar `base_version: "1.2"`
o poner `spec_version: 3` no falla con un mensaje piadoso. Leé siempre con
`analytics_get_dashboard_spec` antes de escribir: te devuelve el `spec` y su
`spec_version` **entero** (el de la fila), más `updated_at`/`updated_by`/
`updated_via`. Si otro escribió en el medio, el write falla con
`spec_version_conflict base=… current=… via=… at=…` — re-leé y reintentá con la
versión nueva, nunca fuerces.

### R2 — Cada feature del spec exige una versión de formato, y el gate real está en la DB — [accionable]

Qué agrega cada versión (fuente: el `description` del propio JSON-Schema):

| Versión | Suma |
|---|---|
| `1.0` | Catálogo original: `metric`, `presence`, `presence_detail`, `branding`, `none` |
| `1.1` | `timeseries`, `measure`, `query.filters` estáticos, `time_range`, `filter_bar`, `drill`, `interactions` |
| `1.2` | Modelo de datos: `query.dataset` (alias), `source:"calc"` con `operands`/`expr`, `agg:"avg"` en operandos de calc, `source:"rows"` + tipo `data-table`, timeseries multi-serie + tipo `column-chart`, `group_by` (matriz) |
| `1.3` | Hereda 1.2 y suma tipo `map` con `source:"geo"`, y `source:"attachment"` para `image` ligada. **El `description` del root solo nombra esas dos capacidades, pero los `allOf` del mismo archivo gatean en `"1.3"` bastante más**, todo del `filter_bar`: `slicers[].hidden` e `invert` (mig. 310), `compose` y `control:"year_dropdown"` (335), `control:"date_hierarchy"` (385), `relation_filter` (473) y `native_dataset` (488). No se inventó un `"1.4"` a propósito. Si vas a usar una de esas claves, confirmala con `analytics_get_spec_format` antes de escribirla |
| `2.0` | Hereda 1.3. **Su ÚNICA diferencia de forma es que la colección se llama `components` en vez de `widgets`** (ADR-0089) |

**El ajv del schema NO atrapa todas las incompatibilidades de versión.** Un spec
`"1.0"` que usa una feature 1.1 lo rechaza `analytics.validate_dashboard_spec`
(server-side), no el schema. Por eso `analytics_check_spec` en verde **no
garantiza** que el write pase — lo dice la propia tool. El único chequeo real es
escribir (o previsualizar la query con `analytics_preview_widget_query`, que sí
verifica `spec_version` contra el `source`).

### R3 — `analytics_edit_component` reescribe el documento como `"2.0"` con `components` — [accionable, efecto lateral no obvio]

`analytics_edit_component` no es una RPC de patch: es
**get → mutar en memoria → re-validar (ajv) → `set_dashboard_spec`**. Y al
escribir canoniza: borra la clave legacy `widgets`, emite `components` y **fija
`spec_version: "2.0"`** (la coherencia clave↔versión que exige
`validate_dashboard_spec` obliga a mover las dos juntas).

Consecuencias: (a) si el tablero estaba en `"1.1"`, después de un `edit_component`
queda en `"2.0"` — no es un bug, `2.0` hereda todas las capacidades; (b) la
ventana de carrera entre su `get` y su `set` es más ancha que la de un patch
server-side, pero **nunca corrompe**: si alguien escribió en el medio, falla con
`spec_version_conflict`; (c) `op:"add"`/`"update"` exigen el objeto `component`
COMPLETO (no un parcial) y su `component.id` tiene que coincidir con
`component_id`; `op:"move"` exige `layout`; `op:"remove"` no exige ninguno.

### R4 — Un componente se verifica EJECUTÁNDOLO, no leyéndolo — [accionable]

"El tablero quedó bien" no es una opinión: es `analytics_run_widget_query`
devolviendo las cifras que el negocio espera. El lazo correcto es:

```
analytics_preview_widget_query   →  probás UN `query` suelto, sin persistir nada
        ↓ (cuando las cifras salen)
analytics_set_dashboard_spec / analytics_edit_component   →  lo persistís
        ↓
analytics_run_widget_query       →  confirmás contra el spec VIGENTE
        ↓ (si el número sorprende)
analytics_get_widget_drill_rows  →  "¿de dónde sale este número?" — filas crudas
```

`preview` recibe el objeto `query` de UN componente (la clave `query`, **no** el
spec entero) y exige rol **admin** en el dashboard — gate más duro que `run`
(que solo exige poder VER), porque un query arbitrario elige qué columnas se
proyectan. Entregar un tablero sin haber corrido una sola query es entregar
un documento, no un tablero.

### R5 — El envelope del motor dice la verdad sobre la frescura; leelo — [accionable]

Todo `run`/`preview` devuelve el mismo sobre:
`{data, as_of, ingested_through, from_cache, filters_applied, params_hash}` (y
`{page, has_more}` solo con `source:"rows"`). `from_cache:true` **es normal, no
un error**. `as_of` dice cuándo se calculó; `ingested_through`, hasta qué momento
habían entrado datos. Si el usuario dice "el número está viejo", la respuesta
sale de esos dos campos, no de suponer.

`data` cambia de forma según la fuente: `Record<string,number>` para
`distribution`; `{value}` para agregados escalares; `{sum,count,value}` para
`metric_type:"avg"` (el trío, migración 160); `{series,bucket,truncated}` para
timeseries mono-serie y `series_set` para multi-serie; `{value,numerator,
denominator,divide_by_zero}` para `measure`; filas para `rows`. **Un lector que
espera `{value}` de un `avg` lee `undefined`.**

### R6 — El alias de dataset es opaco y el `form_id` NUNCA viaja al spec — [accionable]

Un dataset secundario se adjunta con `analytics_attach_dataset({dashboard_id,
form_id, dataset_key, label?})` y **lo único que después aparece en el spec es
`dataset_key`** (`query.dataset` / `operands.<x>.dataset`), resuelto server-side
contra `analytics.dashboard_datasets`. Reglas duras:

- `dataset_key` matchea `^[a-z][a-z0-9_]{0,23}$` y **`"primary"` está reservado**
  (`reserved_dataset_key`). En el spec, la **ausencia** de la clave `dataset` ES
  el primario — nunca escribas `dataset: "primary"`.
- Elegí un alias **corto y sin sentido operativo** (`planeacion`, no el nombre
  completo del form): es un identificador, no una etiqueta. Para la etiqueta
  está `label`.
- Tope: **4 datasets en TOTAL por dashboard, primario incluido** —
  `dataset_limit_exceeded` (22023). La RPC cuenta filas de
  `analytics.dashboard_datasets` sin distinguir `is_primary`, y el primario ES
  una fila (por eso `analytics_list_datasets` lo devuelve con
  `is_primary:true`): un dashboard con primario admite **3 secundarios**. (La
  descripción de la tool dice "4 adicionales"; la autoridad es el `IF v_count >= 4`
  de `public.attach_dashboard_dataset`.) El form secundario tiene que ser del
  MISMO proyecto, tener `has_analytics=true`, y vos tener rol sobre ESE form. El
  form del dataset primario no se puede reusar como secundario.
- **Un `dataset_key` detacheado queda quemado** para siempre en ese dashboard:
  un attach posterior con ese alias falla con `dataset_key_retired` (22023),
  porque la RPC consulta `analytics.dashboard_model_audit` por el `detach`
  previo. Elegí bien la primera vez.
- **Orden obligatorio al pasar a multi-dataset:** adjuntar el 2º dataset con
  `inherit_form_roles` todavía en `true` falla con
  `multi_dataset_requires_curated_access` (42501) y **la RPC NO flipea el flag
  por su cuenta**. La secuencia es: otorgar acceso explícito a quien deba seguir
  viendo → `analytics_set_dashboard_inherit_form_roles({value:false})` →
  recién ahí `analytics_attach_dataset`.
- Un componente con `dataset` **no escucha el `filter_bar` ni emite cross-filter**
  (regla D-12 del modelo de datos) — si el pedido es "que el filtro global lo
  afecte", ese componente tiene que colgar del primario.

Para saber qué `field_key` podés referenciar de un dataset secundario:
`analytics_get_dataset_components({dashboard_id, dataset_key})` — la contraparte
de `analytics_get_form_components`, que solo mira el primario.

### R7 — Una relación se declara con cardinalidad y se verifica contra los datos VIVOS — [accionable]

`analytics_set_dashboard_relation({dashboard_id, relation_key, left_dataset,
left_field_key, right_dataset, right_field_key, cardinality})` declara el join
entre DOS datasets del mismo dashboard. A diferencia de `dataset_key`, acá
**`"primary"` SÍ se acepta** (es el nombre de un dataset, no del namespace del
spec) — son namespaces distintos, no lo confundas.

`cardinality` (`one_to_many | many_to_one | one_to_one`) es **obligatoria y se
verifica contra los datos reales** (`analytics.assert_relation_cardinality`):

- `multivalued_field_not_allowed` — un campo multivaluado en cualquier lado.
- `join_budget_exceeded` — más de 50.000 llaves distintas por lado.
- `cardinality_violated` — declaraste `one_to_one` y el lado "uno" repite.

Tope: **3 relaciones por dashboard**. Una `relation_key` retirada con
`analytics_drop_dashboard_relation` **no se puede reusar**.

**El estado `degraded` es de una sola dirección.** El recompute diario solo
degrada (marca `status:"degraded"` con `degraded_reason`), **nunca sana**. Los
componentes que usan esa relación sirven el literal `"relation_degraded"` en esa
columna hasta que un admin **vuelva a declararla** — el upsert de la misma
`relation_key` es la única forma de confirmar que la cardinalidad se volvió a
cumplir. Si un tablero "muestra relation_degraded", el fix es
`analytics_set_dashboard_relation` otra vez, no tocar el spec.

### R8 — Toda escritura del modelo de datos puede TUMBAR links públicos vivos — [accionable]

`attach_dataset`, `detach_dataset`, `set_dashboard_relation` y
`set_dashboard_inherit_form_roles` devuelven `model_version` y
`affected_public_links`, y recalculan el `dataset_fingerprint` del dashboard. Un
link publicado con un fingerprint viejo **queda caído**
(`fingerprint_matches:false` en `analytics_list_dashboard_affected_links`).

**Regla:** antes de tocar el modelo de un dashboard que podría estar publicado,
corré `analytics_list_dashboard_affected_links` y decí en el reporte cuántos
links vas a tumbar. Rotarlos es acto humano (§4.8). Después de tocarlo, la misma
tool contesta la otra pregunta: "¿por qué este link devuelve error?".

### R9 — El `type` del componente y el `source` de su query son ejes distintos, salvo 3 bicondicionales — [accionable]

Casi todos los tipos aceptan varias fuentes (un `kpi` puede ser `metric`,
`presence` o `calc`). Las excepciones, enforced en
`analytics.validate_dashboard_spec`, son **bicondicionales**:

| Tipo | Exige | Y esa fuente exige ese tipo |
|---|---|---|
| `data-table` | `query.source:"rows"` + `spec_version ≥ 1.2` | sí |
| `map` | `query.source:"geo"` + `spec_version ≥ 1.3` | sí |
| `column-chart` | `query.source:"timeseries"` + `spec_version ≥ 1.2` | (dirección tipo→fuente) |

Y `line-chart`/`area-chart`/`measure-card` exigen `spec_version ≥ 1.1`. Elegir
el tipo antes de elegir la fuente es la forma más común de escribir un spec que
no pasa el gate.

### R10 — Los 6 tipos legacy se ACEPTAN pero no se CREAN — [informativo]

`ACCEPTED_COMPONENT_TYPES` tiene 18 entradas = **12 creables** +
**6 legacy** (`count`, `kpi-presence`, `cards-by-type`, `bar-by-place`,
`distribution-pie`, `numeric-stats`). Los legacy siguen renderizando (spec viejo,
fila restaurada de `dashboard_spec_history`) y siguen pasando el ajv — pero
**vos nunca emitís uno**. Sus reemplazos:

| Legacy | Emití en su lugar |
|---|---|
| `count` | `kpi` |
| `kpi-presence` | `kpi` + `query.source:"presence"` |
| `cards-by-type` | `distribution-bar` + `query:{source:"presence", field:"by_type"}` + `style.variant:"cards"` |
| `bar-by-place` | `distribution-bar` + `query:{source:"presence", field:"by_place"}` |
| `distribution-pie` | `distribution-bar` + `style.variant:"pie"` |
| `numeric-stats` | `kpi` + `style.variant:"stats"` + `metric_type:"avg"` |

⚠️ **`numeric-stats` sin `metric_type:"avg"` no es "estadísticas numéricas":** el
trío `{sum,count,value}` solo existe en la rama `avg` del motor. Con el default
del tipo (`count`) pinta un número simple — otra cosa.

### R11 — Todo lo que el usuario "toca" en runtime tiene que estar declarado en el spec — [accionable]

La allowlist de campos filtrables en runtime **se deriva del spec guardado**
(slicers de `filter_bar` + `field_key` de componentes `metric`/`distribution`
que emiten), nunca del payload del cliente. Si el pedido dice "que se pueda
filtrar por sede", no alcanza con que el campo exista en el form: hay que
declararlo como slicer en `filter_bar` o tener un componente que lo emita. Si no,
el filtro se rechaza con `invalid_runtime_filters`.

Los visuales que emiten (barras, torta, matriz, celdas de tabla y de ledger) se combinan en capas: quién emite, topes y la columna oculta del ledger están en §7.12.

Lo mismo con el drill: `spec.drill.columns` (1..12) declara qué columnas ve el
usuario al hacer click-through; sin `drill` configurado,
`analytics_get_widget_drill_rows` devuelve **vacío sin error** — un fallo
silencioso que parece "no hay datos".

### R12 — Los topes del motor son duros y están para que no los descubras en producción — [accionable]

Todos medidos, todos server-side:

| Límite | Valor |
|---|---|
| Componentes por spec | 1..60 |
| Grid | `cols` y `row_height` son **literales fijos en 24** (`z.literal(24)`): cualquier otro valor es spec inválido. `margin` es una tupla de dos enteros ≥ 0 — **sí es configurable**; `[20,20]` es la convención del producto, no un tope |
| Layout de un componente | `w` 1..24, `h` 1..60 |
| Filtros estáticos por query | ≤ 8 · `in` ≤ 20 valores · valor ≤ 256 chars |
| Filtros runtime | ≤ 8, máx 1 por `field`, payload ≤ 8 KB, `between` ≤ 366 días |
| `time_range.last_days` | 1..3660 |
| Buckets de una serie | 4000 (era 400 hasta la migración 385); `truncated:true` si se pasa |
| Series de un timeseries multi-serie | 1..4 |
| Operandos de un `calc` | 1..16, profundidad de `expr` ≤ 4, nodos ≤ 32, pares (dataset, field_key) ≤ 8 |
| Slicers del `filter_bar` | 1..6 |
| `drill.columns` / `drill.page_size` | ≤ 12 / ≤ 500 |
| `rows.columns` / `rows.limit` | 1..12 / cap 2000 por página, páginas 0..99 |
| Presupuesto de filas por sub-query | 200.000 (`row_budget_exceeded`) |
| Variantes runtime distintas de un componente por hora | 40 (`widget_query_budget_exceeded`) |
| `analytics_get_widget_drill_rows.limit` | **obligatorio**, 1..500 |
| `analytics_get_dashboard_link_audit.limit` | 1..1000 (default 200) |

**Regla de contexto:** `limit` de drill no tiene default a propósito. Elegí el
número más chico que conteste tu pregunta (20–50 para inspeccionar; 500 solo
para exportar). Devolverle miles de filas crudas a un agente no responde nada:
cuesta contexto y tapa la respuesta.

### R13 — El default del acceso es DENY, y "tener la app" no es "ver el tablero" — [accionable]

Tres capas aditivas, todas server-side, ninguna sustituto de otra:

1. **Entitlement de proyecto** — `can_use_app_in_project('analytics', project)`
   (ADR-0035). Sin esto no hay nada. Se administra en **auth**, no acá.
2. **Rol sobre el dashboard** — `viewer | contributor(=analyst/editor) | admin`,
   resuelto por `analytics.dashboard_role(dash, auth.uid())`.
3. **RLS por usuario** en `analytics.*` (deny-all, ADR-0039).

**No existe el default implícito "quien tiene la app ve todos los dashboards del
proyecto"** — eso sería una allowlist con el default invertido, exactamente la
clase de defecto que esta organización ya cometió. Un grant de proyecto es una
**fila explícita**, con nivel, `granted_by`, `granted_at`, revocable y auditable
(ADR-0149).

### R14 — Ninguna tool otorga `admin` salvo la de persona × dashboard — [accionable]

`grant_project_dashboards_access`, `grant_dashboard_group_access` y
`grant_dashboard_role_access` toman `level ∈ {viewer, contributor}` y **rechazan
`admin`** con un error propio (`project_grant_admin_not_allowed`,
`group_grant_admin_not_allowed`, `role_grant_admin_not_allowed`). El único
camino a `admin` es `analytics_grant_dashboard_access({dashboard_id, user_id,
role:"admin"})` — persona concreta, dashboard concreto.

La razón es medida: un trigger vivo de Forms
(`public.insert_user_roles_for_proyect_admin`) auto-inscribe a todos los
project-admins en cada rol nuevo, así que un grant por rol que llegara a `admin`
repartiría poder sin que Analytics se entere. Y publicar exige grant directo.

### R15 — Revocar UN camino no saca el acceso: hay seis — [accionable]

`analytics_list_dashboard_principals` es la única tool que te dice **por qué
camino** entra cada persona (`origin`): `"user"` (grant directo),
`"role:<nombre>"`, `"group:<nombre>"`, `"project:user"` /
`"project:role:<n>"` / `"project:group:<n>"` (grano proyecto),
`"project_admin"` y `"form_roles"` (herencia de Forms). Una persona aparece
**varias veces** si entra por varios caminos, con `effective_level` = el máximo.

**Regla:** toda revocación bien hecha empieza leyendo ese mapa y termina
releyéndolo. Sacar a alguien de un grupo, o revocar el rol, no prueba nada por sí
solo. Y si entra por `form_roles`, el switch es
`analytics_set_dashboard_inherit_form_roles` — no la revocación del rol.

### R16 — Los grupos de analytics NO son roles de Forms, y Analytics nunca escribe en `public.roles` — [informativo, ADR-0149]

Dos ejes que conviven en un solo selector, cada uno dueño de lo suyo:

- **Roles de Forms** (`source:"forms"`) — se **LEEN** en el momento de la
  pregunta, no se copian: sin job, sin tabla espejo, sin drift. Se crean en
  Forms, aparecen acá en la consulta siguiente.
- **Grupos propios de analytics** (`source:"analytics"`,
  `analytics.access_groups`) — se crean con
  `analytics_create_dashboard_access_group`. **Crear el grupo no le da acceso a
  nada**: hay que sumar miembros y después otorgarle acceso.

Ninguna tool de acá da de alta usuarios ni los mete al proyecto: eso es
auth-dynamo (`public.project_users`). Un usuario que no pertenece al proyecto
recibe `user_not_in_project` — sacá los `user_id` de
`analytics_list_project_member_candidates` y, si falta la persona, mandala a las
tools `auth_*`.

---

## 3. Catálogo — 12 motores y 11 fuentes

### 3.1 Los 12 tipos creables (`COMPONENT_TYPES`)

Todo componente comparte: `id` (string único, convención `"w-" + 6-8 alfanum`),
`type`, `layout {x,y,w,h}`, `query`, `freshness`; opcionales `title` (null = el
default es_CO del tipo), `style` (objeto libre a nivel de schema — el shape fino
lo cura el panel de propiedades), `interactions`.

| Tipo | Qué dibuja | Tamaño default (drawer) |
|---|---|---|
| `header` | Logo de la organización + nombre del dashboard + filtros | 24 × 4 |
| `kpi` | UN número (conteo/suma/promedio…). `style.variant:"stats"` = trío sum/count/avg | 6 × 5 |
| `distribution-bar` | Distribución de valores de un campo. `style.variant`: `bar` (default), `cards`, `pie`, `treemap`, `matrix` | 8 × 7 |
| `line-chart` / `area-chart` | Serie temporal (línea / área) | 12 × 9 |
| `column-chart` | Serie temporal en columnas agrupadas (soporta multi-serie) | 12 × 9 |
| `measure-card` | Razón o porcentaje del total, a partir de dos agregaciones | 7 × 6 |
| `data-table` | Filas del formulario con las columnas que elijas (`source:"rows"`) | 24 × 9 |
| `detail-table` | Últimos movimientos de presencia | 17 × 9 |
| `map` | Puntos georreferenciados agrupados por coordenada, **sin mapa de fondo** (cero red saliente) | 7 × 8 |
| `text` | Bloque de texto libre | 8 × 4 |
| `image` | Imagen desde URL https, o adjunto ligado (`source:"attachment"`) | 8 × 6 |

**Presets del drawer que NO son tipos** (ADR-0151): `distribution-pie` y
`treemap` (= `distribution-bar` + `variant`), `numeric-stats` (= `kpi` +
`variant:"stats"` + `agg:"avg"`). `matrix` no tiene preset porque exige
`query.group_by`, que es MCP-only (§0) — un preset en el drawer crearía un
control visible que no hace nada.

### 3.2 Las 11 fuentes (`query.source`) — el eje que de verdad importa

| `source` | Devuelve | Versión | Claves |
|---|---|---|---|
| `branding` | Identidad visual de la org | 1.0 | solo `source` |
| `none` | Nada (componentes decorativos: `text`, `image` estática) | 1.0 | solo `source` |
| `presence` | Presencia neta, **siempre fresca** | 1.0 | `field: total_in \| by_type \| by_place` |
| `presence_detail` | Últimos movimientos | 1.0 | `limit` |
| `metric` | Agregado sobre un campo | 1.0/1.1 | `field_key`, `metric_type`, + `filters`, `time_range`, `dataset`, `count_field_key`, `resolve_label`, `group_by` |
| `timeseries` | Serie(s) temporal(es) | 1.1 / 1.2 multi | `field_key`+`agg` (mono) **o** `series[]` (1..4), `bucket`, `time_range` obligatorio, `timezone`, `filters`, `dataset` |
| `measure` | Ratio / porcentaje del total | 1.1 | `measure_type`, `numerator`, `denominator`, `format`, `time_range`, `dataset` |
| `calc` | Medida calculada sobre 1..16 operandos | 1.2 | `operands`, `expr` (AST), `display`, `format`, `time_range` |
| `rows` | **Proyección fila a fila** (no agrega) | 1.2 | `columns` (1..12), `order_by`, `order`, `limit`, `distinct`, `item_grain`, `resolve_columns`, `extract_columns`, `related_columns`, `attachment_presence` |
| `geo` | Puntos agregados por coordenada truncada | 1.3 | `field_key` (derivado `.lat`/`.lng`), `precision`, `tooltip`, `max_points` |
| `attachment` | **Un grant de un solo uso** de un adjunto (nunca una URL) | 1.3 | `field_key` (id BASE, nunca `.files.N`), `pick: latest\|first\|exact`, `file_index` |

**Dos precisiones de `rows` y `metric` que el schema enforcea y es fácil errar:**

- **`rows.order_by` NO nombra una columna del formulario.** Es un vocabulario
  CERRADO de dos claves de sistema: `"$created_at"` (default) y `"$source_key"`.
  El sentido va aparte, en `order ∈ asc|desc`. No hay forma de ordenar una
  `data-table` por un `field_key`.
- **`metric.group_by` (la matriz, ADR-0168) tiene 4 restricciones**, todas en el
  `superRefine` del zod y espejadas server-side: exige `metric_type` ∈
  `distribution | sum_by_category`; tiene que ser **distinto** de `field_key`; y
  es **mutuamente excluyente** con `count_field_key`, con `resolve_label` y con
  `dataset` (o sea: **no hay matriz cross-dataset en v1**). Al revés,
  `metric_type:"sum_by_category"` **exige** `group_by` — sin él nada lo
  distinguiría de `sum`.

`metric_type` ∈ `distribution | avg | count | sum | median | min | max |
sum_by_category`. `agg` de timeseries ∈ `count | sum | avg | min | max | median`;
`agg` de un operando de `calc` ∈ `count | sum | avg` (el `avg` acá es el que
exige 1.2). `bucket` ∈ `day | week | month | year`.

**`freshness`** (obligatorio en todo componente) tiene exactamente 3 formas:
`{mode:"live"}` · `{mode:"cached", ttl_seconds: 30..86400}` ·
`{mode:"precomputed"}`. Lo normal es `cached` con 300; `live` es para presencia;
`precomputed` es el tier de los componentes que reventarían el presupuesto de
filas (hoy diferido).

### 3.3 Ejemplos mínimos (verificados contra el schema canónico)

Un KPI de conteo, spec completo más chico posible:

> ⚠️ El JSON-Schema (ajv, `analytics_check_spec`) NO valida la coherencia
> `spec_version`↔`components`: la enforcea la función SQL de escritura, que es
> la autoridad. `"spec_version": "1.0"` con la clave `components` pasa `check_spec`
> en verde y falla en `analytics_set_dashboard_spec` con `invalid_spec`.

```json
{
  "spec_version": "2.0",
  "grid": { "cols": 24, "row_height": 24, "margin": [20, 20] },
  "components": [
    {
      "id": "w-kpi01",
      "type": "kpi",
      "layout": { "x": 0, "y": 0, "w": 6, "h": 4 },
      "title": "Respuestas",
      "query": { "source": "metric", "field_key": "comp-example", "metric_type": "count" },
      "style": {},
      "freshness": { "mode": "precomputed" }
    }
  ]
}
```

Serie temporal + medida ratio + filtros estáticos (1.1):

```json
{
  "id": "w-serie1",
  "type": "line-chart",
  "layout": { "x": 12, "y": 4, "w": 12, "h": 9 },
  "title": "Ingresos por día",
  "query": {
    "source": "timeseries",
    "field_key": "comp-tipo",
    "agg": "count",
    "bucket": "day",
    "time_range": { "last_days": 90 },
    "timezone": "America/Bogota"
  },
  "style": {},
  "freshness": { "mode": "cached", "ttl_seconds": 300 }
}
```

```json
{
  "id": "w-measure1",
  "type": "measure-card",
  "layout": { "x": 0, "y": 13, "w": 8, "h": 6 },
  "title": "Tasa de ingreso",
  "query": {
    "source": "measure",
    "measure_type": "ratio",
    "numerator": {
      "field_key": "comp-tipo", "agg": "count",
      "filters": [{ "field": "comp-tipo", "op": "eq", "values": ["Ingreso"] }]
    },
    "denominator": { "field_key": "comp-tipo", "agg": "count" },
    "format": "percent"
  },
  "style": {},
  "freshness": { "mode": "cached", "ttl_seconds": 300 }
}
```

Medida calculada que cruza el form primario con un dataset secundario (1.2) —
nótese que `entregado` **no declara `dataset`**: la ausencia ES el primario:

```json
{
  "id": "w-faltante",
  "type": "measure-card",
  "layout": { "x": 0, "y": 4, "w": 8, "h": 5 },
  "title": "Faltante (planeado − entregado)",
  "query": {
    "source": "calc",
    "time_range": { "last_days": 30 },
    "operands": {
      "planeado":  { "dataset": "planeacion", "field_key": "campo_planeado", "agg": "sum" },
      "entregado": { "field_key": "campo_entregado", "agg": "sum",
                     "filters": [{ "field": "estado", "op": "eq", "values": ["Confirmada"] }] }
    },
    "expr": { "op": "sub", "args": [{ "ref": "planeado" }, { "ref": "entregado" }] },
    "format": { "kind": "number", "decimals": 0 }
  },
  "style": { "accent": "cyan" },
  "freshness": { "mode": "cached", "ttl_seconds": 300 }
}
```

> El `expr` es un **AST cerrado**, nunca un string parseado. Nodos: `{ref}`,
> `{const}`, `{op,args}` con aridad fija — unarias `neg|abs`, binarias
> `add|sub|mul|div`, variádicas acotadas `min|max` (2..4 args). Todo es
> numérico: sin booleanos, condicionales, strings ni agregados anidados. **Todo
> operando declarado DEBE usarse** (un operando muerto es una query pagada y
> oculta). `div` por 0 o NULL evalúa a NULL y el sobre marca `divide_by_zero` —
> nunca excepción, nunca Infinity/NaN.

**Barra de filtros y drill** viven en la raíz del spec, no en un componente:

```json
{
  "filter_bar": {
    "slicers": [
      { "id": "s-tipo", "field_key": "comp-tipo", "control": "multiselect",
        "label": "Tipo", "default": { "values": ["Ingreso"] } },
      { "id": "s-fecha", "field_key": "$response_date", "control": "date_range",
        "label": null, "default": { "last_days": 30 } }
    ]
  },
  "drill": { "columns": ["comp-tipo", "comp-sede"], "page_size": 50 }
}
```

Y por componente, `"interactions": { "emit": true, "listen": true }` (solo tiene
efecto con `source ∈ metric|timeseries|measure`; en el resto se acepta y se
ignora).

---

## 4. Integrabilidad — mecanismo por mecanismo

### 4.1 Forms → Analytics: cómo nace un dashboard

La frontera (ADR-0019) es simple y no negociable: **Forms es dueña de las
respuestas y provee `has_analytics` + el handoff; Analytics es dueña del
tablero.** Un dashboard no se puede crear si el form no tiene `has_analytics` —
y ese flag se enciende con `forms_set_form_analytics`, del otro dominio.

```
analytics_list_analytics_forms({ project_id })
→ [{ form_id, title, has_dashboard }]

analytics_create_dashboard({ form_id })            // find-or-create del DEFAULT
→ { dashboard_id }

analytics_create_additional_dashboard({ form_id }) // SIEMPRE uno nuevo (ADR-0164)
→ { dashboard_id }
```

`analytics_get_form_metrics({form_id})` resuelve `form_id → dashboard_id` sin
crear nada (`create_if_missing:false` es el default a propósito: un LLM
explorando no muta la DB). Devuelve `dashboard_id:null, metrics:[]` tanto si no
hay dashboard **como si no tenés permiso** — la RPC no distingue los dos casos.

Para saber con qué materia prima contás:
`analytics_get_form_components({dashboard_id})` da `field_key`, `label`,
`comp_type`, `is_shared_resource`, `shared_resource_id` y `options` por
componente — así no leés el `schema` del form a mano. Y
`analytics_get_shared_resource_columns({dashboard_id, shared_resource_id})` da
las columnas reales del maestro detrás de un campo de lookup.

### 4.2 Datasets secundarios (multi-form)

Ver R6 para las reglas duras. El flujo:

```
analytics_attach_dataset({ dashboard_id, form_id, dataset_key: "planeacion", label: "Planeación" })
→ { dataset_key, form_id, model_version, affected_public_links }

analytics_list_datasets({ dashboard_id })
→ [{ dataset_key, form_id, form_title, label, is_primary, has_analytics, attached_at }]

analytics_get_dataset_components({ dashboard_id, dataset_key: "planeacion" })
→ [{ field_key, label, comp_type, ... }]
```

`analytics_detach_dataset` falla con `dataset_in_use` si el spec vigente todavía
referencia el alias: primero sacalo del spec, después detacheá.

**Incompatibilidad que sorprende:** un dashboard con datasets secundarios **no
puede** tener `inherit_form_roles: true` — heredar "los roles del form" deja de
tener sentido cuando hay varios forms. Lo afirman DOS puertas, no una: el gate
`IF v_inherit AND (v_count + 1) > 1` dentro de `attach_dashboard_dataset` y el
`CONSTRAINT TRIGGER` `trg_dsd_no_inherit_with_multi` / `trg_dash_no_inherit_with_multi`
(que ve el estado final y ataja la carrera entre las dos tablas). Los dos tiran
`multi_dataset_requires_curated_access` (42501). **Apagar la herencia es tu
responsabilidad y va ANTES del attach** (R6); si el tablero es multi-form, su
acceso se administra con caminos explícitos (§4.7).

### 4.3 Relaciones entre datasets

Ver R7. Sirven para dos cosas concretas:

1. **`rows.related_columns[]`** — proyectar hasta **2 columnas de otro dataset**
   dentro de una `data-table`, vía una relación ya declarada:
   `{ relation_key, field_key, as }`. El `field_key` es cualquier campo del form
   **objetivo** de la relación, no necesariamente el de la llave de join.
2. Fijar la semántica del modelo para que el motor sepa cómo cruzar los datos
   sin que el spec declare joins a mano.

```
analytics_set_dashboard_relation({
  dashboard_id, relation_key: "entrega_plan",
  left_dataset: "primary",     left_field_key: "comp-codigo",
  right_dataset: "planeacion", right_field_key: "codigo_plan",
  cardinality: "many_to_one"
})
→ { relation_key, cardinality, model_version, affected_public_links }

analytics_list_dashboard_relations({ dashboard_id })
→ [{ relation_key, left_*, right_*, cardinality, status, degraded_at, degraded_reason, ... }]
```

`analytics_drop_dashboard_relation` falla con `relation_in_use` si el spec
todavía la referencia.

### 4.4 El spec: escribir, editar, restablecer

```
analytics_get_spec_format({})                 // JSON-Schema REAL + 4 ejemplos
analytics_check_spec({ spec })                // ajv + lint de estilo, cero DB
analytics_get_dashboard_spec({ dashboard_id })
analytics_set_dashboard_spec({ dashboard_id, spec, base_version, dry_run?, via? })
analytics_edit_component({ dashboard_id, base_version, op, component_id, component?, layout?, mode?, position?, anchor_id?, span?, via? })
analytics_preview_layout({ dashboard_id | spec, mode })   // solo lectura, §7.11
analytics_delete_dashboard_spec({ dashboard_id })
```

- `analytics_get_spec_format` es la tool de **discoverability**: su campo
  `schema` es lo que el archivo canónico tiene HOY **en tu ambiente**, no un
  ideal. ⚠️ Los ejemplos `minimal` y `presence_replica` que hoy empaqueta la
  tool vienen en `"spec_version": "1.0"` con la clave `components` (drift del
  repo — `mcp/src/tools/authoring.ts:606-620` y `:772-776` — la fuente canónica
  `db/spec/examples/minimal.json` ya está en `"2.0"`): son inválidos para
  escribir tal cual salen, por el mismo motivo de §3.3 — subí `spec_version` a
  `"2.0"` antes de pasarlos a `set_dashboard_spec`. `v11_*` y `v12_*` son
  **documentales** y pasan solo si tu schema ya declara esas versiones en el
  enum. La forma de saberlo es correr `analytics_check_spec` contra el mismo
  ejemplo.
- `dry_run: true` en `set_dashboard_spec` corta después del ajv y el lint: **no reemplaza
  los invariantes server-side** (no hay RPC de dry-run real en este kernel). Un
  `dry_run` en 0 errores no garantiza que el write pase.
- `via` (`mcp | editor | migrator | sql`, default `mcp`) queda registrado en la
  fila: es lo que después aparece en el `spec_version_conflict` de otro. Dejalo
  en `mcp`.
- `analytics_generate_spec_draft` **no escribe**: devuelve `{draft, valid, errors,
  lint, note}` (`valid` = ajv y 0 errores de lint). Es un punto de partida, no un
  entregable — su preset no emite el trío `variant:"stats"` ni componentes con
  dataset/calc a propósito (esas son elecciones de presentación que un
  generador que no vio el tablero no debería tomar). Sin presence sale en
  diseño v2 y con presence en v1 sin `theme`; si el tablero ya está en uso,
  borrá el `theme` del draft (migrar a v2 es decisión del dueño, §7.1).
- `analytics_edit_component op:"move"` con `mode:"phone"|"tablet"` reordena el
  celular sin tocar el layout de escritorio (§7.11).

Errores del motor que vas a ver, y qué significan de verdad:

| Código | Qué pasó |
|---|---|
| `spec_version_conflict` | Alguien escribió entre tu `get` y tu `set` — re-leé y reintentá |
| `invalid_spec` | El documento no pasa `validate_dashboard_spec` (invariante semántico, no forma) |
| `widget_not_found` | El dashboard no tiene spec, o ese `component_id` no existe en él |
| `unknown_dataset: <key>` | El alias no está adjunto — `analytics_attach_dataset` primero |
| `dataset_in_use` / `relation_in_use` | Sacalo del spec antes de detachear/dropear |
| `invalid_runtime_filters` | El campo no está en la allowlist derivada del spec (R11) |
| `row_budget_exceeded` | Ese componente necesita el tier `precomputed` (diferido) |
| `widget_query_budget_exceeded` | > 40 variantes runtime del mismo componente en una hora |
| `legacy_field_config_retired` | Estás usando `analytics_set_field_config` sobre un dashboard que ya tiene spec |

> **ADR-0089, protocolo DB congelado:** el rename `widget`→`component` llegó al
> nombre de la tool (`analytics_edit_component`) pero **no** al protocolo: el
> parámetro sigue siendo `p_widget_id` y los errores siguen diciendo
> `widget_not_found` / `widget_id_exists`. No es inconsistencia: es contrato.
> (El alias `analytics_edit_widget` existe pero es **stdio-only**.)

### 4.5 El motor de queries

Ver R4 y R5 para el lazo y el envelope. Detalles operativos:

- **`analytics_preview_widget_query`** recibe `{dashboard_id, query,
  runtime_filters?, spec_version?}`. `spec_version` (default `"1.1"`) decide qué
  features acepta la RPC: `rows` y `calc` exigen `"1.2"`+; `geo` y `attachment`,
  `"1.3"`+. Gate: **admin**.
- **`analytics_run_widget_query`** recibe `{dashboard_id, widget_id,
  runtime_filters?}` — `widget_id` es el `id` del componente **dentro del spec**,
  no un uuid. Sirve **siempre la página 0** de un `source:"rows"` (la paginación
  no está en el schema de la tool). Gate: poder VER.
- **`analytics_get_widget_drill_rows`** recibe `{dashboard_id, limit,
  runtime_filters?}`: mandá los MISMOS `runtime_filters` que le pasaste al `run`
  y las filas son exactamente las que componen esa cifra.
- Un filtro runtime es siempre `{field, op, values}` con `values` **array de
  strings** (≥ 1). Canal runtime, **4 ops**: `eq`, `in`, `not_in`, `between`
  (este último **solo** sobre `field:"$response_date"`) — el zod de las tres
  tools del motor es `z.enum(['eq','in','between','not_in'])`. El canal estático
  (`query.filters`) tiene **9**: suma `neq`, `is_null`, `not_null`, `gte`, `lte`
  (y `is_null`/`not_null` exigen `values: []`).

### 4.6 Presencia (net presence) y branding

**Presencia** (ADR-0040) es la única fuente `live` del producto: se computa
on-the-fly en cada lectura, sin drift. Configuración **explícita**, nunca
inferida:

```
analytics_set_presence_config({
  dashboard_id,
  identity_field_key,        // DEBE ser un componente con dataSource.type = shared_resource
  event_field_key,
  in_value: "Ingreso", out_value: "Salida",
  shared_resource_id?, breakdown_column?, place_field_key?, name_columns?
})
```

Errores con nombre: `invalid_identity_field` (el campo de identidad no es un
lookup contra un maestro), `invalid_breakdown_column` / `invalid_name_column`
(esa columna no existe en la tabla del `shared_resource`), `invalid_place_field`.
`name_columns` se concatena con espacio en el orden dado.

Con presencia configurada, `analytics_generate_spec_draft` arma solo el preset
réplica: `header` + `kpi` sobre `{source:"presence", field:"total_in"}` +
`distribution-bar` `by_type` con `variant:"cards"` (si hay `breakdown_column`) +
`distribution-bar` `by_place` (si hay `place_field_key`) + `detail-table` sobre
`presence_detail`.

**Branding.** `analytics_get_dashboard_branding({dashboard_id})` es **lectura**:
devuelve nombre/slug/logos/símbolo/colores de la **organización** dueña del
proyecto más el nombre del dashboard. La réplica hereda el whitelabel de la
organización, no los colores del informe original (ADR-0044). Lo único que se
edita por tablero es `spec.theme`, y es chico a propósito:

```json
"theme": {
  "accent": "#2979FF",
  "surface": "dark",
  "header_title_color": { "light": "#0E0E1C", "dark": "#F0F2F5" }
}
```

`accent: null` = el `primary_color` de la organización (default). `surface` solo
acepta `"dark"` en v1; `"auto"` y `"light"` son de diseño v2 (§7.2). `header_title_color` gana sobre el color de marca y pasa
por un gate de contraste 3:1 en el slot oscuro.

### 4.7 Modelo de acceso completo

Ver R13–R16 para las reglas. El mapa de caminos:

```
                        ┌─ project_admin  (auth-dynamo, implícito y total)
                        │
                        ├─ grant de grano PROYECTO  ──> TODOS los dashboards,
                        │     (user | role | group)     presentes Y FUTUROS
   ver un dashboard  ───┤
                        ├─ grant de grano DASHBOARD ──> user / group / role de Forms
                        │
                        └─ inherit_form_roles = true ──> quien tenga un rol del form
```

Lecturas primero, siempre:

```
analytics_list_dashboard_principals({ dashboard_id })          // EL MAPA: quién y por qué camino
analytics_list_dashboard_inherited_readers({ dashboard_id })   // quién queda afuera si apagás la herencia
analytics_list_project_dashboards_grants({ project_id })       // quién ve TODO el proyecto
analytics_list_project_member_candidates({ project_id })       // catálogo de PERSONAS
analytics_list_project_dashboards_grantable_principals({ project_id })  // roles de Forms + grupos, unificados
analytics_list_dashboard_grantable_roles({ dashboard_id })     // roles de Forms + el grant que ya tienen acá
```

Escrituras, de menor a mayor alcance:

```
analytics_grant_dashboard_access({ dashboard_id, user_id, role: "viewer"|"analyst"|"admin" })
analytics_grant_dashboard_group_access({ dashboard_id, group_id, level: "viewer"|"contributor" })
analytics_grant_dashboard_role_access({ dashboard_id, role_id,  level: "viewer"|"contributor" })
analytics_grant_project_dashboards_access({ project_id, principal_type: "user"|"role"|"group", principal_id, level })
```

Ciclo de un grupo propio:

```
analytics_create_dashboard_access_group({ project_id, name, description? })  → { group_id }
analytics_add_dashboard_access_group_member({ group_id, user_id })           // el user ya debe estar en el proyecto
analytics_grant_dashboard_group_access({ dashboard_id, group_id, level })    // recién acá tiene acceso
```

Detalles que evitan un ticket: el nombre del grupo es único **case-insensitive**
dentro del proyecto (`group_name_taken`); tope 80 chars nombre / 400 descripción;
`analytics_invite_dashboard_by_email` otorga directo si el email ya tiene cuenta
(`status:"granted"`) y si no deja una invitación pendiente (`status:"invited"`)
que se resuelve cuando esa persona se registra; un grupo inexistente y uno ajeno
devuelven el **mismo** `forbidden` (sin oráculo de existencia); revocar es
idempotente.

### 4.8 Publicación pública — leer sí, publicar no

Publicar expone el tablero a internet **sin sesión**. Por eso (ADR-0148) es acto
humano con **doble acknowledgment** (`identity_ack` sobre las superficies de
identidad que el spec expone, `dataset_ack` sobre el modelo de datos) y el
kill-switch viene cerrado. **No hay tool para publicar, rotar ni revocar.**

Lo que sí podés hacer:

```
analytics_get_dashboard_publish_state({ dashboard_id })
→ { can_publish, has_spec, spec_row_version, identity_surfaces, link }
   // link: id, token_prefix (NUNCA el token completo), label, created_by,
   //       hits_total, last_seen_at, identity_ack(+at), spec_row_version, rotated_from
   // sin permiso NO lanza: devuelve { can_publish: false } y nada más

analytics_list_dashboard_affected_links({ dashboard_id })   // fingerprint_matches por link
analytics_get_dashboard_link_audit({ link_id, limit })      // quién abrió, cuándo, qué RPC/widget
```

La auditoría trae **hashes** de IP y user-agent (`ip_hash`, `ua_hash`), no los
valores crudos, y `rpc_counts` con la clave
`"get_public_widget_data:<widget_id>"` para saber qué componente se sirvió.

**Al diseñar un tablero destinado a ser público**, `identity_surfaces` importa
desde el primer día: `source:"rows"` (kind `data_table`), `detail-table` y
`source:"attachment"` son superficies de identidad de primera clase y cada una
exige su propio ack. Un link con `min_cell > 0` **no sirve** una `data-table`.
Si el pedido es público, decidí explícitamente qué identidad expone el tablero —
no lo dejes para el momento de publicar.

### 4.9 Consola de transacciones (capa 1, ADR-0023)

Otro producto dentro del mismo dominio: mide **volumen de plataforma**, no
tableros. `analytics_list_tx_scope({})` (sin parámetros, el scope lo resuelve la
DB por `auth.uid()`) es además la forma más rápida de descubrir en qué
organizaciones y proyectos podés operar.

`analytics_get_org_tx_summary` / `analytics_get_project_tx_summary` toman
`from`/`to` como `"YYYY-MM-DD"` **inclusivos** en los dos extremos; sin ellos la
ventana default es del inicio del mes actual a hoy. El rollup de organización
solo agrega los proyectos con entitlement del caller — **nunca es el total real
de la organización** si el caller no llega a todos sus proyectos. Y cuenta TODOS
los forms, tengan o no `has_analytics`.

### 4.10 Config legacy de campos (`analytics_set_field_config`) — no la uses

Es el camino **anterior al spec**: visibilidad/orden/override de chart por
`field_key` (`analytics.dashboard_field_config`). Está cerrado en la RPC: si el
dashboard ya tiene spec, falla con `legacy_field_config_retired` — la
configuración de campos vive en el spec. `analytics_get_field_config` sigue
siendo útil para **leer** qué campos estaban marcados visibles (es una de las
tres fuentes de `analytics_generate_spec_draft`).

---

## 5. Playbook end-to-end

1. **Discovery.** Respondé §1.2 — empezando por `project_id` y el form
   primario. No adivines ninguno de los dos.
2. **Chequeo de identidad y ambiente.** `dynamo_session_status({})`: confirmá
   contra qué ambiente estás y con qué rol. Recordá que **un `project_id` NO
   identifica el ambiente**: `projects` se clona QA↔PROD conservando el mismo
   UUID, así que el mismo id puede ser proyectos distintos en cada ambiente. Al
   reportar algo, decí siempre contra qué conector se midió.
3. **Descubrir la materia prima.** `analytics_list_analytics_forms` →
   `analytics_create_dashboard` (o `create_additional`) →
   `analytics_get_form_components`. Si el form no tiene `has_analytics`, parar y
   pedir que lo activen desde Forms.
4. **Modelo de datos, si cruza forms:** `analytics_attach_dataset` por cada
   secundario (alias corto, R6) → `analytics_get_dataset_components` →
   `analytics_set_dashboard_relation` con cardinalidad declarada (R7). Si el
   tablero va a ser multi-dataset, **decidí ahí mismo** que el acceso no va a
   poder usar `inherit_form_roles`.
5. **Aprender el formato de tu ambiente:** `analytics_get_spec_format({})`. No
   asumas que tu ambiente soporta 1.2/1.3 — confirmalo corriendo
   `analytics_check_spec` contra el ejemplo `v12_*`.
6. **Punto de partida:** `analytics_generate_spec_draft({dashboard_id})` si el
   tablero es simple o tiene presencia; si no, diseñá el spec desde cero con
   §3. Si el tablero es nuevo y va en v2, seguí la receta de §7.10.
7. **Iterar componente por componente ANTES de persistir:**
   `analytics_preview_widget_query({dashboard_id, query, spec_version})` hasta
   que las cifras sean las esperadas. Este paso es el que separa un tablero de
   un documento JSON.
8. **Validar forma:** `analytics_check_spec({spec})` hasta 0 errores (y 0
   warnings si el tablero es v2, §7.9).
9. **Escribir:** `analytics_set_dashboard_spec({dashboard_id, spec,
   base_version})` — `0` si no había spec, si no el `spec_version` **entero**
   que devolvió `analytics_get_dashboard_spec` (R1).
10. **Ajustes finos:** `analytics_edit_component` para agregar/actualizar/mover/
    quitar de a uno (recordá R3: canoniza el documento a `"2.0"`). Para el
    orden en el celular, `op:"move" mode:"phone"` y
    `analytics_preview_layout` (§7.11).
11. **Nombre y orden:** `analytics_set_dashboard_name` (≤120 chars, una sola
    línea, sin caracteres de control) y `analytics_move_dashboard` si hay que
    ubicarlo en el sidebar.
12. **Presencia**, si aplica: `analytics_set_presence_config` y volvé a generar
    o ajustar el bloque del spec.
13. **Verificar el resultado real, no lo que creés que quedó:**
    `analytics_get_dashboard_spec` para releer, y
    `analytics_run_widget_query` sobre los componentes clave. Si algún número
    sorprende, `analytics_get_widget_drill_rows` con un `limit` chico.
14. **Acceso:** leé `analytics_list_dashboard_principals` primero; otorgá con el
    grano más chico que resuelva el pedido (persona/grupo/rol antes que
    proyecto); volvé a leer el mapa para confirmar.
15. **Cerrar avisando lo que falta manualmente** — publicar/rotar/revocar un
    link (§4.8), cambios de whitelabel de la organización, `min_cell`, el
    rollup de la consola, y cualquier cosa de la lista de gaps de §0. No lo des
    por hecho ni lo prometas.

---

## 6. Errores comunes / anti-patrones

- **Confundir el `spec_version` string del documento con el `base_version`
  entero de la fila** (R1). Son dos versionados distintos con el mismo nombre.
- **Tomar `analytics_check_spec` en verde como garantía de que el write pasa** —
  es ajv + lint puros: no valida invariantes server-side, ni que los `field_key`
  existan, ni la coherencia versión↔feature. Lo dice la propia tool.
- **Entregar un tablero sin haber corrido una sola query** (R4). Escribir el
  spec es la mitad del trabajo; la otra mitad es `preview`/`run`.
- **Escribir `dataset: "primary"` en el spec** — está PROHIBIDO: la ausencia de
  la clave ES el primario (R6).
- **Poner el `form_id` donde va el alias** — el `form_id` nunca viaja al spec.
- **Elegir un `dataset_key`/`relation_key` descartable** — un detach o un drop
  lo queman para siempre en ese dashboard (§0).
- **Esperar que un componente con `dataset` secundario escuche el `filter_bar`**
  — no lo hace, por diseño (D-12).
- **Declarar una relación sin mirar los datos** — la cardinalidad se verifica
  contra las filas vivas: `cardinality_violated`, `join_budget_exceeded`,
  `multivalued_field_not_allowed` (R7).
- **Creer que una relación `degraded` se arregla sola** — el recompute solo
  degrada; sanar es volver a declararla (R7).
- **Tocar el modelo de datos de un dashboard publicado sin mirar
  `analytics_list_dashboard_affected_links`** (R8) — los links caen en silencio.
- **Pedir un tipo nuevo cuando lo que cambia es la cara** — es una
  `style.variant` sobre un motor existente (ADR-0090/0151).
- **Emitir un tipo legacy** (`count`, `numeric-stats`, `distribution-pie`,
  `kpi-presence`, `cards-by-type`, `bar-by-place`) — se aceptan pero no se
  crean; además pierden edición fina en el panel (R10).
- **Emitir `variant:"stats"` sin `metric_type:"avg"`** — el trío sum/count/avg
  solo existe en la rama `avg`; con `count` pinta un número simple (R10).
- **Combinar tipo y fuente sin respetar los bicondicionales** — `data-table`↔
  `rows`, `map`↔`geo`, `column-chart`→`timeseries` (R9).
- **Prometer un filtro que el spec no declara** — la allowlist runtime sale del
  spec guardado, no del cliente (R11).
- **Configurar `drill` y no declarar `columns`** (o no configurarlo) y después
  no entender por qué `analytics_get_widget_drill_rows` devuelve vacío: devuelve
  vacío **sin error** (R11).
- **Pedir 500 filas de drill "por las dudas"** — el `limit` no tiene default a
  propósito; elegí el más chico que conteste la pregunta (R12).
- **Prometer tiempo real** — el producto no lo es por diseño (~10 min de
  staleness); la única fuente fresca es `presence` (R5, ADR-0150, ADR-0040).
- **Ordenar una `data-table` por un `field_key`** — `rows.order_by` solo acepta
  `"$created_at"` / `"$source_key"` (§3.2).
- **Pedir una matriz cross-dataset** — `group_by` es mutuamente excluyente con
  `dataset` (y con `count_field_key` y `resolve_label`) en v1, ADR-0168 (§3.2).
- **Adjuntar el 2º dataset sin apagar antes `inherit_form_roles`** — falla con
  `multi_dataset_requires_curated_access`; la RPC no flipea el flag por vos (R6).
- **Asumir que el tope de datasets son 4 secundarios** — son 4 en TOTAL, y el
  primario ocupa uno (R6).
- **Asumir que "tiene la app analytics" = "ve el tablero"** — no hay default
  implícito, todo grant es una fila explícita (R13).
- **Intentar otorgar `admin` por grupo, por rol o a grano proyecto** — las tres
  RPC lo rechazan; `admin` es persona × dashboard (R14).
- **Revocar UN camino y declarar cerrado el acceso** — hay seis; el mapa es
  `analytics_list_dashboard_principals` (R15).
- **Apagar `inherit_form_roles` sin leer
  `analytics_list_dashboard_inherited_readers`** — deja gente afuera y puede
  tumbar links vivos (R8, R15).
- **Crear un grupo de acceso y creer que ya da acceso** — crear ≠ otorgar (R16).
- **Intentar dar de alta un usuario desde acá** — `public.project_users` es de
  auth-dynamo; acá solo recibís `user_not_in_project`.
- **Ofrecer publicar el dashboard** — publicar/rotar/revocar no tienen tool a
  propósito (ADR-0148). Dejalo listo y decí que el último paso es humano.
- **Usar `analytics_set_field_config` en un dashboard con spec** — falla con
  `legacy_field_config_retired`; la configuración de campos vive en el spec.
- **Llamar `analytics_delete_dashboard` o
  `analytics_delete_dashboard_access_group` como limpieza** — el primero no
  tiene inversa por MCP, el segundo borra membresía y grants en cascada (§0).
- **Citar los números de ADR que aparecen en los comentarios del código** sin
  traducirlos: son la numeración local pre-consolidación de analytics, no la
  central.
- **Escribir claves v2 (`density`, `card`, `canvas`, `surface:"auto"`, `tone`,
  `{ref}`) sin `theme.design:"v2"`** — no hacen nada y son el error
  `v2_key_in_v1`. Nunca mezcles (§7.1).
- **Pasar un tablero existente a v2 "de paso"** o dejar el `theme` de un draft
  en un tablero en uso — cambia cada píxel; es una migración con OK del dueño
  (§7.1).
- **Usar hex en v2** (`color` de reglas, `category_colors`, `background_color`,
  `variant:"band"`) — usá tonos, `{ref}` y la paleta del tema (§7.4).
- **Escribir un solo `style.mobile.order`** esperando que mueva algo — un
  `order` suelto no reordena; escribilo en todos o usá `op:"move" mode:"phone"`
  (§7.11). Y creer que `style.mobile.hidden` protege datos: no es control de
  acceso.
- **Una tabla ledger que "debería" filtrar al clicar el estudiante y no
  proyecta la columna clave `estudiante`** (con
  `style.columns.estudiante.hidden:true`) — no emite, y solo lo avisa el info
  `ledger_emit_needs_key_column` (§7.12).
- **Confiar en el conteo de tools del `CLAUDE.md` del repo** (dice 59/56) en vez
  de la superficie real de tu sesión (62 por el gateway hoy) — §0.

---

## 7. Diseño visual, mobile y filtros cruzados (`style`, `theme`, lint)

Capa de presentación del spec (SDD "Analytics mobile y widgets": §4.5, §5, §6, §9.3 y §5.12). Es opcional y **no sube `spec_version`**: todo vive en `style` y `theme`, que el gate SQL no valida (lo valida el ajv del MCP y el lint). Qué versión del MCP (`@dynamotechtvt/analytics-mcp`) necesitás:

| Capacidad | MCP |
|---|---|
| Lint de `analytics_check_spec`, ejemplo `design_v2_cartera`, claves v2 | ≥ 0.35.0 |
| `analytics_preview_layout`, `style.mobile`, `edit_component op:"move" mode:"phone"` | ≥ 0.40.0 |
| `analytics_generate_spec_draft` en v2 para tableros nuevos | ≥ 0.45.0 |
| `style.columns.<col>.hidden` y lint `ledger_emit_needs_key_column` | ≥ 0.46.0 |

Punto de partida: `analytics_get_spec_format` → ejemplo `design_v2_cartera` (garantizado válido, sin un solo hex) y `mobile_overrides`. Copialo y reemplazá los `comp-*` y los alias `est`/`ing` por los del proyecto.

### 7.1 Cuándo usar v2

- **Los tableros NUEVOS nacen en v2 (F4.3); los que ya existen no cambian.** Un tablero sin `theme.design` es v1 y **queda v1**: nadie lo migra en silencio, ni el editor al abrirlo y guardarlo ni el MCP. Pasar un tablero existente a v2 cambia cada píxel: es una **migración con OK del dueño (D1)**; hacela de una sola vez y avisando (agregando `theme.design:"v2"` más las claves v2 que quieras).
- **«Sin spec» no es lo mismo que «nuevo».** Un tablero que todavía no tiene spec pero **ya tiene presence configurada** (la pantalla Whitelabel que ven sus usuarios), o una fila de spec que no valida, es un tablero **en uso**: el editor le arma el preset **v1** de siempre. Solo un tablero **sin fila de spec y sin presence** arranca en v2 (`theme: { design:"v2", surface:"auto", density:"comfortable", card:"outlined", canvas:"tinted" }`, conteos con `number_format:"entero"`, sin un solo hex); el editor avisa «Hoy se ve con el diseño clásico; al guardar pasa al diseño nuevo» y ofrece «Empezar con el clásico». Ese tema es el mismo en la SPA y en el MCP (`NEW_BOARD_THEME`, `shared/spec-style`).
- **`analytics_generate_spec_draft`** devuelve `{draft, valid, errors, lint, note}`: `valid` = ajv **y** 0 errores de lint (lo mismo que dice `analytics_check_spec`), `errors` = los de ajv, `lint` = `{errors, warnings, info}`. El draft sale con 0 errores y 0 warnings. **Sin presence emite v2** (con el `theme` de arriba); **con presence emite v1, sin `theme`** (la réplica que el tablero ya muestra). Si el tablero **ya está en uso (spec vigente, o template legacy con usuarios), pasarlo a v2 es migración con OK (D1): borrá `theme`** del draft. Para v1, borrá la clave `theme` **ENTERA**: dejar `surface:"auto"`, `density`, `card` o `canvas` sin `design:"v2"` es el error `v2_key_in_v1`.
- `analytics_get_spec_format` conserva el ejemplo `minimal` en v1 (es documentación del formato): un tablero armado a mano desde `minimal` sigue siendo v1 salvo que le agregues el `theme`.
- v2 **no sube `spec_version`** (sigue `"2.0"`; `"2.1"` lo rechaza el gate).
- El mobile automático (celular a 2 columnas, orden de lectura por secciones) funciona en v1 y v2 sin que escribas nada.
- **Las claves v2 sin `theme.design:"v2"` no hacen nada** y `analytics_check_spec` las marca como error `v2_key_in_v1`. Nunca mezcles: o `theme.design:"v2"` arriba, o ninguna clave v2.

### 7.2 Claves de `theme`

Amplía el `theme` mínimo de §4.6.

| Clave | Aplica en | Valores | Para qué |
|---|---|---|---|
| `design` | v1 y v2 | `"v1"` · `"v2"` | Ausente = v1. `"v2"` activa el diseño nuevo. |
| `surface` | v1 y v2 | `"dark"` · `"auto"` · `"light"` | `"dark"` es la superficie de siempre (v1). `"auto"` (sigue claro/oscuro del usuario) y `"light"` son **valores v2**: en un tablero sin `design:"v2"` son `v2_key_in_v1`. |
| `accent`, `header_title_color` | v1 y v2 | `#RRGGBB` (`header_title_color` también `{light, dark}`) | Acento del tablero y color del título del `header`. |
| `mobile.slicers` | v1 y v2 | `{ <id>: { placement: "bar"\|"sheet"\|"oculto", order } }` | Dónde va cada filtro en el celular (§7.11). |
| `density` | solo v2 | `"comfortable"` · `"compact"` | Alto de tarjetas y filas de tabla (40 px / 32 px). |
| `card` | solo v2 | `"outlined"` · `"elevated"` · `"flat"` | Forma de las tarjetas. |
| `canvas` | solo v2 | `"tinted"` · `"plain"` | Fondo del lienzo. |
| `palette` | solo v2 | `"marca"` · `"okabe-ito"` · `"neutra"` | Paleta curada (8 colores) de los gráficos. No hay paleta libre. |
| `locale` | solo v2 | `"es-CO"` · `"es-MX"` | Separadores de miles y decimales de tarjetas y tablas (las fechas no lo leen). |
| `rules` | solo v2 | `{ <nombre>: [regla, …] }` | Reglas de tono con nombre, citadas con `{ref}`. Nombre: `^[a-z][a-z0-9_]{0,31}$` (minúsculas y `_`). Hasta 20 reglas por nombre. |

**Enums cerrados y avisos de valor.** `icon`, `tone`, `palette` y demás enums son cerrados: ajv los valida al guardar. Lo que no es enum cerrado (nombres de formato, longitudes, rangos numéricos) se avisa con `style_value_out_of_range` (warning) en vez de rechazarse.

### 7.3 Tonos y reglas con nombre

- **Cinco tonos, y son todo el color de v2:** `positive`, `negative`, `warning`, `info`, `neutral`. Cada uno lleva color con contraste verificado, ícono y etiqueta: nunca dependen solo del color. Un tono fuera de esos cinco lo rechaza ajv.
- **Regla** = `{ lte?, gte?, tone, label?, icon? }`. Gana **la primera** que coincide, así que ordenalas. `label` ≤ 24 caracteres y solo con `tone`. `icon` es `"auto"` o `"none"` y solo con `tone`. Una regla es `color` (v1) **o** `tone` (v2), nunca las dos.
- **Definí una vez en `theme.rules`, citá en todas partes con `{ref}`:**

```json
"theme": { "design": "v2", "rules": { "saldo": [
  { "lte": -0.01, "tone": "info",     "label": "A favor" },
  { "gte": 0, "lte": 0, "tone": "positive", "label": "Al día" },
  { "gte": 0.01, "tone": "negative", "label": "Debe" } ] } }
"style": { "thresholds": { "ref": "saldo" } }                          // tarjeta
"style": { "column_thresholds": { "saldo": { "ref": "saldo" } } }      // tabla ledger (llave = columna)
```

- Un `{ref}` a un nombre que `theme.rules` no define es el **error** `threshold_ref_unknown` (no pinta nada). En un tablero v1 la regla con `tone` y el `{ref}` no funcionan (son `v2_key_in_v1`).

### 7.4 Nada de hex en v2: usá tonos

- En v2 el color sale del **tema y de los tonos**. Semáforo → `tone` o `{ref}`; series y barras → la `palette` del tema; énfasis → `emphasis:"hero"` o `display:"pill"`.
- **Qué controla el lint:** `hex_in_v2` (warning) solo mira `color` **dentro de** `thresholds`, `column_thresholds` y `theme.rules`. Con eso el criterio E8 (0 errores y 0 warnings) se cumple.
- **Lo que el lint NO revisa, y aun así evitá en v2:** `background_color` y `font_color` (son la banda del título de cada componente; v2 las honra con un chequeo de contraste), `category_colors`, y `background`/`text_color` de `text` `variant:"band"`. Todas son hex a mano y se saltean la garantía de contraste de los tonos: reemplazalas por un tono (`callout` con `tone`, `role:"section"` con `tone`, reglas con `{ref}`) o por la paleta del tema.
- `accent` en `measure-card` y en los charts de series es válido en v1 y v2 (en una tarjeta v2 tiñe el ícono). Solo `kpi.accent`, `detail-table.accent` y `data-table.accent` están deprecadas (v1).
- `content_size` sigue valiendo en v1 y v2: en v2 se traduce a `density:"compact"` y queda deprecada en el editor. En v2 preferí `density`.

### 7.5 StatCard (`kpi` y `measure-card` en v2)

Las dos se dibujan con la misma tarjeta (una cara de UN valor; el `kpi` de presencia, el trío `stats` y la tarjeta de N métricas conservan su render). Claves de `style`:

| Clave | Qué hace |
|---|---|
| `number_format` | Atajo por nombre: `"cop"` (pesos, sin decimales), `"cop_compacto"` (pesos abreviados), `"entero"` (miles agrupados), `"porcentaje"` (hasta 1 decimal). También objeto `{kind:"number"\|"currency"\|"percent", decimals, compact, sign, negative}`. Preferí el nombre. |
| `icon` | Lista **cerrada** de 42 (`receipt`, `hand-coins`, `wallet`, `users`, `calendar`, `trending-up`, `alert-triangle`, `target`, `percent`, …; están todos en el schema de `get_spec_format`). **Un nombre fuera de la lista lo rechaza ajv (`invalid_spec`)**, no se ignora. |
| `caption` | Línea de contexto bajo la cifra (≤ 80). |
| `description` | Texto del tooltip (i) (≤ 200). |
| `emphasis` | `"hero"` agranda la cifra 1,5×: para el total frente a los subtotales. |
| `thresholds` | Tono de la cifra: lista de reglas con `tone`, o `{ref}` a `theme.rules`. |
| `reference` | `{ component, as:"percent_of", label, progress }`: "72 % cobrado" respecto de OTRO `kpi`/`measure-card`, con barra de progreso. **Los dos tienen que recibir los mismos filtros** (mismo `query.listen`, `honor_cut`, dataset e `interactions.listen`); si no es el **error** `reference_filter_mismatch`. |
| `target` | `{ value, label }`: meta constante; la cifra se dibuja como progreso (tope 100 %). |

`align` no aplica en la tarjeta v2 (alinea sola a la izquierda). Tarjeta chica = `kpi`/`measure-card` con `w` ≤ 8 (de 24), sin `variant:"stats"` ni `show_operands`: en el celular van de a dos; una que queda sola ocupa todo el ancho.

### 7.6 Tablas (`data-table`)

- Claves de tabla (v2): `density`, `zebra`, `sticky_first_column` (`"auto"` | booleano), `card_subtitle`. `card_title` (v1 y v2) titula cada fila cuando la tabla se dibuja como tarjetas en celular y tablet; `card_subtitle` es contexto (mes, fecha), no un monto ni la misma columna del título.
- `columns.<columna>` = `{ format, align, display, emphasis, width, priority, hidden }`. **La llave es el nombre de la columna tal como está en `query.columns`** (en el ledger: `estudiante_nombre`, `valor`, `pagado`, `saldo`; en `source:"rows"`: el `field_key`). Lo mismo para `column_labels`, `column_thresholds`, `card_title` y `card_subtitle`.
  - `format`: el mismo vocabulario que `number_format` (`"cop"`…). `align`: `left|right|center` (montos a la derecha).
  - `display`: `text` · `pill` · `bar`. **`pill` (y el tono) solo en las columnas `valor`/`pagado`/`saldo` del ledger** y con su `column_thresholds`; en otro caso cae a texto (info `pill_needs_ledger_thresholds`).
  - `emphasis`: `normal|strong`. `width`: `sm|md|lg` (preferido).
  - `priority` (1..99): **ordena** las columnas en celular y tablet, **nunca oculta**. 1 = la primera. Con más de 6 columnas declará `priority` en alguna (si no, info `table_columns_without_priority`).
  - `hidden:true` (≥ 0.46.0): la columna se pide al motor y **no se dibuja**. Rige en v1 y v2 y es la **única** sub-clave de `columns` que un tablero v1 lee (un `columns` que solo trae `hidden` no da `v2_key_in_v1`). Para qué sirve: §7.12.
- Solo en el ledger: fila TOTAL con `total_row:true` + `total_label`, y `column_thresholds` (con `{ref}`: tono, no color).
- En celular y tablet la tabla se dibuja como tarjetas o con scroll horizontal: diseñá también para ese ancho (`card_title`, `priority`).

### 7.7 Secciones y callout (`text`)

- **Sección** = un `text` con `style.role:"section"`: `content` es el título; agrupa todo lo que tiene debajo (dentro de su ancho, hasta la siguiente sección). Claves: `subtitle` (≤ 160), `icon` (lista cerrada), `tone`, `frame:true` (panel detrás de toda la sección), `collapsible:true` (se pliega en celular y tablet; en desktop no hace nada).
- Hacé el encabezado **tan ancho como su contenido** (`w` igual al de lo que agrupa; si no, info `section_narrower_than_content`). Un `text` `size:"lg"` sin `role` el motor lo trata como título solo para ordenar (info `implicit_section_title`): declaralo con `role`.
- **`frame:true` exige que nada ajeno cruce el rectángulo de la sección.** Si algo lo cruza es el **error** `section_frame_blocked` y el guardado se corta. Movelo afuera, ponelo debajo del título o sacá `frame`.
- **Callout** = `text` con `variant:"callout"` + `tone` (fondo, borde, ícono y etiqueta). Con `markdown:true` admite **negrita**, *cursiva*, listas con `-`, saltos de línea y links `https`. Jamás HTML. Sirve para "Cómo leer este tablero" y avisos. `subtitle`, `icon` y `frame` no aplican al callout.
- `variant:"band"` (banda de color sólido, con hex) sigue existiendo: en v2 preferí `callout` o `role:"section"`.

### 7.8 Gráficos v2

Según el tipo y la cara (el schema y `get_spec_format` lo dicen por clave):

- `number_format`: formato del tooltip, las etiquetas y el eje (líneas, áreas, columnas; en `distribution-bar`, barras y torta). `"cop_compacto"` en ejes de plata.
- `value_axis: { number_format, min, max, gridlines }` (series temporales y barras). `min`/`max` solo **amplían** el eje.
- `reference_lines`: hasta 3 `{ value, label, tone, dashed }` (`label` ≤ 40): poné siempre `label`, el color nunca va solo. `average_line:true`: línea del promedio.
- `labels`: `auto|none|value|percent` (series temporales, barras, torta). `percent` con una sola serie da siempre 100 %; con promedios o medianas no reparte un total (info `percent_labels_meaningless`).
- `legend`: `auto|none|top|bottom|right` (series temporales y torta).
- `stack: "none"|"stacked"|"percent"`: solo `area-chart` y `column-chart`, con ≥ 2 series. `series_style: [{as:"bar"},{as:"line"}]` (hasta 4): combinado, en el orden de `query.series`.
- Top-N: `max_items` + `others_label` (≤ 24) agrupan el resto en «Otros». Solo cuando `metric_type` es `distribution` o `sum_by_category`; con otra métrica no se aplica (info `top_n_skipped_metric`).
- Colores: siempre de la `palette` del tema; sin `category_colors` con hex en v2.

### 7.9 Lint de `analytics_check_spec`: severidades

`analytics_check_spec` corre ajv y después el lint de `shared/spec-style`, y devuelve `lint: { errors, warnings, info }` (cada aviso con `path` JSON, `code`, `message`). Solo los **errores** ponen `valid:false`.

| Severidad | Códigos | Qué hacer |
|---|---|---|
| **error** (NO OK) | `v2_key_in_v1`, `section_frame_blocked`, `threshold_ref_unknown`, `reference_filter_mismatch` | Se arreglan siempre. |
| **warning** | `hex_in_v2`, `unknown_style_key`, `style_value_out_of_range`, `spec_size_large` (≥ 100 KB), `pivot_column_missing`, `pivot_columns_overlap`, `mobile_bar_overflow` (> 2 slicers en la barra del celular), `mobile_variant_not_for_type`, `mobile_slicer_unknown_id` | Se arreglan: E8 pide 0 warnings. |
| **info** | `implicit_section_title`, `section_narrower_than_content`, `kpi_band_too_wide` (> 6 tarjetas en una banda), `table_columns_without_priority` (> 6 columnas), `deprecated_style_key`, `style_key_ignored_in_design`, `pill_needs_ledger_thresholds`, `percent_labels_meaningless`, `top_n_skipped_metric`, `share_total_skipped_metric`, `bar_list_needs_numeric_column`, `mobile_order_breaks_section`, `ledger_emit_needs_key_column` (§7.12) | Consejos: lo automático ya lo resuelve. No bloquean. |

**Al escribir** (`analytics_set_dashboard_spec`, también con `dry_run:true`, y `analytics_edit_component`): el mismo lint corre **antes** de la RPC, pero **solo `section_frame_blocked` corta** el guardado, con su JSON path, y solo si es un error **nuevo** (reescribir tal cual algo que ya estaba guardado nunca se rechaza; en `set_dashboard_spec` con `base_version > 0` se lee el spec vigente para saberlo). Los demás errores (`v2_key_in_v1`, `threshold_ref_unknown`, `reference_filter_mismatch`), los warnings y el info **no frenan**: vuelven como `lint_warnings` en la respuesta. Que no frenen no quiere decir que estén bien: corregilos igual, porque un `{ref}` roto o un porcentaje entre filtros distintos se ven mal.

### 7.10 Receta E8: un tablero v2 desde cero

1. Punto de partida: `analytics_generate_spec_draft` (sin presence ya sale en v2, con el tema y los formatos por nombre) o, si el tablero es un ledger, `analytics_get_spec_format` → `design_v2_cartera`; ajustá `comp-*`, alias y textos.
2. `theme` v2 con `rules` con nombre; todo el color por `tone` / `{ref}`; `number_format` por nombre.
3. Secciones (`role:"section"`, `w` del ancho del contenido), tarjetas con `icon`/`caption`, tablas con `columns` y `priority`, un `callout` "Cómo leer".
4. `analytics_check_spec` hasta **`valid:true`, 0 warnings** (`summary` empieza con `OK: 0 errores, 0 warnings`).
5. `analytics_set_dashboard_spec` con `dry_run:true`, y después el write real (`base_version` vigente). Lo que ajv y el lint no ven (que los `field_key` existan, `unknown_dataset`) lo confirma el servidor al escribir.

### 7.11 Mobile a medida (`style.mobile`, `analytics_preview_layout`)

**Cuándo.** El celular y la tablet ya salen bien solos (orden de lectura por secciones, tarjetas de a 2). Escribí `style.mobile` **solo si el dueño lo pide** o si el orden automático no cuenta bien la historia (p. ej. la tasa arriba de todo). Vale en v1 y en v2, **no sube `spec_version`** y no pide `theme.design:"v2"`. En escritorio nunca se lee: cero cambio de píxeles allá. Sin `style.mobile` todo sigue automático.

**`style.mobile`** (dentro de `style` del componente; cualquier clave desconocida es `unknown_style_key`):

| Clave | Valores | Qué hace |
|---|---|---|
| `order` | entero 0..9999 | Posición en el celular y la tablet (el mismo orden en los dos). |
| `span` | `"full"` \| `"half"` | Phone: `half` = el ítem entra a las corridas de a 2; `full` = ancho completo. |
| `tablet_span` | `"third"` \| `"half"` \| `"full"` | Tablet (6 columnas: 2/3/6). Si falta, se deriva de `span`. |
| `height` | entero 1..60 | Filas de 24 px. En gráficos y mapas es el área de trazado; en lo demás, el mínimo del bloque (nunca scroll vertical anidado). Ausente = el alto por tipo. |
| `hidden` | `true` | No se dibuja en phone ni tablet. **No es control de acceso**: el dato viaja igual. Queda la salida "Ver versión de escritorio" en el menú. |
| `variant` | por tipo | `data-table`: `cards` \| `scroll` (la `detail-table` no tiene variantes). `distribution-bar`: `bars` \| `cards` \| `pie` \| `treemap` \| `bar-list` (v2); **`matrix` no**. `kpi`/`measure-card`: `compact` \| `hero`. El resto de los tipos no tiene variantes. |

**Regla de oro del orden: un `order` suelto no mueve nada.** Los ítems sin `order` conservan su lugar y se pegan a su predecesor del orden automático, así que un solo `order` suele dejar todo igual. Para reordenar, **escribí `order` en TODOS los componentes** (0, 1, 2… en el orden que querés). Un empate lo desempata el orden automático. Un widget nuevo sin `order` aparece junto a sus vecinos de escritorio y nunca desaparece. Si un `order` saca a un miembro de su sección, sigue dibujándose pero **sin el panel ni el pliegue de la sección**: `mobile_order_breaks_section` (info). Ordená la sección entera junta.

**Filtros:** `theme.mobile.slicers = { <id del slicer>: { placement: "bar"|"sheet"|"oculto", order } }`. En la barra fija caben **2** (el resto cae a la hoja: warning `mobile_bar_overflow`); sin override, solo el primer slicer `emphasis:"primary"` va a la barra. `oculto` no lo dibuja pero su filtro sigue aplicando. Un id que no existe es warning `mobile_slicer_unknown_id`.

**Mover en el celular: `analytics_edit_component op:"move"` con `mode`.** No hace falta calcular ningún `order` a mano:

```json
{ "dashboard_id": "…", "base_version": 12, "op": "move", "component_id": "w-tasa",
  "mode": "phone", "position": "before", "anchor_id": "w-total", "span": "full" }
```

- Parte del orden mobile **efectivo** (con los `style.mobile` que ya haya), mueve `component_id` antes o después de `anchor_id` y **escribe `style.mobile.order` (0..N-1) en todos los componentes**. `layout` (escritorio) no se toca y **no** se manda junto a `mode`.
- `span` es opcional y va solo al movido: en `phone` es `full|half` (→ `style.mobile.span`); en `tablet`, `third|half|full` (→ `style.mobile.tablet_span`). El `order` es el mismo para los dos modos.
- La respuesta trae `mobile_order` (los ids en el nuevo orden) y, si el movimiento rompe una sección, `lint_info` con `mobile_order_breaks_section`. Nunca frena.
- Sin `mode` (o `"desktop"`), `move` es el de siempre: pide `layout: {x,y,w,h}`. `position`, `anchor_id` y `span` sin `mode` son un error.
- Para `height`, `hidden`, `variant` o `span` sueltos usá `op:"update"` con el **componente completo** incluido `style.mobile`: el ajv tipado corre antes de la RPC y cita el JSON path si algo no vale (p. ej. `order: 12345`).

**Comprobar sin abrir el celular: `analytics_preview_layout`** (solo lectura; sin RPC nueva). Entrada: `{ dashboard_id | spec, mode: "phone" | "tablet" }`; con `spec` valida con ajv antes.

- `items` (en orden de lectura): `{ id, type, title, span, height, section, inferred_section, hidden, reason }`. `span` son columnas del lienzo (`columns`: 2 en phone, 6 en tablet; 0 si está oculto). `height` es en **filas de 24 px** o `"auto"` (el alto por tipo: sin DOM no hay píxeles). `section` es el id del encabezado; `inferred_section:true` = sección inferida, solo ordena. `reason` dice qué decidió el lugar, el orden y el ancho (`style.mobile.order=2; ancho completo; style.mobile.height=10`, "orden automático de lectura; tarjeta chica: entra a las corridas", "salió de su sección…").
- `slicers: { bar, sheet }` (ids), `warnings` (el lint que toca el layout, con severidad) y `engine_version` (el del motor que dibuja la SPA: mismo `shared/spec-layout`).

**Receta.** 1) `analytics_preview_layout` del tablero tal cual (`mode:"phone"`). 2) Mové con `op:"move" mode:"phone"` (uno por uno; cada uno es un `base_version` nuevo) o escribí `style.mobile` con `op:"update"`. 3) Volvé a `analytics_preview_layout`: el `items` tiene que dar el orden pedido y `warnings` sin avisos que no querías. 4) Repetí con `mode:"tablet"` si hay `tablet_span`. 5) `analytics_check_spec` hasta `valid:true`.

**Volver a automático.** Borrá `order`, `span`, `tablet_span` y `height` de `style.mobile`; `hidden` y `variant` se quitan aparte (son decisiones de contenido).

### 7.12 Filtros cruzados en capas (SDD §5.12, PRs 2.10a–c)

Los filtros cruzados combinan las selecciones de **varios visuales** (capas) y de varios valores dentro de uno. **No hay clave de spec ni cambio de servidor**: es comportamiento de la SPA sobre el mismo canal runtime de R11 (mismas 4 ops, mismos topes). Rige en todo tablero con `interactions` (v1 y v2) y sin selección no cambia ni un píxel. Como autor solo decidís **quién emite** y, en el ledger, **una columna oculta**.

**Quién emite** (`interactions.emit:false` lo apaga en cualquier componente; `interactions.listen:false` hace que no reciba las capas de los demás):

- **`distribution-bar`** (barras, torta, treemap, `bar-list`, tarjetas y matriz) y las `metric` con `metric_type:"distribution"` o `"sum_by_category"`: emiten por default. La matriz emite `field_key` y `group_by`. `kpi`, `measure-card` y series temporales no emiten.
- **`data-table` `source:"rows"`**: la celda de una columna emite si esa columna tiene un campo filtrable, o sea un slicer del `filter_bar` sobre el mismo `field_key` (o es la `style.emit_column`). Un clic en el resto de la fila emite la columna primaria (`emit_row_identity` › `emit_column` › primera columna con slicer).
- **`data-table` ledger** (`output:"rows"`): emite por `query.listen`, ver abajo.
- **Todos emiten solo lo que el motor acepta.** Un campo emite si es un `field_key` de slicer no inerte (sin `native_dataset`, `period_cut` ni fecha), el campo de un emisor del primario o la `emit_column`. Un emisor de **dataset secundario** emite únicamente si su campo también es slicer (o hay un slicer `native_dataset` sobre él): si no, no emite, porque los demás caerían con `invalid_runtime_filters`. Una columna sin slicer no tiene cursor, hover ni botón.

**Cómo se combinan:**

| Gesto | Efecto |
|---|---|
| Clic en un valor | La selección de ese visual pasa a ser ese valor (reemplaza dentro del visual; clic sobre el único valor la quita) |
| Ctrl/⌘/Shift+clic (o Ctrl+Enter) | Suma o quita el valor en la selección **del mismo visual** (OR) |
| Clic en **otro** visual | Agrega una capa: las capas de visuales distintos se combinan con **AND** |

- **Mismo campo en dos fuentes** (dos visuales o un visual y un slicer): se toma la **intersección**. Si queda vacía, gana la capa más reciente y el chip de la otra dice "(sin efecto)".
- El emisor **no se filtra a sí mismo** (sigue mostrando todo, con lo elegido resaltado), pero sí recibe las capas de los demás. "Ver respuestas" recibe todas las capas menos las que su allowlist no admite (avisa "N selecciones no aplican").
- **Matriz:** Ctrl suma en línea (misma fila o columna); en una diagonal se comporta como clic. Un clic en un encabezado elige la fila o columna entera.
- **Topes** (los aplica el cliente antes de escribir; si un gesto los rompe no cambia nada y se anuncia): **20 valores** por selección de un visual, **8 campos** en total (no cuentan `$period`, `$ledger_kind`, `$row_identity` ni los slicers `native_dataset`), payload ≤ 7000 B, una celda de más de 256 caracteres no emite, y un campo `invert:true` o `$row_identity` admite un solo valor.
- **Celular (sin Ctrl):** en un chart el toque abre un popover con "Solo este valor" / "Agregar a la selección" / "Quitar" (44 px); en el `bar-list` el toque filtra directo y la multiselección va por "Ver datos". En tablas en tarjetas el toque reemplaza y el menú de la tabla trae el interruptor "Seleccionar varios".
- **Tabla con ≥ 2 columnas emisoras:** cada celda emisora es un botón (`aria-pressed`) y la fila deja de ser `role="button"` (sigue emitiendo la primaria al clic). Con ≤ 1, el DOM es el de siempre.

**Ledger: la clave `estudiante` y `columns.estudiante.hidden`.** Una tabla ledger emite según su `query.listen` (`field_key` → dimensión). El valor que viaja es la **clave** de la dimensión, no la etiqueta:

| Columna clicada | Emite | Condición |
|---|---|---|
| `estudiante_nombre` o `estudiante` | `{field: <fk con listen[fk]="estudiante">, eq/in, values: [clave]}` | La fila trae `estudiante` (**`estudiante` ∈ `query.columns`**) y `fk` tiene slicer |
| `curso` | ídem con `listen[fk]="curso"` | Un `curso` igual a un `charges[].curso_label` (p. ej. "Inscripción") no emite: no matchea nada |
| `kind` | `$ledger_kind` | Solo si existe el slicer `$ledger_kind` y el valor está en sus `options` |
| `period`, `valor`, `pagado`, `saldo` | nada | `period` es un corte (≤), no una igualdad |

`estudiante_nombre` es solo la etiqueta; **la fila necesita la clave `estudiante` en `query.columns`** y por default el ledger solo trae el nombre. Se puede proyectar si está en `group_by` (lo está por default: `estudiante, kind, curso, period`). Como no querés una columna de claves a la vista, se oculta:

```json
"query": { "source": "ledger", "output": "rows",
           "listen": { "comp-estudiante": "estudiante" },
           "columns": ["estudiante_nombre", "valor", "pagado", "saldo", "estudiante"] },
"style": { "columns": { "estudiante": { "hidden": true } } }
```

`hidden:true` pide la columna y no la dibuja: no cuenta para la regla de "hasta 6 columnas → tarjetas", ni para la columna fija, `card_title`/`card_subtitle` ni el CSV. Con eso un clic en el nombre filtra las tarjetas y las demás tablas por ese estudiante y la tabla emisora queda completa con la fila resaltada.

**El lint que avisa si falta:** `ledger_emit_needs_key_column` (**info**, no bloquea) en `/components/<i>/query/columns` cuando una tabla ledger `output:"rows"` escucha `estudiante` por un slicer aceptado, tiene `estudiante` en `group_by` y no lo proyecta en `columns` (y no apagó `interactions.emit`). Sin la clave la tabla simplemente no emite: es un tablero que "parece andar" y no cruza. Corrélo con `analytics_check_spec`.

**Verificar sin clics:** `analytics_check_spec` para el lint y, para confirmar que el motor acepta lo que emitirá el visual, `analytics_run_widget_query` de otro componente con `runtime_filters:[{field:"<fk>", op:"eq", values:["<clave>"]}]` (R11): si vuelve `invalid_runtime_filters`, el campo no está en la allowlist y ese visual no debería emitirlo.
