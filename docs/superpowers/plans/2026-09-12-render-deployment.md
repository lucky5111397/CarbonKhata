# EcoSpot Render Full-Stack Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix TypeScript production build errors, inject dynamic backend API URL support, create a declarative Render Blueprint (`render.yaml`), and deploy EcoSpot frontend and backend to Render.

**Architecture:** Python FastAPI backend deployed as a Render Web Service with uvicorn and health check; React 19 + Vite frontend deployed as a Render Static Site with SPA rewrites (`/*` -> `/index.html`) and dynamic backend API routing.

**Tech Stack:** FastAPI, Uvicorn, Python 3.11, React 19, TypeScript, Vite, Tailwind CSS, Render Blueprint.

## Global Constraints
- No Em Dashes in documentation or commits (use hyphens, colons, or parentheses).
- Minimal / No Emojis.
- Permanent fixes only (clean up unused TS imports, no `@ts-ignore`).
- Never commit secrets (`GEMINI_API_KEY`) to git; pass them via Render environment variables.
- Always provide manual verification steps.

---

### Task 1: Fix Frontend Strict TypeScript Build Errors

**Files:**
- Modify: `frontend/src/components/AuditWizard.tsx:15-27`
- Modify: `frontend/src/components/Navbar.tsx:1-18`

**Interfaces:**
- Consumes: `lucide-react` icon definitions
- Produces: Clean, zero-error production build under strict `tsc -b && vite build`

- [ ] **Step 1: Check existing build failure**

Run: `npm run build` in `frontend/`
Expected: Fail with TS6133 unused variables (`Scale`, `IndianRupee`, `Layers`, `HelpCircle`, `Plus`).

- [ ] **Step 2: Remove unused icon imports in `frontend/src/components/AuditWizard.tsx`**

Remove `Scale`, `IndianRupee`, `Layers`, `HelpCircle` from the `lucide-react` import list.

- [ ] **Step 3: Remove unused `Plus` import in `frontend/src/components/Navbar.tsx`**

Remove `Plus` from the `lucide-react` import list.

- [ ] **Step 4: Run frontend build to verify success**

Run: `npm run build` in `frontend/`
Expected: PASS with output in `frontend/dist/`.

- [ ] **Step 5: Commit changes**

```bash
git add frontend/src/components/AuditWizard.tsx frontend/src/components/Navbar.tsx
git commit -m "fix(frontend): remove unused lucide icons for strict typescript build"
```

---

### Task 2: Configure Dynamic Backend API Base URL and Frontend Environment

**Files:**
- Modify: `frontend/src/services/api.ts:14`
- Create: `frontend/.env.example`

**Interfaces:**
- Consumes: `import.meta.env.VITE_API_URL`
- Produces: Dynamic API endpoint resolution with local `http://127.0.0.1:8000/api` fallback

- [ ] **Step 1: Update API base URL in `frontend/src/services/api.ts`**

Replace line 14:
```typescript
const API_BASE_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api').replace(/\/+$/, '');
```

- [ ] **Step 2: Create `frontend/.env.example`**

```
# EcoSpot Frontend Environment Configuration
# Set this to your live Render backend URL or leave empty for local development
VITE_API_URL=http://127.0.0.1:8000/api
```

- [ ] **Step 3: Re-verify build**

Run: `npm run build` in `frontend/`
Expected: PASS.

- [ ] **Step 4: Commit changes**

```bash
git add frontend/src/services/api.ts frontend/.env.example
git commit -m "feat(frontend): support dynamic VITE_API_URL for production deployment"
```

---

### Task 3: Create Render Infrastructure Blueprint (`render.yaml`)

**Files:**
- Create: `render.yaml` (root)

**Interfaces:**
- Consumes: Render Blueprint spec schema
- Produces: Automated service definition for `ecospot-api` and `ecospot-web`

- [ ] **Step 1: Write `render.yaml`**

```yaml
services:
  - type: web
    name: ecospot-api
    runtime: python
    region: singapore
    plan: free
    rootDir: backend
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
    healthCheckPath: /health
    autoDeploy: true
    envVars:
      - key: PYTHON_VERSION
        value: 3.11.9
      - key: GEMINI_API_KEY
        sync: false

  - type: static
    name: ecospot-web
    region: singapore
    plan: free
    rootDir: frontend
    buildCommand: npm install && npm run build
    staticPublishPath: ./dist
    autoDeploy: true
    routes:
      - type: rewrite
        source: /*
        destination: /index.html
    envVars:
      - key: VITE_API_URL
        fromService:
          type: web
          name: ecospot-api
          property: host
```

- [ ] **Step 2: Verify `render.yaml` syntax and commit**

```bash
git add render.yaml
git commit -m "ci: add declarative Render blueprint for fullstack deployment"
```

---

### Task 4: Push Clean Commits to GitHub and Provision on Render

**Files:**
- None (Git remote & Render API operations)

**Interfaces:**
- Consumes: GitHub remote `origin/main`, Render Workspace `tea-d2ljt73ipnbc738bekm0`
- Produces: Live running backend and frontend on Render

- [ ] **Step 1: Push verified commits to `origin main`**

Run: `git push origin main`

- [ ] **Step 2: Create Render Backend Web Service via Render MCP**

Create `ecospot-api` with `repo: https://github.com/sizwinz/EcoSpot`, `rootDir: backend`, `env: python`, `buildCommand: pip install -r requirements.txt`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and set `GEMINI_API_KEY`.

- [ ] **Step 3: Create Render Frontend Static Site via Render MCP**

Create `ecospot-web` with `repo: https://github.com/sizwinz/EcoSpot`, `rootDir: frontend`, `buildCommand: npm install && npm run build`, `publishDir: dist`, `VITE_API_URL: https://ecospot-api.onrender.com/api`.

---

### Task 5: End-to-End Verification

**Files:**
- None

**Interfaces:**
- Consumes: Live endpoints
- Produces: Verified production deployment

- [ ] **Step 1: Test backend `/health` endpoint**

Run curl / fetch on `https://ecospot-api.onrender.com/health`
Expected: HTTP 200 `{"status": "healthy", "service": "EcoSpot Backend", "version": "1.0.0"}`

- [ ] **Step 2: Test frontend live site**

Open frontend URL in browser, verify audit calculation, preset switching, bill extraction, and scenario simulation.
