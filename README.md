<div align="center">

# 🚦 Learner Licence Tutor

**Pass the Zimbabwe VID learner's licence test.** A complete study platform: a narrated video course, 400 real test
questions, mock exams, and an AI tutor that answers only from the Highway Code.

[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com)
[![shadcn/ui](https://img.shields.io/badge/shadcn%2Fui-000000?logo=shadcnui&logoColor=white)](https://ui.shadcn.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16_+_pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)](https://redis.io)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00?logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org)
[![LiteLLM](https://img.shields.io/badge/LiteLLM-any_AI_model-7C3AED)](https://litellm.ai)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)

</div>

<p align="center">
  <img src="docs/screenshots/overview.png" alt="Learner dashboard" width="900">
</p>

## ✨ Features

| | |
|---|---|
| 🎓 **Narrated video course** | 14 modules and 34 lessons built from the Highway Code, about 2 hours of voiced, animated video with in-video questions, flashcards and quick checks. |
| 📝 **400 real test questions** | Extracted from the VID practice papers, each tied to the Highway Code section that answers it, with an explanation. |
| ⏱️ **Mock tests and final exam** | Timed 25-question papers that follow the real test's rules (22 to pass), plus a final exam unlocked by finishing the course. |
| 🪧 **All 124 road signs** | Browse by category, search, or test yourself with flashcards. |
| 🤖 **AI tutor (RAG)** | Answers only from the Highway Code, cites the sections it used, and refuses off-topic questions. |
| 📅 **Study plan** | Enter your test date and daily minutes; lessons, mock tests and the exam are scheduled day by day. |
| 🔌 **Any AI model** | OpenAI, Anthropic, Google, Ollama (fully local), OpenRouter, NVIDIA NIM and 100+ more through LiteLLM, with automatic fallback. |
| 💬 **WhatsApp bot** | The same backend serves a WhatsApp channel. |
| 🛡️ **Production basics** | Argon2id passwords, JWT with rotating refresh tokens, rate limits, Prometheus metrics, admin review of doubtful questions. |

## 🖼️ Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/learn.png" alt="Video lesson player"><br><sub><b>Video lessons</b>: narrated and animated, with the full course outline</sub></td>
    <td width="50%"><img src="docs/screenshots/signs.png" alt="Road signs library"><br><sub><b>Road signs</b>: all 124 signs, searchable, with flashcards</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/practice.png" alt="Practice modes"><br><sub><b>Practice</b>: by topic, by question type, or review your mistakes</sub></td>
    <td width="50%"><img src="docs/screenshots/tutor.png" alt="AI tutor"><br><sub><b>AI tutor</b>: answers grounded in the Highway Code</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/mock.png" alt="Mock test"><br><sub><b>Mock test</b>: the real format, 25 questions, 22 to pass</sub></td>
    <td width="50%"><img src="docs/screenshots/signin.png" alt="Sign in"><br><sub><b>Sign in</b>: email and password, optional Google</sub></td>
  </tr>
</table>

## 🚀 Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and nothing else.

```bash
git clone https://github.com/PG-rUNTIME/learning.git
cd learning
./start.sh
```

`start.sh` creates `.env` with fresh random secrets, builds every image, starts the whole stack, and loads the
questions, course and road signs. Open **http://localhost:3000** and choose *Create account*.

Prefer plain Compose?

```bash
cp .env.example .env     # set the secrets; add an AI key for the tutor
docker compose up --build
```

| Service | URL | What it is |
|---|---|---|
| Web app | http://localhost:3000 | Next.js learner and admin interface |
| API | http://localhost:8001 ([docs](http://localhost:8001/docs)) | FastAPI backend |
| `db` | internal | PostgreSQL 16 with pgvector |
| `redis` | internal | Rate limits and the job queue |
| `worker` | internal | Background jobs (WhatsApp replies, payment polling) |
| `seed` | runs once | Loads questions, lessons, signs and indexes the Highway Code |

Change the host ports with `WEB_PORT` and `API_PORT` in `.env`.

### Add an AI key (for the tutor)

The course, practice and mock tests work without one. The tutor and answer explanations need a model. Put **one** key
in `.env` (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, ...) and re-run
`docker compose run --rm seed` to index the Highway Code for search.

No cloud key? Run a local model:

```bash
docker compose --profile local-llm up --build
docker compose exec ollama ollama pull llama3.1 && docker compose exec ollama ollama pull nomic-embed-text
# in .env: OLLAMA_BASE_URL=http://ollama:11434  and  EMBEDDING_DIM=768
```

### Common commands

```bash
docker compose exec api llb make-admin you@example.com   # make an account an admin (sign up first)
docker compose exec api llb set-password you@example.com # reset a forgotten password
docker compose exec api llb models                       # which AI models are active
docker compose logs -f api worker                        # follow the logs
docker compose down                                      # stop (data is kept)
docker compose down -v                                   # stop and delete all data
```

## 🧱 Architecture

```mermaid
flowchart LR
    L[Learner browser] --> W[Next.js web app :3000]
    WA[WhatsApp] -->|webhook| A
    W -->|server-side proxy| A[FastAPI API :8001]
    A --> P[(PostgreSQL + pgvector)]
    A --> R[(Redis)]
    A -->|LiteLLM| M[AI models<br/>cloud or Ollama]
    K[worker - arq] --> P
    K --> R
    S[seed - runs once] --> P
```

The browser never talks to the API directly: the Next.js server proxies requests and signs them with a shared secret,
so per-learner rate limits work correctly. The tutor retrieves Highway Code passages from pgvector, then asks the
model to answer using only those passages.

## 📁 Project structure

```text
.
├── docker-compose.yml        # whole stack: db, redis, api, worker, web, seed (+ optional ollama)
├── start.sh                  # one-command setup and start
├── .env.example              # every setting, documented
│
├── backend/                  # FastAPI service  (see backend/README.md)
│   ├── app/
│   │   ├── api/              #   routes and request/response schemas
│   │   ├── services/         #   auth, course, quiz, tutor, payments, entitlements
│   │   ├── channels/whatsapp #   WhatsApp bot
│   │   ├── llm/              #   model registry and fallback router
│   │   ├── db/               #   SQLAlchemy models and sessions
│   │   ├── core/             #   config, security, rate limits, logging, metrics
│   │   ├── cli.py            #   the `llb` command
│   │   └── tasks.py          #   background jobs
│   ├── config/models.yml     #   which AI model does which job
│   ├── content/              #   course outline, lesson scripts and voiceover audio
│   ├── migrations/           #   Alembic database migrations
│   └── tests/                #   pytest suite
│
├── web/                      # Next.js 16 app (App Router)
│   └── src/
│       ├── app/              #   pages: auth, dashboard (learn, practice, mock, tutor, signs, plan, admin)
│       ├── features/         #   feature modules: learn, study, auth, admin, settings
│       ├── components/       #   shadcn/ui components and layout
│       └── lib/              #   API client, types, utilities
│
├── extracted/                # data sources, ready to load
│   ├── questions.json        #   400 questions from VID.pdf
│   ├── images/               #   145 question pictures
│   ├── signs/                #   124 road sign images
│   ├── highway_code.md       #   Highway Code text used by the tutor
│   ├── VID_questions_review.xlsx
│   └── scripts/              #   PDF extraction scripts (parse.py, build.py)
│
├── docs/screenshots/         # images used in this README
├── VID.pdf, Highway_Code_Updated_Version.pdf, New_trafiic_signs-1.pdf, PROV_REVISION_.-1.pdf
│                             # original source documents
└── _to_delete/               # old archives and parked code, safe to remove
```

## 📚 Data sources

| Source | Used for |
|---|---|
| `VID.pdf` | The 400 practice questions (16 papers of 25), extracted to `extracted/questions.json` |
| `Highway_Code_Updated_Version.pdf` | Transcribed to `extracted/highway_code.md`: course lessons, tutor knowledge base, explanations |
| `New_trafiic_signs-1.pdf`, `PROV_REVISION_.-1.pdf` | Supporting reference documents (signs and revision material) |

The 124 sign images live in `extracted/signs/`.

To re-extract after editing a PDF, see [extracted/README.md](extracted/README.md).

## 🧪 Development

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                    # backend tests

cd ../web
npm install && npm run dev   # web app with hot reload
```

More detail: [backend/README.md](backend/README.md) (API, auth, AI model config, payments, WhatsApp) and
[web/README.md](web/README.md) (the frontend).

## 🔐 Security notes

- `.env` holds your secrets and is git-ignored. `start.sh` generates new ones for every fresh clone.
- Production refuses to start with default secrets: set `ENVIRONMENT=production` and your own `JWT_SECRET`,
  `ADMIN_API_KEY` and `WEB_PROXY_SECRET`.
- Billing is switched off for now. The Plans page is a placeholder until payments are connected.

## 📄 Content notice

The Highway Code and VID papers are the property of their respective owners and are included here as study data
sources for this project.
