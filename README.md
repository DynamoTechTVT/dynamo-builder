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

Reiniciá Claude Code (o corré `/doctor` para confirmar) y listo — las 7 skills quedan
disponibles en cualquier sesión, invocables por su slash command (`/forms-builder`,
`/xlsform-translator`, `/forms-legacy-migration`, `/analytics-builder`, `/forms-pdf-builder`,
`/ops-planner-builder`, `/bugs-agent`) o automáticamente
cuando el pedido calza con su descripción.

## Plugins disponibles

| Plugin | Skill | Qué hace |
|---|---|---|
| `dynamo-builder` | `forms-builder` | Playbook general y cross-cliente para diseñar y construir formularios de alta calidad en DynamoForms (forms-dynamo) vía sus tools MCP `forms_*` — catálogo completo de 26 tipos de componente, las 4 tipologías de ingreso, y toda la integrabilidad del ecosistema (recursos compartidos, task templates, PK/modos, notificaciones, PDF, storage, analytics, consentimiento, roles, condicionales, repeaters, offline). Sistematiza ADR-20 "Dynamo Builder" + las 16 reglas de ADR-22 "Schema Maestro". |
| `dynamo-builder` | `forms-legacy-migration` | Playbook para clonar/migrar un proyecto completo desde un sistema legado (KontrolID/Smap u otro) hacia DynamoForms usando el pipeline real de `scripts/legacy-migration/` (forms-dynamo): extract → transform → load, promoción QA→PROD, backfill de adjuntos, verificación de paridad y rollback. |
| `dynamo-builder` | `analytics-builder` | Playbook general y cross-cliente para diseñar y construir dashboards en Dynamo Analytics (analytics-dynamo) vía sus tools MCP `analytics_*` — ciclo de vida completo (dataset → relaciones → spec declarativo → motor de queries → acceso → presencia/branding → publicación), 16 reglas accionables derivadas de código real. |
| `dynamo-builder` | `forms-pdf-builder` | Playbook para llevar el formato en papel de un cliente (membrete, logo, paleta, tablas) a una plantilla PDF de DynamoForms: plantilla genérica vs overlay sobre un PDF base, shape verificado del JSON de overlays, qué imprime cada tipo de campo, cómo mapear repetidores a posiciones fijas y cómo adjuntarlo a una notificación. Las plantillas PDF son UI-only (no hay tool MCP). |
| `dynamo-builder` | `ops-planner-builder` | Playbook para montar y operar el plan de trabajo de un cliente en el planner de Ops (ops-dynamo) vía sus tools MCP `ops_*`: proyecto interno como única fuente, proyecto cliente en modo réplica (irreversible), configuración desde plantilla, etapas, campos, estados y sprints, regla de réplica, publicación en Presentation con marca blanca e informe semanal por correo (apagado hasta orden humana). Cada paso con su verificación, errores comunes y límites de seguridad. |
| `dynamo-builder` | `bugs-agent` | Dos playbooks: (1) el estándar para documentar cualquier skill de Claude Code de forma usable por cualquiera con cero contexto previo, y (2) cómo reportar un bug de DynamoForms al DynamoSupport vía MCP con los campos exactos para que despache solo al factory sin quedar bloqueado. |

## Actualizar un plugin ya instalado

```bash
claude plugin marketplace update dynamo-builder
claude plugin update dynamo-builder@dynamo-builder
```

## Agregar un plugin nuevo a este marketplace

1. `plugins/<nombre>/.claude-plugin/plugin.json` — manifest (`name`, `version`, `description`, `author`).
2. `plugins/<nombre>/skills/<skill>/SKILL.md` — una carpeta por skill, con frontmatter YAML
   (`name`, `description` en inglés, estilo "Use when..."). Un plugin puede agrupar varias skills
   relacionadas (ver `dynamo-builder`, que agrupa 4).
3. Registrar la entrada en `.claude-plugin/marketplace.json` (`plugins[]`).
4. PR a `main` — este repo no usa el flujo `feature→qa→main` de los repos de
   producto; es un marketplace de plugins, se mergea directo con review liviano.
