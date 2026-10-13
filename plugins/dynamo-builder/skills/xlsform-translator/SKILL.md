---
name: xlsform-translator
description: Use when reading, inventorying or translating XLSForm spreadsheets (ODK, KoBo, Smap, KontrolID/KID; relevant, calculation, constraint, choice_filter, pulldata, search()) into DynamoForms schema drafts (27 component types in PROD), for one form or a batch of hundreds. Covers dialect detection, the type-to-component catalog (barcode becomes text or qr read), XPath translation (conditionalDisplay, compiled flags, calculation, conditional, anchored regex, blockingRules, membershipRules, clearWhenHidden, repeat_count), what the server enforces versus the browser, external references mapped to master forms plus shared_resources with a build order, per-client policies, and the bundled script scripts/xlsform_translate.py (stdlib + openpyxl) that writes inventory, source graph, clean schema, trace, warnings and decisions; also the KID XForm XML path (extract-schema.mjs, xform-parser.mjs). Building the form is forms-builder; loading legacy data is forms-legacy-migration. For a zero-context agent.
---

# xlsform-translator — leer, sistematizar y traducir XLSForms a DynamoForms

Playbook cross-cliente para que un agente **sin contexto previo** tome uno o cientos de
XLSForms (`.xlsx` con hojas `survey`, `choices`, `settings`) y produzca, para cada uno, un
**borrador de `forms.schema` de DynamoForms** listo para crear con la skill `forms-builder`,
más el inventario del lote, el grafo de fuentes externas y la lista de decisiones que un
humano tiene que tomar. Sirve para ODK/XLSForm estándar, KoBo, Smap y KontrolID ("KID", un
white-label de Smap Server).

Tres skills, tres responsabilidades — no se pisan:

| Tema | Skill dueña |
|---|---|
| Leer el XLSForm, clasificarlo, traducir tipos/expresiones/lookups a un borrador de schema; inventario y grafo de un lote; camino XForm XML de KID (`extract-schema.mjs`, `lib/xform-parser.mjs`) | **esta** (`xlsform-translator`) |
| Qué se puede construir en DynamoForms y cómo (tools `forms_*`, los 27 tipos en PROD, PK, maestros, shared_resources, verificación) — el **destino** | `forms-builder` |
| Mover **datos** históricos (registros, adjuntos, bajas) del legado a forms que ya existen | `forms-legacy-migration` |

**Esta skill es de infraestructura compartida: cero datos de un cliente.** Todos los ejemplos
son sintéticos (los genera `scripts/tests/fixtures.py`). El XLS real de un cliente nunca se
copia al repo del plugin.

**Regla de oro:** la traducción mecánica (tipos, textos, opciones, grupos) es la parte fácil.
Lo que define si el form queda bien son las **referencias externas** (`pulldata`, `search()`,
`choice_filter`), la **lógica** (`relevant`, `calculate`, `constraint`) y las
**inconsistencias del XLS** de origen. Lo que no tiene equivalente seguro **se avisa, no se
inventa**: el script nunca aproxima en silencio, y vos tampoco. Si un shape de destino no está
confirmado en `forms-builder`, construí ese pedazo una vez en la UI y leelo con
`forms_get_form` antes de generalizarlo.

**Versión de referencia (2026-10-12).** Gateway PROD: `forms-mcp` 1.52.14 (también `analytics-mcp`
0.73.0 y `auth-mcp` 1.11.0, que esta skill no usa). Código contra el que se verificó, `main` de cada
repo: `forms-dynamo` `d3c83444`, `analytics-dynamo` `91c298f1`, `mcp-dynamo` `9abc28a`, `ops-dynamo`
`6cde33e`, `auth-dynamo` `ef528e6`; el script es `xlsform_translate.py` 1.1.0. «PROD» en este
documento = `main`. Lo que existe solo en la rama de la fase 1.2 de `forms-dynamo`
(`feature/fase-1-2-integracion`) está rotulado **[SOLO fase 1.2 — NO disponible en PROD al
2026-10-12]**: no lo uses para un form de producción.

---

## 0. Superficie: el script, los archivos, las tools y los gaps

### 0.1 El script `scripts/xlsform_translate.py`

Vive al lado de este `SKILL.md`. Si no sabés dónde quedó instalado el plugin:

```bash
find ~/.claude/plugins -name xlsform_translate.py -path '*xlsform-translator*' 2>/dev/null | head -1
```

- **Requisitos:** Python ≥ 3.9 + `openpyxl` (`python3 -c "import openpyxl"`; si falla,
  `python3 -m pip install --user openpyxl`). `pyxform` es opcional (solo para `--check`).
- **Nunca** escribe en DynamoForms ni llama MCP: lee `.xlsx` y escribe archivos en `--out`.
- **Determinístico:** misma entrada + mismas flags ⇒ mismos bytes (sin timestamps). Se puede
  versionar la salida y diffear corridas.
- **Tests:** `cd scripts && python3 -m unittest discover -s tests` (44 tests, sin red, fixtures
  sintéticos generados por código).

Salidas (todas en `--out`):

| Archivo | Qué es | Para qué lo usás |
|---|---|---|
| `inventario.csv` / `inventario.json` | Una fila por form: dialecto, nº de nodos/preguntas/grupos/repeats/selects/listas, nº de `relevant`/`calculate`/`constraint`/`choice_filter`/`required` con expresión/`pulldata`/`search`, histograma de tipos XLS y Dynamo, fuentes externas, `bloqueado_por`, avisos por severidad, nº de decisiones, **nivel A/B/C/D**, puntaje, `% auto`, `n_pendientes`, `schema_valido` (estructura), **`creable`** (`si` solo si además no quedan placeholders ni blockers), `error_fatal` | Ordenar el lote y repartir trabajo |
| `fuentes.json` | Grafo fuente externa → forms consumidores (columnas leídas, columnas llave, usos), aristas, **olas** de construcción, ciclos, fuentes no resueltas | Saber qué maestros crear primero |
| `decisiones.json` | Decisiones agregadas por código para todo el lote (forms afectados, nº de nodos, preguntas de ejemplo) | Armar el `policy.json` del cliente en UNA sesión |
| `<slug>.model.json` | Modelo intermedio fiel al origen (§7) | Auditar qué se leyó |
| `<slug>.schema.json` | **Borrador de `FormSchema` limpio** `{components, groups, layout?, blockingRules?}` — sin claves de traza. El `FormSchema` real admite además `partitionRules` y `membershipRules` (validadas en el servidor); el script no las emite y su autovalidación (§10) las marca como clave fuera del contrato, así que se agregan a mano **después** de la última corrida con `--strict` | Lo que se manda a `forms_create_form` (después de resolver pendientes) |
| `<slug>.trace.json` | `compId`/`groupId` → `{row, path, name, xlsType, origin}` (origin: `nodo`, `flag`, `lookup`, `lookup-fusion`, `or_other`, `datetime-hora`, `cascade-split`, `conteo`, `hoy`, `calc-intermedio`) | Volver de un componente a su fila del XLS |
| `<slug>.warnings.json` | `{warnings: [{code, severity, row, path, message, raw}], validationErrors: [...]}` | Revisión |
| `<slug>.decisions.md` | Resumen humano: título sugerido, dialecto, nivel, decisiones, placeholders `<pendiente:…>`, avisos blocker/review | Lo que lee el dueño del form |

Exit codes: `0` ok · `1` algún form con error fatal, **borrador inválido** (falló la
autovalidación, §10), avisos ≥ `--fail-on`, o —**con `--strict`**— algún borrador **no creable**
(placeholders `<pendiente:…>` sin resolver o avisos `blocker`) · `2` uso incorrecto.

**Válido ≠ creable.** `schema_valido = si` solo dice que la estructura pasa la autovalidación;
un schema con `resourceId: "<pendiente:recurso:…>"` es estructuralmente válido y **no se puede
crear** (el lookup apuntaría a un recurso inexistente). Sin `--strict` el exit es `0` y la línea
de consola dice `PENDIENTE` en vez de `ok`; con `--strict` el exit es `1` y stderr dice
`NO CREABLE <archivo>: N placeholders, M avisos blocker`. **Antes de `forms_create_form` (y en
todo CI de lote) corré con `--strict`.**

`slug` = `slug(settings.form_id || settings.form_title || nombre de archivo)`; colisiones → `-2`, `-3`.

**Lo que el script no emite** (se decide con el dueño y se agrega a mano después de la última
corrida con `--strict`):

| Pieza | Dónde se decide |
|---|---|
| `qr` en modo `read` para un `barcode` | §3.1.1 |
| `clearWhenHidden` en campos con `relevant` | §4.3 |
| `dynamicContent.emptyPlaceholderBehavior: "empty"` en un `concat` | §4.4 |
| `membershipRules` | §4.5 |
| PK `reject_unless_edit` y cascadas guarda (`on_match: "reject"`) | §4.5 |
| plantillas de tarea con `enforce_inheritance` | §5.6 |

### 0.2 Tools MCP que entran en juego (todas de `forms-builder`, no de esta skill)

El gateway PROD expone 72 tools `forms_*` (`forms-mcp` 1.52.14; un cliente con el listado cacheado
puede ver 71). El playbook usa 12 de ellas, más `dynamo_session_status`. Cargalas antes de la primera
llamada (si no, `InputValidationError`): `ToolSearch({query: "forms_", max_results: 80})`. Chequeo de
identidad antes de escribir: `dynamo_session_status({})` (no resuelve el `project_id`: pedilo).

| Paso | Tool |
|---|---|
| Buscar si un maestro ya existe | `forms_list_shared_resources({project_id})` |
| Crear el form desde el borrador | `forms_create_form({project_id, title, schema})` |
| Releer lo creado | `forms_get_form({form_id})` |
| Corregir el schema (avisos de `conditional_config_warnings`, agregar `membershipRules` o `clearWhenHidden`) | `forms_update_form` — reemplaza el schema **completo**: mandá el `schema` entero, no un parche |
| PK del maestro y modos | `forms_set_form_pk`, `forms_set_form_mode` (kit R10 de `forms-builder`) |
| Crear el shared_resource del maestro | `forms_create_shared_resource({project_id, source_form_id, name, selected_columns})` → devuelve `column_mapping`. Opcional `read_role_ids`: con roles lectores el select del consumidor queda vacío para quien no tenga el rol y para anónimos de un form público; no lo pongas en un maestro que consume un form público |
| Comprobar que las llaves existen en el maestro | `forms_check_shared_resource_values` |
| Envío de prueba | `forms_submit_private_response` (con `skip_notifications: true` si vas a hacer varios — **solo global-admin**: sin ese rol la RPC devuelve `NO_PERMISSION`; si no lo tenés, cargá el maestro por carga masiva en la UI). `skip_notifications: true` además suprime las **tareas** de las plantillas activas y el ledger de consentimiento (si el form tiene consentimiento, exige `client_attestation` vigente) |
| Ver lo guardado | `forms_list_form_responses` |
| Guarda contra otro form (§4.5) | `forms_set_cascade_rule`, `forms_preview_cascade` |

### 0.3 Gaps conocidos (no hay workaround mágico)

- **El MCP valida solo partes del schema.** `forms_create_form`/`forms_update_form` reciben `schema`
  como objeto libre y hacen fast-fail en: derivados `age`/`calculation` (`DERIVED_CONFIG_INVALID`),
  `textConfig.pattern` que no compila (`TEXT_PATTERN_INVALID`), `clearWhenHidden`, `systemManaged`,
  `partitionRules` y `membershipRules`. Los `conditional` **no** se rechazan: el form se guarda y la
  respuesta trae `conditional_config_warnings: [{component_id, rule, message}]` (operador
  desconocido, `compareValue` no string, `decimalPlaces` fuera de 0–20, `fieldId` inexistente…); con
  el interruptor `conditional_components_enforcement` encendido el servidor los rechaza con 22023.
  El trigger SQL `a_forms_validate_schema_write` cubre `clearWhenHidden`, tipo de la PK,
  `systemManaged`, `partitionRules`/`membershipRules` y, con interruptor, derivados y `conditional`.
  Un `type` inventado o claves de traza (`sourceRef`, `kidField`) **se siguen guardando en silencio**
  y rompen el render. Por eso el script se autovalida (§10) y separa la traza en `trace.json`.
- **No hay CSV adjuntos** en DynamoForms: toda fuente de `pulldata`/`search()` es un **form
  maestro + su shared_resource** (§5).
- **No existe default estático** para campos de captura (solo `defaultToNow` en date/time y
  `systemManaged.default`, que exige PK y bloquea la edición).
- **No hay grupos anidados** ni **repeats anidados** (§6).
- **No hay `maxValue`** en `number` (sí `minValue`); no hay `gte`/`lte` en `conditionalDisplay`.
- **`blockingRules` y `required` se validan solo en el navegador** (`required` también en la carga
  masiva): un envío por `forms_submit_*` no los respeta. **`textConfig.pattern` no lo bloquea el
  navegador** (pinta un aviso bajo el campo); el servidor tiene la regla P0015
  `FIELD_PATTERN_VIOLATED` (trigger y carga masiva) detrás del interruptor `pattern_enforcement`, que
  nace **apagado**: su estado en PROD no está verificado, asumí que no bloquea. Ídem opciones
  estáticas de `select/radio/checkbox` (P0014 `FIELD_OPTION_INVALID`, interruptor
  `option_enforcement`; no valida componentes con `dataSource`) y tipo numérico (P0010,
  `number_type_enforcement`). (`maxLength` de text/textarea/number y `minValue` de number **sí** se
  exigen siempre en el servidor, trigger `trg_validate_form_response_field_limits`.)
- **Otras cosas que solo hace el navegador:** quitar del envío los campos ocultos por
  `conditionalDisplay` (el servidor solo lo hace con `clearWhenHidden`, §4.3) y calcular el `number` en
  modo `count` (§4.4). Un envío por MCP/API/carga masiva no las hereda.
- **El servidor resuelve `dynamicContent` de un `info_text` solo en un caso acotado:** la clave llega
  **ausente**, el `info_text` alimenta un derivado o es la PK, y el interruptor
  `info_text_dynamic_server_recompute` (nace apagado; con allowlist por form, vacía = todos) está
  encendido. Nunca pisa un valor presente y no soporta `operation:"label"` ni `isImage`. Mientras no
  confirmes el interruptor en PROD, un envío por MCP/API debe mandar ese valor ya resuelto si un
  derivado lo lee.
- **No hay lector de códigos de barras 1D** en PROD: el único lector es el `qr` en modo `read` (solo
  QR). Un `barcode` de XLSForm baja a `text` o a `qr` (§3.1.1). El tipo `barcode` nativo es
  **[SOLO fase 1.2 — NO disponible en PROD al 2026-10-12]** (§3.1.2).
- El script **no lee XForm XML** (el camino de KID sin XLS es `extract-schema.mjs`, §11).
- **KoBo** (`begin_kobomatrix`, `begin_score`, `begin_rank`) y **Survey123** (`esri:*`): se
  detectan y se avisan, no se traducen. No hay un XLS KoBo real verificado todavía.

---

## 1. Anatomía de un XLSForm

### 1.1 Hojas

| Hoja | Dialecto | Contenido | Uso en la traducción |
|---|---|---|---|
| `survey` | todos | una fila por pregunta/grupo/meta; `begin/end group\|repeat` delimitan contenedores | fuente principal |
| `choices` | todos | `list_name`, `name`, `label[::idioma]`, columnas extra (filtros de cascada, `media::*`) | `options` o maestro de cascada |
| `settings` | todos | una fila (fila 1 = headers) | título, id, versión, idioma, PK (Smap) |
| `external_choices` | ODK/KoBo | igual que `choices`, para `select_one_external` | maestro |
| `entities` | ODK Central | `list_name`, `label`, `create_if`, … | detectar dialecto (Entities ≈ maestro) |
| `styles` | Smap/KID | `list name`, `value`, `color` (color en la consola web) | sin equivalente: aviso |
| `conditions` | Smap/KID | `question name`, `rule`, `value` (cálculo server-side) | sin equivalente directo: aviso (`review` si tiene filas) |

Cualquier otra hoja se ignora.

### 1.2 Normalización de headers (el script la hace sola; si traducís a mano, hacela igual)

- Minúsculas, `strip()`, espacios → `_` (Smap escribe `style list`, `list name`,
  `question name`). El sufijo después de `::` se conserva tal cual (`label::Español (es)`,
  `role::<rol>`, `body::accuracyThreshold`).
- Aliases (de `pyxform/aliases.py`): `relevance`→`relevant`, `calculate` (columna)→`calculation`,
  `read_only`→`readonly`, `count`/`jr:count`→`repeat_count`, `constraint message`→`constraint_message`,
  `required message`/`requiredMsg`→`required_message`, `caption`→`label`; en `choices`, `value`→`name`.
- Booleanos: `yes/true/true()/1` y `no/false/false()/0/vacío`. Cualquier otra cosa es una
  **expresión**.
- **Idioma explícito siempre:** si hay varias `label::X`, el orden es `--lang` →
  `settings.default_language` → la primera. Smap usa el header literal `label::language`.
- Filas totalmente vacías se saltan; filas con otras columnas pero sin `type` → aviso
  `W_ROW_WITHOUT_TYPE`.
- Celdas con fórmula de Excel se leen por su **valor cacheado** (`data_only=True`).

### 1.3 Columnas de `survey`

| Columna | Significado | Destino Dynamo |
|---|---|---|
| `type` | tipo + argumento (`select_one L`, `select_one L or_other`, `select_one_from_file f.csv`, `begin group`) | `type` (§3) |
| `name` | id del nodo, referenciable como `${name}` | `id = comp-<name en minúsculas>` |
| `label[::idioma]` | texto (admite `${x}`, Markdown, HTML en Smap) | `label` (sin interpolación, HTML quitado) |
| `hint` | ayuda | `helpText` |
| `guidance_hint` | ayuda extendida | descartada (aviso info) |
| `required` / `required_message` | `yes` o expresión / mensaje | `required` (§4.6) / `message` de la regla |
| `relevant` | visibilidad | `conditionalDisplay` (§4.3) |
| `constraint` / `constraint_message` | validación (`.` = la respuesta) | `textConfig`, `maxLength`, `minValue`, `blockingRules` (§4.5) |
| `calculation` | valor calculado | `calculation`/`conditional`/`info_text`/`age`/`number` count (§4.4) |
| `default` | valor inicial | `defaultToNow` o se pierde (§4.6) |
| `readonly` | `yes` o expresión | sin "solo lectura" genérico (§3.3) |
| `appearance` | widget | §3.2 |
| `parameters` | `start/end/step` (range), `value=/label=` (from_file), `max-pixels`, `rows` | §3 |
| `choice_filter` | filtro de opciones | `dataSource` con filtro (§5) |
| `repeat_count` | instancias del repeat | `repeaterMode` (§6) |
| `trigger` | recalcular cuando cambia `${x}` | descartado (Dynamo recalcula reactivo) |
| `media::*`, `image`, `audio`, `video` | medios del label | perdidos (aviso info) |
| `body::*`, `bind::*`, `instance::*`, `autoplay` | atributos crudos | perdidos (aviso info) |

Smap/KID agrega: `role::<rol>` (permisos por pregunta → Dynamo solo tiene acceso por form,
`forms_set_form_role`), `style list`, `display_name` (candidato a nombre de columna de maestro),
`server_calculation`, `pii` (insumo para consentimiento), tokens `pdf*` en `appearance` (layout
del PDF de Smap → insumo para `forms-pdf-builder`, no para el form).

### 1.4 Columnas de `settings`

| Columna | Destino |
|---|---|
| `form_title` | título del form (si falta: label del grupo raíz aplanado, o el nombre del archivo — el script lo deja en `suggestedTitle`) |
| `form_id`, `version` | trazabilidad; `form_id` también resuelve fuentes `linked_<ident>` dentro del lote |
| `default_language` | idioma elegido |
| `instance_name` | sin equivalente; si identifica el registro, candidato a `auto_id` o PK (aviso) |
| `key` + `key_policy` (Smap) | **PK lógica** → decisión `D_PK` (`forms_set_form_pk`, R10/R11). `key_policy` `none`/`append` ≈ sin PK |
| `data_survey=no` (Smap) | form solo de supervisión: aviso `review` |
| `role::<rol>` con expresión / `filter_group::<rol>` (Smap) | filtro de filas por rol: sin equivalente (aviso `review` si hay expresión) |
| resto (`style`, `public_key`, `search_local_data`, `my_reference_data`, `compress_pdf`, `turnstile`, …) | sin equivalente: un aviso info con la lista |

---

## 2. Detección de dialecto

Se acumula evidencia y gana el dialecto con más señales; la lista queda en
`model.source.dialectEvidence`.

| Señal | Dialecto |
|---|---|
| hojas `styles`/`conditions`; settings `key_policy`, `data_survey`, `oversight_survey`, `pulldata_repeat`, `search_local_data`, `my_reference_data`, `read_only_survey`, `compress_pdf`, `report_logo`, `role::*`, `filter_group::*`; survey `role::*`, `style list`, `server_calculation`, `display_name`, `pii`; tokens `pdf*`; fuentes `linked_s<n>_<n>`/`linked_self`; header `label::language` | `smap` (incluye KID: **no se distingue de Smap por el archivo**) |
| headers `$kuid`, `$autoname`, `$given_name`, `kobo--*`; tipos `begin_kobomatrix`/`begin_score`/`begin_rank` | `kobo` |
| headers `bind::esri:*` / `body::esri:*` | `survey123` (fuera de alcance) |
| hoja `entities` o columna `save_to` | `odk-central` |
| nada de lo anterior | `odk` |

Verificado contra un XLS Smap/KID real de un cliente: detecta `smap` con ~29 evidencias
(hojas `styles`+`conditions`, settings Smap, `role::`, `style list`, `pdfmapsource_mapbox`,
`label::language`).

---

## 3. Catálogo de tipos → componente

Destino: lista cerrada de **27 tipos en PROD** (`forms-dynamo` `src/types/formComponentTypes.ts`;
`barcode` no es uno de ellos, §3.1.1). Todo componente lleva `id, type, label, required` y puede
llevar `hidden, groupId, conditionalDisplay, helpText`. Convención de ids que usa el script (y que
conviene respetar a mano): `comp-<name>` en minúsculas, `group-<name>`.

### 3.1 Tabla

| XLSForm `type` | Dynamo | Nota / aviso |
|---|---|---|
| `text` | `text`; `textarea` si `appearance multiline` o `parameters rows>1` | |
| `text` + `appearance numbers` | `text` + `textConfig.pattern "^[0-9]*$"` (conserva ceros a la izquierda) | `D_TEXT_NUMBERS` (`--text-numbers number` → `number`) |
| `integer`, `decimal` | `number` | constraint `. >= n` → `minValue` |
| `range` | `number` + `minValue=start` + blockingRule `greater-than end` | `step` y el widget se pierden (`review`) |
| `date` | `date` + `dateFormat` (`D_DATE_FORMAT`, default `DD/MM/YYYY`) | `month-year`/`year` → aviso (Dynamo guarda fecha completa) |
| `time` | `time` | |
| `dateTime` | `date` `comp-<n>-fecha` + `time` `comp-<n>-hora` (ambos con el mismo `required`/visibilidad; `defaultToNow` si `default` es `now()`/`today()`) | `D_DATETIME` (`--datetime date` → solo fecha) |
| `select_one L` | `radio` si ≤ `radio_max` (6) opciones y sin `minimal/autocomplete/search/quick`; si no, `select` (`selectionType:"single"`) | `D_SELECT_WIDGET`: se uniforma por lista |
| `select_multiple L` | `checkbox` (`selectionType:"multiple"`) | guarda **array** |
| `select_one L or_other` | radio/select + opción `{label:"Otro", value:"other"}` + `text` `comp-<n>-otro` visible con `equals other` | |
| `select_*` + `appearance search('src', …)` | `select`/`checkbox` con `dataSource` sobre el maestro de `src` | §5 |
| `select_one_from_file f.csv` (`parameters value=… label=…`) | `select`/`checkbox` con `dataSource` | §5 |
| `select_one_external L` | `select` con `dataSource` (maestro desde `external_choices`) | §5 |
| `rank L` | — | `blocker`: alternativa N `select` "Posición 1..N" a mano |
| `geopoint` | `location` | sin configuración en el schema del builder: el umbral de precisión es 100 m por defecto y no hay geocerca; `body::accuracyThreshold` se pierde. El renderer lee un `options` de ubicación que el editor del builder no ofrece y el MCP no valida: no lo uses. `georeference` (geocerca contra un maestro) es **[SOLO fase 1.2 — NO disponible en PROD al 2026-10-12]**; lo que `forms-builder` §3.13.2 documenta sobre eso no está en `main` |
| `geotrace`, `geoshape`, `geocompound` (Smap) | — | `blocker`: alternativa `location` + `file_single` (KML/GeoJSON) |
| `image` | `image_single` (`maxImages:1`); `appearance new/new-front/selfie` → `cameraOnly:true` | `annotate`/`draw` → se pierde el dibujo (`review`) |
| `image` + `appearance signature` | `signature` | |
| `file` | `file_single` (`maxFiles:1`) | si agregás `acceptedFileTypes`, son **extensiones con punto** (`[".pdf"]`), no MIME |
| `audio`, `video`, `background-audio` | — | los contenedores de adjuntos no aceptan audio/video (`blocker` si es obligatorio) |
| `barcode` | `text` (default). `qr` modo `read` solo si lo que se escanea es un **QR** cuyo texto exacto existe en una columna de un maestro | `D_BARCODE` (`text` · `qr_read`), §3.1.1. En PROD no existe un tipo `barcode`: un código de barras 1D no se puede escanear. El `barcode` nativo es **[SOLO fase 1.2 — NO disponible en PROD al 2026-10-12]**, §3.1.2 |
| `note` | `info_text` con `content`; con `${x}` → `dynamicContent` (`form_component`, `operation:"value"`) | lookups: §5.4 |
| `acknowledge` / `trigger` | `checkbox` de una opción `{label:"Confirmo", value:"OK"}` | `D_ACK` (`link_required` a mano si el "acepto" es abrir un enlace) |
| `calculate` | según la expresión (§4.4) o se descarta si nadie lo usa | |
| `hidden` | `conditional` oculto con el valor constante, o se descarta | |
| `begin/end group` | `FormGroup` (`startExpanded:true`) | §6 |
| `begin/end repeat` | `FormGroup` `isRepeater:true` | §6 |
| `start`, `end`, `today`, `deviceid`, `username`, `email`, `phonenumber`, `simserial`, `subscriberid`, `audit`, `start-geopoint` | se descartan | la plataforma ya guarda fecha, usuario y versión (`W_META_DROPPED` info) |
| `xml-external`, `csv-external` | no es pregunta: declara una fuente externa | §5 |
| `child_form`, `parent_form` (Smap) | — | flujo entre forms → plantilla de tarea (`forms-builder`, plantillas de tarea); fuerza nivel D |
| KoBo `begin_kobomatrix`/`begin_score`/`begin_rank` | — | `blocker`; matriz = un grupo con un componente por columna, a mano |

### 3.1.1 `barcode` → `D_BARCODE` (`text` o `qr` en modo `read`)

En producción DynamoForms **no tiene** tipo `barcode` ni lectura de códigos de barras 1D: la lista
cerrada sigue siendo de 27 tipos (`src/types/formComponentTypes.ts`) y el único lector es el `qr` en
modo `read`, que decodifica **solo QR** (librería `jsqr`) y hace match **exacto de texto** contra la
columna `matchField` de un maestro. En ODK/KoBo/Smap, en cambio, `barcode` lee QR **y** códigos de
barras 1D (Code 128, Code 39, EAN-13/8, UPC-A, ITF). Un `type: "barcode"` se guarda en silencio (el
MCP no valida tipos) y el formulario muestra «Tipo de componente no soportado: barcode».

El papel que juega el código lo decide el dueño del formulario (`D_BARCODE`); el agente lo propone con
esta tabla y verifica la respuesta contra el formulario fuente:

| Papel del código en el XLSForm | Se traduce a |
|---|---|
| Se escanea un **QR** para identificar un elemento de una lista (la respuesta alimenta un `pulldata`/`search()`/`select_*_from_file`/`choice_filter`, o la hoja de la lista existe) | `qr` con `qrConfig {mode:"read", resourceId, matchField, idField}` contra el maestro (§5.2). Se guarda el texto escaneado; el id heredado va en `<id>__match_id` (filtrá otros recursos por esa clave, no por el escaneo). Un escaneo sin match **no se guarda**: el campo nunca registra un código que no esté en el maestro. Offline exige el maestro precacheado. El match obligatorio (`required`) lo valida solo el navegador |
| Se escanea un **código de barras 1D** (Code 128, EAN, UPC, ITF) | `text` (se digita o se pega). Si tiene que existir en un maestro: `select` con `dataSource` sobre el maestro, o `text` + `membershipRules` (§4.5) |
| El formulario **es** la lista (alta de activos con el código ya impreso, que otros formularios buscan después) | `text` con el código como PK del maestro (`forms_set_form_pk`; `pk_conflict_mode: "reject_unless_edit"` si no se puede repetir → P0007). `qr` en modo `generate` **no** sirve: inventa su propio token `<namespace>:<uuid>` |
| Solo evidencia (nadie lo cruza ni exige unicidad, p. ej. un serial anotado) | `text`, y se registra como decisión abierta para el dueño |

**Reglas al traducir:**
1. **El maestro se construye antes que el formulario que lo lee.** Entra al grafo de dependencias
   (§5.5) como cualquier otra fuente: sin maestro creado no hay `resourceId` y el campo no matchea.
2. **`required` se traduce igual**, pero en modo `read` exige un match, no solo un escaneo.
3. **Los avisos del traductor** (`W_TYPE_DOWNGRADED`, severidad `review`) se resuelven cuando el dueño
   contestó la tabla; si no contestó, el campo queda como `text` y el aviso sigue abierto.

**Estado del script:** `xlsform_translate.py` emite `text` + `D_BARCODE` + `W_TYPE_DOWNGRADED`
(`review`); `qr_read` se aplica a mano con el dueño y necesita el maestro creado antes (§5.5). El
borrador sigue siendo válido mientras tanto, solo pierde el escaneo. El valor `qr_read` de la política
`barcode` está en el catálogo de decisiones, pero el script no lo aplica.

Ejemplo (forma de `qrConfig` que usa el renderer; nombres sintéticos):
```json
{
  "id": "comp-puesto", "type": "qr", "label": "Código QR del puesto", "required": true,
  "qrConfig": {
    "mode": "read",
    "resourceId": "<uuid-del-shared_resource-puestos>",
    "matchField": "qr_value", "idField": "puesto_id"
  }
}
```
Los códigos `P0011`–`P0013` están reservados en `forms-dynamo` y hoy no los emite nada. Cuando la
fase 1.2 llegue a `main` esta sección se reescribe; §3.1.2 documenta lo que trae.

### 3.1.2 [SOLO fase 1.2 — NO disponible en PROD al 2026-10-12] `barcode` nativo, `masterSource` y `uniqueCode`

> **No uses esta sección para un form de producción.** Describe lo que vive en la rama
> `feature/fase-1-2-integracion` de `forms-dynamo` (tipo `barcode`, `qrConfig`/`barcodeConfig`
> ampliados, lectura revalidada en el servidor, códigos `P0011`–`P0013`), que **no está en `main`**:
> en PROD un `type: "barcode"` se guarda en silencio y el formulario muestra «Tipo de componente no
> soportado». Hasta que llegue a `main`, traducí según §3.1.1.

La rama de la fase 1.2 agrega el tipo **`barcode`** y hace que el `qr` lea y capture códigos de
terceros. Con ella, un `barcode` de XLSForm ya no se degradaría a `text`: se traduciría al componente
nativo, y **qué configuración lleva depende de qué papel juega ese código**. La decisión es del dueño
del formulario (`D_BARCODE`); el agente la propone con esta tabla y verifica la respuesta contra el
formulario fuente. La config completa y los códigos de error están en `forms-builder` §3.13.1.

> **Estado del script:** `xlsform_translate.py` emite `text` para `barcode` y registra `D_BARCODE` + el
> aviso `W_TYPE_DOWNGRADED`. El script NO elige entre las opciones de abajo: cuando la fase 1.2 esté en
> `main`, tomá la decisión y reemplazá el componente del borrador **a mano** (el borrador sigue siendo
> válido mientras tanto, solo pierde el escaneo). Mientras no se actualice, la política `barcode` de
> `policy.json` solo admite `text` y `qr_read`, no los valores de esta sección.

**Paso 1 — ¿qué simbología escanea la pregunta?** En ODK/KoBo/Smap, `barcode` lee QR **y** códigos
de barras 1D. En DynamoForms son dos tipos. Preguntá (o mirá un ejemplo real): si lo que se escanea
es un **QR**, usá `qr`; si es una **barra** (Code 128, Code 39, EAN-13/8, UPC-A, ITF), usá `barcode`.
Si el XLSForm no lo dice, `formats` se deja ausente (acepta los 6 formatos).

**Paso 2 — ¿qué papel juega el código?**

| Papel en el formulario fuente | Señales en el XLSForm | Se traduce a |
|---|---|---|
| **Lectura contra una lista**: el código se escanea para identificar un elemento que ya existe (equipo, producto, persona) | La respuesta alimenta un `pulldata`/`search()`/`select_*_from_file`/`choice_filter` que trae datos del elemento; o la hoja de la lista existe | `barcode` (o `qr`) con `mode: "read"`, `resourceId` del **maestro** (§5.2: form maestro + `shared_resource`), `matchField` = columna del código, `idField` = un `auto_id` del maestro, `displayFields` = 1 o 2 columnas descriptivas |
| **El formulario ES la lista**: el código se escanea para dar de alta el elemento y otros formularios lo buscan después | El formulario registra el elemento (inventario, alta de activos) y el código es uno de sus atributos; otros XLSForms lo consumen | `barcode` (o `qr`) con `mode: "generate"` (nombre heredado: significa «maestro»), `masterSource: "capture"` (el código ya viene impreso), `uniqueCode: true`, y PK `auto_id` en el form |
| **El código lo inventa el formulario** (raro en XLSForm) | Se genera un `uuid()`/`once(...)` y se muestra | `masterSource: "generate"` (o `"generate_or_capture"` si a veces ya existe) con `uniqueCode: true` |
| **Solo evidencia**: se guarda el valor escaneado, nadie lo cruza ni exige unicidad (p. ej. un serial anotado) | Ninguna expresión ni hoja lo usa | **Sin decisión del SDD**: dejalo como `text` (lo que emite el script hoy) y registralo como decisión abierta para el dueño. No lo conviertas en maestro: `uniqueCode` obligaría a que no se repita y el formulario fuente no lo exigía |

**Reglas al traducir:**
1. **El maestro se construye antes que el formulario que lo lee.** Entra al grafo de dependencias
   (§5.5) como cualquier otra fuente: el formulario de lectura va después. Sin maestro creado no hay
   `resourceId` y el campo no valida.
2. **`required` se traduce igual** (`required: true` en `read` exige que haya match, no solo un escaneo).
3. **Un `barcode` repetido en `repeat`** se traduce a `read` dentro del repetidor (arreglos alineados por
   índice); un `barcode` **maestro** no puede ir en un repetidor (se rechaza con `22023`).
4. **No migres datos viejos como lecturas.** Los valores históricos de un `barcode` entran como `text`
   plano o se cargan al maestro; el servidor rechaza con `P0012` toda lectura nueva que no venga de la
   app (una carga masiva o una migración no pueden fabricar lecturas).
5. **Avisos del traductor** (`W_TYPE_DOWNGRADED`, severidad `review`) se resuelven cuando el dueño
   contestó el paso 2; si no contestó, el campo queda como `text` y el aviso sigue abierto.

**Ejemplo** (verificado contra la rama de la fase 1.2, no contra PROD: lectura de un equipo por
código de barras, contra el maestro `equipos`; `validateScanConfig` no devuelve errores ni avisos):
```json
{
  "id": "comp-codigo-equipo", "type": "barcode", "label": "Código del equipo", "required": true,
  "barcodeConfig": {
    "mode": "read",
    "resourceId": "<uuid-del-shared_resource-equipos>",
    "matchField": "codigo", "idField": "equipo_id", "displayFields": ["nombre"],
    "formats": ["code_128", "ean_13"]
  }
}
```

### 3.2 Appearances

| Appearance | Efecto |
|---|---|
| `minimal`, `autocomplete`, `search`, `quick` | select → `select` |
| `likert`, `horizontal*`, `columns*`, `label`, `list-nolabel`, `compact` | layout: no se traduce (sigue radio/checkbox) |
| `multiline` | `textarea` |
| `numbers` | §3.1 |
| `url` | perdido (info) |
| `new`, `new-front`, `selfie` | `cameraOnly:true` |
| `signature` / `annotate` / `draw` | §3.1 |
| `hidden` (Smap) | `hidden:true` |
| `phoneonly` (Smap: no se guarda) | aviso `review` |
| `field-list`, `table-list`, `no-collapse` | layout: perdido |
| `pdf*` (Smap) | perdido en el form; insumo para `forms-pdf-builder` |

### 3.3 `readonly`

No existe "solo lectura" genérico para un campo de captura.
- En `note`/`calculate`: se ignora (ya no es editable).
- En un campo con `calculation`: el campo es derivado (§4.4).
- En un campo de captura **sin** cálculo ni default: casi siempre es un **error del XLS** →
  decisión `D_READONLY_CAPTURE` (`ignore` = se deja editable, `hidden` = se oculta). Si de
  verdad no debe editarse: heredado de una plantilla de tarea (`isEditable:false`; con
  `enforce_inheritance` si tiene que valer en el servidor, §5.6) o `systemManaged`
  (`forms-builder`, lógica condicional).

### 3.4 Opciones (`choices`)

- `options: [{label, value}]`. **`value` es una política por cliente** (`D_OPTION_VALUE`):
  - `name` (default): lo que guardan ODK Central y KoBo; ideal sin histórico.
  - `label`: **KID devuelve el label** de la opción en `/api/v1/data`, no el name. Si después se
    va a cargar histórico de KID con `forms-legacy-migration`, `label` evita traducir valores.
  - `slug`: `slug(label)` con `_`.
  Las comparaciones de `relevant`/`required`/`constraint` contra opciones se traducen con la
  misma política (con `label`, `${x} = 'si'` → `equals "Sí"`).
- `name` duplicado en una lista → aviso (y sufijo `_2` si el value colisiona).
- Lista de **una fila cuyo `name`/`label` son nombres de columna** (patrón Smap `search()`:
  `name=label=Documento_key`) → no son opciones: son `valueField`/`labelField` del `dataSource`.
- `media::image` en opciones → perdido (info).

---

## 4. Expresiones

### 4.1 Gramática que entiende el script

Subconjunto XPath 1.0 de ODK: números, strings `'…'`/`"…"`, `${name}`, `.`, `..`, rutas
`/a/b`, `instance('x')/root/item[pred]/col`, `#{col}` (Smap), funciones (`count-selected`,
`jr:choice-name`, …), operadores `or and = != < <= > >= + - * div mod`, unario `-`, paréntesis.
Precedencia: `or` < `and` < `= !=` < `< <= > >=` < `+ -` < `* div mod` < unario. **Lo que no
parsea** queda como `W_EXPR_UNPARSED` (`blocker` si es lógica) con el texto crudo; jamás se
traduce "parecido".

Semántica ODK que importa: `regex()` es match **completo**; vacío no es 0 en aritmética;
`selected(lista, v)` es pertenencia exacta; `int()` trunca.

### 4.2 Contrato destino (qué sabe evaluar Dynamo)

| Lugar | Forma | Operadores |
|---|---|---|
| `conditionalDisplay` (campo o grupo) y `blockingRules[]` | `{conditions:[{controlledBy, showWhen, value}], conditionsLogic:"AND"\|"OR"}` — **plano**, sin anidar | `equals not-equals contains not-contains not-empty is-empty greater-than less-than all-selected not-all-selected` |
| `conditional.branches[].condition` | `{fieldId, operator, compareValue}`; primera rama que matchea gana; `defaultValue` | `equals not-equals contains not-empty greater-than less-than gte lte in` (**orden solo numérico**: una fecha nunca matchea) |
| `calculation` | `{operation, operands[{type:"field",fieldId}\|{type:"static",value}], decimalPlaces?, diffUnit?}` | `add subtract multiply divide datediff timediff` |
| `dataSource.filters[]` | `{field, operator, source:"static"\|"dynamic", value?\|dependsOn?, logic?}` | `eq neq array_contains is_empty is_not_empty` |
| `dynamicContent.dataSources[].operation` | — | `count list first last max min value label` |

Controladores elegibles en `conditionalDisplay`: `select radio checkbox text textarea number
currency email phone user role date time calculation conditional info_text(con dynamicContent)
age`. `role` no puede controlar una rama de `conditional`.

Semántica que cambia traducciones: sobre un checkbox, `equals` = "la selección **incluye** v";
`contains` = **subcadena** sin mayúsculas (`'si'` matchea `'sinsentido'`). Con controlador vacío,
`not-equals`/`not-contains` dan verdadero en `conditionalDisplay`. Un `calculation` trata un
operando oculto por `conditionalDisplay` como 0.

### 4.3 `relevant` → `conditionalDisplay`

| XPath | Condición |
|---|---|
| `${x} = 'v'` | `equals v` (v pasa por `D_OPTION_VALUE` si x es lista) |
| `${x} != 'v'` | `not-equals v` |
| `selected(${x}, 'v')` | **`equals v`** (nunca `contains`) |
| `not(selected(${x}, 'v'))` | `not-equals v` |
| `${x} = ''`, `string-length(${x}) = 0`, `count-selected(${x}) = 0` | `is-empty` |
| `${x} != ''`, `string-length(${x}) > 0`, `boolean(${x})`, `${x}` solo, `count-selected(${x}) > 0` | `not-empty` |
| `count-selected(${x}) = <nº de opciones>` | `all-selected` |
| `${x} > n` / `${x} < n` | `greater-than n` / `less-than n` |
| `${x} >= n` / `${x} <= n` con `x` entero | `greater-than n-1` / `less-than n+1` (aviso `review`) |
| `${x} >= n` decimal | flag compilado con `gte` (§4.3.1) |
| `A and B and C` / `A or B or C` (átomos de esta tabla) | lista + `conditionsLogic` |
| mezcla `(A or B) and C`, negaciones de compuestos | flags compilados (§4.3.1) |
| `${x} = ${y}` (campo contra campo) | **sin equivalente** (`blocker`) |
| `position(..)`, `indexed-repeat(...)` | **sin equivalente** (`blocker`, nivel D) |
| `today() > ${f}` | sin controlador "hoy": `calculation datediff` contra un `date` oculto `defaultToNow` y comparar el número |
| `pulldata(...) = 'v'` | §5.4 (lookup oculto + `conditional`) |

`relevant` de un grupo → `FormGroup.conditionalDisplay`. Si el `relevant` no tiene equivalente,
el elemento **queda siempre visible** y el aviso lo dice (`blocker`): nunca se descarta el campo.

**Valor de un campo no relevante.** ODK no guarda el valor de una pregunta no relevante. El
navegador de Dynamo hace algo parecido al enviar: quita de `response_data` los campos ocultos por
`conditionalDisplay`, salvo la PK, los `info_text` (tienen su propia regla, §5.4) y **los que están
dentro de un repetidor** (esos viajan con su valor); un `hidden: true` explícito no cuenta como
oculto. Un envío por MCP/API/M2M **no quita nada**. Para que la limpieza valga para todos los
escritores, agregá `clearWhenHidden: true` al campo: el servidor quita la clave y lo audita. Solo
vale sobre un campo de captura con `conditionalDisplay` **propio** (el del grupo no alcanza), que no
sea `info_text` ni derivado, que no sea la PK y que no esté dentro de un repetidor. El script no lo
emite: decidilo con el dueño, sobre todo si después se cargan datos por API.

#### 4.3.1 Flags compilados

Una fórmula booleana no plana sobre átomos expresables se compila a `conditional` ocultos
(`hidden:true`, `outputType:"string"`, valores `"1"`/`"0"`), emitidos **antes** del consumidor;
el consumidor queda con `equals "1"` contra el flag raíz. `OR(A,B)` = ramas `A→"1"`, `B→"1"`,
default `"0"`; `AND(A,B)` = ramas `¬A→"0"`, `¬B→"0"`, default `"1"`; subfórmulas → flags
intermedios. Ids `comp-flag-<campo>-<n>`. Ejemplo **verificado** (salida del script para
`relevant: (${tiene_vehiculo} = 'si' or ${edad_txt} > 60) and ${placa} != ''`):

```json
{"id": "comp-flag-compuesto-1", "type": "conditional", "label": "(interno) visibilidad de compuesto", "required": false, "hidden": true,
 "conditional": {"branches": [
   {"id": "comp-flag-compuesto-1-b1", "condition": {"fieldId": "comp-tiene_vehiculo", "operator": "equals", "compareValue": "si"}, "value": {"type": "static", "staticValue": "1"}},
   {"id": "comp-flag-compuesto-1-b2", "condition": {"fieldId": "comp-edad_txt", "operator": "greater-than", "compareValue": "60"}, "value": {"type": "static", "staticValue": "1"}}],
  "defaultValue": {"type": "static", "staticValue": "0"}, "outputType": "string"}}
```
(+ `comp-flag-compuesto-2` = `placa not-empty`, `comp-flag-compuesto-3` = AND de los dos, y el
campo con `{"controlledBy": "comp-flag-compuesto-3", "showWhen": "equals", "value": "1"}`.)

Límites: una rama cuyo controlador está oculto por `conditionalDisplay` se **saltea** (no se
evalúa como vacío); a un flag nunca le pongas `conditionalDisplay` propio (si no se cumple, no
se guarda); las cadenas de >1 nivel avisan `W_DERIVED_CHAIN` → **probar con un envío real**.

### 4.4 `calculation` / `calculate`

| Patrón | Dynamo |
|---|---|
| `today()` / `now()` / `once(now())` | `date` oculto `defaultToNow` (si alguien lo usa; si no, se descarta: la plataforma guarda la fecha de envío) |
| `${a} + ${b}` (`-`, `*`, `div`; cadenas del mismo operador) | `calculation add/subtract/multiply/divide` |
| árbol `(${a} + 1) * 2` | cadena de `calculation` intermedias `comp-<n>-calc-<k>` (aviso `review`) |
| `round(expr, n)` / `int(expr)` | `decimalPlaces: n` / `0` (int **trunca** en ODK; Dynamo redondea → `review`) |
| `${b} - ${a}` sobre fechas, `decimal-date-time(...)` | `calculation datediff` operands `[a, b]` (resultado `b − a`, `diffUnit:"days"`) |
| `today() - ${a}` | `datediff` contra un `date` oculto `comp-<n>-hoy` `defaultToNow` (fecha de **apertura**, no de envío → `review`) |
| `int((today() - ${nac}) div 365.25)` y variantes (`365`, `365.2425`, `floor`, `round(…,0)`) | `age {birthDateFieldId, referenceDate:{source:"submission"}}` |
| `if(c, x, y)` (anidable en el `else`) | `conditional`: una rama por `if`; `c` átomo (o flag), `x`/`y` literal o `${campo}` (`value.type:"field"`); `outputType` number si todo es numérico |
| `coalesce(${a}, ${b})` | `conditional`: rama `a not-empty → field a`, default `field b` |
| `concat(...)`, `join(sep, ...)` | `info_text` oculto con `template` y fuentes `form_component` (aviso: oculto solo persiste si alimenta un derivado, es PK o columna de maestro — R5/R14 de `forms-builder`). Poné `dynamicContent.emptyPlaceholderBehavior: "empty"`: por defecto un placeholder sin dato se escribe «Sin datos», mientras que en ODK un operando vacío aporta cadena vacía y el resto se concatena igual (`concat('a', '-', '')` da `a-`). Si el `concat` es la llave (`settings.key` de Smap → PK compuesta), «Sin datos» ensucia la PK. La clave rige para fuentes `form_component`, como las del `concat` (un lookup a `shared_resource` sin dato da siempre «Sin datos»). El script no la emite |
| `jr:choice-name(${x}, '${x}')` | `info_text` con `dynamicContent` `{sourceType:"form_component", componentId, operation:"label"}` |
| `count-selected(${x})` | `number` `numberConfig {mode:"count", countSourceComponentId}` — **lo calcula solo el navegador**: no es derivado, el servidor no lo recalcula y un envío por MCP/API/carga guarda lo que mandes. Si un derivado o una regla depende del conteo, dejalo anotado como `review` |
| `calculate` **dentro** de un `repeat` (por instancia: `${cant} * ${precio}` del mismo repeat) | `calculation`/`conditional`/`age` con el `groupId` del repetidor: el servidor guarda un **array** (un valor por instancia) y lee los operandos del mismo repetidor por índice |
| `sum(${campo_del_repeat})` fuera del repeat | `calculation add` con el operando dentro del repetidor. Un operando de repetidor leído desde fuera **siempre se suma** (en `add`, `subtract`, `multiply` y `divide`; en `datediff`/`timediff` se toma la instancia `[0]`) y se saltan las instancias ocultas. Es la única agregación: `max`, `min` o promedio sobre un repeat no tienen equivalente (`blocker`) |
| `count(${rep})` (número de instancias) | no hay operación de conteo. Si el repeat es `dynamic`, usá su controlador (`repeaterCountFieldId`). Un `number` `mode:"count"` sobre un campo del repetidor cuenta el largo del array, pero solo en el navegador. Alternativa server-side **no verificada**: un `calculation add` oculto dentro del repetidor con operando estático `1`, más un `calculation add` fuera que lo suma (es una cadena de 2 niveles: probalo con un envío real, §14) |
| literal constante | `conditional` sin ramas con `defaultValue` estático (`review`; `branches: []` es válido: la validación lo acepta y el motor devuelve `defaultValue`) |
| `pulldata(...)` | §5.4 |
| `mod`, `pow`, `sqrt`, `abs`, trig, `substr`, `translate`, `string-length` como valor, `format-date`, `random`, `uuid`, `indexed-repeat`, `position` | **sin equivalente** (`blocker`) |
| calculate que nadie referencia | se descarta (`W_UNUSED_CALCULATE` info) |

Un `calculation` sobre un campo de captura (no `calculate`) pierde el recálculo (`review`).

### 4.5 `constraint` (+ `constraint_message`)

Primero se extrae lo que tiene validación nativa; el resto se vuelve una `blockingRule` con la
**negación** de la constraint (bloquea cuando NO se cumple), `message = constraint_message`.

| Patrón | Dynamo |
|---|---|
| `regex(., 'p')` en `text` | `textConfig {presetId:"custom", pattern:"^(?:p)$", validationMessage}` — la **anclamos nosotros** (Dynamo hace `new RegExp(p).test(v)` sin anclar). **El pattern solo pinta un aviso bajo el campo: el navegador NO bloquea el envío**; el servidor tiene la regla P0015 detrás del interruptor `pattern_enforcement`, que nace apagado (§0.3) → aviso `W_PATTERN_NOT_ENFORCED` (`review`); si la validación es obligatoria es una **decisión con el dueño** (no hay operador regex en `blockingRules`). Con `pattern_enforcement` encendido el servidor evalúa el mismo patrón con `~` de Postgres (sin anclar, igual que el navegador) y lo da por cumplido si tiene `\b`, `\B`, `\k` o si Postgres no lo compila (grupos con nombre, `\p{…}`): evitá esas construcciones si la validación tiene que valer en el servidor. Una regex que no compila la rechaza el MCP (`TEXT_PATTERN_INVALID`); si llega por otra vía, el campo queda sin validar con un aviso de configuración. El script la compila y no la emite (`W_REGEX_DIALECT` blocker); avisa sintaxis no-JS (`(?i)`, `\p{…}`, lookbehind). En `textarea` no hay `textConfig` (el renderer lo ignora): queda sin traducir |
| `string-length(.) <= n` / `< n` | `maxLength: n` / `n-1` |
| `string-length(.) = n` / `>= n` (solo `text`) | `pattern "^.{n}$"` / `"^.{n,}$"` (mismo límite que el pattern de arriba: el navegador avisa y no bloquea → `W_PATTERN_NOT_ENFORCED`) |
| `. >= n` (number) | `minValue: n` (`. > n` entero → `n+1`) |
| `. <= n` | blockingRule `[x greater-than n]` (no existe `maxValue`) |
| `. >= a and . <= b` | `minValue a` + blockingRule `[x greater-than b]` |
| `not(selected(., 'a') and selected(., 'b'))` | blockingRule `[x equals a, x equals b]` AND |
| `. != 'v'` | blockingRule `[x equals v]` |
| `. >= ${y}` (campo contra campo) | **sin equivalente** (`blocker`; a mano: `calculation subtract/datediff` + regla sobre su resultado) |
| `pulldata('src','k','k', .) != ''`, `count(instance('src')/root/item[k = current()/.]) > 0` (el valor tiene que existir en la lista) | **`membershipRules`** (raíz del schema; el servidor la valida en todo envío humano, MCP/API incluido): `{id, label: <constraint_message>, when?, resource_id: <maestro>, tuple: [{column: <columna del column_mapping del maestro>, field_id: "comp-x"}], filters?}`. Es fail-closed: si un campo de la tupla está vacío, el envío se rechaza (22023). Si el campo es opcional, poné `when` con `not-empty`. Solo admite campos planos (fuera de un repetidor) de tipo `text textarea number currency date time email phone select radio qr calculation conditional auto_id user role age`. No corre en cascadas ni en reglas programadas. Se agrega a mano después del script (§10) |
| `choice_filter` cuya combinación padre-hijo tiene que ser válida también en el servidor | `membershipRules` con la tupla `[{column:<col de filtro>, field_id: padre}, {column:<col de valor>, field_id: hijo}]` sobre el maestro de la cascada (P0014 no valida componentes con `dataSource`) |
| La llave del registro no puede repetirse (`pulldata('linked_self', …, .) = ''`) | PK con `pk_conflict_mode: "reject_unless_edit"` (`forms_set_form_pk`; P0007 `PK_CONFLICT`, `pk_conflict_message` = `constraint_message`) |
| La llave no puede estar ya registrada en otro form | regla de cascada guarda: `forms_set_cascade_rule` con `on_match: "reject"`, `when: {"always": true}` (o una condición real: un `when` vacío da 22023), `link: {target_field_id, source: "logical_pk"}` apuntando a la llave y, si hace falta, `target_filter`. Si encuentra al menos una fila, rechaza el guardado del origen con 22023. Creala con `enabled: false` y probala con `forms_preview_cascade` antes de habilitarla |

Toda `blockingRule` lleva aviso `W_CONSTRAINT_CLIENT_ONLY`: valida solo en el navegador y un
controlador oculto no bloquea. Si la regla tiene que valer también en el servidor, las tres últimas
filas de arriba (`membershipRules`, PK `reject_unless_edit`, cascada guarda) son el equivalente.

Ejemplo de `membershipRules` (estructura que acepta `validateMembershipRules` de `forms-dynamo`;
nombres sintéticos): el municipio digitado tiene que existir en el maestro `municipios`, y solo se
exige cuando el campo trae valor.
```json
"membershipRules": [{
  "id": "municipio-existe",
  "label": "El municipio no está en la lista",
  "when": {"conditions": [{"controlledBy": "comp-municipio", "showWhen": "not-empty"}], "conditionsLogic": "AND"},
  "resource_id": "<uuid-del-shared_resource-municipios>",
  "tuple": [{"column": "municipio", "field_id": "comp-municipio"}]
}]
```

### 4.6 `required`, `default`, `choice_filter`, `repeat_count`

- **`required: yes`** → `required:true`. **Expresión igual al `relevant`** → `required:true` +
  `conditionalDisplay` (un campo oculto no se valida). **Otra expresión** → `required:false` +
  blockingRule `[cond AND x is-empty]` con `message = required_message` (`review`). Sin regla,
  `required_message` se pierde (info).
- **`default`**: `today()`/`now()` → `defaultToNow`; literal → se pierde (`D_DEFAULT_STATIC`,
  `review`); `${x}` → se pierde (herencia de tarea o derivado, a mano).
- **`choice_filter`** → §5.3. **`repeat_count`** → §6.

---

## 5. Referencias externas

### 5.1 Formas de "leer datos ajenos"

| Forma | Sintaxis | Fuente |
|---|---|---|
| `pulldata` 4 args | `pulldata('src','col','keycol', ${k})` | CSV adjunto, otro form Smap (`linked_s<proj>_<id>`), `linked_self` |
| `pulldata` 3 args (Smap) | `pulldata('src','col', "#{c} = ${x}")` | idem |
| `pulldata` 5/6 args (Smap) | `…, index` (`count list min max` / posición) / `…, 'matches'…` | idem |
| `search()` (appearance) | `search('src')`, `search('src','matches','col',${v})`, 6 args = doble filtro | CSV o linked |
| `select_one_from_file f.csv` | `parameters value=… label=…` | CSV/XML/GeoJSON adjunto |
| `select_one_external L` | hoja `external_choices` + `choice_filter` | `itemsets.csv` |
| `choice_filter` sobre lista estática | `col = ${padre}` | la propia hoja `choices` |

### 5.2 Regla: una sola forma en Dynamo — form maestro + shared_resource

DynamoForms no tiene CSV adjuntos. **Cada fuente distinta del lote = un form maestro + su
shared_resource.** El script normaliza cada fuente a un `sourceId`:

| Fuente | `sourceId` |
|---|---|
| CSV (`'personal.csv'`, `'personal'`) | `csv:personal` |
| `linked_s10_20` | `linked:s10_20` (se resuelve a un form del lote si su `settings.form_id` es `s10_20`) |
| `linked_self` | `linked:self` |
| lista estática con `choice_filter` | `choices:<slug-form>:<lista>` |
| `select_one_external L` | `external_choices:<slug-form>:<lista>` |

Y emite el consumidor con **placeholders** que no inventan nada:
`"resourceId": "<pendiente:recurso:csv:personal>"`, `"valueField": "<pendiente:columna:csv:personal#Documento_key>"`.
Se resuelven con `--sources` (§9.3).

**Nombres de columna (R12 de `forms-builder`):** en Dynamo, la columna del shared_resource sale
del **label** del componente del maestro, no del header del CSV. El script propone un candidato
(header sin el sufijo `_key` — convención ODK de columnas indexadas — en snake_case:
`Documento_key` → `documento`) pero **la verdad es `column_mapping`** del shared_resource real.
`valueField` nunca es `"id"` (esa columna no está disponible y el select queda sin opciones).

### 5.3 Consumidores

| XLSForm | Dynamo |
|---|---|
| `search('src')` | `select` con `dataSource {type:"shared_resource", resourceId, valueField:<col name del placeholder>, labelField:<col label del placeholder>}` |
| `search('src','matches','col',${v})` | + `dynamicFilter {dependsOn:"comp-v", field:<col>}` (literal → `staticFilter`) |
| `search()` con dos filtros | + `filters[]` (`operator:"eq"`, `source:"dynamic"`, `logic:"AND"`) |
| `search()` con `contains/startswith/endswith/eval/in` | **sin equivalente** (`blocker`) |
| `choice_filter: col = ${p}` sobre lista estática, `--cascade master` (default) | `select` con `dataSource` sobre el maestro `choices:<form>:<lista>` (columnas `name`, `label` + las de filtro) + `dynamicFilter {dependsOn:"comp-p", field:<col>}`; nivel forzado C |
| ídem con `--cascade split` y padre estático de ≤3 opciones | un radio por valor del padre (`comp-<n>-<valor>`), cada uno con sus opciones y `equals <valor>` del padre; `${n}` queda ambiguo para otras referencias |
| `choice_filter: a = ${p} and b = ${q}` | `filters[]` con dos condiciones |
| `choice_filter: selected(${p}, col)` | **sin equivalente** (semántica invertida respecto de `array-contains`) |

Ojo con `D_OPTION_VALUE=label` y cascadas: el padre guarda labels pero la columna de filtro del
maestro trae names → alinear al crear el maestro (el script avisa).

### 5.4 `pulldata` + `note` → un `info_text` (fusión)

Todos los `pulldata` con la misma `(fuente, columna llave, ${llave})` que se muestran en `note`s
del mismo grupo y con la misma visibilidad se colapsan en **un** `info_text` visible; el
`calculate` intermedio y los notes desaparecen (la traza los conserva en
`trace[...].merged`). Salida **verificada** del script:

```json
{"id": "comp-n_nombre", "type": "info_text", "label": "Nombre", "required": false,
 "dynamicContent": {"template": "Nombre: {{nombre_resp}}\nCargo: {{cargo_resp}}", "dataSources": [
   {"id": "ds-nombre_resp", "sourceType": "shared_resource", "resourceId": "<pendiente:recurso:csv:personal_csv>", "operation": "first",
    "fields": ["<pendiente:columna:csv:personal_csv#Nombre>"], "placeholder": "nombre_resp",
    "dynamicFilter": {"dependsOn": "comp-cedula", "field": "<pendiente:columna:csv:personal_csv#Documento_key>"}},
   {"id": "ds-cargo_resp", "...": "ídem con Cargo"}]}}
```

- `pulldata` usado en `relevant`/`constraint`/`calculation` → `info_text` oculto
  `comp-<n>-lookup` + `conditional` `comp-<n>` con `defaultValue {type:"field", fieldId:"comp-<n>-lookup"}`
  (un `info_text` oculto referenciado **solo** desde `conditionalDisplay` no resuelve; leído por
  un `conditional` sí). La condición apunta al `conditional`.
- **¿Se guarda el valor?** (`D_PERSIST_LOOKUP`): `display` (default) = `info_text` visible, que se
  persiste con su texto resuelto; `hidden` = solo se muestra si alimenta un derivado.
- Agregados `count/list/min/max` → `operation` homónima; `sum/mean` → sin equivalente.
- `dependsOn` de un `info_text` admite `select radio checkbox user text date number qr`; otra
  llave → aviso `W_CONTROLLER_NOT_ELIGIBLE`.
- Por MCP/API el servidor solo resuelve este `dynamicContent` con el interruptor
  `info_text_dynamic_server_recompute` encendido y la clave ausente (§0.3); si no, mandá el valor ya
  resuelto si un derivado lo lee.

### 5.5 Grafo y orden de construcción (lote)

`fuentes.json` tiene nodos = forms + fuentes que no son un form del lote. **Ola 0** = forms sin
dependencias + maestros a crear (`mastersToCreate`: CSVs, listas de cascada, `external_choices`);
ola N = forms cuyas dependencias están en olas anteriores. `linked_<ident>` que matchea el
`form_id` de otro XLS del lote se resuelve a ese form (que pasa a ser **maestro** y lleva el kit
R10: PK, prefill, baja, reactivación). Ciclos (A lee B y B lee A) se listan en `cycles` y se
rompen creando primero el maestro sin el consumidor. `inventario.csv` columna `bloqueado_por` =
fuentes sin `resourceId` en `--sources`.

Ejemplo verificado (fixture de 3 forms): `waves = [{wave:0, forms:["s10-20"], mastersToCreate:["csv:csvX"]}, {wave:1, forms:["consumidor-b","consumidor-c"]}]`.

### 5.6 No es lookup aunque lo parezca

- Datos que pasan de A a B en un **flujo** (la respuesta de A abre una tarea en B precargada) →
  plantilla de tarea con `inheritance_mapping` (`forms-builder`, plantillas de tarea).
- `child_form`/`parent_form` (Smap) → plantilla de tarea. Si hay campos heredados que no deben
  editarse: plantilla con `isEditable:false` **y** `enforce_inheritance: true` (el servidor impone el
  valor heredado al enviar; el form destino pasa a "solo por tarea"). Sin ese flag, `isEditable:false`
  solo lo respeta el navegador.
- **Modificar** registros de otro form → cascada (`forms_set_cascade_rule`).
- **Validar contra otro form** (que una llave exista o que no exista) no es un lookup de lectura: se
  resuelve con `membershipRules`, PK `reject_unless_edit` o cascada `on_match:"reject"` (§4.5).
- Editar un registro buscándolo por llave → PK + prefill (R10).
- **Respuestas que nacen solas por fecha** (visitas periódicas, cobros, agenda): ninguna construcción
  XLSForm lo expresa. Si el proceso del cliente lo necesita es una regla programada (motor M1, lo que
  en el producto se llama «formularios automáticos»: `forms_set_schedule_rule`, `forms-builder` §4.13),
  fuera del traductor. No es `ops_automation_*`, que pertenece al board de ops.

---

## 6. Grupos y repeats

- **Dynamo no anida grupos** (`FormGroup` no tiene padre). Regla de aplanado:
  - **Grupo raíz único** que envuelve todo el form → `D_FLATTEN_ROOT_GROUP` (default `flatten`:
    desaparece y su label pasa a título sugerido si falta `form_title`).
  - Grupo que **solo** contiene otros grupos → desaparece; su `relevant` se combina **en AND**
    con el de cada hijo.
  - Grupo anidado con preguntas propias → grupo de primer nivel; título `"Padre — Hijo"`
    (`D_GROUP_TITLE_NESTED`, policy `nested_group_title: "child"` para solo el hijo); su
    `conditionalDisplay` = AND de su `relevant` y el de todos sus ancestros.
  - Grupo dentro de un repeat → se aplana dentro del repetidor (sus campos quedan en el repeat
    con el `relevant` del grupo combinado).
- Todos los grupos salen con **`startExpanded: true`** (ausente = el grupo arranca colapsado en el
  form). Con grupos, el script siempre emite `layout` completo: lo que no figura en `layout` **no se renderiza** (forms-builder §3.15). Sin grupos lo omite y el renderer sigue el orden de `components[]`.
- **Repeat** → `isRepeater:true`:
  - `repeat_count` literal `n` → `repeaterMode:"static"`, `repeaterCount:n` (tope del sistema
    **100**; más → se recorta con `W_REPEATER_CAP`).
  - `${n}` → `"dynamic"` + `repeaterCountFieldId` (controlador `number checkbox select radio text
    textarea`; una `calculation` **no** es elegible → queda `manual` con `blocker`).
  - `count-selected(${m})` → `"dynamic"` + `repeaterListCountMode:"selected"`.
  - ausente → `"manual"`.
- **Repeat dentro de repeat → sin equivalente** (`W_REPEAT_NESTED` `blocker`, nivel D). El script lo
  emite como repetidor separado para no perder campos, pero hay que rediseñar: form hijo con
  plantilla de tarea por instancia, columnas fijas si el interno tiene tope chico, o texto.
- El repetidor guarda **arrays paralelos** por componente. Lógica entre instancias
  (`indexed-repeat`, `position(..)`) no tiene equivalente.
- El número de instancias que usa el servidor es el **largo máximo** entre los arrays hermanos del
  repetidor, sin contar `conditional`/`calculation`/`age` (desde 2026-10-12; antes contaba el primer
  array). Un operando que no es del mismo repetidor y llega como array se toma en `[0]` (salvo la
  suma de agregación de §4.4). Un `relevant` dentro del repeat que apunta a un campo del mismo repeat
  se evalúa por instancia.

---

## 7. Modelo intermedio (`<slug>.model.json`)

Fiel al origen; lo mismo sale de cualquier dialecto. Claves:

- `source`: `reader`, `file`, `sha256`, `dialect`, `dialectEvidence[]`, `formId`, `formTitle`,
  `version`, `language`, `languages[]`, `sheets[]`.
- `settings`: `raw` + `formTitle`, `formId`, `version`, `instanceName`, `key`, `keyPolicy`, `roleFilters`.
- `nodes[]` (orden de la hoja): `row`, `path` (`/grupo/name`), `name`, `parentPath`, `kind`
  (`question|group|repeat|note|calculate|hidden|meta|external_instance`), `xlsType`, `listName`,
  `orOther`, `fromFile`, `label`, `labelRefs`, `hint`, `required`/`relevant`/`constraint`/
  `calculation`/`default`/`readonly`/`choiceFilter`/`repeatCount` como `{raw, ast, refs,
  functions, error}`, `appearance {raw, tokens, pdf, search}`, `parameters`, `dialectColumns`, `media`.
- `choiceLists`, `externalRefs[]` (fuente, columnas leídas, llaves, usos), `dependencies[]`,
  `functionsUsed`, `warnings[]`, `decisions[]`, `complexity {level, score, reasons}`,
  `stats {nodes, questions, components, groups, blockingRules, autoTranslated}`,
  `translation {pending[], validationErrors[]}`, `suggestedTitle`.

### 7.1 Severidades y códigos de aviso

`info` = se pierde algo cosmético · `review` = traducido con un supuesto · `blocker` = no
traducido y afecta lógica o datos.

`W_TYPE_NO_EQUIV`, `W_TYPE_DOWNGRADED`, `W_EXPR_UNPARSED`, `W_EXPR_NO_EQUIV`, `W_EXPR_APPROX`,
`W_REGEX_DIALECT`, `W_GROUP_FLATTENED`, `W_REPEAT_NESTED`, `W_REPEAT_COUNT_EXPR`,
`W_REPEATER_CAP`, `W_LABEL_INTERPOLATION`, `W_LABEL_HTML`, `W_REQUIRED_CONDITIONAL`,
`W_REQUIRED_MESSAGE_LOST`, `W_READONLY_CAPTURE`, `W_DEFAULT_STATIC`, `W_CHOICE_FILTER_STATIC`,
`W_SOURCE_UNRESOLVED`, `W_DIALECT_COLUMN_IGNORED`, `W_SETTINGS_IGNORED`,
`W_CONSTRAINT_CLIENT_ONLY`, `W_DERIVED_CHAIN`, `W_HIDDEN_ARITH_ZERO`, `W_UNUSED_CALCULATE`,
`W_META_DROPPED`, `W_MEDIA_LOST`, `W_DUP_NAME`, `W_UNKNOWN_REF`, `W_ROW_WITHOUT_TYPE`,
`W_CONTROLLER_NOT_ELIGIBLE`, `W_NO_NAME`, `W_PATTERN_NOT_ENFORCED` (`review`: se emitió un
`textConfig.pattern`, que el navegador no bloquea y el servidor solo con `pattern_enforcement`, §0.3), `W_DUP_LABEL` (`review`: varios componentes de captura
con el mismo label en el mismo nivel — típico "Observaciones" ×N de un checklist; el CSV de
respuestas, el PDF genérico y el editor de plantillas de tarea los distinguen solo por label, y en
un maestro R12 deriva la columna del label → colisión. El script no renombra: desambiguá).

Errores **fatales por form** (ese form no se traduce; el lote sigue y el exit es 1):
`E_NO_SURVEY_SHEET`, `E_UNBALANCED_BLOCK` (begin sin end o al revés, con la fila),
`E_UNKNOWN_LIST` (`select_one L` sin `L` en choices), `E_DUP_NAME_SAME_SCOPE`, `E_UNREADABLE`.

### 7.2 Complejidad A/B/C/D

Puntaje = suma de pesos; nivel = máximo entre el de puntaje y el forzado.

| Hallazgo | Peso | Fuerza |
|---|---|---|
| fuente externa distinta | 3 | B |
| `relevant` plano | 0.5 | — |
| flag compilado | 2 | C |
| constraint → blockingRule | 1 | — |
| `choice_filter` sobre lista estática | 3 | C |
| `calculation` aritmética | 1 | — |
| `required` condicional | 2 | — |
| repeat | 2 | B |
| repeat anidado, `position`/`indexed-repeat`, `child_form` | — | D |
| expresión sin traducir (`blocker`) | 5 | C (≥3 → D) |
| `server_calculation`, hoja `conditions` con filas, `role::` con expresión | 3 | C |
| decisión de alcance form | 1 | — |

**A** 0–2 (100% automático, revisión visual) · **B** 3–10 (maestros + decisiones de cliente) ·
**C** 11–25 (lógica rediseñada en parte) · **D** >25 o forzado (rediseño con el dueño).
En un lote: A/B en batch, C/D a sesión con el dueño.

---

## 8. Políticas por cliente (`policy.json`)

Se fijan **una vez por cliente** (con `decisiones.json` del lote en la mano) y el lote corre sin
preguntas form por form. Cada clave también existe como flag (las flags pisan al archivo).

| Clave (`--flag`) | Decisión | Valores | Default |
|---|---|---|---|
| `option_value` (`--option-value`) | `D_OPTION_VALUE` | `name` · `label` · `slug` | `name` (sin histórico) — `label` si se carga histórico de KID |
| `select_widget` (`--select-widget`) | `D_SELECT_WIDGET` | `per-list` (uniforma por mayoría) · `per-question` | `per-list` |
| `radio_max` (`--radio-max`) | umbral radio/select | entero | `6` |
| `required_policy` (`--required-policy`) | `D_REQUIRED_POLICY` (≥3 preguntas de la misma lista con `required` inconsistente) | `as-is` · `all-items` · `none` | `as-is` |
| `readonly_capture` (`--readonly-capture`) | `D_READONLY_CAPTURE` | `ignore` · `hidden` | `ignore` |
| `datetime` (`--datetime`) | `D_DATETIME` | `date+time` · `date` | `date+time` |
| `root_group` (`--root-group`) | `D_FLATTEN_ROOT_GROUP` | `flatten` · `keep` | `flatten` |
| `nested_group_title` | `D_GROUP_TITLE_NESTED` | `parent-child` · `child` | `parent-child` |
| `cascade` (`--cascade`) | `D_CASCADE_STRATEGY` | `master` · `split` | `master` |
| `persist_lookup` (`--persist-lookup`) | `D_PERSIST_LOOKUP` | `display` · `hidden` | `display` |
| `text_numbers` (`--text-numbers`) | `D_TEXT_NUMBERS` | `pattern` · `number` | `pattern` |
| `date_format` (`--date-format`) | `D_DATE_FORMAT` | `DD/MM/YYYY` · `YYYY-MM-DD` · `MM/DD/YYYY` | `DD/MM/YYYY` |
| `lang` (`--lang`) | idioma | sufijo de `label::` | `settings.default_language` |
| `barcode`, `ack` | `D_BARCODE`, `D_ACK` | el script emite `text` / `checkbox`; `qr` modo `read` (§3.1.1) y `link_required` se resuelven a mano con el dueño | — |

Decisiones sin clave (siempre a mano): `D_MASTER_FOR_SOURCE` y `D_COLUMN_MAP` (se resuelven en
`--sources`), `D_PK` (`forms_set_form_pk`), `D_DEFAULT_STATIC`, `D_LABEL_HTML` (se quitan
etiquetas; los typos del XLS **no** se corrigen en silencio).

Ejemplo:
```json
{"option_value": "label", "required_policy": "all-items", "radio_max": 6, "date_format": "DD/MM/YYYY"}
```

---

## 9. Usar el script

### 9.1 Comandos

```bash
S=$(find ~/.claude/plugins -name xlsform_translate.py -path '*xlsform-translator*' 2>/dev/null | head -1)

# un form
python3 "$S" ~/Downloads/inspeccion.xlsx --out /tmp/xlsform/inspeccion

# un lote (recursivo, ignora ~$*.xlsx), con la política del cliente
python3 "$S" ~/clientes/<cli>/xlsforms/ --out /tmp/xlsform/lote --policy policy.json

# re-correr con los maestros ya creados (resuelve los <pendiente:…>)
python3 "$S" ~/clientes/<cli>/xlsforms/ --out /tmp/xlsform/lote --policy policy.json --sources sources.json

# CI del lote / gate antes de crear: falla si queda algún placeholder <pendiente:…> o blocker;
# --check valida además con pyxform si está instalado
python3 "$S" ~/clientes/<cli>/xlsforms/ --out /tmp/xlsform/lote --policy policy.json --sources sources.json --strict --check
```

La salida va **fuera del repo del plugin** (`/tmp`, o la carpeta de trabajo del cliente): puede
contener labels y nombres de fuentes del cliente.

Por consola sale una línea por form:
```
inspeccion-sintetica                     nivel D  comps  40  review  13  blocker  2  pend  9  PENDIENTE
```
El estado final es `ok` (creable), `PENDIENTE` (válido pero con placeholders o blockers) o
`INVÁLIDO`. En stderr: `FATAL <archivo>: <código>: …`, `INVÁLIDO <archivo>: N errores de
validación` o (con `--strict`) `NO CREABLE <archivo>: …`.

### 9.2 Leer el resultado (orden recomendado)

1. `inventario.csv` → ¿hay `error_fatal`? ¿`schema_valido = no`? Esos se arreglan primero (en el
   XLS de origen o reportando el bug del script). Después, `creable = no` = faltan maestros
   (`--sources`) o hay blockers que rediseñar.
2. `decisiones.json` → armar `policy.json` con el dueño.
3. `fuentes.json` → olas y maestros a crear.
4. Por form: `<slug>.decisions.md` (lo humano) y `<slug>.warnings.json` (todo).

### 9.3 `sources.json` — resolver placeholders

Una entrada por `sourceId` (exactamente como aparece en `fuentes.json`), con el `resourceId`
del shared_resource y el mapa **columna de origen → value de `column_mapping`**:

```json
{
  "csv:personal_csv": {
    "resourceId": "11111111-2222-3333-4444-555555555555",
    "columnMap": {"Documento_key": "documento", "Nombre": "nombre", "Cargo": "cargo", "area": "area"}
  },
  "choices:inspeccion-sintetica:municipio": {
    "resourceId": "66666666-2222-3333-4444-555555555555",
    "columnMap": {"name": "codigo", "label": "municipio", "depto": "departamento"}
  }
}
```

Con eso el schema queda sin `<pendiente:`, `n_pendientes = 0` y `bloqueado_por` vacío
(verificado en los tests). Una columna que falte en `columnMap` sigue pendiente — y `--strict`
lo atrapa (busca `<pendiente:` en todo el schema, no solo en `n_pendientes`).

### 9.4 Correr los tests

```bash
cd "$(dirname "$S")" && python3 -m unittest discover -s tests
```

---

## 10. Validar el borrador antes de crear (el MCP no lo hace)

El script se autovalida y marca `schema_valido = no` + exit 1 si encuentra:

- `type` fuera de los 27; ids de componente/grupo duplicados; `label` vacío; `required` no booleano.
- claves fuera del contrato en componentes, grupos o schema (p. ej. `sourceRef`, `kidField`; también
  `partitionRules`/`membershipRules`, que sí existen pero se agregan a mano después de la última
  corrida con `--strict`).
- `groupId` inexistente; `radio/select/checkbox` sin `options` ni `dataSource`; values de opción
  vacíos o duplicados.
- `conditionalDisplay`/`blockingRules`: `showWhen` fuera de su vocabulario, `controlledBy`
  inexistente o no elegible, `info_text` controlador sin `dynamicContent`.
- `conditional`: operador fuera de su vocabulario, `fieldId`/valores `field` inexistentes,
  controlador `role`, `outputType` inválido.
- `calculation` sin `operands` u operandos inexistentes; `numberConfig.countSourceComponentId`,
  `repeaterCountFieldId` (y su tipo), `dynamicFilter.dependsOn`, `filters[].dependsOn`,
  `componentId` de `form_component` inexistentes; operadores de `filters` fuera de `eq neq
  array_contains is_empty is_not_empty`; placeholders `{{x}}` sin `dataSource`.
- `age.birthDateFieldId` que no apunta a un `date`; `textConfig.pattern` que no compila;
  `repeaterCount`/`repeaterMax` > 100; `valueField: "id"`; `acceptedFileTypes` sin punto.
- `layout` faltante con grupos, o que no cubre todos los grupos y componentes raíz, o repite.

**Lo que la autovalidación NO cubre y revisás vos:**

- [ ] `creable = si` (ningún `<pendiente:` en el schema, ningún `blocker`). Sin `--strict` los
      placeholders **no** hacen fallar al script: un schema con `<pendiente:…>` es válido en
      forma pero roto en uso. **Corré la última pasada con `--strict`** (exit 1 si queda alguno).
- [ ] Ningún `W_DUP_LABEL` sin decidir (labels repetidos → columnas indistinguibles en CSV/PDF).
- [ ] Cada `blocker` y `review` de `warnings.json` resuelto o aceptado por el dueño.
- [ ] La respuesta de `forms_create_form` no trae `conditional_config_warnings` (§12 paso 8).
- [ ] `valueField`/`labelField`/`fields`/`dynamicFilter.field` son values reales de
      `column_mapping` (un nombre mal escrito no da error: devuelve "Sin datos").
- [ ] Si el form es maestro: PK (R10/R11) y modos — no van en el schema, van por tool.
- [ ] Labels legibles (el script quita HTML y deja `${x}` como nombre de la variable).

---

## 11. Camino KID sin XLS: `extract-schema.mjs` + `lib/xform-parser.mjs` (forms-dynamo)

Cuando el cliente **no** entrega el XLS pero el form vive en KontrolID, el pipeline de
`forms-legacy-migration` tiene una etapa 0.5 que baja la definición:

```bash
cd <forms-dynamo>/scripts/legacy-migration
node extract-schema.mjs --config configs/<cliente>-kid.<env>.json [--only <slug>] [--lang <idioma>]
```

- Hace `GET <host>/formXML?key=<sourceFormId>` (ident KID `s<proj>_<survey>`) con la misma
  credencial Basic del pipeline de datos; falla si la respuesta no trae `<model>`/`<h:body>`.
- Escribe `runs/<cliente>-<env>/schema-drafts/<slug>.json` (+ `<slug>.warnings.json`). Nunca
  escribe en DynamoForms.
- Si hay bronze cacheado (`extract.mjs` corrido antes), agrega la **contraprueba
  `diffDraftVsBronze`**: valores usados en los datos reales que el catálogo vigente no declara
  (versiones viejas del form, o valores libres) y columnas del bronze sin nodo en el XForm. Es el
  detector de un `mapValues` incompleto en la carga de datos.

**Limitaciones del parser v1 que tenés que corregir a mano** (desde 2026-10-07, commit `96b8d3a3`,
ya traduce bien `time`, `geopoint` → `location`, upload no imagen → `file_single`,
`today()`/`now()` → `date`/`time` con `defaultToNow`, `acknowledge` → `checkbox` "Confirmo"/`OK`, y
avisa el tope de repeat 100; para las que siguen, este script Python ya las hace bien: usalo como
referencia):

| `xform-parser.mjs` hoy | Correcto |
|---|---|
| `calculate` distinto de `today()`/`now()` → `calculation` | según la expresión (§4.4) |
| `select1` → siempre `select` | radio/select (`D_SELECT_WIDGET`) |
| `dateTime` → `date` (pierde la hora) | `date` + `time` |
| `relevant`/`calculate`/`constraint`/`required` con expresión → solo aviso | §4 |
| grupos anidados planos sin combinar `relevant` | §6 |
| claves de traza (`sourceRef`, `kidField`, `sourceAppearance`, `linkedSource`, `sourceBindType`, `repeatCountExpr`) **dentro** del componente | quitarlas antes de crear: el MCP las guardaría |
| `search('linked_…')` se reconoce, `search('csv')` no | toda `search()` es dataSource (§5) |
| avisos como strings libres | — |

Si podés conseguir el XLS (Smap permite descargar la plantilla desde la consola de
administración — ◐ no verificado en KID), preferí este script: el XForm XML pierde `role::`,
`style list`, settings Smap y las hojas `styles`/`conditions`.

---

## 12. Playbook — un form

1. **Identificá el pedido:** `project_id` destino (preguntalo si falta), si hay histórico que
   cargar (→ `D_OPTION_VALUE`), y si el form es maestro de otros.
2. **Corré el script** a una carpeta fuera del repo: `python3 "$S" <xlsx> --out <dir>`.
3. **Leé `<slug>.decisions.md`.** Si hay `error_fatal` o `schema_valido = no`, arreglá el XLS (o
   reportá el bug del script) y volvé al paso 2.
4. **Resolvé decisiones** con el dueño y fijalas como flags o `policy.json`; re-corré.
5. **Fuentes externas:** por cada `sourceId` de `fuentes.json`:
   1. ¿Ya existe? `forms_list_shared_resources({project_id})` — buscá por columnas, no solo por nombre.
   2. Si no: creá el form maestro con `forms-builder` (un componente por columna; el **label**
      define el nombre de columna, R12), cargá el CSV (`forms_submit_private_response` en loop
      con `skip_notifications: true`, o carga masiva por UI), poné el kit R10 (PK, modos) y creá
      el shared_resource con `forms_create_shared_resource`.
   3. Anotá `resourceId` y `column_mapping` en `sources.json`; re-corré con `--sources`.
6. **Validá** (§10): re-corré con `--strict` (+ `--sources`/`--policy`) y exigí exit `0`
   (`schema_valido = si` **y** `creable = si`).
7. **Creá en QA/sandbox, nunca directo en producción:**
   `forms_create_form({project_id: <QA>, title: <suggestedTitle>, schema: <contenido de <slug>.schema.json>})`.
8. **Releé** con `forms_get_form({form_id})` y compará contra el borrador (mismo nº de
   componentes, grupos, reglas). Si la respuesta de `forms_create_form` trae
   `conditional_config_warnings`, corregí cada uno con `forms_update_form` antes de seguir: el
   script emite muchos `conditional` (flags, `if`, `coalesce`, lookups).
9. **Envío de prueba** con una llave real del maestro: el lookup tiene que resolver (no "Sin
   datos"), las visibilidades y las reglas de bloqueo tienen que comportarse como en el XLS.
   Mirá lo guardado con `forms_list_form_responses`. Si un derivado lee un `info_text` dinámico y
   enviás por MCP, mandá ese valor resuelto (§0.3).
10. **Acceso, PK, notificaciones, PDF:** con `forms-builder` (no salen del XLS).
11. **Producción:** recién con QA validado y orden del dueño; replicar en el proyecto PROD (o
    promoción de proyecto con `forms-legacy-migration` si además hay datos).
12. **Cerrá avisando** qué quedó manual: avisos `blocker` aceptados, typos del XLS no
    corregidos, PDF de Smap (`pdf*`) para `forms-pdf-builder`, `role::` sin equivalente.

## 13. Playbook — un lote (~250 XLSForms)

1. **Inventario:** `python3 "$S" <carpeta> --out <dir>/v1`. Abrí `inventario.csv` ordenado por
   `nivel` y `error_fatal`. Los fatales se devuelven al dueño con la fila exacta.
2. **Histogramas:** columnas `tipos_xls`, `n_pulldata`, `n_search`, `n_repeats_anidados`; en
   `inventario.json`, `funciones` por form. Decidí qué patrones manuales valen la pena antes de
   tocar un solo form.
3. **Política del cliente:** `decisiones.json` → una sesión con el dueño → `policy.json`.
   Re-corré con `--policy` a `<dir>/v2`.
4. **Grafo:** `fuentes.json` → construí los maestros de la **ola 0** primero (`mastersToCreate` +
   forms sin dependencias), con el kit R10. Fuentes compartidas por muchos forms (`consumerCount`)
   valen doble: un error ahí se replica en todos.
5. **`sources.json`:** a medida que existen los maestros, completá `resourceId` + `columnMap` y
   re-corré con `--sources`. `creable = si` = el form está listo para crear; la corrida que
   alimenta la creación va con `--strict` (exit 1 si algún form del lote no es creable).
6. **Por niveles:** A/B en tanda (crear en QA, releer, un envío de prueba por form); C/D en sesión
   con el dueño (rediseño de lógica, repeats anidados, `child_form`).
7. **Crear en QA por olas**, en el orden de `fuentes.json`; después de cada ola, verificá un
   envío real de un consumidor por maestro.
8. **Diff entre corridas:** la salida es determinística — versioná `<dir>/vN` y diffeá para ver
   qué cambió al ajustar la política o el XLS.
9. **Producción** solo con QA validado y orden explícita; si además hay datos históricos, pasá a
   `forms-legacy-migration`.

---

## 14. Qué no está verificado en vivo

- Cadenas de derivados de >1 nivel (flags anidados): el motor SQL las resuelve con un punto fijo
  acotado y el navegador converge por renders sucesivos; **probalo igual con un envío real**.
- `filterMode: "array-contains"`. (`number` en modo `count` ya está leído en código: cuenta en el
  navegador, también por instancia en un repetidor, sin recálculo en el servidor.)
- `blockingRules` sobre campos de un repetidor (comportamiento por instancia).
- El conteo de instancias con un `calculation add` de operando estático `1` dentro del repetidor,
  sumado desde fuera (§4.4): una cadena de 2 niveles que no se probó con un envío real.
- El estado en PROD de los interruptores `pattern_enforcement`, `option_enforcement`,
  `number_type_enforcement`, `conditional_components_enforcement` e
  `info_text_dynamic_server_recompute` (nacen apagados; las corridas registradas de
  `enforcement-flags.yml` son solo contra QA).
- Semántica exacta de `role::` de survey en Smap (columna vs fila) y de `turnstile` de Smap.
- Tipos KoBo con un XLS real; Survey123.
- El XLS Smap/KID real usado para validar el script produjo: dialecto `smap`, nivel **B**
  (puntaje 4: 1 fuente externa + 1 decisión de form), **64 componentes** (el research decía
  ~65: la suma de su propia lista da 64), 1 fuente CSV con 3 columnas y 6 usos, 10 decisiones,
  0 blockers, `pyxform --check` ok. Sin `--sources` queda `PENDIENTE` (18 placeholders del
  maestro de personal; `--strict` → exit 1); con un `sources.json` del maestro queda `ok` y
  exit 0. Emite además `W_DUP_LABEL` (26 componentes "Observaciones").

## 15. Anti-patrones

- **Mandar el borrador sin autovalidar** — el MCP guarda un `type` inventado, un `showWhen:"gte"` o
  `sourceRef` en silencio y el form se rompe en el render, no al crearlo.
- **Crear con `<pendiente:…>` adentro** — es un schema "válido" que apunta a un recurso que no
  existe: el select queda vacío y el lookup dice "Sin datos" sin error. `--strict` lo impide.
- **`selected(${x},'v')` → `contains`** — `contains` es subcadena: `'si'` matchea `'sinsentido'`.
  Es `equals`.
- **Regex sin anclar** — Dynamo no ancla: `[0-9]{3}` acepta `"abc1234xyz"`. Siempre `^(?:…)$`, y
  compilala: una regex que no compila la rechaza el MCP (`TEXT_PATTERN_INVALID`); si llega por otra
  vía, el campo queda sin validar con un aviso de configuración.
- **Creer que `textConfig.pattern` hace cumplir el formato** — el navegador solo avisa y el bloqueo
  del servidor (P0015) depende de un interruptor apagado por defecto. Una constraint que el negocio
  exige se decide con el dueño (`W_PATTERN_NOT_ENFORCED`).
- **Elegir el value de las opciones form por form** — se decide una vez por cliente; si va a haber
  histórico de KID, el dato real es el **label**.
- **Adivinar nombres de columna del maestro** desde el header del CSV — salen del label del
  componente (R12); confirmá con `column_mapping`. `valueField: "id"` deja el select sin opciones.
- **Aplanar un repeat anidado "porque entra"** — pierde la relación padre/hijo de los datos; es nivel
  D y se rediseña con el dueño.
- **Traducir un `relevant` compuesto "más o menos"** a una lista AND/OR plana — cambia quién ve el
  campo. Flags compilados o aviso, nunca aproximación silenciosa.
- **Copiar `required_message`, `default` estático o `readonly` como si existieran** — no existen;
  avisalos.
- **Arreglar typos o inconsistencias del XLS en silencio** (1 de 26 ítems obligatorio, un ítem en
  solo lectura) — listalos y que el dueño decida, o fijá una política (`required_policy`).
- **Crear los consumidores antes que los maestros** — el `dataSource` no tiene a qué apuntar; seguí
  las olas de `fuentes.json`.
- **Cargar el CSV de un maestro en loop sin `skip_notifications: true`** — dispara un correo por fila
  (y, con el flag, no se crean tareas ni ledger de consentimiento: no lo uses si necesitás las tareas).
- **Usar en un form de PROD un tipo o config que solo existe en la fase 1.2** (`type: "barcode"`,
  `masterSource`, `uniqueCode`, `georeference`) porque `forms-builder` lo documenta — el MCP lo
  guarda en silencio y el form muestra «Tipo de componente no soportado». Para un código de barras,
  §3.1.1.
- **Dar por hecho que "no relevante = no se guarda"** — lo hace el navegador (salvo repetidores),
  no un envío por MCP/API; si importa, `clearWhenHidden: true` (§4.3).
- **Dejar el «Sin datos» por defecto en un `concat`** que alimenta una PK o una columna de maestro:
  `emptyPlaceholderBehavior: "empty"` (§4.4).
- **Ignorar `conditional_config_warnings`** de `forms_create_form`: el form se guardó con un
  `conditional` que el servidor no resuelve o borra en silencio.
- **Copiar el XLS de un cliente al repo del plugin** (o salidas del script con sus labels) — los
  fixtures son sintéticos y la salida va fuera del repo.
- **Crear directo en producción** — primero QA/sandbox, envío de prueba, y recién con orden del dueño
  a PROD.
