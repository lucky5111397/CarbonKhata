# EcoSpot Render Full-Stack Deployment Specification

## 1. Overview
This specification details the production deployment architecture for **EcoSpot** on Render using a declarative Infrastructure-as-Code Blueprint (`render.yaml`). The deployment provisions a coordinated Python FastAPI Web Service for the calculation engine and a Vite-built React Static Site with SPA rewrites for the user interface.

## 2. Infrastructure Architecture
The deployment utilizes Render's managed cloud infrastructure across two coordinated services in the `singapore` region:

```
[User Browser / PWA Client]
       |
       +---> [Render Static Site: ecospot-web]
       |     - Static assets from frontend/dist
       |     - SPA rewrite: /* -> /index.html
       |
       +---> [Render Web Service: ecospot-api]
             - FastAPI Python 3.11 backend
             - /health probe
             - Optional GEMINI_API_KEY for live AI
```

### 2.1 Services Definition (`render.yaml`)
```yaml
services:
  # -------------------------------------------------------------
  # Backend: FastAPI Emission & Tariff Engine
  # -------------------------------------------------------------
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

  # -------------------------------------------------------------
  # Frontend: React 19 + Vite Static Site
  # -------------------------------------------------------------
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

## 3. Code Modifications & Build Hardening

### 3.1 Frontend TypeScript Strict Build Fixes
During `npm run build`, `tsc -b` strictly checks for unread imports. The following imports are cleaned:
- `frontend/src/components/AuditWizard.tsx`: Remove unused imports `Scale`, `IndianRupee`, `Layers`, and `HelpCircle`.
- `frontend/src/components/Navbar.tsx`: Remove unused import `Plus`.

### 3.2 Dynamic Backend URL Resolution
In `frontend/src/services/api.ts`, replace the hardcoded local URL:
```typescript
const API_BASE_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api').replace(/\/+$/, '');
```
When `VITE_API_URL` is passed (e.g. `https://ecospot-api.onrender.com`), requests route directly to the production backend. If omitted, it falls back to local development.

### 3.3 Environment Documentation
Add `frontend/.env.example`:
```
VITE_API_URL=http://127.0.0.1:8000/api
```

## 4. Security & Environment Variable Management
- `GEMINI_API_KEY` is provided directly via Render environment variables. It will never be committed to git or exposed in client bundles.
- CORS on `ecospot-api` allows cross-origin requests from `ecospot-web.onrender.com`.

## 5. Verification Plan

### 5.1 Automated Verification
1. **Frontend Local Build**:
   ```bash
   cd frontend && npm run build
   ```
   Must compile cleanly with zero TypeScript or bundling errors.
2. **Backend Test Suite**:
   ```bash
   cd backend && python -m pytest
   ```
   Must pass all unit tests.

### 5.2 Post-Deployment Manual Verification
1. Open `https://<frontend-slug>.onrender.com/` in a browser.
2. Verify home page loads and audits render with live metrics.
3. Test utility bill upload and tariff calculator.
4. Verify backend health endpoint responds at `https://<backend-slug>.onrender.com/health`.
