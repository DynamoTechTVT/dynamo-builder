# Research: [forms] Skill `forms-builder` (dynamo-builder): catálogo 26 → 27 tipos con `age`, y marcar `datediff/365.25` como anti-patrón

## Contexto

El skill `forms-builder` del plugin `dynamo-builder`
(`plugins/dynamo-builder/skills/forms-builder/SKILL.md`) es el playbook que usa
cualquier agente sin contexto previo para construir formularios en DynamoForms
vía MCP. Documenta el catálogo cerrado de tipos de componente y lo declara
explícitamente sincronizado con `src/types/formComponentTypes.ts` de
`forms-dynamo` (fuente única de verdad, con guard de consistencia en CI).

El ticket #3926 de `forms-dynamo` agregó un componente nativo `age` (Edad) que
lleva ese catálogo de 26 a 27 tipos. Motivo (palabras de Daniel, citadas en
`docs/plans/componente-age-nativo.md`): el patrón manual que el skill enseñaba
hasta ahora — un `calculation` con `operation: "datediff"` (días) encadenado a
otro `calculation` con `operation: "divide"` por `365.25` y `decimalPlaces: 0`
— tiene dos defectos que no se arreglan cambiando el redondeo: `Math.round`
redondea (5 años 8 meses → 6, en vez de 5) y 365.25 es una aproximación que
además se equivoca por un día cerca del cumpleaños. `age` calcula por
aniversario de calendario, truncado, que es como se calcula la edad legal.

`age` ya está mergeado y estable en `forms-dynamo` (verificado contra
`origin/qa` de ese repo, no solo `main`): el tipo está en
`FORM_COMPONENT_TYPES`, el motor SQL autoritativo y el motor TS de vista previa
están en paridad (los dos bugs de regresión que tuvo tras el lanzamiento —
detallados en Hallazgos — ya están cerrados con test de regresión). El skill de
`dynamo-builder`, en cambio, sigue describiendo el catálogo viejo de 26 tipos y
sigue siendo la única fuente que un agente sin contexto va a leer para decidir
cómo calcular una edad — hoy lo dirige hacia el patrón que `age` vino a
reemplazar.

## Hallazgos

### 1. El catálogo del skill está desactualizado en 2 lugares, no 1

- `SKILL.md:3` (frontmatter `description`): "Covers the full component catalog
  (26 field types)".
- `SKILL.md:648-660` (§3, cuerpo): la lista cerrada de 26 tipos, con la nota
  "Cualquier `type` fuera de esa lista no existe — no lo inventes."

Ambos deben pasar a 27 y sumar `age`. El resto de la sección 3 está organizada
en subsecciones temáticas (3.1 Texto libre, 3.2 Selección, 3.3
Adjuntos/imágenes, ..., 3.7 Autogenerado, 3.8 Numérico y cálculo, 3.9 Lógica
condicional, 3.10 Fecha y hora) — `age` no encaja limpio en ninguna: no es
input libre del usuario (como 3.7 `auto_id`, con el que comparte el trato de
"nunca es input, siempre `required: false`") pero tampoco es un cálculo
genérico sobre operandos arbitrarios (como 3.8 `calculation`, con el que
comparte "persiste oculto" y "elegible como operando/controlador numérico"). El
lugar más consistente con el resto del documento es una subsección nueva
inmediatamente después de 3.7 Autogenerado (comparte con `auto_id` el patrón
"nunca input, siempre `required:false`, excluido de bulk upload") o un anexo
a 3.10 Fecha y hora (por el dominio del dato). Cualquiera de las dos es
razonable; lo que hay que evitar es meterlo dentro de 3.8 como si fuera "una
`operation` más de `calculation`" — es justamente la confusión que el
componente nativo vino a resolver.

### 2. Contrato JSON exacto del componente (verificado contra código, no solo el plan)

Fuente: `docs/plans/componente-age-nativo.md` §2 de `forms-dynamo` +
verificación cruzada contra:
- `src/types/formComponentTypes.ts` — `age` en `FORM_COMPONENT_TYPES`.
- `src/components/forms/form-builder/FormComponentEditor.tsx:501-506` — shape
  default al agregar el componente.
- `src/components/forms/form-builder/FormComponentEditor.tsx:657-674` —
  validación del builder (obligatorio `birthDateFieldId`; si `referenceDate` es
  `field`, exige `fieldId` y que no sea el mismo campo que la fecha de
  nacimiento).
- `db/migrations/20260922120000_age_component.sql:34-65` — motor SQL
  autoritativo, `forms_compute_age(p_birth text, p_ref date)`.

```jsonc
{
  "id": "comp-edad",
  "type": "age",
  "label": "Edad",
  "required": false,                 // SIEMPRE false — igual que auto_id, lo genera el servidor
  "hidden": false,                   // se puede ocultar como cualquier derivado; sigue persistiendo (ver Hallazgo 4)
  "age": {
    "birthDateFieldId": "comp-fecha-nacimiento",  // obligatorio, debe ser un componente type:"date" existente
    "referenceDate": { "source": "submission" }
    // o: { "source": "field", "fieldId": "comp-fecha-corte" } — otro componente type:"date", distinto del de nacimiento
  }
}
```

Reglas de valor, todas verificadas contra la migración SQL y el plan (no solo
uno de los dos):
- **Cálculo:** `años = refY − birthY − (1 si (refM, refD) < (birthM, birthD), si no 0)`. Truncado por aniversario de calendario — nunca división ni redondeo.
- **Tipo de dato guardado: número JSON entero** (`34`, no `"34"`). Es distinto
  a propósito de `calculation` (que guarda string) — pedido explícito de
  Daniel ("sale como número").
- Nacimiento vacío/inválido, referencia vacía/inválida, o nacimiento
  **posterior** a la referencia → `null` (sin clave numérica). El builder de
  UI valida esto último como error explícito; el motor SQL simplemente
  devuelve `NULL`.
- **Fecha de referencia por defecto (`source: "submission"`):** `filled_at_local`
  si la respuesta es offline, si no `created_at` de la fila; zona horaria
  `forms.window_timezone` si es distinta de `'UTC'`, si no `America/Bogota`.
  Un UPDATE de `response_data` **no** recalcula contra `now()` — usa el
  `created_at`/`filled_at_local` de la fila, así que editar una respuesta
  vieja no le cambia la edad a la persona.
- **Repeaters:** un nacimiento dentro del mismo repeater que el `age` da un
  valor por instancia (array); una referencia escalar se difunde a todas las
  instancias — mismo patrón que `calculation` (§3.8 actual del skill).
- **Como operando/controlador:** `age` es elegible como operando de
  `calculation` y como controlador de `conditionalDisplay`/`blockingRules`
  (comparación numérica, ej. `< 18`) — verificado en
  `ConditionalDisplayEditor.tsx:68` (está en `ELIGIBLE_CONTROLLER_TYPES`) y
  `FormComponentEditor.tsx:81` (está en `BRANCH_ELIGIBLE_CONTROLLER_TYPES`,
  la whitelist de controladores de rama de `conditional`). Tratarlo igual que
  `calculation` en las tablas de whitelists de controlador del §3.9 actual del
  skill (que ya documenta la divergencia entre las dos listas).

### 3. Exclusiones que el skill ya documenta y hay que extender a `age`

- **Bulk upload (§1.2 del skill actual):** la lista de tipos excluidos de la
  carga masiva ya incluye `calculation` — hay que sumar `age` a esa misma
  lista y a la frase que la introduce. Fuente:
  `src/utils/bulkUploadValidation.ts:75,91` de `forms-dynamo`, que sí excluye
  `age` (junto con `calculation`) de la validación de filas.
- **Persistencia estando oculto (R14, §2 del skill):** la tabla de "tipos que
  SÍ persisten estando oculto" hoy dice "`conditional` y `calculation`" — hay
  que sumar `age` (verificado en `conditionalDisplayUtils.ts:303`:
  `isAutoComputed = component.type === 'calculation' || component.type === 'conditional' || component.type === 'age'`).
- **Validación client-side (§0 del skill, sección de auto_id):** el trato
  "nunca se valida en cliente, se genera server-side" que hoy el skill aplica
  solo a `auto_id` aplica igual a `age` — confirmado en
  `FormRenderer.tsx` (guard `component.type === 'auto_id' || component.type === 'age'`
  tanto en el renderer de solo-lectura como en `validateField`).

## Riesgos

### R-A — Gap real de bulk upload: `age` falta en la lista de exclusión de generación de CSV (bug latente en `forms-dynamo`, no en el skill)

Hay DOS listas de exclusión independientes en `forms-dynamo`, y solo UNA
incluye `age`:

- `src/utils/bulkUploadValidation.ts:75,91` — SÍ excluye `age` (junto con
  `calculation`) al **validar** filas de un CSV ya subido.
- `src/services/bulkUploadService.ts:969-975` (`extractProcessableFields`,
  la función que genera la plantilla CSV descargable) — **NO** incluye `age`
  en su `excludedTypes`:
  ```
  const excludedTypes = ['signature', 'location', 'file_single', 'file_multiple',
    'image_single', 'image_multiple', 'info_text', 'link_required', 'user',
    'role', 'calculation', 'conditional', 'auto_id'];
  ```
  `calculation` y `auto_id` sí están; `age` no.

Consecuencia: la plantilla CSV de un form con un campo `age` va a incluir una
columna para ese campo (contradice el plan original de `forms-dynamo`, que
decía explícitamente "`age` se trata como `calculation`. No es columna de la
plantilla CSV"), mientras que la validación de filas subidas sí lo trata como
excluido. Es una asimetría igual en forma a la que ya causó el incidente
#4877 (una clave que un lado del código lee y el otro no). No es algo que el
skill de `dynamo-builder` pueda corregir — es un bug en `forms-dynamo` — pero
si el skill documenta "age se excluye de bulk upload" sin matizar, un agente
que arme una plantilla CSV para un form con `age` va a ver una columna que no
debería estar ahí y no va a tener forma de saber, solo por el skill, que es un
bug conocido y no una feature. **Recomendación:** el architect debería decidir
si (a) el skill documenta la excepción explícitamente ("bug conocido: la
plantilla CSV SÍ genera columna para `age`, ignorala si aparece") o (b) se abre
un ticket aparte en `forms-dynamo` para agregar `age` a `extractProcessableFields`
y el skill asume el comportamiento ya corregido. Dejo un ticket de backlog
abierto para esto (ver cierre).

### R-B — Dos incidentes de producción ya cerrados, pero relevantes para cómo el skill debe enseñar el contrato

- **#4877** (`docs/plans/componente-edad-age-por-mcp-no-se-calcula-ni-guarda.md`):
  un schema editado con la clave `ageConfig` en vez de `age` (typo) se
  persistía sin validar por el camino MCP (`schema: z.record(z.unknown())`),
  y el motor server-side, ante una config no resoluble, borra la clave en
  silencio — 12 horas de respuestas sin edad, sin ningún error visible.
  **Ya está cerrado**: `mcp/src/tools/write.ts:168-195` ahora rechaza en
  fast-fail (antes de llamar la RPC) cualquier schema con `age`/`calculation`
  bajo una clave no resoluble, con mensaje `DERIVED_CONFIG_INVALID` que nombra
  la clave real. Relevancia para el skill: el ejemplo de contrato que se
  agregue debe usar la clave `age` (no `ageConfig`, `age_config`, ni
  variantes) — vale la pena decirlo explícito, con una nota tipo "el nombre
  de la clave es literal `age`, un typo aquí se rechaza hoy en MCP pero
  antes se guardaba en silencio y perdía el dato calculado".
- **#4728** (`docs/plans/componente-edad-age-ui-no-persiste-en-respuesta.md`):
  divergencias entre el motor TS (vista previa) y el motor SQL (autoritativo)
  alrededor de operandos ocultos y repeaters causaban que la UI mostrara una
  edad que el servidor después descartaba. **Ya está cerrado**: existe
  `shared/derivedFields/age.ts` con `computeAges`, espejo 1:1 del orquestador
  SQL, consumido por `FormRenderer.tsx` (comentario en el código: "el motor
  AUTORITATIVO es SQL... el servidor recalcula al guardar y gana sobre
  cualquier valor que el cliente mande"). No requiere nada del skill más allá
  de mencionar, como ya hace el skill para `calculation`, que el valor
  mostrado en builder/preview es una vista previa y el servidor manda.

Ninguno de los dos bloquea agregar `age` al catálogo — los cito porque son la
evidencia de que el componente es joven (mergeado hace ~1 semana relativa a
este research) y tuvo fricción real; el skill debería transmitir el contrato
con la precisión que esos dos incidentes ya pagaron (nombre de clave exacto,
"servidor gana sobre cliente"), no solo el JSON feliz.

### R-C — Marcar el anti-patrón sin criticar trabajo legítimo ya hecho

El patrón `datediff` + `divide(365.25)` + `decimalPlaces: 0` sigue siendo la
única forma de resolver **otros** casos de diferencia de fechas que no son
"edad en años completos" (por ejemplo, "días transcurridos", que el skill
documenta hoy con el mismo `datediff` en la sección 3.8, ejemplo
`comp-dias-de-plazo`). El anti-patrón específico es **`datediff` (días) →
`divide` por 365.25 → redondeo/truncado manual, para calcular una edad en
años** — no `datediff` en general, que sigue siendo el mecanismo correcto para
diffs de fecha que no son "edad". Al escribir la sección de anti-patrones (§6
del skill) y el ejemplo de `calculation`/`datediff` en §3.8, hay que dejar esa
distinción explícita para no leerse como "no uses `datediff`" cuando el caso de
uso real es otro.

### R-D — Migración de forms existentes: fuera de alcance de este ticket, y ya resuelta para el caso que la originó

El padre #4381 declara este research/skill como un ticket de documentación,
sin tocar forms de clientes. Punto aparte y ya cerrado (otro repo, otra
cadena, ver `forms-dynamo` #4382): los dos forms de ESM que originaron el
reporte (`Registro de Estudiantes`, `Registro de Profesores`) **ya migraron
manualmente en PRODUCCIÓN** del patrón viejo al componente `age`, verificado
en vivo el 2026-09-27. No queda ningún form conocido corriendo el patrón viejo
que este research haya detectado — pero el skill sigue siendo la referencia
que evita que un agente **reintroduzca** el patrón viejo en un form nuevo, que
es exactamente el objetivo de este ticket.

## Recomendación

1. **Actualizar el conteo del catálogo** en `SKILL.md:3` (frontmatter) y
   `SKILL.md:648` (cuerpo, "Los 26 tipos" → "Los 27 tipos") y agregar `age` a
   la lista cerrada de tipos en el bloque de código de esa sección.
2. **Agregar una subsección nueva para `age`**, con el contrato JSON del
   Hallazgo 2 (usando la clave literal `age`, no `ageConfig`), inmediatamente
   después de §3.7 Autogenerado (comparte con `auto_id` el trato "nunca input
   del usuario, `required: false` fijo, excluido de validación cliente") —
   referenciando explícitamente que el valor es servidor-autoritativo y que
   la UI/preview puede divergir momentáneamente del valor final guardado.
3. **Extender las 3 listas ya existentes en el skill** que hoy tratan a
   `calculation`/`auto_id` como casos especiales, para sumar `age`:
   - §1.2, lista de tipos excluidos de bulk upload (con la salvedad de R-A:
     documentar el bug conocido de `bulkUploadService.ts` si no se corrige
     antes en `forms-dynamo`, o confirmar que ya se corrigió al momento de
     escribir el skill).
   - R14 (§2), tabla de tipos que persisten estando `hidden`.
   - Las dos whitelists de controlador elegible en §3.9 (`ELIGIBLE_CONTROLLER_TYPES`
     y `BRANCH_ELIGIBLE_CONTROLLER_TYPES`) — `age` está en ambas, a diferencia
     de `role` que solo está en una.
4. **Marcar el anti-patrón en §6 (Errores comunes)**, con la distinción de
   R-C: "usar `datediff`+`divide(365.25)` para calcular una EDAD en años" es
   el anti-patrón (redondea con `Math.round`, y 365.25 es una aproximación que
   se equivoca por un día cerca del cumpleaños); `datediff` para otros casos
   (días transcurridos, plazos) sigue siendo válido. Puede anclarse cerca del
   ejemplo `comp-dias-de-plazo` existente en §3.8 con una nota cruzada a la
   sección nueva de `age`.
5. **No tocar ningún form de cliente ni proponer una migración** — no es parte
   de este ticket (R-D), y el caso que originó el reporte ya se resolvió en
   otra cadena.
6. Abrí un ticket de backlog (`ver cierre`) para que alguien evalúe si R-A
   (gap de `bulkUploadService.ts`) se corrige en `forms-dynamo` antes o
   después de este PR — no bloquea escribir el skill, pero si el architect
   quiere que el skill documente el comportamiento "corregido" en vez del
   bug conocido, esa dependencia hay que resolverla primero.
