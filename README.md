# SCSVMV AI University Enquiry Assistant

A full-stack university enquiry assistant for Sri Chandrasekharendra Saraswathi Viswa Mahavidyalaya (SCSVMV), Kanchipuram.

## Abstract
This project provides a responsive university information portal backed by a Flask REST API. Students can ask questions in natural language and receive answers retrieved from a curated FAQ knowledge base. Sentence Transformers generate semantic embeddings; a confidence threshold prevents unsupported answers. Every grounded answer carries a university source URL. Admin users can manage FAQs and review enquiries through a protected dashboard.

## Problem statement
University information is distributed across pages and documents. Students may struggle to locate current admissions, programme, fee, hostel and contact information. The system centralises verified information and provides a conversational interface while routing unknown or policy-sensitive questions to official university channels.

## Objectives
- Provide a polished, accessible student enquiry experience.
- Retrieve FAQ answers semantically rather than relying only on exact keywords.
- Attribute answers to official university sources.
- Avoid inventing fees, dates, eligibility or placement statistics.
- Provide secure FAQ administration and enquiry analytics.

## Existing system
Students navigate multiple university pages or contact offices directly. Information discovery can be time-consuming, and a generic keyword chatbot may return irrelevant answers.

## Proposed system
React + Vite provides the user interface; Flask exposes validated REST endpoints; SQLAlchemy stores FAQs, conversations and feedback in SQLite locally or PostgreSQL in production. On first startup, an empty database is automatically seeded from `dataset/faqs.json`; `python seed.py` can also be run manually. Sentence Transformers perform semantic FAQ retrieval with a conservative confidence threshold.

## System architecture
```mermaid
flowchart LR
  A[Student browser] --> B[React + Vite UI]
  B -->|HTTPS JSON| C[Flask REST API]
  C --> D[Semantic retrieval service]
  D --> E[Sentence Transformer embeddings]
  D --> F[Verified FAQ knowledge base]
  C --> G[(SQLite / PostgreSQL)]
  H[Admin browser] --> B
  H -->|Signed admin token| C
```

## Modules
1. Student landing page and chat.
2. FAQ semantic retrieval and confidence fallback.
3. Source attribution and follow-up prompts.
4. Feedback collection.
5. Admin authentication and FAQ CRUD.
6. Conversation analytics and CSV export.

## AI/NLP methodology
FAQ questions and aliases are embedded with `sentence-transformers/all-MiniLM-L6-v2`. Incoming questions are embedded and compared using cosine similarity. A configurable threshold (default `0.43`) gates answers. If the model is unavailable, a deterministic TF-IDF fallback is used; the API reports the active retrieval mode in health metadata. The system returns a safe contact fallback when confidence is insufficient.

## Database design
- `faqs`: category, question, answer, aliases, source URL, verification date and active state.
- `conversations`: session identifier, user question, answer, matched FAQ, confidence and timestamp.
- `feedback`: conversation ID, rating and optional comment.
- Admin identity is configured through environment variables; passwords are verified with Werkzeug's password hashing.

## Hardware and software requirements
- Windows 10/11, 8 GB RAM recommended.
- Python 3.10+ and Node.js 20+.
- Modern Chromium, Firefox or Edge browser.
- Internet connection for package installation and model download.

## Testing
Run `pytest` in `backend/`. Tests cover health, FAQ listing, chat input validation, unknown question fallback, feedback persistence and admin authorization. Run `npm run build` in `frontend/` for the production bundle.

## Limitations
- Answers are only as current as the source-verified FAQ records.
- Semantic retrieval is not a generative LLM; it selects reviewed answers.
- The first Sentence Transformer run downloads the model. Offline installations use the lexical fallback.
- No claim is made that the FAQ dataset exhaustively represents all university policies.

## Future enhancements
- Official Tamil FAQ translations reviewed by the university.
- University SSO and role-based multi-admin management.
- Scheduled source freshness checks and FAQ approval workflow.
- Human handoff integration with the university's official enquiry system.
- Analytics dashboards with privacy-preserving aggregation.

## Local installation (Windows 10)
### 1. Prerequisites
Install Python 3.10+ and Node.js 20+. Open PowerShell in the project folder.

### 2. Backend
```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python seed.py
python app.py
```
Backend runs at `http://127.0.0.1:5000`. API health: `http://127.0.0.1:5000/api/health`.

### 3. Frontend (second terminal)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```
Open `http://localhost:5173`.

### 4. Default admin configuration
Edit `backend/.env` and set a unique `ADMIN_USERNAME` and strong `ADMIN_PASSWORD`. Do not commit `.env`. Admin route: `http://localhost:5173/admin`.

## Docker (optional)
From the repository root, build and run with:
```powershell
docker build -f backend/Dockerfile -t scsvmv-enquiry .
docker run --rm -p 5000:10000 -e SECRET_KEY=replace-me -e ADMIN_USERNAME=admin -e ADMIN_PASSWORD=change-me scsvmv-enquiry
```
For durable production data, connect PostgreSQL using `DATABASE_URL`; the container filesystem is not a persistent database.

## Production deployment on Render

The repository includes a `render.yaml` Blueprint for the Flask API, static React site, and PostgreSQL database. The FAQ dataset is also copied into `backend/dataset/` so it is available when Render builds the backend from the `backend` root directory.

1. Push the complete project to GitHub. Keep `.env`, database files, `.venv`, `node_modules`, and credentials out of Git.
2. In Render, choose **New → Blueprint**, connect this repository, and deploy the Blueprint.
3. When prompted, set `ADMIN_USERNAME`, a strong `ADMIN_PASSWORD`, and `FRONTEND_ORIGIN` (the deployed frontend URL; it can be updated after the first deploy).
4. After both services are created, copy the backend service URL (for example `https://scsvmv-enquiry-api.onrender.com`). Set the frontend Static Site variable `VITE_API_URL` to that URL, then redeploy the frontend.
5. Set the backend `FRONTEND_ORIGIN` to the exact frontend URL (for example `https://scsvmv-enquiry-web.onrender.com`) and redeploy the backend.
6. Verify `https://YOUR-API-URL/api/health`, then test chat, feedback, and `/admin` on the frontend URL.

The free Render web service can sleep after 15 minutes without traffic and may take about a minute to wake. Free Render Postgres databases expire after 30 days, so upgrade or migrate the database before relying on it for long-term records. A free deployment is suitable for a college demo, not guaranteed always-on production hosting. The default deployment uses TF-IDF retrieval to avoid downloading a large transformer model on a small free instance.

## API summary
- `GET /api/health`
- `GET /api/faqs?category=Admissions`
- `POST /api/chat` with `{ "message": "...", "session_id": "..." }`
- `POST /api/feedback` with `{ "conversation_id": 1, "rating": 1, "comment": "" }`
- `POST /api/admin/login`
- `GET /api/admin/overview`
- `GET /api/admin/faqs`
- `POST /api/admin/faqs`
- `PUT /api/admin/faqs/<id>`
- `DELETE /api/admin/faqs/<id>`
- `GET /api/admin/conversations`
- `GET /api/admin/export.csv`

## Security and privacy
Use HTTPS in production, rotate secrets, use a strong admin password, configure a narrow frontend origin, and keep database credentials outside Git. Enquiry logs contain submitted text; publish an appropriate privacy notice before public use.
