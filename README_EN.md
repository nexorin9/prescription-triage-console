# Prescription Triage Console

## Overview

The Prescription Triage Console is an intelligent prescription risk assessment and priority queue management tool for **pharmacy review pharmacists**.

### Core Value

When processing 200–500 prescriptions per shift, high-risk prescriptions (hepatorenal contraindications, drug interactions, dose violations) are often buried among low-risk ones, unable to be prioritized. This system uses a multi-factor risk scoring state machine to intelligently triage prescriptions into HIGH/MEDIUM/LOW tiers, automatically pushing high-risk prescriptions to the top of the pharmacist's priority queue.

### Target Users

- Pharmacy review pharmacists
- IT department system administrators
- Clinical pharmacy managers

## Technical Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Node.js API Layer                         │
│  (Express REST API + WebSocket Real-time Push, Port 3000)   │
└─────────────────────┬───────────────────────────────────────┘
                      │ HTTP / JSON
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                 Python Bridge (Port 5000)                   │
│  Bridge Layer: Receives Node.js requests, invokes rule engine│
└─────────────────────┬───────────────────────────────────────┘
                      │ Invocation
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                   Python Rule Engine                        │
│  - Contraindicated Drug Interaction Detection               │
│  - Dose Limit Detection                                    │
│  - Hepatorenal Function Contraindication Detection         │
│  - Risk Scoring State Machine                               │
│  - Priority Queue Management                                │
│  - Audit Logging                                            │
└─────────────────────────────────────────────────────────────┘
```

### Tech Stack

- **Python**: Rule engine, risk scoring core, audit logging
- **Node.js/TypeScript**: REST API, WebSocket real-time push, CLI tools
- **Data Format**: JSON / CSV

## Core Modules

| Module | Description |
|--------|-------------|
| Data Ingestion/Parsing | Drug safety rule library loading, prescription data reading, CSV/JSON format adaptation |
| Rule Engine | Contraindicated drug detection, dose limit detection, organ function detection |
| Risk Scoring State Machine | Three-factor weighting (interactions → dose → organ function) → HIGH/MEDIUM/LOW |
| Output/Reporting | CLI reports, REST API, WebSocket real-time push |
| Persistence/Configuration | Audit logging, hot-reload rule configuration |

## Minimal Data Contract

### Input (Prescription)

```json
{
  "prescription_id": "<EXAMPLE_ID>",
  "patient_id": "<EXAMPLE_PATIENT>",
  "drug_list": [
    {
      "drug_code": "N05AH04",
      "drug_name": "<EXAMPLE_DRUG>",
      "dose": 100,
      "unit": "mg",
      "route": "oral"
    }
  ],
  "renal_function": {
    "eGFR": 85,
    "creatinine": 1.1
  }
}
```

### Output (RiskResult)

```json
{
  "prescription_id": "<EXAMPLE_ID>",
  "risk_score": 85,
  "risk_level": "HIGH",
  "factors": ["RENAL", "CONTRAINDICATED"],
  "matched_rules": [
    {
      "rule_type": "renal_contraindicated",
      "severity": "HIGH",
      "description": "Drug contraindicated for patients with renal impairment"
    }
  ],
  "triage_result": "HIGH",
  "push_status": "broadcasted"
}
```

## Installation

### Prerequisites

- Python 3.10+
- Node.js 18+
- npm or yarn

### Installation Steps

```bash
# Clone the repository
git clone <repository-url>
cd prescription-triage-console

# Install Python dependencies
pip install -r requirements.txt

# Install Node.js dependencies
cd src/node
npm install
```

### Environment Variables

Copy `.env.example` to `.env` and fill in the required configuration:

```bash
OPENAI_API_KEY=your_api_key_here  # Optional, used for LLM review suggestions
```

## Quick Demo

### Windows (PowerShell)

```powershell
.\demo\run_demo.ps1
```

### Linux / macOS

```bash
./demo/run_demo.sh
```

### Manual Startup

```bash
# Start Python Bridge (Port 5000)
cd src/python
python -m bridge

# Start Node.js API (Port 3000)
cd src/node
npm run start
```

### API Demo

```bash
# Submit a prescription
curl -X POST http://localhost:3000/api/prescriptions/submit \
  -H "Content-Type: application/json" \
  -d @data/sample_prescriptions.json

# View priority queue
curl http://localhost:3000/api/triage-queue

# View queue statistics
curl http://localhost:3000/api/triage-queue/stats
```

## CLI Usage

```bash
# View priority queue
cd src/node
npx ts-node src/cli/commands.ts triage queue list

# View queue statistics
npx ts-node src/cli/commands.ts triage queue stats

# View rule configuration
npx ts-node src/cli/commands.ts config rules show
```

## API Documentation

### REST API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/prescriptions/submit` | POST | Submit prescription |
| `/api/prescriptions/:id/risk-result` | GET | Query risk result |
| `/api/triage-queue` | GET | Get priority queue |
| `/api/triage-queue/stats` | GET | Get queue statistics |
| `/api/audit-log` | GET | Get audit log |
| `/api/rules/reload` | POST | Trigger rule hot-reload |
| `/api/config/rules/version` | GET | Get rule version |
| `/health` | GET | Health check |

### WebSocket

WebSocket service listens on `ws://localhost:3000` and supports the following message types:

- `high_risk_prescription`: High-risk prescription alert
- `triage_update`: Queue update notification
- `queue_stats`: Queue statistics update

## Architecture Notes

### Risk Scoring Rules

| Risk Factor | Description | Weight |
|-------------|-------------|--------|
| CONTRAINDICATED | Contraindicated drug combination | +40 |
| DOSE_EXCEEDED | Dose limit exceeded | +25 |
| HEPATIC | Hepatic function contraindication | +30 |
| RENAL | Renal function contraindication | +30 |

### Triage Thresholds

| Risk Score | Triage Level | Recommended Action |
|------------|--------------|---------------------|
| ≥70 | HIGH | Immediately push to top of priority queue |
| 40–69 | MEDIUM | Normal queue, medium priority |
| <40 | LOW | Auto-pass, delayed review |

## Project Structure

```
prescription-triage-console/
├── .gitignore
├── README.md
├── README_EN.md
├── buymeacoffee.png
├── requirements.txt
├── data/
│   ├── drug_safety_rules.json   # Drug safety rule library
│   └── sample_prescriptions.csv # Desensitized sample data
├── src/
│   ├── python/                  # Python rule engine
│   │   ├── __init__.py
│   │   ├── data_models.py       # Data models
│   │   ├── prescription_reader.py
│   │   ├── rules_loader.py
│   │   ├── rule_engine.py
│   │   ├── risk_scorer.py
│   │   ├── triage_queue.py
│   │   ├── audit_logger.py
│   │   ├── rules_config_manager.py
│   │   ├── llm_suggester.py
│   │   ├── main.py
│   │   ├── cli.py
│   │   └── bridge.py            # Python Bridge service
│   └── node/                    # Node.js API layer
│       ├── package.json
│       ├── tsconfig.json
│       └── src/
│           ├── index.ts
│           ├── api/
│           │   ├── routes.ts
│           │   ├── websocket.ts
│           │   └── ...
│           └── cli/
│               └── commands.ts
├── tests/
│   ├── python/
│   ├── node/
│   └── integration/
└── demo/
    ├── run_demo.sh
    └── run_demo.ps1
```

## License

MIT License