"""DairyDesk — dairy farm and milk collection management."""
import csv
import io
import os
import re
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Session

from .db import BASE_DIR, Base, engine, get_db, utcnow

APP_VERSION = "2.0.0"
SECRET_KEY = os.environ.get("STROMX_SECRET") or secrets.token_urlsafe(48)

class Animal(Base):
    __tablename__ = "dairy_animals"
    id = Column(Integer, primary_key=True)
    tag = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(80), default="")
    breed = Column(String(80), default="")
    status = Column(String(30), default="Active")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow)

class MilkEntry(Base):
    __tablename__ = "dairy_milk_entries"
    id = Column(Integer, primary_key=True)
    animal_id = Column(Integer, ForeignKey("dairy_animals.id"), nullable=True)
    party_name = Column(String(100), default="")
    entry_date = Column(Date, default=date.today, index=True)
    shift = Column(String(20), default="Morning")
    litres = Column(Float, nullable=False)
    fat = Column(Float, default=0)
    snf = Column(Float, default=0)
    rate = Column(Float, default=0)
    amount = Column(Float, default=0)
    created_at = Column(DateTime, default=utcnow)

class Party(Base):
    __tablename__ = "dairy_parties"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    phone = Column(String(30), default="")
    kind = Column(String(30), default="Supplier")
    created_at = Column(DateTime, default=utcnow)

class Ledger(Base):
    __tablename__ = "dairy_ledger"
    id = Column(Integer, primary_key=True)
    party_name = Column(String(100), nullable=False)
    entry_date = Column(Date, default=date.today, index=True)
    kind = Column(String(20), default="Credit")
    amount = Column(Float, nullable=False)
    note = Column(String(240), default="")
    created_at = Column(DateTime, default=utcnow)

class Expense(Base):
    __tablename__ = "dairy_expenses"
    id = Column(Integer, primary_key=True)
    entry_date = Column(Date, default=date.today, index=True)
    category = Column(String(80), default="Other")
    amount = Column(Float, nullable=False)
    note = Column(String(240), default="")
    created_at = Column(DateTime, default=utcnow)


# Create tables only after every ORM model has been registered.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="DairyDesk", version=APP_VERSION, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

def fmt_count(n):
    n = int(n or 0)
    if n >= 1_000_000: return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1_000: return f"{n / 1_000:.1f}".rstrip("0").rstrip(".") + "K"
    return str(n)

def parse_range(header, size):
    if not header: return None
    if not header.startswith("bytes=") or "," in header: return False
    try:
        a, b = header[6:].split("-", 1)
        if not a:
            length = int(b)
            if length <= 0: return False
            start, end = max(size-length, 0), size-1
        else:
            start, end = int(a), int(b) if b else size-1
        end = min(end, size-1)
        return (start, end) if 0 <= start <= end and start < size else False
    except (ValueError, TypeError):
        return False

def valid_file_signature(header: bytes, ext: str, image=False) -> bool:
    if image:
        return ((ext in {".jpg", ".jpeg"} and header.startswith(b"\xff\xd8\xff")) or
                (ext == ".png" and header.startswith(b"\x89PNG\r\n\x1a\n")) or
                (ext == ".webp" and header[:4] == b"RIFF" and header[8:12] == b"WEBP"))
    if ext in {".mp4", ".m4v", ".mov"}: return len(header) >= 8 and header[4:8] == b"ftyp"
    if ext == ".webm": return header.startswith(b"\x1a\x45\xdf\xa3")
    if ext in {".ogg", ".ogv"}: return header.startswith(b"OggS")
    return False

def money(value):
    try:
        n = float(value)
        if n < 0 or n > 100000000: raise ValueError()
        return round(n, 2)
    except (ValueError, TypeError):
        raise HTTPException(400, "Enter a valid positive amount.")

def safe_date(value):
    try: return date.fromisoformat(value)
    except (ValueError, TypeError): return date.today()

def dashboard_data(db, report_period="weekly", report_days=7, report_from="", report_to=""):
    today = date.today()
    milk_today = db.query(func.coalesce(func.sum(MilkEntry.litres), 0)).filter(MilkEntry.entry_date == today).scalar()
    revenue_today = db.query(func.coalesce(func.sum(MilkEntry.amount), 0)).filter(MilkEntry.entry_date == today).scalar()
    expenses_today = db.query(func.coalesce(func.sum(Expense.amount), 0)).filter(Expense.entry_date == today).scalar()
    animals = db.query(Animal).order_by(Animal.id.desc()).limit(8).all()
    milk = db.query(MilkEntry).order_by(MilkEntry.entry_date.desc(), MilkEntry.id.desc()).limit(12).all()
    parties = db.query(Party).order_by(Party.name).all()
    ledger = db.query(Ledger).order_by(Ledger.entry_date.desc(), Ledger.id.desc()).limit(10).all()
    expenses = db.query(Expense).order_by(Expense.entry_date.desc(), Expense.id.desc()).limit(8).all()
    month_start = today.replace(day=1)
    month_end = date(today.year + (today.month == 12), 1 if today.month == 12 else today.month + 1, 1)
    month_litres = db.query(func.coalesce(func.sum(MilkEntry.litres), 0)).filter(
        MilkEntry.entry_date >= month_start, MilkEntry.entry_date < month_end).scalar()

    try:
        report_days = max(1, min(int(report_days), 3650))
    except (TypeError, ValueError):
        report_days = 7
    report_period = report_period if report_period in {"weekly", "ten_day", "monthly", "total", "days", "custom"} else "weekly"
    if report_period == "weekly":
        report_start = today - timedelta(days=6)
    elif report_period == "ten_day":
        report_start = today - timedelta(days=9)
    elif report_period == "monthly":
        report_start = month_start
    elif report_period == "total":
        dates = [db.query(func.min(model.entry_date)).scalar() for model in (MilkEntry, Expense, Ledger)]
        report_start = min((d for d in dates if d is not None), default=today)
    elif report_period == "custom":
        try: report_start = date.fromisoformat(report_from)
        except (ValueError, TypeError): report_start = today - timedelta(days=6)
        try: report_end = date.fromisoformat(report_to)
        except (ValueError, TypeError): report_end = today
        if report_end < report_start:
            report_start, report_end = report_end, report_start
    else:
        report_start = today - timedelta(days=report_days - 1)
        report_end = today
    if report_period != "custom":
        report_end = today
    end_exclusive = report_end + timedelta(days=1)

    milk_value = db.query(func.coalesce(func.sum(MilkEntry.amount), 0)).filter(MilkEntry.entry_date >= report_start, MilkEntry.entry_date < end_exclusive).scalar()
    report_litres = db.query(func.coalesce(func.sum(MilkEntry.litres), 0)).filter(MilkEntry.entry_date >= report_start, MilkEntry.entry_date < end_exclusive).scalar()
    report_expenses = db.query(func.coalesce(func.sum(Expense.amount), 0)).filter(Expense.entry_date >= report_start, Expense.entry_date < end_exclusive).scalar()
    report_credit = db.query(func.coalesce(func.sum(Ledger.amount), 0)).filter(Ledger.entry_date >= report_start, Ledger.entry_date < end_exclusive, func.lower(Ledger.kind) == "credit").scalar()
    report_debit = db.query(func.coalesce(func.sum(Ledger.amount), 0)).filter(Ledger.entry_date >= report_start, Ledger.entry_date < end_exclusive, func.lower(Ledger.kind) == "debit").scalar()
    return dict(today=date.today(), milk_today=round(float(milk_today or 0),2), revenue_today=round(float(revenue_today or 0),2),
        expenses_today=round(float(expenses_today or 0),2), animals=animals, milk_entries=milk,
        parties=parties, ledger=ledger, expenses=expenses,
        animal_count=db.query(Animal).count(), party_count=db.query(Party).count(),
        month_litres=round(float(month_litres or 0),2),
        report_period=report_period, report_days=report_days, report_from=report_start.isoformat(), report_to=report_end.isoformat(),
        report_start=report_start, report_end=report_end,
        report_revenue=round(float(milk_value or 0),2), report_litres=round(float(report_litres or 0),2),
        report_expenses=round(float(report_expenses or 0),2), report_credit=round(float(report_credit or 0),2),
        report_debit=round(float(report_debit or 0),2),
        report_net=round(float(milk_value or 0)-float(report_expenses or 0),2))


@app.get("/", response_class=HTMLResponse)
def home(request: Request, period: str = "weekly", days: int = 7, start_date: str = "", end_date: str = "", db: Session = Depends(get_db)):
    data = dashboard_data(db, period, days, start_date, end_date)
    return templates.TemplateResponse(request, "dairy.html", data)

@app.post("/animals")
def add_animal(tag: str = Form(...), name: str = Form(""), breed: str = Form(""), status: str = Form("Active"), notes: str = Form(""), db: Session = Depends(get_db)):
    tag = tag.strip().upper()
    if not tag or len(tag) > 40: raise HTTPException(400, "Enter a valid animal tag.")
    if db.query(Animal).filter(Animal.tag == tag).first(): raise HTTPException(409, "This tag already exists.")
    db.add(Animal(tag=tag, name=name.strip()[:80], breed=breed.strip()[:80], status=status, notes=notes.strip()[:500]))
    db.commit()
    return RedirectResponse("/#animals", status_code=303)

@app.post("/milk")
def add_milk(party_name: str = Form(""), entry_date: str = Form(""), shift: str = Form("Morning"), litres: str = Form(...), fat: str = Form("0"), snf: str = Form("0"), rate: str = Form("0"), db: Session = Depends(get_db)):
    l, f, s, r = money(litres), money(fat), money(snf), money(rate)
    if l <= 0 or f > 20 or s > 20: raise HTTPException(400, "Check litres, FAT and SNF values.")
    r = round(f * 9, 2)  # DairyDesk FAT-only chart: ₹9 per FAT point; SNF is recorded but not priced.
    db.add(MilkEntry(party_name=party_name.strip()[:100], entry_date=safe_date(entry_date), shift=shift, litres=l, fat=f, snf=s, rate=r, amount=round(l*r,2)))
    db.commit()
    return RedirectResponse("/#milk", status_code=303)

@app.post("/parties")
def add_party(name: str = Form(...), phone: str = Form(""), kind: str = Form("Supplier"), db: Session = Depends(get_db)):
    name = name.strip()[:100]
    if not name: raise HTTPException(400, "Party name is required.")
    if db.query(Party).filter(func.lower(Party.name) == name.lower()).first(): raise HTTPException(409, "Party already exists.")
    db.add(Party(name=name, phone=phone.strip()[:30], kind=kind))
    db.commit()
    return RedirectResponse("/#parties", status_code=303)

@app.post("/ledger")
def add_ledger(party_name: str = Form(...), kind: str = Form(...), amount: str = Form(...), note: str = Form(""), entry_date: str = Form(""), db: Session = Depends(get_db)):
    db.add(Ledger(party_name=party_name.strip()[:100], kind=kind, amount=money(amount), note=note.strip()[:240], entry_date=safe_date(entry_date)))
    db.commit()
    return RedirectResponse("/#ledger", status_code=303)

@app.post("/expenses")
def add_expense(category: str = Form("Other"), amount: str = Form(...), note: str = Form(""), entry_date: str = Form(""), db: Session = Depends(get_db)):
    db.add(Expense(category=category.strip()[:80], amount=money(amount), note=note.strip()[:240], entry_date=safe_date(entry_date)))
    db.commit()
    return RedirectResponse("/#expenses", status_code=303)

@app.get("/export.csv")
def export_csv(db: Session = Depends(get_db)):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date","Shift","Party","Litres","FAT","SNF","Rate","Amount"])
    for row in db.query(MilkEntry).order_by(MilkEntry.entry_date.desc()).all():
        writer.writerow([row.entry_date,row.shift,row.party_name,row.litres,row.fat,row.snf,row.rate,row.amount])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="dairy-milk-report.csv"'})

@app.get("/reports.csv")
def reports_csv(period: str = "weekly", days: int = 7, start_date: str = "", end_date: str = "", db: Session = Depends(get_db)):
    today = date.today()
    try: days = max(1, min(int(days), 3650))
    except (TypeError, ValueError): days = 7
    if period == "weekly": start, end = today - timedelta(days=6), today
    elif period == "ten_day": start, end = today - timedelta(days=9), today
    elif period == "monthly": start, end = today.replace(day=1), today
    elif period == "total":
        dates = [db.query(func.min(model.entry_date)).scalar() for model in (MilkEntry, Expense, Ledger)]
        start, end = min((d for d in dates if d is not None), default=today), today
    elif period == "custom":
        try: start = date.fromisoformat(start_date)
        except (ValueError, TypeError): start = today - timedelta(days=6)
        try: end = date.fromisoformat(end_date)
        except (ValueError, TypeError): end = today
        if end < start: start, end = end, start
    else: start, end = today - timedelta(days=days-1), today
    end_exclusive = end + timedelta(days=1)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Record type", "Description", "Litres", "FAT", "SNF", "Rate", "Amount (INR)"])
    for row in db.query(MilkEntry).filter(MilkEntry.entry_date >= start, MilkEntry.entry_date < end_exclusive).order_by(MilkEntry.entry_date, MilkEntry.id).all():
        writer.writerow([row.entry_date, "Milk", f"{row.party_name or 'Farm'} · {row.shift}", row.litres, row.fat, row.snf, row.rate, row.amount])
    for row in db.query(Expense).filter(Expense.entry_date >= start, Expense.entry_date < end_exclusive).order_by(Expense.entry_date, Expense.id).all():
        writer.writerow([row.entry_date, "Expense", f"{row.category} · {row.note}", "", "", "", "", row.amount])
    for row in db.query(Ledger).filter(Ledger.entry_date >= start, Ledger.entry_date < end_exclusive).order_by(Ledger.entry_date, Ledger.id).all():
        writer.writerow([row.entry_date, f"Ledger {row.kind}", f"{row.party_name} · {row.note}", "", "", "", "", row.amount])
    output.seek(0)
    filename = f"dairy-report-{period}-{start.isoformat()}-to-{end.isoformat()}.csv"
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

@app.get("/healthz")
def healthz():
    return {"status":"ok","app":"DairyDesk","version":APP_VERSION}
