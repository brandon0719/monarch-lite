import datetime as dt

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.budget import last_months
from app.services.overview import month_range
from tests.conftest import category, make_account, make_txn

DAY = dt.timedelta(days=1)


def test_report_reconciles_each_month(client: TestClient, db: Session) -> None:
    months = last_months(dt.date.today(), 3)
    account = make_account(db)
    hidden = make_account(db, is_hidden=True)
    groceries = category(db, "Groceries").id
    for i, month in enumerate(months):
        first, end = month_range(month)
        make_txn(db, account, -120000, first, category_id=category(db, "Rent").id)
        make_txn(db, account, -5000 - i, first, category_id=groceries)
        make_txn(db, account, 1500, first + DAY, category_id=category(db, "Shopping").id)
        make_txn(db, account, -800, end - DAY)
        make_txn(db, account, 900, first)
        make_txn(db, hidden, -7000, first, category_id=groceries)
        make_txn(db, account, -3000, first, category_id=category(db, "Transfer").id)
        make_txn(db, account, 200000, first, category_id=category(db, "Paycheck").id)
    make_txn(db, account, -999, first - DAY)
    make_txn(db, account, -999, month_range(months[0])[1])

    response = client.get("/api/report")
    assert response.status_code == 200
    reports = response.json()["months"]
    assert [r["month"] for r in reports] == months
    assert [r["is_current"] for r in reports] == [True, False, False]
    cashflow = client.get("/api/cashflow?months=3").json()["months"]
    for i, report in enumerate(reports):
        first, end = month_range(report["month"])
        breakdown = client.get("/api/breakdown", params={"start": first, "end": end - DAY}).json()
        spent = report["spent_cents"]
        assert spent == 124300 + i == cashflow[i]["spent_cents"] == breakdown["total_cents"]
        assert report["income_cents"] == cashflow[i]["income_cents"] == 200000
        assert report["budget_cents"] is None
        categories = report["categories"]
        assert [(c["name"], c["spent_cents"]) for c in categories] == [
            ("Rent", 120000), ("Groceries", 5000 + i), ("Uncategorized", 800), ("Shopping", -1500),
        ]
        assert categories[2]["category_id"] is None and categories[2]["bucket"] is None
        assert sum(c["spent_cents"] for c in categories) == spent
        for c in categories:
            assert c["budget_cents"] is None and c["over_cents"] is None
            assert sum(t["cents"] for t in c["charges"]) == c["spent_cents"]
        assert report["rent_cents"] == 120000
        assert report["running"] == [
            {"date": (first + DAY * d).isoformat(), "total_cents": total + i}
            for d, total in enumerate([5000] + [3500] * ((end - first).days - 2) + [4300])
        ]
        assert report["running"][-1]["total_cents"] + report["rent_cents"] == spent


def test_empty_current_month_stops_today(client: TestClient) -> None:
    today = dt.date.today()
    current = client.get("/api/report").json()["months"][0]
    assert current["categories"] == []
    assert current["spent_cents"] == current["rent_cents"] == 0
    assert current["running"] == [
        {"date": today.replace(day=d).isoformat(), "total_cents": 0} for d in range(1, today.day + 1)
    ]


def test_report_budgets_and_charge_order(client: TestClient, db: Session) -> None:
    current, previous, oldest = last_months(dt.date.today(), 3)
    groceries = category(db, "Groceries").id
    travel = category(db, "Travel").id
    moved = category(db, "Shopping").id
    for cid, month, cents in [
        (groceries, oldest, 0), (groceries, previous, 4000), (groceries, current, None),
        (travel, previous, 6000), (moved, oldest, 2000),
    ]:
        assert client.put(f"/api/category-budgets/{cid}", json={"month": month, "amount_cents": cents}).status_code == 200
    assert client.patch(f"/api/categories/{moved}", json={"bucket": "income"}).status_code == 200
    account = make_account(db)
    first, _ = month_range(oldest)
    purchase = make_txn(db, account, -3000, first, category_id=groceries)
    refund = make_txn(db, account, 500, first + DAY, category_id=groceries, merchant="Market")
    other = make_txn(db, account, -1000, first + DAY, category_id=groceries)

    reports = client.get("/api/report").json()["months"]
    assert [r["budget_cents"] for r in reports] == [6000, 10000, 0]
    for report in reports:
        rows = client.get("/api/category-budgets", params={"month": report["month"]}).json()["rows"]
        assert {
            c["category_id"]: (c["budget_cents"], c["spent_cents"], c["over_cents"])
            for c in report["categories"]
        } == {r["category_id"]: (r["budget_cents"], r["spent_cents"], -r["remaining_cents"]) for r in rows}
    assert [c["name"] for c in reports[1]["categories"]] == ["Groceries", "Travel"]
    assert reports[0]["categories"][0]["charges"] == []
    row = reports[2]["categories"][0]
    assert row["over_cents"] == 3500
    assert [t["id"] for t in row["charges"]] == [refund.id, other.id, purchase.id]
    assert row["charges"][0] == {
        "id": refund.id, "date": (first + DAY).isoformat(), "merchant": "Market", "account_name": "Checking", "cents": -500,
    }
