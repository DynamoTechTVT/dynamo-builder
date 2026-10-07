---
name: forms-legacy-migration
description: Use when migrating a legacy project (KontrolID/Smap, XLSForm .xlsx files, or other systems) into DynamoForms via forms-dynamo's scripts/legacy-migration/ pipeline — extract legacy form definition and data, transform to the Dynamo schema, load into QA/sandbox via the M2M API, verify KID↔destination parity, promote a project QA→PROD (forms, shared_resources, responses, blobs), backfill attachments (photos, signatures, evidence), and wipe/roll back a failed run. Covers 20+ scripts, config contract (fieldMapping, repeaterGroups, dedupeLatestPerGroup, generateOrdinal, derivedFields, legacyStatus), three response matchers (business key, client_local_id, promote lineage), when `--via-promote` is mandatory, and gotchas from production (14.351 emails from a load without p_skip_notifications, 5.000-row silent truncation, stale state files, obsolete destinationFormId). Cross-client playbook for a zero-context agent.
---

# forms-legacy-migration — clonar un proyecto COMPLETO desde un sistema legado a DynamoForms

Playbook GENERAL, cross-cliente, para que un agente **sin ningún contexto previo**
del repo `forms-dynamo` migre un proyecto entero desde un sistema legado
(KontrolID/"KID" es el caso implementado; el pipeline está diseñado para el
próximo legado) hacia DynamoForms: estructura de los forms, datos históricos,
adjuntos binarios, roles y plantillas de tarea — y después promueva ese proyecto
a producción con paridad verificada.

Todo el código vive en **`scripts/legacy-migration/`** de `forms-dynamo`. Este
documento describe **cómo usar ese pipeline**, no lo reimplementa. La doctrina
específica del repo (y el detalle histórico de cada caso) vive en
`.claude/skills/legacy-migration/SKILL.md` del propio repo y en
`docs/plans/*.md`; los casos concretos de cliente viven en sus configs y planes,
**nunca acá**.

**Regla de oro si algo no calza:** cada script de este pipeline tiene un
comentario de cabecera largo que documenta **por qué** hace lo que hace, con el
bug real que lo motivó. Cuando una decisión no esté clara, **leé la cabecera del
script antes de inventar un flag o un atajo**. Los "atajos obvios" de este
dominio ya se probaron y casi todos producen el mismo modo de falla: un **no-op
silencioso que se ve como éxito**.

---

## 0. Inventario de scripts (`scripts/legacy-migration/`)

### 0.1 El pipeline base — cadena canónica

`run.mjs` es el orquestador: encadena las 6 etapas en orden y **para si alguna
falla**. Cada etapa corre también standalone (útil para reintentar una sola, o
para pausar en el paso manual).

```
node run.mjs --config configs/<cliente>-<legado>.<env>.json --stage all
node run.mjs --config configs/<cliente>-<legado>.<env>.json --stage extract,transform
```

Stages válidos de `run.mjs`: `fetch-schemas, clone-project, extract, transform,
wipe, load, all` (esas **6** son toda la cadena de `run.mjs`; `all` = las 6 en
ese orden).

⚠️ **`run.mjs --only` y `run.mjs --dry-run` están ROTOS — verificado en el
código, no teórico.** `run.mjs` reenvía los dos flags a **todas** las etapas,
pero cada etapa usa `node:util parseArgs` en modo **strict**, y no todas los
declaran:

| Etapa | acepta `--only` | acepta `--dry-run` |
|---|---|---|
| `fetch-schemas` (`fetch-source-schemas.mjs`) | ❌ (solo `--config`) | ❌ |
| `clone-project` | ❌ | ✅ |
| `extract` | ✅ | ❌ |
| `transform` | ✅ | ❌ |
| `wipe` | ✅ | ✅ |
| `load` | ✅ | ✅ |

Pasarle cualquiera de los dos a `run.mjs` termina en
`TypeError: Unknown option '--dry-run'` (o `'--only'`) en la **primera** etapa
que no lo declara, y el pipeline se detiene ahí. Usá `run.mjs` **pelado**
(`--config` + `--stage`), o corré las etapas standalone cuando necesites acotar
por slug o ensayar en seco — que es de todos modos lo recomendado la primera vez
(§4.3). Arreglarlo sería filtrar los flags por etapa en `runStage()`; hasta
entonces, no confíes en la propagación.

**Solo las filas 0, 0.75, 1, 2, 3 y 4 de esta tabla son etapas de `run.mjs`.**
Las demás (0.5, 0.8, 4b, 5, 6) son scripts sueltos que se corren a mano.

| # | Script | Qué hace | Escribe en el destino |
|---|---|---|---|
| 0 | `fetch-source-schemas.mjs` | Lee el `schema` jsonb REAL (con `component_id`) de cada form **origen ya existente en Dynamo** vía `bi_reader` directo a Postgres → `runs/<runKey>/schemas/<slug>.json`. | no (solo lectura) |
| 0.5 | `extract-schema.mjs` | Baja la **definición** del form del LEGADO (XForm/OpenRosa de KID) y la traduce a un BORRADOR de `forms.schema` + warnings → `schema-drafts/`. **Fuera de la cadena de `run.mjs` a propósito**: entre su output y el paso siguiente hay revisión humana. | no |
| 0.75 | `clone-project.mjs` | Crea cada form DESTINO con ese schema vía `forms_admin_create_form`. Escribe `destinationFormId` **de vuelta en el config**. | **sí** (forms) |
| 0.8 | `clone-project-roles.mjs` | Lo que `clone-project` NO copia: `roles`, `user_roles` y `task_templates` (incluido `assignee_role_id`). Idempotente y aditivo. | **sí** |
| 1 | `extract.mjs` | Pega al legado y guarda el crudo SIN transformar en `runs/<runKey>/bronze/<endpoint>.json`. Es el "Bronze" propio del legado. | no |
| 2 | `transform.mjs` | Aplica el `fieldMapping` y arma el payload `{clientLocalId, filledAtLocal, responseData}` → `runs/<runKey>/silver/<slug>.json` (+ `<slug>.warnings.json`). | no |
| 3 | `wipe.mjs` | Desactiva (soft-delete) respuestas previas **de origen migración** del form destino. | **sí** (baja lógica) |
| 4 | `load.mjs` | Sube cada registro vía `submit_offline_form_response_with_outcome` (M2M). Resumable e idempotente. | **sí** |
| 4b | `patch-fields.mjs` | Propaga campos que el `fieldMapping` ganó DESPUÉS de una carga ya hecha (load no los propaga: es idempotente). | **sí** |
| 5 | `deactivate-legacy-inactive.mjs` | Aplica las bajas que el legado ya tenía (`Estado=Inactivo` → `is_active=false`). Corre **después** de load. | **sí** (baja lógica) |
| 6 | `verify-parity.mjs` | Paridad legado-fresco ↔ destino: conteos + muestra campo a campo. | no |

### 0.2 Promoción de un proyecto entero QA/sandbox → PROD

| Script | Qué hace |
|---|---|
| `promote-esm-qa-to-prod.mjs` | **Plantilla de referencia, no genérico** (tiene ids hardcodeados del caso ESM). Borra el contenido viejo de PROD y recrea forms + shared_resources en **tiers de dependencia**, remapeando `dataSource.resourceId`. Resumable vía `state.json` (`formIdMap`, `resourceIdMap`). |
| `migrate-esm-responses-qa-to-prod.mjs` | Copia las `form_responses` **activas** del proyecto origen a los forms ya recreados en PROD. `response_data` viaja TAL CUAL (mismos `component_id`), con `client_local_id` en un **namespace propio del promote**. Deja `data-state/<sourceFormId>.json`. |
| `migrate-esm-blobs-qa-to-prod.mjs` | Limpia el cruce de ambientes que deja el paso anterior: `response_data` con URLs de blob de QA → descarga por SAS de QA, sube a PROD, parchea solo esos campos. |

### 0.3 Backfill de adjuntos (fotos, firmas, evidencia) desde el legado

| Script / módulo | Qué hace |
|---|---|
| `lib/backfill-attachment.mjs` | **El pipeline compartido de 5 pasos** + los matchers A y B + la guarda de idempotencia contra la DB + `selectAllPaged`. |
| `lib/backfill-promote-lineage.mjs` | **Matcher C** — linaje de promoción sandbox→PROD (`--via-promote`). |
| `backfill-photos.mjs` | Foto de un maestro de personas. Matcher A (clave de negocio); con `--via-promote` corre **también** el C y **cruza** los dos (aborta si discrepan). `--via-promote` es **opcional** acá. |
| `backfill-firma-profesores.mjs`, `backfill-evidencia-ingresos.mjs` | Firma / evidencia. `--via-promote` **opcional**: con él, matcher C; sin él, matcher B contra el bronze cacheado. |
| `backfill-firma-asistencia.mjs`, `backfill-foto-clase-asistencia.mjs`, `backfill-evidencia-egresos.mjs` | Idem, pero **exigen `--via-promote`** — abortan con `exit 1` y mensaje explícito si falta. |
| `check-field-coverage.mjs` | **Solo lectura**: mide cobertura legado ↔ destino para un campo (`gap` / `ya poblado` / `poblado pero SIN form_attachments` = roto). Es el diagnóstico previo a decidir si hay backfill que hacer. |

**Los 6 backfills comparten EXACTAMENTE el mismo set de flags** (verificado uno
por uno): `--config` · `--dry-run` · `--limit N` · `--include-inactive` ·
`--via-promote <config-sandbox.json>` · `--promote-run <dir>`. La única
diferencia entre ellos es si `--via-promote` es obligatorio (fila 3) u opcional
(filas 1 y 2). `--promote-run` pisa el directorio del promote del que sale el
linaje (default `DEFAULT_PROMOTE_RUN_DIR` de `lib/backfill-promote-lineage.mjs`)
— es la válvula del §5.3 para re-correr sin tocar el `data-state/` original.

### 0.4 Reparaciones puntuales

| Script | Cuándo |
|---|---|
| `patch-fields.mjs` | El `fieldMapping` ganó campos después de la carga. |
| `retouch-response-updated-at.mjs` | Un backfill tardío no fue visto por `analytics.normalize_form_responses()` (ventana "hot" de ~15 min). Re-aplica el MISMO valor por RPC: no cambia dato, solo dispara `updated_at`. 3 modos: `snapshot` → `patch` → `verify`. |
| `fix-registro-instrumento-dia-jornada.mjs` | **Ejemplo** de reparación de datos tras un cambio de schema (partir un campo combinado en dos). No es genérico; sirve como patrón: desactivar + reenviar con el mismo `client_local_id` y `p_reactivate_if_inactive:true` es la ÚNICA vía de reescribir `response_data` entero. |
| `verify-prod-promote-parity.mjs` | Verificar paridad legado ↔ PROD cuando PROD se pobló **por promoción** (ver §6.2). |
| `wipe.mjs` + `load.mjs --reset-state` | Rollback / re-carga (§8). |

### 0.5 Módulos de `lib/` (lógica pura, testeada sin red ni disco)

`field-mapping.mjs` (contrato de mapeo) · `dedupe-latest-per-group.mjs` ·
`generate-ordinal.mjs` · `derived-fields.mjs` · `repeater-fixed-columns.mjs` ·
`repeater-system-max.mjs` · `xform-parser.mjs` · `uuid5.mjs` ·
`run-paths.mjs` · `endpoint-filename.mjs` · `legacy-http-client.mjs` ·
`forms-gateway-client.mjs` · `secrets.mjs`. Los tests viven en
`lib/__tests__/` — **si tocás uno de estos módulos, hay test que actualizar**.

---

## 1. Filosofía — el legado se TRADUCE, no se copia

**Migrar no es replicar el sistema viejo dentro de Dynamo.** Es entender la
estructura lógica del negocio que ese sistema modelaba —muchas veces *a pesar de*
sus propias limitaciones— y volver a expresarla bien acá. El legado es la
**fuente de los datos** y la **evidencia escrita de las reglas de negocio**; no
es la referencia de diseño, y sus deformaciones de captura no se heredan.

Esto se decide **antes** de escribir una línea de `fieldMapping`:

| Se HEREDA (estructura lógica) | NO se hereda (deformación del legado) |
|---|---|
| Qué entidades existen y cómo se relacionan | Cómo el legado codificó los valores (`16_17` por un horario) |
| Las reglas de negocio reales (alta/baja/reactivación, multiplicidad) | Los nombres internos de sus catálogos |
| Los campos que el negocio efectivamente usa | Los campos que existen solo por un workaround del builder viejo |
| La multiplicidad real (la misma persona cursa dos veces lo mismo) | Cómo el legado la emuló (opciones `Guitarra 2`, `Guitarra 3`) |

**El dominio canónico es el de Dynamo.** Cuando el valor del legado y el nuestro
difieren, el nuestro manda y `mapValues` traduce **hacia acá**, nunca al revés:
el histórico es finito y se traduce una vez; el vocabulario sucio se paga en cada
dashboard, cada filtro y cada carga futura.

Catálogo de "no heredar" (todos medidos en migraciones reales):

- **Códigos internos como valor de negocio** → traducir a valor legible.
- **Nombre interno ≠ nombre del negocio** → manda el término del negocio.
- **El mismo valor en varias formas** (`TecnicaVocal` y `Tecnica_Vocal`
  conviviendo) → colapsar a UNO y cerrar el catálogo destino.
- **Multiplicidad emulada con opciones** → se modela con FILAS + PK compuesta
  (ver `generateOrdinal`, §3.6), nunca inflando el catálogo.
- **Basura de captura que el constraint del legado dejaba pasar** (caso real:
  823 de 1.065 importes eran `"000000"` con un `constraint regex(., '[0-9]{5,6}')`
  que validaba el FORMATO y no el contenido) → `zeroAsEmpty`, y **reportar el
  conteo**. Un cero migrado en silencio es un dato FALSO, peor que uno ausente.

**Lo que sí hay que copiar y a menudo se pierde:** las ayudas de negocio que el
legado resolvía (prefill al actualizar, cálculos automáticos). Leer los
`calculate`/`relevant` del XForm como lo que son: **la especificación funcional
escrita del cliente**, muchas veces la única que existe.

**`mapValues` vacío en un form con selects es SOSPECHOSO, no correcto.** La
contraprueba catálogo-diseñado vs catálogo-usado que ya computa
`extract-schema.mjs` es el detector: si arroja divergencias y `mapValues` sigue
vacío, la carga mete dos vocabularios en la misma columna.

### 1.1 Discovery — lo que hay que resolver antes de tocar nada

1. **¿Qué credencial de lectura hay contra el legado?** Auth, **paginación real
   (verificar en vivo, no asumir)**, rate limits, y si expone la *definición* de
   sus forms además de los datos.
2. **¿Qué endpoint/tabla del legado corresponde a qué form de Dynamo?** Si el
   legado no es autoexplicativo, esto se resuelve con quien conoce el negocio.
3. **¿El proyecto destino ya existe, o hay que crearlo?** Crear proyecto +
   invitar la identidad M2M como `project_admin` es un **paso humano** (§2.1).
4. **¿Qué forms del destino ya existen y cuáles hay que clonar?** Si ya existen,
   `clone-project.mjs` no corre: se setea `destinationFormId` a mano en el config.
5. **¿Cuál es la clave primaria del legado por form** (`primaryKeyField`,
   típicamente `prikey`) **y cuál es el timestamp del evento**
   (`eventTimestampField`)?
6. **¿El legado modela ediciones como filas nuevas?** (patrón captura/actualización
   `c*`/`a*`) → `dedupeLatestPerGroup`.
7. **¿Hay grupos repetidores?** ¿El legado los expone como sub-endpoint
   normalizado o como columnas fijas paralelas? (§3.5)
8. **¿Hay una columna de baja en el origen?** → `legacyStatus`.
9. **¿Hay adjuntos binarios?** (fotos, firmas, evidencia) → workstream aparte (§7).
10. **¿El destino tiene campos calculados por el navegador** (`calculation`, un
    `pk_field_id` que es `info_text` con `dynamicContent`)? → `derivedFields`,
    **crítico**: si no, la PK de TODOS los registros entra NULL en silencio (§9).

### 1.2 Autorización — lo que un agente NO decide solo

- **Toda escritura contra PROD requiere autorización explícita de Daniel**, ítem
  por ítem. Un plan aprobado para QA no autoriza PROD.
- **Nada de `psql`/INSERT directo.** Todo el pipeline escribe por la API real
  (`/api/rpc/{name}` y `/api/data` de `func-forms-dynamo-<env>`), autenticado
  M2M. Si una operación no tiene camino de API, la excepción se documenta en el
  plan — **nunca hay fallback silencioso a SQL**.
- **La escalera de escritura no es negociable**: `--dry-run` completo → **1 fila
  real, verificada a mano** → un lote chico (`--limit 20`) verificado → corrida
  completa. Es el protocolo con el que se validaron todos los backfills reales.
- Cualquier borrado (`forms_admin_delete_form`, `delete_shared_resource`) sobre
  un proyecto con datos de cliente es **irreversible** y necesita autorización
  nombrada, con la lista de ids congelada en el script (no releída en vivo, para
  que un drift posterior no amplíe el alcance en silencio).

---

## 2. Los tres caminos de poblado — no son intercambiables

Esta es **la distinción que más errores causa**, porque los tres terminan con
filas en `form_responses` pero generan `client_local_id` en namespaces distintos,
y por lo tanto **necesitan matchers distintos** para cualquier operación posterior
(backfill, verificación, reparación).

| Camino | Cómo se pobló | `client_local_id` | Matcher para operar después |
|---|---|---|---|
| **A. Carga directa desde el legado** (`extract`→`transform`→`load`) | El pipeline base | `uuidv5(legacyKey, ns(seed, slug))` — ver §3.7 | **B** (recalcular la fórmula) o **A** (clave de negocio) |
| **B. Promoción entre proyectos Dynamo** (`promote` + `migrate-responses`) | Copia proyecto→proyecto | `uuidv5("<prodFormId>:<sourceResponseId>", NS_promote)` — **sin ninguna relación con la clave del legado** | **C** (linaje de promoción, `--via-promote`) |
| **C. Captura nativa** (usuarios reales usando la app) | La SPA / MCP | **NULL** | ninguno — estas filas **no se tocan nunca** |

**Consecuencia operativa, medida:** correr el matcher B contra un proyecto
poblado por promoción **matchea 0 filas y no da error** — reporta "0 sin match"
sobre la nada. Por eso los scripts nuevos **exigen `--via-promote`** y abortan si
falta.

### 2.1 El paso manual (por diseño, no automatizar)

`clone-project.mjs` **no** crea el proyecto destino ni invita a la identidad M2M.
Esas RPCs (`admin_create_project`, `admin_invite_project_member`) viven en otro
gateway (`pg-gateway-dynamo`, dominio de auth-dynamo) donde la identidad M2M de
forms no tiene audience/appRole verificada, y es un paso **raro**: una vez por
cliente nuevo, no una vez por registro.

Si `destination.projectId` está vacío, el script **imprime las dos líneas exactas
que un global-admin humano debe correr y sale con código 2**. El
`is_admin=true` del invite **no es opcional**: `forms_admin_gate` exige que la
identidad M2M sea project-admin del proyecto destino, y ese mismo gate es el que
habilita `p_skip_notifications` (§9.1).

---

## 3. El config — un JSON por (cliente × ambiente × proyecto)

`configs/<cliente>-<legado>.<env>.json`. **Nunca se comparte entre ambientes ni
entre proyectos** (§9.4).

### 3.1 Bloques de nivel raíz

```jsonc
{
  "client": "acme",                    // slug del cliente — parte del runKey y del namespace de uuid5
  "legacySystem": "kid",
  "projectName": "Acme S.A.",          // usado solo en el mensaje del paso manual
  "projectDescription": "...",
  "clientLocalIdSeed": "acme-r2",      // OPCIONAL — pisa `client` SOLO para derivar client_local_id (§3.7)

  "sourceSchemaRead": {                // bi_reader read-only contra el Postgres ORIGEN (fetch-source-schemas)
    "host": "pg-dynamo-<env>.postgres.database.azure.com", "port": 5432, "database": "postgres",
    "user": "bi_reader",
    "passwordSecret": { "vault": "kv-...", "name": "...", "azureConfigDir": "~/.azure-sponsor" }
  },

  "source": {                          // el LEGADO
    "baseUrl": "https://api.<legado>/api/v1/data",
    "auth": { "type": "basic", "usernameSecret": {...}, "passwordSecret": {...} },
    "pagination": { "type": "limit-only", "limitParam": "limit", "limitValue": 100000 },
    "formXmlBaseUrl": "..."            // opcional — override del host OpenRosa (default: origin de baseUrl)
  },

  "destination": {                     // el proyecto DynamoForms destino
    "environment": "qa",               // OBLIGATORIO — namespacea runs/
    "functionAppBaseUrl": "https://func-forms-dynamo-qa.azurewebsites.net",
    "projectId": "<uuid>",             // OBLIGATORIO — namespacea runs/; lo llena clone-project si falta
    "m2mServiceAccountEmail": "svc-...@dynamotech.co",
    "auth": { "type": "client_credentials", "tenantId": "...", "clientId": "...",
              "scope": "api://<forms-app-clientId>/.default",
              "clientSecret": { "vault": "kv-dynamo-forms", "name": "forms-m2m-client-secret-<env>", "azureConfigDir": "~/.azure-sponsor" } }
  },

  "destinationRead": { /* bi_reader read-only contra el Postgres DESTINO — verify-parity */ },

  "forms": [ /* §3.2 */ ]
}
```

**Ningún secreto en texto plano, nunca.** El config solo referencia
`{vault, name, azureConfigDir}`; `lib/secrets.mjs` lo lee con
`az keyvault secret show` en el momento y **no lo cachea a disco ni lo loguea**.

### 3.2 `forms[]` — un objeto por form

```jsonc
{
  "slug": "estudiantes",               // clave local — nombra bronze/silver/state
  "sourceFormId": "s1976_41516",       // id del form en el legado (key de formXML)
  "endpoints": [ { "path": "s1976_41516", "label": "app" } ],
  "primaryKeyField": "prikey",         // default 'prikey'
  "eventTimestampField": "Hora de Subida",  // default 'Hora de Subida' → filled_at_local
  "destinationFormId": "<uuid>",       // lo escribe clone-project.mjs, o se setea a mano
  "fieldMapping": { "comp-XXX": { ... } },  // §3.3
  "paused": false, "pausedReason": "...",   // omite el form en extract / transform / wipe / load / patch-fields / verify-parity
                                             // ⚠️ clone-project.mjs y deactivate-legacy-inactive.mjs NO lo chequean
  "cloneStatus": "active",             // status con el que clone-project crea el form
  "wipeAlsoBulkUpload": true,          // §8.1
  "legacyStatus": { "sourceField": "Estado", "inactiveValues": ["Inactivo"] },  // §3.8
  "dedupeLatestPerGroup": { ... },     // §3.4
  "repeaterGroups": [ ... ],           // §3.5
  "generateOrdinal": { ... },          // §3.6
  "derivedFields": { ... }             // §3.6
}
```

Un form **sin `fieldMapping`** se omite en transform con warning (es la forma
legítima de declarar "este form todavía no está mapeado"). Un form **sin
`destinationFormId`** se omite en wipe/load/verify.

### 3.3 Contrato de `fieldMapping` (`lib/field-mapping.mjs`)

Por `component_id` destino, una de estas formas:

| Mapping | Efecto |
|---|---|
| `{ "kidField": "col" }` | copia directa (string, trimmeado) |
| `{ "kidField": "col", "mapValues": {...} }` | traduce el valor crudo. Un valor sin traducción **deja warning y manda el crudo** (mejor visible que perdido) |
| `{ "default": "Activo" }` | valor fijo — no viene del legado |
| `{ "kidField": "col", "skipIfEmpty": true }` | vacío ⇒ el campo **no se incluye** en el payload (en vez de `""`) |
| `{ "kidField": "col", "zeroAsEmpty": true }` | `"0"`, `"000000"`, `"0.00"` se tratan como AUSENTES (`"1000"` y `"0.50"` no se tocan) |
| `{ "kidField": "col", "splitToArray": { "separator": " ", "mapValues": {...} } }` | multi-valor del legado ⇒ **ARRAY**. Obligatorio si el destino es multi-select (§9.9) |
| `{ "transformType": "checkboxGroupToSingleSelect", "checkboxFields": { "<col>": "<value>" } }` | el legado modela un select único como N columnas `"0"/"1"`: devuelve el value de la PRIMERA en `"1"` |
| `{ "transformType": "numericDivide", "kidField": "col", "divisor": 365.25, "decimalPlaces": 0 }` | cálculo que el destino tiene como `calculation` y **`submit_offline_form_response` NO recalcula** |
| `{ ..., "ignoreFieldPrefix": true }` | escape hatch: este campo NO lleva el `valuePrefix` de `dedupeLatestPerGroup` |

`transform.mjs` **valida** cada valor de un `select` con `options` estáticas
contra el schema destino cacheado y **reporta (no aborta)** los que no matchean →
`silver/<slug>.warnings.json`. **Ese archivo se revisa ANTES de cargar**, no
después de 10k filas.

### 3.4 `dedupeLatestPerGroup` — legados que modelan la edición como fila nueva

Patrón genérico de KID: en vez de un `UPDATE`, cada edición inserta una **fila
nueva completa**, con columnas `*Anterior`/`c*` (captura original) y `a*` (valor
vigente). Un form destino de "estado vigente" (no de historial) necesita colapsar
el log a **una fila por grupo de negocio** antes de cargar.

```jsonc
"dedupeLatestPerGroup": {
  "groupByFields": ["IDEstudiante", "aInstrumento"],  // columnas RAW del legado
  "orderByField": "prikey",                           // se queda con el MAYOR valor numérico
  "updateFlagField": "actualizar",                    // documental, no participa del algoritmo
  "valuePrefix": "a"                                  // el fieldMapping lee `a<campo>` en vez de `<campo>`
}
```

Sin este bloque, el comportamiento de `transform.mjs` es idéntico al histórico
(es opt-in por form).

### 3.5 `repeaterGroups[]` — dos modos

DynamoForms guarda un grupo repetidor como **arrays paralelos por campo**
(`response_data[componentId][i]` = valor de la instancia `i`), **no** como array
de objetos.

**Modo `"endpoint"` (default)** — el legado expone el grupo como tabla
normalizada aparte (1 fila por instancia, PK propia + FK al padre). El pipeline
hace el join+pivot inverso:

```jsonc
{
  "groupId": "group-1778645707094", "label": "Actividades",
  "endpoint": { "path": "s2158_52137?form=Inicio_Actividades&merge_select_multiple=yes" },
  "parentKeyField": "parkey",   // obligatorio — apunta al primaryKeyField del padre
  "childKeyField": "prikey",    // default 'prikey' — SOLO para ordenar las instancias
  "fieldMapping": { "comp-abc": { "kidField": "motivo" } }
}
```

**Modo `"explode-fixed-columns"`** — el legado NO tiene sub-endpoint y modela el
repetidor como N columnas fijas paralelas del mismo registro:

```jsonc
{
  "groupId": "group-...", "sourceMode": "explode-fixed-columns",
  "sourcePattern": "IDEstudiante{n}",   // decide PRESENCIA de la instancia n
  "maxInstances": 8,
  "fieldMapping": { "comp-xyz": { "kidFieldPattern": "NombreEstudiante{n}" } }
}
```

Reglas comunes a los dos modos:

- Un valor omitido va como **`null` en esa posición** — **nunca se saltea un
  índice**: desalinear dos arrays del mismo grupo rompe la reconstrucción de
  instancias aguas abajo (Silver/Fabric).
- **Tope duro `REPEATER_SYSTEM_MAX = 20`**. Un padre con más instancias se trunca
  con warning fuerte — revisar a mano, no asumir que el corte es inocuo (caso
  real: un outlier de 175 instancias para un solo padre, casi seguro dato sucio).
- Un `checkbox`/multi-valor DENTRO de un repeater (array de arrays) **no está
  automatizado** — si el legado trae multi-valor real por instancia, hay que
  resolverlo explícitamente antes de cargar.
- Verificar **en vivo** si el sub-endpoint existe antes de elegir modo: en un
  caso real, 4 variantes de `?form=` devolvieron exactamente las mismas filas del
  endpoint principal — eso es "no hay sub-endpoint", no "probé mal".

### 3.6 `generateOrdinal` y `derivedFields` — lo que el navegador calcula y la carga offline no

**`generateOrdinal`** resuelve la multiplicidad que el legado emulaba con sufijos
de catálogo (`Guitarra2` = la segunda vez, no otro instrumento). Numera 1..N las
filas que comparten la misma clave de negocio para que una PK que de otro modo
colisiona identifique una sola fila.

```jsonc
"generateOrdinal": {
  "groupByFields": ["IDEstudiante", "Instrumento"],
  "ignoreFieldPrefixFor": ["IDEstudiante"],   // las que no tienen variante a*
  "orderByField": "prikey",
  "targetComponent": "comp-...",
  "mapValues": { "Guitarra2": "Guitarra", ... }  // OBLIGATORIO si el catálogo trae sufijos:
                                                 // agrupa por el instrumento YA colapsado
}
```

Se calcula sobre los registros **ya deduplicados** y sobre **todos a la vez** (el
ordinal de una fila depende de cuántas hermanas tenga). Si el config apunta a un
componente que el `fieldMapping` también escribe, **gana el ordinal**.

**`derivedFields`** arma los campos que en el form calcula el NAVEGADOR y que en
una carga offline no calcula nadie — típicamente el `pk_field_id` cuando es un
`info_text` con `dynamicContent`:

```jsonc
"derivedFields": {
  "comp-consolidado": { "template": "{comp-instrumento}" },
  "comp-pk":          { "template": "{comp-cedula} - {comp-consolidado} - {comp-nro}" }
}
```

Es un dict **ORDENADO**: cada plantilla se resuelve contra el `responseData` ya
armado (fieldMapping → ordinal → repetidores) y contra los derivados anteriores.
**La plantilla debe replicar EXACTAMENTE el `dynamicContent` del form,
separadores incluidos** — si difieren, los registros migrados y los cargados por
la UI tendrán claves distintas para la misma entidad y el prefill no encontrará
los históricos, que es justo lo que la PK existe para evitar. Ver §9.5 para por
qué omitirlo es catastrófico y silencioso.

### 3.7 `client_local_id` — la garantía de idempotencia

```
clientLocalId(seed, formSlug, `${endpoint.path}:${legacyKey}`)
   seed = config.clientLocalIdSeed ?? config.client
   ns   = uuidv5(`${seed}:${formSlug}`, LEGACY_MIGRATION_ROOT_NAMESPACE)
```

`submit_offline_form_response` es idempotente por `(client_local_id, user_id,
form_id)` — un reintento del MISMO registro **nunca duplica fila**. Por eso una
corrida de 10k que se corta a la mitad se reanuda sin trackear nada a mano.

Tres detalles que hacen que una versión "obvia" de esta fórmula matchee **cero**
filas en silencio, y que hay que respetar en cualquier script que la recalcule:

1. la semilla **no siempre es `config.client`** — `clientLocalIdSeed` la pisa;
2. la clave legada **no es el `prikey` pelado**, es `endpoint.path:prikey`;
3. `endpoint.path` sale de `form.endpoints[]`, **no de `sourceFormId`** (suelen
   coincidir, pero son campos distintos).

**`clientLocalIdSeed` es un ESCAPE, no la solución.** Existe porque
`idx_form_responses_client_local_id` es UNIQUE GLOBAL pero el lookup de
idempotencia filtra además por `user_id`: si un form ya fue cargado por **otra**
identidad M2M, la RPC no reconoce esas filas como propias, intenta insertar y
choca con `23505`. Cambiar el seed desbloquea la carga **dejando las viejas como
filas huérfanas**. Documentar siempre por qué se cambió.

### 3.8 `legacyStatus` — las bajas que el legado ya tenía

```jsonc
"legacyStatus": { "sourceField": "Estado", "inactiveValues": ["Inactivo"] }
```

En DynamoForms el estado canónico **no es un campo del schema**: es
`form_responses.is_active`. El legado lo guarda como una columna más. La carga
histórica entra **siempre activa** (`submit_offline_form_response` no recibe
`is_active`), así que sin `deactivate-legacy-inactive.mjs` los registros que el
cliente ya había dado de baja **reaparecen vivos** en todos los desplegables y en
los maestros (que se pueblan con `WHERE is_active = true`).

`sourceField` se lee del **BRONCE**, no del silver: la columna de estado suele
ser un gap conocido del `fieldMapping` (no se mapea a ningún componente), así que
en el silver no existe. Ojo con columnas parecidas: en un caso real convivían
`EstadoCurso` (vigente) y `EstadoCursoAnterior` (previo), con conteos distintos.

---

## 4. Orden real de ejecución — playbook end-to-end

**Fase QA/sandbox primero. Siempre. Sin excepción.** PROD se toca recién con
paridad verificada en QA y autorización explícita.

### 4.1 Preparación

1. **Credencial del legado** en Key Vault + verificar **en vivo** su paginación
   real y qué devuelve cada endpoint (conteos).
2. **Identidad M2M del ambiente destino**: `app-dynamo-forms-m2m-<env>`
   (`client_credentials`, appRole `Forms.Data.Write`), secret en `kv-dynamo-forms`
   como `forms-m2m-client-secret-<env>`. **Si el ambiente ya tiene M2M de forms,
   se reusa** — una por ambiente, no una por migración.
3. **Proyecto destino + invite de la M2M como `project_admin`** → paso humano
   (§2.1).
4. **Config nuevo** en `configs/`, copiando uno existente como plantilla.

### 4.2 Estructura de los forms

```
node extract-schema.mjs --config configs/<c>.<env>.json [--only <slug>] [--lang <idioma>]
```

Baja el XForm del legado y produce `schema-drafts/<slug>.json` +
`<slug>.warnings.json`. **Es un PUNTO DE PARTIDA, no el schema destino**: una
traducción 1:1 arrastra las deformaciones de §1. Limitaciones deliberadas del
alcance v1, todas a warnings: `relevant`, `calculate` y `constraint` **no** se
traducen; un select alimentado por form enlazado sale **sin options** y marcado
`linkedSource` (en Dynamo corresponde un `dataSource` de shared_resource);
`dateTime` baja a `date`; `required` condicional baja a `false`; los repeats se
marcan pero sus límites se fijan a mano.

Si el form destino **ya existe** en Dynamo (caso frecuente: el cliente ya lo tiene
armado), se salta esto y se corre `fetch-source-schemas.mjs` para cachear su
schema real — que es lo que `transform.mjs` usa para validar los selects.

**Lo que cada aviso pide resolver** (`relevant`, `calculate`/`pulldata`, `constraint`,
selects `linkedSource`, `choice_filter`) tiene su traducción en `forms-builder` §7 —
en particular §7.3 para `pulldata`/`search()` → shared_resource. Ojo con un comentario
viejo del parser (`lib/xform-parser.mjs`): dice que `conditionalDisplay` "solo soporta
equals/not-equals contra UN campo". **Ya no es así:** hoy acepta varias condiciones con
AND/OR y 10 operadores (`forms-builder` §3.9), así que buena parte de los `relevant`
simples se pueden traducir; el parser simplemente todavía no lo hace.

**Si el cliente entrega XLSForms (`.xlsx`) en vez de acceso a KID** — hoy no hay
entrada XLSX en el pipeline: `extract-schema.mjs` solo baja el XForm XML por la API de
KID. Dos salidas, en este orden:

1. Si los forms viven en KID, usá la API (es la misma definición, ya compilada).
2. Si solo existe el `.xlsx`: compilarlo a XForm XML con `xls2xform` (paquete `pyxform`)
   y pasarle ese XML a `parseXForm`/`buildSchemaDraft` de `lib/xform-parser.mjs`.
   **No verificado todavía** — las columnas propias de Smap (`role::`, `pdfmap…`,
   `key_policy`) pueden hacer fallar o advertir a `pyxform`; probalo con 2–3 XLS antes
   de prometer un lote.
3. Para un form suelto, a mano siguiendo `forms-builder` §7 (es lo que se hizo el
   2026-10-07 con un XLSForm de inspección de vehículos: ~60 componentes, un lookup
   `pulldata` resuelto contra un maestro de empleados existente).

**Con muchos forms (decenas o cientos):** antes de convertir, sacá un inventario de
todos los XLS — tipos usados, cantidad de `relevant`/`calculate`/`pulldata`/repeats y,
sobre todo, **el grafo de fuentes externas** (`pulldata`/`search`/`choice_filter`). Ese
grafo decide el orden: maestros primero (con su kit R10), consumidores después. Los
forms sin referencias externas ni lógica salen casi solos; el resto pide revisión de
avisos. Fijá una vez por cliente la política de limpieza del XLS (obligatorios,
solo-lectura, typos) y la tabla fuente externa → shared_resource.

Con el borrador revisado, el form destino se construye con la skill
**`forms-builder`** (tools MCP `forms_*`), no con este pipeline. `clone-project.mjs`
solo sirve para **replicar un form que ya existe en Dynamo** con el mismo schema
y los mismos `component_id`.

### 4.3 Datos históricos — la cadena

```
node run.mjs --config configs/<c>.<env>.json --stage all          # los 6 stages, SIN --only ni --dry-run (§0.1)
# o, controlando cada paso (recomendado la primera vez, y la ÚNICA vía si
# necesitás --only o --dry-run):
node fetch-source-schemas.mjs --config ...       # cachea el schema real del destino (NO acepta --only)
node clone-project.mjs      --config ... [--target-project-id <uuid>] [--dry-run]
node extract.mjs            --config ... [--only slug1,slug2]
node transform.mjs          --config ... [--only ...]
#   → REVISAR silver/<slug>.warnings.json ANTES de seguir
node wipe.mjs               --config ... [--only ...] [--dry-run] [--reason "..."]  # ⚠️ destructivo, ver §8.1
node load.mjs               --config ... [--only ...] [--dry-run] [--reset-state]
node deactivate-legacy-inactive.mjs --config ... [--only ...] [--dry-run] [--chunk-size 500]
node verify-parity.mjs      --config ... [--only ...] [--sample 25]
```

**El orden `wipe → load → deactivate` importa.** `deactivate` se apoya en el
`state/<slug>.json` que escribe `load.mjs` (`endpoint:legacyKey → responseId`):
es el único puente entre la clave del legado y el id real de la respuesta, así
que **no puede correr antes de load**.

Qué mira cada gate antes de pasar al siguiente:

| Después de | Verificar |
|---|---|
| `extract` | conteos por endpoint coinciden con lo que el cliente/el legado dice tener |
| `transform` | `*.warnings.json`: valores sin traducción, selects fuera de catálogo, truncados de repeater, ordinales |
| `wipe` | que el conteo sea **el esperado** — un número inesperadamente alto significa que el filtro de origen no está haciendo lo que creés |
| `load` | `N ok, M skip, 0 fail`. Un `fail` se lee del state, no se ignora |
| `deactivate` | el conteo de bajas coincide con el del legado |
| `verify-parity` | conteos **y** muestra de valores (§6) |

### 4.4 Roles y plantillas de tarea

```
node clone-project-roles.mjs --config configs/<c>.<env>.json --plan configs/<c>-roles.<env>.json [--dry-run]
```

El `--plan` es un JSON aparte con `roles[]`, `userRoles[]` (`email` + `roles[]`) y
`taskTemplates[]` (por **título** de form origen/destino, porque el clon no
preserva uuids). Es **idempotente y aditivo**: busca por clave natural (rol por
`name`, asignación por `(user_id, role_id)`, plantilla por `title`) y solo crea lo
que falta; **nada se borra**.

Por qué importa: un proyecto clonado sin `roles`/`user_roles` **no puede producir
ni reclamar tareas de pool** — la RLS de `tasks` exige que el reclamante tenga
fila en `user_roles` para el `assigned_role_id` de la tarea, y ese campo solo se
puebla si la plantilla trae `assignee_role_id` o un componente `role`.

Para ajustes puntuales (sin plan) hoy también hay tools MCP: `forms_create_project_role`,
`forms_set_user_role`, `forms_set_form_role` (rol exigido por un form) y
`forms_create_task_template` — ver `forms-builder` §4.2 y §4.9. El script sigue siendo
el camino para un proyecto entero porque es declarativo e idempotente.

Gotcha: el trigger `insert_user_roles_for_proyect_admin` asigna **automáticamente**
todo rol nuevo a TODOS los project-admins del proyecto. El plan explícito de
`userRoles` sigue siendo útil (deja el estado declarado e idempotente), pero no te
sorprendas si ya están asignados.

---

## 5. Promoción a PROD

Hay **dos formas** de tener el proyecto en producción, y la elección condiciona
todo lo que venga después (§2):

### 5.1 Ruta 1 — re-correr el pipeline contra PROD (preferida cuando se puede)

Config nuevo `<cliente>-<legado>.prod.json` (mismo `client`, `environment:
"prod"`, `projectId` de PROD, M2M de PROD) y la misma cadena de §4.3. `runs/` se
namespacea solo, así que el state de QA **no** contamina PROD.

Ventaja enorme: el destino queda poblado por el **camino A**, o sea que
`verify-parity.mjs` y los backfills funcionan con el matcher simple.

⚠️ **`wipe.mjs` contra PROD es el momento de máximo riesgo.** Ver §8.1.

### 5.2 Ruta 2 — promover un proyecto entero QA/sandbox → PROD

Se usa cuando el **diseño** vivo (forms, shared_resources, modos) está en el
proyecto de QA y PROD tiene una versión vieja que hay que reemplazar.
`promote-esm-qa-to-prod.mjs` es la **plantilla de referencia**: tiene ids
hardcodeados de un caso concreto, así que para un cliente nuevo se copia y se
reescriben las constantes — pero **la estructura se respeta tal cual**, porque
cada pieza resuelve un problema real:

```
node promote-<cliente>-qa-to-prod.mjs delete --dry-run
node promote-<cliente>-qa-to-prod.mjs delete --confirm      # requiere autorización nombrada
node promote-<cliente>-qa-to-prod.mjs create --dry-run
node promote-<cliente>-qa-to-prod.mjs create --confirm      # resumable
```

Lo que hay que preservar al adaptarlo:

1. **Los ids a borrar van CONGELADOS en el script**, leídos en vivo una vez y
   revisados con quien autoriza. No se releen en la corrida: un drift posterior
   en PROD cambiaría el alcance del borrado en silencio.
2. **Shared resources primero, forms después** (al borrar): el recurso depende de
   un form; borrar el form antes deja metadata huérfana o rompe el RPC de delete.
3. **Tiers de dependencia al crear.** Los forms se crean por capas: maestros sin
   dependencias → sus shared_resources → los forms que los consumen → sus
   recursos → etc. Un form que se auto-referencia (consume el recurso que él
   mismo alimenta) necesita un **paso de patch posterior** (`patchSelfRef`).
4. **Remapeo de `resourceId` por reemplazo de texto plano** sobre el JSON del
   schema (`JSON.stringify` + `split/join` del uuid viejo por el nuevo). Es más
   simple y más robusto que caminar el árbol de componentes, y es seguro porque un
   uuid v4 no colisiona por accidente con otra substring.
5. **Lo que el script NO puede remapear: `form_mode_config.targetFormId`,
   `pk_field_id` y `has_analytics`.** Esos tres son UPDATE directo a la tabla (RLS),
   no RPCs del allowlist M2M — **esa pasada la hace el agente por MCP**
   (`forms_set_form_mode`, `forms_set_form_pk`, `forms_set_form_analytics`) DESPUÉS
   de que los forms ya existen en PROD. Si te olvidás, los forms de
   activación/desactivación apuntan a forms del proyecto viejo.
6. **State resumable** (`formIdMap`, `resourceIdMap`, `selfRefPatched`) escrito
   después de **cada** objeto creado.

Después van los datos:

```
node migrate-<cliente>-responses-qa-to-prod.mjs --dry-run | --confirm
node migrate-<cliente>-blobs-qa-to-prod.mjs     --dry-run | --confirm
```

- **`response_data` viaja TAL CUAL** — origen y destino hablan el mismo idioma de
  componentes (mismos `component_id`), así que no hay transformación; por eso NO
  se reusa `load.mjs`.
- **Solo respuestas activas.** Las inactivas del origen son generaciones viejas
  de recargas y bajas legítimas — promoverlas multiplica el volumen de PROD con
  basura histórica (medido en un caso real: 24.415 filas inactivas contra 5.621
  activas; quitar el filtro habría **insertado 20.602 filas de basura sin error**,
  porque los forms sin `pk_field_id` no tienen nada que las frene).
- **`p_skip_notifications: true` SIEMPRE** (§9.1), y verificar que el proyecto
  destino no tenga `task_templates` activas (`forms_list_task_templates` →
  `count:0`) para que el trigger de tareas tampoco genere tareas fantasma.
- **`migrate-blobs` es obligatorio si el origen tenía adjuntos**: `response_data`
  copiado arrastra URLs `stdynamoforms<qa>.blob.core.windows.net` a producción.
  El script las detecta **por shape del valor** (`{files:[url]}` para
  `image_single`, string plano para `signature`), baja el binario de QA con una
  SAS de lectura (`POST /api/storage/download-url`), lo sube a PROD
  (`POST /api/storage/upload-url` → `PUT`) y parchea **solo** esos campos con
  `patch_offline_response_data`.

### 5.3 Defectos conocidos de los scripts de promoción (arreglar antes de reusar)

Medidos, documentados en `docs/plans/migracion-completa-sandbox-a-prod-esm.md`:

- **`select` sin paginar trunca en 5.000 filas sin error ni warning.** Cualquier
  corrida futura debe usar `selectAllPaged` de `lib/backfill-attachment.mjs`.
- **El filtro de activas está hardcodeado**, no es un flag. Correcto por default;
  si alguna vez hay que promover filas puntuales, la vía segura es un
  `--only-ids <archivo.json>` explícito con falla ruidosa si un id no existe —
  **nunca** quitar el filtro.
- **No sobrescribe, y no puede.** `submit_offline_form_response` sobre una fila
  **activa** devuelve el id **sin tocar nada** (`noop`); `p_reactivate_if_inactive`
  solo actúa sobre filas **inactivas**, y en ese camino **reemplaza `response_data`
  entero** (no mergea). Sobrescribir de verdad exigiría una migración de DB nueva.
- **El `data-state/` del promote NUNCA se borra**: es el único puente
  `sourceResponseId → prodResponseId` del que depende el matcher C (§7.3). Si hay
  que re-correr, se copia a un `--promote-run` aparte.

---

## 6. Verificación de paridad

**Una carga no está terminada hasta que la paridad está verificada contra el
legado EN VIVO.** No contra el bronze cacheado (eso verifica el pipeline contra sí
mismo), no contra el log de la corrida.

### 6.1 Destino poblado por carga directa → `verify-parity.mjs`

```
node verify-parity.mjs --config configs/<c>.<env>.json [--only <slugs>] [--sample 25]
```

Compara, por form: (1) **conteos** — extracción FRESCA del legado (re-pega a la
API ahora mismo) vs `form_responses` activas en destino, leídas read-only por
`bi_reader`; (2) **muestra de valores** — re-aplica el `fieldMapping` sobre el
registro fresco y compara campo a campo contra el `response_data` real, matcheado
por `client_local_id` determinístico. Reporte a `runs/<runKey>/parity/`, exit code
1 si hay discrepancias.

⚠️ **Dos limitaciones reales de este script**: (a) su copia inline del motor de
`fieldMapping` quedó vieja — le faltan `splitToArray`, `numericDivide`,
`zeroAsEmpty` y `fieldPrefix`, así que reporta como "mismatch" campos que el
pipeline transforma a propósito; (b) calcula el `client_local_id` con
`config.client` y **no honra `clientLocalIdSeed`**, así que contra un config con
seed propio la muestra da "no encontrado en destino" para todo. Si vas a confiar
en su muestra, arreglá esas dos cosas primero (importar `lib/field-mapping.mjs` y
usar `expectedClientLocalId`) — el conteo sí es confiable.

### 6.2 Destino poblado por promoción → `verify-prod-promote-parity.mjs`

```
node verify-prod-promote-parity.mjs --config configs/<c>.prod.json \
  --via-promote configs/<c>.qa-sandbox.json [--only <slugs>] [--sample 25]
```

`verify-parity.mjs` contra un destino promovido **reporta "todo faltante" sin que
falte nada** (matchea por la fórmula del legado y toma el `destinationFormId` del
config: las dos premisas son falsas ahí). Este script hace la misma pregunta por
el camino correcto — recorre el linaje completo (§7.3) — y compara tres cosas:

- **conteos**: filas del legado (y cuántas siguen vigentes según `legacyStatus`)
  vs filas vivas en PROD;
- **cobertura**: en qué eslabón se pierde cada fila que no llegó (`sinSandbox`,
  `sinPromote`, `sinFilaProd`, `inactiva`), **y** cuántas filas de PROD no las
  explica ninguna fila del legado (las nativas del cliente);
- **valores**: muestra contra el registro fresco, usando el motor **real** de
  `lib/field-mapping.mjs`.

Es 100% solo lectura (GET al legado + `select` por el data-plane).

### 6.3 Verificación vía Fabric

El notebook Bronze de `fabric-dynamo` lee **siempre `pg-dynamo-prod`**, sin
importar el stage de Fabric (decisión explícita y documentada). Un proyecto clon
que vive en `pg-dynamo-qa` es **estructuralmente invisible** para Fabric. Para QA,
`verify-parity.mjs` es el sustituto aceptado; para PROD sí aplica verificar además
por el SQL Analytics Endpoint.

---

## 7. Backfill de adjuntos (fotos, firmas, evidencia)

La API tabular del legado no devuelve binarios, **pero cada fila suele traer la
URL del adjunto**, descargable con la MISMA credencial Basic del pipeline de
datos. Eso convierte "no se puede" en "no está automatizado todavía".

### 7.1 Diagnóstico primero — `check-field-coverage.mjs` (solo lectura)

```
node check-field-coverage.mjs --config configs/<c>.prod.json \
  --via-promote configs/<c>.qa-sandbox.json \
  --slug <slug> --field-id comp-XXX --kid-field <ColumnaLegado> \
  --matcher business|lineage
```

**Los seis argumentos son OBLIGATORIOS**, `--via-promote` incluido — también con
`--matcher business`, donde el linaje no se usa para matchear pero sí para
resolver el `destinationFormId` vivo (§9.3): `loadPromoteLineage` corre siempre,
antes de bifurcar por matcher. Falta uno ⇒ `exit 1`. Acepta además
`--promote-run <dir>` y `--include-inactive`. No tiene `--dry-run` ni
`--limit`: es read-only por construcción, no hay nada que ensayar.

⚠️ **Hardcode de cliente**: en `--matcher business` la clave de negocio del lado
del legado es la columna **`identificacion`**, escrita literal en el script
(`row.identificacion`) — `--kid-field` es el campo del ADJUNTO, no la clave.
Para un legado cuya PK lógica se llame distinto hay que editar esa línea; no hay
flag.

Reporta, sin escribir nada: filas del legado con el campo no vacío → cuántas
resuelven una `form_response` viva → de esas, cuántas están **vacías** (el gap
real) vs **ya pobladas** → y de las pobladas, cuántas tienen fila en
`form_attachments` (lectura OK) vs **cuántas NO** (el caso "foto cargada pero
rota", 403 al leer). Ese tercer número es un bug distinto y **no se arregla con
un backfill normal** — el campo ya está poblado, así que la guarda de idempotencia
lo saltea.

### 7.2 El pipeline de 5 pasos (`lib/backfill-attachment.mjs`)

Por cada ítem ya matcheado:

1. **GET** del binario en el legado con Basic Auth.
2. **`POST /api/storage/upload-url`** (M2M) → SAS de escritura.
3. **`PUT`** del binario al SAS (`x-ms-blob-type: BlockBlob`, `If-None-Match: *`).
4. **`submit_form_attachment`** → registra el adjunto en `form_attachments`
   (auditoría real).
5. **`patch_offline_response_data`** → `response_data[fieldId] = { files: [url] }`
   (el RPC del paso 4 **no** escribe esto solo).

`purpose` importa: `'signature'` **exige `image/png`** server-side; `'image'` para
`image_single`. Verificá el content-type real del legado antes (en un caso real,
2794/2794 firmas eran PNG, así que el contrato se cumplía sin conversión).

### 7.3 Los tres matchers — elegir mal significa escribirle la foto a otra persona

| Matcher | Cuándo | Cómo |
|---|---|---|
| **A — clave de negocio** (`buildLogicalPkIndex`) | El form tiene PK lógica única (cédula, identificación) y el destino tiene `logical_pk_value` poblado | Índice `logical_pk_value → response`. Si hay varias filas para la misma clave, gana la **más reciente** y el resto queda intacto |
| **B — `client_local_id` recalculado** (`buildItemsByClientLocalId`) | El destino se cargó **directo desde el legado** y no hay clave de negocio única (una persona tiene N filas) | Recalcula `expectedClientLocalId` contra el **mismo bronze cacheado** que alimentó la carga |
| **C — linaje de promoción** (`buildItemsByPromoteLineage`, `--via-promote`) | El destino se pobló **por promoción** de otro proyecto | Cadena de 3 saltos, determinística |

La cadena del matcher C:

```
prikey (bronze del legado)
  → clientLocalId(seed_sandbox, slug, 'ENDPOINT:prikey')     [fórmula de transform.mjs]
  → form_response del SANDBOX con ese client_local_id        [LECTURA del proyecto origen]
  → data-state/<sandboxFormId>.json[<sandboxResponseId>].responseId   [registro del promote]
  → form_response REAL de PROD
```

Todo **fail-closed**: un archivo ausente o un form sin mapear es **error**, no
default silencioso — seguir significaría escribir adjuntos en la fila equivocada
de producción. Y si dos filas del legado resuelven la MISMA response de destino,
**aborta** (la segunda pisaría el adjunto de la primera).

**Matcher A vs C, cuándo A es mejor:** A es inmune al churn de `prikey` del legado
(un mismo `prikey` no es estable entre extracts; la misma persona puede tener
`client_local_id` distinto entre corridas históricas). En un caso medido, 25 de
227 respuestas de PROD no se alcanzaban desde el `prikey` actual, y el linaje las
habría perdido en silencio. `backfill-photos.mjs` resuelve esto corriendo **los
dos matchers y cruzándolos**: si para una misma fila resuelven responses
distintas, **aborta**.

**`--via-promote` es obligatorio** cuando el destino se pobló por promoción — y
los scripts nuevos lo exigen explícitamente. Resuelve dos cosas a la vez:

1. **El `destinationFormId` del config queda OBSOLETO** tras una promoción (declara
   el form del proyecto viejo, que en el proyecto vivo tiene 0 respuestas). El form
   real sale del `formIdMap` del promote — **el matcher lo toma de ahí, nunca del
   config**, y loguea la discrepancia.
2. El `client_local_id` del destino vive en el namespace del promote, no en el del
   legado.

### 7.4 La guarda de idempotencia — manda la DB, no el archivo de estado

`fetchAlreadyWrittenIds` consulta **las dos tablas** (`response_data` poblado ∪
`form_attachments` con ese `original_field_id`) y cualquiera de las dos señales
basta para **no escribir**.

Por qué existe: el state a disco se guarda cada 10 ítems, así que una corrida que
muere a mitad (caso real: **ENOSPC**) deja hasta 9 filas escritas de verdad que el
state nunca registró — medido: el state decía 1.080 y el destino tenía 1.090. Un
resume que solo mira el state las reescribe: segundo blob, **segunda fila en
`form_attachments`**, y `response_data` pisado. Se consultan las dos tablas porque
el paso 4 (registrar) ocurre **antes** del paso 5 (patchear): una muerte entre
ambos deja un `form_attachments` huérfano que `response_data` no delata.

**Es fail-closed**: si esa lectura falla, la corrida aborta. No hay modo degradado.

### 7.5 Reglas de contenido

- **`skipInactive: true` por default.** Una `form_response` desactivada es una baja
  legítima (§3.8); escribirle un adjunto la deja "viva a medias", un estado que
  nadie pidió. `--include-inactive` existe pero necesita una razón.
- Dos campos distintos de la MISMA response (foto y firma) se backfillean con dos
  scripts independientes, **en cualquier orden y sin pisarse**:
  `patch_offline_response_data` **mergea** vía `||`, no reemplaza `response_data`.
- Protocolo de ejecución: `--dry-run` sin límite (los números deben coincidir
  exactamente con el diagnóstico de §7.1, 0 desvío) → `--limit 20` real,
  **verificado extremo a extremo a mano** (SAS de lectura → GET del blob → 200 con
  tamaño y content-type reales) → segunda pasada en `--dry-run` sobre esas 20 que
  debe marcarlas `already-in-prod` → corrida completa.

---

## 8. Wipe, rollback y reparaciones

### 8.1 `wipe.mjs` — el script más peligroso del pipeline

Desactiva (soft-delete, vía `forms_admin_deactivate_responses`) las respuestas
**de origen migración** del form destino, para poder recargar limpio.

**El filtro `submitted_offline = true` es obligatorio, único y sin flag para
desactivarlo, a propósito.** La primera versión listaba TODAS las responses del
form: en un proyecto recién clonado (QA) daba 0 **por casualidad**, pero contra el
proyecto real de PROD, 7 de 10 forms tenían respuestas **nativas (humanas)** —
correrlo tal como estaba habría desactivado **201 respuestas reales de un cliente**,
algunas de un día antes.

- `form.wipeAlsoBulkUpload: true` (opt-in por form) **agrega con OR** las filas con
  `response_data._bulk_upload_source` — carga de migración vía CSV previa, que
  `submitted_offline` no marca. **Nunca reemplaza el filtro base.**
- También filtra `is_active = true`: sin eso una corrida "hasta converger" nunca
  converge (vuelve a listar las ya desactivadas y reporta el mismo número
  indefinidamente — indistinguible de "el wipe no hace nada").
- El `select` del data-plane **topa en 5.000 filas**: si el conteo llega a ese
  número, hay más — correr de nuevo hasta que reporte 0.
- **Un wipe exitoso ARCHIVA el `state/<slug>.json` de load** (`.stale-<timestamp>`,
  nunca lo borra). Esa es la señal explícita de que el state quedó inválido.

### 8.2 Por qué `load.mjs` no adivina si su state es viejo

`is_active=false` es **exactamente el mismo estado** para "esto se reseteó" y para
"esto se dio de baja legítimamente" (§3.8). Ninguna heurística sobre columnas de
`form_responses` puede distinguirlos, y equivocarse **revive bajas reales en
silencio** (near-miss medido: 441/668 filas inactivas por baja legítima). La
ambigüedad no se resuelve después del hecho: solo la sabe quien produce el reset.
Por eso la señal vive en `wipe.mjs`, y `load.mjs` ofrece **`--reset-state`** como
válvula manual para cuando el destino se reseteó por otra vía (archiva, no borra).

### 8.3 Rollback de una corrida fallida

1. `wipe.mjs --only <slug>` — desactiva lo que esta herramienta cargó (nunca lo
   nativo). Archiva el state automáticamente.
2. Corregir el config / `fieldMapping`.
3. `transform.mjs --only <slug>` — regenerar el silver.
4. `load.mjs --only <slug>` — recargar. Si el destino se reseteó por otra vía,
   agregar `--reset-state`.

**No existe un "deshacer" físico**: todo es baja lógica. Y `p_reactivate_if_inactive:
true` (que `load.mjs` manda siempre) hace que una recarga **recupere** las filas
propias que quedaron inactivas, en vez de duplicarlas.

### 8.4 `patch-fields.mjs` — el `fieldMapping` ganó campos después de cargar

```
node patch-fields.mjs --config ... --only <slug> --fields comp-A,comp-B [--dry-run]
```

`load.mjs` es idempotente: re-correrlo con un mapping ampliado **no propaga nada**
(ve los registros como `skip`). Este script sí, vía `patch_offline_response_data`.
`--fields` es **obligatorio y explícito** — nunca adivina qué campos son nuevos.
No depende del state local (que puede no existir en esta máquina): la fuente de
verdad es la RPC, y `RESPONSE_NOT_FOUND` (`P0002`) se trata como "todavía no
cargado", nunca como éxito silencioso.

### 8.5 `retouch-response-updated-at.mjs` — cuando analytics no vio el cambio

`analytics.normalize_form_responses()` solo re-normaliza filas "hot" (`updated_at`
dentro de los últimos ~15 min) o nuevas por `created_at`, y su backfill no vuelve
a mirar forms ya marcados `done`. Un backfill tardío sobre filas normalizadas días
antes queda **invisible para analytics**. El fix de este lado es re-tocar las filas
para que el próximo cron las levante:

```
node retouch-response-updated-at.mjs --config ... --form-id <uuid> --field comp-XXX --mode snapshot
node retouch-response-updated-at.mjs --config ... --form-id <uuid> --field comp-XXX --mode patch [--limit 5]
node retouch-response-updated-at.mjs --config ... --form-id <uuid> --field comp-XXX --mode verify
```

`--config`, `--form-id` y `--field` son **obligatorios en los tres modos** (el
script sale con `exit 1` si falta alguno); `--mode` default `snapshot`. Acepta
además `--limit N`, `--concurrency N` (default 4) y `--dry-run`. El orden
`snapshot → patch → verify` no es una sugerencia: `patch` **falla** si no
encuentra el snapshot en disco, y aborta si el snapshot es de otro form/campo
que los argumentos — el snapshot es a la vez la fuente del valor y la evidencia
contra la que `verify` compara.

**El valor del patch sale de la propia fila** (del snapshot), nunca se construye ni
se infiere: `response_data || patch` con la MISMA clave y el MISMO valor deja el
JSONB byte-idéntico, pero el UPDATE se ejecuta y dispara el trigger de `updated_at`.
Antes de correr algo así hay que **auditar los triggers de la tabla** y confirmar
que ninguno dispare de más — los de notificaciones y tareas son `AFTER INSERT`, así
que un UPDATE no los toca (**cero correos**); los de sincronización de
shared_resources son `AFTER UPDATE OF is_active`, y este UPDATE no menciona
`is_active`. `--form-id` es obligatorio y explícito porque el `destinationFormId`
del config puede estar stale (§7.3).

---

## 9. Gotchas reales — todos medidos, ninguno hipotético

### 9.1 🔴 `p_skip_notifications: true` — SIEMPRE, sin excepción

Cada INSERT en `form_responses` dispara
`trigger_process_custom_form_notifications` normal, no importa qué RPC lo hizo.
Una corrida real de **18.129 registros sin este flag generó 14.351
notificaciones reales** — correos a clientes finales, no ruido interno. El flag
está gateado a **global-admin o project-admin del proyecto del form**; la identidad
M2M de este pipeline siempre se invita como project-admin (§2.1), así que cumple el
gate por diseño. Si algún día se mueve el pipeline a `submit_private_form_response`
(MCP), **ojo: esa RPC solo permite el flag a global-admin** — gate distinto.

### 9.2 🔴 El data-plane trunca en 5.000 filas SIN avisar

Un `select` plano de `form_responses` devolvía exactamente 5.000 filas cuando el
total real era 10.569: **más de la mitad invisible, sin error, sin warning**. Un
backfill que matchea contra ese set incompleto reporta "sin match en destino" para
filas que SÍ existen. **Cualquier consulta que pueda pasar de 5.000 usa
`selectAllPaged`** (paginación por `range`, tope de 500 páginas como cortafuegos).

### 9.3 🔴 `destinationFormId` obsoleto tras una promoción

El config declara el form del proyecto viejo, que en el proyecto vivo tiene **0
respuestas**. Un script que lo use matchea contra un form vacío y reporta "0 sin
match" sobre la nada. El form vivo sale del `formIdMap` del promote. Todo script
que resuelva el form por linaje **loguea la discrepancia** — leé ese log.

### 9.4 🔴 `runs/` se namespacea por `client + environment + projectId`

Dos bugs reales del mismo patrón: (a) el mismo `client` en los configs de QA y
PROD hacía que el `state/` de la corrida QA (ya completada, "18128 ok") se reusara
en PROD — `load.mjs` habría saltado los 18.128 registros como "ya cargados" **sin
escribir nada en la base real**, reportando éxito; (b) dos **proyectos distintos**
del mismo cliente×ambiente (real y sandbox) colisionaban igual. Por eso
`runRoot()` **falla ruidosamente** si falta `environment` o `projectId`: un config
sin ellos es un bug de config, no algo para tolerar.

### 9.5 🔴 La PK derivada que no viaja — el fallo más silencioso de todos

Si el `pk_field_id` del form destino es un `info_text` con `dynamicContent`, su
valor lo arma el navegador. `submit_offline_form_response` **no renderiza nada**:
recibe un `responseData` y lo inserta. El trigger `handle_logical_pk_uniqueness`
hace `NEW.response_data ->> v_pk_field_id` y, si el valor es NULL o vacío, hace
`RETURN NEW` **sin aplicar ninguna lógica de unicidad**. La fila entra igual, sin
`logical_pk_value`, sin deduplicar y **sin error**. Una migración entera puede
cargarse "exitosamente" con la PK de todos sus registros en NULL. → `derivedFields`
(§3.6), y **verificar `logical_pk_value` poblado** después de cargar.

### 9.6 Clave de estado = `endpoint:legacyKey`, nunca `legacyKey` a secas

Un form alimentado por varios endpoints del legado tiene `prikey` autoincrementales
independientes que **se repiten entre endpoints** (verificado: 1294/1309 coinciden
entre dos endpoints de un mismo form). Con la clave vieja, el segundo endpoint
marcaba sus registros como "ya cargados" apenas el primero cargaba el mismo número.

### 9.7 `endpoint.fieldMappingOverrides` — varios endpoints, schemas casi idénticos

Cuando N endpoints alimentan el mismo form pero uno trae una columna distinta (o no
la trae), el override se mergea **componente por componente** sobre el
`fieldMapping` base solo para ESE endpoint. Evita duplicar el form entero o forzar
un `kidField` que no aplica a todos.

### 9.8 El legado devuelve a veces `name` y a veces `label` — según la columna

Verificado dentro del **mismo form**: una columna viaja como label
(`"18:00-19:00"`) y otra como name (`"Tecnica_Vocal"`). Por eso **ningún
`mapValues` se construye desde el catálogo del XForm sin contrastarlo contra el
bronze real**.

### 9.9 Multi-valor del legado → ARRAY, no string

El legado guarda multi-valor como un string con separador. Si entra crudo, **nada
lo puede filtrar**: el `dynamicFilter` sin `filterMode` compara por igualdad exacta,
así que buscar `"Guitarra"` contra `"Bajo Guitarra Piano"` **no matchea nunca** y el
desplegable dependiente sale vacío SIEMPRE, sin error. → `splitToArray` +
`filterMode: "array-contains"` del lado del consumidor.

### 9.10 El schema del form origen NO se lee de Fabric Bronze

La columna `schema` en `LH_BRONZE.SUPABASE.forms` es `varchar` de ancho fijo y
**trunca el jsonb de forms grandes** (visto en vivo: truncado a 7978 bytes, JSON
inválido). `bi_reader` contra Postgres directo trae el jsonb completo.

### 9.11 Firewall temporal para `bi_reader`

Ni `sourceSchemaRead` ni `destinationRead` tienen la IP local abierta en
`pg-dynamo-<env>`. Crear la regla temporal
(`az postgres flexible-server firewall-rule create ... --rule-name TempSchemaRead`),
correr, y **borrarla siempre al terminar**, verificando que solo queda
`AllowAllAzureServicesAndResourcesWithinAzureIps`.

### 9.12 El token M2M dura ~1h

`FormsGatewayClient` lo renueva solo 60s antes de expirar; una corrida larga no
necesita manejo manual. El secret **vive solo en memoria** — nunca a disco, nunca a
un log.

### 9.13 `POST /api/data`, no GET estilo PostgREST

El data-plane genérico **solo registra POST/OPTIONS**; el wire protocol es el de
`@dynamotechtvt/data` (`{kind:'select'|'mutate', query:{...}}`). Un `GET
/api/data/form_responses?...` da 404 — y ese 404 se confunde fácil con "0 filas".
Para "la clave jsonb existe" no hay operador `?`: se usa
`{column, jsonKey, op:'is', value:null, negate:true}`.

### 9.14 El body de `/api/rpc/{name}` es PLANO

Los `p_*` del RPC directo, **no** envueltos en `{"args": ...}`.

### 9.15 Un dato migrado que el legado nunca tuvo bien sigue siendo un dato falso

Recurrente: importes `"000000"`, edades calculadas con otra fórmula, estados
"anteriores" con nombre parecido al vigente. **Verificar la columna contra las filas
reales antes de mapearla**, y reportar el conteo de lo que se normalizó. El pipeline
nunca silencia: todo va a `*.warnings.json`.

---

## 10. Checklist de cierre y anti-patrones

### 10.1 Antes de dar una migración por terminada

- [ ] `transform` sin warnings inexplicados (cada uno revisado y decidido).
- [ ] `load`: `0 fail`; los `skip` se explican por idempotencia, no por state stale.
- [ ] `logical_pk_value` **poblado** en los forms con PK (§9.5).
- [ ] Bajas del legado aplicadas (`deactivate-legacy-inactive`) y conteo cuadrado.
- [ ] Paridad verificada contra el legado **en vivo**, conteos **y** muestra (§6).
- [ ] Adjuntos: cobertura medida (§7.1), gap cerrado o documentado, y **0 campos
      "poblados sin `form_attachments`"**.
- [ ] Cero notificaciones disparadas (verificar, no asumir).
- [ ] Roles / user_roles / task_templates clonados si el proyecto los usa (§4.4).
- [ ] `form_mode_config.targetFormId`, `pk_field_id` y `has_analytics` seteados por
      MCP tras una promoción (§5.2, punto 5).
- [ ] Sin URLs de blob de otro ambiente en `response_data` (§5.2).
- [ ] Firewall temporal de `bi_reader` **borrado**.
- [ ] La corrida documentada en `docs/plans/<cliente>-<legado>-migration.md`: bugs
      encontrados, decisiones de mapeo, números de paridad.

### 10.2 Anti-patrones

- **Correr el pipeline contra PROD sin haberlo corrido y verificado en QA.**
- **Correr `wipe.mjs` sin mirar el conteo que reporta**, o "mejorar" su filtro de
  origen. El filtro `submitted_offline` es el único que separa tus filas de las de
  un cliente real.
- **Quitar el filtro de activas** de una promoción "para traer todo" (§5.2).
- **Usar el matcher del legado contra un destino promovido** (o al revés) — matchea
  0 y no falla.
- **Confiar en el `state/*.json` local como fuente de verdad.** Manda la DB: para
  idempotencia real está `client_local_id` (carga) y `fetchAlreadyWrittenIds`
  (backfill).
- **Borrar `data-state/` del promote** — rompe el matcher C para siempre.
- **Debilitar la guarda `byAttachment`** para poder re-escribir un campo. Es
  exactamente la guarda que evita adjuntos duplicados; sin ella el invariante 1:1
  entre response y adjunto se rompe.
- **Asumir que "re-aplico el backfill después" salva un overwrite.** No: el camino
  de reactivación borra `response_data` pero **no toca `form_attachments`**, así que
  la guarda marca esas filas `already-in-prod`, el pipeline las saltea, el campo
  queda vacío **para siempre** y el script reporta éxito.
- **Escribir un `mapValues` desde el catálogo del XForm sin contrastar el bronze**
  (§9.8) — o dejarlo vacío en un form con selects (§1).
- **Heredar el vocabulario del legado "para que cuadre con el histórico"** (§1).
- **Cargar sin `derivedFields`** un form cuya PK la calcula el navegador (§9.5).
- **Adivinar la paginación del legado nuevo** copiando el patrón de KID
  (`limit=100000` en una sola llamada). Verificar en vivo.
- **Hardcodear el `user_id` de la identidad M2M** en vez de leerlo con
  `get_my_identity`.
- **Reusar un config entre ambientes o entre proyectos** (§9.4).
- **Marcar el ticket como `done`.** El techo de un agente es
  `to_be_human_reviewed`; solo Daniel promueve a `done`.
