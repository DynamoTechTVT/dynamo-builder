---
name: analytics-builder
description: Use when building a dashboard in Dynamo Analytics (analytics-dynamo) via the analytics_* MCP tools (analytics_create_dashboard, analytics_attach_dataset, analytics_set_dashboard_relation, analytics_get_spec_format, analytics_check_spec, analytics_set_dashboard_spec, analytics_edit_component, analytics_run_widget_query, analytics_list_task_template_fields, analytics_grant_dashboard_role_access, etc.) for any Dynamo client/project. Covers the dashboard lifecycle (datasets, relations, spec, engine, access, presence/branding, publication state), 12 creatable component types over 13 query sources (including Forms tasks via source "tasks" and the virtual ledger), how data that Forms writes by itself (M2M loads, scheduled rules, cascades) shows up, the presentation layer (design v2, lint, mobile, layered cross-filters), and the access model (project entitlement plus Forms roles only, through inherited form roles and dashboard- and project-grain role grants). For a zero-context agent.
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
sistematiza este documento (registro central histórico `ops-dynamo/docs/adr/`; los ADR vigentes de analytics viven en
`Contextos/apps/productos/analytics-dynamo/adrs/`, `canonicos/` + `personalizados/`, fuente única):

| ADR central | Qué fija |
|---|---|
| **ADR-0090** | Catálogo de componentes CERRADO: una cara nueva del mismo dato es una `style.variant`, **no** un tipo nuevo |
| **ADR-0151** | El catálogo se parte en **MOTORES** (tipos que el gate SQL discrimina) y **PRESETS** (entradas del drawer); `distribution-pie`/`numeric-stats` dejan de ser tipos |
| **ADR-0089** | Rename parcial `widget`→`component`: el **protocolo DB queda congelado** (`p_widget_id`, `widget_*` en errores) |
| **ADR-0091** | `ComponentPresentation` es título-scoped, no card-scoped |
| **ADR-0023** | Producto en dos capas: consola de transacciones (capa 1) y "PowerBI-en-React" (capa 2) |
| **ADR-0164** | Un form puede tener **N dashboards**; el auto-create find-or-create resuelve siempre el DEFAULT. **Supersede a ADR-0043**, que fijaba lo contrario (1 dashboard ↔ 1 form, N diferido) y está marcado `superseded` en el índice central — citá 0164, no 0043 |
| **ADR-0040** | Net presence: cómputo on-the-fly + configuración **explícita** |
| **ADR-0150** | Modelo de lectura **no realtime**: refresco periódico y la UI declara su frescura — es el ADR detrás del refresco periódico y del envelope `as_of`/`ingested_through` (§1.2 Q9, R5) |
| **ADR-0147** | El canje de `source:"attachment"` vive en el sidecar `server/` de analytics, que firma su propio User Delegation SAS sobre el storage de forms |
| **ADR-0039** | RLS deny-all sin `FORCE` en `analytics.*` |
| **ADR-0019** | Frontera Forms↔Analytics: Forms provee `has_analytics` + handoff; Analytics es dueña del tablero |
| **ADR-0149** | Acceso: herencia de roles de Forms (se LEE, nunca se copia) y grano doble proyecto/dashboard. **Sus grupos propios y el grant a persona se revirtieron** (#4889, migración 503; #4987, migración 561): hoy el acceso es solo por rol de Forms |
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

**Versión de referencia (2026-10-12, `origin/main` = PROD):** analytics-mcp
0.73.0 con forms-mcp 1.52.14 y auth-mcp 1.11.0 en el gateway de PROD (referencia histórica; la vigente es la
de 2026-11-18 más abajo: analytics-mcp 0.105.22 PROD / 0.105.24 QA);
analytics-dynamo `main` 91c298f1, forms-dynamo `main` d3c83444, mcp-dynamo `main`
9abc28a, ops-dynamo `main` 6cde33e y auth-dynamo `main` ef528e6. Si tu ambiente sirve otra versión
(`dynamo_session_status` → `versiones`), lo que cambió entre una y otra lo
confirmás con `analytics_get_spec_format`, no de memoria.

**Actualización 2026-11-03 (ola Sprint 14 C, PROD):** el gateway sirve analytics-mcp **0.105.19** y forms-mcp
1.53.45. Lo nuevo de esta ola está en §3.4
(`inherited_from` y el orden de resolución de `inherited_columns` en `source:"tasks"`) y §4.6 (presencia con la
identidad dentro de un repetidor).

**Actualización 2026-11-18 (auditoría de fábrica S14/S15).** Versiones verificadas en los lockfiles de
`mcp-dynamo`: gateway PROD (`main`) sirve analytics-mcp **0.105.22**; gateway QA (`qa`), **0.105.24**. En el repo
`analytics-dynamo` `main`, `EXPECTED_TOOL_COUNT = 74` (`mcp/src/tools/__tests__/surface.test.ts`): suma 12 tools
de consola TX (antes 3) y 6 de carpetas de tableros. El gateway excluye las mismas 3 que en 0.73.0
(`analytics_session_status` y las 2 `analytics_pbix_*`, `manifest.ts` de `mcp-dynamo`), o sea 71 por aritmética:
**el conteo servido no se midió en vivo**; mídelo en tu sesión (`ToolSearch("analytics_")`). Lo nuevo de esta ola está en §4.9 (consola TX completa,
`include_inactive`, `tx_active`), §4.8 (costo de `analytics_get_dashboard_publish_state`) y el mapa `geo`
(`query.record_load`, §7.13). El resto del documento se corrigió el 2026-11-18 contra `origin/main` de analytics-dynamo
(analytics-mcp 0.105.22 PROD / 0.105.24 QA).

**Regla de oro si algo no calza:** cuando la forma exacta de un pedazo del spec
no esté 100% confirmada, la salida segura es **preguntársela al sistema**, no
inventarla: `analytics_get_spec_format({})` devuelve el JSON-Schema REAL vigente
en tu ambiente más ejemplos, y `analytics_check_spec` valida forma sin escribir
nada. Un spec que "debería andar" pero no pasa el ajv de tu ambiente es un spec
inválido, no un ambiente desactualizado.

---

## 0. Inventario de tools MCP `analytics_*` (74 en el repo, 71 por el gateway por aritmética; medilo en tu sesión)

Cargalas con `ToolSearch({query: "analytics_", max_results: 60})` al empezar.
Antes de escribir nada, `dynamo_session_status({})` te dice contra qué ambiente
corrés (`ambiente`), quién sos, qué permisos tenés en ops/analytics/forms/auth y
qué versión de cada paquete sirve el gateway (`versiones.analytics`).

**Conteo real, medido (analytics-mcp 0.73.0, 2026-10-12):** el repo define **57
tools** (12 readonly + 14 write + 7 authoring + 1 layout + 4 motor + 6
acceso-lectura + 5 acceso-escritura + 3 publicación + 3 consola tx + 2 pbix; lo
fija `EXPECTED_TOOL_COUNT = 57` en `mcp/src/tools/__tests__/surface.test.ts`) y el
gateway sirve **54**: excluye las 2 `analytics_pbix_*` (stdio-only, ADR-0057) y
`analytics_session_status` (reporta el archivo de sesión LOCAL del proceso stdio,
que en el gateway no existe — su reemplazo es `dynamo_session_status`). El
comentario de `mcp/src/tools/index.ts` ("58 tools") y el `CLAUDE.md` y
`mcp-analytics.md` de Contextos ("59 / 56") están desactualizados. **Ojo con la
lista que cachea tu cliente:** puede ir atrás del servidor (el 2026-10-12 el
conector de PROD todavía listaba `analytics_revoke_dashboard_group_access`,
retirada en 0.72.0). Confirmá `dynamo_session_status` → `versiones.analytics` y, si
tu lista no calza, abrí una sesión nueva antes de confiar en ella. **Contá la
superficie real de tu sesión, no la de un doc.**

| Categoría | Tools | Notas |
|---|---|---|
| Dashboard — ciclo de vida (6) | `analytics_create_dashboard`, `analytics_create_additional_dashboard`, `analytics_list_dashboards`, `analytics_set_dashboard_name`, `analytics_move_dashboard`, `analytics_delete_dashboard` | `create_dashboard` es find-or-create del dashboard **DEFAULT** del form; `create_additional_dashboard` SIEMPRE inserta uno nuevo (ADR-0164). `delete_dashboard` es **soft-delete**. |
| Descubrimiento del form (7) | `analytics_list_analytics_forms`, `analytics_get_form_components`, `analytics_get_shared_resource_columns`, `analytics_get_form_metrics`, `analytics_get_field_config`, `analytics_get_field_labels`, `analytics_list_task_template_fields` | `list_analytics_forms` da los forms con `has_analytics=true` del proyecto y si ya tienen dashboard. `get_field_labels` da `{column_labels, option_labels}` de la superficie declarada del spec, sin leer respuestas; `list_task_template_fields` da las claves de herencia de las plantillas de tarea activas para `source:"tasks"` (§3.4). |
| Spec — autoría (8) | `analytics_get_spec_format`, `analytics_generate_spec_draft`, `analytics_check_spec`, `analytics_get_dashboard_spec`, `analytics_set_dashboard_spec`, `analytics_edit_component`, `analytics_delete_dashboard_spec`, `analytics_preview_layout` | `check_spec` es **ajv + lint de estilo, client-side** (§7.9): no valida invariantes server-side ni que los `field_key` existan. `analytics_preview_layout` (≥ 0.40.0, solo lectura) muestra el orden y el ancho mobile de cada componente (§7.11). |
| Datasets y relaciones (7) | `analytics_attach_dataset`, `analytics_detach_dataset`, `analytics_list_datasets`, `analytics_get_dataset_components`, `analytics_set_dashboard_relation`, `analytics_drop_dashboard_relation`, `analytics_list_dashboard_relations` | El alias (`dataset_key`) es lo único que viaja al spec — el `form_id` real **nunca**. |
| Motor de datos (3) | `analytics_preview_widget_query`, `analytics_run_widget_query`, `analytics_get_widget_drill_rows` | Cierran el lazo escribir → validar → **ejecutar**: verificás las cifras sin abrir el browser. |
| Orden y carpetas de tableros (8) | `analytics_get_project_dashboard_sort_mode`, `analytics_set_project_dashboard_sort_mode` (`manual`\|`alphabetical`), `analytics_list_dashboard_folders`, `analytics_create_dashboard_folder`, `analytics_rename_dashboard_folder`, `analytics_move_dashboard_folder`, `analytics_delete_dashboard_folder`, `analytics_set_dashboard_folder` | Orden del proyecto y carpetas de tableros. |
| Presencia (3) | `analytics_set_presence_config`, `analytics_get_dashboard_presence_config`, `analytics_get_dashboard_presence_detail({dashboard_id, limit?, scope?})` | Única fuente `live` (sin drift) del producto. |
| Branding (1) | `analytics_get_dashboard_branding` | **Solo lectura.** El whitelabel es de la organización (ADR-0044); lo único editable por tablero es `spec.theme`. |
| Acceso — lectura (6) | `analytics_list_dashboard_principals`, `analytics_list_dashboard_grantable_roles`, `analytics_list_dashboard_inherited_readers`, `analytics_list_project_dashboards_grants`, `analytics_list_project_member_candidates`, `analytics_list_project_dashboards_grantable_principals` | Las 3 `list_project_*` exigen `analytics.can_admin_project_access` (global-admin, o project-admin con el entitlement); las 3 `list_dashboard_*` exigen admin del dashboard. Un dashboard-admin que no es project/global-admin recibe `forbidden` en las 3 de proyecto. |
| Acceso — escritura (6) | `analytics_grant_dashboard_role_access`, `analytics_revoke_dashboard_role_access`, `analytics_grant_project_dashboards_access`, `analytics_revoke_project_dashboards_access`, `analytics_set_dashboard_inherit_form_roles` (las 5 en `access-write.ts`) y `analytics_revoke_dashboard_access` (en `write.ts`: solo limpia grants directos a persona que quedaron de antes) | El acceso se da **solo por rol de Forms** (#4889, #4987). **Ninguna otorga `admin`**: admin = project-admin, global-admin o un grant directo viejo de nivel admin (R13, R14). `principal_type` de las de proyecto acepta solo `"role"`. |
| Publicación — solo lectura (3) | `analytics_get_dashboard_publish_state`, `analytics_list_dashboard_affected_links`, `analytics_get_dashboard_link_audit` | Publicar/rotar/revocar **no tienen tool a propósito** — ver gaps. |
| Consola de transacciones (12) | `analytics_list_tx_scope`, `analytics_get_org_tx_summary`, `analytics_get_project_tx_summary` (las dos de resumen son legado) · consumo v2: `analytics_get_project_tx_usage`, `analytics_list_tx_usage_rows`, `analytics_list_tx_usage_all`, `analytics_get_tx_plan`, `analytics_list_tx_plans`, `analytics_set_tx_plan`, `analytics_end_tx_plan`, `analytics_close_tx_month`, `analytics_reopen_tx_month` | Capa 1 del producto (ADR-0023): volumen, no tableros. Detalle y gates en §4.9. La tabla de arriba cuenta 3 porque es de 0.73.0. |
| Legacy (1) | `analytics_set_field_config` | **[DEPRECADO]** — falla con `legacy_field_config_retired` si el dashboard ya tiene spec. |

**Gaps conocidos de superficie MCP** (no inventar workarounds — avisar al
usuario y, si hace falta, que lo resuelva un humano desde la UI):

- **Publicar / rotar / revocar un link público** (`publish_dashboard_link`,
  `rotate_dashboard_link`, `revoke_dashboard_link`) — `exempt` a propósito en
  `mcp/src/surface-catalog.ts`: exponer datos a internet **sin sesión** es
  control plane, acto humano con doble acknowledgment (`p_identity_ack`,
  `p_dataset_ack`), kill-switch cerrado por default (ADR-0148). Vos podés
  **leer** el estado (`analytics_get_dashboard_publish_state`) y auditarlo, nada
  más. No ofrezcas publicar; ofrecé dejarlo listo para que un humano publique.
- **Las 9 RPCs `get_public_*`** (el camino por token de link) no se exponen: el
  MCP actúa siempre como el usuario (ADR-0041), y esas son el único camino del
  producto que no pasa por RLS por usuario.
- **`analytics.console_config` (`org_rollup_enabled`)** — sin tool. (La supresión
  por `min_cell` se retiró el 2026-08-07: un link público sirve exactamente las
  cifras del tablero autenticado; pedir `min_cell > 0` da `min_cell_retired`.)
- **Reordenar libremente** un dashboard: solo `analytics_move_dashboard` un
  puesto arriba/abajo (carpetas y modo de orden: tabla de §0).
- **Whitelabel de la organización** (logos, colores, símbolo) — solo lectura por
  acá; se administra en su dominio.
- **Los `analytics_pbix_*`** (extraer un PBIX y proponer un spec) existen pero
  son **stdio-only** (ADR-0057): por el gateway no están.
- **Deshacer un `analytics_delete_dashboard`** — no hay tool inversa a propósito.
- **`query.group_by` (matriz, ADR-0168), `count_field_key` y `resolve_label`**
  son **MCP-only** en v1: el drawer y el panel de propiedades de la UI no los
  ofrecen. Un tablero que los use solo se puede editar desde acá.
- **Tools retiradas que no tenés que llamar** (no existen ni en el código ni en
  el gateway): `analytics_grant_dashboard_access`,
  `analytics_invite_dashboard_by_email`, las 7 de grupos propios
  (`analytics_list_dashboard_access_groups`,
  `analytics_list_dashboard_access_group_members`,
  `analytics_create_dashboard_access_group`,
  `analytics_update_dashboard_access_group`,
  `analytics_delete_dashboard_access_group`,
  `analytics_add_dashboard_access_group_member`,
  `analytics_remove_dashboard_access_group_member`) y
  `analytics_grant_dashboard_group_access` (retiradas en 0.24.0, #4889), y
  `analytics_revoke_dashboard_group_access` (0.72.0, #4987, migración 561). Si tu
  cliente todavía las lista, es una lista vieja.
- **Lo que `source:"tasks"` no expone de una tarea:** el título, la descripción,
  la fecha de inicio, el responsable cuando es un usuario del proyecto
  (`assigned_to`) ni los miembros de un grupo de tareas (§3.4, "Límites"). Para
  operar o leer tareas una por una: `forms_list_tasks`, en Forms.
- **`$source_key` de una carga máquina a máquina:** ninguna tool escribe
  `analytics.response_source_keys` (§4.11).

**⚠️ Las operaciones que destruyen algo, y qué tan reversibles son:**

| Tool | Qué hace | Reversible |
|---|---|---|
| `analytics_delete_dashboard` | **Soft-delete** (`is_active=false`). Desaparece de toda lectura al instante; la auditoría de quién borró sobrevive (`analytics.dashboard_model_audit`) | **No por MCP** |
| `analytics_delete_dashboard_spec` | "Restablecer diseño": borra el spec vigente, el tablero vuelve al tablero automático (spec v2 armado en memoria, §1.3). **No** borra `dashboard_spec_history` | Reescribiendo el spec (`base_version:0`) |
| `analytics_detach_dataset` | Quita un dataset secundario. **El `dataset_key` queda quemado**: no se puede reusar en un attach posterior de ese dashboard | No |
| `analytics_drop_dashboard_relation` | Retira una relación. **El `relation_key` queda quemado** igual | No |
| `analytics_set_dashboard_inherit_form_roles({value:false})` | Puede sacarle el acceso a gente, y **tumbar links públicos vivos** (recalcula el `dataset_fingerprint`) | Volviendo a `true`, pero los links caídos no resucitan |
| `analytics_revoke_dashboard_access` | Borra un grant directo VIEJO a persona (ya no se pueden crear). Si la persona sigue entrando por otro camino, solo lo avisa con un NOTICE que el MCP no muestra: devuelve `{status:"ok"}` igual | No (el grant a persona ya no existe) |

Ninguna se llama "por las dudas" ni como limpieza. Antes de
`analytics_detach_dataset`, `analytics_drop_dashboard_relation`,
`analytics_set_dashboard_inherit_form_roles` o `analytics_revoke_dashboard_access`,
**leé primero**: `analytics_list_dashboard_principals`,
`analytics_list_dashboard_inherited_readers`,
`analytics_list_dashboard_affected_links`.

**Reintentos.** Por el gateway, toda tool de escritura acepta un `idempotency_key`
opcional (16–128 caracteres de `A-Za-z0-9._:-`, p. ej. un UUID por intento
lógico): repetir la llamada con la misma llave y el mismo input dentro de 24 h
devuelve el resultado registrado sin re-ejecutar. Usala siempre en
`analytics_create_dashboard`/`analytics_create_additional_dashboard` (sin llave, un
reintento de `create_additional` crea un dashboard duplicado) y en escrituras de
spec o de acceso. Un error de red en una escritura no prueba que no se aplicó:
releé el recurso antes de reintentar sin llave.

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
supiste qué `query` pedirle al motor. Por eso §3.2 (las 13 fuentes) importa más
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
   fila a fila, de tareas de un acta (§3.4) o de presencia en vivo?** Cada uno
   es una FUENTE distinta y tiene topes distintos (§3.2).
7. **¿Quién tiene que verlo, y quién NO?** Hay cinco caminos visibles (§4.7:
   project-admin, herencia del form, rol a grano dashboard, rol a grano proyecto y
   grants directos viejos) y todos pasan por roles de Forms o por ser admin. "El
   que administra el proyecto" no es el mismo conjunto que "el que ve el
   tablero".
8. **¿Va a ser público (link sin sesión)?** Entonces hay decisiones de identidad
   que un agente no toma: cambia el diseño del spec (las superficies de
   identidad), y publicar es acto humano (§4.8).
9. **¿Cuánta frescura necesita?** El producto **no es tiempo real por diseño**
   (ADR-0150: refresco periódico, la UI declara su frescura): normalizador cada 5
   min y TTL del motor de 300 s. Con el motor por versiones encendido no hay TTL
   por componente. Si está apagado, `freshness.cached` todavía fija el TTL de ese
   componente (§3.2). La latencia de punta a punta no está medida: leé
   `as_of` e `ingested_through` para saber cuánto atrasa una cifra. Si el pedido
   dice "en vivo", la única fuente realmente fresca es `presence` (ADR-0040).

**No adivines el form primario, el `dataset_key`, ni a quién le llega el
acceso.** Un dataset mal adjuntado quema el alias para siempre (§0) y un grant
de grano proyecto alcanza dashboards que todavía no existen.

### 1.3 Las 4 formas de que exista un tablero — cuándo usar cada una

| Forma | Cómo | Cuándo |
|---|---|---|
| **Sin spec (tablero automático)** | `analytics_create_dashboard` y nada más | La SPA lo dibuja con un spec v2 armado **en memoria** (nunca escrito en la DB): la grilla de las métricas visibles del form o, con presence configurada, la réplica de presencia. Sin filtros ni cross-filter. Es el piso, no un entregable. Cualquier pedido real termina con spec. |
| **Draft generado** | `analytics_generate_spec_draft` → revisar → `analytics_set_dashboard_spec` | Punto de partida honesto: arma header + bloque de presencia (si está configurada) + un componente por `field_key` visible, 3 por fila. **No escribe nada** por sí solo. Sale siempre en diseño v2, con o sin presence (§7.1). |
| **Spec autoral** | `analytics_get_spec_format` → diseñar → `analytics_check_spec` → `analytics_preview_widget_query` → `analytics_set_dashboard_spec` | El camino normal para un tablero de verdad. Es el 90% de esta skill. |
| **Réplica de un PBIX** | `analytics_pbix_*` (**stdio-only**, ADR-0057) | Migrar un informe Power BI existente. Por el gateway no está disponible: si el pedido es ese, avisá que necesita una sesión stdio del MCP. Su `proposed_spec` sale con tipos legacy y `components` con `spec_version` "1.0"/"1.1": antes de escribirlo, pasalo a `"2.0"` y reemplazá los legacy según R10. |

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
| `1.2` | Modelo de datos: `query.dataset` (alias), `source:"calc"` con `operands`/`expr`, `agg:"avg"` en operandos de calc, `source:"rows"` + tipo `data-table`, timeseries multi-serie + tipo `column-chart`, `group_by` (matriz), `column_by` (matriz de suma, #19058), `source:"tasks"` (§3.4) |
| `1.3` | Hereda 1.2 y suma tipo `map` con `source:"geo"`, y `source:"attachment"` para `image` ligada. **El `description` del root solo nombra esas dos capacidades, pero otras claves gatean en `"1.3"` también:** `source:"ledger"` (§3.2), `metric.union` (≤ 3 datasets; con él `union[].sign`, y el mismo alias en dos miembros solo con `sum_by_category` y tupla `(dataset, field_key, group_by, column_by)` distinta — §4.12) y, del `filter_bar`, `slicers[].hidden` e `invert` (mig. 310), `compose` y `control:"year_dropdown"` (335), `control:"date_hierarchy"` (385), `relation_filter` (473), `native_dataset` (488), `period_cut` con `periods`/`period_modes`, `dataset_const`/`dataset_no_equivalent` (517/518) y `weekday_map` (554). No se inventó un `"1.4"` a propósito. Si vas a usar una de esas claves, confirmala con `analytics_get_spec_format` antes de escribirla |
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
`{page, has_more}` con `source:"rows"` o `"tasks"`). `from_cache:true` **es normal, no
un error**. `as_of` dice cuándo se calculó; `ingested_through`, hasta qué momento
habían entrado datos. Si el usuario dice "el número está viejo", la respuesta
sale de esos dos campos, no de suponer.

`data` cambia de forma según la fuente: `Record<string,number>` para
`distribution`; `{value}` para agregados escalares; `{sum,count,value}` para
`metric_type:"avg"` (el trío, migración 160); `{series,bucket,truncated}` para
timeseries mono-serie y `series_set` para multi-serie; `{value,numerator,
denominator,divide_by_zero}` para `measure`; filas para `rows` y `tasks`. **Un lector que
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
- Un componente con `dataset` **no escucha el `filter_bar` por default** (D-12,
  fail-closed). Para que un slicer lo alcance, declaralo en el slicer:
  `dataset_map` (`{<alias>: <field_key homólogo>}`), `relation_filter` (el campo
  vive solo en el secundario y se traduce por una relación declarada),
  `native_dataset` (el filtro se aplica solo a los componentes de ese alias),
  `dataset_const`/`dataset_no_equivalent` (cobertura explícita) o `weekday_map`.
  Regla R-DM1: o todos los slicers filtrables declaran la cobertura de un alias, o
  ninguno. Un emisor de dataset secundario emite cross-filter solo si su campo
  también es slicer (§7.12).

Para saber qué `field_key` podés referenciar de un dataset secundario:
`analytics_get_dataset_components({dashboard_id, dataset_key})` — la contraparte
de `analytics_get_form_components`, que solo mira el primario.

### R7 — Una relación se declara con cardinalidad y se verifica contra los datos VIVOS — [accionable]

`analytics_set_dashboard_relation({dashboard_id, relation_key, left_dataset,
left_field_key, right_dataset, right_field_key, cardinality})` declara el join
entre DOS datasets del mismo dashboard. A diferencia de `dataset_key`, acá
**`"primary"` SÍ se acepta** (es el nombre de un dataset, no del namespace del
spec) — son namespaces distintos, no lo confundas.

`cardinality` (`one_to_many | many_to_one | one_to_one | many_to_many`) es **obligatoria y se
verifica contra los datos reales** (`analytics.assert_relation_cardinality`; en `many_to_many` no se verifica unicidad):

- `multivalued_field_not_allowed` — un campo multivaluado en cualquier lado.
- `join_budget_exceeded` — más de 50.000 llaves distintas por lado.

`rows.related_columns[]` exige `reduce` (`latest|first|min|max|count`; `latest`/`first` exigen `order_by`) desde cualquiera de los dos lados de una `many_to_many`, y también desde el lado "uno" de una `one_to_many` o `many_to_one`; sin `reduce` da `unsafe_relation_direction`.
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

### R9 — El `type` del componente y el `source` de su query son ejes distintos, con reglas duras — [accionable]

Enforced en `analytics.validate_dashboard_spec` (el ajv no las atrapa todas):

| Tipo | Fuentes que acepta | Fuentes que solo van en ese tipo |
|---|---|---|
| `data-table` | `rows`, `tasks`, `ledger` (`output:"rows"`) | `rows` |
| `measure-card` | `measure`, `calc`, `ledger` (`output:"measure"`) | `calc` |
| `column-chart` | `timeseries`, o `metric` con `metric_type:"series_by_category"`, o `tasks` con `output:"series"` | — |
| `line-chart` / `area-chart` | `timeseries`, o `tasks` con `output:"series"` | — |
| `map` | `geo` | `geo` |
| `image` | `none` o `attachment` | `attachment` |

`ledger` solo va en `data-table` o `measure-card` y exige `spec_version` ≥ 1.3.
Una medida calculada (`calc`) no va en `kpi`: el gate la acepta solo en
`measure-card`. Versiones mínimas por tipo: `line-chart`/`area-chart`/
`measure-card` 1.1; `data-table`/`column-chart` 1.2; `map` 1.3. Elegir el tipo
antes de elegir la fuente es la forma más común de escribir un spec que no pasa
el gate.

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

La allowlist de campos filtrables en runtime **se deriva del spec guardado**,
nunca del payload del cliente. La forman: los `field_key` de los slicers no
inertes del `filter_bar` (los `native_dataset`, `period_cut` y `$ledger_kind` van
por canales propios); los campos del primario que resuelven los `relation_filter`;
y, solo de componentes **sin** `dataset`, los campos que emiten: el `field_key` de
un `metric` `distribution`, el `group_by` de `distribution`/`sum_by_category`, la
`style.emit_column` de una `data-table` `rows` si está proyectada en `columns`, el
`query.place.field_key` de un `geo` con `emit:true` y el campo del único filtro
`eq` de cada serie de un `timeseries` con `emit:true`. Un componente con
`dataset` secundario no suma nada (D-12), y el ledger tiene su propio canal
(`query.listen`, §7.12). Si el pedido dice "que se pueda filtrar por sede", no
alcanza con que el campo exista en el form: hay que declararlo como slicer en
`filter_bar` o tener un componente que lo emita. Si no, el filtro se rechaza con
`invalid_runtime_filters`.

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
| `time_range.last_days` / `next_days` | 1..3660 cada uno (`next_days` exige `date_field`) |
| Buckets de una serie | 4000 (era 400 hasta la migración 385); `truncated:true` si se pasa |
| Series de un timeseries multi-serie | 1..4 |
| Operandos de un `calc` | 1..16, profundidad de `expr` ≤ 4, nodos ≤ 32, pares (dataset, field_key) ≤ 8 |
| Slicers del `filter_bar` | 1..6 |
| `drill.columns` / `drill.page_size` | ≤ 12 / ≤ 500 |
| `rows.columns` / `rows.limit` | 1..12 / cap 2000 por página, páginas 0..99 |
| Presupuesto de filas | 2.000.000 por (form, campo) en el rango de `created_at`, configurable con el GUC `analytics.row_budget` (`row_budget_exceeded`) |
| Variantes runtime distintas de un componente por hora | 40 (`widget_query_budget_exceeded`) |
| `analytics_get_widget_drill_rows.limit` | **obligatorio**, 1..500 |
| `analytics_get_dashboard_link_audit.limit` | 1..1000 (default 200) |
| Tamaño del spec | ≤ 128 KB (el lint avisa `spec_size_large` desde 100 KB) |
| `tasks`: `columns` / `inherited_columns` / `group_by` / `filters` / `limit` | 1..12 / ≤ 8 / 1..4 / ≤ 8 / 1..2000 (default 100) |
| `geo.max_points` | 1..5000 (default 500) |
| Tiempo por consulta del motor | `statement_timeout` 3000 ms |

**Regla de contexto:** `limit` de drill no tiene default a propósito. Elegí el
número más chico que conteste tu pregunta (20–50 para inspeccionar; 500 solo
para exportar). Devolverle miles de filas crudas a un agente no responde nada:
cuesta contexto y tapa la respuesta.

### R13 — El default del acceso es DENY, y "tener la app" no es "ver el tablero" — [accionable]

Tres capas aditivas, todas server-side, ninguna sustituto de otra:

1. **Entitlement de proyecto** — `can_use_app_in_project('analytics', project)`
   (ADR-0035). Sin esto no hay nada. Se administra en **auth**, no acá (tools de
   auth: `auth_set_project_app` habilita la app en el proyecto, solo
   global-admin; `auth_set_app_access` la da por usuario, global o project
   admin).
2. **Rol sobre el dashboard** — `viewer | contributor | admin`, resuelto por
   `analytics.dashboard_role(dash, auth.uid())`. `admin` = project-admin,
   global-admin o un grant directo VIEJO a persona de nivel admin (ya no se puede
   crear; se limpia con `analytics_revoke_dashboard_access`). **`contributor` por
   rol no habilita nada más que `viewer`**: toda escritura de autoría exige
   `admin`. Por MCP mandá `viewer` o `contributor`: `editor` y `analyst` son
   alias de entrada que existen solo en la DB.
3. **RLS por usuario** en `analytics.*` (deny-all, ADR-0039).

**No existe el default implícito "quien tiene la app ve todos los dashboards del
proyecto"** — eso sería una allowlist con el default invertido, exactamente la
clase de defecto que esta organización ya cometió. Un grant de proyecto es una
**fila explícita**, con nivel, `granted_by`, `granted_at`, revocable y auditable
(ADR-0149).

### R14 — Ninguna tool otorga `admin` — [accionable]

`analytics_grant_project_dashboards_access` y `analytics_grant_dashboard_role_access`
toman `level ∈ {viewer, contributor}` y rechazan `admin` con un error propio
(`project_grant_admin_not_allowed`, `role_grant_admin_not_allowed`). **No existe
grant a persona:** `analytics_grant_dashboard_access` y
`analytics_invite_dashboard_by_email` se retiraron (#4889). Para ser admin de un
dashboard hay que ser project-admin (`auth_add_project_member` con `is_admin:true`,
que solo puede hacer un global-admin) o global-admin. Los grants directos a
persona que quedaron de antes de #4889 siguen contando, con su nivel, en
`analytics.dashboard_role`.

Publicar (`can_publish_dashboard`) lo puede un global-admin, un project-admin o
quien conserve un grant directo viejo ≥ `contributor`; un grant por rol no
habilita publicar. La razón del tope: el trigger de Forms
`public.insert_user_roles_for_proyect_admin` auto-inscribe a todos los
project-admins en cada rol nuevo, así que un grant por rol que llegara a `admin`
repartiría poder sin que Analytics se entere.

### R15 — Revocar UN camino no saca el acceso: hay cinco visibles — [accionable]

`analytics_list_dashboard_principals` es la única tool que te dice **por qué
camino** entra cada persona (`origin`): `"project_admin"`, `"form_roles"`
(herencia de Forms), `"role:<nombre>"` (rol a grano dashboard),
`"project:role:<nombre>"` (rol a grano proyecto) y `"user"` (grant directo
**viejo**: ya no se puede crear, se limpia con `analytics_revoke_dashboard_access`).
Los global-admins no se listan. Los orígenes `group:*`, `project:user` y
`project:group:*` desaparecieron con la migración 561. Una persona aparece
**varias veces** si entra por varios caminos, con `effective_level` = el máximo.

**Regla:** toda revocación bien hecha empieza leyendo ese mapa y termina
releyéndolo (también `analytics_list_project_dashboards_grants`).
`analytics_revoke_dashboard_access` avisa los caminos restantes solo con un
NOTICE que el MCP no muestra (devuelve `{status:"ok"}`). Si entra por
`form_roles`, el switch es `analytics_set_dashboard_inherit_form_roles` o quitar
el rol del form en Forms (`forms_set_form_role`), no la revocación del grant.

### R16 — El único agrupador es el rol de Forms; Analytics no tiene grupos propios — [informativo]

Los roles de Forms se **LEEN** de `public.roles` en el momento de la pregunta:
sin job, sin tabla espejo, sin drift. Se crean y se asignan en Forms:
`forms_create_project_role`, `forms_set_user_role` (membresía) y
`forms_set_form_role` (rol ↔ form, que alimenta la herencia). Los grupos propios
de Analytics (`analytics.access_groups`) se retiraron (#4889) y se dropearon con
sus tablas (#4987, migración 561): no hay forma de crearlos.

Ninguna tool de acá da de alta usuarios ni da entitlement: eso es auth
(`auth_add_project_member`, `auth_set_project_app`, `auth_set_app_access`).
`analytics_list_project_member_candidates` sirve para saber quién es
project-admin, no para otorgar. Borrar un rol en Forms
(`forms_delete_project_role`) borra en cascada sus grants de dashboards, sin
aviso.

---

## 3. Catálogo — 12 motores y 13 fuentes

### 3.1 Los 12 tipos creables (`COMPONENT_TYPES`)

Todo componente comparte: `id` (único; los ids **nuevos** tienen que cumplir
`^[a-z0-9][a-z0-9-]*$`: minúsculas, dígitos y `-`, p. ej. `"w-kpi01"`; los ya
guardados se conservan), `type`, `layout {x,y,w,h}` y `query`; opcionales `title`
(null = el default es_CO del tipo), `style` (objeto libre a nivel de schema — el
shape fino lo cura el panel de propiedades), `interactions` y `freshness` (no lo
escribas, ver abajo).

| Tipo | Qué dibuja | Tamaño default (drawer) |
|---|---|---|
| `header` | Logo de la organización + nombre del dashboard + filtros | 24 × 4 |
| `kpi` | UN número (conteo/suma/promedio…). `style.variant:"stats"` = trío sum/count/avg | 6 × 5 |
| `distribution-bar` | Distribución de valores de un campo. `style.variant`: `bar` (default), `cards`, `pie`, `treemap`, `matrix` | 8 × 7 |
| `line-chart` / `area-chart` | Serie temporal (línea / área) | 12 × 9 |
| `column-chart` | Serie temporal en columnas agrupadas (soporta multi-serie) | 12 × 9 |
| `measure-card` | Razón o porcentaje del total, a partir de dos agregaciones | 7 × 6 |
| `data-table` | Tabla de filas: del formulario (`source:"rows"`), de tareas (`source:"tasks"`, §3.4) o de la cartera (`source:"ledger"`, `output:"rows"`) | 24 × 9 |
| `detail-table` | Últimos movimientos de presencia | 17 × 9 |
| `map` | Puntos georreferenciados agrupados por coordenada, **sin mapa de fondo** (cero red saliente) | 7 × 8 |
| `text` | Bloque de texto libre | 8 × 4 |
| `image` | Imagen desde URL https, o adjunto ligado (`source:"attachment"`) | 8 × 6 |

**Presets del drawer que NO son tipos** (ADR-0151): `distribution-pie` y
`treemap` (= `distribution-bar` + `variant`), `numeric-stats` (= `kpi` +
`variant:"stats"` + `agg:"avg"`). `matrix` no tiene preset porque exige
`query.group_by`, que es MCP-only (§0) — un preset en el drawer crearía un
control visible que no hace nada.

### 3.2 Las 13 fuentes (`query.source`) — el eje que de verdad importa

| `source` | Devuelve | Versión | Claves |
|---|---|---|---|
| `branding` | Identidad visual de la org | 1.0 | solo `source` |
| `none` | Nada (componentes decorativos: `text`, `image` estática) | 1.0 | solo `source` |
| `presence` | Presencia neta, **siempre fresca** | 1.0 | `field: total_in \| by_type \| by_place` |
| `presence_detail` | Últimos movimientos | 1.0 | `limit` (1..500), `scope?: "recent"\|"inside"` (`inside`: quién está adentro, una fila por persona, ignora `limit`, tope 5000) |
| `metric` | Agregado sobre un campo | 1.0/1.1 | `field_key`, `metric_type`, + `filters`, `time_range`, `date_field` (fecha de negocio), `dataset`, `union` (≤ 3 datasets, 1.3; por miembro `sign` y `column_by`), `count_field_key`, `resolve_label`, `group_by`, `column_by` (matriz de suma: solo `sum_by_category` + `group_by`, §4.12), `compare_field_key`, `sparkline`, `companions` |
| `timeseries` | Serie(s) temporal(es) | 1.1 / 1.2 multi | `field_key`+`agg` (mono) **o** `series[]` (1..4), `bucket`, `time_range` obligatorio, `date_field`, `timezone`, `filters`, `dataset` |
| `measure` | Ratio / porcentaje del total | 1.1 | `measure_type`, `numerator`, `denominator`, `format`, `time_range`, `date_field`, `dataset` |
| `calc` | Medida calculada sobre 1..16 operandos (solo en `measure-card`) | 1.2 | `operands`, `expr` (AST), `display`, `format`, `time_range`, `date_field` |
| `rows` | **Proyección fila a fila** (no agrega) | 1.2 | `columns` (1..12), `order_by`, `order`, `limit`, `distinct`, `item_grain`, `resolve_columns`, `extract_columns`, `related_columns`, `attachment_presence` |
| `geo` | Puntos agregados por coordenada truncada | 1.3 | `field_key` (derivado `.lat`/`.lng`), `precision`, `tooltip`, `max_points` |
| `attachment` | **Un grant de un solo uso** de un adjunto (nunca una URL) | 1.3 | `field_key` (id BASE, nunca `.files.N`), `pick: latest\|first\|exact`, `file_index` |
| `tasks` | **Tareas de Forms** con campos del acta resueltos por fila (§3.4) | 1.2 | `columns` (1..12), `inherited_columns` (≤ 8), `group_by` (1..4), `filters` (≤ 8), `limit`, `order`, `order_by` (`$created_at` \| `$due_date`), `output`, `date_field`, `bucket`, `time_range` (§3.4) |
| `ledger` | Cartera **virtual** de cargos y abonos compilada al leer (salida `rows` en `data-table` o `measure` en `measure-card`) | 1.3 | `master`, `charges` (1..4), `payments`, `listen` (0..3), `honor_cut`, `output`, `measure` (`valor`\|`pagado`\|`saldo`\|`sin_mes_*`), `group_by` (prefijos de `[estudiante,kind,curso,period]`), `order_by` (`default`\|`saldo_desc`), `kinds_out`, `no_charge_label`. Forma exacta: `get_spec_format` → `v13_ledger_source`. Nunca se sirve por link público |

**Dos precisiones de `rows` y `metric` que el schema enforcea y es fácil errar:**

- **`rows.order_by` NO nombra una columna del formulario.** Es un vocabulario
  CERRADO de dos claves de sistema: `"$created_at"` (default) y `"$source_key"`.
  El sentido va aparte, en `order ∈ asc|desc`. No hay forma de ordenar una
  `data-table` por un `field_key`.
- **`metric.group_by` (la matriz, ADR-0168) tiene 4 restricciones**, todas en el
  `superRefine` del zod y espejadas server-side: exige `metric_type` ∈
  `distribution | sum_by_category`; tiene que ser **distinto** de `field_key`; y
  es **mutuamente excluyente** con `count_field_key`, con `resolve_label` y con
  `dataset`. La matriz cross-dataset existe **solo** como `union` de
  `sum_by_category` con `column_by` (el saldo de inventario, §4.12). Al revés,
  `metric_type:"sum_by_category"` **exige** `group_by` — sin él nada lo
  distinguiría de `sum`.
- **`metric.column_by` (matriz de suma, #19058)**: segunda dimensión de
  `sum_by_category`, payload `{"<group_by>": {"<column_by>": total}}`. Tiene que
  ser distinto de `group_by` y de `field_key`; es excluyente con
  `count_field_key`, `resolve_label`, `compare_field_key`, `group_resource`,
  `dataset`, `sparkline`, `companions` y los campos `$dim:`; y los tres campos van
  al mismo grano (respuesta, o el **mismo** repetidor). `sum_by_category` con
  `field_key` y `group_by` del mismo repetidor suma al grano ítem (con o sin
  `column_by`); `avg_by_category` y `series_by_category` ahí siguen rechazados con
  `group_by_repeater_requires_distribution`.

`metric_type` ∈ `distribution | avg | count | sum | median | median_upper | min |
max | sum_by_category | avg_by_category`, más `series_by_category` (solo en
`column-chart`: 2..4 series `{key, field_key, agg: "avg"|"sum", label?, filters?}`
con `group_by`, sin `field_key` de nivel superior, sin `union`, `dataset`,
`sparkline` ni `companions`; no emite cross-filter). `agg` de timeseries ∈
`count | sum | avg | min | max | median`; `agg` de un operando de `calc` ∈
`count | sum | avg | count_distinct` (`count_distinct` excluye vacíos y sobre un conjunto vacío vale 0; `metric_type` también lo admite). `bucket` ∈ `day | week |
month | year`.

**`time_range`** tiene cuatro formas excluyentes: `{last_days}` (1..3660), `{calendar: "this_month"|"last_month"|"this_year"}` (mes o año calendario entero de Bogotá; incluye fechas futuras del período; vale con o sin `date_field`),
`{next_days}` (1..3660, ventana [hoy, hoy+N] en días de Bogotá, para agendas;
exige `date_field` real) y `{from, to}`. Por default compila sobre la fecha de
envío; con `query.date_field` (un campo `date` del form) compila sobre la fecha
del negocio, y entonces `last_days` incluye fechas futuras.

**Claves que no están en las tablas** (forma exacta: `analytics_get_spec_format`): `computed_dimensions` en la raíz (pseudo-columna `$dim:<id>` en `rows`); `latest_by` en `rows` y `geo` (último registro por entidad, se elige después de filtrar); `group_resource` y `date_diff` en `metric` (`date_diff` también en `related_columns`); `rows.related_columns[].reduce`; `tasks.inherited_columns[].resolve` (imprime la etiqueta del recurso o el nombre en vez del valor crudo).

**Slicers que cruzan datasets o páginas:** `dataset_map`/`dataset_no_equivalent`/
`dataset_const` (cobertura por alias), `relation_filter`, `native_dataset`,
`weekday_map`; `period_cut` con `periods` y `period_modes`
(`"cumulative"`/`"month"`); `cross_page` (el valor se comparte entre tableros del
proyecto que declaran el mismo `concept`, catálogo cerrado). La forma exacta está
en `analytics_get_spec_format`.

**`freshness`** es **opcional** desde la migración 549. La intención de producto
es un único ciclo de refresco de 5 minutos por tablero (TTL del motor 300 s), y
con el motor por versiones encendido (`analytics.engine_config.version_engine`) el
campo no tiene efecto. Con ese flag apagado, `{mode:"cached", ttl_seconds:N}`
todavía fija el TTL de la caché del servidor para ese componente (hasta 86400 s).
Si lo escribís, su forma se valida igual (`live` \| `cached` con `ttl_seconds`
30..86400 \| `precomputed`), y un `ttl_seconds` da el warning
`freshness_ttl_no_effect` (no cuenta para E8). En componentes nuevos, no lo
escribas.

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
      "style": {}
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
  "style": {}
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
  "style": {}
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
  "style": { "accent": "cyan" }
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

Y por componente, `"interactions": { "emit": true, "listen": true }`. Quién emite
(#7491): `metric` con `distribution`/`sum_by_category` emite por default y otro
`metric_type` necesita `emit:true` (y el servidor solo acepta el campo que emite si
además es slicer); `timeseries` necesita `emit:true` y la serie tiene que estar
definida por exactamente 1 filtro `eq` de 1 valor, sin `dataset`; `geo` necesita
`emit:true` + `query.place` + `tooltip.field_key` igual a `place.field_key`; `rows`
emite por `style.emit_column` y `emit:false` lo apaga; el ledger emite por
`query.listen` (§7.12). El resto ignora la clave. `listen` es `true` por default.

### 3.4 Tareas de Forms como fuente: `query.source:"tasks"`

Analytics puede mostrar las **tareas** que Forms genera desde un acta (plantillas
de tarea, `forms_create_task_template`), con los campos del acta resueltos por
fila. Es la única fuente que **no es un formulario**: lee las vistas de Forms
`public.tasks_analytics_read` y `public.task_templates_analytics_read` (migración
494) y busca los campos "heredados" en las respuestas normalizadas del acta.
`public.tasks` no tiene esos valores copiados. Lee **tareas**, no respuestas: para
las respuestas del propio acta usá `rows`.

**Cuándo:** "compromisos abiertos con su cliente y sede", "tareas vencidas por rol
responsable", "tareas por estado y zona". Para operar tareas una por una (listar,
completar) no es acá: eso es `forms_list_tasks` / `forms_submit_task_response`.

**Paso a paso**

1. `analytics_list_task_template_fields({ project_id })` → filas
   `{template_id, source_form_id, target_form_id, target_field_id, source_field_id, is_editable}`
   de las plantillas **activas**. Solo metadatos; sin permiso devuelve cero filas
   (sin oráculo). El `target_field_id` es la **clave** de `inheritance_mapping` (el
   `field_id` del componente en el form DESTINO de la tarea), **no** un nombre
   semántico ni el `source_field_id`. Dos plantillas pueden mapear el mismo target
   a campos distintos: por eso la respuesta trae una fila por (plantilla, target).
2. El dashboard tiene que estar sobre el **form del acta** (el `source_form_id` de
   la plantilla) como primario, o tenerlo adjunto como dataset. El motor solo
   devuelve tareas cuyo `source_form_id` está entre los forms del dashboard: un
   tablero de otro form del mismo proyecto **no ve** esas tareas.
3. Un componente `type:"data-table"` con `query.source:"tasks"` y `spec_version`
   ≥ `"1.2"` (escribí `"2.0"`). `tasks` tiene `output` opcional: `rows` (default, `data-table`), `count` (`kpi`),
   `distribution` (`distribution-bar`, `group_by` de exactamente 1) y `series` (`line`/`area`/`column-chart`;
   exige `date_field` ∈ `created_at|completed_at|due_date`, `bucket` y `time_range`). No acepta `dataset`,
   y `time_range` solo vale con `series`. **No consume** el cupo de datasets ni el de
   relaciones.
4. Verificá con `analytics_run_widget_query` (o antes, con
   `analytics_preview_widget_query` y `spec_version:"2.0"`, que exige admin).
   Ejemplo completo y válido: `analytics_get_spec_format` → `v12_tasks_source`.

**Contrato del `query`**

| Clave | Regla |
|---|---|
| `columns` | 1..12 únicas. Cada una es: una columna propia del vocabulario cerrado `task_id`, `status`, `priority`, `due_date`, `created_at`, `completed_at`, `is_overdue`, `assigned_email`, `assigned_role`, `source_form_id`, `template_id`, `assigned_user`, `source_form_title`, `template_title`; un alias de `inherited_columns[].as`; o `count` (solo con `group_by`). Cualquier otro token es `invalid_spec`. |
| `inherited_columns` | ≤ 8 `{as, target_field_id}`. `as` no puede chocar con una columna propia ni con `count`. Cada alias se resuelve **en orden** (analytics #14780, PROD 2026-11-03, analytics-mcp 0.105.19): (1) la respuesta propia de la tarea; (2) la versión activa del mismo registro de origen (PK lógica); (3) la respuesta de origen aunque esté inactiva. El paso 1 se enciende cuando forms proyecte `form_response_id` (#14816); mientras tanto rigen 2 y 3. Las tareas cerradas ya no pierden sus columnas heredadas. |
| `inherited_from` | Columna propia nueva: de dónde salió el valor heredado de la fila, `"task_response"` \| `"origin_active"` \| `"origin_inactive"` \| `null`. Vale en `columns`, `group_by` y en `filters` (solo `eq`/`in`). Útil para auditar qué filas leen un origen ya dado de baja. |
| `group_by` | Modo agregado: 1..4 columnas propias o alias. Con `group_by`, `columns` tiene que ser **exactamente** `group_by` + `"count"` (y sin `group_by`, `count` es `invalid_spec`); `order_by` prohibido; los grupos salen por conteo descendente. |
| `filters` | ≤ 8. `field` solo columna propia o alias. `gte`/`lte` prohibidos; `between` solo sobre `due_date`, `created_at` o `completed_at` (`YYYY-MM-DD`, sobre la fecha en UTC). Usá solo `eq`, `neq`, `in`, `not_in`, `is_null`, `not_null` y `between`: el compilador de tareas no implementa otros operadores y los evalúa como falso (el componente sale vacío). `eq` y `neq` miran solo el primer valor: para varios, `in` / `not_in`. |
| `limit` | 1..2000, default 100. |
| `order` / `order_by` | Modo detalle: `order_by` `"$created_at"` (default) o `"$due_date"`; `order` default `desc`. |

**Valores.** Todo viaja como **texto**: `is_overdue` = `"true"`/`"false"`,
`count` = `"12"`, fechas ISO-8601 UTC. Estados (`status`): `Pendiente`,
`En Progreso`, `Completado`, `Rechazado`. `is_overdue` = `due_date` no nulo, en el
pasado y estado `Pendiente` o `En Progreso`, calculado al leer. `assigned_role` =
nombre del rol del proyecto. Solo tareas activas.

Detalle (vencidas, con datos del acta); validado contra el JSON-Schema del spec:

```json
{
  "id": "w-tareas-vencidas",
  "type": "data-table",
  "layout": { "x": 0, "y": 4, "w": 24, "h": 10 },
  "title": "Compromisos vencidos",
  "query": {
    "source": "tasks",
    "columns": ["compromiso", "cliente", "due_date", "assigned_role", "assigned_email", "status"],
    "inherited_columns": [
      { "as": "compromiso", "target_field_id": "comp-desc" },
      { "as": "cliente", "target_field_id": "comp-cliente" }
    ],
    "filters": [{ "field": "is_overdue", "op": "eq", "values": ["true"] }],
    "order_by": "$due_date",
    "order": "asc",
    "limit": 200
  },
  "style": {
    "column_labels": { "due_date": "Fecha límite", "assigned_role": "Rol responsable", "assigned_email": "Correo externo" }
  }
}
```

Agregado (conteo por estado y sede):

```json
"query": {
  "source": "tasks",
  "columns": ["status", "sede", "count"],
  "inherited_columns": [{ "as": "sede", "target_field_id": "comp-sede" }],
  "group_by": ["status", "sede"]
}
```

**Gotchas verificados en código**

- **No escucha el `filter_bar` ni los cross-filters.** El motor la ejecuta sin
  filtros runtime y devuelve `filters_applied:false`; la SPA lo avisa ("Esta tabla
  no responde a los filtros del tablero"). Todo filtrado va en `query.filters`.
- **Nunca se cachea** (`from_cache:false`) y **nunca se sirve por link público**
  (sobre vacío). Cuenta como superficie de identidad (`data_table`).
- Un campo heredado dentro de un repetidor toma solo el **primer ítem**.
- El envelope trae `page` y `has_more` como `rows`; `analytics_run_widget_query`
  sirve siempre la página 0.
- **Las tareas que no nacieron no aparecen.** Una respuesta cargada con
  `skip_notifications:true` (cargas masivas, `forms-legacy-migration`) o escrita
  por una cascada no crea tareas; una regla programada antes de su `tasks_from`
  tampoco. Estos tres casos no dejan rastro en `forms_list_task_template_skips`:
  el disparador sale antes de evaluar la plantilla. Confirmalos por el origen de la
  respuesta (`forms_list_form_responses`, `forms_list_cascade_log`,
  `forms_list_schedule_occurrences`). `forms_list_task_template_skips` sirve
  cuando la respuesta sí debía crear la tarea y no la creó: cadena duplicada, sin
  destinatario o email inválido.
- Seguridad: entitlement de Analytics en el proyecto + poder ver el dashboard +
  filtro por proyecto y por forms adjuntos; denegar = sobre vacío.

**Límites: lo que `tasks` no puede mostrar (gaps, no workarounds)**

- **`assigned_email` sale vacío para tareas de usuarios internos.** El disparador de
  Forms lo deja en NULL cuando el destinatario es un usuario del proyecto. El responsable
  interno se ve con `assigned_user` (nombre de `profiles`, solo si es miembro del proyecto,
  nunca email; NULL en tareas por rol o externas); los pools por rol, con `assigned_role`.
  El título de la plantilla se ve con `template_title`.
- **Con plantillas de Forms con `group_by`, una fila de tarea representa N
  respuestas.** Cada respuesta nueva del grupo se suma a la tarea abierta y no crea
  otra; la versión nueva de un miembro deja la abierta en `Rechazado` y abre otra;
  sin PK en el origen la tarea nace sola. En Analytics: `inherited_columns` resuelve
  desde la respuesta que originó la tarea (no desde todos los miembros), `count`
  cuenta grupos y no registros, aparecen filas `Rechazado` por recordatorios, y los
  miembros del grupo (`task_group_members`) y `group_key` no se exponen.
- **`description`, `start_date` y `group_key` no se proyectan:** las vistas de Forms no los incluyen.

---

## 4. Integrabilidad — mecanismo por mecanismo

### 4.1 Forms → Analytics: cómo nace un dashboard

La frontera (ADR-0019) es simple y no negociable: **Forms es dueña de las
respuestas y provee `has_analytics` + el handoff; Analytics es dueña del
tablero.** Un dashboard no se puede crear si el form no tiene `has_analytics` —
y ese flag se enciende con `forms_set_form_analytics`, del otro dominio.

Tres acciones de **Forms** golpean tableros sin pasar por Analytics:

- `forms_set_form_analytics({ form_id, enabled: false })` no borra nada, pero **oculta** al
  instante los dashboards de ese form en `analytics_list_dashboards`, impide crear
  dashboards o adjuntarlo como dataset y congela la normalización.
- `forms_delete_form` borra en cascada los dashboards de ese form, lo saca como
  dataset de otros tableros y borra sus valores normalizados.
- `forms_delete_project_role` borra en cascada los grants de dashboards dados a
  ese rol, sin aviso.

Y el entitlement de la app se da en **auth**: `auth_set_project_app` habilita
`analytics` en el proyecto (solo global-admin) y `auth_set_app_access` la otorga
por usuario (global o project admin). Sin eso, ninguna tool `analytics_*` le
devuelve nada a ese usuario.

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

El mismo alias puede ir **dos veces** en un `union` de `sum_by_category` (dos
repetidores del mismo form, p. ej. el saldo de §4.12), y entonces ningún slicer
puede declarar cobertura para ese alias (§4.12, límite c).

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
analytics_get_spec_format({})                 // JSON-Schema REAL + 9 ejemplos
analytics_check_spec({ spec })                // ajv + lint de estilo, cero DB
analytics_get_dashboard_spec({ dashboard_id })
analytics_set_dashboard_spec({ dashboard_id, spec, base_version, dry_run?, via? })
analytics_edit_component({ dashboard_id, base_version, op, component_id, component?, layout?, mode?, position?, anchor_id?, span?, via? })
analytics_preview_layout({ dashboard_id | spec, mode })   // solo lectura, §7.11
analytics_delete_dashboard_spec({ dashboard_id })
```

- `analytics_get_spec_format` es la tool de **discoverability**: su campo
  `schema` es lo que el archivo canónico tiene HOY **en tu ambiente**, no un
  ideal. Trae **9 ejemplos**, todos en `"spec_version": "2.0"` y garantizados
  válidos (pasan `analytics_check_spec` y `analytics_set_dashboard_spec` tal
  cual): `minimal`, `presence_replica`, `v11_timeseries_filters_measures_interactivity`,
  `v12_secondary_dataset`, `v12_tasks_source` (§3.4), `v13_ledger_source`,
  `design_v2_cartera`, `mobile_overrides` y `riesgo_aga_paridad`. `minimal` y
  `presence_replica` traen además el tema de un tablero nuevo
  (`theme.design:"v2"`). La nota de la respuesta resume además quién emite
  cross-filter y la ventana `next_days`.
- `dry_run: true` en `set_dashboard_spec` corta después del ajv y el lint: **no reemplaza
  los invariantes server-side** (no hay RPC de dry-run real en este kernel) y no
  corre el binding de `field_key` (`unbound_fields`, ver la tabla de errores). Un
  `dry_run` en 0 errores no garantiza que el write pase.
- `via` (`mcp | editor | migrator | sql`, default `mcp`) queda registrado en la
  fila: es lo que después aparece en el `spec_version_conflict` de otro. Dejalo
  en `mcp`.
- `analytics_generate_spec_draft` **no escribe**: devuelve `{draft, valid, errors,
  lint, note}` (`valid` = ajv y 0 errores de lint). Es un punto de partida, no un
  entregable — su preset no emite el trío `variant:"stats"` ni componentes con
  dataset/calc a propósito (esas son elecciones de presentación que un
  generador que no vio el tablero no debería tomar). Sale siempre en diseño
  v2, con o sin presence (≥ 0.50.0); no hay variante v1 ni hace falta borrar
  el `theme` (§7.1).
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
| `invalid_spec` con `unbound_fields: …` | Al escribir (no en `dry_run`), un `field_key` del spec —también los de rutas `style.*`, como `column_order`— no existe en el form de su dataset o su tipo es incompatible (migraciones 555/559). El DETAIL lista hasta 20 fallas. Corregilo con `analytics_get_form_components` / `analytics_get_dataset_components` |
| `principal_type_retired` | Un grant de proyecto con `principal_type` `"user"` o `"group"`: solo existe `"role"` (R14) |
| `project_grant_admin_not_allowed` / `role_grant_admin_not_allowed` | Pediste `level:"admin"`: ningún grant lo otorga (R14) |
| `invalid_role_project` | El rol no es del mismo proyecto que el dashboard |
| `IDEMPOTENCY_KEY_REUSED` | Reusaste una `idempotency_key` con otro input |
| `IDEMPOTENCY_IN_PROGRESS` | La llamada con esa llave todavía se está ejecutando: esperá, no la repitas con otra llave |
| `IDEMPOTENCY_OUTCOME_UNKNOWN` | El gateway no pudo saber cómo terminó la escritura: releé el recurso antes de reintentar |

**Qué detalle llega y cuál no.** El gateway deja `details`/`hint` solo en los errores
de dominio (`P0001` —`invalid_spec` con su lista `unbound_fields`—, `P0005` y el
`42501` de dominio como `link_unavailable`). Los errores nativos de Postgres
(`23505`, `23503`, `23514`, y el `42501` de RLS/GRANT) llegan con `details: null`:
sin columna ni fila. Si recibís uno sin dato, releé el recurso antes de reintentar,
no adivines qué campo chocó.

> **ADR-0089, protocolo DB congelado:** el rename `widget`→`component` llegó al
> nombre de la tool (`analytics_edit_component`) pero **no** al protocolo: el
> parámetro sigue siendo `p_widget_id` y los errores siguen diciendo
> `widget_not_found` / `widget_id_exists`. No es inconsistencia: es contrato.
> (El alias `analytics_edit_widget` existe pero es **stdio-only**.)

### 4.5 El motor de queries

Ver R4 y R5 para el lazo y el envelope. Detalles operativos:

- **`analytics_preview_widget_query`** recibe `{dashboard_id, query,
  runtime_filters?, spec_version?}`. `spec_version` (default `"1.1"`) decide qué
  features acepta la RPC: `rows`, `calc` y `tasks` exigen `"1.2"`+; `geo`,
  `attachment` y `ledger`, `"1.3"`+. Pasá siempre `spec_version:"2.0"`. Gate:
  **admin**.
- **`analytics_run_widget_query`** recibe `{dashboard_id, widget_id,
  runtime_filters?}` — `widget_id` es el `id` del componente **dentro del spec**,
  no un uuid. Sirve **siempre la página 0** de un `source:"rows"` (la paginación
  no está en el schema de la tool). Gate: poder VER.
- **`analytics_get_widget_drill_rows`** recibe `{dashboard_id, limit,
  runtime_filters?}`: mandá los MISMOS `runtime_filters` que le pasaste al `run`
  y las filas son exactamente las que componen esa cifra.
- Un filtro runtime es siempre `{field, op, values}` con `values` **array de
  strings** (≥ 1). Canal runtime, **4 ops**: `eq`, `in`, `not_in`, `between` (el
  zod de las tres tools del motor es `z.enum(['eq','in','between','not_in'])`).
  `between` vale solo sobre el campo del ÚNICO slicer de fecha no inerte del
  `filter_bar` (`date_range`, `year_dropdown` o `date_hierarchy`; puede ser un
  campo fecha real del form), o sobre `$response_date` si el tablero no declara
  ninguno. Lleva fechas `YYYY-MM-DD` con un tramo de 366 días como máximo.
  `analytics_preview_widget_query` y el drill siguen aceptando `between` solo
  sobre `$response_date`. Sobre `$period`, `between` vale únicamente si el slicer
  `period_cut` declara `period_modes`. El canal estático (`query.filters`, ≤ 8)
  tiene **15** ops: suma `neq`, `is_null` y `not_null` (`values: []`), `gte`/`lte`
  (numéricos), `age_days_gt` (`["N"]`), `date_from_today` y `date_to_year_end`
  (`values: []`, días de Bogotá), `relate_exists`/`relate_not_exists`
  (`field:"$relate"`, semi/anti-join contra otro dataset adjunto, objeto `relate`)
  y `any_of` (`field:"$any"`, OR de grupos de filtros).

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

**Identidad dentro de un repetidor (analytics #14787, PROD 2026-11-03):** si el campo de identidad está dentro
de un repetidor, la presencia cuenta a **todas** las personas del envío. Evento y lugar se toman de la fila 0
si están fuera del repetidor, o de la misma fila si están dentro. Una persona repetida en el mismo envío no
cuenta doble.

Con presencia configurada, `analytics_generate_spec_draft` arma solo el preset
réplica (en v2, el mismo que arma el editor): `header` + `kpi` sobre `{source:"presence", field:"total_in"}` +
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
  "design": "v2",
  "accent": "#2979FF",
  "surface": "auto",
  "header_title_color": { "light": "#0E0E1C", "dark": "#F0F2F5" }
}
```

`accent: null` = el `primary_color` de la organización (default). `surface`:
`"auto"` (default, sigue el modo del usuario), `"light"` o `"dark"` (fuerza el
oscuro; solo con `design:"v2"` escrito, §7.2). `header_title_color` gana sobre el color de marca y pasa
por un gate de contraste 3:1 en el slot oscuro.

### 4.7 Modelo de acceso completo

Ver R13–R16 para las reglas. **El acceso es solo por rol de Forms** (más ser admin
del proyecto o de la plataforma): no hay grant a persona ni grupos propios. El
mapa de caminos:

```
                        ┌─ global_admin / project_admin  (auth-dynamo, implícito, nivel admin)
                        │
                        ├─ rol de Forms a grano PROYECTO ──> TODOS los dashboards,
   ver un dashboard  ───┤                                    presentes Y FUTUROS
                        ├─ rol de Forms a grano DASHBOARD
                        │
                        └─ inherit_form_roles = true ──> quien tenga un rol del form (viewer)
```

Un quinto camino está en extinción: los grants directos a persona que quedaron de
antes (`origin:"user"`).

Lecturas primero, siempre:

```
analytics_list_dashboard_principals({ dashboard_id })          // EL MAPA: quién y por qué camino
analytics_list_dashboard_inherited_readers({ dashboard_id })   // quién queda afuera si apagás la herencia
analytics_list_project_dashboards_grants({ project_id })       // qué roles ven TODO el proyecto
analytics_list_project_member_candidates({ project_id })       // personas y quién es project-admin
analytics_list_project_dashboards_grantable_principals({ project_id })  // roles de Forms otorgables a grano proyecto
analytics_list_dashboard_grantable_roles({ dashboard_id })     // roles de Forms + el grant que ya tienen acá
```

Escrituras, de menor a mayor alcance:

```
analytics_grant_dashboard_role_access({ dashboard_id, role_id, level: "viewer"|"contributor" })
analytics_grant_project_dashboards_access({ project_id, principal_type: "role", principal_id, level })
analytics_set_dashboard_inherit_form_roles({ dashboard_id, value })
```

Detalles que evitan un ticket: el rol tiene que ser del mismo proyecto que el
dashboard (`invalid_role_project`); repetir un grant con otro nivel lo actualiza;
revocar es idempotente; el grant de grano proyecto exige ser global o project
admin (no se delega a un admin de dashboard); `contributor` por rol no agrega
poder sobre `viewer` (R13).

### 4.8 Publicación pública — leer sí, publicar no

Publicar expone el tablero a internet **sin sesión**. Por eso (ADR-0148) es acto
humano con **doble acknowledgment** (`identity_ack` sobre las superficies de
identidad que el spec expone, `dataset_ack` sobre el modelo de datos) y el
kill-switch viene cerrado. **No hay tool para publicar, rotar ni revocar.**

**Costo de `analytics_get_dashboard_publish_state`.** La función SQL tiene `p_with_counts boolean DEFAULT true`
(migración 17947). La tool MCP la llama con un solo argumento, así que corre la variante **completa**: calcula el
conteo exacto de exposición de identidad (`exposed_count`) leyendo `analytics.response_values`; la liviana
existe justamente para no leerlo. La SPA usa la variante **liviana** (`p_with_counts: false`, sin conteo ni lectura de
`response_values`) al abrir un tablero; esa variante no tiene tool. Por eso: no la llames en bucle ni sobre muchos
tableros; una vez por tablero y solo cuando necesites `identity_surfaces` con su número.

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
desde el primer día: `source:"rows"` (kind `data_table`), `source:"tasks"`,
`detail-table` y `source:"attachment"` son superficies de identidad, y todo `map`
(`source:"geo"`) es una superficie geográfica con su propio ack: todas exigen su
acknowledgment al publicar. Los componentes `source:"tasks"` y
`source:"ledger"` **nunca** se sirven por link (sobre vacío), y los filtros
`relate_*`/`any_of` tampoco. Un link sirve las mismas cifras que el tablero
autenticado (no hay supresión por `min_cell`). Si el pedido es público, decidí
explícitamente qué identidad expone el tablero — no lo dejes para el momento de
publicar.

### 4.9 Consola de transacciones (capa 1, ADR-0023)

Otro producto dentro del mismo dominio (ADR: `Contextos/apps/productos/analytics-dynamo/adrs/personalizados/consumo-tx-medidor-facturable.md`): mide **volumen de plataforma**, no
tableros. `analytics_list_tx_scope({})` (sin parámetros, el scope lo resuelve la
DB por `auth.uid()`) es además la forma más rápida de descubrir en qué
organizaciones y proyectos podés operar.

`analytics_get_org_tx_summary` / `analytics_get_project_tx_summary` toman
`from`/`to` como `"YYYY-MM-DD"` **inclusivos** en los dos extremos; sin ellos la
ventana default es del inicio del mes actual a hoy. El rollup de organización
solo agrega los proyectos con entitlement del caller — **nunca es el total real
de la organización** si el caller no llega a todos sus proyectos. Y cuenta TODOS
los forms, tengan o no `has_analytics`.

**Consumo v2 y TX activas [verificado en `analytics-dynamo` `main`, `mcp/src/tools/tx-console.ts`, 2026-11-18].**
Desde #14821 solo cuenta lo que sigue **activo**: las respuestas dadas de baja no se facturan. Las lecturas
`get_org_tx_summary`, `get_project_tx_summary`, `get_project_tx_usage`, `list_tx_usage_rows`, `get_tx_plan` y
`list_tx_usage_all` aceptan `include_inactive` (boolean, default `false`; `true` suma las bajas). Las filas traen
`tx_count` (sigue `include_inactive`) y `tx_active` (activas siempre; `null` en un mes cerrado antes de que el
cierre guardara activas: ahí `tx_count` es el total facturado, con bajas). Meses como texto `'YYYY-MM'`
(America/Bogota).

| Tool | Qué hace | Gate |
|---|---|---|
| `analytics_get_project_tx_usage({project_id, from_month, to_month})` | Mes × form: `tx_count`, `tx_active`, `is_closed`. Ventana máx. 24 meses. Un mes sin envíos viene como una fila con `form_id` null. Cerrados: snapshot; abiertos: en vivo | global admin o admin del proyecto (no exige la app analytics) |
| `analytics_list_tx_usage_rows({project_id, month, form_id?, limit?, offset?})` | Detalle conciliable (`response_id`, `is_active`, `total_count`); `limit` 1..500; nunca `response_data` | ídem |
| `analytics_list_tx_usage_all({month?})` | Una fila por proyecto: `monthly_quota`, `pct_used`, `projected` (solo mes abierto) | solo global admin |
| `analytics_get_tx_plan({project_id, month?})` / `analytics_list_tx_plans({organization_id})` | Cupo vigente / historial de planes. El cupo de organización es una **bolsa compartida** de los proyectos sin plan propio | ídem / solo global admin |
| `analytics_set_tx_plan({organization_id, project_id?, monthly_quota, overage_unit_price?, valid_from})` | **Escribe**: cierra el plan vigente del ámbito y abre otro; `valid_from` posterior al último plan | solo global admin |
| `analytics_end_tx_plan({plan_id, valid_to})` | **Escribe**: termina un plan vigente | solo global admin |
| `analytics_close_tx_month({month, project_id?})` | **Escribe**: congela un mes ya terminado (sin `project_id`, todos los proyectos); idempotente | solo global admin |
| `analytics_reopen_tx_month({project_id, month, reason})` | **Escribe**: borra el snapshot; `reason` obligatorio y auditado | solo global admin |

Las cuatro escrituras (`set_tx_plan`, `end_tx_plan`, `close_tx_month`, `reopen_tx_month`) tocan facturación: úsalas
solo con orden explícita de un humano. Las dos de resumen (`get_org_tx_summary`, `get_project_tx_summary`) son legado
y su descripción apunta a `get_project_tx_usage` / `list_tx_usage_all`.

### 4.10 Config legacy de campos (`analytics_set_field_config`) — no la uses

Es el camino **anterior al spec**: visibilidad/orden/override de chart por
`field_key` (`analytics.dashboard_field_config`). Está cerrado en la RPC: si el
dashboard ya tiene spec, falla con `legacy_field_config_retired` — la
configuración de campos vive en el spec. `analytics_get_field_config` sigue
siendo útil para **leer** qué campos estaban marcados visibles (es una de las
tres fuentes de `analytics_generate_spec_draft`).

### 4.11 Datos que llegan solos: carga M2M, reglas programadas, cascadas y cartera

Analytics no distingue cómo entró una respuesta: todo lo que queda en
`public.form_responses` de un form con `has_analytics=true` se normaliza (cron de
5 min) y el motor lee solo versiones activas. Pero cada camino automático de Forms
deja huellas que cambian lo que el tablero muestra. Antes de tocar un spec porque
"el número no cuadra", mirá de dónde salió el dato.

**Carga máquina a máquina (M2M).** Scripts y migraciones legacy
(`forms-legacy-migration`) que escriben con un token de Entra `client_credentials`
contra el data plane de Forms
(`POST /api/rpc/submit_offline_form_response_with_outcome`), o agentes que usan un
token de máquina del gateway.

- **La fecha de envío es la de la carga.** El motor fecha todo por
  `form_responses.created_at` (el momento del INSERT); la fecha original del
  registro (`filled_at_local`) no la lee. Una serie o un `time_range` sobre una
  carga histórica amontona todo en el día de la carga. Si el form trae la fecha de
  negocio como campo, usá `query.date_field` en `metric`/`measure`/`calc`/
  `timeseries` y slicers de fecha sobre ese campo real.
- **`$source_key` no se llena solo.** La pseudo-columna de `rows` (y
  `order_by:"$source_key"`) lee `analytics.response_source_keys`, que ni el
  cargador de Forms ni ninguna tool escriben: en una carga M2M sale vacía. No la
  prometas sin confirmar que esa tabla tiene filas para el form.
- **Sin tareas ni notificaciones.** El cargador manda `p_skip_notifications:true`,
  que además suprime la creación de tareas: un componente `source:"tasks"` no verá
  tareas de los registros cargados así (§3.4).
- **Construir el tablero por M2M.** Un token de máquina del gateway
  (`dynamo_token_mint`: solo global-admin, `expires_at` obligatorio ≤ 90 días, el
  valor se muestra una sola vez; se listan con `dynamo_token_list` y se revocan con
  `dynamo_token_revoke`) actúa como su usuario dueño en **todas** las tools
  `analytics_*`, con los permisos de ese usuario. El scope OAuth `read` no frena
  escrituras fuera de ops: la autorización real es la RPC de Analytics.

**Reglas programadas de Forms (motor M1, lo que se suele llamar "formularios
automáticos").** `forms_set_schedule_rule` crea respuestas nuevas en un form
destino según una fecha: cadencias `rolling_months`, `rolling_days`,
`calendar_month`, `weekly` y `once` (calendario de clases), y `reconcile_sweep`
(corrige valores sin crear). Corren solas a las 05:00 de Bogotá; las
`weekly`/`once` además disparan en el mismo guardado del envío (`cadence.on_submit`, prendido en todas las habilitadas por #11679; en las demás es opt-in) y tienen una corrida de cierre a las 23:30. El job de 10 minutos se retiró (#11679). Se inspeccionan con `forms_list_schedule_rules`,
`forms_list_schedule_runs` y `forms_list_schedule_occurrences`;
`forms_run_schedule_rules` corre en `dry_run` por default y
`forms_void_schedule_occurrence` anula una ocurrencia. No las confundas con
`ops_automation_*`, el planner del board de ops: es otro producto. Ojo con los
defaults: una regla M1 nace encendida (`enabled` por default `true`) y corre sola
en el próximo cron; una automatización de ops nace apagada.

- Lo que crean son **respuestas normales** del form destino (con `user_id` nulo):
  se cuentan como cualquier otra, con la latencia del normalizador.
- **Agendas hacia adelante.** Para "clases de los próximos 14 días" usá una
  `metric` con `date_field` real y `time_range.next_days` (solo vale en `metric`,
  `measure`, `calc` y `timeseries`; con `date_field`, `last_days` incluye fechas
  futuras). Validado contra el JSON-Schema del spec:

  ```json
  { "id": "w-prox14", "type": "kpi", "layout": { "x": 0, "y": 0, "w": 6, "h": 5 },
    "title": "Clases de los próximos 14 días",
    "query": { "source": "metric", "field_key": "comp-clase", "metric_type": "count",
               "date_field": "comp-fecha-clase", "time_range": { "next_days": 14 } },
    "style": {} }
  ```

- **Día de la semana.** Un slicer `date_range` con `weekday_map` proyecta el día de
  la fecha elegida sobre un campo de texto de otro dataset.
- **Tareas.** Las reglas `create` y `reversion`/`reminder` sí crean tareas de las
  plantillas activas del form destino (salvo antes de `tasks_from`). Esas tareas
  tienen como `source_form_id` el form destino de la regla: para verlas con
  `source:"tasks"`, ese form tiene que estar en el dashboard (§3.4).
- `reversion`/`reconcile` crean versiones nuevas del mismo registro (PK): el
  tablero muestra la versión activa.

**Cascadas entre forms.** `forms_set_cascade_rule`: al enviar el form origen, el
servidor versiona respuestas de otro form (o rechaza el envío con
`on_match:"reject"` / `require_target`). Se previsualiza con
`forms_preview_cascade`, se audita con `forms_list_cascade_log` y se listan con
`forms_list_cascade_rules`.

- El destino tiene PK: la cascada inserta una versión nueva y desactiva la
  anterior. El motor lee solo filas activas, así que el tablero cuenta una vez el
  registro actualizado, con hasta un ciclo del normalizador de atraso.
- La escritura de cascada **no crea tareas ni notificaciones** del form destino.

**La cartera (`source:"ledger"`) consume todo lo anterior.** No lee un form propio:
compila al leer una cartera virtual de cargos y abonos sobre los datasets que
declara por bloque (`master`, `charges[]`, `payments`). Todo lo que Forms escriba
en esos forms —a mano, por carga M2M, por una regla programada o por una
cascada— entra al ledger tras el normalizador, con las mismas huellas de arriba:
una versión nueva del mismo registro reemplaza a la anterior y una carga masiva
no deja tareas. Es superficie de identidad y nunca se sirve por link (§4.8). Forma
exacta: `analytics_get_spec_format` → `v13_ledger_source`; el filtrado por
estudiante, curso o tipo va por `listen` y slicers (§7.12).

**¿El número cambió solo? Orden de búsqueda.** (1) `as_of` / `ingested_through`
del sobre (§R5); (2) `forms_list_schedule_runs` y `forms_list_schedule_occurrences`:
¿corrió una regla?; (3) `forms_list_cascade_log`: ¿una cascada versionó el
registro?; (4) `forms_list_form_responses`: ¿entró una carga?; recién después, el
spec.

### 4.12 Saldo de inventario (ingresos − salidas por elemento y talla)

**Cuándo usarla.** La existencia es Σ ingresos − Σ salidas por (elemento, talla),
y las salidas viven en uno o dos repetidores de **otro** form (p. ej. una Entrega
con un repetidor de dotación y otro de EPP). Es un `sum_by_category` con segunda
dimensión (`query.column_by`) y un `query.union` cuyos miembros restan
(`sign:-1`). El form de Ingresos se arma con `forms-builder` §4.7.1.

**Pre-requisitos.**
- `has_analytics:true` en los **dos** forms (§4.1, `forms_set_form_analytics`).
- Dashboard con primario = Ingresos. `inherit_form_roles` **apagado antes** de
  `analytics_attach_dataset` del form de Entrega (alias de ejemplo `entregas`; R6, §4.2).
- `versiones.analytics` ≥ `0.105.26` en tu sesión (§0), y `analytics_get_spec_format({section:"query.metric"})`
  lista `column_by`. Si no aparece, la receta no existe en ese ambiente: no la escribas.
- `spec_version:"1.3"` en el documento (`union` gatea en 1.3; `column_by` solo, en 1.2 — R2).

**El widget completo** (campos del ejemplo: Ingresos `elem`/`talla`/`cant`; Entrega
`dot-tipo`/`dot-talla`/`dot-cant` y `epp-tipo`/`epp-talla`/`epp-cant`):

```json
{ "spec_version": "1.3",
  "grid": { "cols": 24, "row_height": 24, "margin": [20, 20] },
  "theme": { "design": "v2", "rules": { "stock": [
    { "lte": 0, "tone": "negative", "label": "Agotado" },
    { "lte": 5, "tone": "warning",  "label": "Bajo" },
    { "tone": "positive", "label": "OK" } ] } },
  "widgets": [{
    "id": "w-saldo", "type": "distribution-bar", "title": "Saldo por elemento y talla",
    "layout": { "x": 0, "y": 0, "w": 24, "h": 10 },
    "query": { "source": "metric", "metric_type": "sum_by_category",
      "field_key": "cant", "group_by": "elem", "column_by": "talla",
      "union": [
        { "dataset": "entregas", "field_key": "dot-cant", "group_by": "dot-tipo", "column_by": "dot-talla", "sign": -1 },
        { "dataset": "entregas", "field_key": "epp-cant", "group_by": "epp-tipo", "column_by": "epp-talla", "sign": -1 } ] },
    "style": { "variant": "matrix", "thresholds": { "ref": "stock" },
      "matrix_domain": { "rows": ["Camisa", "Casco"], "cols": ["S", "M", "L", "__null__"] } },
    "interactions": { "emit": false },
    "freshness": { "mode": "live" } }] }
```

`matrix_domain` `{rows, cols}` fija el orden de las tallas y muestra las celdas
vacías (§7.13). `interactions:{"emit":false}` es **obligatorio y explícito**:
omitirlo también se rechaza.

**Cómo leer el resultado.** `{"<elemento>": {"<talla>": saldo}}`: filas = `group_by`,
columnas = `column_by`. `NULL` en cualquier eje cae en `"__null__"` (el casco sin
talla, la entrega sin elemento). Un 0 se conserva: saldo 0 es un dato. Una celda
**negativa** es un saldo en rojo real (salió más de lo que entró), no un error del
motor. Con Ingresos Camisa M 20 y Casco sin talla 5, y entregas Camisa M 3+2,
Camisa L 4, Casco 1 y una dotación M 1 sin elemento, el motor da
`{"Camisa":{"M":15,"L":-4},"Casco":{"__null__":4},"__null__":{"M":-1}}`.

**Semáforo de mínimo.** Reglas con nombre en `theme.rules` citadas con `{ref}` (§7.3),
en `style.thresholds` (umbral global por celda) o en `style.column_thresholds`.
En la matriz de suma la llave de `column_thresholds` es el **valor crudo de
`column_by`** (la talla, p. ej. `{"S": {"ref": "stock_s"}}`; `[]` deja esa columna
sin color), aunque el `description` del schema diga «valor crudo de `query.group_by`»: el
cliente toma la columna de `column_by` (`app/src/spec/matrixAxes.ts` +
`resolveMatrixColors` en `app/src/components/spec/componentAdapters.tsx`).
Receta: `<=0` `negative` «Agotado», `<=5` `warning` «Bajo», resto `positive`.
**No existe `row_thresholds`**: el mínimo es por celda o por talla, nunca por elemento.

**Verificación obligatoria (R4).** `analytics_preview_widget_query` con la `query`
antes de guardar; `analytics_run_widget_query` después; y cuadre **a mano** de 2–3
celdas contra `forms_list_form_responses` de los dos forms antes de entregar.
`analytics_check_spec` en verde no ve la regla de grano ni los alias.

**Errores** (texto literal; al guardar llegan como `invalid_spec`, al previsualizar como `invalid_widget_spec`):

| Texto o `reason` | Causa | Arreglo |
|---|---|---|
| `query.column_by requires metric_type "sum_by_category" with query.group_by` | `column_by` con otro `metric_type` o sin `group_by` | `sum_by_category` + `group_by` |
| `query.column_by requires interactions.emit:false` | `emit:true` o `emit` sin declarar | `"interactions":{"emit":false}` |
| `query.column_by is not allowed with style.detail_panel` | panel de detalle en la matriz de suma | sacá `style.detail_panel` |
| `query.union member sign must be 1 or -1` | `sign` `2` o `"-1"` (string) | entero JSON `1` o `-1` |
| `query.union member sign requires metric_type "sum_by_category"` | `sign` en un `distribution` | solo en `sum_by_category` |
| `query.union member requires column_by` | el widget tiene `column_by` y un miembro no | `column_by` en **cada** miembro |
| `query.union member column_by requires query.column_by on the widget` | miembro con `column_by`, widget sin él | declaralo en el widget o sacalo del miembro |
| `query.union member const_group is not allowed with query.column_by` | `const_group` en la matriz de suma | `field_key` + `group_by` + `column_by` |
| `query.union members must have distinct dataset keys` | alias repetido con `distribution` | un miembro por alias (solo `sum_by_category` lo admite) |
| `query.union members must not repeat the same (dataset, field_key, group_by, column_by)` | dos miembros idénticos | la tupla tiene que diferir (otro repetidor) |
| `query.union dataset "entregas" is used by more than one member; slicers cannot declare coverage for it (v1)` | slicer con `dataset_map`/`dataset_no_equivalent`/`dataset_const` para el alias repetido | sacá la cobertura de ese alias (ver límite c) |
| `reason=group_by_grain_mismatch` | mezcla de grano respuesta y repetidor entre `field_key`/`group_by`/`column_by` | los tres al mismo grano |
| `reason=group_by_different_repeaters` | campos de dos repetidores distintos en un mismo miembro | un miembro por repetidor |
| `reason=group_by_repeater_requires_distribution` | `avg_by_category` sobre un repetidor | `distribution` o `sum_by_category` |
| `reason=group_resource_repeater_not_supported` | `group_resource` sobre un repetidor o con `column_by` | sin `group_resource` |
| `reason=union_balance_untranslatable_filters; dataset=entregas` | filtro runtime sin traducción para un miembro de un saldo (`sign:-1`) | ver límite c |

**Lo que esta receta no hace** (no son bugs; no los suavices al cliente):

- **(a) Sin `time_range` ni filtro de fecha.** Con ventana da el **movimiento neto
  del período**, no el saldo. No hay guard: es tu responsabilidad no ponerla.
- **(b) No es tiempo real.** El normalizador corre cada 5 min (hasta ~15): una
  entrega aparece en el saldo minutos después. Una respuesta dada de baja
  (`forms_deactivate_responses`) sale sola y **sube** el saldo.
- **(c) Slicers fail-closed.** Con el alias repetido no se puede declarar cobertura
  (`dataset_map`/`dataset_no_equivalent`/`dataset_const`), así que un `filter_bar`
  por talla o elemento **no alcanza** a las entregas. Un filtro runtime sin
  traducción en un saldo da `union_balance_untranslatable_filters` en la
  previsualización, y `analytics_run_widget_query` sirve el saldo completo con
  `filters_applied:false`: nunca la mitad (solo ingresos), pero tampoco filtrado.
- **(d) Sin aviso.** El semáforo solo **pinta**. Avisar a Logística cuando el saldo
  cae bajo el mínimo es otro producto (#19282): no lo prometas.
- **(e) Sin cross-filter, sin `detail_panel` y sin UI de autoría** de
  `column_by`/`sign` en el panel de componentes: se escribe por MCP o JSON. Con
  otra `variant` que no sea `matrix`, el componente muestra `invalid-config`.
- **(f) El cruce es por texto.** Las opciones de talla tienen que ser las mismas
  llaves en los dos forms; la llave del elemento es el valor del catálogo
  (renombrarlo parte la historia en dos filas) y un «Otro elemento» de texto libre
  cae en `__null__`.
- **(g) Link público:** un saldo de inventario no se publica sin revisión humana
  (R8, §4.8). No afirmes qué ve un visitante anónimo.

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
3b. **Si el tablero muestra tareas:** `analytics_list_task_template_fields({project_id})`
   y confirmá que el form primario (o un dataset) es el form del acta (§3.4).
3c. **Si los datos llegan por carga M2M, regla programada o cascada:** leé §4.11
   antes de diseñar fechas, series y tareas.
4. **Modelo de datos, si cruza forms:** `analytics_attach_dataset` por cada
   secundario (alias corto, R6) → `analytics_get_dataset_components` →
   `analytics_set_dashboard_relation` con cardinalidad declarada (R7). Si el
   tablero va a ser multi-dataset, **decidí ahí mismo** que el acceso no va a
   poder usar `inherit_form_roles`.
5. **Aprender el formato de tu ambiente:** `analytics_get_spec_format({})`. Sus 9
   ejemplos vienen en `"2.0"` y pasan tal cual (§4.4).
6. **Punto de partida:** `analytics_generate_spec_draft({dashboard_id})` si el
   tablero es simple o tiene presencia; si no, diseñá el spec desde cero con
   §3 siguiendo la receta de §7.10.
7. **Iterar componente por componente ANTES de persistir:**
   `analytics_preview_widget_query({dashboard_id, query, spec_version})` hasta
   que las cifras sean las esperadas. Este paso es el que separa un tablero de
   un documento JSON.
8. **Validar forma:** `analytics_check_spec({spec})` hasta 0 errores y 0
   warnings (§7.9).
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
    grano más chico que resuelva el pedido (rol a grano dashboard antes que a
    grano proyecto); volvé a leer el mapa para confirmar.
15. **Cerrar avisando lo que falta manualmente** — publicar/rotar/revocar un
    link (§4.8), cambios de whitelabel de la organización, el rollup de la
    consola, y cualquier cosa de la lista de gaps de §0. No lo des por hecho ni lo
    prometas.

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
- **Esperar que un componente con `dataset` secundario escuche el `filter_bar`
  sin declararlo en el slicer** (`dataset_map`, `relation_filter`,
  `native_dataset`) — por default no lo hace (D-12).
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
- **Combinar tipo y fuente sin respetar R9** — `rows`/`tasks` solo en
  `data-table`, `calc` solo en `measure-card`, `geo` solo en `map`,
  `column-chart` solo con `timeseries` o `series_by_category`.
- **Armar un tablero de tareas sobre un form que no es el del acta** — el motor
  solo ve tareas cuyo `source_form_id` está entre los forms del dashboard (§3.4).
- **Poner un nombre semántico o el `source_field_id` en
  `inherited_columns[].target_field_id`** — es la clave de `inheritance_mapping`;
  sacala de `analytics_list_task_template_fields` (§3.4).
- **Esperar que una tabla de tareas responda al `filter_bar`** — no lo hace;
  filtrá en `query.filters` (§3.4).
- **Prometer "tareas por responsable" con `assigned_email`** — sale vacío para los
  usuarios internos; usá `assigned_role` o avisá del gap (§3.4, "Límites").
- **Contar tareas de una plantilla con `group_by` como si fueran registros** —
  una fila es un grupo (§3.4, "Límites").
- **Dar por hecho que una carga masiva dejó tareas o `$source_key`, o que el
  tablero la fecha por la fecha original del registro** — no deja tareas ni
  `$source_key`, y el motor fecha por la carga salvo que uses `query.date_field`
  sobre un campo de fecha del form (§4.11).
- **Prometer un filtro que el spec no declara** — la allowlist runtime sale del
  spec guardado, no del cliente (R11).
- **Configurar `drill` y no declarar `columns`** (o no configurarlo) y después
  no entender por qué `analytics_get_widget_drill_rows` devuelve vacío: devuelve
  vacío **sin error** (R11).
- **Pedir 500 filas de drill "por las dudas"** — el `limit` no tiene default a
  propósito; elegí el más chico que conteste la pregunta (R12).
- **Prometer tiempo real** — el producto no lo es por diseño (refresco periódico:
  normalizador de 5 min y caché del motor, §3.2); la única fuente fresca es `presence`
  (R5, ADR-0150, ADR-0040).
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
- **Intentar otorgar `admin` por rol o a grano proyecto** — las dos RPC lo
  rechazan; `admin` es ser project-admin o global-admin, o conservar un grant directo viejo (R13, R14).
- **Revocar UN camino y declarar cerrado el acceso** — hay cinco caminos
  visibles; el mapa es `analytics_list_dashboard_principals` (R15).
- **Apagar `inherit_form_roles` sin leer
  `analytics_list_dashboard_inherited_readers`** — deja gente afuera y puede
  tumbar links vivos (R8, R15).
- **Intentar dar de alta un usuario desde acá** — `public.project_users` es de
  auth-dynamo; acá no hay tool de alta, usá las `auth_*`.
- **Ofrecer publicar el dashboard** — publicar/rotar/revocar no tienen tool a
  propósito (ADR-0148). Dejalo listo y decí que el último paso es humano.
- **Usar `analytics_set_field_config` en un dashboard con spec** — falla con
  `legacy_field_config_retired`; la configuración de campos vive en el spec.
- **Llamar `analytics_delete_dashboard` como limpieza** — no tiene inversa por
  MCP (§0).
- **Reintentar una escritura sin `idempotency_key` tras un error de red** — puede
  duplicar (`analytics_create_additional_dashboard` siempre inserta) o pisar:
  releé el recurso o usá la llave (§0).
- **Citar los números de ADR que aparecen en los comentarios del código** sin
  traducirlos: son la numeración local pre-consolidación de analytics, no la
  central.
- **Escribir `theme.design:"v1"`** o borrar el `theme` "para volver al clásico" —
  el diseño v1 se retiró: todo se dibuja en v2 y `"v1"` solo da el warning
  `design_v1_retired` (§7.1).
- **Usar hex** (`color` de reglas, `category_colors`, `background_color`,
  `variant:"band"`) — usá tonos, `{ref}` y la paleta del tema (§7.4).
- **Escribir un solo `style.mobile.order`** esperando que mueva algo — un
  `order` suelto no reordena; escribilo en todos o usá `op:"move" mode:"phone"`
  (§7.11). Y creer que `style.mobile.hidden` protege datos: no es control de
  acceso.
- **Una tabla ledger que "debería" filtrar al clicar el estudiante y no
  proyecta la columna clave `estudiante`** (con
  `style.columns.estudiante.hidden:true`) — no emite, y solo lo avisa el info
  `ledger_emit_needs_key_column` (§7.12).
- **Confiar en el conteo de tools de un doc** (el `CLAUDE.md` de la app dice
  59/56) en vez de la superficie real de tu sesión (71 por el gateway por aritmética con
  analytics-mcp 0.105.x) — §0.
- **Mandar dos llaves de `style.label_overrides` que solo difieren en mayúsculas**
  (`"SI"` y `"Si"`) — no viajan por MCP: el cliente rechaza el cuerpo (`MCP request
  body gives the same key twice in one object`) y claude.ai solo muestra «Tool
  execution failed. You can try again.». Una sola llave alcanza (#7556, §7.8).
- **Poner `time_range` en un saldo de inventario** — da el movimiento del
  período, no el saldo (§4.12, límite a).
- **Esperar que el `filter_bar` filtre las entregas de un saldo** con el alias
  repetido — no hay cobertura posible (§4.12, límite c).
- **Prometer un aviso cuando el saldo cae bajo el mínimo** — el semáforo solo
  pinta (§4.12, límite d).
- **Buscar un mínimo por elemento** — `row_thresholds` no existe: el mínimo es
  por celda (`thresholds`) o por talla (`column_thresholds`) (§4.12).

---

## 7. Diseño visual, mobile y filtros cruzados (`style`, `theme`, lint)

Capa de presentación del spec (SDD "Analytics mobile y widgets": §4.5, §5, §6, §9.3 y §5.12). Es opcional y **no sube `spec_version`**: todo vive en `style` y `theme`, que el gate SQL no valida salvo los `field_key` que nombran (binding completo, `unbound_fields`); los valida el ajv del MCP y el lint. Qué versión del MCP (`@dynamotechtvt/analytics-mcp`) necesitás:

| Capacidad | MCP |
|---|---|
| Lint de `analytics_check_spec`, ejemplo `design_v2_cartera`, claves v2 | ≥ 0.35.0 |
| `analytics_preview_layout`, `style.mobile`, `edit_component op:"move" mode:"phone"` | ≥ 0.40.0 |
| `analytics_generate_spec_draft` en v2 para tableros sin presence | ≥ 0.45.0 |
| `style.columns.<col>.hidden` y lint `ledger_emit_needs_key_column` | ≥ 0.46.0 |
| `analytics_generate_spec_draft` siempre en v2 (también con presence); ejemplos `minimal` y `presence_replica` en v2 | ≥ 0.50.0 |
| Un solo diseño en el lint: se retiran `v2_key_in_v1` y `style_key_ignored_in_design`, entran `design_v1_retired` y `style_key_ignored`; `hex_in_v2` avisa en cualquier spec; ajustes finos del `header` deprecados | ≥ 0.51.0 |
| El render sin v1: el `header` tampoco lee sus ajustes finos en el celular | ≥ 0.52.0 |
| `data-table`: `style.column_order` y `columns.<col>.width:"xl"`; lint `column_order_unknown_column` | ≥ 0.53.0 (PROD desde 2026-10-01) |

Punto de partida: `analytics_get_spec_format` → ejemplo `design_v2_cartera` (garantizado válido, sin un solo hex) y `mobile_overrides`. Copialo y reemplazá los `comp-*` y los alias `est`/`ing` por los del proyecto.

### 7.1 Un solo diseño (v2)

- **El diseño v1 ("clásico") se retiró** (SDD «retirar el diseño v1»). Todo spec se dibuja en v2, declare `theme.design` o no, en la SPA, el editor y los links públicos. No hay selector de diseño ni migración que pedir: los tableros de PROD ya están en v2.
- **`theme.design` es opcional y se ignora.** Escribí `"v2"` (es lo que escriben el editor, el draft y los ejemplos, y es lo único que habilita `surface:"dark"`, §7.2). `"v1"` sigue validando para no romper specs viejos, pero no cambia nada y da el warning `design_v1_retired`: quitalo o poné `"v2"`.
- **Todo nace v2.** Tablero nuevo, con o sin presence, en el editor y en el MCP: `theme: { design:"v2", surface:"auto", density:"comfortable", card:"outlined", canvas:"tinted" }`, conteos con `number_format:"entero"`, sin un solo hex. Ese tema es el mismo en la SPA y en el MCP (`NEW_BOARD_THEME`, `shared/spec-style`).
- **Sin spec también es v2.** Un tablero sin fila de spec (o con una que no valida) se dibuja con un spec v2 armado en memoria: la grilla de métricas o, con presence, la réplica de presencia (§1.3). El editor arranca del mismo preset v2 y lo escribe recién cuando el admin guarda.
- **`analytics_generate_spec_draft`** devuelve `{draft, valid, errors, lint, note}`: `valid` = ajv **y** 0 errores de lint (lo mismo que dice `analytics_check_spec`), `errors` = los de ajv, `lint` = `{errors, warnings, info}`. El draft sale con 0 errores y 0 warnings y **siempre en v2** (≥ 0.50.0), con presence incluida. No borres el `theme`.
- El diseño **no sube `spec_version`** (sigue `"2.0"`; `"2.1"` lo rechaza el gate).
- El mobile automático (celular a 2 columnas, orden de lectura por secciones) funciona sin que escribas nada.

### 7.2 Claves de `theme`

Amplía el `theme` mínimo de §4.6.

| Clave | Valores | Para qué |
|---|---|---|
| `design` | `"v2"` (`"v1"` retirado) | Opcional y se ignora: hay un solo diseño. `"v1"` da el warning `design_v1_retired`. Escribí `"v2"`: es lo que habilita `surface:"dark"`. |
| `surface` | `"auto"` · `"light"` · `"dark"` | `"auto"` (default) sigue el claro/oscuro del usuario; `"light"` fija el claro; `"dark"` fuerza el oscuro. **Shim:** en un spec que no declara `design:"v2"` explícito, `surface:"dark"` es la herencia de los presets clásicos y se lee como `"auto"`. Para forzar el oscuro, `design:"v2"` + `surface:"dark"`. |
| `accent`, `header_title_color` | `#RRGGBB` (`header_title_color` también `{light, dark}`) | Acento del tablero y color del título del `header`. |
| `mobile.slicers` | `{ <id>: { placement: "bar"\|"sheet"\|"oculto", order } }` | Dónde va cada filtro en el celular (§7.11). |
| `density` | `"comfortable"` · `"compact"` | Alto de tarjetas y filas de tabla (40 px / 32 px). |
| `card` | `"outlined"` · `"elevated"` · `"flat"` | Forma de las tarjetas. |
| `canvas` | `"tinted"` · `"plain"` | Fondo del lienzo. |
| `palette` | `"marca"` · `"okabe-ito"` · `"neutra"` | Paleta curada (8 colores) de los gráficos. Preferila a `palette_colors`. |
| `palette_colors` | 1..12 `#RRGGBB` | Reemplaza a `palette`; en orden y ciclando, se dibuja literal sin ajuste de contraste (el lint avisa si un color no llega a 3:1); `category_colors` gana sobre ella. |
| `locale` | `"es-CO"` · `"es-MX"` | Separadores de miles y decimales de tarjetas y tablas (las fechas no lo leen). |
| `rules` | `{ <nombre>: [regla, …] }` | Reglas de tono con nombre, citadas con `{ref}`. Nombre: `^[a-z][a-z0-9_]{0,31}$` (minúsculas y `_`). Hasta 20 reglas por nombre. |

**Enums cerrados y avisos de valor.** `icon`, `tone`, `palette` y demás enums son cerrados: ajv los valida al guardar. Lo que no es enum cerrado (nombres de formato, longitudes, rangos numéricos) se avisa con `style_value_out_of_range` (warning) en vez de rechazarse.

### 7.3 Tonos y reglas con nombre

- **Cinco tonos, y son todo el color del tablero:** `positive`, `negative`, `warning`, `info`, `neutral`. Cada uno lleva color con contraste verificado, ícono y etiqueta: nunca dependen solo del color. Un tono fuera de esos cinco lo rechaza ajv.
- **Regla** = `{ lte?, gte?, tone, label?, icon? }`. Gana **la primera** que coincide, así que ordenalas. `label` ≤ 24 caracteres y solo con `tone`. `icon` es `"auto"` o `"none"` y solo con `tone`. Escribí siempre `tone`: una regla con `color` hex todavía se dibuja (specs viejos), pero da el warning `hex_in_v2` y el editor ya no la ofrece.
- **Definí una vez en `theme.rules`, citá en todas partes con `{ref}`:**

```json
"theme": { "design": "v2", "rules": { "saldo": [
  { "lte": -0.01, "tone": "info",     "label": "A favor" },
  { "gte": 0, "lte": 0, "tone": "positive", "label": "Al día" },
  { "gte": 0.01, "tone": "negative", "label": "Debe" } ] } }
"style": { "thresholds": { "ref": "saldo" } }                          // tarjeta
"style": { "column_thresholds": { "saldo": { "ref": "saldo" } } }      // tabla ledger (llave = columna)
```

- Un `{ref}` a un nombre que `theme.rules` no define es el **error** `threshold_ref_unknown` (no pinta nada). Un `{ref}` bien escrito funciona siempre: no depende de `theme.design`.

### 7.4 Nada de hex: usá tonos

- El color sale del **tema y de los tonos**. Semáforo → `tone` o `{ref}`; series y barras → la `palette` del tema; énfasis → `emphasis:"hero"` o `display:"pill"`.
- **Qué controla el lint:** `hex_in_v2` (warning; conserva el nombre y avisa en cualquier spec) solo mira `color` **dentro de** `thresholds`, `column_thresholds` y `theme.rules`. Con eso el criterio E8 (0 errores y 0 warnings) se cumple.
- **Lo que el lint NO revisa, y aun así evitá:** `background_color` y `font_color` (son la banda del título de cada componente; se honran con un chequeo de contraste), `category_colors`, y `background`/`text_color` de `text` `variant:"band"`. Todas son hex a mano y se saltean la garantía de contraste de los tonos: reemplazalas por un tono (`callout` con `tone`, `role:"section"` con `tone`, reglas con `{ref}`) o por la paleta del tema.
- `accent` en `measure-card` y en los charts de series es válido (en la tarjeta de un valor tiñe el ícono). `kpi.accent`, `detail-table.accent` y `data-table.accent` están deprecadas (info `deprecated_style_key`; se siguen leyendo como fallback): usá `background_color`.
- `content_size` se traduce a `density:"compact"` del widget; la tarjeta de un valor (§7.5) no la lee (info `style_key_ignored`). Preferí `density` del tema.
- **Claves deprecadas y borradas (≥ 0.51.0).** Del `header`: `logo_align`, `logo_offset`, `logo_size_px` y `title_offset` (ajustes finos del header de antes; la barra del encabezado no los lee y el editor ya no los ofrece) son info `deprecated_style_key`: quitalas y usá `logo_size`. `kpi.show` y `detail-table.columns` se borraron del registro: ahora son warning `unknown_style_key`.

### 7.5 StatCard (`kpi` y `measure-card`)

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

`align` y `content_size` no aplican en la StatCard (alinea sola a la izquierda y mide la cifra por su cuenta): info `style_key_ignored`. Sí rigen en las caras que conservan su render (presencia, trío `stats`, N métricas). Tarjeta chica = `kpi`/`measure-card` con `w` ≤ 8 (de 24), sin `variant:"stats"` ni `show_operands`: en el celular van de a dos; una que queda sola ocupa todo el ancho.

### 7.6 Tablas (`data-table`)

- Claves de tabla: `density`, `zebra`, `sticky_first_column` (`"auto"` | booleano), `card_subtitle`. `card_title` titula cada fila cuando la tabla se dibuja como tarjetas en celular y tablet; `card_subtitle` es contexto (mes, fecha), no un monto ni la misma columna del título.
- `columns.<columna>` = `{ format, align, display, emphasis, width, priority, hidden }`. **La llave es el nombre de la columna tal como está en `query.columns`** (en el ledger: `estudiante_nombre`, `valor`, `pagado`, `saldo`; en `source:"rows"`: el `field_key`). Lo mismo para `column_labels`, `column_thresholds`, `card_title` y `card_subtitle`.
  - `format`: el mismo vocabulario que `number_format` (`"cop"`…). `align`: `left|right|center` (montos a la derecha).
  - `display`: `text` · `pill` · `bar`. **`pill` (y el tono) solo en las columnas `valor`/`pagado`/`saldo` del ledger** y con su `column_thresholds`; en otro caso cae a texto (info `pill_needs_ledger_thresholds`).
  - `emphasis`: `normal|strong`. `width`: `sm|md|lg|xl` (preferido; `xl` ≥ 0.53.0, para la columna que tiene que leerse entera, como el nombre del estudiante).
  - `priority` (1..99): **ordena** las columnas en celular y tablet, **nunca oculta**. 1 = la primera. Con más de 6 columnas declará `priority` en alguna (si no, info `table_columns_without_priority`).
  - `hidden:true` (≥ 0.46.0): la columna se pide al motor y **no se dibuja**. Para qué sirve: §7.12.
- Solo en el ledger: fila TOTAL con `total_row:true` + `total_label`, y `column_thresholds` (con `{ref}`: tono, no color).
- `column_order` (≥ 0.53.0): lista de columnas en el orden en que se dibujan, en escritorio, celular, tablet y CSV. Es solo presentación: no cambia la consulta ni el cross-filter. Una columna que la tabla no proyecta (ni en `query.columns` ni en `related_columns[].as`) se ignora y da el warning `column_order_unknown_column`; una oculta (`hidden`) se ignora sin aviso. En celular y tablet `priority` manda sobre este orden. La fecha antepuesta (`$response_date` no declarada) va siempre primera.
- En celular y tablet la tabla se dibuja como tarjetas o con scroll horizontal: diseñá también para ese ancho (`card_title`, `priority`).

### 7.7 Secciones y callout (`text`)

- **Sección** = un `text` con `style.role:"section"`: `content` es el título; agrupa todo lo que tiene debajo (dentro de su ancho, hasta la siguiente sección). Claves: `subtitle` (≤ 160), `icon` (lista cerrada), `tone`, `frame:true` (panel detrás de toda la sección), `collapsible:true` (se pliega en celular y tablet; en desktop no hace nada).
- Hacé el encabezado **tan ancho como su contenido** (`w` igual al de lo que agrupa; si no, info `section_narrower_than_content`). Un `text` `size:"lg"` sin `role` el motor lo trata como título solo para ordenar (info `implicit_section_title`): declaralo con `role`.
- **`frame:true` exige que nada ajeno cruce el rectángulo de la sección.** Si algo lo cruza es el **error** `section_frame_blocked` y el guardado se corta. Movelo afuera, ponelo debajo del título o sacá `frame`.
- **Callout** = `text` con `variant:"callout"` + `tone` (fondo, borde, ícono y etiqueta). Con `markdown:true` admite **negrita**, *cursiva*, listas con `-`, saltos de línea y links `https`. Jamás HTML. Sirve para "Cómo leer este tablero" y avisos. `subtitle`, `icon` y `frame` no aplican al callout.
- `variant:"band"` (banda de color sólido, con hex) sigue existiendo: preferí `callout` o `role:"section"`.

### 7.8 Gráficos

Según el tipo y la cara (el schema y `get_spec_format` lo dicen por clave):

- `number_format`: formato del tooltip, las etiquetas y el eje (líneas, áreas, columnas; en `distribution-bar`, barras y torta). `"cop_compacto"` en ejes de plata.
- `value_axis: { number_format, min, max, gridlines }` (series temporales y barras). `min`/`max` solo **amplían** el eje.
- `reference_lines`: hasta 3 `{ value, label, tone, dashed }` (`label` ≤ 40): poné siempre `label`, el color nunca va solo. `average_line:true`: línea del promedio.
- `labels`: `auto|none|value|percent` (series temporales, barras, torta). `percent` con una sola serie da siempre 100 %; con promedios o medianas no reparte un total (info `percent_labels_meaningless`).
- `legend`: `auto|none|top|bottom|right` (series temporales y torta).
- `stack: "none"|"stacked"|"percent"`: solo `area-chart` y `column-chart`, con ≥ 2 series. `series_style: [{as:"bar"},{as:"line"}]` (hasta 4): combinado, en el orden de `query.series`.
- Top-N: `max_items` + `others_label` (≤ 24) agrupan el resto en «Otros». Solo cuando `metric_type` es `distribution` o `sum_by_category`; con otra métrica no se aplica (info `top_n_skipped_metric`).
- Colores: siempre de la `palette` del tema; sin `category_colors` con hex.
- `label_overrides` (crudo → etiqueta): **una sola llave alcanza** para todas las variantes de mayúsculas
  del mismo valor crudo (`"si"` cubre `"SI"` y `"Si"`). Precedencia: el match exacto gana; si no hay,
  match sin distinguir mayúsculas; si dos llaves solo difieren en mayúsculas, gana la primera escrita.
  No mandes dos llaves así: no viajan por MCP (§6).

### 7.9 Lint de `analytics_check_spec`: severidades

`analytics_check_spec` corre ajv y después el lint de `shared/spec-style`, y devuelve `lint: { errors, warnings, info }` (cada aviso con `path` JSON, `code`, `message`). Solo los **errores** ponen `valid:false`.

| Severidad | Códigos | Qué hacer |
|---|---|---|
| **error** (NO OK) | `section_frame_blocked`, `threshold_ref_unknown`, `reference_filter_mismatch` | Se arreglan siempre. |
| **warning** | `design_v1_retired` (`theme.design:"v1"`), `hex_in_v2`, `unknown_style_key`, `style_value_out_of_range`, `freshness_ttl_no_effect` (un `freshness.ttl_seconds` declarado; **no cuenta para E8**), `spec_size_large` (≥ 100 KB), `pivot_column_missing`, `pivot_columns_overlap`, `mobile_bar_overflow` (> 2 slicers en la barra del celular), `mobile_variant_not_for_type`, `mobile_slicer_unknown_id`, `column_order_unknown_column` | Se arreglan: E8 pide 0 warnings (salvo `freshness_ttl_no_effect`, que no cuenta). |
| **info** | `implicit_section_title`, `section_narrower_than_content`, `kpi_band_too_wide` (> 6 tarjetas en una banda), `table_columns_without_priority` (> 6 columnas), `deprecated_style_key`, `style_key_ignored` (una clave que esa cara no lee: `align`/`content_size` en la StatCard, `subtitle` fuera de una sección; es **warning** cuando es una clave de tabla en una `data-table` `variant:"bar-list"`), `pill_needs_ledger_thresholds`, `percent_labels_meaningless`, `top_n_skipped_metric`, `share_total_skipped_metric`, `bar_list_needs_numeric_column`, `mobile_order_breaks_section`, `ledger_emit_needs_key_column` (§7.12) | Consejos: lo automático ya lo resuelve. No bloquean. |

**Al escribir** (`analytics_set_dashboard_spec`, también con `dry_run:true`, y `analytics_edit_component`): el mismo lint corre **antes** de la RPC, pero **solo `section_frame_blocked` corta** el guardado, con su JSON path, y solo si es un error **nuevo** (reescribir tal cual algo que ya estaba guardado nunca se rechaza; en `set_dashboard_spec` con `base_version > 0` se lee el spec vigente para saberlo). Los demás errores (`threshold_ref_unknown`, `reference_filter_mismatch`), los warnings y el info **no frenan**: vuelven como `lint_warnings` en la respuesta. Que no frenen no quiere decir que estén bien: corregilos igual, porque un `{ref}` roto o un porcentaje entre filtros distintos se ven mal.

### 7.10 Receta E8: un tablero desde cero

1. Punto de partida: `analytics_generate_spec_draft` (sale en v2, con el tema y los formatos por nombre) o, si el tablero es un ledger, `analytics_get_spec_format` → `design_v2_cartera`; ajustá `comp-*`, alias y textos.
2. `theme` con `design:"v2"` y `rules` con nombre; todo el color por `tone` / `{ref}`; `number_format` por nombre.
3. Secciones (`role:"section"`, `w` del ancho del contenido), tarjetas con `icon`/`caption`, tablas con `columns` y `priority`, un `callout` "Cómo leer".
4. `analytics_check_spec` hasta **`valid:true`, 0 warnings** (`summary` empieza con `OK: 0 errores, 0 warnings`).
5. `analytics_set_dashboard_spec` con `dry_run:true`, y después el write real (`base_version` vigente). Lo que ajv y el lint no ven (que los `field_key` existan, `unknown_dataset`) lo confirma el servidor al escribir.

### 7.11 Mobile a medida (`style.mobile`, `analytics_preview_layout`)

**Cuándo.** El celular y la tablet ya salen bien solos (orden de lectura por secciones, tarjetas de a 2). Escribí `style.mobile` **solo si el dueño lo pide** o si el orden automático no cuenta bien la historia (p. ej. la tasa arriba de todo). **No sube `spec_version`** y no depende de `theme.design`. En escritorio nunca se lee: cero cambio de píxeles allá. Sin `style.mobile` todo sigue automático.

**`style.mobile`** (dentro de `style` del componente; cualquier clave desconocida es `unknown_style_key`):

| Clave | Valores | Qué hace |
|---|---|---|
| `order` | entero 0..9999 | Posición en el celular y la tablet (el mismo orden en los dos). |
| `span` | `"full"` \| `"half"` | Phone: `half` = el ítem entra a las corridas de a 2; `full` = ancho completo. |
| `tablet_span` | `"third"` \| `"half"` \| `"full"` | Tablet (6 columnas: 2/3/6). Si falta, se deriva de `span`. |
| `height` | entero 1..60 | Filas de 24 px. En gráficos y mapas es el área de trazado; en lo demás, el mínimo del bloque (nunca scroll vertical anidado). Ausente = el alto por tipo. |
| `hidden` | `true` | No se dibuja en phone ni tablet. **No es control de acceso**: el dato viaja igual. Queda la salida "Ver versión de escritorio" en el menú. |
| `variant` | por tipo | `data-table`: `cards` \| `scroll` (la `detail-table` no tiene variantes). `distribution-bar`: `bars` \| `cards` \| `pie` \| `treemap` \| `bar-list`; **`matrix` no**. `kpi`/`measure-card`: `compact` \| `hero`. El resto de los tipos no tiene variantes. |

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

Los filtros cruzados combinan las selecciones de **varios visuales** (capas) y de varios valores dentro de uno. **No hay clave de spec ni cambio de servidor**: es comportamiento de la SPA sobre el mismo canal runtime de R11 (mismas 4 ops, mismos topes). Rige en todo tablero con `interactions` y sin selección no cambia ni un píxel. Como autor solo decidís **quién emite** y, en el ledger, **una columna oculta**.

**Quién emite** (`interactions.emit:false` lo apaga en cualquier componente; `interactions.listen:false` hace que no reciba las capas de los demás):

- **`distribution-bar`** (barras, torta, treemap, `bar-list`, tarjetas y matriz) y las `metric` con `metric_type:"distribution"` o `"sum_by_category"`: emiten por default. La matriz emite `field_key` y `group_by`, salvo la matriz de suma (`column_by`, §4.12): esa **no emite** y exige `interactions.emit:false` explícito. Las series temporales y el mapa también emiten, con opt-in: `timeseries` con `emit:true` y una serie definida por exactamente 1 filtro `eq`; `geo` con `emit:true` + `query.place` + `tooltip.field_key` = `place.field_key` (§3.3).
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

### 7.13 Lectura de tableros de riesgo y operación (migraciones 527–542, oct-2026)

Claves que llegaron para reproducir tableros hechos a mano (HTML) con el motor declarativo. Todas son **opt-in**: sin la clave el payload y el render no cambian. La forma exacta vive en `analytics_get_spec_format` (ejemplo `riesgo_aga_paridad`, que las usa todas); acá va **cuándo** usar cada una.

**Tarjetas (`kpi`, `measure-card`)**

- `query.sparkline` `{buckets, last_days, date_field}` (solo `count|sum|avg`): la serie bajo la cifra, sobre el campo de fecha **del negocio**, no la de envío.
- `query.companions` `{clave: metric_type}` (1..3, escalares, sin `union`/`dataset`/`group_by`): cifras extra con el mismo campo y los mismos filtros, que la tarjeta pinta con `style.secondary` (`"mediana {med|0} · máximo {max|0}"`; en un `calc`, `{value%inh|0}` = valor como % del operando `inh`).
- `metric_type:"median_upper"`: mediana **sin interpolar** (el valor central superior, `dd[⌊n/2⌋]`), la que calcula una hoja de cálculo o un script a mano. `median` sigue interpolando; elegí la que use la referencia contra la que te comparan.
- Filtro estático `op:"age_days_gt"` sobre un campo fecha: «abiertas hace más de N días» sin columna calculada.

**Matriz y pendiente (`distribution-bar`)**

- `variant:"matrix"` + `matrix_color:"position"` (color por la banda del producto fila × columna, con `thresholds.ref` a una regla de 4 bandas), `matrix_domain` `{rows, cols}` (fija el orden y muestra las celdas vacías), `matrix_opacity:"count"`, `matrix_axis_labels:"value"|"label"` (números 1–5 en vez de «1 - Muy baja»). Para la matriz de suma (saldo de inventario, `column_by`), ver §4.12.
- `metric_type:"avg_by_category"` + `compare_field_key` + `variant:"slope"` (`slope_labels`, `value_axis.max`): promedio de dos medidas por categoría, «inherente → residual».

**Panel de detalle (`style.detail_panel`)**

- `mode:"cut"` en la matriz: el clic en una celda abre el corte con `card` (plantilla de tarjeta por registro), `groups` (desgloses, con `limit`), `split` (abiertas/cerradas con color), `bands`, `sort_by` y `count_label`. Plantillas: `{row}`/`{col}` (etiqueta), `{row_value}`/`{col_value}` (valor), `{product}`, `{band}`, `{count}`.
- `mode:"record"` en `data-table` y `map`: el registro de UNA respuesta con `title`, `eyebrow`, `quote`, `tallies` (hasta 4, con `when {field, value, not}`), `sections` (ítems con `format` `{value}`, `{raw}` y `{band}`) y `bands`. `select` marca su celda en la matriz, `lookup {field}` completa columnas que la fila no trae (vía drill por ese campo) y `jump` es un botón que filtra el tablero a la celda P × C del registro.
- Modificadores en cualquier plantilla: `{lower:campo}`, `{band:campo}`, `{raw:campo}` (el valor sin la etiqueta de la opción: «P4» en vez de «P4 - Alta»), `{age:campo}`.

**Tabla y mapa**

- `style.max_rows` (1..500): la tabla dibuja solo las primeras N filas **después** de ordenar (`sort_by`), p. ej. «las 14 alertas más antiguas». No hay «ver todas»: si hace falta el resto, otra tabla o el drill.
- `interactions.emit:false` en una tabla cuyas columnas tienen slicer (incluso oculto): sin esto, un clic en la celda filtra el tablero en vez de abrir el registro.
- `map`: `style.basemap:"co-departments"` (contorno de Colombia en el bundle, sin tiles), `query.value` (un número por punto, para colorear con `thresholds`), `query.record_columns` (los valores de la respuesta en los puntos de UNA respuesta, para `detail_panel` `record`) y `style.stroke_when` (borde en los puntos que cumplen, p. ej. abiertas). **Carga diferida (#17915):** en `geo` con `record_columns`, `query.record_load:"lazy"` saca los registros del sobre del mapa y el panel los pide al abrir el punto (en vivo, por el mismo RPC); `query.record_eager_columns` (1..3 claves de `record_columns`) deja esas en el sobre, y si usas `style.stroke_when` su `field` tiene que estar en `record_eager_columns` o la spec es `invalid_spec`. Default `"eager"` (como siempre). Fuente: descripción de `analytics_get_spec_format` en `analytics-dynamo` `main`.
- **`query.place {field_key, catalog:"co-municipios"}` (541): fuente de coordenadas de respaldo.** Una respuesta sin lat/lng en `field_key` se dibuja en la cabecera del municipio que dice ese campo («Municipio/ Departamento/ País» o código DIVIPOLA; 1.122 municipios DANE). El dato capturado gana. Un homónimo sin departamento («Rionegro») o un texto desconocido no dibuja punto: si el form trae el municipio sin departamento, sumale el departamento en el texto o en el recurso. Usalo cuando el form tiene el municipio pero nadie captura GPS.

**Barra de filtros**

- `slicers[].presets` `[{label, last_days|null}]` en un `date_range`: el control pasa a ser botones (30/90/180/Todo); `last_days` cuenta como el `default`.
- `slicers[].clears` `[field_key]`: elegir este slicer suelta los de esos campos (zona → ciudad).
- `filter_bar.clear:"when_dirty"`: «Quitar filtros» solo aparece fuera del estado inicial.
- Slicers `hidden:true`: un campo que el tablero filtra (por la matriz, el registro o el salto) sin mostrar el control.

**Escribirlas por MCP:** el gateway valida con el JSON-Schema del `analytics-mcp` que tiene **pineado** mcp-dynamo. Una clave o un valor recién mergeado en analytics-dynamo da `must NOT have additional properties` / `must be equal to one of the allowed values` hasta que mcp-dynamo sube el pin y se despliega el gateway, aunque la DB ya lo acepte. No es un spec inválido: es el pin.
