# Easy DevOps AI

An agentic platform that automates Azure DevOps and Agile planning workflows for three personas:

| Persona | Codename | Purpose |
|---|---|---|
| Developer | **DevLab** | Best-practice review, secret scanning, branch → wiki generation with diagrams |
| Agile Manager | **SprintForge** | Sprint planning, capacity-aware work item creation, editable table + calendar view |
| Executive / Leadership | **ExecPulse** | Portfolio dashboard + end-to-end project Q&A chat |

## Architecture

```
┌──────────────────────────┐         ┌──────────────────────────┐
│  React + Vite frontend   │ ──HTTP─▶│  FastAPI backend         │
│  (DevLab / SprintForge / │         │  Microsoft Agent         │
│   ExecPulse personas)    │         │  Framework orchestrator  │
└──────────────────────────┘         └─────────┬────────────────┘
                                               │
        ┌──────────────────────────────────┼──────────────────────────────┐
        ▼                ▼                     ▼                ▼             ▼
  Azure DevOps      Microsoft Learn      Foundry endpoint   Azure        Azure
      MCP                MCP                 (LLM)         Cosmos DB    DevOps
```

## Tech stack

- **Frontend:** React 18, Vite, TypeScript, TanStack Query, React Router, FullCalendar, Mermaid, Recharts
- **Backend:** Python 3.11, FastAPI, Microsoft Agent Framework, Azure SDK
- **Auth:** `AzureCliCredential` (with `DefaultAzureCredential` fallback)
- **LLM:** Foundry endpoint (Azure AI Foundry)
- **State / persistence:** Azure Cosmos DB
- **MCP servers:** Azure DevOps MCP, Microsoft Learn MCP

## Repo layout

```
.
├── backend/         # FastAPI + agent framework
├── frontend/        # React + Vite UI
├── docs/            # Architecture notes
└── README.md
```

---

## Local developer setup

Follow these steps in order. You need **two terminals** running at the same time — one for the backend, one for the frontend.

### Step 1 — Prerequisites

Install the following tools before you begin:

| Tool | Minimum version | Download |
|---|---|---|
| Python | 3.11 | https://www.python.org/downloads/ |
| Node.js | 20 LTS | https://nodejs.org/ |
| Azure CLI | latest | https://learn.microsoft.com/cli/azure/install-azure-cli |
| Git | any | https://git-scm.com |

Verify your installs:

```powershell
python --version        # should print 3.11.x or higher
node --version          # should print v20.x.x or higher
npm --version
az --version
```

---

### Step 2 — Get the `.env` file from Jai

The application requires a `.env` file in the **`backend/`** folder that contains API keys, connection strings, and Azure configuration. This file is **not committed to git** for security reasons.

> **Ask Jai Rathinavel (`jai.rathinavel@valtech.com`) to send you the `.env` file before continuing.**

Once you have it, place it at:

```
vt-mft-ai-hackathon-26/
└── backend/
    └── .env        ← paste here
```

The file will look something like this (values omitted — Jai will provide the real ones):

```
AZURE_TENANT_ID=...
AZURE_SUBSCRIPTION_ID=...
FOUNDRY_PROJECT_ENDPOINT=...
COSMOS_ENDPOINT=...
COSMOS_KEY=...
ADO_ORGANIZATION=...
ADO_DEFAULT_PROJECT=...
ADO_PAT=...
```

---

### Step 3 — Clone the repository

```powershell
git clone <repo-url>
cd vt-mft-ai-hackathon-26
```

---

### Step 4 — Log in to Azure CLI

The backend uses your Azure CLI credentials for Azure DevOps and other services.

```powershell
az login
# If your organisation uses a specific tenant, run:
az login --tenant <AZURE_TENANT_ID>
```

---

### Step 5 — Set up the Python virtual environment (backend)

Run all of the following from the **repo root**:

```powershell
# Create the virtual environment (only needed once)
python -m venv .venv

# Activate it (run this every time you open a new terminal)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1

# Install Python dependencies
pip install -r requirements.txt
```

> **Tip — you should see `(.venv)` at the start of your prompt after activation.**

---

### Step 6 — Start the backend server (Terminal 1)

Keep this terminal open while you work.

```powershell
# From the repo root, with the venv activated:
cd backend
uvicorn app.main:app --reload --port 8000
```

You should see output like:

```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started reloader process ...
```

The interactive API docs are available at **http://localhost:8000/docs**.

---

### Step 7 — Install Node.js dependencies (frontend — first time only)

Open a **new terminal** (keep the backend terminal running):

```powershell
cd frontend
npm install
```

This downloads all JavaScript packages into `frontend/node_modules/`. It only needs to run once, or again when `package.json` changes.

---

### Step 8 — Start the frontend dev server (Terminal 2)

```powershell
# Still inside frontend/
npm run dev
```

You should see:

```
  VITE v6.x.x  ready in xxx ms

  ➜  Local:   http://localhost:5173/
```

Open **http://localhost:5173** in your browser.

---

### Both servers summary

| Terminal | Command | URL |
|---|---|---|
| Terminal 1 (backend) | `uvicorn app.main:app --reload --port 8000` | http://localhost:8000 |
| Terminal 2 (frontend) | `npm run dev` | http://localhost:5173 |

The frontend proxies all `/api/*` calls to the backend automatically (configured in `frontend/vite.config.ts`).

---

### Troubleshooting

**`ModuleNotFoundError: No module named 'pydantic_settings'`**  
Your system Python is being used instead of the venv. Make sure you activated the venv (Step 5) and that `(.venv)` is shown in the prompt. If using VS Code, select the venv interpreter with **Ctrl+Shift+P → Python: Select Interpreter** and choose `.venv`.

**`az login` prompts loop / wrong tenant**  
Set `AZURE_TENANT_ID` in your `.env` and pass `--tenant` to `az login`.

**Port 8000 already in use**  
Change the port: `uvicorn app.main:app --reload --port 8001` and update `VITE_API_BASE_URL=http://localhost:8001` in a `frontend/.env.local` file.

**`npm install` fails on Windows**  
Run PowerShell as Administrator and retry. If using Node 22+, downgrade to Node 20 LTS.

**Backend returns 400 on assistant chat**  
The `X-User-Id` header is attached automatically by the frontend. If you are calling the API directly (e.g. via curl or Postman), add `-H "X-User-Id: test-user"` to your request.

---

## Personas at a glance

### DevLab
- Pick an Azure DevOps repo + branch
- **Best-practice adviser:** scans changed files, lists violations with severity & fix hints
- **Security scanner:** detects hard-coded secrets, credentials, tokens, connection strings
- **Wikify:** generates org-standard documentation for the branch including Mermaid flow & process diagrams; can publish to the project wiki

### SprintForge
- Generates user stories & tasks from a feature/epic prompt
- Pulls developer availability from Azure DevOps
- Produces a capacity-balanced sprint plan
- Editable table — tweak hours, assignees, priority inline
- Calendar view of the proposed sprint
- One-click publish: creates work items in Azure DevOps with assignments

### ExecPulse
- Static project dashboard (velocity, burn-down, risk, blockers, work item flow)
- Chat with the whole project (work items, wiki, repos, build history)

## Security notes

- No secrets are stored client-side; all credentials live in backend env / Azure
- Backend authenticates outbound calls with `AzureCliCredential`
- Cosmos DB is the only persistence layer; do not log raw secret-scan findings
```
