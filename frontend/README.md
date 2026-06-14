# AgilePilot — frontend

React + Vite + TypeScript UI for the three personas.

## Run

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

The dev server proxies `/api/*` to `http://localhost:8000` (set in
[vite.config.ts](vite.config.ts)). Override with `VITE_API_BASE_URL` if the
backend runs elsewhere.

## Structure

```
src/
├── main.tsx               # Entry: QueryClientProvider + BrowserRouter
├── App.tsx                # Persona routes
├── index.css              # Global theme + components
├── api/                   # Typed axios clients per persona
├── components/
│   ├── layout/            # Sidebar + TopBar + Layout
│   ├── common/            # Card, Spinner, Mermaid, Markdown view, …
│   ├── developer/         # DevLab feature blocks
│   ├── sprint/            # SprintForge editable table + calendar
│   └── executive/         # ExecPulse charts + chat
├── pages/                 # One route per persona
└── types/                 # Shared TypeScript types matching backend models
```

## Personas

- **/developer** → DevLab workbench (branch picker, best-practice adviser, security scanner, wikify).
- **/sprint** → SprintForge planner (generate, edit table, calendar view, publish).
- **/executive** → ExecPulse dashboard (KPIs, burndown, workflow, risks, chat).
