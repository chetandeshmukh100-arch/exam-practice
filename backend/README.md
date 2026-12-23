# Backend (FastAPI)

MLP 1: local username/password accounts (no Google), paper import, one-question-at-a-time exam API with server-side deadlines.

## Run locally
```
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows
cp .env.example .env          # set FIRST_ADMIN_PASSWORD; SQLite is used by default
.venv/Scripts/python -m uvicorn app.main:app --reload       # http://localhost:8000/docs
```
## Test
```
cd backend && .venv/Scripts/python -m pytest -q             # tests live in ../tests/backend
```
## Deploy (Render free plan)
Build: `pip install -r requirements.txt`. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set the variables from `.env.example` (set `JWT_SECRET` to a long random value). If you use Supabase Postgres, run `sql/001_lock_down_tables.sql` once in its SQL editor.

## Key rules
- Admins create accounts (username + password). Passwords are stored as scrypt hashes; five wrong tries lock a username for 10 minutes.
- Every request needs a valid login token for an active account; deactivating someone takes effect immediately.
- Correct answers and explanations are never sent while an attempt is running.
- The deadline is checked on the server; late answers are rejected.

## Uploaded papers
Scanned papers (PDF/JPG/PNG) are converted to page images under `backend/uploads/` (not committed). On Render free there is no persistent disk, so production storage moves to Supabase Storage in MLP 4.
