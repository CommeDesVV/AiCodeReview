# AiCodeReview

An LLM-powered code review platform with multiple input methods, persistent review history, and diff comparison between reviews.

---

## Features

- **Multiple Input Methods**: Paste code, upload files/archives, or clone Git repositories
- **Multi-dimension Review**: Syntax errors, code style, performance, security, maintainability, best practices
- **Review Comparison**: Compare with previous reviews — auto-classified as Fixed / Remaining / New
- **Finding Management**: Accept or Reject each finding, add human notes
- **Persistent History**: All reviews stored with pagination
- **Real-time Updates**: WebSocket + polling dual-channel status updates
- **Webhook Notifications**: Notify CI/CD pipelines on review completion
- **Flexible LLM Support**: Anthropic Claude + compatible APIs (DeepSeek, etc.)
- **Docker Deployment**: One-command startup with docker-compose

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic |
| **Frontend** | React 18, TypeScript 5.6, Vite 6 |
| **Database** | SQLite (default, switchable to PostgreSQL) |
| **LLM** | Anthropic Claude SDK (custom base URL supported) |
| **Container** | Docker + Docker Compose |

---

## Quick Start

### Option 1: Docker Compose

```bash
git clone https://github.com/your-username/ai-code-review.git
cd ai-code-review

cp backend/.env.example backend/.env
# Edit .env, set ANTHROPIC_API_KEY

docker-compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:9876
- API Docs: http://localhost:9876/docs

### Option 2: Local Development

#### Backend

```bash
cd backend
cp .env.example .env
# Edit .env, set ANTHROPIC_API_KEY

pip install -r requirements.txt
uvicorn app.main:app --reload --port 9877 --host 0.0.0.0
```

#### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend dev server: http://localhost:5173 (proxies `/api` to backend)

---

## Configuration

Edit `backend/.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | **Required.** Anthropic API key |
| `API_BASE_URL` | — | Custom API base URL (for DeepSeek, etc.) |
| `MODEL` | `claude-sonnet-4-20250514` | Claude model name |
| `MAX_TOKENS` | `4096` | Max tokens per LLM response |
| `DATABASE_URL` | `sqlite:///./data/reviews.db` | Database connection string |
| `AUTH_TOKEN` | — | API auth token (empty = disabled) |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed origins |
| `MAX_UPLOAD_SIZE_MB` | `50` | Max file upload size |

Example — using DeepSeek compatible API:

```env
ANTHROPIC_API_KEY=sk-your-deepseek-key
API_BASE_URL=https://api.deepseek.com/anthropic
MODEL=deepseek-chat
```

---

## API Endpoints

### Reviews

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/review` | Submit code for review (paste or git) |
| POST | `/api/review/upload` | Submit file/archive for review |
| GET | `/api/review` | List review sessions (paginated) |
| GET | `/api/review/{id}` | Get review details + findings |
| PUT | `/api/review/{id}/findings/{finding_id}` | Accept/reject a finding |
| POST | `/api/review/{id}/retry` | Retry a review |
| GET | `/api/review/{id}/diff` | Compare with parent review |

### Other

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/webhook/{id}/notify` | Send webhook notification |
| GET | `/api/ws/{id}` | WebSocket real-time status |
| GET | `/api/health` | Health check |

Full API docs at `/docs` (Swagger UI) when the server is running.

---

## Usage

### Submit a Review

1. Choose input method:
   - **Paste Code**: paste code snippet, specify filename
   - **Upload File**: upload file or `.zip` archive (30+ languages supported)
   - **Git Repository**: enter Git URL and optional branch
2. Optional: enable "Compare with last review" and select a baseline
3. Click "Start Code Review" and wait for analysis

### Review Results

- Each finding includes: location, severity, category, title, description, suggested fix, code context
- Actions: **Accept** (confirm), **Reject** (dismiss)
- Comparison mode auto-classifies: Fixed / Remaining / New

### History

- All reviews are persisted
- Paginated browsing with score, duration, and cost metrics

---

## Project Structure

```
ai-code-review/
├── docker-compose.yml
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── db_models.py
│   │   ├── models.py
│   │   ├── routers/
│   │   │   ├── review.py
│   │   │   ├── webhook.py
│   │   │   ├── ws.py
│   │   │   └── auth_router.py
│   │   ├── services/
│   │   │   ├── llm_client.py
│   │   │   ├── prompt_builder.py
│   │   │   ├── matcher.py
│   │   │   ├── chunking.py
│   │   │   └── prepare.py
│   │   └── tasks/
│   │       └── review_task.py
│   ├── alembic/
│   └── tests/
└── frontend/
    ├── src/
    │   ├── pages/
    │   ├── components/
    │   └── api/
    └── vite.config.ts
---

## License

MIT
