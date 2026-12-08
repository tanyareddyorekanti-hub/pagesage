# PageSage — AI-Powered Document Question Answering

**Upload PDFs. Ask questions. Get answers tied to the page they came from.**

PageSage is a full-stack document research workspace. It gives each account a private PDF library, extracts text page-by-page, indexes passages for retrieval, keeps a conversation with each document, and returns answers with clickable page references.

![PageSage](https://img.shields.io/badge/PageSage-Document%20Research-7668ce?style=for-the-badge)
![Backend](https://img.shields.io/badge/API-FastAPI-139b84)
![Frontend](https://img.shields.io/badge/UI-React%20%2B%20Vite-5c6bc0)
![Tests](https://img.shields.io/badge/Backend%20tests-35%20passing-success)

## Features

- **Private accounts:** registration, sign-in, signed expiring access tokens, and salted PBKDF2 password hashing.
- **PDF upload and validation:** checks file signature, upload size, page count, encrypted documents, and parser failures. Duplicate documents are detected per account.
- **Page-aware extraction:** selectable text is extracted independently on each page. Chunks retain page numbers and overlap only within their original page.
- **Local full-text retrieval:** SQLite FTS5 provides lexical search without a hosted vector database, paid embedding API, or external service.
- **Cited question answering:** the default grounded mode returns matching source sentences verbatim with page references. It does not pretend to be an LLM-generated paraphrase.
- **Optional LLM generation:** configure an OpenAI-compatible Chat Completions endpoint or Ollama. Retrieved passages are the only evidence sent to the model; fabricated page labels are removed, and source references are added if a provider omits them.
- **Transparent fallback:** when an optional AI provider is offline or fails, PageSage falls back to grounded excerpts and indicates that it did so.
- **Document overviews:** summary-style prompts sample passages across the document rather than searching only the first page.
- **Persistent conversations:** each document has a saved Q&A history, with a clear-history action.
- **PDF reader:** protected PDF previews, page navigation, and source cards that jump to the referenced page.
- **Workspace dashboard:** document, page and question counts; searchable library; upload/drop zone; document deletion.
- **Deployment-ready structure:** Docker Compose, non-root API container, Nginx reverse proxy, health checks, GitHub Actions CI, tests, and security notes.

## Quick start with Docker (recommended)

Requirements: Docker Engine and the Docker Compose plugin.

```bash
# 1. Download/extract the repository, then enter it
cd PageSage

# 2. Create local configuration
cp .env.example .env
```

Open `.env` and set a unique random secret. For example, generate one with Python:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value in `SECRET_KEY`. For local use, leave `LLM_PROVIDER=extractive`; this mode works without a paid key or external model.

```bash
# 3. Build and start API + web app
docker compose up --build -d

# 4. Follow startup logs (optional)
docker compose logs -f api web
```

Open **http://localhost:8080** and create an account. The API and interactive OpenAPI docs are available at:

- Dashboard: `http://localhost:8080`
- API health: `http://localhost:8080/api/health`
- API docs: `http://localhost:8080/api/docs`

Stop the stack:

```bash
docker compose down
```

Your database and uploaded PDFs remain in the named Docker volume `pagesage_data`. To permanently remove local data as well:

```bash
docker compose down -v
```

## Optional AI providers

PageSage works in grounded extractive mode with no API key. To use a language model, edit `.env` and restart the stack.

### OpenAI-compatible API

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-4.1-mini
OPENAI_BASE_URL=https://api.openai.com/v1
```

Then:

```bash
docker compose up -d --build api
```

### Ollama

Run Ollama somewhere reachable from the API container, pull a chat-capable model, and set:

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=llama3.2
```

On Linux, add the following under the `api` service in `docker-compose.yml` when connecting to an Ollama server on the host:

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

Then rebuild/restart the API. If the provider is unavailable, the app uses the built-in extractive fallback and marks the answer accordingly.

## Run without Docker (developer mode)

Requirements: Python 3.12+ and Node.js 22.12+.

### Backend

```bash
cd PageSage/backend
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Start the API with a local writable data path:

```bash
# macOS/Linux
DATA_DIR=../data DATABASE_PATH=../data/pagesage.db SECRET_KEY=local-dev-secret-change-later \
  uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

For Windows PowerShell:

```powershell
$env:DATA_DIR = "../data"
$env:DATABASE_PATH = "../data/pagesage.db"
$env:SECRET_KEY = "local-dev-secret-change-later"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend (second terminal)

```bash
cd PageSage/frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` requests to `http://localhost:8000`.

## Test the project

```bash
cd PageSage/backend
pip install -r requirements-dev.txt
pytest -q
```

The bundled `samples/sample-research-brief.pdf` is a text-based three-page PDF suitable for testing upload, page citations, and the preview pane.

## API overview

All endpoints except health, registration, login and public config require `Authorization: Bearer <access_token>`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/auth/register` | Create account |
| `POST` | `/api/auth/login` | Sign in |
| `GET` | `/api/auth/me` | Current account |
| `GET` | `/api/stats` | Workspace counts |
| `GET` | `/api/documents` | List owned documents |
| `POST` | `/api/documents` | Upload/index PDF (`multipart/form-data`, field `file`) |
| `GET` | `/api/documents/{id}` | Document metadata |
| `GET` | `/api/documents/{id}/file` | Protected original PDF |
| `GET` | `/api/documents/{id}/pages/{page}` | Extracted page text |
| `GET` | `/api/documents/{id}/messages` | Conversation history |
| `POST` | `/api/documents/{id}/ask` | Ask a question (`{"question":"..."}`) |
| `DELETE` | `/api/documents/{id}/messages` | Clear conversation |
| `DELETE` | `/api/documents/{id}` | Delete document, index, chat and file |
| `GET` | `/api/config` | Public runtime capabilities/config |

Full request/response schemas are available at `/api/docs` while the API is running.

## How answers are grounded

1. PyPDF extracts selectable text from each PDF page, retaining the source page number.
2. Text is split into overlapping chunks **within that page only**.
3. SQLite FTS5 retrieves matching chunks only from the authenticated user's selected document.
4. In `extractive` mode, the answer is assembled from verbatim relevant sentences and each sentence carries `[p. N]`.
5. In `openai` or `ollama` mode, the provider receives only retrieved PDF passages. Page citations are restricted to pages actually retrieved, with source cards shown separately in the UI.

The built-in retriever is lexical (FTS5), not a semantic embedding index. Specific wording from the document generally gives the strongest retrieval. The overview prompt uses page-distributed sampling. If a question has no matching evidence, PageSage says it could not find a supporting passage instead of inventing an answer.

## Important limitations

- **Scanned PDFs:** OCR is not included. Image-only or scanned files are accepted and marked `needs_ocr`, but cannot be queried until an OCR step is added.
- **PDF preview:** the browser's built-in PDF viewer is used inside an iframe. Browser PDF support is required.
- **AI is optional:** default mode is exact extractive retrieval. Natural-language generation requires a configured OpenAI-compatible provider or Ollama instance.
- **Production hardening:** see [SECURITY.md](SECURITY.md). This repository is a functional portfolio/development foundation, not a compliance-certified document SaaS.

## Tech stack

- Frontend: React 19, TypeScript, Vite 8, Lucide icons, custom responsive CSS.
- Backend: Python, FastAPI, Pydantic, pypdf, HTTPX.
- Persistence/search: SQLite, foreign-key ownership constraints, FTS5 full-text index.
- Runtime: Docker Compose, non-root Python container, Nginx reverse proxy.

## Repository layout

```text
PageSage/
├── backend/
│   ├── app/                 # API, auth, PDF extraction, retrieval, LLM adapters
│   ├── tests/               # API, security, chunking and retrieval tests
│   ├── Dockerfile
│   └── requirements*.txt
├── frontend/
│   ├── src/                 # React application and styles
│   ├── Dockerfile
│   └── nginx.conf
├── samples/                 # Test PDF
├── docs/                    # Validation notes
├── .github/workflows/       # CI
├── docker-compose.yml
├── .env.example
├── SECURITY.md
└── README.md
```

## License

MIT — see [LICENSE](LICENSE).
