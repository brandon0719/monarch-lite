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
        for cents in (-100000, -20000):
            make_txn(db, account, cents, first, category_id=category(db, "Rent").id)
        for cents in (-4000, -1000 - i):
            make_txn(db, account, cents, first, category_id=groceries)
        make_txn(db, account, 1500, first + DAY, category_id=category(db, "Shopping").id)
        make_txn(db, account, -800, end - DAY)
        make_txn(db, account, 900, first)
        make_txn(db, hidden, -7000, first, category_id=groceries)
        make_txn(db, account, -3000, first, category_id=category(db, "Transfer").id)
        make_txn(db, account, 200000 + i, first, category_id=category(db, "Paycheck").id)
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
        assert report["income_cents"] == cashflow[i]["income_cents"] == 200000 + i
        assert report["budget_cents"] is None
        categories = report["categories"]
        assert [(c["name"], c["spent_cents"]) for c in categories] == [
            ("Rent", 120000), ("Groceries", 5000 + i), ("Uncategorized", 800), ("Shopping", -1500),
        ]
        assert [c["bucket"] for c in categories] == ["needs", "needs", None, "wants"]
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


def test_empty_months_cover_every_day_through_today(client: TestClient) -> None:
    today = dt.date.today()
    reports = client.get("/api/report").json()["months"]
    for month, report in zip(last_months(today, 3), reports, strict=True):
        first, end = month_range(month)
        last = min(today, end - DAY)
        assert report["running"] == [
            {"date": first.replace(day=d).isoformat(), "total_cents": 0} for d in range(1, last.day + 1)
        ]


def test_report_matches_category_budgets_in_effect_each_month(client: TestClient, db: Session) -> None:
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
    first, _ = month_range(oldest)
    make_txn(db, make_account(db), -3500, first, category_id=groceries)

    reports = client.get("/api/report").json()["months"]
    assert [r["budget_cents"] for r in reports] == [6000, 10000, 0]
    for report in reports:
        rows = client.get("/api/category-budgets", params={"month": report["month"]}).json()["rows"]
        assert {
            c["category_id"]: (c["bucket"], c["budget_cents"], c["spent_cents"], c["over_cents"])
            for c in report["categories"]
        } == {
            r["category_id"]: (r["bucket"], r["budget_cents"], r["spent_cents"], -r["remaining_cents"]) for r in rows
        }
    assert [c["name"] for c in reports[1]["categories"]] == ["Groceries", "Travel"]
    assert reports[0]["categories"][0]["charges"] == []
    row = reports[2]["categories"][0]
    assert row["over_cents"] == 3500


def test_report_lists_charge_details_by_descending_date_then_id(client: TestClient, db: Session) -> None:
    account = make_account(db)
    groceries = category(db, "Groceries").id
    first, _ = month_range(last_months(dt.date.today(), 3)[2])
    refund = make_txn(db, account, 500, first + DAY, category_id=groceries, merchant="Market")
    other = make_txn(db, account, -1000, first + DAY, category_id=groceries)
    purchase = make_txn(db, account, -3000, first, category_id=groceries)

    row = client.get("/api/report").json()["months"][2]["categories"][0]
    assert row["spent_cents"] == 3500
    assert [t["id"] for t in row["charges"]] == [other.id, refund.id, purchase.id]
    assert row["charges"][1] == {
        "id": refund.id, "date": (first + DAY).isoformat(), "merchant": "Market", "account_name": "Checking", "cents": -500,
    }


def test_report_orders_categories_by_name_when_spending_is_equal(client: TestClient, db: Session) -> None:
    today = dt.date.today()
    account = make_account(db)
    for name in ("Utilities", "Groceries"):
        cid = category(db, name).id
        budget = {"month": today.strftime("%Y-%m"), "amount_cents": 4000}
        assert client.put(f"/api/category-budgets/{cid}", json=budget).status_code == 200
        make_txn(db, account, -1000, today, category_id=cid)

    categories = client.get("/api/report").json()["months"][0]["categories"]
    assert [c["name"] for c in categories] == ["Groceries", "Utilities"]


def test_report_counts_only_the_user_categorized_leg_of_a_linked_transfer(client: TestClient, db: Session) -> None:
    today = dt.date.today()
    groceries = category(db, "Groceries").id
    outgoing = make_txn(db, make_account(db), -2500, today, category_id=groceries, category_source="user")
    incoming = make_txn(
        db, make_account(db, name="Savings", type="savings"), 2500, today,
        category_id=category(db, "Transfer").id, category_source="rule",
    )
    outgoing.transfer_pair_id, incoming.transfer_pair_id = incoming.id, outgoing.id
    db.commit()

    report = client.get("/api/report").json()["months"][0]
    cashflow = client.get("/api/cashflow?months=1").json()["months"][0]
    assert [(c["category_id"], c["spent_cents"]) for c in report["categories"]] == [(groceries, 2500)]
    assert [t["id"] for t in report["categories"][0]["charges"]] == [outgoing.id]
    assert report["running"][-1] == {"date": today.isoformat(), "total_cents": 2500}
    assert report["spent_cents"] == 2500 == cashflow["spent_cents"]


def test_report_savings_match_the_budget_page_and_exclude_401k(client: TestClient, db: Session) -> None:
    months = last_months(dt.date.today(), 3)
    checking = make_account(db)
    k401 = make_account(db, name="AMAZON 401(K) PLAN (2866)", type="investment")
    contribution = category(db, "Investment Contribution").id
    for i, month in enumerate(months):
        first, _ = month_range(month)
        make_txn(db, checking, -50000 - i, first, category_id=contribution)
        make_txn(db, k401, 86000, first, merchant="Contribution", category_id=contribution)

    reports = client.get("/api/report").json()["months"]
    budget = client.get("/api/budget", params={"months": 3}).json()["months"]
    assert [r["savings_cents"] for r in reports] == [50000, 50001, 50002] == [b["savings_cents"] for b in budget]
    assert [r["k401_cents"] for r in reports] == [86000] * 3


def test_report_401k_counts_only_contributions_into_visible_401k_accounts(client: TestClient, db: Session) -> None:
    today = dt.date.today()
    k401 = make_account(db, name="AMAZON 401(K) PLAN (2866)", type="investment")
    make_txn(db, k401, 60000, today, merchant="Contribution")
    make_txn(db, k401, -1000, today, merchant="Contribution")  # a corrected deposit nets out
    make_txn(db, k401, 21698, today, merchant="Exchangein", category_id=category(db, "Transfer").id)
    for name, hidden in (("Self-Directed (4019)", False), ("Old 401k", True)):
        other = make_account(db, name=name, type="investment", is_hidden=hidden)
        make_txn(db, other, 7000, today, merchant="Contribution")

    assert client.get("/api/report").json()["months"][0]["k401_cents"] == 59000
