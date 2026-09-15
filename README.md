# dynamo-claude-plugins

Marketplace de plugins de [Claude Code](https://claude.com/claude-code) del equipo
Dynamo — skills reusables a través de los repos de la organización, instalables por
cualquiera con acceso a este repo.

## Instalar un plugin

```bash
claude plugin marketplace add DynamoTechTVT/dynamo-claude-plugins
claude plugin install forms-builder@dynamo-claude-plugins
```

Reiniciá Claude Code (o corré `/doctor` para confirmar) y listo — la skill queda
disponible en cualquier sesión, invocable como `/forms-builder` o automáticamente
cuando el pedido calza con su descripción.

## Plugins disponibles

| Plugin | Qué hace |
|---|---|
| `forms-builder` | Playbook general y cross-cliente para diseñar y construir formularios de alta calidad en DynamoForms (forms-dynamo) vía sus tools MCP `forms_*` — catálogo completo de componentes, las 4 tipologías de ingreso, y toda la integrabilidad del ecosistema (recursos compartidos, task templates, PK/modos, notificaciones, PDF, storage, analytics, consentimiento, roles). Sistematiza ADR-20 "Dynamo Builder" + las 16 reglas de ADR-22 "Schema Maestro". |

## Actualizar un plugin ya instalado

```bash
claude plugin marketplace update dynamo-claude-plugins
claude plugin update forms-builder@dynamo-claude-plugins
```

## Agregar un plugin nuevo a este marketplace

1. `plugins/<nombre>/.claude-plugin/plugin.json` — manifest (`name`, `version`, `description`, `author`).
2. `plugins/<nombre>/skills/<nombre>/SKILL.md` — la skill, con frontmatter YAML
   (`name`, `description` en inglés, estilo "Use when...").
3. Registrar la entrada en `.claude-plugin/marketplace.json` (`plugins[]`).
4. PR a `main` — este repo no usa el flujo `feature→qa→main` de los repos de
   producto; es un marketplace de plugins, se mergea directo con review liviano.
