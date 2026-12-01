# firecrawl — Self-Hosted Scraping Stack

Docker Compose stack in [`firecrawl/`](../firecrawl/): Firecrawl API + Playwright + SearXNG + Redis + RabbitMQ + PostgreSQL.
User-facing quick start: [`firecrawl/README.md`](../firecrawl/README.md).

## Services

| Service | Compose name | Port | Role |
|---|---|---|---|
| Firecrawl API | `api` | `3002` | Scrape & search API (`/v1/scrape`, `/v1/search`) |
| Playwright | `playwright-service` | `3000` | Headless Chromium for JS-rendered pages (`/scrape`) |
| SearXNG | `searxng` | `8080` | Metasearch backend for `/v1/search` |
| Redis | `redis` | `6379` | Rate limiting & caching |
| RabbitMQ | `rabbitmq` | `5672` / `15672` | Job queue (NUQ) + management UI |
| PostgreSQL | `nuq-postgres` | `5432` | Job metadata |

Auxiliary worker ports on the API container: `3004` (extract worker), `3005` (worker).

All services use `network_mode: host` — no port mapping, everything talks over `localhost`.

## Request flow

`api` starts via `node dist/src/harness.js --start-docker` → enqueues jobs on RabbitMQ → workers fetch through `playwright-service` (JS pages) or `searxng` (queries) → results cached in Redis → job metadata persisted in `nuq-postgres`. `api` waits on `rabbitmq` health before starting and allows up to `HARNESS_STARTUP_TIMEOUT_MS` (default 120s) for harness boot.

## Proxy split

Two channels, kept separate on purpose:

| Variable | Protocol | Consumed by |
|---|---|---|
| `ALL_PROXY` | `http://...` | Node.js `undici` fetch (api), curl, Python/`requests` (SearXNG) |
| `PROXY_SERVER` | `socks5://...` | Playwright / Chromium (`browser.newContext({ proxy })`) |

Chromium needs SOCKS5 for HTTPS through a proxy; Node.js and Python tooling prefer an HTTP proxy.

`no_proxy` is a comma-separated bypass list applied to both channels. Default: `localhost,127.0.0.1,.local,192.168.0.0/16,172.16.0.0/12`.

## Setup

```bash
cp firecrawl/.env.example firecrawl/.env
$EDITOR firecrawl/.env       # PROXY_SERVER, ALL_PROXY, POSTGRES_PASSWORD, BULL_AUTH_KEY
docker compose -f firecrawl/docker-compose.yaml up -d
docker compose -f firecrawl/docker-compose.yaml ps
```

Secrets that must not stay at defaults: `POSTGRES_PASSWORD`, `BULL_AUTH_KEY`, `searxng/settings.yml:secret_key` (`openssl rand -base64 32`), `PROXY_SERVER`, `ALL_PROXY`.

Optional envs used only for LLM-backed extraction: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `MODEL_NAME`, `MODEL_EMBEDDING_NAME`, `OLLAMA_BASE_URL`.

## Verification

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:3002/
curl -s 'http://localhost:8080/search?format=json&q=test' | head -c 300
curl -s http://localhost:3002/v1/search -H 'Content-Type: application/json' \
  -d '{"query":"example"}'
curl -s http://localhost:3002/v1/scrape -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com","timeout":30000}'
docker compose -f firecrawl/docker-compose.yaml logs -f api
```

RabbitMQ management UI: <http://localhost:15672>.

## Rules

- `network_mode: host` everywhere — never add `ports:` blocks.
- `POSTGRES_PASSWORD` and the hardcoded `NUQ_DATABASE_URL` in `docker-compose.yaml` must agree.
- Keep the proxy split: `ALL_PROXY` (HTTP) for Node/Python, `PROXY_SERVER` (SOCKS5) for Chromium.
- `USE_DB_AUTHENTICATION=false` — no API key needed locally.
- SearXNG is reached via `SEARXNG_ENDPOINT=http://localhost:8080`, JSON API at `/search?format=json&q=...`.
- Playwright caches browsers on `tmpfs` (`/tmp/.cache`, 1 GB, `noexec,nosuid`).
- `firecrawl/.env` is gitignored; only `.env.example` is committed.
