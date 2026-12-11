# Learner Licence Tutor: backend

One backend serves the **web app**, the **mobile app** and the **WhatsApp bot**. It handles:

- **Sign-in** with a phone number and a one-time code (sent by WhatsApp or SMS), using JWT access tokens and rotating refresh tokens.
- **Quizzes**:
  - practice by topic, with unseen questions shown first and then the ones you got wrong
  - timed mock tests that follow the real test's rules
  - reviewing mistakes
  - progress by topic and a "ready for the test" signal
- **AI tutor** that answers only from the highway code (RAG), refuses off-topic questions and cites the sections it used. It also explains quiz answers.
- **Any AI model**, set in `config/models.yml`: OpenAI, Anthropic, Google, Ollama (local), OpenRouter, NVIDIA NIM and 100+ more via LiteLLM. Each job has a list of models, and if one fails the next is tried automatically.
- **Payments**: Paynow (EcoCash / OneMoney / web) for 7- and 30-day passes, with a free daily allowance.
- **Production basics**:
  - PostgreSQL + pgvector, Redis-backed rate limits and a background worker
  - Alembic migrations
  - JSON logs with request ids, Prometheus `/metrics`, `/healthz` and `/readyz`
  - Docker images that run as a non-root user
  - the app refuses to start in production with unsafe settings

The design borrows ideas from NVIDIA's AI-Q blueprint (models configured in YAML, RAG layer, Docker/Helm-style deployment, tracing). It is purpose-built rather than forked, because AI-Q is a research agent with no users, quizzes or payments.

```
            ┌───────────── web app ───────────┐
            │            mobile app           │── REST /v1 ──┐
WhatsApp ── webhook /v1/whatsapp/webhook ─────────────────────┤
                                                              ▼
                                   FastAPI (app/)  ──►  PostgreSQL + pgvector
                                     │   │                (users, questions, quizzes,
                     Redis ◄─────────┘   │                 highway-code vectors, payments)
         (rate limits + job queue)       ▼
                 │                 LLM router ──► Anthropic / OpenAI / Gemini / Ollama / ...
                 ▼                 (roles, fallback, circuit breaker)
          worker (arq): WhatsApp replies, payment polling
```

## Quick start (Docker)

```bash
cp .env.example .env        # set JWT_SECRET, ADMIN_API_KEY and at least one AI key
docker compose up -d --build
# load the 400 questions extracted from VID.pdf (the ../extracted folder is mounted read-only)
docker compose exec api llb import-questions /data/extracted/questions.json
docker compose exec api llb models           # shows which AI models are active
open http://localhost:8000/docs              # interactive API documentation
```

## Quick start (no Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head                         # SQLite by default (dev only)
llb import-questions ../extracted/questions.json
uvicorn app.main:app --reload
pytest                                       # 38 tests
```

With `OTP_PROVIDER=console`, sign-in codes are printed in the server log. This only works in development.

## Choosing AI models

Open `config/models.yml`. Each **role** (a job the app needs done) lists models in order of preference:

| Role | Used for |
|---|---|
| `tutor` | answering learners' questions from the highway code |
| `explain` | explaining why a quiz answer is right |
| `query_rewrite` | turning follow-ups ("and for trucks?") into full questions |
| `guard` | checking that a message is about driving |
| `ocr` | reading the scanned highway code PDF (needs a vision model) |
| `embedding` | turning text into vectors for search |

To switch models, set the API key for the provider you want. Models without a key are skipped automatically. To change the order without editing the file:

```bash
LLM_ROLE_TUTOR=gemini-flash,claude-haiku
LLM_ROLE_EMBEDDING=ollama-embed
```

To add a new model, add an entry with `model: <provider>/<model-id>` (see [LiteLLM providers](https://docs.litellm.ai/docs/providers)) and list it under a role. `GET /v1/admin/models` shows what each role will use and why any model is skipped.

**Embeddings:** every model in the `embedding` role must produce vectors of the same size, and `EMBEDDING_DIM` must match it. If you switch to a model with a different size (for example Ollama's `nomic-embed-text`, which uses 768), re-run the migration on a fresh database and re-ingest the highway code.

**Fully local and free:** start the stack with `docker compose --profile local-llm up -d`, then:
- run `docker compose exec ollama ollama pull llama3.1`
- run `docker compose exec ollama ollama pull nomic-embed-text`
- set `OLLAMA_BASE_URL=http://ollama:11434`, `LLM_ROLE_TUTOR=ollama-chat`, `LLM_ROLE_EMBEDDING=ollama-embed` and `EMBEDDING_DIM=768`

## Loading content

**Questions**:

```bash
llb import-questions path/to/questions.json
```

This copies the pictures into `MEDIA_DIR`. Questions flagged during extraction (11) are imported as **drafts** and aren't shown until an admin fixes and activates them with `PATCH /v1/admin/questions/{id}`. Exact repeats (34) are marked as duplicates. Re-importing never overwrites a question an admin has edited.

**Highway code.** The PDF is a scan with no text layer, so it needs reading first:

```bash
llb ocr-pdf Highway_Code_Updated_Version.pdf highway_code.md   # vision AI, resumable
# read highway_code.md and fix any mistakes, then:
llb ingest-highway-code highway_code.md --source highway_code
llb ask "Who gives way at a traffic circle?"                   # try it out
```

## API overview (`/docs` has the full schema)

| | |
|---|---|
| `POST /v1/auth/request-code` → `POST /v1/auth/verify-code` | sign in, get tokens |
| `POST /v1/auth/refresh`, `POST /v1/auth/logout` | rotate or end a session |
| `GET/PATCH /v1/me`, `GET /v1/me/usage`, `GET /v1/me/progress` | profile, limits, progress |
| `GET /v1/topics` | topics with question counts |
| `POST /v1/quizzes` `{mode: practice\|mock\|review, topic?, count?}` | start a quiz |
| `POST /v1/quizzes/{id}/answers` | answer; in practice mode you get feedback straight away, in mock tests at the end |
| `POST /v1/quizzes/{id}/finish`, `GET /v1/quizzes/{id}/results` | results with a breakdown by topic |
| `POST /v1/tutor/ask`, `POST /v1/tutor/explain` | AI tutor |
| `GET /v1/plans`, `POST /v1/payments`, `GET /v1/payments/{id}` | buy a pass |
| `/v1/admin/*` (X-Admin-Key header or an admin user) | review questions, stats, model status |

Errors always look like `{"error": {"code", "message", "request_id"}}`. `402 upgrade_required` means the free limit has been reached.

## WhatsApp setup

1. In Meta's developer console, create a WhatsApp Business app and add a phone number.
2. Set `WHATSAPP_ENABLED=true` and fill in the four `WHATSAPP_*` secrets.
3. Point the webhook at `https://<your-domain>/v1/whatsapp/webhook`, using `WHATSAPP_VERIFY_TOKEN`, and subscribe to `messages`.
4. To send sign-in codes by WhatsApp, create an **authentication** template with a copy-code button, name it `otp_code` (or set `WHATSAPP_OTP_TEMPLATE`), and set `OTP_PROVIDER=whatsapp`.

How the bot behaves:
- A greeting opens the menu.
- Questions with 3 options arrive as one message: the picture, the question and A/B/C buttons. Learners can also type "a", "b" or "c".
- Any other text goes to the tutor.

The webhook checks Meta's signature, handles each message only once even when Meta resends it, and replies through the worker so Meta always gets a fast `200`.

## Payments (Paynow)

Set `PAYNOW_INTEGRATION_ID`, `PAYNOW_INTEGRATION_KEY` and `PAYNOW_AUTH_EMAIL`. Plans and prices are in the `PLANS` setting (default: 7 days for $2, 30 days for $5).

Payment updates arrive at `/v1/payments/paynow/result`. Each update's signature and amount are checked, and the pass is granted only once. The worker also checks pending payments every 2 minutes in case a callback is lost.

**Test the whole flow in Paynow's test mode before going live**, because the integration was built from Paynow's documented protocol and hasn't been run against their servers.

## Going to production

- Run `llb check-config`. The app won't start with `ENVIRONMENT=production` if the JWT secret is weak, the database is SQLite, codes would be printed to the console, or the admin key is missing.
- Put the API behind HTTPS (a load balancer or reverse proxy) and set `TRUST_PROXY_HEADERS=true` and `PUBLIC_BASE_URL`.
- Don't expose `/metrics` publicly. Scrape it from inside your network.
- Serve question pictures from a CDN or S3 by uploading `MEDIA_DIR` there and setting `MEDIA_BASE_URL`. WhatsApp downloads pictures from that URL, so it must be public.
- Scale by running more `api` containers (they share nothing except Postgres and Redis) and more `worker` containers.
- Back up Postgres. AI cost per answer is stored in `tutor_messages.cost_usd`, and `GET /v1/admin/stats` shows the total.

## Tests

`pytest` runs on SQLite. To run against PostgreSQL, set `TEST_DATABASE_URL=postgresql+asyncpg://...` (the database needs the pgvector extension).

The tests cover:
- model fallback and the circuit breaker, plus the real LiteLLM request path
- sign-in, code lockout and refresh-token reuse detection
- practice, mock and review quizzes, free-tier limits and admin edits
- RAG answers and off-topic refusal
- the WhatsApp webhook: signatures, duplicate messages and picture buttons
- Paynow signing, duplicate callbacks and underpayment
- health checks and metrics
