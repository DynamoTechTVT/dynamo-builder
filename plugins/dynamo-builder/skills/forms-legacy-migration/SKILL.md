---
name: forms-legacy-migration
description: Use when moving DATA (records, attachments, inactive flags) from KontrolID/Smap, or another legacy system, into an existing DynamoForms project via forms-dynamo's scripts/legacy-migration/ pipeline — extract, transform with fieldMapping, load via the M2M API, deactivate legacy-inactive rows, verify parity, promote QA→PROD, backfill photos/signatures, wipe/roll back — and when choosing between that pipeline, forms_submit_private_response over MCP (or a dyn_mt_ token) and the Excel bulk upload. Covers the KontrolID API contract, config keys, the --confirm-prod-write guard (exit 3), client_local_id idempotency, PK side effects (P0007), server-side row rejections, load pacing, attachment upload proof, and load side effects (the three effects of p_skip_notifications, consent attestation, cross-form cascades and the scheduled-rule engine M1 firing on loaded rows). NOT for translating a form DEFINITION (XForm/XLSForm to schema): use xlsform-translator; building the destination form: use forms-builder.
---

# forms-legacy-migration — extraer datos de KontrolID/Smap y cargarlos en DynamoForms

Playbook cross-cliente para que un agente **sin contexto previo** del repo `forms-dynamo` mueva
**datos** (registros, adjuntos, bajas) desde un sistema legado (KontrolID/"KID" = Smap Server es el
caso implementado) hacia formularios de DynamoForms que **ya existen**, y después promueva el
proyecto a producción con paridad verificada.

Todo el código vive en **`scripts/legacy-migration/`** de `forms-dynamo`. Esta skill describe **cómo
usarlo**, no lo reimplementa. Los casos concretos de cliente viven en sus configs y en Contextos,
**nunca acá** (§15).

**Regla de oro:** cada script tiene una cabecera larga que explica *por qué* hace lo que hace, con el
bug real que lo motivó. Si algo no calza, leé la cabecera antes de inventar un flag o un atajo. Los
"atajos obvios" de este dominio casi siempre terminan igual: un **no-op silencioso que se ve como éxito**.

**Convención de citas:** las rutas de código son relativas a `scripts/legacy-migration/`. Todo lo que
esta skill afirma está verificado contra `forms-dynamo` `origin/main` (`origin/qa` no difiere en esa
carpeta). Lo que solo existe sin commitear en una máquina está aparte, en §4.3.

**Versión de referencia (2026-11-18):** gateway PROD `forms-mcp 1.53.63` / `analytics-mcp 0.105.22` /
`auth-mcp 1.16.3` (QA: `forms-mcp 1.53.69` / `analytics-mcp 0.105.24` / `auth-mcp 1.16.3`); código en
`forms-dynamo` main `d96f8248`, `analytics-dynamo` main `71553bbe`, `mcp-dynamo` main `7dc421e`,
`ops-dynamo` main `3f6a49d5` y `auth-dynamo` main `1b864bcf`. Las
migraciones y las firmas de tools que se citan salen de esos commits. Los kill-switches de
`forms_runtime_flags` nacen apagados y **su estado en PROD no está verificado**: cada vez que aparece
uno, se dice.

---

## 0. Frontera — qué es de esta skill y qué no

| Tema | Skill dueña |
|---|---|
| Mover **datos**: extraer del legado, `fieldMapping`, cargar, bajas, paridad, promoción, adjuntos, wipe | **esta** (`forms-legacy-migration`) |
| **Elegir el camino de ingreso** de datos (pipeline M2M, tool MCP, token `dyn_mt_`, carga masiva Excel) | **esta**, §0.1 |
| Traducir la **definición** de un formulario (XForm/XLSForm/pyxform → schema de Dynamo): `extract-schema.mjs`, `lib/xform-parser.mjs`, `relevant`/`calculate`/`constraint`/`pulldata`, inventario de muchos XLS | **`xlsform-translator`** |
| **Construir** el form destino (tools MCP `forms_*`, tipos de campo, PK, modos, recursos compartidos) | **`forms-builder`** |

**Precondición de todo lo que sigue:** el form destino **existe** y tiene configurados `pk_field_id`,
`form_mode`/`form_mode_config` y `has_analytics`. Esta skill carga datos en forms ya armados; no los
diseña. Si el form no existe: la estructura se traduce con `xlsform-translator` y se construye con
`forms-builder`, y recién después se vuelve acá.

`extract-schema.mjs` es un paso del pipeline que **produce el insumo** de `xlsform-translator` (borrador
de schema + warnings en `schema-drafts/`). Cómo usarlo, sus límites y qué hacer con cada aviso: en esa
skill. Una sola conexión con esta: la contraprueba `diffDraftVsBronze` (catálogo diseñado vs usado en el
bronze) es el detector de un `mapValues` incompleto (§6).

### 0.1 Caminos de ingreso de datos — elegir antes de armar nada

Un registro puede entrar a un form de DynamoForms por cinco caminos. **No son intercambiables**: cambian
quién puede pedir `skip_notifications`, si hay idempotencia y qué reconocen después los scripts de esta
skill. El resto del documento describe el primero; los otros cuatro existen y se eligen por lo que la
carga necesita, no por comodidad.

| Camino | Quién / credencial | Idempotencia | Efectos | Conviene cuando |
|---|---|---|---|---|
| **Pipeline `scripts/legacy-migration/`** (esta skill) | Service principal M2M con Bearer de Entra (`client_credentials`) contra `func-forms-dynamo-<env>` `/api/rpc/*` | `client_local_id` UUIDv5 determinístico; reanuda solo | `p_skip_notifications:true` (tres efectos, §13.1); cascadas y reglas programadas **sí** (§13.17, §13.18) | Histórico grande, recargas, bajas del legado, paridad, promoción, adjuntos |
| **`forms_submit_private_response`** (tool MCP) | Sesión MCP del agente o token `dyn_mt_`. El form tiene que ser **privado** (`is_public=false`), activo y estar en su ventana de disponibilidad | Solo la `idempotency_key` opcional del gateway (24 h). Sin `client_local_id` | `skip_notifications` solo lo acepta un **global-admin** (§13.1). La fila queda `submitted_offline=false`: `wipe.mjs` no la ve y `patch-fields` no la toca. Solo escribe `response_data`: sin adjuntos, firmas ni ubicaciones | Pocas decenas de registros, una corrección puntual, o un form sin pipeline armado. **No** para recargas: reintentar pasadas las 24 h duplica (o versiona por PK) |
| **Token de máquina `dyn_mt_`** | `dynamo_token_mint({ user_id, scope, expires_at })`: solo global-admin, `scope` hasta el que ya tiene su sesión, `expires_at` ≤ 90 días. El token se devuelve **una sola vez** y actúa como su usuario dueño | La del tool que llames | Los del tool | Un script que necesita tools MCP sin sesión interactiva. **La Function App no lo acepta** (solo Entra y Google): no sirve para el pipeline |
| **Carga masiva Excel** (wizard de la SPA) | Admin del proyecto en la UI; `user_id` = quien crea el job | Ninguna; todo-o-nada por archivo | Sin notificaciones custom pero **crea tareas**; marca `response_data._bulk_upload_source`. Con consentimiento configurado exige la misma `client_attestation` (§13.1) | El cliente carga sus propios maestros. No soporta adjuntos, firma, ubicación, derivados, `user`, `role` ni `auto_id`; archivo de 10 MB como máximo. No es migración |
| **Modo baja/alta** (`submit_deactivation_form` / `submit_activation_form_batch`) | Usuario en la SPA; **sin tool MCP** | — | Desactiva o reactiva el registro destino por PK y guarda una respuesta de auditoría | Operación del cliente, no migración (§5.9) |

**Qué comparten los caminos que insertan respuestas:** los efectos del INSERT en `form_responses` no
dependen de quién lo hizo. Las cascadas (§13.17) y las reglas programadas (§13.18) actúan igual venga la
fila del pipeline, de MCP o de Excel.

**Cómo elegir:**

1. **Histórico completo del legado, o cualquier carga que haya que poder repetir, auditar o revertir →
   pipeline.** Es el único con `--dry-run`, state, idempotencia por `client_local_id`, bajas
   (`legacyStatus`), paridad y promoción.
2. **Un puñado de registros, una corrección o un alta suelta, con una sesión global-admin → MCP**, una
   fila por vez y con `idempotency_key`. Si el volumen crece, parar y armar el pipeline: un bucle MCP no
   tiene `client_local_id` y no se puede recargar sin duplicar. Ritmo y reintentos en §8.5.
3. **Un script que tiene que llamar tools MCP sin sesión → `dyn_mt_`**, con el vencimiento más corto que
   alcance y el `scope` mínimo (`write` solo si escribe). Se revoca al terminar (`dynamo_token_revoke`).
   No es un camino de carga por sí mismo: es una credencial para el camino 2.
4. **El cliente final carga sus propios maestros → Excel.** No es trabajo de migración.
5. **Cambiar el estado vigente (retiro o reingreso) de un registro → modo baja/alta en la SPA.** En una
   migración, el estado del legado se aplica con `legacyStatus` (§5.9).

Una fila cargada por MCP no la reconocen `wipe.mjs` ni `patch-fields.mjs` (`submitted_offline=false`). Una
de Excel solo la ve `wipe.mjs` con `wipeAlsoBulkUpload` (§12.1), y `patch-fields` tampoco. **No mezcles
caminos sobre el mismo form sin anotar cuál cargó qué.**

---

## 1. Autorización y escalera de escritura

- **Toda escritura contra PROD requiere autorización explícita de Daniel**, ítem por ítem. Un plan
  aprobado para QA no autoriza PROD. QA/sandbox **siempre primero**, con paridad verificada.
- **Guard de código `--confirm-prod-write <projectId>`** (`lib/prod-write-guard.mjs`): todo script que
  escribe sale con **exit 3** si el destino parece PROD y no se le pasa `--confirm-prod-write
  <destination.projectId>` (el valor debe ser **idéntico** al del config). Se considera "no-PROD" solo si
  `destination.environment ∈ {qa, dev, development}` **y** `functionAppBaseUrl` no contiene `prod`;
  cualquier otro caso cuenta como PROD. `--dry-run` no se bloquea. Lo usan 15 scripts: las etapas que
  escriben (`clone-project`, `wipe`, `load`, `deactivate-legacy-inactive`, `patch-fields`),
  `widen-maxlength`, `set-repeater-max`, `clone-project-roles`, los 3 backfills, `backfill-local-attachments`,
  `add-historico-fields`, `add-select-filters` y `pload`. `run.mjs` lo reenvía.
  Los scripts de **promoción** (`promote-*`, `migrate-*`, `fix-*`) **no** lo tienen: usan su propio
  `--confirm`, así que esa autorización humana es la única barrera.
- **Nada de `psql`/INSERT directo.** Todo escribe por la API real (`/api/rpc/{name}` y `/api/data` de
  `func-forms-dynamo-<env>`), autenticado M2M. Si una operación no tiene camino de API, la excepción se
  documenta en el plan: **nunca hay fallback silencioso a SQL**.
- **Los caminos de §0.1 que no son el pipeline** (MCP, `dyn_mt_`, Excel) **no tienen** `--dry-run` ni
  `--confirm-prod-write`: contra PROD la autorización de Daniel es la única barrera. Antes de escribir
  por MCP, `dynamo_session_status` confirma a qué ambiente apunta tu sesión (marca PROD con advertencia).
- **Escalera no negociable:** `--dry-run` completo → **1 fila real verificada a mano** → lote chico
  (`--limit 20`) verificado → corrida completa.
- **Borrados** (`forms_admin_delete_form`, `delete_shared_resource`) sobre un proyecto con datos de
  cliente son irreversibles: autorización nombrada y lista de ids **congelada** en el script (no releída
  en vivo, para que un drift posterior no amplíe el alcance).
- Agentes no marcan `done`: el techo es `en_qa`.

---

## 2. Contrato de la API de KontrolID/Smap

KID es una marca blanca de **Smap Server** (familia ODK/OpenRosa).

### 2.1 Lo que usa el pipeline

| Uso | Request | Dónde |
|---|---|---|
| Datos de un form | `GET https://api.kontrolid.com/api/v1/data/<ident>?limit=<limitValue>` → array JSON de filas planas (si no es array, error) | `lib/legacy-http-client.mjs` |
| Subtabla de un repetidor | `GET …/api/v1/data/<ident>?form=<subform>&merge_select_multiple=yes&limit=N` (el query va **dentro** de `endpoint.path`); filas hijas con `prikey` + `parkey` → padre | `extract.mjs`, `transform.mjs` |
| Definición del form (insumo de `xlsform-translator`) | `GET https://api.kontrolid.com/formXML?key=<ident>` | `extract-schema.mjs` |
| Binario de un adjunto | `GET <url que viene en la columna de la fila>` con la misma credencial | `lib/backfill-attachment.mjs` |

- **Auth:** Basic. Usuario y clave salen de Key Vault `kv-fabric-dynamo-sp`, secrets
  `kid-api-username[-<cli>]` / `kid-api-password[-<cli>]`, con `azureConfigDir ~/.azure-sponsor`. El
  config solo referencia `{vault, name, azureConfigDir}`; nunca el valor. `auth.type` distinto de `basic`
  lanza error.
- **Identificadores:** `s<project_id>_<survey_id>`. El endpoint de datos acepta también el id numérico
  del survey.
- **Columnas de sistema** (no son de negocio): `prikey`, `parkey` (hijos), `Hora de Subida` (default de
  `eventTimestampField`, `YYYY-MM-DD HH:MM:SS+00`), `uuid`, `Key`, `User`, `Versión`, `_thread`, …
- **Multi-select:** con `merge_select_multiple=yes` llega como un string separado por espacio →
  `splitToArray` (o `firstToken` si el destino es select único).
- **Valores:** a veces llega el `name` y a veces el `label` de la opción, **según la columna** (§13.8).
- **Ediciones como filas nuevas** (columnas `c*`/`a*`, `actualizar`) → `dedupeLatestPerGroup` (§5.4).

### 2.2 Paginación: no existe, y el extract no avisa si trunca

- `offset`/`skip`/`page` se **ignoran** (devuelven las mismas primeras N filas). El único control es
  `limit`; los configs piden `limit=100000` en una sola llamada.
- **No hay guarda de truncamiento.** Si un endpoint tiene ≥ `limitValue` filas, `extract.mjs` guarda
  exactamente `limitValue` y sigue sin avisar. **Regla manual:** después de extraer, comparar cada
  conteo con `limitValue`; si `rows.length === limitValue`, **está truncado**, parar y subir el límite
  (§14).
- Sin `source.pagination` el cliente **no manda `limit`** y KID aplica su default (no medido cuánto).
- Los **query params desconocidos se ignoran sin avisar** (un `?metadata=true` devolvió el dataset
  completo). Un typo en `endpoint.path` no falla: devuelve otra cosa. Contrastar siempre el conteo.
- **Sin reintentos ni timeout:** una sola `fetch` por endpoint; un corte a mitad tira el extract entero.
- **`formXML` devuelve solo la versión vigente:** el bronze puede traer columnas de versiones viejas.
- **El bronze es una foto del momento:** `prikey` **no es estable** entre extracts. Cualquier recálculo
  de `client_local_id` debe usar el mismo bronze cacheado que alimentó la carga.

### 2.3 Alcance de la credencial

Es la de la **organización socia**, no del cliente: ve unos 46 forms de unos 6 proyectos de clientes
distintos. Tratarla como credencial amplia (nunca loguearla ni copiarla). Un cliente fuera de esa
organización necesita la suya.

### 2.4 Superficie que existe y el pipeline no usa

`/api/v1/admin/projects`, `/api/v1/admin/surveys/<project_id>` (con `loadedFromXLS`, `version`),
`/api/v1/data` sin id (catálogo de forms visibles), `/formList` (versión + hash), `/xformsManifest?key=`
y `/resource/linked_<ident>.csv/...` (contenido vivo de lookups `pulldata`). `/api/v2/*` da 401 con esta
credencial; `/surveyKPI/*` (incluido el export a XLS) exige sesión web.

### 2.5 No verificable leyendo código

Rate limits, timeouts, tamaño máximo de respuesta, si `limit > 100000` funciona, el `limit` por defecto,
si las URLs de adjuntos vencen, qué regla decide name vs label por columna, y si `prikey` es monótono
con la fecha (en un endpoint real se midió que **no**). Verificar en vivo, no asumir.

---

## 3. Discovery de datos — antes de tocar nada

1. **¿Qué credencial de lectura hay contra el legado?** Auth, **paginación real (en vivo)**, rate limits.
2. **¿Qué endpoint/tabla del legado corresponde a qué form de Dynamo?** Si no es autoexplicativo, se
   resuelve con quien conoce el negocio.
3. **¿El proyecto destino existe?** Crear el proyecto e invitar la identidad M2M como `project_admin` se
   hace por MCP con una sesión global-admin y la autorización de Daniel si es PROD (§7.1).
4. **¿Qué forms destino ya existen y cuáles faltan?** Los que faltan se construyen fuera de esta skill
   (§0). Con el form existente, `destinationFormId` se setea en el config a mano o con `clone-project`
   (§4.1, solo para clonar un form que ya existe en Dynamo).
5. **¿Cuál es la clave primaria del legado por form** (`primaryKeyField`, típicamente `prikey`) **y el
   timestamp del evento** (`eventTimestampField`)?
6. **¿El legado modela ediciones como filas nuevas?** → `dedupeLatestPerGroup`.
7. **¿Hay grupos repetidores?** ¿Sub-endpoint normalizado o columnas fijas paralelas? (§5.5)
8. **¿Hay una columna de baja en el origen?** → `legacyStatus` (§5.9).
9. **¿Hay adjuntos binarios?** → workstream aparte (§11).
10. **¿El destino tiene campos calculados por el navegador** (`calculation`, un `pk_field_id` que es
    `info_text` con `dynamicContent`)? → `derivedFields`; si no, la PK de TODOS los registros entra NULL
    en silencio (§8.4).
11. **¿El form destino ya tiene respuestas nativas y un `pk_field_id`?** Cargar encima es destructivo
    (§8.3). Medir el cruce de PKs antes.
12. **¿Cuántas filas tiene cada endpoint?** Si alguna se acerca a `limitValue` o a 5.000, aplican §2.2 y
    §12.1.
13. **¿Algún form destino es origen de una cascada o de una regla programada?** `forms_list_cascade_rules`
    y `forms_list_schedule_rules` del proyecto destino (§13.17, §13.18). Cada fila cargada las dispara.
14. **¿El form destino tiene configuración de consentimiento?** Sin una `client_attestation` vigente, cada
    fila cargada con `p_skip_notifications` falla (§13.1).
15. **¿El destino rechaza filas por reglas propias del servidor?** `systemManaged`, `membershipRules`,
    `partitionRules`, una plantilla de tarea con `enforce_inheritance`, `auto_id`, `minValue`, o los
    kill-switches de opciones y patrón (§5.6). Se descubren con el canario, no con 10k filas.

---

## 4. Inventario verificado de scripts

Leyenda: **G** = tiene guard `--confirm-prod-write` (§1). **Plantilla** = ids/columnas de un cliente
puestos en el código: se copia y se edita, no es genérico. **Escribe** = modifica el destino.

### 4.1 Etapas del pipeline de datos

`run.mjs` orquesta `fetch-schemas, clone-project, extract, transform, wipe, load` (esas 6; `all` = las 6
en ese orden) y **para si una etapa sale ≠ 0**. Cada etapa corre también standalone.

```
node run.mjs --config configs/<cliente>-<legado>.<env>.json --stage all
node run.mjs --config configs/<c>.<env>.json --stage extract,transform --only slug1,slug2
node run.mjs --config configs/<c>.<env>.json --stage wipe,load --dry-run
```

**Reenvío de flags (`lib/stage-flags.mjs`, `run.mjs`):** `run.mjs` reenvía `--only`, `--dry-run`,
`--confirm-prod-write` y `--limit` (solo a `load`) **solo a las etapas que los declaran** y avisa en el log cuáles omite.
`--only` filtra `extract, transform, wipe, load`; `--dry-run` aplica a `clone-project, wipe, load` (las
demás no escriben en el destino y corren igual); `--confirm-prod-write` llega a `clone-project, wipe,
load`. **Ojo:** con `--only`, `fetch-schemas` y `clone-project` corren **completos**.

| Script | Qué hace (código real) | Flags reales | Escribe | G |
|---|---|---|---|---|
| `fetch-source-schemas.mjs` | Lee por `bi_reader` (pg directo) `id,title,description,schema,pk_field_id,form_mode,form_mode_config,current_version,status,folder_id,is_public` de `forms WHERE id = form.sourceFormId` → `runs/<runKey>/schemas/<slug>.json`. Es lo que `transform` usa para validar selects. | `--config` | no | — |
| `clone-project.mjs` | Crea cada form del config con `forms_admin_create_form` usando el schema cacheado; escribe `destinationFormId` y `destination.projectId` de vuelta en el config. **Copia solo** `title, description, schema, is_public` + `status` (`form.cloneStatus`), `folder_id:null`. | `--config` `--target-project-id` `--dry-run` `--confirm-prod-write` | sí | sí |
| `extract.mjs` | `GET {source.baseUrl}/{endpoint.path}?limit=N` por cada `form.endpoints[]` + cada `repeaterGroups[].endpoint` en modo `endpoint` → `bronze/<path sanitizado>.json`. Respeta `paused`. **No detecta truncamiento** (§2.2). | `--config` `--only` | no | — |
| `transform.mjs` | Bronze → silver: dedupe → excludeWhen → fieldMapping (+ overrides por endpoint) → generateOrdinal → derivedFields → repetidores. Valida `select` con `options` estáticas. | `--config` `--only` | no | — |
| `widen-maxlength.mjs` | Mide el largo máximo real por componente en el silver y sube `maxLength` (escalera 20…20000) con `forms_admin_update_form`. Evita el rechazo `FIELD_MAX_LENGTH_EXCEEDED` (P0005). | `--config` `--only` `--apply` `--confirm-prod-write` | con `--apply` | sí |
| `set-repeater-max.mjs` | Sube `repeaterMax` de un grupo del form destino. | `--config` `--form` `--group` `--max` `--apply` `--confirm-prod-write` | con `--apply` | sí |
| `wipe.mjs` | Lista `form_responses` activas con `submitted_offline=true` (OR `_bulk_upload_source` si `wipeAlsoBulkUpload`) y las desactiva con **una** llamada a `forms_admin_deactivate_responses`. Archiva `state/<slug>.json`. **Ver §12.1: no sirve con ≥5.000 filas.** | `--config` `--only` `--reason` `--dry-run` `--confirm-prod-write` | sí | sí |
| `load.mjs` | `submit_offline_form_response_with_outcome` por registro, con `p_skip_notifications:true` y `p_reactivate_if_inactive:true` (salvo `reactivateIfInactive:false` en el config, C8, `lib/load-plan.mjs`: no lo envía y un re-run no reactiva bajas); state por `endpoint:legacyKey` (estados `created/reactivated/noop/ok/error`), guardado cada 100. | `--config` `--only` `--dry-run` `--reset-state` `--limit N` (corta después del skip por state) `--confirm-prod-write` | sí | sí |
| `deactivate-legacy-inactive.mjs` | Lee `legacyStatus.sourceField` del **bronze crudo** y el state de load; desactiva por lotes. | `--config` `--only` `--reason` `--chunk-size` (500) `--dry-run` `--confirm-prod-write` | sí | sí |
| `patch-fields.mjs` | Re-envía solo `--fields` desde el silver vía `patch_offline_response_data`. Tiene **su propio** state (§12.3). | `--config` `--only` `--fields` (obligatorio) `--client-local-ids` `--dry-run` `--confirm-prod-write` | sí | sí |
| `verify-parity.mjs` | KID fresco vs destino por `bi_reader`: conteo + muestra campo a campo con el motor real (`lib/parity-compare.mjs`). Reporte a `runs/<runKey>/parity/`. | `--config` `--only` `--sample` (25) | no | — |

### 4.2 Roles, promoción, adjuntos y reparaciones

| Script | Qué hace | Flags reales | Notas |
|---|---|---|---|
| `clone-project-roles.mjs` | Roles, `user_roles` y `task_templates` desde un `--plan` JSON por `/api/data` `mutate`. Crea lo que falta **y actualiza** las plantillas existentes por título. | `--config` `--plan` `--dry-run` `--confirm-prod-write` | G |
| `pload.mjs` | Carga paralela con ventana; mismo state que `load.mjs`. **NO** en forms con presencia; rechaza slugs `es`, `es_pasada2`, `opsub`, `opsub_segunda`. | `--config` `--confirm-prod-write` | G |
| `backfill-local-attachments.mjs` | Sube adjuntos ya descargados del respaldo local. | `--tsv` `--backup` `--concurrency` `--only-field` | G |
| `add-historico-fields.mjs` | Agrega campos ocultos `comp-mov-fecha`, `comp-mov-hora`, `comp-origen`. | `--offline-forms` `--apply` | G |
| `add-select-filters.mjs` | Filtros «origen neq Histórico KID» en selects. | `--config` | G |
| `verify-silver-gate.mjs` | Verifica el silver contra `form.silverGate` (`lib/silver-gate.mjs`). | `--config` | no |
| `promote-esm-qa-to-prod.mjs` | `delete` / `create` (posicional). Ids a borrar congelados; crea forms y recursos por tiers desde `runs/esm-promote-to-prod/qa-forms-source.json`; `state.json`. | `delete\|create` `--dry-run` `--confirm` | Plantilla, **sin G** |
| `migrate-esm-responses-qa-to-prod.mjs` | Copia respuestas activas QA→PROD con `selectAllPaged`; `client_local_id = uuidv5("<prodFormId>:<qaResponseId>", NS)`; `data-state/<qaFormId>.json`. | `--dry-run` `--confirm` | Plantilla, **sin G** |
| `migrate-esm-blobs-qa-to-prod.mjs` | Detecta URLs de blob de QA en `response_data` por forma del valor, las copia a PROD y parchea. `blob-state.json`. | `--dry-run` `--confirm` | Plantilla, **sin G** |
| `backfill-photos.mjs` | Foto de un maestro de personas. Matcher A; con `--via-promote` cruza A con C y aborta si no coinciden. | `--config` `--dry-run` `--limit` `--include-inactive` `--via-promote` `--promote-run` `--confirm-prod-write` | Plantilla, G |
| `backfill-firma-profesores.mjs` | Firma (`purpose:'signature'`). Matcher B, o C con `--via-promote`. | ídem | Plantilla, G. **Bug de forma de firma en main** (§14) |
| `backfill-evidencia-ingresos.mjs` | Evidencia (`purpose:'image'`). Matcher B o C. | ídem | Plantilla, G |
| `verify-prod-promote-parity.mjs` | Paridad KID ↔ PROD poblado por promoción (matcher C). Solo lectura. | `--config` `--via-promote` `--promote-run` `--only` `--sample` | — |
| `fix-registro-instrumento-dia-jornada.mjs` | Reparación de ejemplo: desactivar y reenviar con el mismo `client_local_id`. | `--dry-run` `--confirm` | Plantilla |
| `fix-instrumento-ingresos-qa.mjs` | Normaliza un campo en QA con `patch_offline_response_data`. | `--dry-run` `--confirm` `--limit` | Plantilla |
| `cargar-historia-kid-2026.mjs` (+ `lib/plan-historia-kid.mjs`, `lib/estado-carga.mjs`) | **Mejor plantilla de carga con fases** (§10.5). Fases E/M/V, precondiciones duras (exit 2), canarios, state por `client_local_id`, nunca `p_reactivate_if_inactive`, maneja P0007. Dry-run por defecto. | `--config` `--silver` `--bronze` `--silver-estudiantes` `--bronze-ingresos` `--confirm` `--dry-run` `--phase` `--only` `--limit` `--out` `--offline-pull` `--ignorar-precondiciones` `--reintentar-conflictos` | Plantilla |
| `simular-p1.mjs` | Simulación solo lectura (gateway M2M) de una migración de PK. | `--config` `--json` | Plantilla |
| `recuperar-matriculas-2026-inactivas.mjs` | Reinserta filas inactivas con cargo; bloquea si la PK cae sobre una fila inactiva. | `--dry-run`/`--confirm` (excluyentes) `--silver` `--only` `--limit` | Plantilla |

### 4.3 Fuera de main (pendiente de PR)

**Estos elementos NO están en `main` ni en `qa`.** Existen solo como archivos sin commitear en un
checkout local de una máquina (`Repos/dynamo/forms-dynamo`, rama de trabajo). Un agente que clone el
repo **no los encuentra**: no los busques, no los cites como disponibles y no armes un plan que dependa
de ellos hasta que entren por PR a `qa`.

| Elemento | Qué pretende hacer | Consecuencia hoy |
|---|---|---|
| `backfill-firma-asistencia.mjs`, `backfill-foto-clase-asistencia.mjs`, `backfill-evidencia-egresos.mjs` | Backfills que **exigen** `--via-promote` | No hay backfill de asistencia ni de egresos: se hace copiando uno de los 3 de `main` (§11.6) |
| `check-field-coverage.mjs` | Diagnóstico de cobertura legado ↔ destino por campo | El diagnóstico previo al backfill se hace a mano (§11.1) |
| `retouch-response-updated-at.mjs` | Re-tocar `updated_at` para que analytics normalice un backfill tardío | No hace falta según el código vigente: un UPDATE ya re-normaliza (§12.5) |
| Arreglo de **forma de firma** en `lib/backfill-attachment.mjs` | `signature` → string plano, no `{files:[url]}` | **Bug vigente en main** (§11.3, §14) |
| `clientLocalIdSeedFor` (semilla por form en todos los recálculos) | `verify-parity`, backfills y matcher C respetan `form.clientLocalIdSeed` | Vigente en main: ignoran la semilla por form (§8.1, §14) |
| Marcador `_BLOQUEADO` en el config, que aborta `load.mjs` | Bloquear una carga a propósito | No existe en main; para prohibir etapas usá `forbidStages` (p. ej. `["clone-project","wipe"]`: lo validan `run.mjs`, que también rechaza `--stage all`, `wipe.mjs` y `clone-project.mjs`) |
| Otros scripts sin commitear de reparación puntual (`aplicar-bajas-*`, `fix-firmas-shape-prod.mjs`, `fix-tecnica-vocal-prod.mjs`, `measure-r5-r6.mjs`, …) | Reparaciones de un cliente concreto | No auditados; ignorarlos |

**Pendiente de decisión de Daniel:** commitear (PR a `qa`) o descartar ese trabajo local. Cuando entre,
esta sección se vacía y §11/§14 se actualizan.

### 4.4 Módulos de `lib/` (lógica pura, testeada sin red ni disco)

| Módulo | Rol |
|---|---|
| `field-mapping.mjs` | Motor de `fieldMapping` |
| `dedupe-latest-per-group.mjs`, `generate-ordinal.mjs`, `derived-fields.mjs`, `repeater-fixed-columns.mjs`, `repeater-system-max.mjs` | Extensiones de transform |
| `exclude-rows.mjs` | `form.excludeWhen` |
| `uuid5.mjs` | `client_local_id`, `resolveClientLocalIdSeed` |
| `run-paths.mjs`, `endpoint-filename.mjs`, `secrets.mjs` | Infraestructura (`runRoot` falla si faltan `environment`/`projectId`) |
| `legacy-http-client.mjs` | Cliente KID |
| `forms-gateway-client.mjs` | M2M + `select` con fallo ruidoso (`POSSIBLE_TRUNCATION`) + **`selectAllPaged`** (vive acá; `backfill-attachment` solo lo reexporta) |
| `stage-flags.mjs` | Qué flags acepta cada etapa; `assertStagesAllowed` (`forbidStages`) |
| `load-plan.mjs`, `normalize-id.mjs`, `offline-forms.mjs`, `referenced-sets.mjs`, `silver-gate.mjs` | Plan de carga (C8), normalización de ids, forms offline, sets referenciados, gate del silver |
| `prod-write-guard.mjs` | Guard PROD |
| `load-success-statuses.mjs` | `SUCCESS_STATUSES` compartido por load y deactivate |
| `select-ids-to-deactivate.mjs`, `patch-fields-selector.mjs`, `parity-compare.mjs` | Lógica pura de deactivate / patch / verify |
| `backfill-attachment.mjs`, `backfill-promote-lineage.mjs` | Pipeline de adjuntos y matchers A/B/C |
| `plan-historia-kid.mjs`, `estado-carga.mjs` | Carga por fases (plantilla) |
| `xform-parser.mjs` | Lo explica `xlsform-translator` |

**Tests:** `lib/__tests__/*.test.mjs` corren con **vitest** (`vitest.config.ts` incluye
`scripts/**/*.{test,spec}.mjs`): `npx vitest run scripts/legacy-migration`. Si tocás un módulo de `lib/`,
hay test que actualizar.

### 4.5 Exit codes

| Código | Significado |
|---|---|
| 0 | OK (ojo: `wipe` también sale 0 cuando **omite** un form por `POSSIBLE_TRUNCATION`, §12.1) |
| 1 | Fallas: `load`, `patch-fields`, `deactivate-legacy-inactive` (inactivas sin respuesta cargada), `verify-parity`/`verify-prod-promote-parity` (discrepancias), argumento obligatorio faltante |
| 2 | `cargar-historia-kid-2026`: falló una precondición (o error no atrapado); `simular-p1`: error no atrapado; `clone-project` (inalcanzable hoy, §14) |
| 3 | Guard PROD: falta o no coincide `--confirm-prod-write` |

---

## 5. El config — un JSON por (cliente × ambiente × proyecto)

`configs/<cliente>-<legado>.<env>.json`. **Nunca se comparte entre ambientes ni entre proyectos** (§13.4).
Las claves que empiezan con `_` (`_readme`, `_note`, …) son documentales: ningún script las lee.

### 5.1 Raíz

```jsonc
{
  "client": "acme",                    // slug — parte del runKey y de la semilla de client_local_id
  "legacySystem": "kid",
  "projectName": "Acme S.A.", "projectDescription": "...",  // solo mensajes/logs
  "clientLocalIdSeed": "acme-r2",      // OPCIONAL — pisa `client` SOLO para derivar client_local_id (§8.1)

  "sourceSchemaRead": {                // bi_reader read-only contra el Postgres ORIGEN (fetch-source-schemas)
    "host": "pg-dynamo-<env>.postgres.database.azure.com", "port": 5432, "database": "postgres",
    "user": "bi_reader",
    "passwordSecret": { "vault": "kv-...", "name": "...", "azureConfigDir": "~/.azure-sponsor" }
  },

  "source": {                          // el LEGADO
    "baseUrl": "https://api.kontrolid.com/api/v1/data",
    "auth": { "type": "basic", "usernameSecret": {...}, "passwordSecret": {...} },
    "pagination": { "type": "limit-only", "limitParam": "limit", "limitValue": 100000 },
    "formXmlBaseUrl": "..."            // opcional — override del host OpenRosa (default: origen de baseUrl)
  },

  "destination": {                     // el proyecto DynamoForms destino
    "environment": "qa",               // OBLIGATORIO — namespacea runs/ y decide el guard PROD y la URL de blob
    "functionAppBaseUrl": "https://func-forms-dynamo-qa.azurewebsites.net",
    "projectId": "<uuid>",             // OBLIGATORIO — namespacea runs/ (lo llena clone-project si falta)
    "m2mServiceAccountEmail": "svc-...@dynamotech.co",
    "auth": { "type": "client_credentials", "tenantId": "...", "clientId": "...",
              "scope": "api://<forms-app-clientId>/.default",
              "clientSecret": { "vault": "kv-dynamo-forms", "name": "forms-m2m-client-secret-<env>", "azureConfigDir": "~/.azure-sponsor" } }
  },

  "destinationRead": { /* bi_reader read-only contra el Postgres DESTINO — verify-parity */ },
  "forms": [ /* §5.2 */ ]
}
```

Notas: `environment` + `projectId` son obligatorios (`run-paths.mjs` lanza error si faltan). `environment`
también decide el host de blob de los backfills: `prod` → `stdynamoformsprod`, **cualquier otro valor** →
`stdynamoformsqa`. Claves opcionales: `reactivateIfInactive` (`false` = load no manda `p_reactivate_if_inactive`), `forbidStages` (etapas prohibidas) y `form.silverGate` (lo usa `verify-silver-gate.mjs`). **Ningún secreto en texto plano**: `lib/secrets.mjs` lee con `az keyvault secret show`
en el momento y no lo cachea a disco ni lo loguea.

### 5.2 `forms[]` — un objeto por form

| Clave | Efecto / nota |
|---|---|
| `slug` | Clave local; nombra bronze/silver/state |
| `sourceFormId` | **Dos significados** (§5.3) |
| `endpoints[{path,label,fieldMappingOverrides}]` | Qué endpoints del legado alimentan el form (§13.7) |
| `primaryKeyField` | Default `prikey` en transform/load. **`deactivate-legacy-inactive` NO tiene default**: dejarlo ausente manda todas las filas a "sin respuesta cargada" |
| `eventTimestampField` | Default `Hora de Subida` → `filled_at_local` |
| `destinationFormId` | Lo escribe `clone-project` o se setea a mano. Un form sin él se omite en wipe/load/verify |
| `fieldMapping` | §5.6. Un form sin `fieldMapping` se omite en transform con warning (forma legítima de "todavía no mapeado") |
| `paused`, `pausedReason` | Omite el form en `extract, transform, wipe, load, patch-fields, verify-parity` (y `extract-schema`). **NO lo leen `clone-project`, `deactivate-legacy-inactive` ni los backfills** |
| `cloneStatus` | Status con el que `clone-project` crea el form |
| `wipeAlsoBulkUpload` | §12.1 |
| `legacyStatus{sourceField,inactiveValues}` | §5.9 |
| `dedupeLatestPerGroup` | §5.4 |
| `repeaterGroups[]` | §5.5 |
| `generateOrdinal`, `derivedFields` | §5.7, §5.8 |
| **`clientLocalIdSeed`** (por form) | Gana sobre el de la raíz (§8.1) |
| **`excludeWhen{allOf:[…], _reason}`** | Descarta filas del legado (§5.10) |

### 5.3 `sourceFormId` — significa cosas distintas según el script

- `fetch-source-schemas` / `clone-project`: **UUID del form origen en Dynamo** (clonar un form que ya
  existe).
- `extract-schema` (skill `xlsform-translator`): **ident de KID** (`s<proj>_<survey>`).
- Backfills: **nombre del archivo bronze** (`bronze/<sourceFormId>.json`).

**Un mismo config no sirve para dos de estos usos a la vez.**

### 5.4 `dedupeLatestPerGroup` — legados que modelan la edición como fila nueva

Cada edición inserta una **fila nueva completa**, con columnas `c*`/`*Anterior` (captura original) y
`a*` (valor vigente). Un form de "estado vigente" necesita colapsar el log a **una fila por grupo de
negocio**.

```jsonc
"dedupeLatestPerGroup": {
  "groupByFields": ["IDEstudiante", "aInstrumento"],  // columnas RAW del legado
  "orderByField": "prikey",
  "orderByType": "numeric",           // 'numeric' (default) | 'date' — usar 'date' si prikey no es monótono con la fecha
  "updateFlagField": "actualizar",    // documental, no participa del algoritmo
  "valuePrefix": "a"                  // el fieldMapping lee `a<campo>` en vez de `<campo>`
}
```

Se queda con el mayor valor de `orderByField` (numérico o fecha). Opt-in por form. Corre **antes** de
`excludeWhen`.

### 5.5 `repeaterGroups[]` — dos modos

DynamoForms guarda un repetidor como **arrays paralelos por campo** (`response_data[componentId][i]` =
valor de la instancia `i`), **no** como array de objetos.

Claves: `groupId, label, sourceMode ('endpoint' default | 'explode-fixed-columns'), endpoint{path},
parentKeyField ('parkey'), childKeyField ('prikey'), fieldMapping, sourcePattern, maxInstances`.

**Modo `endpoint`** — el legado expone el grupo como tabla aparte (1 fila por instancia, PK propia + FK
al padre). El pipeline hace el join + pivot inverso. `childKeyField` solo ordena las instancias. El
mapping por instancia **no** recibe `fieldPrefix`.

```jsonc
{ "groupId": "group-1778645707094", "label": "Actividades",
  "endpoint": { "path": "s2158_52137?form=Inicio_Actividades&merge_select_multiple=yes" },
  "parentKeyField": "parkey",
  "fieldMapping": { "comp-abc": { "kidField": "motivo" } } }
```

**Modo `explode-fixed-columns`** — el legado modela el repetidor como N columnas fijas paralelas.

```jsonc
{ "groupId": "group-...", "sourceMode": "explode-fixed-columns",
  "sourcePattern": "IDEstudiante{n}", "maxInstances": 8,
  "fieldMapping": { "comp-xyz": { "kidFieldPattern": "NombreEstudiante{n}" } } }
```

La cantidad de instancias = **última posición `n` con valor** (no "presencia de cada n"). `kidFieldPattern`
es obligatorio en este modo (si falta, lanza error); `skipIfEmpty:true` por defecto en cada instancia.

Reglas comunes:

- Un valor omitido va como **`null` en esa posición**: nunca se saltea un índice (desalinear arrays del
  mismo grupo rompe la reconstrucción aguas abajo).
- **Tope del pipeline: `REPEATER_SYSTEM_MAX = 100`** (`lib/repeater-system-max.mjs`). Un padre con más
  instancias se trunca con warning fuerte: revisar a mano (caso real: un outlier de 175 instancias para un
  solo padre, casi seguro dato sucio). El tope **efectivo en la app** es `min(repeaterMax del grupo, tope
  del sistema)`: **subí el `repeaterMax` del form destino con `set-repeater-max.mjs` antes de cargar** si el
  legado tiene padres con más instancias que el `repeaterMax` actual.
- Un `checkbox`/multi-valor DENTRO de un repeater (array de arrays) **no está automatizado**.
- Verificar **en vivo** si el sub-endpoint existe antes de elegir modo: 4 variantes de `?form=` que
  devuelven las mismas filas del endpoint principal significan "no hay sub-endpoint", no "probé mal".

### 5.6 `fieldMapping` (`lib/field-mapping.mjs`)

Por `component_id` destino, una de estas formas:

| Mapping | Efecto |
|---|---|
| `{ "kidField": "col" }` | copia directa (string, trimmeado) |
| **`{ "kidField": ["col1","col2"] }`** | toma el **primero no vacío** de la lista |
| `{ "kidField": "col", "mapValues": {...} }` | traduce el valor crudo. Un valor sin traducción **deja warning y manda el crudo** |
| `{ "default": "Activo" }` | valor fijo. **Corta todo lo demás** del mapping |
| `{ "kidField": "col", "skipIfEmpty": true }` | vacío ⇒ el campo **no se incluye** (en vez de `""`) |
| `{ "kidField": "col", "zeroAsEmpty": true }` | `"0"`, `"000000"`, `"0.00"` = ausentes (`"1000"` y `"0.50"` no se tocan) |
| **`{ "kidField": "col", "firstToken": true }`** | se queda con el primer token separado por espacio, **antes** de `mapValues` (multi-select del legado → select único) |
| `{ "kidField": "col", "splitToArray": { "separator": " ", "mapValues": {...} } }` | multi-valor ⇒ **ARRAY**. Obligatorio si el destino es multi-select (§13.9) |
| `{ "transformType": "checkboxGroupToSingleSelect", "checkboxFields": { "<col>": "<value>" } }` | N columnas `"0"/"1"` → un select único (value de la PRIMERA en `"1"`) |
| `{ "transformType": "numericDivide", "kidField": "col", "divisor": 365.25, "decimalPlaces": 0 }` | divide y redondea. **Solo para un destino que NO es derivado** (`number`, `text`): un `calculation`, `age` o `conditional` lo recalcula el servidor en cada INSERT y lo que mandes se descarta (queda como divergencia). Para un derivado, cargá sus **operandos**. **No aplica `zeroAsEmpty`** |
| `{ ..., "ignoreFieldPrefix": true }` | este campo NO lleva el `valuePrefix` de `dedupeLatestPerGroup` |

**⚠ Precedencia de `mapValues`:** si el mapping tiene `mapValues` en el **primer nivel**, el motor sale
ahí y **`splitToArray` y `zeroAsEmpty` del mismo mapping NO se aplican**. Para un multi-select traducido,
el `mapValues` va **adentro**: `splitToArray: { separator, mapValues }`.

`transform.mjs` **valida** cada valor de un `select` con `options` estáticas contra el **`value`** de las
opciones del schema destino cacheado (no contra el `label`: `mapValues` debe producir el `value`) y
**reporta (no aborta)** los que no matchean → `silver/<slug>.warnings.json`. **Ese archivo se
revisa ANTES de cargar**, no después de 10k filas.

**El servidor también rechaza filas, y `transform` no lo sabe.** Además de P0005, una fila cargada puede
fallar por:

- **P0008:** `minValue` de un `number` (siempre activo).
- **P0010** (valor no numérico en un `number`), **P0014** (valor fuera de las `options` estáticas de un
  select, radio o checkbox: el «crudo» que deja un `mapValues` incompleto) y **P0015**
  (`textConfig.pattern`). Estos tres dependen de kill-switches de `forms_runtime_flags` que nacen
  apagados; su estado en PROD no está verificado, así que asumí que pueden estar encendidos.
- **22023 de `systemManaged`** (el alta exige la PK y el valor del campo gestionado tiene que ser su
  `default`: el estado del legado se aplica después con `deactivate-legacy-inactive`), de `partitionRules`
  y de `membershipRules` (la tupla tiene que existir viva en el recurso compartido: cargá los maestros
  antes).
- **22023 «solo se diligencia desde su tarea»** si el form es destino de una plantilla de tarea con
  `enforce_inheritance`: ahí no se puede cargar histórico vivo; decidilo antes de activar la herencia.
- **P0006** de `auto_id`.

Un campo con `clearWhenHidden` cuya condición lo oculta se **borra sin error**. Las validaciones de campo
(P0005, P0008, P0010, P0014, P0015) corren también en un UPDATE de `response_data`: alcanzan a la
reactivación y a `patch-fields`. El canario de 1 fila (§1) es donde aparecen: leé el `error` del state y
no lo reintentes a ciegas.

Por-endpoint: `endpoints[].fieldMappingOverrides` se mergea componente por componente sobre el base
(§13.7).

### 5.7 `generateOrdinal`

Resuelve la multiplicidad que el legado emulaba con sufijos de catálogo (`Guitarra2` = la segunda vez).
Numera 1..N las filas que comparten clave de negocio para que una PK que de otro modo colisiona
identifique una sola fila.

```jsonc
"generateOrdinal": {
  "groupByFields": ["IDEstudiante", "Instrumento"],
  "ignoreFieldPrefixFor": ["IDEstudiante"],   // las que no tienen variante a*
  "orderByField": "prikey",
  "targetComponent": "comp-...",
  "mapValues": { "Guitarra2": "Guitarra" }    // OBLIGATORIO si el catálogo trae sufijos
}
```

Se calcula sobre los registros **ya deduplicados** y **por endpoint** (dentro del loop de endpoints de
`transform.mjs`): **en un form con varios endpoints el ordinal se reinicia en cada uno**. Si el config
apunta a un componente que el `fieldMapping` también escribe, **gana el ordinal**.

### 5.8 `derivedFields` — lo que el navegador calcula y la carga offline no

Arma campos que en el form calcula el NAVEGADOR y en una carga offline no calcula nadie — típicamente el
`pk_field_id` cuando es un `info_text` con `dynamicContent`. **No** hace falta para `calculation`, `age`
ni `conditional`: esos los recalcula el servidor en cada INSERT y lo que mandes se ignora (queda como
divergencia). El servidor también puede recalcular un `info_text` dinámico, pero solo con el flag
`info_text_dynamic_server_recompute` encendido (nace apagado; estado en PROD no verificado): no dependas
de eso.

```jsonc
"derivedFields": {
  "comp-consolidado": { "template": "{comp-instrumento}" },
  "comp-pk":          { "template": "{comp-cedula} - {comp-consolidado} - {comp-nro}" }
}
```

Es un dict **ORDENADO**. **Orden real de `transform.mjs`: fieldMapping → ordinal → derivedFields →
repetidores.** Cada plantilla se resuelve contra el `responseData` ya armado y los derivados anteriores;
**no puede leer campos de un repetidor** (se mezclan después). La plantilla debe replicar
**exactamente** el `dynamicContent` del form, separadores incluidos: si difiere, los registros migrados y
los cargados por la UI tendrán claves distintas para la misma entidad.

**No hay validación previa:** `validateDerivedFields` se importa en `transform.mjs` pero nunca se llama.
Verificá a mano que el `pk_field_id` esté en `derivedFields` o en el `fieldMapping` (§8.4, §14).

### 5.9 `legacyStatus` — las bajas que el legado ya tenía

```jsonc
"legacyStatus": { "sourceField": "Estado", "inactiveValues": ["Inactivo"] }
```

En DynamoForms el estado canónico no es un campo del schema: es `form_responses.is_active`. La carga
histórica entra **siempre activa** (`submit_offline_form_response` no recibe `is_active`); sin
`deactivate-legacy-inactive.mjs`, los registros dados de baja **reaparecen vivos** en desplegables y
maestros (que se pueblan con `WHERE is_active = true`).

`sourceField` se lee del **BRONCE crudo**, no del silver (la columna de estado suele ser un gap conocido
del `fieldMapping`). Ojo con columnas parecidas: `EstadoCurso` (vigente) vs `EstadoCursoAnterior`
(previo) tienen conteos distintos.

**Cargar el histórico de un form de Retiro/Reingreso no aplica las bajas.** Un form con `form_mode`
`deactivation` o `activation` cargado por `load.mjs` solo recibe la respuesta de auditoría: el
`is_active` del registro en el form destino **no** cambia. Eso lo hacen `submit_deactivation_form` y
`submit_activation_form_batch`, que no tienen tool MCP. Pero si ese form es origen de una cascada
habilitada (§13.17), cada fila cargada **sí** versiona las filas vivas enlazadas del destino y les aplica
su `set` (por ejemplo, el campo de estado). Revisalo antes de cargar. El estado vigente del maestro se
aplica con `legacyStatus` + `deactivate-legacy-inactive` sobre el form maestro.

### 5.10 `excludeWhen` — descartar filas del legado

```jsonc
"excludeWhen": { "_reason": "filas de prueba", "allOf": [
  { "field": "Estado", "equals": "Prueba" },
  { "field": "IDEstudiante", "notReferencedIn": { "endpoint": "<path de otro endpoint>", "field": "<columna>" } } ] }
```

**Una clave de condición por término** (no hay `op`/`value`): `{field, notEmpty:true}`, `{field, empty:true}`,
`{field, equals:"X"}`, `{field, notEquals:"X"}`, `{field, in:[…]}`, `{field, notReferencedIn:{endpoint,field}}`
(lee el bronze cacheado de ese otro endpoint; valor vacío = "no referenciado"). Un término sin condición
reconocida **lanza error**. **Solo `allOf`**. Lee columnas **RAW** del legado (con `valuePrefix` si hay
dedupe). Corre **después** del dedupe y antes del fieldMapping (`lib/exclude-rows.mjs`). Un `excludeWhen` hace que
el conteo de `verify-parity` no cuadre con KID crudo (§9).

### 5.11 `clientLocalIdSeed` — ver §8.1.

---

## 6. Filosofía de traducción de VALORES — el legado se TRADUCE, no se copia

**Migrar no es replicar el sistema viejo dentro de Dynamo.** El legado es la **fuente de los datos** y la
**evidencia escrita de las reglas de negocio**; no es la referencia de diseño y sus deformaciones de
captura no se heredan. Esto se decide **antes** de escribir una línea de `fieldMapping`.

| Se HEREDA | NO se hereda |
|---|---|
| Qué entidades existen y cómo se relacionan | Cómo el legado codificó los valores (`16_17` por un horario) |
| Las reglas de negocio reales (alta/baja/reactivación, multiplicidad) | Los nombres internos de sus catálogos |
| Los campos que el negocio efectivamente usa | Los campos que existen por un workaround del builder viejo |
| La multiplicidad real | Cómo el legado la emuló (opciones `Guitarra 2`, `Guitarra 3`) |

**El dominio canónico es el de Dynamo:** `mapValues` traduce **hacia acá**, nunca al revés. El histórico
es finito y se traduce una vez; el vocabulario sucio se paga en cada dashboard, filtro y carga futura.

Catálogo de "no heredar" (medidos en migraciones reales):

- **Códigos internos como valor de negocio** → traducir a valor legible.
- **Nombre interno ≠ nombre del negocio** → manda el término del negocio.
- **El mismo valor en varias formas** (`TecnicaVocal` y `Tecnica_Vocal`) → colapsar a UNO y cerrar el
  catálogo destino.
- **Multiplicidad emulada con opciones** → FILAS + PK compuesta (`generateOrdinal`), nunca inflar el
  catálogo.
- **Basura de captura que el constraint del legado dejaba pasar** (caso real: 823 de 1.065 importes eran
  `"000000"` con un `constraint regex(., '[0-9]{5,6}')` que validaba el FORMATO) → `zeroAsEmpty` y
  **reportar el conteo**. Un cero migrado en silencio es un dato FALSO, peor que uno ausente.
- **Multi-valor** (string con separador) → ARRAY (`splitToArray`), §13.9.

**`mapValues` vacío en un form con selects es SOSPECHOSO, no correcto.** El detector es
`diffDraftVsBronze` (catálogo diseñado vs catálogo usado en el bronze; lo explica `xlsform-translator`):
si arroja divergencias y `mapValues` sigue vacío, la carga mete dos vocabularios en la misma columna. Y
**ningún `mapValues` se construye desde el catálogo del XForm sin contrastarlo con el bronze real**
(§13.8).

Las ayudas de negocio del legado (prefill al actualizar, cálculos automáticos, reglas `relevant`/
`calculate`) son la especificación funcional del cliente: cómo leerlas y traducirlas es de
`xlsform-translator`.

---

## 7. Cadena de datos paso a paso, con gates

**QA/sandbox primero. Siempre.** PROD recién con paridad verificada en QA y autorización explícita (§1).

### 7.1 Preparación

1. **Credencial del legado** en Key Vault (§2.1) + verificar **en vivo** conteos por endpoint y paginación.
2. **Identidad M2M del ambiente destino:** una por ambiente, `app-dynamo-forms-m2m-<env>`
   (`client_credentials`; la crea `auth-dynamo/infra/entra/scripts/create-forms-m2m-app-registration.sh`),
   con email de perfil `svc-kid-migration-<env>@dynamotech.co` y su secret en `kv-dynamo-forms` como
   `forms-m2m-client-secret-<env>`. **Se reusa.** Crear una nueva es un paso humano: además de la app
   registration, el `oid` de su service principal tiene que quedar vinculado a un perfil en
   `auth_app.users` (`admin_link_identity`: sin tool MCP, solo global-admin y con aprobación explícita de
   Daniel). El appRole `Forms.Data.Write` solo habilita a Entra a emitir el token: Forms no mira app roles
   ni `scp`, la autorización es la del perfil vinculado (`project_users` + `project_app_users`).
3. **Proyecto destino + M2M como `project_admin`** — por MCP, con una sesión **global-admin** y la
   autorización de Daniel si es PROD: `dynamo_session_status` (confirmar ambiente) →
   `auth_create_project({ name, organization_id, description })` →
   `auth_set_project_app({ project_id, app:"forms", enabled:true })` →
   `auth_add_project_member({ project_id, email:"<email M2M>", is_admin:true, apps:["forms"] })` →
   verificar con `auth_list_project_members({ project_id })`. `auth_create_project` **no es idempotente**
   (dos llamadas con el mismo `name` crean dos proyectos): listá antes con `auth_list_projects`. Pasá
   **siempre** `is_admin:true` explícito: omitido, el default `false` **degrada** a un admin existente
   cuando llama un global-admin. Usá `idempotency_key` en cada escritura. El `is_admin=true` **no es
   opcional**: el RPC de carga solo acepta `p_skip_notifications` y `p_reactivate_if_inactive` de un
   global-admin o project-admin, y `forms_admin_gate` (wipe y deactivate) exige project-admin o un menú
   delegado (`project-dashboard`, `forms-management`) (§13.1). Después escribí el `project_id` en el
   config. **Hoy `clone-project.mjs` NO imprime este paso:** con `destination.projectId` vacío se cae con
   `run-paths: …projectId es obligatorio` antes de llegar al mensaje (§14).
4. **Config nuevo** en `configs/`, copiando uno existente.
5. **Forms destino existentes** con `pk_field_id`, modos y analytics ya seteados (§0).

### 7.2 Comandos

```
node fetch-source-schemas.mjs --config ...       # cachea el schema real del form destino (NO acepta --only)
node clone-project.mjs      --config ... [--target-project-id <uuid>] [--dry-run]   # solo si hay que CLONAR un form existente
node extract.mjs            --config ... [--only slug1,slug2]
#   → comparar cada conteo del bronze con limitValue (§2.2)
node transform.mjs          --config ... [--only ...]
#   → REVISAR silver/<slug>.warnings.json ANTES de seguir
node widen-maxlength.mjs    --config ... [--only ...]            # sin --apply: solo mide y reporta
node widen-maxlength.mjs    --config ... [--only ...] --apply    # sube maxLength
node set-repeater-max.mjs   --config ... --form <slug> --group <groupId> --max <N> --apply   # si hace falta (§5.5)
node wipe.mjs               --config ... [--only ...] [--dry-run] [--reason "..."]   # ⚠ destructivo, §12.1
node load.mjs               --config ... [--only ...] [--dry-run] [--reset-state]
node deactivate-legacy-inactive.mjs --config ... [--only ...] [--dry-run] [--chunk-size 500]
node verify-parity.mjs      --config ... [--only ...] [--sample 25]
```

**Cadena recomendada:** `transform → widen-maxlength (sin --apply, después --apply) → set-repeater-max
si hace falta → wipe → load → deactivate → verify`. `widen-maxlength` es obligatorio en la práctica: una
fila con texto más largo que el `maxLength` del campo es **rechazada** (`FIELD_MAX_LENGTH_EXCEEDED`,
P0005) y en un caso real dejó 26 registros afuera.

**Antes de `wipe` y de `load`** (y de cada recarga): revisá los efectos laterales de cargar (§13.17,
§13.18), la configuración de consentimiento (§13.1) y el ritmo (§8.5), y corré el canario de 1 fila (§1).

**El orden `wipe → load → deactivate` importa.** `deactivate` se apoya en `state/<slug>.json` de load
(`endpoint:legacyKey → responseId`), el único puente entre la clave del legado y el id real de la
respuesta: no puede correr antes de load.

### 7.3 Gates

| Después de | Verificar |
|---|---|
| `extract` | conteos por endpoint coinciden con lo que el cliente dice tener **y son < `limitValue`** |
| `transform` | `*.warnings.json`: valores sin traducción, selects fuera de catálogo, truncados de repeater, ordinales, `pk_field_id` presente en `derivedFields`/`fieldMapping` |
| `widen-maxlength` | reporte sin componentes por encima de su `maxLength` (después de `--apply`) |
| `wipe` | conteo **esperado**; un número inesperadamente alto = el filtro no hace lo que creés. Buscar la línea `⚠ no se pudo listar…` (§12.1) |
| `load` | `N ok, M skip, 0 fail`. Un `fail` se lee del state, no se ignora (P0007, P0008, P0014, P0015, 22023 de systemManaged, membership o solo-por-tarea, 42501 `CONSENT_REQUIRED`, 23505 de una reactivación; §5.6, §8.3, §12.2, §13.1) |
| canario de `load` y carga completa | Cascadas: `forms_list_cascade_log({ rule_id })`. Reglas programadas: `forms_run_schedule_rules({ project_id, dry_run:true })` y `summary.created`. Notificaciones: `forms_list_notifications`. Tareas nuevas inesperadas: `forms_list_tasks` (§13.1, §13.17, §13.18) |
| `deactivate` | el conteo de bajas coincide con el del legado (con la salvedad de §12.4) |
| `verify-parity` | conteos **y** muestra (§9) |

### 7.4 Roles y plantillas de tarea

```
node clone-project-roles.mjs --config configs/<c>.<env>.json --plan configs/<c>-roles.<env>.json [--dry-run]
```

El `--plan` es un JSON aparte con `roles[]`, `userRoles[]` (`email` + `roles[]`) y `taskTemplates[]` (por
**título** de form origen/destino, porque el clon no preserva uuids). Busca por clave natural (rol por
`name`, asignación por `(user_id, role_id)`, plantilla por `title`): **crea lo que falta y actualiza las
plantillas existentes por título**; nunca borra roles ni asignaciones.

Por qué importa: un proyecto sin `roles`/`user_roles` no puede producir ni reclamar tareas de pool (la
RLS de `tasks` exige fila en `user_roles` para el `assigned_role_id`). Para ajustes puntuales hay tools
MCP: `forms_create_project_role`, `forms_set_user_role`, `forms_set_form_role`,
`forms_create_task_template` (ver `forms-builder`); el script sigue siendo el camino para un proyecto
entero. El trigger `insert_user_roles_for_proyect_admin` asigna automáticamente todo rol nuevo a todos los
project-admins.

---

## 8. Idempotencia y comportamiento de la RPC

### 8.1 `client_local_id`

```
clientLocalId(seed, formSlug, `${endpoint.path}:${legacyKey}`)
   seed = form.clientLocalIdSeed ?? config.clientLocalIdSeed ?? config.client
   ns   = uuidv5(`${seed}:${formSlug}`, LEGACY_MIGRATION_ROOT_NAMESPACE)
```

`submit_offline_form_response` es idempotente por `(client_local_id, user_id, form_id)`: un reintento del
mismo registro nunca duplica fila, y una corrida cortada se reanuda sola. Tres detalles que, si se
olvidan en un script que recalcula la fórmula, hacen que matchee **cero** filas en silencio:

1. la semilla **no es siempre `config.client`**: `form.clientLocalIdSeed` y `config.clientLocalIdSeed` la
   pisan, en ese orden;
2. la clave legada **no es el `prikey` pelado**, es `endpoint.path:prikey`;
3. `endpoint.path` sale de `form.endpoints[]`, **no de `sourceFormId`**.

**⚠ En `main`, `expectedClientLocalId` (usado por `verify-parity`, los backfills y el matcher C) solo mira
la semilla de la RAÍZ** y no la de por form. Con un form que tenga `clientLocalIdSeed` propio, esos
scripts calculan otro id y no encuentran nada. No los uses sobre un form así hasta que entre
`clientLocalIdSeedFor` (§4.3, §14).

### 8.2 Cuándo y por qué cambiar la semilla

Cambiar la semilla **fuerza INSERT en vez de reactivar**. Es un escape, no la solución, y **deja las
filas viejas huérfanas** (darlas de baja y documentar por qué). Hace falta cuando:

- **(a)** la fila vieja está **activa** bajo **otra** identidad M2M: el lookup de idempotencia filtra por
  `user_id`, la RPC no la reconoce y choca con `23505` (`idx_form_responses_client_local_id` es UNIQUE
  GLOBAL);
- **(b)** la carga vieja tiene la **PK lógica en NULL** (§8.4): la reactivación es un UPDATE y la PK solo
  se calcula en INSERT (R3).

Con `p_reactivate_if_inactive=true` (load lo manda salvo `reactivateIfInactive:false` en el config, C8), una fila **inactiva** de otra identidad **sí**
se reactiva y se reasigna (migración `20260903180000_offline_response_cross_identity_reactivation`); solo
una fila **activa** de otro dueño sigue dando 23505.

### 8.3 Resultados de la RPC y efectos de la PK lógica

`submit_offline_form_response_with_outcome` devuelve `created / reactivated / noop`:

- **Fila activa con ese `client_local_id`** → `noop` (devuelve el id sin tocar nada). **No sobrescribe y
  no puede.**
- **Fila inactiva propia** → `reactivated`: **reemplaza `response_data` entero** (no mergea), no toca
  `form_attachments` y **no pasa por la PK lógica** (es un UPDATE; ver §12.2).
- **Fila inactiva de otra identidad** + `p_reactivate_if_inactive` → se reactiva y se reasigna a la M2M
  actual, pero el outcome sale **`created`** (el envoltorio solo busca filas propias). No leas el conteo
  de `created` como «filas nuevas» cuando cambiaste de identidad M2M.
- **Fila inexistente** → `created`.

**⚠ La reactivación no versiona por PK lógica: choca.** El trigger de PK (abajo) corre solo en INSERT. La
reactivación es un UPDATE que conserva el `logical_pk_value` que la fila ya tenía: si otra fila **activa**
del form tiene esa PK, el UPDATE choca con `idx_form_responses_active_logical_pk` y sube **23505 (HTTP
409)**. No pisa ni versiona: la fila del legado no entra. Si el mandato es paridad con el legado, hay que
desactivar a propósito la fila activa existente (snapshot antes; es reversible) y reintentar. Antes de
elegir cuál gana, mirá de dónde viene la otra: nativa (`submitted_offline=false`, la tipeó una persona) u
otra carga (`_bulk_upload_source`). No es lo mismo pisar un dato humano que el resultado de otra
herramienta. (Branch de reactivación de `submit_offline_form_response`, definición vigente en
`20260917120000_form_responses_object_gate.sql`.)

**⚠ Efecto lateral destructivo de la PK lógica sobre filas nativas.** `handle_form_response_pk()`
(trigger `handle_pk_before_insert`, creado en `db/migrations/20260425000000_initial_schema.sql`; definición
vigente en `20261014000000_forms_schedule_rules.sql`, que además toma un lock por PK si el form tiene
campos `systemManaged` o es destino de una cascada; la semántica de abajo no cambia), en el modo por
defecto `version`: **cada INSERT con PK no vacía desactiva TODA fila activa del form con la misma PK
(nativas incluidas) y rechaza sus tareas pendientes o en progreso**, sin error. Cargar sobre un form con
`pk_field_id` que **ya tiene respuestas nativas** pisa a las nativas vigentes. **Antes de cargar, medí el
cruce de PKs migradas contra las nativas activas.**

El modo opcional `pk_conflict_mode = reject_unless_edit` (migración `20261007100000_forms_pk_conflict_policy`)
hace que la colisión se **rechace con P0007**. `load.mjs` la cuenta como `fail`; la mitigación es decidir
por fila (no reintentar a ciegas): ver el manejo de P0007 y `--reintentar-conflictos` en
`cargar-historia-kid-2026.mjs` (§10.5).

### 8.4 La PK derivada que no viaja — el fallo más silencioso

Si el `pk_field_id` del form destino es un `info_text` con `dynamicContent`, su valor lo arma el
navegador. `submit_offline_form_response` no renderiza nada: inserta el `responseData` que recibe.
`handle_form_response_pk()` hace `NEW.response_data ->> pk_field_id` y, si es NULL o vacío, retorna
`NEW` **sin ninguna lógica de unicidad**: la fila entra igual, sin `logical_pk_value`, sin deduplicar y
**sin error**. Una migración entera puede cargarse "exitosamente" con la PK de todos sus registros en
NULL. → `derivedFields` (§5.8) y **verificar `logical_pk_value` poblado** tras cargar. Sin `pk_field_id`
seteado en el form (no viaja con `clone-project`, §4.1), tampoco hay PK lógica. (El servidor recalcula un
`info_text` dinámico solo con un flag que nace apagado, §5.8: no cuentes con eso.)

### 8.5 Ritmo de carga y reintentos

- **`load.mjs` es secuencial y sin freno propio:** una RPC por registro, sin concurrencia ni pausas, **sin
  reintentos ni backoff** (`FormsGatewayClient.callRpc` hace una sola llamada), y **no se corta ante un
  fallo**: sigue con las N filas y deja cada error en el state. Una falla sistemática (consentimiento, una
  cascada que rechaza, una validación del servidor) se repite N veces. Por eso el canario de 1 fila y el
  lote de `--limit` van antes de la corrida completa (§1). Las filas en `error` se reintentan solas en la
  próxima corrida: leé la causa antes de volver a correr.
- **Por MCP no hay freno del lado del gateway.** El `/mcp` no tiene rate limit en `tools/call`: los
  limiters del gateway (en memoria, por réplica) cubren solo `register`, `token`, `revoke` y el login. Un
  bucle con una sesión o con un `dyn_mt_` lo frena **el cliente**: una escritura a la vez, pausa entre
  lotes, `idempotency_key` propia por registro lógico (la **misma** al reintentar ese registro; con otro
  input da error) y corte ante el primer error no transitorio (42501, 22023, `NO_PERMISSION`) en vez de
  reintentar. Ante `IDEMPOTENCY_OUTCOME_UNKNOWN` no reenvíes: listá el recurso y verificá si la fila entró.
- Un límite de tasa en `func-forms-dynamo` `/api/rpc` **no está verificado**: no lo des por existente ni
  por inexistente, y medí el ritmo con el lote chico.

---

## 9. Verificación de paridad

**Una carga no está terminada hasta que la paridad está verificada contra el legado EN VIVO.** No contra
el bronze cacheado (verifica el pipeline contra sí mismo) ni contra el log de la corrida.

### 9.1 Destino poblado por carga directa — `verify-parity.mjs`

Compara por form: (1) **conteos** — extracción FRESCA del legado vs `form_responses` activas en destino
(lectura por `bi_reader`); (2) **muestra de valores** — re-aplica el `fieldMapping` sobre el registro
fresco con el motor real (`lib/parity-compare.mjs`) y compara campo a campo, matcheando por
`client_local_id`. Reporte a `runs/<runKey>/parity/`, exit 1 si hay discrepancias.

**Límites actuales (no son los de versiones viejas):**

- **(a) El conteo** compara **filas KID crudas** (sin dedupe, sin `excludeWhen`, sin bajas) contra
  **todas** las respuestas activas del form, **nativas incluidas**. Un form con `dedupeLatestPerGroup`,
  `excludeWhen`, `legacyStatus` o actividad real de usuarios **siempre** da MISMATCH (regla R8 del maestro
  de clientes): separá las nativas (`submitted_offline=false`) a mano.
- **(b) La muestra** da "no encontrado" para filas que perdieron en el dedupe y para forms con
  `clientLocalIdSeed` por form (§8.1). No aplica dedupe, ordinal, derivados ni repetidores.
- **(c)** Un "0 mismatches" con ambos lados vacíos **no prueba nada** (R1): medí el **% de llenado por
  campo**.

### 9.2 Destino poblado por promoción — `verify-prod-promote-parity.mjs`

```
node verify-prod-promote-parity.mjs --config configs/<c>.prod.json \
  --via-promote configs/<c>.qa-sandbox.json [--only <slugs>] [--sample 25]
```

`verify-parity.mjs` contra un destino promovido **reporta "todo faltante" sin que falte nada** (matchea
por la fórmula del legado y toma el `destinationFormId` del config: las dos premisas son falsas ahí).
Este script recorre el linaje (§11.4) y compara: **conteos** (filas del legado y cuántas siguen vigentes
según `legacyStatus` vs filas vivas en PROD), **cobertura** (en qué eslabón se pierde cada fila:
`sinSandbox`, `sinPromote`, `sinFilaProd`, `inactiva`, y cuántas filas de PROD no las explica ninguna
fila del legado: las nativas) y **valores** (muestra con el motor real). Es 100% solo lectura.

### 9.3 Fabric

El notebook Bronze de `fabric-dynamo` lee **siempre `pg-dynamo-prod`**, sin importar el stage. Un proyecto
que vive en `pg-dynamo-qa` es **estructuralmente invisible** para Fabric: para QA, `verify-parity.mjs` es
el sustituto aceptado; para PROD, verificar además por el SQL Analytics Endpoint. (Estado vivo no
verificable por código: confirmar que Bronze siga leyendo solo `pg-dynamo-prod`.)

### 9.4 Un archivo manual del cliente contra lo ya cargado (Fase 1 / Fase 2)

Un cliente ya migrado manda un archivo "para mejorar la data" (export crudo del legado hecho a mano, o un
template de Carga Masiva llenado por alguien). **No asumas cuál fuente manda:** medilo en dos fases.

**Fase 1 — el legado en vivo primero**, mientras haya acceso (aunque sea limitado): carga completa con
paridad 100% contra el legado, sin filtrar por calidad de dato. El archivo manual no reemplaza esto: es un
insumo aparte que se audita después. Cerrá esta fase (bloqueos resueltos o documentados) antes de tocarlo.

**Fase 2 — auditar el archivo CONTRA lo que cargó la Fase 1.** "Tiene más filas" o "se ve más prolijo" no
significa "es mejor".

1. **Clave de match por overlap medido, nunca por nombre de columna:** `prikey` si es un export crudo, o un
   campo calculado presente en las dos fuentes (p. ej. un consecutivo `{{cliente}}|{{sede}}|{{fecha}}-{{hora}}`)
   si es un template sin `prikey`. Para decidir "¿este archivo es de qué form?", cruzá la clave contra el
   bronze fresco de cada form candidato: el correcto pega ~100% y los demás solo en parte (por reuso de
   `prikey` entre tablas del legado).
2. **Comparar valor a valor en las filas que matchean**, no solo conteos ni % de llenado agregado. Por campo
   del `fieldMapping`, clasificar: el legado vacío y el archivo lleno (mejora real); el archivo vacío y el
   legado no (el archivo es peor ahí); los dos con valor distinto (conflicto a resolver). Un campo "60%
   vacío" en el archivo **no** es un problema del archivo si el legado también lo tiene vacío para esas
   mismas filas: es un hueco real del negocio.
3. **Antes de pedirle al cliente que complete un campo "obligatorio"**, verificá si otro form lo consume
   vía `dataSource: shared_resource` (un `labelField`/`valueField` sobre el recurso de este form). Si nada lo
   referencia, el "obligatorio" es solo del form (pensado para la carga por UI): no bloquea el flujo entre
   forms, aunque puede importar para reporting.
4. **El resultado normal es mixto entre forms del mismo cliente:** en un maestro el archivo gana por goleada
   (caso real: un campo clave 98% vacío en el legado, casi lleno en el archivo), en otro el legado ya iba
   adelante (el archivo era un snapshot viejo), en otro mejora 1-2 campos. Medí cada form; no generalices.
   Si el resultado es un maestro duplicado por las dos fuentes, aplica R7 del maestro de clientes.

**Gotcha medido — leer un Excel "prolijo":** un template no repite la marca de fila en todas las filas de
dato. Filtrar por un literal de la primera columna (p. ej. `"TUS DATOS ➜"`) contó solo las ~10 primeras
filas de un archivo con más de 4.000. Contá filas con **cualquier celda no vacía en las columnas de dato**
(o leé por clave de componente con `sheet_to_json` sin `header:1`), nunca por un texto de marca.

---

## 10. Promoción QA → PROD (plantilla de un cliente)

Hay **dos formas** de tener el proyecto en producción; la elección condiciona todo lo posterior (§11.4):

- **Ruta 1 — re-correr el pipeline contra PROD (preferida).** Config nuevo `<cliente>-<legado>.prod.json`
  (mismo `client`, `environment:"prod"`, `projectId` de PROD, M2M de PROD) y la misma cadena de §7.2, **con
  `--confirm-prod-write <projectId>`**. `runs/` se namespacea solo. El destino queda poblado por el camino
  A, así que `verify-parity` y los backfills usan el matcher simple. `wipe` contra PROD es el momento de
  máximo riesgo (§12.1).
- **Ruta 2 — promover un proyecto entero QA/sandbox → PROD.** Para cuando el **diseño** vivo (forms,
  shared_resources, modos) está en QA y PROD tiene una versión vieja a reemplazar.

### 10.1 Los tres caminos de poblado — no son intercambiables

| Camino | Cómo | `client_local_id` | Matcher posterior |
|---|---|---|---|
| **A. Carga directa** (`extract→transform→load`) | Pipeline base | `uuidv5(legacyKey, ns(seed, slug))` (§8.1) | **B** (recalcular) o **A** (clave de negocio) |
| **B. Promoción** entre proyectos Dynamo | `promote` + `migrate-responses` | `uuidv5("<prodFormId>:<sourceResponseId>", NS_promote)`, **sin relación con la clave del legado** | **C** (linaje, `--via-promote`) |
| **C. Captura nativa** (usuarios reales) | SPA / MCP (`forms_submit_private_response`, §0.1) | **NULL** | ninguno: estas filas **no se tocan nunca** |

Correr el matcher B contra un proyecto poblado por promoción **matchea 0 filas y no da error**.

### 10.2 Cómo se promueve (`promote-esm-qa-to-prod.mjs` es la plantilla)

Tiene ids hardcodeados de un caso: para otro cliente se copia y se reescriben las constantes, **respetando
la estructura**:

```
node promote-<cliente>-qa-to-prod.mjs delete --dry-run
node promote-<cliente>-qa-to-prod.mjs delete --confirm      # autorización nombrada
node promote-<cliente>-qa-to-prod.mjs create --dry-run
node promote-<cliente>-qa-to-prod.mjs create --confirm      # resumable
```

1. **Ids a borrar CONGELADOS** en el script, leídos en vivo una vez y revisados con quien autoriza.
2. **Shared resources primero, forms después** (al borrar).
3. **Tiers de dependencia al crear:** maestros sin dependencias → sus shared_resources → forms
   consumidores → sus recursos. Un form que se auto-referencia necesita un paso de patch posterior
   (`patchSelfRef`).
4. **Remapeo de `resourceId` por reemplazo de texto plano** sobre el JSON del schema
   (`JSON.stringify` + `split/join` del uuid viejo por el nuevo).
5. **Fuente de los forms:** `create` **no lee QA en vivo**: lee `runs/<promote>/qa-forms-source.json`
   (array de forms de QA con `id`, `title`, `schema`, …), capturado **a mano antes** (ej. `forms_list_forms`
   + `forms_get_form` por MCP). Ningún script lo genera. Congelalo junto con la lista de ids a borrar.
6. **State resumable** (`formIdMap`, `resourceIdMap`, `selfRefPatched`) escrito tras **cada** objeto.
7. **Lo que el script NO remapea:** `form_mode_config.targetFormId`, `pk_field_id`, `has_analytics` (y
   carpeta y roles del form). Son UPDATE directo a tabla, no RPC del allowlist M2M: **esa pasada la hace el
   agente por MCP** (`forms_set_form_mode`, `forms_set_form_pk`, `forms_set_form_analytics`,
   `forms_set_form_role`) **después** de que los forms existen en PROD y **antes** de cargar respuestas.
   Si te olvidás, los forms de activación/desactivación apuntan al proyecto viejo y la carga entra sin PK.

### 10.3 Datos de la promoción

```
node migrate-<cliente>-responses-qa-to-prod.mjs --dry-run | --confirm
node migrate-<cliente>-blobs-qa-to-prod.mjs     --dry-run | --confirm
```

- **`response_data` viaja TAL CUAL** (mismos `component_id`): no hay transformación y por eso no se
  reusa `load.mjs`.
- **Solo respuestas activas** (filtro hardcodeado, correcto por default). Las inactivas son generaciones
  viejas y bajas legítimas: medido, 24.415 inactivas contra 5.621 activas; quitar el filtro habría
  insertado 20.602 filas de basura sin error. Si hay que promover filas puntuales: **no hay flag para
  eso** (el script solo acepta `--dry-run`/`--confirm`); al copiar la plantilla, agregá un filtro explícito
  por lista de ids con falla ruidosa si un id no existe, **nunca** quites el filtro de activas.
- **`p_skip_notifications: true` SIEMPRE** (§13.1). Con el flag la carga no crea tareas de plantillas
  ni notificaciones. Lo que sí puede escribir después es el motor de reglas programadas (respuestas con
  tarea) y las cascadas (versiones de filas del destino): revisalas en el proyecto destino antes de
  promover (§13.17, §13.18).
- Usa `selectAllPaged` (ya no hay truncado silencioso de 5.000 en este script).
- **`migrate-blobs` es obligatorio si el origen tenía adjuntos:** detecta por **forma del valor**
  (`{files:[url]}` para imagen, string plano para firma), baja el binario de QA con SAS de lectura
  (`POST /api/storage/download-url`), lo sube a PROD (`POST /api/storage/upload-url` → `PUT`) y parchea
  solo esos campos con `patch_offline_response_data`.
- **El `data-state/` del promote NUNCA se borra:** es el único puente `sourceResponseId →
  prodResponseId` del matcher C. Para re-correr, copiarlo a un `--promote-run` aparte.
- `destinationFormId` del config queda **obsoleto** tras promover (§13.3).

### 10.4 Lo que no sobrescribe

La promoción no sobrescribe filas activas (`noop`, §8.3). Sobrescribir de verdad exigiría una migración
de DB nueva; el patrón existente es desactivar + reenviar con el mismo `client_local_id` (§12.2).

### 10.5 Plantilla de carga con fases: `cargar-historia-kid-2026.mjs`

No es una herramienta genérica (es de un cliente), pero es **el patrón a copiar** cuando una carga toca un
form con PK y respuestas nativas: dry-run por defecto, fases explícitas, **precondiciones duras** (exit 2)
antes de escribir, **canarios** antes del lote, state por `client_local_id`, **nunca**
`p_reactivate_if_inactive`, y manejo de P0007 por fila (`--reintentar-conflictos`). Citarlo como patrón;
copiarlo y editarlo, no ejecutarlo tal cual.

---

## 11. Adjuntos (fotos, firmas, evidencia)

La API tabular del legado no devuelve binarios, **pero cada fila suele traer la URL del adjunto**,
descargable con la MISMA credencial Basic.

### 11.1 Diagnóstico primero (a mano)

`check-field-coverage.mjs` **no está en `main`** (§4.3). Medir a mano antes de backfillear: filas del
legado con el campo no vacío → cuántas resuelven una `form_response` viva → cuántas están **vacías** (el
gap real) vs **ya pobladas** → y de las pobladas, cuántas tienen fila en `form_attachments` (OK) vs
**cuántas NO** ("foto cargada pero rota", 403 al leer). Ese último caso es un bug distinto y **no se
arregla con un backfill normal**: el campo ya está poblado y la guarda de idempotencia lo saltea.

### 11.2 El pipeline de 5 pasos (`lib/backfill-attachment.mjs`)

1. **GET** del binario en el legado con Basic Auth.
2. **`POST /api/storage/upload-url`** (M2M) → SAS de escritura.
3. **`PUT`** del binario al SAS (`x-ms-blob-type: BlockBlob`, `If-None-Match: *`).
4. **`submit_form_attachment`** → registra el adjunto en `form_attachments`.
5. **`patch_offline_response_data`** → escribe `response_data[fieldId]`. Desde
   `db/migrations/20261008000000_submit_form_attachment_response_data_merge.sql` el paso 4 **puede** mergear
   `response_data` en campos `file_*`/`image_*`, pero solo con prueba de upload (ticket redimido) y si no,
   es no-op silencioso: el backfill no depende de eso y siempre hace el paso 5.

**Prueba de upload (`ATTACHMENT_UPLOAD_UNPROVEN`).** Con el kill-switch
`forms_runtime_flags.attachment_upload_proof_enforcement` encendido, todo INSERT en `form_attachments`
sin prueba falla con `42501 ATTACHMENT_UPLOAD_UNPROVEN`. La prueba es un grant de escritura (lo registra
el SAS que emite la Function App en `/api/storage/upload-url`), un ticket de subida redimido o un link de
subida redimido. El flag nace **apagado** y su estado en PROD no está verificado: asumí que puede estar
encendido. El backfill cumple porque el paso 2 pide el SAS a la Function App. **Regla:** pedí siempre el
SAS a la Function App, o usá `forms_begin_attachment_upload` y `forms_finish_attachment_upload`. No
cumplen subir el blob por otra vía (otro SAS, `az storage`, un cliente propio) y registrarlo después, ni
re-registrar blobs subidos antes de que existiera el ledger de grants.

`purpose`: `'signature'` **exige `image/png`** server-side; `'image'` para `image_single`. Verificá el
content-type real del legado antes.

### 11.3 Forma del valor por tipo de campo

| Tipo | Valor en `response_data` |
|---|---|
| `image_*`, `file_*` | `{ "files": ["<url>"] }` |
| **`signature`** | `"<url>"` (**string plano**) |

**⚠ Bug vigente en `main`:** `lib/backfill-attachment.mjs` escribe la forma de imagen `{files:[url]}`
**también para `purpose:'signature'`**. El renderer (`FormRenderer.tsx`) solo le pasa al campo de firma
valores `string`, así que la firma backfilleada **se ve vacía al editar** la respuesta (y si es
obligatoria, obliga a volver a firmar). El arreglo del script existe solo sin commitear (§4.3). **No
corras el backfill de firmas de `main` tal cual.** El servidor ya tiene la vía correcta,
`submit_form_signature`: exige un ticket de subida con `purpose:'signature'` redimido e `image/png`, y
escribe la URL como string. Vías hoy:

- **Pocas firmas → por MCP**, sobre la `form_response_id` ya cargada (la respuesta tiene que existir
  antes): `forms_begin_attachment_upload({ ..., purpose:"signature" })` + PUT +
  `forms_finish_attachment_upload({ ..., purpose:"signature" })`.
- **Muchas → copiá el backfill** y cambiá los pasos 2-5 por `storage_mint_upload_ticket`
  (`purpose:'signature'`, `image/png`) → `POST /api/storage/upload-url` con ese ticket → PUT →
  `submit_form_signature` (sin `patch_offline_response_data`). Esta receta sigue el contrato que usa el
  MCP, pero **no se probó de punta a punta con un script M2M**: validala con el canario.

En el canario, verificá que el campo quede como string y que la firma se vea al editar.

### 11.4 Matchers — elegir mal es escribirle la foto a otra persona

| Matcher | Cuándo | Cómo |
|---|---|---|
| **A — clave de negocio** (`buildLogicalPkIndex`) | El form tiene PK lógica única y `logical_pk_value` poblado | Índice `logical_pk_value → response`; con varias filas para la misma clave gana la **más reciente** |
| **B — `client_local_id` recalculado** (`buildItemsByClientLocalId`) | El destino se cargó **directo** y no hay clave única | Recalcula `expectedClientLocalId` contra el **mismo bronze cacheado** que alimentó la carga |
| **C — linaje de promoción** (`buildItemsByPromoteLineage`, `--via-promote`) | El destino se pobló **por promoción** | Cadena de 3 saltos, determinística |

Cadena del matcher C:

```
prikey (bronze) → clientLocalId(seed_sandbox, slug, 'ENDPOINT:prikey')        [fórmula de transform.mjs]
  → form_response del SANDBOX con ese client_local_id                          [lectura del proyecto origen]
  → data-state/<sandboxFormId>.json[<sandboxResponseId>].responseId            [registro del promote]
  → form_response REAL de PROD
```

Todo **fail-closed**: un archivo ausente o un form sin mapear es **error**, no default. Si dos filas del
legado resuelven la MISMA response destino, **aborta**. **A vs C:** A es inmune al churn de `prikey`
(medido: 25 de 227 respuestas de PROD no se alcanzaban desde el `prikey` actual y el linaje las habría
perdido en silencio). `backfill-photos.mjs` corre **A y C y los cruza**: si resuelven responses distintas,
**aborta**.

**`--via-promote` es obligatorio cuando el destino se pobló por promoción:** (1) el `destinationFormId`
del config está obsoleto (el form real sale del `formIdMap` del promote: el matcher lo toma de ahí y
loguea la discrepancia); (2) el `client_local_id` destino vive en el namespace del promote.

### 11.5 La guarda de idempotencia — manda la DB, no el archivo de estado

`fetchAlreadyWrittenIds` consulta **las dos tablas** (`response_data` poblado ∪ `form_attachments` con ese
`original_field_id`); cualquiera de las dos señales basta para **no escribir**. El state a disco se guarda
cada 10 ítems: una corrida que muere a mitad (caso real: ENOSPC) deja hasta 9 filas escritas que el state
no registró (medido: el state decía 1.080 y el destino tenía 1.090); sin la guarda, el resume reescribe
(segundo blob, segunda fila en `form_attachments`). Se consultan las dos tablas porque el paso 4 ocurre
**antes** del 5. Es **fail-closed**: si esa lectura falla, aborta. **No debilitar la guarda
`byAttachment`.**

### 11.6 Los backfills son plantillas, no genéricos

`backfill-photos.mjs`, `backfill-firma-profesores.mjs` y `backfill-evidencia-ingresos.mjs` tienen **el
slug, el `comp-…` del campo y la columna del legado puestos en el código** (constantes `FORM_SLUG`, etc.).
Para otro cliente o campo: copiar el script y cambiar esas constantes. Además:

- Leen el bronze en `bronze/<sourceFormId>.json`, no en el `endpoints[0].path` sanitizado (coinciden en
  algunos clientes y no en otros).
- `DEFAULT_PROMOTE_RUN_DIR` apunta a `runs/esm-promote-to-prod`; usar `--promote-run <dir>` para otro.
- La URL de blob sale de `destination.environment` (§5.1).
- Comparten flags: `--config` `--dry-run` `--limit N` `--include-inactive` `--via-promote <config-sandbox>`
  `--promote-run <dir>` `--confirm-prod-write`. `--via-promote` es opcional en los 3 de `main` (con él,
  matcher C; sin él, A o B según el script). Los backfills de asistencia/egresos que lo exigían no están
  en `main` (§4.3).

### 11.7 Reglas de contenido y protocolo

- **`skipInactive: true` por default.** Una response desactivada es una baja legítima; escribirle un
  adjunto la deja "viva a medias". `--include-inactive` necesita una razón.
- Foto y firma de la MISMA response se backfillean con scripts independientes, en cualquier orden:
  `patch_offline_response_data` **mergea** (`||`), no reemplaza.
- Protocolo: `--dry-run` sin límite (los números deben coincidir **exactamente** con el diagnóstico de
  §11.1) → `--limit 20` real, **verificado extremo a extremo a mano** (SAS de lectura → GET del blob → 200
  con tamaño y content-type reales) → segunda pasada en `--dry-run` que debe marcar esas 20
  `already-in-prod` → corrida completa.

---

## 12. Wipe, rollback y reparaciones

### 12.1 `wipe.mjs` — el script más peligroso del pipeline

Desactiva (soft-delete, `forms_admin_deactivate_responses`) las respuestas **de origen migración** del
form destino para poder recargar limpio.

- **El filtro `submitted_offline = true` es obligatorio, único y sin flag para desactivarlo, a
  propósito.** La primera versión listaba TODAS las responses: en un proyecto recién clonado daba 0 por
  casualidad, pero contra PROD real 7 de 10 forms tenían respuestas **nativas** y habría desactivado **201
  respuestas reales de un cliente**.
- `form.wipeAlsoBulkUpload: true` (opt-in) agrega **con OR** las filas con
  `response_data._bulk_upload_source` (carga CSV previa que `submitted_offline` no marca). Nunca reemplaza
  el filtro base.
- También filtra `is_active = true`: sin eso una corrida "hasta converger" nunca converge.
- **Efectos colaterales de toda desactivación** (`wipe`, `deactivate-legacy-inactive`,
  `forms_deactivate_responses`): las tareas `Pendiente` y `En Progreso` vinculadas pasan a `Rechazado` en
  la misma transacción (reactivar no las restaura), el registro sale del recurso compartido que alimenta
  si el form es un maestro, y se recalcula el cierre automático de tareas por pagos. En un proyecto en
  uso, contá las tareas abiertas de esas respuestas antes de desactivar.
- **⚠ Con ≥5.000 filas (o 1.000), wipe NO funciona y sale en verde.** Hace **un** `select` sin paginar.
  `lib/forms-gateway-client.mjs` lanza `POSSIBLE_TRUNCATION` si un `select` sin `range` devuelve justo
  1.000 o 5.000 filas; `wipe.mjs` atrapa el error, **omite ese form con `⚠ no se pudo listar…` y termina
  con exit 0**. Un form grande **nunca se wipea** y la corrida parece éxito (caso real: 5.000 filas de un
  wipe truncado en una visita técnica). **Leé el log buscando esa línea: no es "0 filas".** Hasta que wipe
  use `selectAllPaged`, un form de ese tamaño no se puede wipear con este script ("correr de nuevo hasta
  0" **no** aplica). El tamaño máximo del array de `forms_admin_deactivate_responses` tampoco está
  verificado.
- **Un wipe exitoso ARCHIVA el `state/<slug>.json` de load** (`.stale-<timestamp>`, nunca lo borra): la
  señal explícita de que el state quedó inválido.

### 12.2 Por qué `load.mjs` no adivina si su state es viejo; rollback

`is_active=false` es **exactamente el mismo estado** para "se reseteó" y "se dio de baja legítimamente".
Ninguna heurística sobre `form_responses` los distingue, y equivocarse **revive bajas reales en silencio**
(near-miss medido: 441/668 filas inactivas por baja legítima). La señal vive en `wipe.mjs`; `load.mjs`
ofrece **`--reset-state`** (archiva, no borra) cuando el destino se reseteó por otra vía.

Rollback de una corrida fallida: `wipe --only <slug>` → corregir config/`fieldMapping` → `transform --only
<slug>` → `load --only <slug>` (con `--reset-state` si el reset fue externo). **No existe "deshacer"
físico:** todo es baja lógica, y `p_reactivate_if_inactive:true` hace que la recarga **recupere** las
filas propias inactivas en vez de duplicarlas.

**⚠ La reactivación no pasa por la PK lógica.** Es un UPDATE: no versiona, no da P0007, reemplaza
`response_data` y deja el `logical_pk_value` que tenía la fila, aunque el dato nuevo traiga otra PK. Sobre
un proyecto **en uso**, una recarga después de `wipe` (o con `--reset-state`) revive **todas** las filas
migradas propias que estén inactivas, también las que se dieron de baja a propósito (form de baja,
`deactivate-legacy-inactive`, `forms_deactivate_responses`) y no tienen reemplazo vivo. Esas vuelven a
aparecer en maestros y desplegables **sin error**. Si la misma PK ya tiene otra fila viva (una versión
nativa), el índice único `idx_form_responses_active_logical_pk` rechaza la reactivación con **23505** y
`load.mjs` la cuenta como `fail`: no duplica, pero tampoco carga. La excepción son las filas con
`logical_pk_value` NULL (§8.4), que no tienen esa protección y sí pueden quedar duplicadas. Antes de
recargar sobre un proyecto en uso, medí cuántas filas propias inactivas hay por `deactivation_reason`
(bajas legítimas contra wipe) y cuántas tienen otra fila viva con el mismo `logical_pk_value`. Excluí las
bajas legítimas, o usá el patrón de `cargar-historia-kid-2026.mjs`, que nunca usa
`p_reactivate_if_inactive` (§10.5).

**Reescribir `response_data` entero:** la única vía es desactivar + reenviar con el mismo
`client_local_id` y `p_reactivate_if_inactive:true` (patrón de `fix-registro-instrumento-dia-jornada.mjs`).
El camino de reactivación borra `response_data` pero **no toca `form_attachments`**: una guarda `byAttachment`
marcará esas filas `already-in-prod` y el campo de adjunto queda vacío para siempre. Re-aplicar el backfill
"después" no lo salva.

### 12.3 `patch-fields.mjs` — el `fieldMapping` ganó campos después de cargar

```
node patch-fields.mjs --config ... --only <slug> --fields comp-A,comp-B [--client-local-ids a,b] [--dry-run]
```

`load.mjs` es idempotente: re-correrlo con un mapping ampliado no propaga nada (`noop`). `patch-fields`
sí, vía `patch_offline_response_data`. `--fields` es **obligatorio y explícito**. Lleva **su propio state
por combinación de campos** (`state/<slug>.patch-<campos>.json`, saltea `ok`): para repetir, borrá o
archivá ese archivo. `--client-local-ids a,b` limita a filas puntuales (canario). `P0002`
(`RESPONSE_NOT_FOUND`) = no hay fila `submitted_offline` de **esta misma identidad M2M** con ese
`client_local_id` (no cargada, cargada por otra identidad, o nativa): nunca éxito. **En un maestro que alimenta `shared_resources`,
no parchees:** el patch **no** re-sincroniza el recurso; hacé baja + load (R4).

### 12.4 `deactivate-legacy-inactive.mjs` — cuidados

- Exige `primaryKeyField` **explícito** en el form (§5.2).
- Recorre el bronze **crudo, sin deduplicar**: con `dedupeLatestPerGroup`, las filas perdedoras cuentan
  como "sin respuesta cargada" y el script puede salir con **exit 1** aunque load esté completo. **Leé el
  desglose antes de concluir que load quedó incompleto.**
- Arma el nombre del bronze sin `endpointFilename`: un `endpoint.path` con `?` no se encuentra.
- Acepta `--reason`.
- Mismos efectos colaterales que `wipe` (§12.1): tareas abiertas a `Rechazado` y baja del recurso
  compartido.

### 12.5 Analytics y los backfills

`analytics.normalize_form_responses()` (pg_cron cada 5 min) re-normaliza las filas de forms con
`has_analytics=true` cuyo `updated_at` cae dentro de la ventana caliente: los últimos 15 min o, si la
última corrida exitosa es más vieja, desde 30 s antes de ella. Todo UPDATE de `form_responses` pone
`updated_at = now()`, así que un `patch_offline_response_data` entra solo en la corrida siguiente.
Verificá en analytics pasados unos 15 min; si el dato no aparece, revisá `has_analytics` del form antes de
pensar en «re-tocar» filas. Es lectura del código vigente de `analytics-dynamo`, no se probó en vivo.
`retouch-response-updated-at.mjs` (§4.3) **no está en `main`** y, según este código, no hace falta.

---

## 13. Gotchas medidos — ninguno hipotético

### 13.1 🔴 `p_skip_notifications: true` — SIEMPRE

Cada INSERT en `form_responses` dispara el trigger de notificaciones sin importar qué RPC lo hizo. Una
corrida real de **18.129 registros sin este flag generó 14.351 notificaciones reales**: correos a clientes
finales. El flag está gateado a **global-admin o project-admin del proyecto del form**; la M2M de este
pipeline siempre se invita como project-admin (§7.1), así que cumple por diseño. Por MCP
(`forms_submit_private_response`, §0.1) el parámetro se llama `skip_notifications` y solo lo acepta un
**global-admin**. No silencia solo correos: tiene **tres efectos** sobre la fila insertada.

1. No encola sus notificaciones custom (email y webhook).
2. No crea **ninguna** tarea de las plantillas activas, y la omisión no aparece en
   `forms_list_task_template_skips`.
3. No escribe ledger de consentimiento. Si el form tiene configuración de consentimiento vigente, exige
   una `client_attestation` vigente del form: sin ella, **cada fila** falla al commit con 42501
   `CONSENT_REQUIRED`. No hay tool que lea la configuración de consentimiento de un form: preguntá a
   quien lo configuró o mirá `forms_list_consent_records({ form_id })` (si devuelve registros, hay
   configuración; vacío no prueba que no la haya). Si la tiene, registrá antes
   `forms_record_client_attestation({ form_id, reference, scope_purposes, valid_until })` (global-admin o
   project-admin, con la autorización del cliente documentada en `reference`).

El flag no cubre lo que escriben otros motores después de la carga: cascadas (§13.17) y reglas
programadas (§13.18). Verificá **cero** notificaciones tras cargar con
`forms_list_notifications({ project_id, status:"pending" })` y con `status:"sent"` (tope de 200 por
llamada y sin filtro de fecha: leé `scheduled_at` y `created_at` para quedarte con la ventana de la
corrida); no lo asumas.

### 13.2 🔴 El data-plane trunca en 5.000 filas SIN avisar (y el cliente M2M lo detecta)

Un `select` plano devolvía exactamente 5.000 filas cuando el total era 10.569. `forms-gateway-client`
ahora falla con `POSSIBLE_TRUNCATION` ante 1.000/5.000 filas **sin `range`**. Cualquier consulta que pueda
pasar de 5.000 usa **`selectAllPaged`** (paginación por `range`, tope de 500 páginas). Topes vigentes
(`shared/dataRelations.ts`): `form_responses` 5.000; el resto de las relaciones, 1.000 por defecto salvo
las que declaran su propio `maxRows`.

### 13.3 🔴 `destinationFormId` obsoleto tras una promoción

El config declara el form del proyecto viejo, que en el vivo tiene **0 respuestas**. Un script que lo use
matchea contra un form vacío y reporta "0 sin match". El form vivo sale del `formIdMap` del promote; todo
script por linaje **loguea la discrepancia**: leé ese log.

### 13.4 🔴 `runs/` se namespacea por `client + environment + projectId`

Dos bugs reales: (a) el mismo `client` en los configs de QA y PROD reusaba el `state/` de QA en PROD:
`load.mjs` habría saltado 18.128 registros como "ya cargados" **sin escribir nada en la base real**,
reportando éxito; (b) dos **proyectos** del mismo cliente×ambiente colisionaban igual. Por eso `runRoot()`
falla ruidosamente si falta `environment` o `projectId`. Un config reusado entre ambientes o proyectos es un
bug.

### 13.5 `state` clave = `endpoint:legacyKey`, nunca `legacyKey` solo

Un form alimentado por varios endpoints tiene `prikey` autoincrementales independientes que **se repiten**
(1294/1309 coinciden entre dos endpoints de un mismo form).

### 13.6 Un state viejo y stale — ver §12.2

### 13.7 `endpoint.fieldMappingOverrides`

Cuando N endpoints alimentan el mismo form pero uno trae una columna distinta (o no la trae), el override se
mergea **componente por componente** sobre el `fieldMapping` base solo para ESE endpoint.

### 13.8 El legado devuelve a veces `name` y a veces `label`

Verificado dentro del **mismo form**: una columna viaja como label (`"18:00-19:00"`) y otra como name
(`"Tecnica_Vocal"`). Ningún `mapValues` se construye desde el XForm sin contrastarlo con el bronze real.

### 13.9 Multi-valor → ARRAY, no string

Crudo, `"Bajo Guitarra Piano"` no se puede filtrar: el `dynamicFilter` sin `filterMode` compara por
igualdad exacta y el desplegable dependiente sale vacío **siempre**, sin error. → `splitToArray` +
`filterMode: "array-contains"` del lado del consumidor.

### 13.10 El schema del form origen NO se lee de Fabric Bronze

`LH_BRONZE.SUPABASE.forms.schema` es `varchar` de ancho fijo y **trunca** el jsonb de forms grandes (visto:
7978 bytes, JSON inválido). `bi_reader` contra Postgres directo trae el jsonb completo.

### 13.11 Firewall temporal para `bi_reader`

Ni `sourceSchemaRead` ni `destinationRead` tienen la IP local abierta. Crear la regla temporal
(`az postgres flexible-server firewall-rule create ... --rule-name TempSchemaRead`), correr, y **borrarla
siempre**, verificando que solo queda `AllowAllAzureServicesAndResourcesWithinAzureIps`.

### 13.12 Token M2M ~1h

`FormsGatewayClient` lo renueva 60s antes de expirar; el secret vive solo en memoria.

### 13.13 `POST /api/data`, no GET estilo PostgREST

El data-plane **solo registra POST/OPTIONS** (`{kind:'select'|'mutate', query:{...}}`, y también
`kind:'batch'` con un máximo de 10 ítems por defecto, `DATA_MAX_BATCH_SIZE`). Un `GET
/api/data/form_responses?...` da 404, que se confunde con "0 filas". Para "la clave jsonb existe" no hay
operador `?`: `{column, jsonKey, op:'is', value:null, negate:true}`.

### 13.14 El body de `/api/rpc/{name}` es PLANO

Los `p_*` directos, **no** envueltos en `{"args": ...}`.

### 13.15 Un dato que el legado nunca tuvo bien sigue siendo falso

Importes `"000000"`, edades con otra fórmula, estados "anteriores" parecidos al vigente. Verificar la
columna contra filas reales antes de mapearla y **reportar el conteo** normalizado. Todo va a
`*.warnings.json`.

### 13.16 Extract truncado, query ignorado, `POSSIBLE_TRUNCATION`

Ver §2.2 (extract sin guarda, query params desconocidos ignorados) y §12.1 (wipe omite el form). Los tres
son el mismo patrón: **no-op que se ve como éxito**.

### 13.17 🔴 Las cascadas entre forms se disparan con CADA fila cargada

`p_skip_notifications` no las apaga. El trigger `zz_apply_form_cascades` (AFTER INSERT, solo filas vivas)
corre para toda inserción en `form_responses`, sin mirar `submitted_offline` ni el flag y venga la fila del
pipeline, de MCP o de Excel: cada fila migrada en un form que es **origen** de una regla habilitada
versiona las filas vivas del form **destino** enlazadas (aplica su `set`), y con `on_match:"reject"` o
`require_target:true` la fila migrada se **rechaza** (22023; `load.mjs` la cuenta como `fail`). Si la
versión del destino no se puede escribir, se revierte la fila origen. Una recarga por reactivación
(UPDATE, §12.2) no las dispara.

Antes de cargar: `forms_list_cascade_rules({ project_id })` y, por cada regla cuyo `source_form_id` sea un
form destino de la migración, decidí con quien autoriza:

- **(a) Deshabilitarla durante la carga** (`forms_set_cascade_rule({ id, enabled:false })`) y volver a
  habilitarla al terminar, si el estado del destino ya viene del legado. Es una escritura de configuración
  sobre el proyecto del cliente (§1), y mientras está apagada **tampoco corre para los usuarios reales**.
- **(b) Dejarla y cargar en orden** (maestros primero, eventos después, en orden cronológico), sabiendo
  que el estado final del destino lo escribe la cascada.

Simulá con `forms_preview_cascade({ rule_id, source_response_id })` (no escribe; con `rule_id` simula
aunque la regla esté deshabilitada) y verificá el efecto real con `forms_list_cascade_log({ rule_id })`
después del canario de 1 fila.

### 13.18 🔴 Las reglas programadas (motor M1) toman las filas migradas como candidatas

Las reglas programadas (tabla `form_schedule_rules`, tools `forms_*_schedule_rule*`) son el motor M1, lo
que el negocio llama «formularios automáticos». **No** son las `ops_automation_*` del planner de ops (otro
sistema, sin relación con Forms): una regla M1 creada sin `enabled` nace **habilitada**; una automatización
de ops nace apagada.

El cron `forms-run-schedule-rules-daily` (10:00 UTC) y la corrida de cierre
`forms-run-schedule-rules-closing` (04:30 UTC = 23:30 Bogotá, solo reglas `weekly`/`once`; salta las
reglas cuyo form destino tiene una notificación custom activa) evalúan **toda** respuesta viva del form origen que cumpla `source_filter`, sin distinguir
si vino del legado. En reglas `rolling_months`, `rolling_days` y `calendar_month`, la primera corrida
después de una carga histórica puede crear respuestas nuevas en `action.target_form_id` (por ejemplo,
cobros) por cada registro migrado, para todas las ocurrencias desde `starts_on` hasta hoy (el caso que el
propio motor documenta: una matrícula migrada con ancla de hace años). Procesa hasta 1.000 ocurrencias
nuevas por regla y por corrida, y sigue con el resto en las corridas siguientes. Las reglas de calendario
(`weekly`/`once`) solo generan dentro de su ventana `[max(starts_on, hoy − catchup_days), hoy +
lookahead_days]` (`catchup_days` vale 0 por defecto), pero también toman los registros migrados. Esas
respuestas nacen **con tarea y con notificaciones**, salvo que la fecha de la ocurrencia sea anterior a
`tasks_from` (con `tasks_from` en NULL, siempre nacen con ambas). `p_skip_notifications` de la carga no las
cubre: las escribe el motor, no `load.mjs`.

El job de calendario cada 10 min se retiró (migración `20261122000000`). Las reglas con `cadence.on_submit`
(la migración lo dejó en `true` en toda regla `weekly`/`once` habilitada) se disparan al guardar
(trigger `zzz_schedule_on_submit`, con cadena de hasta 4 saltos). `load.mjs`/`pload`
(`p_skip_notifications`) y la carga Excel no lo disparan; una carga por MCP sin `skip_notifications` sí.
Las ocurrencias de hoy que no se crearon al guardar las recoge la corrida de cierre de las 23:30.
`forms_list_schedule_runs` filtra por `origin` (`cron`/`manual`/`submit`/`chain`/`closing`).

Antes de cargar: `forms_list_schedule_rules({ project_id })`. Por cada regla cuyo `source_form_id` sea un
form de la migración, revisá `enabled`, `cadence.type`, `starts_on` y `tasks_from` con quien autoriza.
Después de cargar y **antes del próximo cron**:
`forms_run_schedule_rules({ project_id, rule_id, dry_run:true })` y leé `summary.created` y
`summary.reverted`. Si no es lo esperado, deshabilitá la regla
(`forms_set_schedule_rule({ project_id, id, enabled:false })`, una escritura de configuración: §1) hasta
resolverlo. Historial: `forms_list_schedule_runs` y `forms_list_schedule_occurrences`. Para anular una
ocurrencia ya creada existe `forms_void_schedule_occurrence`: leé su descripción antes de usarla.

---

## 14. Deuda conocida del código (qué hace hoy y cómo evitarlo)

| Tema | Qué hace hoy en `main` | Cómo evitarlo |
|---|---|---|
| `wipe.mjs` con ≥5.000 filas | Omite el form con `POSSIBLE_TRUNCATION` y sale exit 0 (§12.1) | Leer el log; no hay wipe posible de un form grande hasta que use `selectAllPaged` |
| Firma backfilleada | Escribe `{files:[url]}` también para `signature`; se ve vacía al editar (§11.3). Fix solo local (§4.3) | Usar `submit_form_signature` (MCP begin/finish o ticket), §11.3 |
| `clone-project.mjs` con `projectId` vacío | Se cae con `run-paths: …projectId es obligatorio` antes de imprimir el paso de §7.1; `exit 2` inalcanzable, tampoco con `--target-project-id` (§7.1) | Hacer el paso 3 de §7.1 antes; escribir el `projectId` en el config |
| Semilla por form | `verify-parity`, backfills y matcher C ignoran `form.clientLocalIdSeed` (§8.1) | No usarlos sobre un form con semilla propia hasta que entre `clientLocalIdSeedFor` |
| `derivedFields` | `validateDerivedFields` está importada y **nunca se llama**; no hay chequeo de "nadie escribe el `pk_field_id`" (§5.8) | Verificar a mano |
| `deactivate-legacy-inactive` | Sin default de `primaryKeyField`; bronze sin `endpointFilename`; sin dedupe → exit 1 esperable (§12.4) | Config explícito; leer el desglose |
| `extract.mjs` | Sin guarda de truncamiento, sin reintentos, sin timeout, ignora query params desconocidos (§2.2) | Comparar conteo con `limitValue`; reintentar a mano |
| `clone-project.mjs` | Copia solo `title, description, schema, is_public, status`; no viajan `pk_field_id`, `form_mode*`, `has_analytics`, carpeta ni roles del form | Setear por MCP (`forms_set_form_pk`, `forms_set_form_mode`, `forms_set_form_analytics`, `forms_set_form_role`) **antes** de cargar |
| `verify-parity.mjs` | Conteo crudo vs activas con nativas (§9.1) | Separar nativas; medir % de llenado |
| Scripts de promoción | Sin guard `--confirm-prod-write` (§1); `qa-forms-source.json` se captura a mano (§10.2) | Autorización humana nombrada |
| Backfills | Plantillas con constantes de cliente (§11.6) | Copiar y editar constantes |
| `load.mjs` | Secuencial, sin reintentos ni backoff, no se corta ante fallos (§8.5) | Canario y `--limit` antes de la corrida completa |
| Efectos laterales de cargar | `p_skip_notifications` no apaga cascadas ni reglas programadas, y con consentimiento configurado exige `client_attestation` (§13.1, §13.17, §13.18) | Revisar antes de cargar; verificar tras el canario |
| Comentario de `lib/field-mapping.mjs` y `_note` de los configs ESM | Dicen que `submit_offline_form_response` no recalcula `calculation`: obsoleto desde 2026-09-19, el servidor lo recalcula (§5.6, §5.8) | Cargar los operandos; ignorar el comentario |

Marcador de config `_BLOQUEADO` (usá `forbidStages`), `check-field-coverage`, `retouch-response-updated-at` y los backfills de
asistencia/egresos: **no existen en `main`** (§4.3).

---

## 15. Checklist de cierre, anti-patrones y dónde se documenta

### 15.1 Antes de dar una migración por terminada

- [ ] Form destino existente con `pk_field_id`, modos y analytics (§0, §10.2 punto 7).
- [ ] `extract`: ningún conteo igual a `limitValue` (§2.2).
- [ ] `transform` sin warnings inexplicados; `widen-maxlength` aplicado; `repeaterMax` cubre el legado.
- [ ] Cruce de PKs migradas contra nativas medido (§8.3).
- [ ] `load`: `0 fail` (P0007 incluido); los `skip` se explican por idempotencia, no por state stale.
- [ ] `logical_pk_value` **poblado** en los forms con PK (§8.4).
- [ ] Bajas del legado aplicadas (`deactivate-legacy-inactive`) y conteo cuadrado (§12.4).
- [ ] Paridad contra el legado **en vivo**, conteos **y** muestra, y % de llenado por campo (§9).
- [ ] Adjuntos: cobertura medida (§11.1), gap cerrado o documentado, **0 campos "poblados sin
      `form_attachments`"**, forma de firma correcta (§11.3), SAS pedido siempre a la Function App (§11.2).
- [ ] Cero notificaciones disparadas: `forms_list_notifications` en la ventana de la corrida (§13.1).
- [ ] Cascadas y reglas programadas revisadas antes de cargar y su efecto verificado después
      (`forms_list_cascade_log`, `forms_run_schedule_rules` con `dry_run:true`) (§13.17, §13.18).
- [ ] Consentimiento: `client_attestation` vigente si el form tiene configuración (§13.1).
- [ ] Si algo se cargó por MCP: una escritura a la vez, `idempotency_key` y corte ante errores sistemáticos
      (§8.5); anotado qué camino cargó qué (§0.1).
- [ ] Roles / user_roles / task_templates clonados si el proyecto los usa (§7.4).
- [ ] Tras una promoción: `targetFormId`, `pk_field_id`, `has_analytics` seteados por MCP; sin URLs de blob
      de otro ambiente en `response_data` (§10).
- [ ] Firewall temporal de `bi_reader` **borrado**.
- [ ] Corrida documentada **en Contextos** (abajo), no en `docs/plans/` del repo.

### 15.2 Anti-patrones

- Correr el pipeline contra PROD sin haberlo verificado en QA, o sin `--confirm-prod-write`.
- Correr `wipe.mjs` sin mirar su conteo, o "mejorar" su filtro de origen; creer que "0 filas" no es un
  form omitido (§12.1).
- Quitar el filtro de activas de una promoción.
- Usar el matcher del legado contra un destino promovido (o al revés): matchea 0 y no falla.
- Confiar en el `state/*.json` local como fuente de verdad: manda la DB (`client_local_id` en carga,
  `fetchAlreadyWrittenIds` en backfill).
- Borrar `data-state/` del promote. Debilitar la guarda `byAttachment`.
- Cargar sobre un form con PK y nativas sin medir el cruce (§8.3). Cargar sin `derivedFields` un form cuya
  PK calcula el navegador.
- Escribir un `mapValues` desde el catálogo del XForm sin contrastar el bronze, o dejarlo vacío en un form
  con selects. Heredar el vocabulario del legado.
- Combinar `mapValues` de primer nivel con `splitToArray`/`zeroAsEmpty` esperando que apliquen (§5.6).
- Adivinar la paginación de un legado nuevo copiando `limit=100000` de KID: verificar en vivo.
- Hardcodear el `user_id` de la M2M (leerlo con `get_my_identity`). Reusar un config entre ambientes o
  proyectos.
- Citar o planear sobre los elementos de §4.3 como si estuvieran en `main`.
- Creer que `p_skip_notifications` apaga cascadas o reglas programadas (§13.17, §13.18), o cargar sin
  haber mirado `forms_list_cascade_rules` y `forms_list_schedule_rules`.
- Cargar por MCP en bucle sin freno ni `idempotency_key`, o recargar por MCP después de 24 h esperando
  que no duplique (§0.1, §8.5). Mezclar caminos de ingreso sobre el mismo form sin anotar cuál cargó qué.
- Registrar un adjunto subido por una vía que no pidió el SAS a la Function App (§11.2).
- Marcar un ticket `done` (el techo es `en_qa`).

### 15.3 Dónde se documenta

- Fuente única de esta doctrina: esta skill (plugin `dynamo-builder`). La copia vieja en
  `Contextos/apps/productos/forms-dynamo/skills/legacy-migration/` se eliminó el 2026-10-12. Lo
  específico de ESM vive en `Contextos/clientes/esm/legacy-migration-esm.md`.
- Reglas cross-cliente (R1-R8): `Contextos/clientes/legacy-migration.md`.
- Evidencia y bitácora por cliente: `Contextos/clientes/<cli>/legacy-migration-<cli>.md`.
- La corrida (bugs, decisiones de mapeo, números de paridad) se documenta **ahí**; nada nuevo en
  `docs/plans/` ni `docs/research/` del repo.
- Estructura de los forms destino: `xlsform-translator` (traducción) y `forms-builder` (construcción).
