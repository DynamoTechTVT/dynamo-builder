# dynamo-builder

Marketplace público de plugins de [Claude Code](https://claude.com/claude-code) de Dynamo:
playbooks para construir sobre el ecosistema Dynamo (DynamoForms, Dynamo Analytics) con el
conector MCP de Dynamo (`https://mcp.dynamotech.co/mcp`), usando los permisos de tu propia cuenta.

## Requisitos

- Claude Code (o Claude con soporte de plugins).
- El conector MCP de Dynamo agregado a tu sesión (`https://mcp.dynamotech.co/mcp`) e iniciado con
  tu cuenta de Dynamo. Las skills llaman las tools `forms_*`, `analytics_*` y `dynamo_*` de ese
  conector: lo que puedas hacer depende de los permisos que tu organización te dio.

## Instalar

```bash
claude plugin marketplace add DynamoTechTVT/dynamo-builder
claude plugin install dynamo-builder@dynamo-builder
```

El repo es público: no hace falta cuenta de GitHub ni SSH. Reiniciá Claude Code (o corré
`/doctor` para confirmar) y listo: las 5 skills quedan disponibles en cualquier sesión,
invocables por su slash command (`/forms-builder`, `/xlsform-translator`, `/analytics-builder`,
`/forms-pdf-builder`, `/bugs-agent`) o automáticamente cuando el pedido calza con su descripción.

## Skills del plugin `dynamo-builder`

| Skill | Qué hace |
|---|---|
| `forms-builder` | Playbook para diseñar y construir formularios en DynamoForms vía las tools MCP `forms_*`: los 29 tipos de componente en producción, las 4 tipologías de ingreso y toda la integrabilidad — recursos compartidos, plantillas de tarea y tareas, cascadas entre forms, reglas programadas, notificaciones, PDF, adjuntos, carga M2M, Analytics, consentimiento y roles. |
| `xlsform-translator` | Leer, inventariar y traducir XLSForms (ODK/KoBo/Smap/KontrolID) a borradores de schema de DynamoForms, uno o un lote, con el script determinista `scripts/xlsform_translate.py` (inventario, grafo de fuentes, borrador validado, trazas). |
| `analytics-builder` | Playbook para dashboards en Dynamo Analytics vía las tools MCP `analytics_*`: ciclo de vida completo, las 13 fuentes del motor (incluida la de tareas de Forms), diseño v2, acceso por roles de Forms y publicación. |
| `forms-pdf-builder` | Llevar el formato en papel de un cliente a una plantilla PDF de DynamoForms (genérica u overlay sobre un PDF base): plantillas y PDF base por MCP, la notificación con el PDF adjunto, shape del overlay y mapeo de repetidores. |
| `bugs-agent` | Cuando algo parece fallar: descartar con lecturas si es un permiso, una configuración o el ambiente; reproducir sin escribir datos; proponer tipo y severidad según la Política de Soporte; redactar un reporte accionable sin secretos ni datos personales, y enviarlo a soporte (el Formulario de Soporte en DynamoForms, que es el canal oficial, o el grupo de WhatsApp si el formulario no está disponible). |

Lo que estas skills no cubren (alta de organizaciones y proyectos, tokens de máquina, migración de
datos de un sistema legado) lo hace el equipo de Dynamo: pedíselo a tu contacto.

## Actualizar

```bash
claude plugin marketplace update dynamo-builder
claude plugin update dynamo-builder@dynamo-builder
```

Si lo habías registrado antes por SSH (`git@github.com-dynamo:DynamoTechTVT/dynamo-builder.git`),
sigue funcionando; para pasar a HTTPS: `claude plugin marketplace remove dynamo-builder` y volvé a
agregarlo con el comando de arriba.

## Contribuir (equipo Dynamo)

1. Una carpeta por skill en `plugins/dynamo-builder/skills/<skill>/SKILL.md`, con frontmatter YAML
   (`name`, `description` en inglés, estilo "Use when...").
2. Subir `version` en `plugins/dynamo-builder/.claude-plugin/plugin.json` (sin bump,
   `claude plugin update` no refresca el cache) y mantener la misma `description` (<1024
   caracteres) en `plugin.json` y `.claude-plugin/marketplace.json`.
3. **El repo es público.** Nada de UUIDs reales, nombres de clientes, personas, hosts o recursos
   internos, procedimientos solo de staff ni referencias al board interno: eso va al plugin privado
   del equipo. Los ejemplos son genéricos e inventados.
4. PR `feature→qa` y después `qa→main`. El marketplace sirve `main`: un cambio llega a los usuarios
   recién al promover a `main`.
