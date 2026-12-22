# DairyDesk

DairyDesk is a responsive dairy and milk collection management application built with FastAPI, SQLAlchemy and Jinja2. This repository's web app has been converted from the STROMX video-sharing interface to dairy operations.

## Features
- Cattle register with tag, breed, status and health notes
- Daily milk collection by date and shift
- FAT and SNF capture, litre/rate calculation and collection history
- Supplier/customer/worker contacts
- Credit/debit payment ledger
- Expense tracking
- CSV milk report export
- Responsive dashboard with nine OPTIC-inspired micro-interactions

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open http://127.0.0.1:8000.

## Deploy on Render
The included `render.yaml` and `Procfile` start the FastAPI app. Set a durable PostgreSQL `DATABASE_URL` before production use. The current Render free configuration uses `/tmp` for local data, which is ephemeral; do not rely on it for permanent business records.

## Data and security
This first release does not yet include user accounts or role-based access. Do not expose sensitive customer/financial data publicly. Add authentication, authorization, backups and a durable database before using it for real business operations.
