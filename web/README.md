# Learner Licence Tutor: web app

The web dashboard for the learner's licence platform. Learners **create an account with their email and a
password**, practise the VID questions, take timed mock tests, track their progress and ask the AI tutor.
Admins also get a question review tool and a platform page. All data comes from the backend in `../backend`.
"Continue with Google" can be switched on later; it stays hidden until you set it up.

Built on [next-shadcn-dashboard-starter](https://github.com/Kiranism/next-shadcn-dashboard-starter) (MIT):
Next.js 16, React 19, shadcn/ui on Base UI, Tailwind CSS v4. Its Clerk, Sentry and demo features were
removed with the starter's cleanup script. Sign-in goes straight to the backend, so no paid authentication
service is involved.

## Pages

| Page | What it does |
|---|---|
| `/auth/sign-in` | "Sign in" and "Create account" tabs (email + password). `?mode=create` opens the second tab. Google button only if configured. |
| Overview | Continue-learning and today's-plan cards, then accuracy, questions mastered, mock tests passed, mistakes to fix, a chart of results by topic, recent mock tests and free-plan limits |
| Study plan | Pick the VID test date and minutes a day; see today's tasks and the day-by-day plan up to the test |
| Learn | A course player: the lesson video with previous/next, and a collapsible list of all 14 modules and their lessons (length, done ticks, locks). Opens at the learner's next lesson. When a video ends, "Up next" plays the next lesson after a 10-second countdown. Free learners get modules 1–3; a pass unlocks the rest |
| Lesson video | Narrated animated scenes with sentence-by-sentence captions, in-video questions that pause for an answer (tap A/B/C or press the key), real VID test question walk-throughs; play/pause, scene skipping, Space/←/→/C shortcuts. Below it: quick check, flashcards and practice for that section |
| Road signs | All 124 signs from the highway code, filtered by type, with a flashcard mode |
| Practice | Mixed practice, practice by question type (road signs, picture scenarios, written) or topic, review mistakes |
| Mock test | The rules (25 questions, 8 minutes, 22 to pass), a start button and the learner's past mock tests |
| Quiz | One question at a time with the picture. Feedback, "Explain the answer" and keyboard shortcuts (A/B/C, Enter) in practice; a countdown and no feedback in mock tests |
| Final exam | Unlocks after every lesson and one passed mock test; a fresh 25-question paper |
| Results | Score, pass/fail, results by topic, and every missed question with the right answer, the quoted rule and a link back to the lesson |
| Tutor | Chat about the road rules. Each answer links to the highway code sections it used. |
| Settings | Account, plan, change password (signs out other devices), sign out, light/dark mode |
| Admin → Questions | Filter drafts or flagged questions, see the picture, fix the text, options, answer, topic and explanation, then publish |
| Admin → Platform | Learners, quizzes, tutor use, AI cost, and which AI models are active |

Admin pages appear only for admins, and the backend refuses admin requests from everyone else. To make
yourself admin, create your account in the app, then run `llb make-admin you@example.com` on the backend
(`docker compose exec api llb make-admin you@example.com`).

## How sign-in works

1. The sign-in form posts to `/api/auth/login` or `/api/auth/register` on this web server, which calls the
   backend (`/v1/auth/login`, `/v1/auth/register`). Passwords are stored by the backend as Argon2id hashes.
2. The backend returns the app's access and refresh tokens. They are stored in **httpOnly cookies**, so
   browser JavaScript can never read them. The browser calls the backend only through `/api/backend/*`,
   which adds the token. Only app endpoints are allowed through.
3. `src/proxy.ts` renews the access token before it expires, sends signed-out visitors to the sign-in page,
   and sends signed-in visitors away from it.
4. Changing the password (`/api/auth/password`) signs out every other device and keeps this one signed in.

Protections in the backend: 10 sign-in attempts per account per 15 minutes, per-IP limits on sign-in and
sign-up, the same "Wrong email or password." message whether or not the account exists, weak and common
passwords refused, and a minimum length of 8.

**Forgotten passwords.** There is no email-reset link yet (that needs an email-sending service). Learners
ask an admin, who runs `llb set-password learner@example.com` on the backend.

**Per-learner IP limits.** All requests reach the backend from this web server, so it passes on each
learner's IP with a shared secret (`WEB_PROXY_SECRET`, the same value in both apps). Put the web app behind
a reverse proxy that sets `X-Forwarded-For` (Caddy, nginx, a load balancer). Behind Cloudflare, set
`CLIENT_IP_HEADER=cf-connecting-ip`.

## Setup

### 1. Configure
- **Backend** `.env`: set `WEB_PROXY_SECRET` (`openssl rand -hex 32`). See `../backend/.env.example`.
- **Web** `.env.local` (copy `env.example.txt`): `BACKEND_URL=http://localhost:8000` and the same
  `WEB_PROXY_SECRET`.

### 2. Run
```bash
bun install          # or npm install
bun dev              # http://localhost:3000
```
The backend must be running (see `../backend/README.md`). With Docker, `docker compose up` in
`../backend` starts the database, backend, worker and this web app together.

### 3. Make yourself admin
Open the app, choose **Create account**, then on the backend run `llb make-admin <your email>`.

### Optional: "Continue with Google"
1. In [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services, set up the **OAuth consent
   screen** (External), then **Credentials** → Create credentials → **OAuth client ID** → Web application.
2. Under **Authorised JavaScript origins**, add `http://localhost:3000` and your live address. No redirect
   URIs are needed. Copy the client ID (`…apps.googleusercontent.com`); it isn't secret.
3. Backend `.env`: `GOOGLE_CLIENT_IDS=<client id>` (and optionally `ADMIN_EMAILS=you@gmail.com`, which makes
   that Google account admin automatically). Web: `NEXT_PUBLIC_GOOGLE_CLIENT_ID=<client id>`, then rebuild.

If someone registered an email with a password and the real owner of that address later uses Google, the
password is removed and its sessions are ended, so nobody keeps access to an address they don't own.

## Checks
`bun run typecheck`, `bun run lint`, `bun run build`. In testing, a browser walked through creating an
account, weak-password and duplicate-email errors, a wrong password, changing the password, admin access via
`llb make-admin`, and earlier through Google sign-in,
practice, explanations, results, a full timed mock test, the tutor, the admin pages, session refresh and
sign-out against the real backend.

## Where things are
```
src/app/auth/sign-in           sign-in page
src/app/api/auth/*             login, register, password change, Google and sign-out (set/clear cookies)
src/app/api/backend/[...path]  browser → backend proxy (adds the session token)
src/app/dashboard/*            overview, practice, mock, quiz/[id], results/[id], tutor, settings, admin
src/features/learn             lesson player, road-scene animations (scenarios.ts), flashcards, sign library, study plan
src/features/study             quiz runner, tutor chat, start buttons, topic chart
src/features/admin             question review and editor
src/lib/server/session.ts      cookie names, server-side backend calls, requireUser()
src/proxy.ts                   session refresh and redirects
src/styles/themes/learner.css  colours (L-plate red)
```
