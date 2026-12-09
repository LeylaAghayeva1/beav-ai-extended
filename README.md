# beav · volunteer together

beav is a volunteer registration platform.

- **Organizations** create registration forms, review applications, run community groups and see analytics.
- **Volunteers** find opportunities, apply, join groups and follow their history.
- Every account is verified through a **Telegram bot**.
- **AI** recommends opportunities to volunteers and summarizes form responses (exportable as a PDF).

| Layer | Technology |
|---|---|
| Frontend | React 18 + Vite, React Router, TanStack Query |
| Backend | Python, FastAPI |
| Database | SQLAlchemy, SQLite by default, PostgreSQL with one setting |
| AI | Claude API (optional), with a free offline fallback |
| Monitoring | Python logging + alerts to a Telegram channel |
| Testing | pytest (40 tests), Postman / Newman (71 requests, 193 tests) |

---

## 1. Start the project

You need **Python 3.10+**, **Node.js 18+** and Git.

```bash
git clone <your-repository-url>
cd <repository-folder>
```

Open two terminal windows, both in the project folder.

**Terminal 1: backend (API)**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed --reset
uvicorn app.main:app --reload
```

The API runs at http://127.0.0.1:8000 (interactive docs: http://127.0.0.1:8000/docs).

**Terminal 2: frontend (website)**

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The website forwards every `/api` request to the backend, so both must be running.

**Check that it works:** open http://127.0.0.1:8000/api/v1/health. It should show `"status":"ok"`. Then log in on the website as `vol_aylin` (password below).

### Demo accounts (password for all: `beav1234`)

| Username | What it is |
|---|---|
| `vol_aylin`, `vol_murad`, `vol_sara` | Volunteers with applications, groups and history |
| `vol_new` | Volunteer who is **not verified yet** (try the Telegram step) |
| `greenbaku` | Owner of "Green Baku" (forms, groups, analytics) |
| `helpganja` | Owner of "Help Ganja" |
| `pawshelter` | Owner of "Paws Shelter" |
| `reviewer_lala` | Reviewer in Green Baku (can review, can't edit forms) |
| `admin` | Platform administrator (Admin page) |

`python -m app.seed --reset` deletes everything and recreates this demo data. Run it again any time you want a clean start.

### If something does not start

| Problem | Fix |
|---|---|
| `command not found: python3` or `npm` | Install Python 3.10+ or Node.js 18+. |
| The website loads but shows errors or no data | The backend is not running. Start Terminal 1 and keep it open. |
| `ModuleNotFoundError` in the backend | The virtual environment is not active. Run `source .venv/bin/activate` in `backend`. |
| Port 8000 or 5173 is already used | Stop the other program, or start the backend with `--port 8001` and update `frontend/vite.config.js`. |
| Login fails for demo users | Run `python -m app.seed --reset` again. |

---

## 2. What the app does

| Area | What you can do |
|---|---|
| Accounts | Register and log in as a volunteer or an organization, edit your profile, change your password, delete your account. |
| Forms | Organizations create, edit, publish and close registration forms with a form builder. |
| Applications | Volunteers browse forms and apply. Organizations review applications and change their status. |
| Analytics | Organization dashboard with counts and charts for each form. |
| Groups | Organizations create groups. Volunteers discover, join and chat in them (the chat refreshes every 5 seconds). |
| Verification | Telegram verification, one Telegram account per user. |
| History | Volunteers see their submitted forms, groups and history. |
| AI recommendations | "Recommended for you" on the Discover page. |
| AI summary | Organizations get a summary of a form's responses, exportable as a PDF. |
| AI form builder (API) | Owners and managers answer a short questionnaire and get a draft form back. Nothing is saved until they edit and save it. |
| Notifications | Form updates, status changes and group activity (bell icon, also sent by Telegram). |
| Invitations | Invitation links with roles (owner, manager, reviewer), accepted or declined on the web or in Telegram. |
| Admin | Platform administrators see all alerts and manage the platform. |

**Roles inside an organization:** `owner` (everything), `manager` (forms, groups, reviews, analytics), `reviewer` (reviews and analytics).

**AI form builder:** `POST /api/v1/organizations/{id}/forms/ai-draft` (see [docs/API.md](docs/API.md)). The draft is checked with the same rules as a hand-made form, questions asking for email, phone or ID details are removed, and each person can make 20 drafts per hour. Without an API key it uses a built-in template.

**Privacy:** no email or phone is collected. Passwords are hashed (PBKDF2) and login tokens are stored only as hashes. Someone outside an organization gets **404** (not 403) for its private data, so they can't tell it exists. Applicants' Telegram IDs are never shown. Analytics are counts only, and interests or skills appear only when 2 or more applicants share them. The AI receives answers without names. Users can delete their account.

---

## 3. Optional settings (`backend/.env`)

Copy `backend/.env.example` to `backend/.env`. Everything works without it.

**Telegram bot (real verification).** Without a bot, `DEV_MODE=true` shows a "Simulate" box on the verify page. To use a real bot: create one with [@BotFather](https://t.me/BotFather), then set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_BOT_USERNAME`. The backend starts the bot by itself. To get monitoring alerts in a channel, add the bot to the channel and set `TELEGRAM_ALERT_CHAT_ID`.

**Claude AI.** The default `AI_PROVIDER=local` uses simple built-in rules (free, offline). Set `AI_PROVIDER=claude` and `ANTHROPIC_API_KEY=...` to use Claude (model set by `AI_MODEL`). If Claude fails, beav falls back to the built-in rules so the page still works. Calls to Claude cost money per request. Never commit your `.env` file.

**PostgreSQL.** Set `DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/beav`. Tables are created automatically on start.

---

## 4. Run the tests

**Automated API tests (pytest).** They use a temporary database, so they never touch your demo data.

```bash
cd backend
source .venv/bin/activate
pytest -q
```

Expected: `40 passed`.

**Postman collection.** `docs/postman_collection.json` covers the whole API. The data lives in a database, so reset it before each run. With the backend running, from the project's main folder:

```bash
cd backend && .venv/bin/python -m app.seed --reset && cd ..
npx newman run docs/postman_collection.json
```

In the Postman desktop app: Import → choose the file → Run collection. Use "No environment": the collection has its own variables.

For quick API testing, these tokens work while `DEV_MODE=true`: `Bearer user-a-token` (greenbaku), `Bearer user-b-token` (helpganja), `Bearer admin-token` (admin).

---

## 5. Monitoring and alerts

Alerts are logged, saved (visible on the **Admin** page) and sent to a Telegram channel if one is configured. The rules are in `backend/app/monitoring.py`.

| What | Trigger |
|---|---|
| Duplicate registration | Telegram ID already linked |
| Failed logins | 5 failures for one account in 15 minutes (the account is locked for 15 minutes) |
| Invalid invitations | 5 expired, revoked or invalid uses in 10 minutes |
| Backend health | 3 failed checks in a row |
| Form submission errors | 5 failures within 1 minute |
| AI failures | Over 10% failed in 5 minutes (at least 20 requests) |
| Telegram failures | 3 failed deliveries in a row |

The health check runs as a separate script, because a crashed API can't report itself:

```bash
cd backend && .venv/bin/python scripts/healthcheck_monitor.py
```

---

## 6. API in short

Full documentation: [docs/API.md](docs/API.md) (also live at http://127.0.0.1:8000/docs).

Base URL `/api/v1`. Send `Authorization: Bearer <token>` (you get the token from login or register). Every response has the same shape:

```json
{ "success": true, "message": "OK", "data": { }, "meta": { } }
{ "success": false, "error": { "code": "VALIDATION_ERROR", "message": "…", "details": [ ] } }
```

Error codes: `VALIDATION_ERROR` (400), `UNAUTHORIZED` (401), `FORBIDDEN` / `NOT_VERIFIED` (403), `NOT_FOUND` (404), `METHOD_NOT_ALLOWED` (405), `CONFLICT` / `ALREADY_APPLIED` / `FORM_CLOSED` / `DUPLICATE_TELEGRAM` (409), `TOO_MANY_ATTEMPTS` (429), `INTERNAL_ERROR` (500).

---

## 7. Project structure

```
backend/
  app/
    main.py            app setup, routers, error handlers
    config.py          settings from environment / .env
    database.py        SQLAlchemy engine and session
    models.py          tables
    schemas.py         request validation (Pydantic)
    serializers.py     what each response contains (privacy lives here)
    services.py        shared logic: roles, Telegram linking, invitations, notifications
    auth.py, deps.py   token reading and "who may do what" checks
    security.py        password hashing
    monitoring.py      alert rules
    telegram.py        bot: verification, invitations, notifications, alerts
    ai.py              recommendations, summaries and form drafts (Claude or built-in)
    pdf_report.py      PDF export of AI summaries
    seed.py            demo data
    routers/           auth, organizations, forms, groups, analytics, ai, greeting, misc
  scripts/healthcheck_monitor.py
  tests/test_api.py, tests/test_ai_form_builder.py
docs/
  API.md               full API documentation
  postman_collection.json
frontend/
  src/
    main.jsx           routes
    api.js             fetch wrapper
    auth.jsx           login state
    styles.css         design tokens
    components/        layout, UI pieces, charts, question inputs
    pages/             one file per screen
  public/              logo and favicon
```
