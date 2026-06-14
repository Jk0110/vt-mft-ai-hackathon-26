# AgilePilot — backend

FastAPI + Microsoft Agent Framework backend for the three personas: **DevLab**,
**SprintForge**, **ExecPulse**.

## Run

```powershell
# .env lives at the repo root (one level up from /backend)
copy ..\.env.example ..\.env
# edit ..\.env with your Foundry / Cosmos / ADO values

cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

`AzureCliCredential` is used for all outbound Azure calls — run `az login` first.

## Layout

```
app/
├── main.py              # FastAPI app + CORS + lifespan
├── config.py            # Pydantic settings loaded from .env
├── core/                # auth, cosmos, foundry, logging
├── mcp/                 # MCP client + ADO/MS Learn/Work IQ adapters
├── agents/              # persona system prompts + agent wrappers
├── services/            # business logic for each persona feature
├── models/              # Pydantic request/response models
└── routers/             # /api/developer, /api/sprint, /api/executive
```

## Endpoints

| Method | Path | Persona | Purpose |
|---|---|---|---|
| GET | `/health` | – | liveness |
| GET | `/api/developer/repos?project=…` | DevLab | list ADO repos |
| GET | `/api/developer/branches?project=…&repository=…` | DevLab | list branches |
| POST | `/api/developer/review` | DevLab | best-practice review of a branch |
| POST | `/api/developer/security-scan` | DevLab | scan for secrets / hardcoded creds |
| POST | `/api/developer/wikify` | DevLab | branch → wiki Markdown (with Mermaid diagrams) |
| POST | `/api/sprint/generate_sprint_plan` | SprintForge | generate capacity-aware sprint plan |
| PUT | `/api/sprint/plan` | SprintForge | save manager edits |
| POST | `/api/sprint/plan/calendar` | SprintForge | derive calendar events |
| POST | `/api/sprint/publish` | SprintForge | create work items in Azure DevOps |
| GET | `/api/executive/dashboard?project=…` | ExecPulse | KPIs, burndown, workflow, risks |
| POST | `/api/executive/chat` | ExecPulse | end-to-end project Q&A |

## Tests

```powershell
pytest -q
```
