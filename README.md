# SupportPilot

SupportPilot helps a support team answer customer questions from its own documents. Team members upload a knowledge base, ask questions in the answer studio, and review the cited source excerpts. When the documents do not support an answer, the API returns a handoff signal.

## What is included

- **Web app** — a concise landing page, account signup and login, workspace switching, linked dashboard sections, business settings, answer analytics, document upload, cited answers, handoff indicators, and persistent light or dark theme.
- **API** — FastAPI routes for authentication, workspace access and settings, document ingestion, cited answers, and workspace analytics.
- **Knowledge pipeline** — background PDF, text, and Markdown parsing, chunking, embeddings, and workspace-scoped retrieval with PostgreSQL and pgvector.
- **Security** — cookie sessions, CSRF checks, workspace membership checks, and PostgreSQL row-level security.
- **Local stack** — Docker Compose services for PostgreSQL, Redis, migrations, the API, and the document worker.

Each business uses its own workspace, with separate documents, answer activity, website origins, confidence threshold, and accent color. Analytics count answered questions and hand-offs without storing the question text. The answer studio is an internal team dashboard. An embeddable customer widget, stored conversations, and a human inbox are not included yet. By default, local development uses mock answer and embedding providers for offline flow checks; the mock answerer is not a measure of production answer quality. To use Gemini locally, set `ANSWER_PROVIDER=gemini` and provide `GEMINI_API_KEY`. The API sends the retrieved document excerpts and filenames to Gemini when answering.

## Architecture

```text
Browser (apps/web) ── HTTP + cookie session ──▶ FastAPI (services/api)
                                                   │
                              ┌────────────────────┼───────────────────┐
                              ▼                    ▼                   ▼
                         PostgreSQL              Redis         Gemini/Anthropic/OpenAI
                         + pgvector        task queue/cache     (configured providers)
                              ▲
                              └──── Celery document worker
```

The web app is a small, dependency-free JavaScript application. It talks to the API at port `8000`; the local web server uses port `5173`. API routes, business logic, and persistence stay in the backend layers. PostgreSQL row-level security provides tenant isolation in addition to API authorization.

The workspace selector switches the active business. Sidebar links open separate Overview, Answer studio, Knowledge base, Analytics, and Workspace settings pages. Workspace owners can edit the business name, accent color, answer threshold, and allowed widget origins; agents can view those settings. The answer threshold controls when retrieved sources qualify for generated answers. Analytics are isolated by workspace and show question outcomes over 7, 30, or 90 days.

## Requirements

- Docker Desktop or another Docker Compose runtime
- Node.js 24 or newer for the web app
- `uv` and Python 3.12 or newer for local API development and checks

## Run locally

1. Create the API environment file and replace every `CHANGE_ME` value with a unique local value. Use URL-safe database passwords because Compose inserts them into database URLs.

   ```bash
   cp .env.example .env
   ```

2. Start PostgreSQL, Redis, migrations, the API, and the document worker:

   ```bash
   make up
   ```

3. In a second terminal, start the web dashboard:

   ```bash
   cd apps/web
   npm run dev
   ```

4. Open [http://127.0.0.1:5173](http://127.0.0.1:5173), create an account, create a workspace, and upload a PDF, TXT, or Markdown file. After it is indexed, ask a question answered by the document and check the cited excerpt. Also try a question that the document cannot answer to see the handoff state.

The API is available at [http://127.0.0.1:8000](http://127.0.0.1:8000). Interactive API documentation is at `/docs` in local development. Keep the browser and API on the same hostname (`127.0.0.1`) so session cookies are sent correctly. `COOKIE_SECURE=false` and the two local CORS origins are already set in `.env.example`.

The analytics endpoint is `GET /api/v1/workspaces/{workspace_id}/analytics?days=30`. It requires workspace membership and accepts `days=7`, `30`, or any value through `90`. The workspace settings endpoint is `PATCH /api/v1/workspaces/{workspace_id}` and is owner-only.

To stop the services, run `docker compose down` from the repository root. Add `-v` only when you intend to delete the local database and Redis volumes.

## Development checks

Run the web tests from the web app directory:

```bash
cd apps/web
npm test
```

Set up the API environment and dependencies from the repository root:

```bash
make setup
```

Then run the backend checks:

```bash
make lint
make typecheck
make test
make audit
```

The API integration tests need PostgreSQL 14 or newer. They create a scratch database and restricted application role using the `TEST_ADMIN_DSN` and `TEST_APP_PASSWORD` environment variables. See the test configuration in `services/api` before running them.

GitHub Actions runs the web tests, API lint and type checks, API tests with PostgreSQL, dependency audit, and secret scan on pull requests.

## Configuration

Configuration is read from environment variables. `.env.example` documents local settings and must remain free of real credentials.

| Variable | Local default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `local` | Application environment |
| `API_PORT` | `8000` | Host port for the local API container |
| `COOKIE_SECURE` | `false` | Use insecure cookies only for local HTTP development |
| `CORS_ORIGINS` | localhost and 127.0.0.1 web origins | Origins allowed to make credentialed API requests |
| `EMBEDDING_PROVIDER` | `mock` | Use `openai` for configured production embeddings |
| `ANSWER_PROVIDER` | `mock` | Use `anthropic` or `gemini` for model-generated answers |
| `OPENAI_API_KEY` | empty | OpenAI key when using OpenAI embeddings |
| `ANTHROPIC_API_KEY` | empty | Anthropic key when using Anthropic answers |
| `GEMINI_API_KEY` | empty | Google AI Studio key when using Gemini answers |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | Gemini model used by the Interactions API |

Production and staging require secure cookies and configured provider credentials. Review each provider’s data handling and contractual terms before sending customer documents to it.

## Repository map

```text
apps/web/       Browser dashboard, static server, and web tests
services/api/   FastAPI application, background worker, migrations, and API tests
infra/          PostgreSQL role bootstrap and infrastructure configuration
docs/           Architecture decisions, security notes, and evaluation material
.github/        CI workflow and repository automation
```

## Current limits

- Conversations and chat history are kept in browser memory for the current session; the backend does not persist them.
- Document indexing is asynchronous. A failed worker task can leave an upload pending until a recovery and re-enqueue mechanism is added.
- Authentication and answer rate limits are in-process and fit a single API replica. Multiple replicas need shared rate limiting.
- Retrieval uses cosine similarity with a top-five limit. Hybrid search, reranking, and broader answer evaluations are future work.
- The development evaluation uses four synthetic examples and mock vectors. It does not establish production answer quality, latency, or cost.
- Logout clears the browser cookie, but a copied stateless session token remains valid until expiry.

For the threat model and security details, see [docs/security.md](docs/security.md). For the tenant isolation decision, see [ADR 0001](docs/adr/0001-tenant-isolation-with-row-level-security.md).
