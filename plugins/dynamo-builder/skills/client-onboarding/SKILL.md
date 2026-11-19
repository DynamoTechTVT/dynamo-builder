---
name: client-onboarding
description: Use when onboarding a new Dynamo client or tenant through the MCP gateway before building anything for it, including creating the organization and project with the auth_* tools (auth_create_organization, auth_create_project, auth_set_project_app, auth_invite_user, auth_add_project_member, auth_set_app_access), granting per-app access, assigning Forms roles and menu access, granting Analytics dashboard access, initializing PQRS or CRM (pqrs_initialize_project, crm_initialize_tenant), minting machine tokens (dynamo_token_mint), or diagnosing why an invited user cannot get in. Covers the 18 core auth_* tools and their gates (the gateway exposes 27; the 9 synthetic-user and session tools are listed in 1.1 only), the mandatory order, silent skips, the is_admin demotion trap, destructive cascades, irreversible or non-idempotent steps and what has no tool. Step 0 for forms-builder and analytics-builder; for a zero-context agent running in a global-admin session.
---

# client-onboarding — alta de un cliente/tenant en Dynamo por MCP

Playbook **general, cross-cliente**, para un agente **sin ningún contexto previo**: deja listo un
cliente (organización → proyecto → apps → personas → accesos → inicialización por app) para que
después se construyan sus formularios (`forms-builder`) y tableros (`analytics-builder`). Es el
**paso 0**: sin esto, esas skills fallan con `42501`, devuelven listas vacías o dejan al cliente
"dado de alta" sin que nadie pueda entrar.

**Qué NO cubre:** el board del cliente en ops (planner, sprints, réplica; ver §11), construir forms
o dashboards (otras skills), ni lo que no tiene tool (§1.5 y §18).

**Versión de referencia (2026-10-12):** forms-mcp 1.52.14 · analytics-mcp 0.73.0 · auth-mcp 1.11.0
(gateway PROD, `mcp.dynamotech.co`) · pqrs-mcp 1.1.4 · crm-mcp 0.10.0. Código: auth-dynamo `main`
`ef528e6`, forms-dynamo `main` `d3c83444`, analytics-dynamo `main` `91c298f1`, mcp-dynamo `main`
`9abc28a`, ops-dynamo `main` `6cde33e`. Si `dynamo_session_status` reporta otras versiones (§0),
revisá las tablas de §1 antes de confiar en ellas.

**Actualización 2026-11-18.** Versiones servidas por el gateway, leídas del `package-lock.json` de `mcp-dynamo`:
en PROD (`main`) forms-mcp 1.53.63 · analytics-mcp 0.105.22 · auth-mcp 1.16.3 · ops-mcp 3.83.0 · **pqrs-mcp 1.16.2**
· **crm-mcp 0.10.1**; en QA (`qa`) forms-mcp 1.53.69 · analytics-mcp 0.105.24 · ops-mcp 3.84.0 · **pqrs-mcp 1.17.0**
· **crm-mcp 0.11.1** (los últimos publicados en el registro al 2026-11-18 eran pqrs-mcp 1.17.0 y crm-mcp 0.11.1: aún no
promovidos a PROD). Las tablas de §1 siguen verificadas contra el 2026-10-12; no se re-contaron las tools `auth_*`.
**Adjuntos de un cliente:** la vigencia de los links públicos de adjuntos (30 días por defecto) se fija por proyecto
u organización con `forms_get/set_attachment_link_ttl` y `forms_get/set_org_attachment_link_ttl` (la de organización,
solo global admin): ver `forms-builder` §4.6. No forma parte del alta, pero conviene acordarla con el cliente.

**Regla de oro para lo no confirmado:** si un nombre de parámetro o un código de error no está
escrito acá, leé el schema real con `ToolSearch` (§0) y, ante la duda, **leé el recurso antes de
escribir**. Marcas usadas: `[verificado]` = leído en el código de `main` o en el schema vivo del
gateway; `[inferido]` = deducido del SQL, no ejecutado; `[no verificado]` = no se pudo confirmar.

---

## 0. Cargar las tools y verificar sesión y ambiente (antes de CUALQUIER escritura)

```
ToolSearch({query: "+auth_", max_results: 30})
ToolSearch({query: "+dynamo_ session token", max_results: 5})
ToolSearch({query: "forms_ role", max_results: 20})
ToolSearch({query: "+pqrs_initialize", max_results: 5})
ToolSearch({query: "+crm_initialize", max_results: 5})
```

Una skill que asume las tools cargadas falla con `InputValidationError` en la primera llamada.
Si el catálogo que ves está atrás del servidor (pasa: el cliente cachea la lista de tools), abrí
una sesión nueva y compará con `versiones` de `dynamo_session_status`.

Después:

```
dynamo_session_status({})
```

Mirá tres cosas del resultado:

| Campo | Qué verificar |
|---|---|
| `ambiente` | `DEV`, `QA` o `PROD ⚠️`. **El `project_id` y el `organization_id` de un mismo cliente son DISTINTOS en QA y en PROD** (lo declara `crm_initialize_tenant`): el alta se hace una vez por ambiente y nunca se reusan ids. |
| `dominios.auth.is_global_admin` | Tiene que ser `true`. Casi toda el alta es **solo global-admin** (§1). Un project-admin solo puede una parte (§2, tabla de roles). |
| `versiones` | `auth` hoy es `1.16.3` (PROD y QA). Otra versión ⇒ cambió el catálogo: revisá el inventario de §1. |

Qué **no** te dice: `usuario.email` sale siempre `null`; no resuelve nombres de proyecto ni de
organización (eso es `auth_list_projects` / `auth_list_organizations`, solo global-admin);
`dominios.auth.admin_project_ids` lista UUIDs de los proyectos donde sos project-admin, sin nombre.
No hay probe de ops, pqrs ni crm en esta tool. [verificado]

---

## 1. Inventario de la superficie

### 1.1 Las tools `auth_*` que expone el gateway

El gateway expone 27 tools `auth_*` (auth-mcp 1.16.3 trae 28; `auth_session_status` **no se invoca**: su resultado sale en
`dynamo_session_status.dominios.auth`). La tabla cubre 18 (6 de lectura + 12 de escritura); las otras 9, de usuarios
sintéticos y sesiones (usuario y clave de Dynamo, sin correo), están fuera del alcance de esta skill: lecturas
`auth_check_synthetic_username`, `auth_list_synthetic_users`, `auth_list_user_sessions`; escrituras
`auth_create_synthetic_user`, `auth_reset_synthetic_password`, `auth_set_synthetic_user_status`,
`auth_export_synthetic_users`, `auth_set_org_login_prefix`, `auth_revoke_user_sessions`. `auth_list_users` no lista sintéticos. "Por filtro" = sin permiso
devuelve **0 filas** (indistinguible de "no hay"); "duro" = lanza `forbidden`.

| Tool | Gate | Lo que hay que saber |
|---|---|---|
| `auth_list_organizations` | global-admin, duro | Incluye desactivadas (`deactivated_at`) y `project_count`. Única lectura de branding. |
| `auth_create_organization` | global-admin | `{name, slug, primary_color?, primary_color_dark?}`. `slug` único en toda la plataforma (repetido ⇒ 23505 sin detalle). **No idempotente.** |
| `auth_set_organization_branding` | global-admin | **Solo colores.** Logos, favicon, `app_name`, logo de PDF: consola. |
| `auth_set_organization_deactivated` | global-admin | `{organization_id, deactivated}`. Desactivar exige 0 proyectos. Reversible. |
| `auth_delete_organization` | global-admin | **IRREVERSIBLE.** Ver §15. |
| `auth_list_projects` | global-admin, por filtro | Resuelve nombre → `project_id`. Devuelve `organization_id`, `member_count`, `app_count`. Lista vacía casi siempre = "no sos global-admin". |
| `auth_create_project` | global-admin | `{name, organization_id, description?}`; `organization_id` obligatorio. **No idempotente.** Nace sin apps y con los global-admin como project-admin. |
| `auth_list_project_apps` | **solo global-admin**, por filtro | Un project-admin recibe 0 filas. |
| `auth_set_project_app` | **solo global-admin** | `{project_id, app, enabled, confirm_cascade?}`. Deshabilitar es destructivo (§15). Habilitar falla con `app_not_contracted` si la organización no tiene la app contratada en DynamoLegal (§5). |
| `auth_list_users` | global-admin, por filtro | `LIMIT 100` ordenado por email, **sin paginación**: usá siempre `search`. |
| `auth_invite_user` | **solo global-admin** | Crea o reactiva `profiles` + membresía + apps. **No crea cuenta** (§6.3). |
| `auth_add_project_member` | global-admin o project-admin | Usuario existente. Solo un global-admin crea admins. Upsert. |
| `auth_set_app_access` | global-admin o project-admin | App habilitada y usuario miembro, en ese orden. `app:"auth"` promueve/degrada a project-admin; un project-admin no le revoca `auth` a un par. |
| `auth_list_project_members` | global-admin o project-admin, por filtro | `is_global_admin` es identidad, no autoridad. |
| `auth_list_project_app_access` | global-admin o project-admin, por filtro | Los global-admin **no aparecen** (acceso implícito). `origin` es siempre `"project"`: ignorala. |
| `auth_remove_project_member` | global-admin o project-admin | También borra roles y accesos de menú de Forms (§6.4). No saca a un global-admin; un project-admin no puede sacar a otro project-admin (`forbidden`), solo retirarse él. |
| `auth_set_user_name` | global-admin, o project-admin que administre TODOS los proyectos del usuario | `{user_id|email, name}`. Si el usuario está en un proyecto ajeno, `forbidden`: lo hace un global-admin. Nunca renombra a un global-admin (`cannot_rename_global_admin`). Sin autoservicio. No migra PDFs ni correos ya emitidos. |
| `auth_set_user_deactivated` | global-admin | `{email, action: "deactivate"|"reactivate", user_id?}`. A nivel **plataforma**; reversible. Guardas `cannot_deactivate_self`, `last_global_admin`, `email_mismatch`. |

**Apps válidas** (enum de 12, igual en todas las tools que reciben `app`):
`forms, analytics, crm, ai, legal, auth, ops, mcp, pqrs, presentation, academy, api`. Cualquier otro valor lo
rechaza el zod antes de tocar la red. `auth` **no es "una app más"** (§7.3); `ops` es solo staff de
Dynamo y `presentation` es donde el cliente ve el plan (§11); `mcp` habilita tokens de máquina (§12).

### 1.2 Tools del gateway para sesión y tokens (4)

| Tool | Gate | Para qué |
|---|---|---|
| `dynamo_session_status` | autenticado | Ambiente, identidad y versiones (§0). |
| `dynamo_token_mint` | global-admin y scope de tu sesión | Token de máquina `dyn_mt_` (§12). Sin `idempotency_key` (devuelve una credencial). |
| `dynamo_token_list` | global-admin | Nunca devuelve token ni hash. |
| `dynamo_token_revoke` | global-admin | `{id}` entero > 0. |

### 1.3 Tools de otros dominios que el alta usa

| Dominio | Tools del alta | Sección |
|---|---|---|
| Forms (acceso) | `forms_create_project_role`, `forms_delete_project_role`, `forms_list_project_roles`, `forms_set_user_role`, `forms_set_form_role`, `forms_list_form_roles`, `forms_grant_menu_access`, `forms_list_menu_access`, `forms_set_responses_level` (9) | §8 |
| Analytics (acceso) | `analytics_grant_project_dashboards_access`, `analytics_revoke_project_dashboards_access`, `analytics_list_project_dashboards_grants`, `analytics_list_project_dashboards_grantable_principals`, `analytics_list_project_member_candidates`, `analytics_grant_dashboard_role_access`, `analytics_revoke_dashboard_role_access`, `analytics_list_dashboard_grantable_roles`, `analytics_list_dashboard_principals`, `analytics_set_dashboard_inherit_form_roles`, `analytics_list_dashboard_inherited_readers` | §9 |
| PQRS | `pqrs_initialize_project`, `pqrs_list_project_users`, `pqrs_grant_role`, `pqrs_list_roles`, `pqrs_upsert_catalog_item`, `pqrs_list_catalog` (de 46) | §10.1 |
| CRM | `crm_initialize_tenant`, `crm_tenant_status` (de 24) | §10.2 |

El gateway monta ~372 tools en PROD (399 en QA; ver `EXPECTED_TOOL_COUNT` en `manifest.ts`); acá solo se usan las de arriba.

### 1.4 Lo que agrega el gateway a TODAS las escrituras

- **`idempotency_key`** opcional en toda escritura (16–128 caracteres, `^[A-Za-z0-9._:-]+$`;
  recomendado: un UUID v4 nuevo **por intento lógico**). Ventana 24 h. Misma key + mismo input ⇒ devuelve
  el resultado registrado sin re-ejecutar; misma key + otro input ⇒ `IDEMPOTENCY_KEY_REUSED`; en curso ⇒
  `IDEMPOTENCY_IN_PROGRESS`; huérfana ⇒ `IDEMPOTENCY_OUTCOME_UNKNOWN` (leé el recurso). Si la tool devuelve
  error, la key se libera. Garantía: a lo sumo una ejecución, **no** exactly-once. [verificado]
- **El scope OAuth `read` SÍ bloquea toda tool de escritura del gateway (auth, forms, analytics, pqrs, crm):** responde
  `isError` «tu sesión es de solo lectura (scope `read`)» (`WRITE_SCOPE_REQUIRED`) antes de tocar la base. Ops aplica su
  propio gate por `caps` dentro del paquete; solo `dynamo_token_revoke` y `dynamo_token_mint` (gate propio por `caps`)
  quedan fuera del gate central. Es un techo adicional, no la autorización: la RPC/RLS con tu identidad sigue decidiendo. [verificado]
- **Errores de Postgres con `details:null`:** 23505 (slug repetido), 23503 y 23514 llegan sin la columna
  en conflicto. Si un 23505 no dice cuál, **leé el recurso** (`auth_list_organizations`, etc.) antes de
  reintentar.
- **Un error de red en una escritura no prueba que no se aplicó.** Leé el recurso antes de reintentar o
  usá `idempotency_key`.

### 1.5 Gaps: lo que NO tiene tool (se hace en la consola o con un ticket)

Logos, favicon, `app_name` y logo de PDF de la organización; perfil legal de la organización (NIT,
representante legal); renombrar una organización (ninguna tool cambia `name`;
`auth_set_organization_branding` solo colores); `multi_client`; rol global; **editar, mover de
organización o borrar un proyecto**; vínculo manual de identidad (`admin_link_identity`) y su log. Las
rutas de subida de logos son flujo de UI. Veredicto y motivo de cada una:
`auth-dynamo:mcp/src/surface-catalog.ts` (`missing` = deuda reconocida, `exempt` = no corresponde). Si el
cliente necesita alguna: pedíselo a Daniel o abrí un ticket; no inventes un workaround por data plane.

---

## 2. Modelo de capas (por qué el orden es obligatorio)

```
organización  →  proyecto  →  apps habilitadas en el proyecto  →  membresía (is_admin)  →  acceso por app
(organizations)  (projects)      (project_apps)                    (project_users)         (project_app_users)
```

`project_app_users` es la **única fuente de verdad** del acceso por app. Cada capa exige la de arriba:
no hay proyecto sin organización activa, no se otorga una app que el proyecto no tiene habilitada, no se
da acceso a quien no es miembro. La base lo hace cumplir; el problema es que **algunas violaciones se
saltean en silencio** (§7.2).

| Rol | Puede |
|---|---|
| global-admin | Todo. Miembro auto-provisionado de **todo** proyecto y **no removible**; acceso implícito a toda app (no aparece en `project_app_users`). |
| project-admin (`project_users.is_admin`) | En SU proyecto: agregar/sacar miembros (sin crear admins ni sacar a otro project-admin), otorgar/revocar apps ya habilitadas, ver miembros y accesos, renombrar a compañeros si administra todos los proyectos del usuario. No habilita apps, no ve `auth_list_project_apps`. |
| usuario | Nada administrativo. |

Triggers con efecto masivo (todos `[verificado]`):

- Habilitar una app ⇒ se otorga a **todos** los project-admin del proyecto.
- Deshabilitar ⇒ borra **todos** los accesos de esa app en el proyecto (no se restauran).
- `is_admin:true` ⇒ la persona hereda **todas** las apps habilitadas del proyecto, no solo las de `apps`, salvo `ops`, que solo admite global-admins (`ops_global_admin_only`).
- La app `auth` es el par bidireccional de `is_admin`: otorgarla promueve, revocarla degrada.

---

## 3. Organización

```
auth_list_organizations({})
```

Buscá por nombre y `slug` antes de crear: `auth_create_organization` no es idempotente (dos llamadas con
el mismo `name` crean **dos** organizaciones; el `slug` repetido falla con 23505 sin decir cuál).

```
auth_create_organization({
  name: "Cliente Ejemplo S.A.S.",
  slug: "cliente-ejemplo",
  primary_color: "#0F3D6E",
  primary_color_dark: "#7FB3E8",
  idempotency_key: "<uuid-v4 nuevo>"
})
→ { ok: true, organization_id, name, slug, primary_color, primary_color_dark }
```

- Anotá `organization_id`. Los colores no se validan por formato (solo `min(1)`): mandá hex válido.
- Retoque posterior de colores: `auth_set_organization_branding({organization_id, primary_color?,
  primary_color_dark?})` (al menos uno). Logos y `app_name`: consola.
- Crear la organización crea también su cliente demo en DynamoLegal; si legal falla, la organización no se crea.
- **Ciclo de vida:** una organización **desactivada no recibe proyectos** (`organization_deactivated`).
  Desactivar exige 0 proyectos; reactivar siempre se puede. El borrado duro es §15.
- **Verificá:** `auth_list_organizations` devuelve la fila con tu `id` y `deactivated_at: null`.

---

## 4. Proyecto

Un **proyecto = un cliente** para el resto de la plataforma (forms, dashboards, pqrs, crm cuelgan de
`project_id`). Confirmá antes que el nombre no exista en esa organización:

```
auth_list_projects({})        // filtrá por organization_id en el resultado
auth_create_project({
  name: "Cliente Ejemplo — Operación",
  organization_id: "<organization_id>",
  description: "Proyecto principal del cliente",
  idempotency_key: "<uuid-v4 nuevo>"
})
→ { ok: true, project_id, name, organization_id, note }
```

- `organization_id` es obligatorio en la tool (la RPC lo acepta `NULL` y caería por default a la
  organización "dynamo": casi nunca es lo que querés).
- Nace **sin ninguna app** y con los global-admin como project-admin. Anotá `project_id`: es el
  parámetro de casi todas las tools de forms, analytics, pqrs y crm.
- No hay tool para editar ni borrar un proyecto (§1.5): un proyecto creado por error se reutiliza o se
  borra por consola.
- **Verificá:** `auth_list_projects` lo muestra con `app_count: 0`.

---

## 5. Apps habilitadas en el proyecto

**Antes de otorgar acceso a nadie.** Solo global-admin. Una llamada por app. Habilitar una app (o mover el proyecto a otra organización) falla con `app_not_contracted` (42501) si la organización no la tiene contratada en DynamoLegal: hace falta el SKU activo y, en una organización real, el contrato u otrosí firmado. Las apps gratuitas siempre se pueden habilitar; las internas solo en la organización interna de Dynamo. Ni un global-admin lo saltea: resolver la contratación en DynamoLegal y reintentar.


```
auth_set_project_app({ project_id: "<project_id>", app: "forms",     enabled: true })
auth_set_project_app({ project_id: "<project_id>", app: "analytics", enabled: true })
```

| App | Cuándo habilitarla |
|---|---|
| `forms` | El cliente captura datos (forms). Sin la app, el usuario no es entitled: no lee forms privados ni recursos compartidos. |
| `analytics` | El cliente ve tableros. Sin el entitlement, `dashboard_role` devuelve `NULL` aun para admins. |
| `pqrs` / `crm` | Solo si el cliente usa ese producto (§10). |
| `academy` / `api` | Existen en el catálogo; fuera del alcance de esta skill. |
| `presentation` / `ops` | Solo para el planner del cliente (§11): `ops` es **solo staff de Dynamo**. |
| `mcp` | Solo para el usuario dueño de un token de máquina (§12). |
| `auth` | **No la habilites "por las dudas"**: habilitarla en el proyecto la materializa a los project-admin, y otorgarla a un usuario lo promueve (§7.3). |
| `ai`, `legal` | Otras apps del catálogo; fuera del alcance de esta skill. |

- Habilitar una app **no le da acceso a ningún usuario** (salvo a los project-admin ya existentes,
  incluidos los global-admin): el acceso por persona es §7.
- **Verificá:** `auth_list_project_apps({project_id})` lista las apps con `enabled_at` (solo
  global-admin; un project-admin ve `[]`).

---

## 6. Personas

### 6.1 ¿La persona ya existe?

```
auth_list_users({ search: "persona@cliente.com" })      // siempre con search: LIMIT 100 sin paginación
```

Devuelve `id`, `email`, `name`, `role`, `proyectos` y `deactivated_at` (con fecha = desactivada, no
borrada). El email se normaliza a minúsculas; más de un perfil para el mismo email ⇒ `ambiguous_email`
(sin traducción). Para una persona que ya existe y está activa, usá `auth_add_project_member`; no
asumas que `auth_invite_user` sobre un perfil activo es un no-op `[no verificado]`.

### 6.2 Persona nueva

```
auth_invite_user({
  email: "persona@cliente.com",
  project_id: "<project_id>",
  apps: ["forms", "analytics"],
  is_admin: false,
  name: "Nombre Apellido",
  send_notification: false,
  idempotency_key: "<uuid-v4 nuevo>"
})
→ { ok: true, user_id, invited, reactivated, email_sent, email_sent_reason, note }
```

- Todo en **una transacción**: perfil + membresía + apps habilitadas. Si el perfil existía desactivado,
  lo **reactiva** (`reactivated: true`).
- `name` es atómico: si el rename falla, se revierte el alta. Sin `name`, el nombre queda como la parte
  local del email (y así aparece en selectores, PDFs y correos de tarea): pasalo siempre que sepas el
  nombre real; corregirlo después es `auth_set_user_name`, pero no migra lo ya emitido.
- `send_notification` (default `false`) manda el correo de invitación **best-effort**: nunca falla la
  tool. Con un token `dyn_mt_` **nunca envía** (`session_unsupported`); el acceso queda otorgado igual.
  Avisale a la persona por otra vía.
- `user_id` del resultado es lo que piden §7 a §10: guardalo.

### 6.3 Invitar NO crea una cuenta

Crea el `profiles` con el email. El **primer login** (Microsoft o Google) vincula la identidad externa
al perfil **por email, solo si el IdP lo marca verificado**. Si no vincula, la app muestra el estado
`unlinked` (§14) y el vínculo manual (`admin_link_identity`) es solo consola. Pedile al invitado que
**entre primero por una app o por el portal de auth, no por el conector MCP**: el auto-vínculo por email
está apagado para Google en el conector y, según el código, inoperante para Entra. [verificado el
código; **no verificado** end-to-end si un invitado puede entrar primero por el conector]

### 6.4 Persona existente, y sacar a alguien

```
auth_add_project_member({
  project_id: "<project_id>",
  user_id: "<user_id>",
  apps: ["forms"],
  is_admin: false
})
```

- `auth_add_project_member` acepta `email` en lugar de `user_id` (solo útil para un global-admin; ver `user_not_found`) y `name` opcional, atómico: si el rename falla, el alta se revierte. Un project-admin solo puede pasar `name` si administra todos los proyectos del usuario.
- ⚠️ **`is_admin` omitido vale `false` y DEGRADA.** Llamado por un global-admin (y `auth_invite_user`
  siempre lo es), el upsert fija `is_admin` al valor enviado: **re-agregar a un project-admin sin
  `is_admin: true` le quita la administración** y la app `auth`, sin error ni aviso `[inferido]` del SQL
  (`ON CONFLICT … SET is_admin = CASE WHEN v_is_global THEN EXCLUDED.is_admin ELSE project_users.is_admin END`).
  Un project-admin que llama nunca cambia el `is_admin` de una fila existente. **Pasá siempre
  `is_admin` explícito** y, ante la duda, `auth_list_project_members` primero.
- Un project-admin que identifica por `email` recibe `user_not_found` aunque el usuario exista
  (la resolución por email filtra a global-admin): usá `user_id`.
- `is_admin: true` solo lo puede crear un global-admin. **No lo uses para personas del cliente** salvo que
  deban administrar el proyecto: hereda todas las apps habilitadas salvo `ops`, que solo admite global-admins: dar `ops` a una persona del cliente (`auth_set_app_access`, `auth_add_project_member`, `auth_invite_user`) falla con `ops_global_admin_only`.
- ⚠️ **`auth_remove_project_member` también limpia Forms** (desde 2026-10-11): borra los `user_roles` y
  los `menu_permissions` de esa persona en ese proyecto. Re-agregarla **no los restaura**: hay que
  re-asignar roles (§8) y accesos de menú. El docstring de la tool todavía dice solo "borra su fila de
  project_users". No saca a un global-admin (`cannot_remove_global_admin`, ni siquiera otro global-admin).
- Salir de la plataforma entera: `auth_set_user_deactivated` (reversible), nunca remover de proyecto por
  proyecto.

---

## 7. Acceso por app

### 7.1 Otorgar y revocar

```
auth_set_app_access({ project_id: "<project_id>", user_id: "<user_id>", app: "pqrs", granted: true })
```

Orden obligatorio: la app habilitada en el proyecto (`app_not_enabled_for_project`) **y** la persona
miembro (`user_not_project_member`). Idempotente en ambos sentidos: revocar algo que no existía devuelve
`ok` igual.

### 7.2 El salteo silencioso (la trampa del alta)

En `auth_add_project_member` y `auth_invite_user`, las apps de `apps[]` que **no estén habilitadas en el
proyecto se saltean sin error** (la RPC devuelve `void` y la tool responde `ok: true`). Resultado típico:
el alta "salió bien" y nadie tiene acceso. **Siempre verificá con:**

```
auth_list_project_app_access({ project_id: "<project_id>" })
```

Si falta la app, volvé a §5 y después a §7.1. (`auth_set_app_access` sí falla con
`app_not_enabled_for_project`.)

### 7.3 La app `auth`

Otorgar `auth` **promueve** a project-admin; revocarla **degrada** (salvo a un global-admin). Si solo
querías darle una herramienta, no la uses. Al promover, el usuario además hereda todas las apps
habilitadas.

---

## 8. Roles de Forms y acceso a menús

Los roles de Forms (`public.roles`) gobiernan qué forms privados ve cada persona, a quién se asignan
tareas de pool, y —desde el retiro de los grupos propios de Analytics— **a quién se le abren los
dashboards** (§9). Todas estas tools requieren la app `forms` y que la persona sea miembro.

| Paso | Tool | Gate |
|---|---|---|
| Crear rol | `forms_create_project_role({project_id, name})` → `{id, project_id, name, …}` | global-admin o project-admin (estricto) |
| Asignar/quitar rol a una persona | `forms_set_user_role({project_id, user_id, role_id, assigned})` | idem |
| Listar roles y miembros | `forms_list_project_roles({project_id})` | quien ve el proyecto (un no-admin solo se ve a sí mismo) |
| Asignar rol a un form | `forms_set_form_role({form_id, role_id, assigned})` | `forms-management` delegado también |
| Menús delegados | `forms_grant_menu_access({project_id, menu_key, grantee_type, grantee_id, granted})` | global-admin o project-admin (estricto) |
| Nivel de Respuestas | `forms_set_responses_level({project_id, grantee_type, grantee_id, level})` | idem |

```
forms_create_project_role({ project_id: "<project_id>", name: "Operadores" })
forms_set_user_role({ project_id: "<project_id>", user_id: "<user_id>", role_id: "<role_id>", assigned: true })
forms_grant_menu_access({ project_id: "<project_id>", menu_key: "forms-management",
                          grantee_type: "role", grantee_id: "<role_id>", granted: true })
forms_set_responses_level({ project_id: "<project_id>", grantee_type: "role",
                            grantee_id: "<role_id>", level: "viewer" })
```

- `menu_key` delegables (5): `forms-management`, `task-templates`, `tasks-management`,
  `notifications-management`, `shared-resources`. `project-users` no tiene efecto y se rechaza.
  `forms-management` permite gestionar forms, carpetas, roles de form, PDF y notificaciones, leer **todas**
  las respuestas y desactivarlas; `tasks-management` también lee todas las respuestas.
- **Nivel de Respuestas** (excluyentes por grantee): `none` (default: solo lo propio), `viewer` (lee todo,
  no descarga ni desactiva), `general` (lee todo, descarga CSV y desactiva). Se fija con
  `forms_set_responses_level`, **no** con `forms_grant_menu_access`.
- `forms_set_user_role` exige que `role_id` sea del `project_id` y que la persona sea **miembro**, aun
  para revocar (42501 si no).
- Crear un rol lo asigna automáticamente a **todos los project-admin actuales** (incluidos los
  global-admin); un admin promovido después **no** recibe los roles existentes. Nombre duplicado en el
  proyecto ⇒ 23505. **No hay rename.**
- `forms_delete_project_role` se bloquea con `ROL_EN_USO_NO_SE_PUEDE_BORRAR` (23503) si hay personas no
  admin, forms, tareas o plantillas usándolo. Borrar un rol además **revoca en silencio** los grants de
  Analytics dados a ese rol `[inferido]`.
- **Un form nuevo o copiado nace privado y sin roles**: nadie que no sea admin o asignado de tarea puede
  responderlo hasta que le asignes roles con `forms_set_form_role` (ver `forms-builder`).
- **Verificá:** `forms_list_project_roles({project_id})` (rol → miembros) y
  `forms_list_menu_access({project_id})` (grantee → keys y `responses_level`).

---

## 9. Acceso a Analytics

Tres capas, todas deben cumplirse:

1. **Entitlement:** app `analytics` habilitada en el proyecto (§5) **y** otorgada a la persona (§7). No
   existe tool `analytics_*` para esto; es el dominio auth.
2. **Rol en el dashboard:** `admin` (global-admin o project-admin; ningún grant de Analytics produce
   `admin`), `contributor` o `viewer`. **`contributor` equivale a `viewer` en la práctica** (todas las
   escrituras de autoría exigen `admin`). Publicar lo puede un global-admin o project-admin.
3. **Camino de acceso:** el único agrupador es el **rol de Forms** (§8). Los grupos propios de Analytics
   y los grants a persona **están retirados**; no existen tools para crearlos.

Receta para abrir los tableros de un cliente a un grupo de personas:

```
forms_create_project_role({ project_id: "<project_id>", name: "Lectores" })            // si no existe
forms_set_user_role({ project_id, user_id, role_id: "<role_id>", assigned: true })      // por persona
analytics_grant_project_dashboards_access({
  project_id: "<project_id>", principal_type: "role",
  principal_id: "<role_id>", level: "viewer"
})
```

- El grant de grano **proyecto** alcanza a todos los dashboards, **presentes y futuros**. Para un solo
  dashboard: `analytics_grant_dashboard_role_access({dashboard_id, role_id, level})`. Solo global-admin o
  project-admin; el rol debe ser del proyecto (`invalid_role_project`); `admin` se rechaza.
- **Herencia:** todo dashboard nuevo nace con `inherit_form_roles = true`: quien tenga un rol asignado al
  form lo ve como `viewer`. Apagarla (`analytics_set_dashboard_inherit_form_roles`) puede dejar a gente
  afuera y tumbar links públicos vivos: leé antes `analytics_list_dashboard_inherited_readers`.
- **Por máximo de caminos:** revocar un camino no garantiza perder el acceso. Después de revocar, releé
  `analytics_list_dashboard_principals({dashboard_id})` y `analytics_list_project_dashboards_grants({project_id})`.
- Un dashboard solo se crea si el form tiene `has_analytics = true` (`forms_set_form_analytics`) y quien
  lo crea es admin o tiene un rol del form: ver `analytics-builder`.
- **Verificá:** `analytics_list_project_dashboards_grants({project_id})` y, para saber quién es
  project-admin, `analytics_list_project_member_candidates({project_id})` (devuelve `user_id`, `display_name`, `email` e `is_project_admin`).
  Algunos docstrings de estas tools mencionan grupos y `principal_type:"user"`: están desactualizados;
  vale el schema.

---

## 10. Inicialización por app

PQRS y CRM tienen un paso propio **después** de habilitar la app (§5) y dar el entitlement (§7). Ambos
dicen en su descripción que son "el paso 3 del alta de un cliente; los pasos 1–2 son de auth".

### 10.1 PQRS

```
auth_set_project_app({ project_id: "<project_id>", app: "pqrs", enabled: true })
pqrs_initialize_project({ project_id: "<project_id>", idempotency_key: "<uuid-v4 nuevo>" })
→ { project_id, initialized: true }        // false = ya estaba inicializado; no toca nada
auth_set_app_access({ project_id: "<project_id>", user_id: "<user_id>", app: "pqrs", granted: true })
```

- **Idempotente y no destructiva**: si ya estaba, devuelve `initialized: false` y **no** resetea. Solo
  global-admin. Materializa la plantilla del producto: 5 tipos de solicitud, campos del formulario
  público, plantillas de correo, SLA por defecto de 15 días calendario y destinatarios de alertas por rol.
  **No crea causas ni áreas.**
- El código solo comprueba que el proyecto exista, **no** que la app esté habilitada `[verificado]`:
  respetá el orden igual, o el equipo no podrá entrar.
- Catálogo propio del cliente (idempotente por `(proyecto, kind, code)`; el `code` se normaliza a
  mayúsculas; **exige el proyecto ya inicializado**):

```
pqrs_upsert_catalog_item({ project_id: "<project_id>", kind: "area", code: "ADMIN", label: "Administración" })
pqrs_list_catalog({ project_id: "<project_id>", kind: "area" })        // de acá salen los area_id
```

- Roles internos de PQRS (`pqrs_grant_role`, gate asistente de procesos o global-admin; idempotente). Es
  **aparte** del entitlement (`auth_set_app_access`). El rol `responder` **exige** `area_id` (de
  `pqrs_list_catalog`, del mismo proyecto); los demás roles la rechazan:

```
pqrs_list_project_users({ project_id: "<project_id>" })      // a quién ofrecer
pqrs_grant_role({ project_id: "<project_id>", user_id: "<user_id>", role: "responder", area_id: "<area_id>" })
```

  Roles: `assistant`, `responder` (exige `area_id`), `management`, `hr`, `commercial` (solo radica, sin área). El rol `hr` solo
  lo otorga un hr del proyecto o un global-admin (un asistente no puede). `pqrs_revoke_role` existe; no se puede quitar el último asistente.
- El formulario público de PQRS es **propio** (`pqrs_list_form_fields`/`pqrs_update_form_field`), no un
  form de DynamoForms: no lo construyas en Forms.
- **Verificá:** `pqrs_list_roles({project_id})` y `pqrs_list_catalog({project_id})`.

### 10.2 CRM

```
auth_set_project_app({ project_id: "<project_id>", app: "crm", enabled: true })
auth_set_app_access({ project_id: "<project_id>", user_id: "<admin_user_id>", app: "crm", granted: true })
crm_initialize_tenant({
  tenant_project_id: "<project_id>",
  nombre: "Cliente Ejemplo",
  admin_user_id: "<admin_user_id>"
})
→ { tenant_project_id, initialized }
crm_tenant_status({ tenant_project_id: "<project_id>" })
```

- **NO es idempotente:** si el tenant ya está inicializado **falla** (para no pisar configuración viva).
  Solo global-admin. Hace lo mínimo: la configuración del tenant y **un** rol administrador; no crea
  etapas, transiciones, catálogos ni módulos.
- **Exige el entitlement `crm` del `admin_user_id` ya otorgado** y no lo otorga. Como los global-admin no
  tienen fila en `project_app_users`, el admin del tenant debe ser una persona con la app `crm`
  otorgada, no un global-admin `[inferido]`. Identificá al admin por `user_id`, nunca por email.
- `crm_tenant_status` devuelve `pendientes`; que falten roles, etapas y transiciones recién inicializado
  **no es un error** (las carga el admin del tenant con `crm_configure_stages` y
  `crm_configure_transitions`; sin ellas nadie puede crear ni mover oportunidades). Devuelve
  `["sin acceso"]` sin revelar si el tenant existe cuando quien llama no tiene entitlement.
- **[no verificado]** que CRM funcione hoy en PROD: el parámetro de despliegue del pool dedicado `gw_crm`
  declaraba no tener contraseña y no hay gate equivalente al de PQRS. Probalo primero en QA y no prometas
  CRM en PROD sin verificarlo.

---

## 11. El board del cliente (ops) — puntero

El planner del cliente en ops (apps `ops` y `presentation`, copia de configuración de una plantilla,
sprints, etapas, **modo réplica irreversible**, publicación y correo de avance) es la skill
`ops-planner-builder` de este mismo plugin. El runbook interno de Dynamo es
`apps/productos/ops-dynamo/skills/alta-cliente-planner/` en Contextos. Reglas que se cruzan con esta
skill:

- La app `ops` y `is_admin` en un proyecto con réplica son **solo staff de Dynamo**: ninguna persona del
  cliente recibe `ops` ni `is_admin`. El cliente ve su plan en `presentation`.
- Los pasos de organización y proyecto (§3–§5) son los mismos que los «Paso 1/2» de `ops-planner-builder`:
  **no los repitas**; seguí con el «Paso 3 — Configuración desde la plantilla» de `ops-planner-builder` (§4)
  sobre el `project_id` ya creado.

---

## 12. Tokens de máquina (`dyn_mt_`) para integraciones del cliente

Para scripts, cargas M2M o CI que escriben en nombre de un usuario (ver `forms-legacy-migration`).

```
dynamo_token_mint({ user_id: "<user_id>", scope: "write", label: "carga-cliente-ejemplo",
                    expires_at: "2026-12-31T00:00:00Z" })
```

- `expires_at` es **obligatorio**, futuro y ≤ 90 días. El token se devuelve **en claro una sola vez**:
  guardalo en el secreto del sistema que lo usa; nunca en el repo, un PR, un log ni un ticket. Si
  aparece en un transcript, cuenta como expuesto: `dynamo_token_revoke({id})`.
- **Trinquete:** no se acuña un scope mayor que el de tu sesión. Una sesión OAuth `read` no acuña nada;
  `write` acuña `read`/`write`; `admin` solo desde un `dyn_mt_` `admin`.
- El token **actúa como su usuario dueño en TODOS los dominios** (no solo ops); la autorización la decide
  la RLS sobre ese usuario. Un `dyn_mt_` de un global-admin es un global-admin: usá un usuario con el
  mínimo acceso necesario.
- **Entitlement `mcp`:** aplica a TODO principal del conector (OAuth, CLI y `dyn_mt_`), no solo a tokens de máquina. En QA
  (`enforce`), quien no es global-admin necesita la app `mcp` otorgada en algún proyecto: sin ella recibe 401 en `/mcp`,
  `invalid_grant` en el refresh o página 403 en el login. En PROD hoy solo audita (`observe`) y pasará a `enforce` por orden
  de Daniel. Un invitado sin `mcp` no puede usar el conector en QA. Otorgala con `auth_set_app_access({app: "mcp", …})` (requiere la app habilitada en el
  proyecto).
- Uso: `Authorization: Bearer dyn_mt_…` en `POST https://mcp.dynamotech.co/mcp`, con
  `Accept: application/json, text/event-stream` (obligatorio) y JSON-RPC (`tools/call`).
- Listar y revocar: `dynamo_token_list({})` (global-admin), `dynamo_token_revoke({id})`.
- **Sin límite de ritmo** del lado del gateway sobre `/mcp`: un bucle M2M no tiene freno; poné el tuyo.

---

## 13. Verificación final (no digas "listo" sin esto)

Lo que **creés** que quedó no es lo que quedó. Correlas en este orden y compará contra lo pedido:

| # | Llamada | Qué debe pasar |
|---|---|---|
| 1 | `auth_list_organizations({})` | La organización existe, `deactivated_at: null`, `project_count` correcto. |
| 2 | `auth_list_projects({})` | El proyecto existe con el `organization_id` correcto y `app_count` = apps esperadas. |
| 3 | `auth_list_project_apps({project_id})` | Exactamente las apps pedidas, ni más ni menos. |
| 4 | `auth_list_project_members({project_id})` | Staff y personas del cliente; `is_admin` solo donde se quiso. |
| 5 | `auth_list_project_app_access({project_id})` | **Cada persona tiene cada app que se le pidió** (acá se descubren los salteos silenciosos). |
| 6 | `forms_list_project_roles({project_id})`, `forms_list_menu_access({project_id})` | Roles, miembros y niveles esperados. |
| 7 | `analytics_list_project_dashboards_grants({project_id})` | Los roles con acceso al proyecto. |
| 8 | `pqrs_list_roles`, `pqrs_list_catalog` / `crm_tenant_status` | Según §10. |

La prueba definitiva es que **la persona entre**. Pedile al cliente que pruebe y, si falla, §14.

---

## 14. Diagnóstico: "el usuario invitado no puede entrar"

Desde `@dynamotechtvt/auth` 4.0.0 las apps muestran un estado de acceso (el viejo `NoAccessModal` ya no
existe). Son 9, y gana el primero que aplique: `unavailable`, `consent_required`, `idp_error`,
`account_inactive`, `unlinked`, `no_projects`, `app_not_granted`, `app_not_in_project`, `not_admin`. Es
UX: el enforcement real sigue en las RPC. Siete corresponden a un paso del alta que faltó (tabla).
`unavailable` (red o gateway caído: no se pudo verificar la sesión o los permisos; reintentar, no tocar
el alta) e `idp_error` (falla fatal del proveedor de identidad: Conditional Access, cuenta deshabilitada,
`access_denied`) no se arreglan con tools de auth:

| Estado | Causa | Arreglo |
|---|---|---|
| `unlinked` | Perfil sin identidad vinculada (primer login no vinculó) | §6.3; vínculo manual solo consola |
| `account_inactive` | Usuario desactivado | `auth_set_user_deactivated({email, action: "reactivate"})` (o re-invitar: reactiva) |
| `no_projects` | Sin membresía | `auth_add_project_member` / `auth_invite_user` |
| `app_not_granted` | Miembro sin la app | `auth_set_app_access` (§7) |
| `app_not_in_project` | Tiene la app en otro proyecto, no en el activo | §5 y §7 sobre el proyecto correcto |
| `not_admin` | Pantalla de administración sin ser admin | Revisar si de verdad debe ser project-admin |
| `consent_required` | TI del cliente no aprobó la app en su tenant Entra | Pedir el consentimiento de administrador; skill `consentimiento-admin-cliente` en Contextos (auth-dynamo), no en este plugin |

---

## 15. Irreversible, no idempotente o destructivo

| Operación | Qué pasa | Segundo factor / alternativa |
|---|---|---|
| `auth_create_organization` / `auth_create_project` | Dos llamadas = **dos** recursos. | `auth_list_*` primero + `idempotency_key`. |
| `auth_delete_organization` | **IRREVERSIBLE.** Borra la organización y su backup de branding (el perfil legal solo queda en el audit log). Exige organización **ya desactivada**, 0 proyectos y que su cliente en DynamoLegal sea solo el demo sin documentos (ese se libera solo). Un cliente real o interno, o con documentos, falla con `legal_client_has_history` (o `organization_has_legal_client` por la FK): resolverlo en DynamoLegal, que no tiene tool para esto. Segunda llamada: `organization_not_found`. | `confirm_organization_id` idéntico al uuid (nunca slug ni nombre). Alternativa no destructiva: `auth_set_organization_deactivated`. **No la llames "por las dudas"**: solo por pedido explícito de Daniel. |
| `auth_set_project_app {enabled:false}` | Borra **todos** los accesos de esa app en el proyecto; volver a habilitarla no los restaura; con `auth` además degrada a los project-admin. | Exige `confirm_cascade: true`. Antes, guardá el resultado de `auth_list_project_app_access`. |
| `auth_remove_project_member` | Borra membresía **y** roles/menús de Forms (§6.4). | Guardar `forms_list_project_roles` y `forms_list_menu_access` antes. |
| `forms_delete_project_role` | Revoca en silencio grants de Analytics a ese rol. | Listar grants antes (§9). |
| `crm_initialize_tenant` | Falla si ya estaba; no hay reset. | `crm_tenant_status` antes. |
| `dynamo_token_mint` | Credencial visible una sola vez. | `dynamo_token_revoke`. |
| Todo lo anterior en PROD | PROD no es un ensayo (`PROD ⚠️` en `dynamo_session_status`). | Ensayá en QA; ids distintos por ambiente. |

**Requiere global-admin:** casi todo §3–§6, §10 y §12. Si tu sesión no lo es, no intentes
workarounds: pedí el alta a un global-admin (Daniel).

---

## 16. Playbook end-to-end (en orden)

1. **Cargar tools** (§0) y `dynamo_session_status({})`: confirmar `ambiente`, `is_global_admin: true` y
   `versiones.auth`. Si es PROD y el alta no fue pedida para PROD, **parar**.
2. **Reunir datos:** nombre y `slug` de la organización, colores, nombre del proyecto, apps que usa el
   cliente (§5), personas con su email, nombre real y rol (usuario, project-admin, staff), roles de Forms
   y quién lee tableros (§8–§9), si usa PQRS o CRM.
3. `auth_list_organizations` → si no existe, `auth_create_organization` (§3). Anotar `organization_id`.
4. `auth_list_projects` → si no existe, `auth_create_project` (§4). Anotar `project_id`.
5. `auth_set_project_app` por cada app del cliente (§5), **antes** de dar acceso a nadie.
6. Personas (§6): `auth_list_users {search}` → `auth_invite_user` (nuevas) o `auth_add_project_member`
   (existentes). `is_admin` explícito siempre. Anotar cada `user_id`.
7. **Verificar** con `auth_list_project_app_access` (§7.2). Corregir con `auth_set_app_access`.
8. Roles de Forms (§8): `forms_create_project_role`, `forms_set_user_role`, menús y nivel de Respuestas.
9. Acceso a Analytics (§9): `analytics_grant_project_dashboards_access` con el rol de Forms.
10. Inicialización por app (§10): `pqrs_initialize_project` y/o `crm_initialize_tenant`; roles y catálogos.
11. Board del cliente: skill `ops-planner-builder` (§11).
12. Token de máquina, solo si hay una integración (§12).
13. **Verificación final** (§13) y prueba de ingreso real del cliente.
14. **Avisar lo que queda manual:** logos y `app_name`, perfil legal, vínculo manual de identidad si hubo
    `unlinked`, consentimiento del tenant Entra del cliente, y que las personas entren primero por una app
    o el portal (§6.3). Seguir con `forms-builder` / `analytics-builder`.

---

## 17. Errores comunes / anti-patrones

- **Otorgar apps antes de habilitarlas** en el proyecto: `auth_invite_user`/`auth_add_project_member`
  responden `ok: true` y nadie recibe acceso. Se ve solo en `auth_list_project_app_access`.
- **Omitir `is_admin`** al re-agregar a un project-admin: lo degrada sin aviso (§6.4).
- **Dar `is_admin: true` o la app `auth` a una persona del cliente "para que pueda todo":** hereda todas
  las apps (salvo `ops`, solo global-admins) y administra el proyecto.
- **Habilitar `ops` o dar `is_admin` en un proyecto de cliente con planner:** viola la regla de staff
  (§11).
- **Reintentar a ciegas** una creación tras un error de red o un 23505 sin detalle: leé el recurso o usá
  `idempotency_key`.
- **Reusar un `project_id` de QA en PROD** (o al revés): son distintos por ambiente.
- **Llamar `auth_list_users` sin `search`** y creer que viste todos (solo los primeros 100).
- **Confiar en una lista vacía de `auth_list_projects` o `auth_list_project_apps`:** casi siempre es "no
  sos global-admin", no "no hay".
- **Sacar a alguien del proyecto para "refrescarlo"** y re-agregarlo: perdió sus roles y menús de Forms.
- **Borrar un rol de Forms o deshabilitar una app para "limpiar"**: revoca accesos de otros en silencio.
- **Esperar que el scope OAuth `read` sea la autorización:** bloquea escrituras, pero no concede nada; decide la RPC/RLS.
- **Creer que invitar crea la cuenta**, o probar el primer ingreso del invitado por el conector MCP.
- **Reintentar `crm_initialize_tenant`** o buscar un reset de PQRS: uno falla y el otro no hace nada, a
  propósito.
- **Pegar un token `dyn_mt_` o cualquier credencial** en un doc, ticket o log.
- **Construir la radicación de PQRS como un form de DynamoForms:** PQRS tiene su formulario propio.
- **Llamar `auth_delete_organization` por iniciativa propia.**

---

## 18. Gaps y no verificado (al 2026-10-12)

- Sin tool: §1.5 (logos, perfil legal, rename de organización, editar/mover/borrar proyecto, vínculo
  manual de identidad).
- `[inferido]`, no ejecutado: la degradación por `is_admin` omitido; el borrado de un rol de Forms que
  revoca grants de Analytics; que el admin del tenant CRM no pueda ser un global-admin.
- `[verificado]` (S4, 2026-10-25): un dueño desactivado pierde `dyn_at_` y `dyn_mt_` (401, y su familia OAuth se revoca) en ≤30 s por réplica (cache `userStatusTtlMs`, `identity.ts`); reactivarlo no resucita la sesión.
- `[no verificado]`: si un invitado puede entrar primero por el conector MCP; que CRM funcione hoy en PROD; la
  versión de ops-mcp desplegada en PROD (`dynamo_session_status` la reporta "no disponible"); la versión
  de `@dynamotechtvt/auth` desplegada en cada app.
- `organization_deactivated`, `ambiguous_email` y `cannot_rename_global_admin` llegan como
  `Error de Auth: <código>` sin traducción: son esos strings.
- Si cambia el catálogo de apps (una fila nueva en `public.apps` más el enum de `mcp/src/apps.ts`), el
  enum de `app` de las tools cambia con el paquete: releer el schema (§0).
