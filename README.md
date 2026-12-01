# Threadly

A thread-based, human-in-the-loop LinkedIn writing assistant built with **FastAPI**, **LangGraph**, **SQLite (with FTS5)**, and **Next.js**.

- **Quick-post threads (`chat`):** Freeform brainstorming and iterative drafting of standalone LinkedIn posts.
- **Series threads (`series`):** Multi-day campaigns (e.g., *100 Days of Agentic AI*) with an editable outline, day numbering, progress ring, heatmap, and continuity across days.
- **Strict per-thread isolated memory:** Messages, rolling summaries, post summaries, drafts, and FTS5 retrieval are scoped by `thread_id` so threads never leak into each other.
- **Human-in-the-loop safety:** Every draft pauses at a LangGraph `interrupt()` for your review, inline editing, feedback regeneration, or re-research. Nothing is ever published to LinkedIn without explicit **Approve & Publish → Confirm**.

---

## Architecture

- **Backend (`backend/`):** Python 3.11+, FastAPI + Uvicorn (REST + SSE), LangGraph (`AsyncSqliteSaver` on `data/checkpoints.db`), SQLAlchemy 2.x + Alembic (`data/app.db`), Groq (`ChatGroq` via `LLM_MODEL` / `LLM_FAST_MODEL`), Tavily Search API, Pillow (EXIF stripping), Fernet token encryption.
- **Frontend (`frontend/`):** Next.js App Router, TypeScript (`strict`), Tailwind CSS v4, TanStack Query, `lucide-react`, `react-markdown`, `sonner`. Dark mode default (Black + Green + Gold theme) with a light-mode toggle.
- **Prompts (`backend/app/prompts/*.md`):** Editable Markdown prompt templates for intent routing, research query generation/distillation, drafting, critique, summaries, and series outlines.

---

## Setup

### 1. Environment variables

Copy `.env.example` to `.env` at the repository root and fill in your keys:

```bash
cp .env.example .env
```

Generate a Fernet secret key for `APP_SECRET_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Required / recommended keys:
- `GROQ_API_KEY` — free tier from Groq Console (`LLM_MODEL` defaults to `openai/gpt-oss-120b`, `LLM_FAST_MODEL` defaults to `openai/gpt-oss-20b`; verify active models in Groq docs).
- `TAVILY_API_KEY` — free Researcher plan (1,000 credits/month) from Tavily.
- `APP_SECRET_KEY` — Fernet key used to encrypt stored LinkedIn OAuth tokens.
- `DRY_RUN=true` — keep `true` while testing; returns a mock URN without posting publicly to LinkedIn.

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

---

## Connecting Your Personal LinkedIn Account

1. **Create a LinkedIn Developer app:**
   - Sign in to [developer.linkedin.com](https://developer.linkedin.com) and click **Create app**.
   - Associate a Company Page (a minimal placeholder Page works; posts still publish to your **personal profile**).
   - Verify the Page association on the app's **Settings** tab.
2. **Enable products:**
   - On the **Products** tab, enable **Share on LinkedIn** (`w_member_social`) and **Sign In with LinkedIn using OpenID Connect** (`openid`, `profile`).
3. **Set redirect URL:**
   - Under **Auth → OAuth 2.0 settings**, add the exact URL from `.env`:
     ```text
     http://localhost:8000/api/linkedin/callback
     ```
4. **Update `.env`:**
   - Set `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`, and `LINKEDIN_API_VERSION` (`YYYYMM` from Microsoft Learn's LinkedIn REST API versioning docs).
5. **Authorize in Threadly:**
   - Open **Settings → Connect LinkedIn** in the app and approve consent.
   - Tokens expire roughly every 60 days; the sidebar pill turns gold when `< 7` days remain so you can click **Reconnect**.

---

## Keyboard Shortcuts

- `Ctrl/Cmd + K` — Open **New thread** dialog
- `Ctrl/Cmd + Enter` — Send message or feedback
- `Ctrl/Cmd + S` — Save inline draft edit in the Review drawer
- `Esc` — Close active dialog or drawer

---

## Running Automated Tests

```bash
cd backend
pytest -v
```

Frontend checks:

```bash
cd frontend
npm run typecheck
npm run build
```

---

## Manual End-to-End Verification Checklist

1. **Threads & Isolation:** Create a Quick-post thread and a Series thread; rename, pin, archive, fork, and delete a thread; confirm threads stay isolated in sidebar and prompts.
2. **Chat vs Draft & Interrupt Persistence:** Ask `"What hooks work well?"` (plain chat reply, no post created). Ask `"Write a post about <topic>"` (streams workflow steps, pauses at Review). Restart the backend and confirm the pending draft can still be resumed.
3. **HITL Review:** Open the Review drawer, edit text and save (`human_edit`), inspect LinkedIn feed preview (`...see more`), sources, critique, and version diff history; regenerate with feedback (`v2`) and test **Save as approved**.
4. **Images:** Attach an image via the composer paperclip and via the Review drawer dropzone; reorder, add alt text, confirm EXIF is stripped, and inspect single/multi-image preview.
5. **Series Mode:** Generate and edit a series outline, click **Next day** across Days 1–3, verify progress ring and heatmap update, and convert a chat thread to a series.
6. **LinkedIn & Safety:** Keep `DRY_RUN=true` and run **Approve & Publish → Confirm** (receives mock URN). Type `"post it"` in chat and verify it opens the review flow instead of publishing. When ready, connect LinkedIn, set `DRY_RUN=false`, publish a short text-only test post, verify the stored LinkedIn URL opens it, then test single-image and multi-image publishing.
7. **Search & Export:** Run global display search across threads and export a thread as Markdown and JSON.
