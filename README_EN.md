# Pathology TAT (Turnaround Time) Monitoring and Tracking System

## Project Overview

The Pathology TAT Monitoring System automatically aligns timestamps of each stage in specimen circulation with HIS (Hospital Information System) orders and billing data, calculates TAT for each stage in real-time, triggers alerts when a configurable threshold is exceeded, and outputs a department-level TAT dashboard with rectification recommendations showing "where the specimen is stuck."

## Core Features

- **Time-Series Alignment Engine**: Connects timestamps from each LIS stage by specimen ID to construct a complete circulation chain
- **TAT Calculation Engine**: Calculates duration for each stage, compares with thresholds to determine status (normal/warning/timeout)
- **SPC Engine**: Uses EWMA control charts to detect systemic drift
- **Alert Generator**: Generates alerts based on fixed thresholds and SPC status
- **Rectification Recommendation Generator**: Produces department-level rectification recommendation lists using rule-based logic

## Tech Stack

- **Python 3.10+**: Core engine (time-series alignment, TAT calculation, SPC, alerting)
- **TypeScript/Node.js**: Web visualization dashboard and CLI tools
- **FastAPI**: Python API service
- **Express + WebSocket**: Real-time web push

## Directory Structure

```
pathology-tat-monitor/
├── src/                    # Python core engine
│   ├── data/              # Data adapter layer
│   ├── engine/           # Time alignment, TAT, SPC engine
│   ├── advisor/          # Rectification recommendation generator
│   ├── cli/              # CLI tools
│   └── utils/            # Utility functions
├── web/                   # TypeScript/Node.js Web
│   └── src/
├── config/                # Configuration files
├── data/                  # Mock data
└── tests/                 # Test cases
```

## Quick Start

### 1. Generate Mock Data

```bash
cd pathology-tat-monitor
python -m src.data.specimen_generator
```

### 2. Use CLI to View Reports

```bash
python -m src.cli report --hospital 晨星医院
python -m src.cli alert --level critical
python -m src.cli query --specimen-id SP-20260515-001
```

### 3. Start Web Service

```bash
cd web
npm install
npm run build
npm start
# Visit http://localhost:3000/dashboard.html
```

## Environment Requirements

- Python >= 3.10
- Node.js >= 18
- npm

## Installation

```bash
pip install -r requirements.txt
cd web && npm install
```

## FAQ

### Port Already in Use

If port 3000 is occupied, you can modify it via environment variable:

```bash
# Windows
set PORT=3001 && npm start

# Linux/macOS
PORT=3001 npm start
```

### Data File Not Found

Make sure you have run the mock data generator:

```bash
python -m src.data.specimen_generator
```

### Python Module Import Errors

Ensure you are running from the project root (pathology-tat-monitor/):

```bash
cd pathology-tat-monitor
python -m src.cli report --hospital 晨星医院
```

### npm install Fails

Check Node.js version:

```bash
node --version  # Requires >= 18
npm --version
```

If you encounter network issues, you can use a Chinese mirror:

```bash
npm install --registry=https://registry.npmmirror.com
```

### WebSocket Connection Failed

Check firewall settings and ensure port 3000 is not blocked.

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
