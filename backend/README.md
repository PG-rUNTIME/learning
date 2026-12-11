# Learner Licence Tutor: backend

One backend serves the **web app** (`../web`) and the **WhatsApp bot**. It handles:

- **Email + password accounts.** Learners create an account and sign in with their email and a password (`/v1/auth/register`, `/v1/auth/login`). Passwords are hashed with Argon2id; weak and common passwords are refused; sign-in is limited to 10 attempts per account per 15 minutes plus per-IP limits; wrong email and wrong password give the same message. The backend issues its own JWT access token and rotating refresh token, and changing a password ends every other session. "Continue with Google" is optional (`GOOGLE_CLIENT_IDS`), and phone + one-time-code sign-in is available but off by default.
- **A full course built from the highway code**: 14 modules, 34 lessons, about 2 hours of narrated, animated video (2-7 minutes a lesson). Lessons mix 13 kinds of scene: road-scene animations (30 situations, with day, dusk, rain and night and different camera angles), real sign pictures and close-ups, the rule quoted word for word, in-video questions that pause for the learner's answer, walk-throughs of real VID test questions, step-by-step procedures, right-vs-wrong comparisons and more. Every rule in a lesson's sections must be taught, and every lesson is fact-checked against the code. Each lesson is followed by quick checks, flashcards and the real test questions for that section. A sign library has all 124 signs from the code.
- **Explanations grounded in the highway code**: every test question is tied to the section that answers it, with an explanation that quotes the rule. Doubtful questions are flagged for admin review.
- **Study plan**: the learner enters their VID test date and daily minutes; lessons are spread over the days left, followed by mock tests and the final exam.
- **Final exam**: a fresh 25-question paper mixing signs, pictures and written questions, unlocked after all lessons and one passed mock test.
- **Quizzes**:
  - practice by topic or by question type (road signs, picture scenarios, written), with unseen questions shown first and then the ones you got wrong
  - section quizzes for a lesson or module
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
            ┌──── web app (Next.js, ../web) ───┐
            │ Email + password sign-in→cookies │── REST /v1 ──┐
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
cp .env.example .env        # set JWT_SECRET, ADMIN_API_KEY, WEB_PROXY_SECRET and at least one AI key
docker compose up -d --build
# load the 400 questions extracted from VID.pdf (the ../extracted folder is mounted read-only)
docker compose exec api llb import-questions /data/extracted/questions.json
docker compose exec api llb models           # shows which AI models are active
open http://localhost:8000/docs              # interactive API documentation
open http://localhost:3000                   # the web app: choose "Create account"
docker compose exec api llb make-admin you@example.com   # after creating your account
```
Google sign-in is optional; to add it later see `../web/README.md`.

## Quick start (no Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head                         # SQLite by default (dev only)
llb import-questions ../extracted/questions.json
uvicorn app.main:app --reload
pytest                                       # 69 tests
```

Learners create accounts with email + password. To try phone sign-in as well, set `PHONE_LOGIN_ENABLED=true`. With
`OTP_PROVIDER=console`, the codes are printed in the server log, which only works in development.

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
llb ingest-highway-code highway_code.md --source "Highway Code"
llb ask "Who gives way at a traffic circle?"                   # try it out
```

**The course.** Everything the course needs is already in `content/` (lesson scripts, 272 voiceover clips, question
explanations) and `../extracted/signs` (the 124 sign pictures cut from the code). Load or refresh it with:

```bash
llb import-course --signs ../extracted/signs      # safe to re-run; start.sh does it on every start
```

To change or rebuild the course:

| Step | Command | What it does |
|---|---|---|
| 1 | edit `content/course_outline.yml` | modules, lessons and the highway code sections each lesson teaches |
| 2 | `llb build-course highway_code.md ../extracted/signs [--only l0302] [--force]` | the `author` AI role first lists every rule in the lesson's sections, then writes a 3-7 minute script that must teach each one. The script is checked (quotes word for word, numbers in the code, real signs and animations, varied scenes, no stock phrases, long enough) and fact-checked by a second AI pass; problems are fed back until it passes |
| 2b | `llb check-course highway_code.md ../extracted/signs [--fix]` | fact-checks finished lessons again; `--fix` rewrites only the scenes that claim something the code doesn't say |
| 3 | `llb narrate-course [--only l0302]` | records the voiceover (Gemini voice `TTS_VOICE`, default Achird, with `GEMINI_API_KEY`). Only scenes whose words changed are re-recorded |
| 4 | `llb ground-questions questions.json highway_code.md ../extracted/signs` | ties each test question to its section, classifies it (sign, picture, written) and writes the explanation with a checked quote |
| 5 | `llb import-course --signs ../extracted/signs` | loads it all |

Lesson files are plain JSON in `content/lessons/`, so you can also fix wording by hand and run steps 3 and 5.
Building the whole course costs about US$5-8 with Gemini; recording the voiceover costs well under US$1.

## API overview (`/docs` has the full schema)

| | |
|---|---|
| `POST /v1/auth/register` `{email, password, name?}` | create an account and get tokens |
| `POST /v1/auth/login` `{email, password}` | sign in and get tokens |
| `POST /v1/auth/password` `{current_password, new_password}` | change (or add) your password; ends your other sessions |
| `GET /v1/auth/methods` | which sign-in options are switched on |
| `POST /v1/auth/google` | sign in with a Google ID token (only if `GOOGLE_CLIENT_IDS` is set) |
| `POST /v1/auth/request-code` → `POST /v1/auth/verify-code` | phone sign-in (only when `PHONE_LOGIN_ENABLED=true`) |
| `POST /v1/auth/refresh`, `POST /v1/auth/logout` | rotate or end a session |
| `GET/PATCH /v1/me`, `GET /v1/me/usage`, `GET /v1/me/progress` | profile, limits, progress |
| `GET /v1/topics` | topics with question counts |
| `GET /v1/course`, `GET /v1/lessons/{id}`, `POST /v1/lessons/{id}/complete` | the course, a narrated lesson, marking it done |
| `GET /v1/signs`, `GET /v1/question-formats` | sign library; question types with counts |
| `GET/PUT /v1/me/plan` `{test_date, daily_minutes}` | the learner's study plan |
| `GET /v1/final-exam` | whether the final exam is unlocked and the best result |
| `POST /v1/quizzes` `{mode: practice\|mock\|review\|section\|final, topic?, format?, lesson_id?, module_id?, count?}` | start a quiz |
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

- Run `llb check-config`. The app won't start with `ENVIRONMENT=production` if the JWT secret is weak, the database is SQLite, no sign-in method is switched on, codes would be printed to the console, or the admin key is missing.
- Create your account in the app, then give it admin rights with `llb make-admin you@example.com`. (`ADMIN_EMAILS` applies only to Google sign-ins, because anyone could register someone else's address with a password.)
- Reset a learner's forgotten password with `llb set-password learner@example.com`. It also signs them out everywhere.
- Set the same `WEB_PROXY_SECRET` for the API and the web app, so per-IP limits apply to each learner instead of to the web server.
- Put the API behind HTTPS (a load balancer or reverse proxy) and set `TRUST_PROXY_HEADERS=true` and `PUBLIC_BASE_URL`.
- Don't expose `/metrics` publicly. Scrape it from inside your network.
- Serve question pictures from a CDN or S3 by uploading `MEDIA_DIR` there and setting `MEDIA_BASE_URL`. WhatsApp downloads pictures from that URL, so it must be public.
- Scale by running more `api` containers (they share nothing except Postgres and Redis) and more `worker` containers.
- Back up Postgres. AI cost per answer is stored in `tutor_messages.cost_usd`, and `GET /v1/admin/stats` shows the total.

## Tests

`pytest` runs on SQLite. To run against PostgreSQL, set `TEST_DATABASE_URL=postgresql+asyncpg://...` (the database needs the pgvector extension).

The tests cover:
- model fallback and the circuit breaker, plus the real LiteLLM request path
- the course: import, free/paid module locks, lessons with audio and signs, section quizzes, practice by type, final-exam unlocking, the study plan, and the lesson checker rejecting made-up quotes
- email + password: sign-up, sign-in, duplicate emails, weak passwords, identical errors for wrong email or password, the per-account limit, password changes ending other sessions, and an email's real owner taking it back via Google
- Google sign-in: wrong app, wrong issuer, expired, unverified email, forged signature and domain limits
- phone sign-in, code lockout, and refresh-token reuse detection with a short grace window for parallel requests (never for deliberately ended sessions)
- practice, mock and review quizzes, free-tier limits and admin edits
- RAG answers and off-topic refusal
- the WhatsApp webhook: signatures, duplicate messages and picture buttons
- Paynow signing, duplicate callbacks and underpayment
- health checks and metrics
