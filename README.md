# Arbiter

Arbiter is an explainable credit decisioning engine. A loan application
comes in with supporting documents; the system extracts structured data
from those documents, pulls (mocked) bureau data, runs a deterministic
decision, explains the outcome in plain language, and routes anything
it isn't confident about to a human reviewer. Every decision is
traceable and auditable.

The LLM in this system never makes the credit decision — it only
extracts data and writes explanations. Deterministic rules decide.
That's the core design choice the rest of the project follows from.

## Setup

`.env` is gitignored and never committed — copy the example and fill it
in before running the app:

```bash
cp .env.example .env
```

`OPEN_AI_KEY` is the only value you must set — the app won't start
without it. Everything else in `.env.example` (`DATABASE_URL`,
`REDIS_HOST`/`REDIS_PORT`/`REDIS_DB`, `LOAD_TEST_MODE`) already has a
working default and only needs changing if your local setup differs.

## Run with Docker Compose

This brings up Postgres, Redis, Jaeger (tracing), runs the database
migration automatically, then starts the app — one command, nothing
installed locally except Docker:

```bash
docker compose up --build
```

`OPEN_AI_KEY` must be set in your shell environment or `.env` before
running this — compose fails fast with a clear message if it's missing,
rather than starting half-configured.

Once it's up:
- **http://localhost:8080** — the demo UI (try a bundled sample document)
- **http://localhost:8000/docs** — the API reference (Swagger UI)
- **http://localhost:16686** — Jaeger, showing traces once a few requests
  have gone through

### Container layout

- **frontend** — nginx serving the static demo page, reverse-proxying
  `/route/*`, `/samples/*` and `/docs` to `rest` so the browser only ever
  talks to one origin.
- **rest** — the FastAPI app (routes, controllers, services) — everything
  this project has built so far.
- **business-logic** — a stub service right now (one health endpoint, see
  `business-logic/main.py`), called over HTTP by `rest`. It exists to
  practice a real multi-container/Kubernetes topology before any actual
  decisioning logic moves into it.
- **postgres** / **redis** / **jaeger** — unchanged.

Qdrant (the vector store used for RAG retrieval) runs embedded inside the
`rest` process itself, not as a separate service — its data is kept in a
named volume (`qdrantdata`) so it survives container restarts.

## Use Arbiter from Claude (MCP)

The app also serves an MCP server at **http://localhost:8000/mcp** with
one tool, `check_eligibility(document_text)`. Pass it a loan application's
text and it returns `"eligible": "yes" | "conditional" | "no" |
"needs_review"`, along with the verdict, the confidence and every rule
result.

The check is read-only. Nothing is saved, so the same document can be
checked any number of times. Claude never decides eligibility: the same
deterministic rules as the REST pipeline do.

### Login (OAuth 2.1)

Arbiter acts as its own OAuth authorization server, the same role Google
plays in "Sign in with Google". Claude Code is the OAuth client. The
flow:

1. Claude Code discovers the auth endpoints from
   `/.well-known/oauth-authorization-server` and registers itself
   (`/register`).
2. It opens your browser at `/authorize`, which redirects to Arbiter's
   email/password page at `/login`.
3. After a correct login, Arbiter redirects back to Claude Code with a
   one-time code. Claude Code exchanges the code for an access token and
   a refresh token at `/token` (PKCE protects the exchange).
4. Every MCP call sends `Authorization: Bearer <token>`. Tools can see
   which email is calling.

Only one login is accepted: set it in `.env` before starting the app:

```bash
MCP_LOGIN_EMAIL=you@example.com
MCP_LOGIN_PASSWORD=choose-something
```

Clients, codes and tokens are kept in memory, so after the app restarts
Claude has to sign in again.

### Connect Claude Code

With the app running (locally or via `docker compose up`):

```bash
claude mcp add --transport http arbiter http://localhost:8000/mcp
```

Then run `/mcp` inside Claude Code, pick **arbiter**, and sign in on the
page that opens. To try it, paste a document from `sample-documents/`
and ask Claude whether the applicant is eligible: file 7 → yes, file 8 →
conditional, file 6 → no.

### Add it as a custom connector (claude.ai / Claude Desktop)

Custom connectors are called from Anthropic's cloud, not from your
machine, so `localhost` won't work. Put the app behind a free HTTPS
tunnel first. A Cloudflare quick tunnel needs no account:

```bash
brew install cloudflared
cloudflared tunnel --url http://localhost:8000
# prints something like https://random-words.trycloudflare.com
```

1. Set `MCP_BASE_URL=https://random-words.trycloudflare.com` in `.env`,
   then restart the app. Arbiter builds the login redirect and the OAuth
   discovery URLs from this value.
2. In Claude, go to **Settings → Connectors → Add custom connector**.
   Name it `Arbiter` and use the URL
   `https://random-words.trycloudflare.com/mcp`.
3. Click **Connect** and sign in on Arbiter's login page.

Caveats:
- A quick tunnel gets a new URL every time it starts. Each time, repeat
  step 1 and re-add the connector.
- While the tunnel is up, the whole app is public, including the
  unauthenticated `/route/*` REST endpoints. Only MCP is behind the
  login. Stop the tunnel when you're done.
