# Document Question Answering System
Rule-based QA with forward chaining. No NLP, no RAG.

## Structure
- backend/engine.js     – fact extraction, forward chaining, question patterns
- backend/server.js     – REST API + static file server (pure Node.js)
- backend/document.txt  – default document (Solar System)
- frontend/             – index.html, style.css, app.js

## Run
    cd backend
    node server.js
Open http://localhost:3000  (needs Node 14+; no npm install)

## API
- GET  /api/document
- POST /api/build  {"document": "..."}
- POST /api/ask    {"question": "..."}
