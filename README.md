# SPRPTA System

Complaint & Recommendation Management System for the Southern Provincial Road Passenger Transport Authority.

Stack: Next.js 16 (React 19, TypeScript, Tailwind CSS 4) + FastAPI (Python) + PostgreSQL.

## Prerequisites

- Node.js 22+ and npm
- Python 3.13+
- PostgreSQL (create an empty database named `sprpta_db`)
- Git
Q
## Setup

Backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env`: set `DATABASE_URL` (your PostgreSQL password) and `JWT_SECRET` (generate one with `.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"`). Then create the tables and the starting data:

```bash
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.scripts.seed
```

Frontend:

```bash
cd frontend
npm install
copy .env.example .env.local
```

`.env` and `.env.local` are ignored by git. Never commit real secrets; only `.env.example` files (with dummy values) belong in the repo.

## Run

Backend (http://localhost:8000, docs at /docs):

```bash
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Frontend (http://localhost:3000, forwards `/api/*` to the backend):

```bash
cd frontend
npm run dev
```

Open http://localhost:3000 and sign in.

## Backups

`python -m app.scripts.backup` dumps the database and zips the evidence folder into `backend/backups/`, keeps the newest 14 runs and records the result, which System health and the admin dashboard show. There is no background worker, so schedule it once a day with the operating system. If `pg_dump` is not on `PATH`, set `PG_DUMP_PATH` in `backend/.env`.

Windows (Task Scheduler, every day at 02:00):

```bash
schtasks /Create /TN "SPRPTA backup" /SC DAILY /ST 02:00 /TR "cmd /c cd /d C:\path\to\backend && .venv\Scripts\python.exe -m app.scripts.backup"
```

Linux (cron, `crontab -e`):

```bash
0 2 * * * cd /path/to/backend && .venv/bin/python -m app.scripts.backup
```

To restore, create an empty database and load a dump into it, then unzip the matching `-files.zip` into the upload folder:

```bash
createdb sprpta_db
pg_restore --no-owner -d sprpta_db backups/sprpta-20261122-020000.dump
```

## Local policy documents

The Admin **Policy documents** page uploads a policy PDF, lets you correct its clauses, indexes them with a local AI
model and searches them for a complaint. Until the three steps below are done on a computer, the page says what is
missing instead of working. (The AI suggestions for officers still run only while `APP_ENV=development`.)

1. **pgvector** (vector search inside PostgreSQL). On Windows there is no installer; build it with the Visual Studio C++
   build tools from an *x64 Native Tools Command Prompt* opened as administrator:

   ```
   set "PGROOT=C:\Program Files\PostgreSQL\18"
   git clone --branch v0.8.7 https://github.com/pgvector/pgvector.git
   cd pgvector
   nmake /F Makefile.win
   nmake /F Makefile.win install
   ```

   On Linux or macOS install the `pgvector` package for your PostgreSQL version.
2. **Ollama and the search model.** Install Ollama from https://ollama.com. To keep the model off a nearly full C:
   drive, set the user environment variable `OLLAMA_MODELS` (for example `D:\OllamaModels`) before the first download.
   Then fetch the model (about 1.2 GB; it needs about 1.5 GB of free memory while it works):

   ```
   ollama pull bge-m3
   ```

   Ollama must be running whenever the page indexes or searches; otherwise it says the AI service is unavailable.
3. **The policy tables.** `alembic upgrade head` creates them once pgvector is installed. If you installed pgvector
   after upgrading, apply the script once to your database (with `psql`, or any SQL tool):

   ```
   psql -v ON_ERROR_STOP=1 -d sprpta_db -f backend/app/scripts/setup_ai1_local.sql
   ```

Scanned PDFs (pages with no text) also need Tesseract's Sinhala and English language files: set `TESSDATA_PREFIX`
in `backend/.env` to the folder that holds `sin.traineddata` and `eng.traineddata`.

Using it: open **Policy documents**, give a document key (the same key for every version of one policy) and a version
label, and upload the PDF. Check and correct the suggested clauses, then **Index**. Tick the approval box and
**Activate**; this retires the version that was active before. **Test a complaint** shows which active clauses a
complaint matches and on which pages. The fictional fixture `backend/tests/fixtures/sample_regulations_sinhala.pdf`
is a safe sample. Every upload, review, index, activation and retirement is written to the audit trail.

The PDF library, PyMuPDF, is licensed under the AGPL.

## AI policy suggestions (development only)

Use `APP_ENV=development` and a disposable local PostgreSQL database with pgvector installed. After the usual
backend setup, apply `backend/app/scripts/setup_ai1_local.sql` with `psql -v ON_ERROR_STOP=1 -f` (it also adds the
`ai_suggestions` tables, so run it after `alembic upgrade head`). Start Ollama with `bge-m3` and `qwen3:4b`.
The model, host and response limit come from the `AI_*` settings in `backend/app/core/config.py`.
The first suggestion after Ollama has been idle can hit the 30 second limit while the models load; run
`ollama run qwen3:4b` once to warm it up (the models then stay loaded for `AI_KEEP_ALIVE`, 30 minutes).
`qwen3:4b` is fast but writes poor Sinhala. For readable Sinhala suggestions use `gemma3:12b` (an 8 GB download;
about 10 to 15 seconds per suggestion on a 6 GB GPU): run `ollama pull gemma3:12b`, then set `AI_CHAT_MODEL=gemma3:12b`
and `AI_TIMEOUT_SECONDS=60` in `backend/.env`. In a local comparison it also cited the right clause more often than the
other models tried (`qwen3:4b`, `gemma3:4b`, `llama3.1:8b`, `singemma`). The suggestion is written in Sinhala when the
complaint contains Sinhala script, otherwise in English.
For scanned PDFs, set `TESSDATA_PREFIX` to the folder holding the Sinhala and English OCR language files.

1. As Admin, open **Policy documents** and upload a PDF with a document key and version label. Check the clauses
   found, press **Index**, confirm approval and press **Activate**. Activating a newer version retires the earlier
   active version of the same document key. The same steps are available in Swagger under **admin-ai1-local**.
2. A Level 2 officer opens an assigned case and selects **Request suggestion**. A Level 3 officer can do the same
   for an escalated case under **AI suggestion**.
3. Only active versions are searched. Personal identifiers (phone, NIC, e-mail, vehicle numbers) are removed from
   the complaint text before it reaches a model. Every request is stored in `ai_suggestions`.

To check how well the similarity threshold separates relevant from unrelated complaints, run
`python -m app.scripts.evaluate_rag` from `backend` (needs Ollama only) and add your own fictional clauses to it.

Run the focused checks from `backend` with `python -m pytest -q tests/test_policy_rag_units.py` (no database needed),
and `tests/test_l2_cases.py` plus `tests/test_ai1_local_policy_versions.py` against a disposable test database.

## Development accounts

`python -m app.scripts.seed` creates these only while `APP_ENV=development`. They exist so every role's landing page can be tried; they are never created in production.

| Role | Login | Password | Lands on |
| --- | --- | --- | --- |
| Level 3 chairman | `test_chairman@sprpta.test` | `chairman123` | `/l3/dashboard` |
| Level 2 area officer (Galle) | `gihan_ad_galle@sprpta.test` | `ad_galle123` | `/l2/dashboard` |
| Level 2 area officer (Matara) | `shamila_ad_matara@sprpta.test` | `ad_matara123` | `/l2/dashboard` |
| Level 2 area officer (Hambantota) | `kavindya_ad_hambantota@sprpta.test` | `ad_hambantota123` | `/l2/dashboard` |
| Level 1 office staff | `test_office@sprpta.test` | `office123` | `/l1/dashboard` |
| System administrator | `system_admin@sprpta.test` | `admin123` | `/admin/dashboard` |
| Implementing staff | `test_groundstaff@sprpta.test` | `groundstaff123` | `/is/cases` |
| Complainant | `test_client1@sprpta.test` | `client1abc` | `/cp/complaints` |

## How sign-in works

- `POST /api/auth/login` checks the password (argon2) and starts a session: a 15-minute access JWT and a rotating refresh token, both in httpOnly cookies. The session is also stored in the `auth_sessions` table, so logout and deactivating a user take effect immediately.
- A session ends after 30 minutes without activity or 12 hours in total. 5 wrong passwords lock the account for 15 minutes.
- The backend returns where the user should land; the frontend redirects there. Role pages live under `frontend/src/app/(portal)/<role>/`.
- To protect a backend route, add `Depends(require_roles("l2"))` (from `app/api/deps.py`). `principal.area_id` is set for L2 officers.
- To add a role page, put it under that role's folder; its `layout.tsx` already requires the role.

## Level 1 complaint reader and suggestions

New complaint can be filled from typed text, an `.eml` email or a photo. Everything it fills is a
suggestion; it never saves or forwards a complaint. Text and email need no setup. Run `alembic upgrade head` for
the new tables and columns (migrations 0013 and 0014).

The rest is optional. Without it the screen says so and the officer types instead. Nothing is downloaded while
the system runs and nothing is sent outside the machine.

- **Photos:** uses the OCR built into PyMuPDF. Put the language files in `backend/tessdata` (git ignores it) and set
  `TESSDATA_PREFIX` to that folder's full path. It needs `eng.traineddata`,
  `sin.traineddata` and `tam.traineddata` (from https://github.com/tesseract-ocr/tessdata_fast). Only the
  languages present are read.
- **Local AI reading:** set `AI_INTAKE_ENABLED=true` to also use the Ollama chat model (`AI_CHAT_MODEL`). The
  word patterns are used when it is off or fails.

The severity suggestion and the bus risk level are plain rules. To change them without new code, add a row to
`system_settings` with the key `priority_rules` or `bus_risk_rules`, shaped like `DEFAULT_RULES` in
`app/services/priority_service.py` or `bus_history_service.py`. The Sinhala and Tamil keywords still need
checking by someone who speaks the language.

## Level 1: other helpers

- Field hints, the duplicate match, the route from the bus's permit, the details page and the deadline card need
  no setup.
- Sample complaints (development only, only ever adds): from `backend`, `python -m app.scripts.test_data report`
  shows what the database holds, and `python -m app.scripts.test_data add --count 500 --confirm` adds complaints.

## Notifications

Sitewide alerts use one reusable "island pill": green for good news, red for bad news. Use it instead of `alert()`, `confirm()` or the browser's own form bubbles.

```ts
import { notify } from "@/lib/notify";

notify.success("Saved", "The complaint was forwarded.");
notify.error("Could not save", "Please check the highlighted fields.");
```

- Call it from any client component or event handler; nothing else to set up. One message shows at a time and a new one replaces it. It disappears after 4 seconds (7 for errors), pauses while hovered, and closes with the X or the Escape key.
- To show a message after a full page load (for example after logout), add `?reason=signed-out`, `?reason=expired` or `?denied=1` to the address; `UrlNotices` turns it into a pill and removes it from the address bar. Add new reasons there.
- Files: `src/lib/notify.ts` (the `notify` calls), `src/components/notify/` (`Toaster` is mounted once in `src/app/layout.tsx`, `IslandPill` is the look).

## Tests

```bash
cd backend
.venv\Scripts\python -m pytest
```

The tests use a separate `sprpta_test` database (created automatically) and never touch `sprpta_db`.

## Building a page

Every signed-in page loads its data while it is built and shows a skeleton until then, so moving between pages feels immediate.

- **Data:** read it in a server component (`await loadSomething()`), using the same functions the browser uses (`lib/api-client.ts` picks the right transport), and pass the result to the client component as an `initial` prop. The component then only reads again when something changes.
- **Skeleton:** add one to `components/portal/PageSkeletons.tsx` that follows the page's layout, and use it as the fallback:
  `<Suspense fallback={<MySkeleton />}><Reveal><MyContent /></Reveal></Suspense>`.
- **Frame:** the header and side menu come from `PortalShell` in the role's layout and never wait for a page. Anything that reads the session or cookies must sit behind a `Suspense`.

## Contributing

- Nobody pushes to `main` or `dev`.
- Work only on your own branch (`feature/<name>-<module>`), commit there, and push it.
- Keep it up to date with `git pull origin dev`.
- Open a pull request from your branch into `dev`. The repo admin tests and merges it.
- The admin merges `dev` into `main` after testing.
