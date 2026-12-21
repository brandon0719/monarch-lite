"""Monthly expense report (FR-DASH-03)."""
import datetime as dt
from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Category
from ..services.budget import income_total, k401_contributions, last_months, savings_moved
from ..services.category_budgets import in_effect
from ..services.overview import SPENDING_BUCKETS, SpendingTxn, month_range, spending_rows

router = APIRouter(prefix="/api/report", tags=["report"])
RENT_CATEGORY = "Rent"


class Charge(BaseModel):
    id: int
    date: dt.date
    merchant: str
    account_name: str
    cents: int


class ReportCategory(BaseModel):
    category_id: int | None
    name: str
    bucket: str | None
    spent_cents: int = 0
    budget_cents: int | None = None
    over_cents: int | None = None
    charges: list[Charge] = Field(default_factory=list)


class RunningPoint(BaseModel):
    date: dt.date
    total_cents: int


class ReportMonth(BaseModel):
    month: str
    is_current: bool
    income_cents: int
    spent_cents: int
    budget_cents: int | None
    rent_cents: int
    savings_cents: int
    k401_cents: int
    categories: list[ReportCategory]
    running: list[RunningPoint]


class ReportOut(BaseModel):
    months: list[ReportMonth]


def _month(
    db: Session, month: str, today: dt.date, rows: list[SpendingTxn], budgetable: dict[int, Category],
) -> ReportMonth:
    start, end = month_range(month)
    current = start <= today < end
    last = today if current else end - dt.timedelta(days=1)
    budgets = {cid: cents for cid, cents in in_effect(db, month).items() if cid in budgetable}
    categories: dict[int | None, ReportCategory] = {
        cid: ReportCategory(category_id=cid, name=budgetable[cid].name, bucket=budgetable[cid].bucket, budget_cents=cents)
        for cid, cents in budgets.items()
    }
    daily: dict[dt.date, int] = defaultdict(int)
    rent = 0
    for row in rows:
        if row.category_id not in categories:
            categories[row.category_id] = ReportCategory(category_id=row.category_id, name=row.name, bucket=row.bucket)
        category = categories[row.category_id]
        category.charges.append(Charge(
            id=row.id, date=row.date, merchant=row.merchant, account_name=row.account_name, cents=row.cents,
        ))
        category.spent_cents += row.cents
        last = max(last, row.date)
        # shortcut: rent is found by category name, add a category flag if it gets renamed or split
        if row.name == RENT_CATEGORY:
            rent += row.cents
        else:
            daily[row.date] += row.cents

    for category in categories.values():
        if category.budget_cents is not None:
            category.over_cents = category.spent_cents - category.budget_cents

    running = []
    total = 0
    for day in range(1, last.day + 1):
        date = start.replace(day=day)
        total += daily[date]
        running.append(RunningPoint(date=date, total_cents=total))

    return ReportMonth(
        month=month, is_current=current, income_cents=income_total(db, start, end),
        spent_cents=total + rent, rent_cents=rent, budget_cents=sum(budgets.values()) if budgets else None,
        savings_cents=savings_moved(db, start, end), k401_cents=k401_contributions(db, start, end),
        categories=sorted(categories.values(), key=lambda c: (-c.spent_cents, c.name)), running=running,
    )


@router.get("", response_model=ReportOut)
def get_report(db: Session = Depends(get_db)) -> ReportOut:
    today = dt.date.today()
    months = last_months(today, 3)
    start, _ = month_range(months[-1])
    _, end = month_range(months[0])
    rows: dict[str, list[SpendingTxn]] = defaultdict(list)
    for row in spending_rows(db, start, end):
        rows[row.date.strftime("%Y-%m")].append(row)
    budgetable = {c.id: c for c in db.scalars(select(Category).where(Category.bucket.in_(SPENDING_BUCKETS)))}
    return ReportOut(months=[_month(db, month, today, rows[month], budgetable) for month in months])
