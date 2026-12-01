# docs/

Long-form documentation for this repo. `AGENTS.md` stays short and links here; details live in these files and are read on demand.

| Doc | Covers |
|---|---|
| [firecrawl.md](firecrawl.md) | Self-hosted Firecrawl stack: services, proxy split, setup, verification, rules |
| [skill-authoring.md](skill-authoring.md) | Skill 编写规范：脚本优先、参数化、无敏感信息、检查项 |

## Conventions

- One file per subsystem, named after its top-level directory (`firecrawl/` → `docs/firecrawl.md`).
- Docs here are the single source of truth. Do not restate their content in `AGENTS.md` — link to it.
- User-facing quick starts stay in `<subsystem>/README.md`; this directory is for operational detail an agent needs.
