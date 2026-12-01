# misc — Agent Guide

Infrastructure configs, docs, and reusable skills.

## Layout

| Path | Contents |
|---|---|
| `firecrawl/` | Self-hosted Firecrawl stack (compose + SearXNG settings) |
| `skills/` | Portable skill definitions (`<name>/SKILL.md`) |
| `prompts/` | Standalone prompt files |
| `docs/` | Long-form docs — **read the relevant file before changing a subsystem** |

`AGENTS.md` holds only routing; anything longer lives in `docs/` and is linked, never restated.

## Docs index

- [docs/firecrawl.md](docs/firecrawl.md) — services, ports, proxy split, setup, verification, rules
- [docs/skill-authoring.md](docs/skill-authoring.md) — 编写规范，改 `skills/` 前先读

## Skills

`skills/<name>/SKILL.md` is the portable form — bundled scripts go in `scripts/`, long notes in `references/`. Pi does not scan this directory automatically; add `{"skills": ["../skills"]}` to `.pi/settings.json` to make it discoverable.
