# Zoom Intelligence Service

> **Automatically transcribe, summarize, and extract action items from Zoom meetings** using LangChain + LangGraph + FastAPI.

## Architecture

```mermaid
graph LR
    Z[Zoom Cloud] -->|webhook| API[FastAPI Backend]
    API --> Q[Celery + Redis]
    Q --> W1[Download Recording]
    W1 --> W2[Transcribe - Whisper]
    W2 --> W3[Summarize - LangGraph]
    W3 --> DB[(Postgres)]
    DB --> FE[Next.js Dashboard]
```

## Quick Start

### 1. Prerequisites
- Python 3.11+
- Node.js 18+
- Docker & Docker Compose

### 2. Start Infrastructure
```bash
docker-compose up -d   # Postgres + Redis
```

### 3. Backend Setup
```bash
cd backend
cp ../.env.example ../.env   # Edit with your keys
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 4. Start Celery Worker
```bash
cd backend
celery -A app.workers.celery_app worker --loglevel=info --pool=solo
```

### 5. Frontend Setup
```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

### 6. API Docs
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Environment Variables

See [.env.example](.env.example) for all required configuration.

Key variables:
| Variable | Description |
|----------|------------|
| `DATABASE_URL` | Postgres connection string |
| `REDIS_URL` | Redis connection for Celery |
| `ZOOM_CLIENT_ID` | Zoom OAuth app client ID |
| `ZOOM_CLIENT_SECRET` | Zoom OAuth app client secret |
| `ZOOM_WEBHOOK_SECRET_TOKEN` | Zoom webhook verification token |
| `OPENAI_API_KEY` | OpenAI API key (for Whisper + GPT-4o) |

## Project Structure

```
zoom-intelligence/
├── backend/
│   └── app/
│       ├── api/          # FastAPI route handlers
│       ├── core/         # Config, security, settings
│       ├── db/           # SQLAlchemy models, CRUD, migrations
│       ├── schemas/      # Pydantic request/response schemas
│       ├── services/     # Zoom API, transcription, LLM pipeline
│       ├── workers/      # Celery tasks
│       └── main.py       # App entry point
├── frontend/             # Next.js dashboard
├── mcp-servers/          # MCP integration servers (Milestone 2)
├── docker-compose.yml    # Postgres + Redis
└── .env.example          # Environment template
```

## License

MIT
