# AI-Assisted BPMN Model Generation Tool

A full-stack web application that translates natural language business process descriptions into structured **BPMN 2.0 elements** (Tasks, Events, Gateways, and Sequence Flows) with a **rule-based engine first** and **DeepSeek only for what the rules cannot model**.

---

## 🏗️ Architecture & Project Structure

```text
BPMN 2.0/
├── backend/
│   ├── main.py              # FastAPI server, CORS middleware, API endpoints
│   ├── deepseek_extractor.py  # DeepSeek client, prompts, validator-guided retries
│   ├── pipeline.py          # Engine-first routing, AI escalation
│   ├── models.py            # Pydantic schemas for request & BPMN 2.0 response
│   ├── requirements.txt     # Python backend dependencies
│   ├── .env.example         # Template for environment variables
│   └── .env                 # DEEPSEEK_API_KEY configuration
│
├── frontend/
│   ├── src/
│   │   ├── components/      # Header, ProcessInput, ExtractionResult, Cards, JSON viewer, etc.
│   │   ├── samples.js       # Preloaded business process workflows
│   │   ├── App.jsx          # Main application UI
│   │   └── index.css        # Tailwind CSS & custom glassmorphism styles
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.js       # Vite dev server with /api proxy
│
└── README.md
```

---

## 📋 Strict BPMN Output JSON Schema

The tool extracts process elements strictly adhering to this schema:

```json
{
  "tasks": [
    {
      "id": "task_1",
      "name": "Submit leave request",
      "actor": "Employee"
    }
  ],
  "events": [
    {
      "id": "event_1",
      "type": "start",
      "name": "Leave Request Initiated"
    },
    {
      "id": "event_2",
      "type": "end",
      "name": "Leave Process Completed"
    }
  ],
  "gateways": [
    {
      "id": "gateway_1",
      "type": "exclusive",
      "condition": "Is request approved?"
    }
  ],
  "sequence_flows": [
    {
      "from": "task_1",
      "to": "gateway_1",
      "label": null
    },
    {
      "from": "gateway_1",
      "to": "task_2",
      "label": "Approved"
    }
  ]
}
```

---

## 🚀 Getting Started

### 1. Prerequisites
- **Python 3.10+**
- **Node.js 18+** & **npm**
- **DeepSeek API key** (optional; [platform.deepseek.com](https://platform.deepseek.com/api_keys))

---

### 2. Backend Setup (FastAPI)

1. Open a terminal and navigate to the `backend` directory:
   ```bash
   cd backend
   ```

2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Configure the environment:
   ```bash
   cp .env.example .env
   ```
   Set `JWT_SECRET_KEY` (required) and optionally `DEEPSEEK_API_KEY`. Without a DeepSeek key the rule engine
   still handles sequential processes; processes with conditions, parallel steps or loops return a demo model.

4. Start the FastAPI backend server:
   ```bash
   python -m uvicorn main:app --reload --port 8000
   ```
   - Server will be available at: **`http://localhost:8000`**
   - Interactive Swagger API docs: **`http://localhost:8000/docs`**

---

### 3. Frontend Setup (React + Vite + Tailwind)

1. Open a second terminal and navigate to the `frontend` directory:
   ```bash
   cd frontend
   ```

2. Install npm dependencies:
   ```bash
   npm install
   ```

3. Start the Vite development server:
   ```bash
   npm run dev
   ```
   - Web application will be live at: **`http://localhost:5173`**

---

## 🧪 End-to-End Testing & Verification

1. Open **`http://localhost:5173`** in your browser.
2. Click the **"Employee Leave Request"** preset button (or paste your own description):
   > *"An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends."*
3. Click **"Generate BPMN Model"**.
4. The system will process the text and display:
   - **Start & End Events** with event types and triggers.
   - **Tasks** with task IDs, names, and assigned Actors (`Employee`, `Manager`, `HR`).
   - **Gateways** showing conditional decision points (`exclusive` XOR branches).
   - **Sequence Flows** mapping directed node transitions with branch labels (`Approved` / `Rejected`).
   - **Visual Flow Map** showing step-by-step connections.
   - **Raw JSON Tab** to copy or download the structured JSON object.

---

## 🛠️ API Reference

### `POST /api/extract`
Extracts structured BPMN elements from a business process text.

**Request Body:**
```json
{
  "process_text": "An employee submits a leave request. The manager reviews the request. If approved, HR processes the leave. If rejected, the employee is notified and the process ends."
}
```

**Response (200 OK):**
Returns the validated BPMN 2.0 elements JSON object.

### `GET /api/health`
Health check endpoint reporting backend status and whether the DeepSeek API key is configured.


---

## How extraction works (v3)

1. **Rule engine** (`backend/engine/`): deterministic, traceable, free. Handles sequential processes.
2. **DeepSeek** (`backend/deepseek_extractor.py`): called only when the engine declines (conditions, parallel steps, loops, ambiguity). The engine's findings are passed in as hints.
3. **Validator gate**: every model, from either source, must pass `process_validator` and `semantic_validator` (token-game simulation). For AI output, the exact errors are sent back to DeepSeek for up to 3 attempts.
4. Layout, XML generation, validation and scoring never use AI.

See `ROADMAP.md` for status and next steps.
