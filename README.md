# dynamo-builder

Marketplace de plugins de [Claude Code](https://claude.com/claude-code) del equipo
Dynamo — skills reusables a través de los repos de la organización, instalables por
cualquiera con acceso a este repo.

## Instalar un plugin

```bash
claude plugin marketplace add git@github.com-dynamo:DynamoTechTVT/dynamo-builder.git
claude plugin install dynamo-builder@dynamo-builder
```

> **Registrar por SSH, no por HTTPS.** El repo es privado: la forma corta
> `claude plugin marketplace add DynamoTechTVT/dynamo-builder` registra la URL HTTPS y después
> `marketplace update` falla con `Repository not found`, porque el CLI corre git fuera de
> `~/dev/Dynamo/**` y el credential helper por carpeta no resuelve. `github.com-dynamo` es el
> alias SSH de la cuenta Dynamo en `~/.ssh/config`; si tu alias es otro, usá el tuyo.

Reiniciá Claude Code (o corré `/doctor` para confirmar) y listo — las 8 skills quedan
disponibles en cualquier sesión, invocables por su slash command (`/client-onboarding`,
`/forms-builder`, `/xlsform-translator`, `/forms-legacy-migration`, `/analytics-builder`,
`/forms-pdf-builder`, `/ops-planner-builder`, `/bugs-agent`) o automáticamente
cuando el pedido calza con su descripción.

## Plugins disponibles

| Plugin | Skill | Qué hace |
|---|---|---|
| `dynamo-builder` | `client-onboarding` | Paso 0 de todo builder: alta de un cliente por MCP — verificar sesión y ambiente, organización, proyecto, apps habilitadas, personas e `is_admin`, acceso por app, roles de Forms, acceso a Analytics e inicialización de PQRS/CRM — con lo que es irreversible o no idempotente y lo que exige global-admin. |
| `dynamo-builder` | `forms-builder` | Playbook general y cross-cliente para diseñar y construir formularios en DynamoForms (forms-dynamo) vía sus tools MCP `forms_*` (73 en el paquete, 72 en el gateway): los 27 tipos de componente en PROD, las 4 tipologías de ingreso y toda la integrabilidad — recursos compartidos, plantillas de tarea y tareas, cascadas entre forms, reglas programadas (motor M1), notificaciones custom y webhooks por MCP, PDF, adjuntos, ingreso M2M, Analytics, consentimiento y roles. Sistematiza ADR-20 "Dynamo Builder" + las 16 reglas de ADR-22 "Schema Maestro". |
| `dynamo-builder` | `xlsform-translator` | Leer, inventariar y traducir XLSForms (ODK/KoBo/Smap/KontrolID) a borradores de schema de DynamoForms, uno o un lote, con el script determinista `scripts/xlsform_translate.py` (inventario, grafo de fuentes, borrador validado, trazas). |
| `dynamo-builder` | `forms-legacy-migration` | Cargar DATOS de un sistema legado (KontrolID/Smap u otro) en un proyecto DynamoForms con el pipeline real de `scripts/legacy-migration/` (forms-dynamo): extract → transform → load por la API M2M, efectos laterales (cascadas y reglas programadas que el `p_skip_notifications` no apaga), promoción QA→PROD, backfill de adjuntos, paridad y rollback. |
| `dynamo-builder` | `analytics-builder` | Playbook general y cross-cliente para dashboards en Dynamo Analytics (analytics-dynamo) vía sus tools MCP `analytics_*` (57 en el paquete, 54 en el gateway): ciclo de vida completo, las 13 fuentes del motor —incluida la de tareas de Forms—, diseño v2, acceso por roles de Forms y publicación. |
| `dynamo-builder` | `forms-pdf-builder` | Llevar el formato en papel de un cliente a una plantilla PDF de DynamoForms (genérica u overlay sobre un PDF base): plantillas y PDF base por MCP, crear la notificación con el PDF adjunto por MCP (`forms_create_custom_notification`), shape verificado del overlay y mapeo de repetidores. |
| `dynamo-builder` | `ops-planner-builder` | Playbook para montar y operar el plan de trabajo de un cliente en el planner de Ops (ops-dynamo) vía sus tools MCP `ops_*`: proyecto interno como única fuente, proyecto cliente en modo réplica (irreversible), configuración desde plantilla, etapas, campos, estados y sprints, regla de réplica, publicación en Presentation con marca blanca e informe semanal por correo (apagado hasta orden humana). Cada paso con su verificación, errores comunes y límites de seguridad. |
| `dynamo-builder` | `bugs-agent` | Dos playbooks: (1) el estándar para documentar cualquier skill de Claude Code de forma usable por cualquiera con cero contexto previo, y (2) cómo reportar un bug de DynamoForms al DynamoSupport vía MCP (intake → raíz en backlog → cadena del factory) y el respaldo con `ops_add`. |

## Actualizar un plugin ya instalado

```bash
claude plugin marketplace update dynamo-builder
claude plugin update dynamo-builder@dynamo-builder
```

## Agregar un plugin nuevo a este marketplace

1. `plugins/<nombre>/.claude-plugin/plugin.json` — manifest (`name`, `version`, `description`, `author`).
2. `plugins/<nombre>/skills/<skill>/SKILL.md` — una carpeta por skill, con frontmatter YAML
   (`name`, `description` en inglés, estilo "Use when..."). Un plugin puede agrupar varias skills
   relacionadas (ver `dynamo-builder`, que agrupa 8).
3. Registrar la entrada en `.claude-plugin/marketplace.json` (`plugins[]`).
4. Subir `version` en `plugin.json` (sin bump, `claude plugin update` no refresca el cache) y
   mantener la misma `description` (<1024 caracteres) en `plugin.json` y `marketplace.json`.
5. PR `feature→qa` y después `qa→main` (flujo de Dynamo desde 2026-09-27). El marketplace sirve
   `main`: un cambio llega a los usuarios recién al promover a `main`.
6. Copiar cada `SKILL.md` tocado a `Contextos/apps/marca-tooling/dynamo-builder/skills/` en el
   mismo cierre: el plugin es la fuente y Contextos es copia idéntica (diff vacío).
