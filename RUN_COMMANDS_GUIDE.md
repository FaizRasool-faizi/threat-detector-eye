# Quick Run Guide — Perimeter Awareness System

## Application URLs
- **Frontend Dashboard:** [http://localhost:5174](http://localhost:5174)
- **Backend API Gateway:** [http://127.0.0.1:8001](http://127.0.0.1:8001)
- **API Swagger Docs:** [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs)

---

## 1. Run Backend (Terminal 1)

Open Command Prompt (CMD) and run:

```cmd
d:
cd d:\Faiz\SMIT\compare\perimeter-awareness
.\.venv\Scripts\activate
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8001 --reload
```

> **Single-line shortcut (no venv activation needed):**
> ```cmd
> d: && cd d:\Faiz\SMIT\compare\perimeter-awareness && .\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8001
> ```

---

## 2. Run Frontend (Terminal 2)

Open a **new** Command Prompt (CMD) window and run:

```cmd
d:
cd d:\Faiz\SMIT\compare\perimeter-awareness\frontend
npm run dev
```

> **Or run directly from the project root:**
> ```cmd
> d:
> cd d:\Faiz\SMIT\compare\perimeter-awareness
> npm --prefix frontend run dev
> ```

---

## 3. Stop Running Servers
Press `Ctrl + C` in the respective terminal window to stop the server.

---

## 4. One-Click Launchers
Double-click any of these files in the project root:
- `start_backend.bat` — Starts the backend server on port `8001`.
- `start_frontend.bat` — Starts the frontend dev server on port `5174`.
- `stop_all.bat` — Terminates all running backend and frontend instances immediately.
