# Plan: [forms] Skill `forms-builder` (dynamo-builder): catálogo 26 → 27 tipos con `age`, y marcar `datediff/365.25` como anti-patrón

## Contexto y objetivo

El skill `forms-builder` (`plugins/dynamo-builder/skills/forms-builder/SKILL.md`)
es el playbook que lee un agente sin contexto previo para construir formularios en
DynamoForms. Declara su catálogo de tipos como espejo de
`src/types/formComponentTypes.ts` de `forms-dynamo` (fuente única con guard de
consistencia en CI de ese repo).

`forms-dynamo` agregó el componente nativo `age` (ticket #3926) y el catálogo pasó
de 26 a 27 tipos. El skill sigue enumerando 26 y sigue enseñando el patrón manual
`datediff` (días) → `divide` por `365.25` → `decimalPlaces: 0` como forma de
calcular una edad — que es exactamente el patrón que `age` vino a reemplazar
(`Math.round` redondea: 5 años 8 meses → 6; y 365.25 se equivoca por un día cerca
del cumpleaños). Mientras el skill diga eso, un agente sin contexto va a
**reintroducir** el patrón viejo en forms nuevos.

Objetivo: poner el skill en paridad con el catálogo real (27 tipos, `age`
documentado con su contrato exacto) y marcar el patrón viejo como anti-patrón
**acotado** (solo para calcular edad; `datediff` sigue siendo correcto para otros
diffs de fecha).

Es un cambio **docs-only** sobre un repo que es un marketplace de configuración:
no hay código de runtime, no hay build, no hay suite de tests, no hay
`.github/workflows` (verificado: el repo no tiene carpeta `.github`).

## Input

- Ticket ID padre: #4381
- Research doc: `docs/research/forms-builder-skill-componente-age.md` (producido por
  #4393, PR #9 MERGED a `qa`)
- Verificación adicional hecha por el architect, directamente contra
  `origin/qa` de `forms-dynamo` (`/home/factory/repos/forms-dynamo`): ver
  "Evidencia verificada" más abajo. Todo lo que este plan manda escribir en el
  skill está confirmado contra código vivo, no solo contra el research.

## Evidencia verificada (contra `origin/qa` de `forms-dynamo`)

| Afirmación que el skill va a hacer | Evidencia |
|---|---|
| El catálogo tiene 27 tipos y `age` es el último de la lista | `src/types/formComponentTypes.ts` — `FORM_COMPONENT_TYPES` termina en `'role', 'age'` |
| `age` persiste estando `hidden` | `src/utils/conditionalDisplayUtils.ts:303` — `isAutoComputed = type === 'calculation' \|\| type === 'conditional' \|\| type === 'age'` |
| `required` siempre `false`, lo genera el servidor | `FormComponentEditor.tsx:499` — `required: (type === 'auto_id' \|\| type === 'age') ? false : ...` |
| Shape default de la config | `FormComponentEditor.tsx:510-515` — `age: { birthDateFieldId: '', referenceDate: { source: 'submission' } }` |
| El builder exige `birthDateFieldId` y, si la referencia es `field`, un `fieldId` distinto al de nacimiento | `FormComponentEditor.tsx:677+` (bloque `if (updatedComponent.type === 'age')`) |
| Cálculo truncado por aniversario, `NULL` si nacimiento > referencia o fecha inválida | `db/migrations/20260922120000_age_component.sql` — `forms_compute_age(p_birth text, p_ref date)` |
| Fecha de referencia por defecto: `filled_at_local` si es offline, si no `created_at`; tz `forms.window_timezone` si ≠ `'UTC'`, si no `America/Bogota` | misma migración — `forms_age_resolve_submission_ref_date(p_ctx jsonb)` |
| `age` es controlador elegible en **las dos** whitelists | `ConditionalDisplayEditor.tsx:51-69` (`ELIGIBLE_CONTROLLER_TYPES`, incluye `'age'`) y `FormComponentEditor.tsx:82-85` (`BRANCH_ELIGIBLE_CONTROLLER_TYPES`, incluye `'age'`) |
| La relación "BRANCH = ELIGIBLE menos `role`" **sigue siendo cierta** tras sumar `age` | comparación literal de las dos listas: 17 vs 16 tipos, la única diferencia es `role` |
| `age` **NO** es fuente elegible de `dynamicContent.dataSources[].sourceType: 'form_component'` | `FormComponentEditor.tsx:1845` — la whitelist del picker no lo incluye |
| `age` está excluido de la **validación** de filas de bulk upload | `src/utils/bulkUploadValidation.ts:75,91` |
| `age` **NO** está excluido de la **generación de la plantilla CSV** (bug abierto) | `src/services/bulkUploadService.ts:972` — `excludedTypes` tiene `calculation` y `auto_id`, no `age`. Ticket: **#5865** |
| El typo de clave (`ageConfig` en vez de `age`) hoy se rechaza — y la frontera real es la RPC, no el MCP | `mcp/src/tools/write.ts` — `assertDerivedComponentsValid` lanza `DERIVED_CONFIG_INVALID`; su docstring aclara que la RPC (`20261001090000_forms_validate_derived_components.sql`) valida lo mismo y rechaza con **SQLSTATE 22023**, y que *ningún caller puede saltearla* |

## Decisiones de arquitectura

### D1 — El componente va como `#### 3.7.1`, NO como una `### 3.8` nueva

El research proponía "subsección nueva inmediatamente después de §3.7". Insertar
un `### 3.8` nuevo obliga a renumerar `3.8 → 3.16` (8 encabezados) **y** a
reescribir 9 referencias cruzadas vivas en el documento (`§3.9` ×5, `§3.13` ×2,
`§3.15` ×2, en las líneas 238, 777, 1140, 1748, 1754, 1791, 1848, 1852, 1902), más
cualquier ancla que otros documentos tengan hacia esas secciones.

**Decisión:** `#### 3.7.1 Edad calculada (`age`)` dentro de §3.7 Autogenerado.
- Usa un nivel de encabezado que el documento **ya emplea** (`#### 4.3.1`,
  `#### 3.14` tiene sub-bloques, etc.) — no inventa convención.
- `age`, igual que `auto_id`, es un valor **generado server-side**: §3.7
  "Autogenerado" es su lugar semánticamente correcto, no un parche.
- Cero renumeración, cero cross-ref roto, diff acotado y revisable.

Para que no quede escondido, el plan exige **dos punteros cruzados** (§3.8 y
§3.10), ver A6 y A7.

### D2 — El bug de la plantilla CSV (R-A) se DOCUMENTA, no se espera a que se corrija

El research dejó abierta la opción (a) documentar el bug conocido vs (b) esperar a
que `forms-dynamo` corrija `extractProcessableFields` y escribir el skill contra el
comportamiento ya arreglado.

**Decisión: (a), documentar.** Razones:
1. (b) crea una dependencia cross-repo sobre **#5865**, que está en `backlog` con
   `dispatch_mode: manual` — sin ETA. Bloquear un PR docs-only detrás de eso no
   tiene retorno.
2. Lo que el skill escribiría bajo (b) sería **falso hoy**: la plantilla CSV sí
   genera columna para `age` en este momento.
3. El documento ya tiene la convención de anotar gaps vivos con su ticket
   (`SKILL.md:1333` — "gap al 2026-09-18, ops #3886"; R6 y R15 marcadas
   "[informativo, ya corregido]"). Documentar el gap es el estilo de la casa.

Corolario operativo, y es importante: **NO se agrega `age` a la lista literal de
§1.2**. Esa lista se presenta como "lista exacta (`extractProcessableFields`,
`src/services/bulkUploadService.ts`)" y `age` **no** está en esa constante.
Agregarlo convertiría una cita de código en una mentira. El gap va en un callout
aparte, inmediatamente debajo.

### D3 — El anti-patrón se marca ACOTADO a "edad", nunca contra `datediff` en general

`datediff` sigue siendo el mecanismo correcto para "días transcurridos" / plazos —
el propio skill lo usa así en el ejemplo `comp-dias-de-plazo` (§3.8, líneas
920-929), que **no se toca**. El anti-patrón es la cadena específica
`datediff` (días) → `divide` por `365.25` → redondeo/truncado manual **para obtener
una edad en años**.

### D4 — Orden dentro de la lista cerrada: `age` al final

La lista del §3 (líneas 652-658) transcribe `FORM_COMPONENT_TYPES` respetando su
orden. En el código `'age'` va último, después de `'role'`. El skill hace lo mismo:
`age` se agrega al final de la última línea del bloque, no intercalado por afinidad
temática.

## Archivos a modificar

Un solo archivo de producto. Todas las líneas citadas son de `origin/qa` @ `9852b24`.

| Archivo (path exacto) | Cambio |
|-----------------------|--------|
| `plugins/dynamo-builder/skills/forms-builder/SKILL.md` | 7 ediciones puntuales (A1–A7), detalladas abajo |

### A1 — Frontmatter: 26 → 27 (línea 3)

`description: ... Covers the full component catalog (26 field types), ...`
→ `(27 field types)`.

**Restricción dura:** la línea 3 mide hoy **888 bytes** (incluido el prefijo
`description: ` y el salto de línea), y el `description` de un SKILL.md tiene tope
de 1024 caracteres. Cambiar `26`→`27` es neutro en longitud. Si el implementor
quiere además nombrar `age` en la descripción, tiene ~130 caracteres de margen y
**debe** verificarlo (`awk 'NR==3' ... | wc -c` < 1024). No es obligatorio nombrarlo.

### A2 — §3, encabezado de la lista cerrada (líneas 648 y 657)

- Línea 648: `**Los 26 tipos, lista cerrada**` → `**Los 27 tipos, lista cerrada**`.
- Línea 657: agregar ` age` al final de la línea, después de `role` (D4):
  ```
  info_text  calculation  conditional  link_required  auto_id  user  role  age
  ```
- No se toca la frase "Cualquier `type` fuera de esa lista no existe — no lo
  inventes." (línea 660) ni la nota del guard de CI (líneas 648-650).

### A3 — §1.2, bulk upload: callout del gap (después de la línea 238)

La lista literal de tipos excluidos (líneas 231-234) **queda intacta** (D2).
Inmediatamente después del párrafo que termina en "…para `qr` ver §3.13." (línea
238) se agrega un callout con estos cuatro hechos, y sin más:

1. `age` está excluido de la **validación** de las filas de un CSV ya subido
   (`src/utils/bulkUploadValidation.ts`), igual que `calculation`.
2. `age` **no** está en el `excludedTypes` de `extractProcessableFields`
   (`src/services/bulkUploadService.ts`), así que la plantilla CSV descargable
   **sí genera una columna** para un campo `age`.
3. Esa columna es un **bug conocido** (ops **#5865**), no una feature: lo que
   escribas ahí se descarta, el servidor recalcula la edad al guardar.
4. Atajo práctico: marcar el `age` como `hidden: true` lo excluye igual de la
   plantilla, porque §1.2 ya excluye todo componente `hidden` — y `age` persiste
   estando oculto (R14), así que no se pierde el dato.

### A4 — R14 (§2, línea 595): sumar `age` a los tipos que persisten ocultos

`Tipos que SÍ persisten estando ocultos: **`conditional` y `calculation`**`
→ `**`conditional`, `calculation` y `age`**`, citando
`conditionalDisplayUtils.ts:303` como en el resto de la regla.

No se toca la regla de modelado de R14 (líneas 598-599: un campo interno que
alimenta una columna de maestro se modela como `conditional`/`calculation`) — `age`
no es un tipo que uno "elija" para eso, es el derivado de una fecha de nacimiento.

### A5 — Nueva subsección `#### 3.7.1 Edad calculada (`age`)` (después de la línea 863)

Va justo después de la línea de tokens/`sequenceReset` de `auto_id` y antes de
`### 3.8 Numérico y cálculo`. Contenido obligatorio (el implementor redacta en el
tono del documento; estos son los hechos que no pueden faltar ni deformarse):

1. **Qué es:** años cumplidos, calculados server-side a partir de un campo `date`
   de nacimiento. Reemplaza el patrón manual con `datediff` (ver §6).
2. **Contrato JSON**, con la clave literal `age` (nunca `ageConfig`/`age_config`):
   ```jsonc
   {
     "id": "comp-edad",
     "type": "age",
     "label": "Edad",
     "required": false,
     "age": {
       "birthDateFieldId": "comp-fecha-nacimiento",
       "referenceDate": { "source": "submission" }
     }
   }
   ```
   más la variante `"referenceDate": { "source": "field", "fieldId": "comp-fecha-corte" }`.
3. **Reglas del contrato:** `birthDateFieldId` obligatorio y debe apuntar a un
   componente `type: "date"` existente; con `source: "field"`, el `fieldId` es otro
   `date` y **no puede ser el mismo** que el de nacimiento (el builder lo rechaza).
4. **Cómo calcula:** `años = refY − birthY − (1 si (refM, refD) < (birthM, birthD))`.
   Truncado por aniversario de calendario — **nunca división ni redondeo**.
5. **Tipo del valor guardado: número JSON entero** (`34`, no `"34"`) — distinto a
   propósito de `calculation`, que guarda string.
6. **`null` cuando:** nacimiento vacío/inválido, referencia vacía/inválida, o
   nacimiento posterior a la referencia. Nacimiento == referencia → `0`.
7. **Fecha de referencia por defecto (`source: "submission"`):** `filled_at_local`
   si la respuesta es offline, si no `created_at` de la fila; zona horaria
   `forms.window_timezone` si es distinta de `'UTC'`, si no `America/Bogota`.
   **Editar una respuesta vieja no recalcula contra `now()`** — la edad de la
   persona no cambia por un UPDATE.
8. **`required` es siempre `false`** — lo genera el servidor, igual que `auto_id`;
   el builder lo fuerza. Tampoco se valida client-side (mismo trato que `auto_id`
   en `FormRenderer`).
9. **Persiste estando `hidden: true`** (R14).
10. **El servidor manda:** el valor que se ve en builder/preview es una vista
    previa (`shared/derivedFields/age.ts`); el motor autoritativo es SQL y
    recalcula al guardar, pisando cualquier valor que mande el cliente. Mismo
    principio que ya aplica a `calculation`.
11. **El nombre de la clave es literal `age`.** Un typo (`ageConfig`) hoy se
    rechaza antes de escribir — con `DERIVED_CONFIG_INVALID` desde MCP y con
    **SQLSTATE 22023** desde la RPC, que es la frontera que ningún caller puede
    saltear. Antes de ese guard se guardaba en silencio y el motor borraba la clave
    en cada envío (incidente real, 12 h de respuestas sin edad).
12. **Repeaters:** un nacimiento dentro del mismo repeater que el `age` da un valor
    por instancia (array); una referencia escalar se difunde a todas las
    instancias — mismo patrón que `calculation` (§3.8).
13. **Como controlador / operando:** elegible como operando de `calculation` y como
    controlador en **ambas** whitelists de §3.9 (comparación numérica, ej. `< 18`).
14. **Bulk upload:** puntero a §1.2 (gap #5865) — sin repetir el detalle.
15. **Límite explícito:** `age` **no** es fuente elegible de
    `dynamicContent.dataSources[].sourceType: 'form_component'` (§3.5) — el picker
    no lo ofrece.

### A6 — §3.8, puntero desde el ejemplo `datediff` (después de la línea 929)

Debajo del bloque `comp-dias-de-plazo` (líneas 920-929), una nota corta: para
**edad en años** no se usa este patrón, existe el tipo nativo `age` (§3.7.1); este
ejemplo sigue siendo la forma correcta para días/plazos (D3). Sin reescribir el
ejemplo.

### A7 — §3.10 Fecha y hora, puntero de descubrimiento (después de la línea 1034)

Una línea al cierre de §3.10: si lo que se necesita es la edad a partir de una
fecha de nacimiento, el tipo es `age` (§3.7.1), no un `calculation` sobre dos
`date`.

### A8 — §3.5, completar la lista de exclusiones de `sourceType: 'form_component'` (línea 811)

La enumeración de tipos excluidos ("…`auto_id`, `link_required`, **y también
`role` y `qr`**") quedó incompleta al aparecer un tipo nuevo: `age` tampoco está en
esa whitelist (verificado, `FormComponentEditor.tsx:1845`). Sumar `age` a esa
enumeración de excluidos. Es una palabra; deja la sección consistente con el
catálogo de 27.

### A9 — §3.9, whitelist de controladores (línea 997)

Agregar `age` a la celda de `ELIGIBLE_CONTROLLER_TYPES`.

**No tocar** la línea 998 ("los mismos **MENOS `role`**"): sigue siendo literalmente
cierta con `age` en ambas listas (verificado por comparación de las dos constantes).
**No tocar** la enumeración de excluidos de las líneas 1009-1012: `age` no va ahí,
justamente porque sí es elegible.

### A10 — §6 Errores comunes: el anti-patrón (en la lista, líneas 1834-1913)

Un bullet nuevo, ubicado junto a los otros bullets de modelado (sugerido:
después del de R14, línea 1877, para que quede en el bloque de "tipos mal
elegidos"). Debe decir, sin ambigüedad:

- El anti-patrón es **calcular una EDAD en años** con `datediff` (días) → `divide`
  por `365.25` → `decimalPlaces: 0`.
- Por qué está mal, con los dos motivos concretos: el redondeo convierte 5 años
  8 meses en 6, y 365.25 es una aproximación que además se equivoca por un día
  cerca del cumpleaños.
- Qué usar en su lugar: el tipo nativo `age` (§3.7.1).
- **La acotación de D3, explícita:** `datediff` **no** es un anti-patrón en
  general — sigue siendo lo correcto para días transcurridos y plazos (§3.8).

## Archivos que NO se tocan

- `plugins/dynamo-builder/.claude-plugin/plugin.json` — su `description` es del
  plugin, no enumera tipos de componente (verificado por grep: no contiene
  "field types" ni el conteo). Sin bump de versión: este PR no publica release, y
  el criterio de cuándo bumpear es de quien publique.
- `.claude-plugin/marketplace.json` — ídem.
- Las otras cuatro skills del plugin (`forms-legacy-migration`,
  `analytics-builder`, `forms-pdf-builder`, `bugs-agent`) — ninguna enumera el
  catálogo de tipos.
- Cualquier repo que no sea `dynamo-builder`. En particular **`forms-dynamo` no se
  toca**: el gap de `extractProcessableFields` es #5865, de otra cadena (D2).
- Ningún form de cliente. No hay migración de datos en este ticket (R-D del
  research: los dos forms de ESM que originaron el reporte ya migraron en PROD por
  otra cadena).
- `SKILL.md` líneas 920-929 (ejemplo `comp-dias-de-plazo`), 998 y 1009-1012: se
  citan arriba explícitamente como "no tocar" porque siguen siendo correctas y es
  tentador "arreglarlas".

## Criterios de aceptación

Verificables desde el worktree, sobre
`plugins/dynamo-builder/skills/forms-builder/SKILL.md`:

- [ ] **C1** — El frontmatter (línea 3) dice `27 field types` y ya no dice
      `26 field types`. La línea 3 mide < 1024 caracteres
      (`awk 'NR==3' <skill> | wc -c`).
- [ ] **C2** — El §3 dice "Los 27 tipos, lista cerrada" y el bloque de código
      contiene `age` al final, después de `role`. Los 27 tokens del bloque son
      exactamente los 27 de `FORM_COMPONENT_TYPES` — ni uno de más, ni uno de
      menos.
- [ ] **C3** — No queda ninguna ocurrencia de "26 tipos" ni "26 field types" en el
      archivo (`grep -n "26 tipos\|26 field types"` → vacío).
- [ ] **C4** — Existe una subsección `#### 3.7.1` dedicada a `age`, ubicada entre
      §3.7 y `### 3.8`, y contiene los 15 puntos de A5. En particular: el JSON usa
      la clave literal `age`; dice que el valor guardado es **número entero**; dice
      que `required` es siempre `false`; dice que **el servidor recalcula y gana**;
      y menciona el rechazo por clave equivocada (`DERIVED_CONFIG_INVALID` /
      SQLSTATE 22023).
- [ ] **C5** — Ningún encabezado `### 3.x` fue renumerado: los encabezados de §3
      siguen siendo 3.1 … 3.15 en ese orden (D1).
- [ ] **C6** — Las 9 referencias cruzadas `§3.8`–`§3.15` preexistentes (líneas 238,
      777, 1140, 1748, 1754, 1791, 1848, 1852, 1902) apuntan al mismo destino que
      antes. Verificable: toda referencia `§3.N` del archivo resuelve a un
      encabezado existente.
- [ ] **C7** — R14 lista `conditional`, `calculation` **y `age`** como tipos que
      persisten ocultos.
- [ ] **C8** — §1.2: la lista literal de `extractProcessableFields` sigue **sin**
      `age` (es una cita de código), y existe debajo un callout que explica los 4
      puntos de A3, citando **#5865**.
- [ ] **C9** — §3.9: `age` aparece en la fila de `ELIGIBLE_CONTROLLER_TYPES`; la
      frase "los mismos MENOS `role`" sigue intacta; `age` **no** aparece en la
      lista de excluidos de las líneas 1009-1012.
- [ ] **C10** — §3.5: `age` figura entre los tipos excluidos como fuente
      `sourceType: 'form_component'`.
- [ ] **C11** — §6 tiene un bullet de anti-patrón que (a) nombra el patrón exacto
      `datediff` + `divide(365.25)` + `decimalPlaces: 0` **para edad**, (b) da los
      dos motivos (redondeo y aproximación de 365.25), (c) apunta a `age`/§3.7.1, y
      (d) dice explícitamente que `datediff` sigue siendo válido para otros diffs.
- [ ] **C12** — §3.8 y §3.10 tienen cada uno un puntero a §3.7.1 (A6, A7), y el
      ejemplo `comp-dias-de-plazo` no fue modificado ni marcado como incorrecto.
- [ ] **C13** — `git diff --stat` del PR toca **exactamente un** archivo de
      producto (`SKILL.md`). Ningún cambio en `*.json`, ni en otras skills, ni
      fuera de `plugins/dynamo-builder/skills/forms-builder/`.
- [ ] **C14** — El PR está MERGED a `qa` con el gate de review pre-merge en exit 0.

## Límites del scope

- **No se renumera §3.** Cualquier reorganización de las subsecciones 3.x es otro
  trabajo (D1).
- **No se corrige `forms-dynamo`.** #5865 es de otro repo y otra cadena.
- **No se toca `inheritance_mapping` de task templates (§4.2, tabla de líneas
  1340-1346).** No hay whitelist de tipos heredables en el código (la tabla del
  skill es empírica, verificada en PROD) y nadie verificó si `age` es heredable a
  un `number`/`text`. El skill **no debe afirmar nada** sobre `age` en herencia —
  ni que se puede, ni que no. Queda como residuo → **#5866**.
- **No se toca `plugin.json`/`marketplace.json` ni se bumpea versión.**
- **No se propone ni ejecuta migración de forms existentes** (R-D del research).

## Estrategia de tests

Este repo es un marketplace de markdown: no hay runtime, no hay `package.json` de
producto, no hay suite de tests y **no hay `.github/workflows`** (verificado: no
existe la carpeta `.github`). No hay `npm test` que correr y no hay CI que esperar
— la ausencia de checks en el PR es esperada, no un gate roto.

- **Tipo:** verificación documental determinística (no unit/integration/e2e).
- **Herramienta:** `grep`/`awk` sobre el archivo + diff cruzado contra el código de
  `forms-dynamo` (`/home/factory/repos/forms-dynamo`, `origin/qa`).
- **Casos a cubrir** — el tester/reviewer corre esto desde su worktree:

  ```bash
  S=plugins/dynamo-builder/skills/forms-builder/SKILL.md

  # C1 — frontmatter actualizado y dentro del tope de 1024
  grep -c "27 field types" "$S"          # esperado: 1
  awk 'NR==3' "$S" | wc -c               # esperado: < 1024

  # C3 — no quedan rastros del conteo viejo
  grep -n "26 tipos\|26 field types" "$S"   # esperado: sin salida

  # C2 — la lista cerrada del §3 coincide EXACTAMENTE con FORM_COMPONENT_TYPES
  sed -n '/^\*\*Los 27 tipos/,/^```$/p' "$S" | grep -v '^\*\*\|^```' | tr -s ' \n' '\n' \
    | sed '/^$/d' | sort > /tmp/skill_types.txt
  git -C /home/factory/repos/forms-dynamo show origin/qa:src/types/formComponentTypes.ts \
    | sed -n "/FORM_COMPONENT_TYPES = \[/,/\] as const/p" | grep -o "'[a-z_]*'" \
    | tr -d "'" | sort > /tmp/code_types.txt
  diff /tmp/skill_types.txt /tmp/code_types.txt   # esperado: sin diferencias, 27 líneas
  wc -l /tmp/skill_types.txt                      # esperado: 27

  # C4/C5/C6 — subsección nueva en su lugar, sin renumerar
  grep -n "^#### 3\.7\.1" "$S"                    # esperado: 1 match, entre §3.7 y §3.8
  grep -n "^### 3\.[0-9]*" "$S"                   # esperado: 3.1..3.15, en orden, sin 3.16
  # toda referencia §3.N debe resolver a un encabezado existente:
  for r in $(grep -o "§3\.[0-9]*" "$S" | sort -u | tr -d '§'); do
    grep -q "^#\{3,4\} ${r}[ .]" "$S" || echo "REF ROTA: §$r"
  done                                            # esperado: sin salida

  # C7/C9/C10 — las tres listas extendidas
  grep -n "persisten estando ocultos" -A2 "$S" | grep -c "age"        # esperado: >= 1
  grep -n "ELIGIBLE_CONTROLLER_TYPES" "$S" | grep -c "age"            # esperado: 1
  grep -n "MENOS \`role\`" "$S"                                       # esperado: intacto
  sed -n '806,815p' "$S" | grep -c "age"                              # esperado: >= 1 (§3.5)

  # C8 — la cita de código NO se contaminó, y el callout cita #5865
  sed -n '/lista exacta/,/ver §3.13/p' "$S" | grep -c "age"           # esperado: 0
  grep -c "5865" "$S"                                                 # esperado: >= 1

  # C11 — anti-patrón acotado
  grep -n "365.25" "$S"          # esperado: en §6, con la acotación de datediff al lado

  # C13 — alcance del diff
  git diff --stat origin/qa -- . # esperado: SOLO SKILL.md (+ el propio plan, si viaja)
  ```

- **Qué NO valida esto:** que el texto se lea bien. Eso lo juzga el reviewer
  leyendo el diff completo, con foco en que A5 no deforme ninguno de sus 15 puntos
  y en que el bullet de §6 no se lea como "no uses `datediff`".

## Notas de implementación

- **Orden sugerido de los cambios** (de menor a mayor riesgo de conflicto interno,
  y así los números de línea de las ediciones tardías no se corren antes de
  tiempo): A5 (subsección nueva) primero — es la única inserción grande —, después
  A10 (§6, al final del archivo), A7, A6, A9, A8, A4, A3, y A1/A2 al final. Si
  preferís ir de abajo hacia arriba por número de línea, también sirve; lo que no
  conviene es editar §1.2 y §3 primero y después buscar "la línea 863".
- **Las líneas citadas en este plan son de `origin/qa` @ `9852b24`.** Si el
  implementor arranca de un `qa` más nuevo, ubicar por texto (los anclajes
  textuales están dados en cada edición), no por número de línea a ciegas.
- **Tono del documento:** afirmaciones verificadas con su fuente entre paréntesis
  (`archivo.ts:línea`), sin hedging. El skill ya marca `[accionable]` /
  `[informativo, ya corregido]` / `[verificado en PROD, fecha]` — el material nuevo
  es `[verificado contra código, 2026-09-27]` salvo el gap de §1.2, que es
  `[gap abierto, ops #5865]`.
- **No inventes campos de config.** El shape de `age` es exactamente
  `{ birthDateFieldId, referenceDate: { source: 'submission' } | { source: 'field', fieldId } }`.
  No hay `decimalPlaces`, no hay `unit`, no hay `format`.
- **Repo docs-only, flujo del ticket:** por orden explícita de Daniel (2026-09-27)
  este repo usa `feature → qa` en esta cadena, aunque el ADR
  `devops-dynamo-builder` documente merge directo a `main` como la norma del repo.
  Rama desde `origin/qa`, PR `--base qa`. **`gh pr merge` hacia `main` está
  prohibido.**
- **No esperes CI.** El repo no tiene workflows; el PR va a quedar sin checks. Eso
  no es un gate vacuo ni un fallo: es la configuración real del repo. Lo que sí es
  obligatorio antes del merge es el gate de review pre-merge.
- **Antes de cerrar:** `git cat-file -e origin/qa:plugins/dynamo-builder/skills/forms-builder/SKILL.md`
  y confirmar que el contenido mergeado trae los cambios
  (`git show origin/qa:<path> | grep -c "27 field types"`).
