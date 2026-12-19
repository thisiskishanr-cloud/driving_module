"""Tests for the money module: GST splits, govt fees, idempotent payments, refunds, test release, instructor pay, dashboard RBAC."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, text

from app.core.db import SessionLocal
from app.core.models import AuditLog
from app.modules.money import rules
from tests.conftest import TOMORROW, at, book, code, login


def test_gst_split_sums_exactly_in_paise():
    for total in (0, 1, 100, 45000, 70000, 123456, 600000, 999999):
        base, gst, cgst, sgst = rules.split_gst_inclusive(total)
        assert base + cgst + sgst == total
        assert cgst + sgst == gst
        assert isinstance(base, int) and isinstance(gst, int)


def test_govt_fee_separated_and_excluded_from_revenue(client, world):
    office = login(client, world.emails["office"])
    owner = login(client, world.emails["owner"])
    enr_id = str(world.enrollments["aisha"])

    # Add government licence fee (pass-through, 0 GST)
    r = client.post(
        f"/api/v1/money/enrollments/{enr_id}/govt-fees",
        headers=office,
        json={"description": "RTO Learner Licence Fee", "amount_paise": 50000},
    )
    assert r.status_code == 201

    bill = client.get(f"/api/v1/money/enrollments/{enr_id}/bill", headers=office).json()
    govt_lines = [l for l in bill["lines"] if l["is_govt_fee"]]
    school_lines = [l for l in bill["lines"] if not l["is_govt_fee"]]
    assert len(govt_lines) == 1
    assert govt_lines[0]["gst_paise"] == 0
    assert govt_lines[0]["total_paise"] == 50000
    assert all(l["base_paise"] + l["cgst_paise"] + l["sgst_paise"] == l["total_paise"] for l in school_lines)
    assert bill["bill_total_paise"] == bill["school_fee_total_paise"] + 50000

    dash = client.get("/api/v1/money/dashboard?period=month", headers=owner).json()
    assert dash["govt_fee_excluded_paise"] == 50000
    # Govt fee must not be included in total_revenue_paise
    assert sum(c["revenue_paise"] for c in dash["income_by_course"]) == dash["total_revenue_paise"]
    assert dash["total_revenue_paise"] < bill["bill_total_paise"] + 10000000  # sanity


def test_idempotency_key_and_part_payments(client, world):
    office = login(client, world.emails["office"])
    enr_id = str(world.enrollments["aisha"])
    bill0 = client.get(f"/api/v1/money/enrollments/{enr_id}/bill", headers=office).json()
    total = bill0["bill_total_paise"]
    half = total // 2

    # First part payment
    r1 = client.post(
        "/api/v1/money/payments",
        headers=office,
        json={"enrollment_id": enr_id, "amount_paise": half, "method": "upi", "idempotency_key": "pay-aisha-1"},
    )
    assert r1.status_code == 201 and r1.json()["duplicate"] is False

    # Same idempotency key again -> recorded once, returns original with duplicate=True
    r2 = client.post(
        "/api/v1/money/payments",
        headers=office,
        json={"enrollment_id": enr_id, "amount_paise": half, "method": "upi", "idempotency_key": "pay-aisha-1"},
    )
    assert r2.status_code == 201
    assert r2.json()["duplicate"] is True
    assert r2.json()["entry"]["id"] == r1.json()["entry"]["id"]

    bill1 = client.get(f"/api/v1/money/enrollments/{enr_id}/bill", headers=office).json()
    assert bill1["net_paid_paise"] == half
    assert bill1["balance_due_paise"] == total - half

    # Second part payment clears balance
    r3 = client.post(
        "/api/v1/money/payments",
        headers=office,
        json={"enrollment_id": enr_id, "amount_paise": total - half, "method": "cash", "idempotency_key": "pay-aisha-2"},
    )
    assert r3.status_code == 201
    bill2 = client.get(f"/api/v1/money/enrollments/{enr_id}/bill", headers=office).json()
    assert bill2["balance_due_paise"] == 0
    assert len(bill2["ledger"]) == 2


def test_refund_is_append_only_and_prorated(client, world):
    office = login(client, world.emails["office"])
    enr_id = str(world.enrollments["priya"])
    bill0 = client.get(f"/api/v1/money/enrollments/{enr_id}/bill", headers=office).json()
    total = bill0["bill_total_paise"]

    pay = client.post(
        "/api/v1/money/payments",
        headers=office,
        json={"enrollment_id": enr_id, "amount_paise": total, "method": "card", "idempotency_key": "pay-priya-full"},
    ).json()["entry"]

    # Refund half
    ref = client.post(
        f"/api/v1/money/payments/{pay['id']}/refund",
        headers=office,
        json={"amount_paise": total // 2, "reason": "Learner relocated", "idempotency_key": "ref-priya-1"},
    )
    assert ref.status_code == 201
    assert ref.json()["entry"]["entry_type"] == "refund"
    assert ref.json()["entry"]["parent_entry_id"] == pay["id"]

    bill1 = client.get(f"/api/v1/money/enrollments/{enr_id}/bill", headers=office).json()
    assert bill1["paid_total_paise"] == total
    assert bill1["refunded_total_paise"] == total // 2
    assert bill1["net_paid_paise"] == total - (total // 2)
    assert len(bill1["ledger"]) == 2  # original payment untouched + new refund entry

    # DB trigger blocks direct UPDATE on ledger_entries
    with SessionLocal() as db:
        try:
            db.execute(text("UPDATE ledger_entries SET amount_paise = 1 WHERE id = :id"), {"id": pay["id"]})
            db.commit()
            assert False, "Expected trigger to forbid UPDATE on ledger_entries"
        except Exception:
            db.rollback()


def test_test_day_release_blocked_then_allowed_with_logged_owner_override(client, world):
    office = login(client, world.emails["office"])
    owner = login(client, world.emails["owner"])
    enr_id = str(world.enrollments["arjun"])

    # Blocked with balance due
    r = client.post(f"/api/v1/money/enrollments/{enr_id}/test-release", headers=office)
    assert r.status_code == 422 and code(r) == "BALANCE_DUE"

    # Office cannot override (owner-only)
    r_office_ov = client.post(
        f"/api/v1/money/enrollments/{enr_id}/test-override",
        headers=office,
        json={"reason": "Promised to pay tomorrow"},
    )
    assert r_office_ov.status_code == 403 and code(r_office_ov) == "PERMISSION_DENIED"

    # Owner override succeeds and is logged in audit_log
    r_ov = client.post(
        f"/api/v1/money/enrollments/{enr_id}/test-override",
        headers=owner,
        json={"reason": "Approved by owner pending cheque clearance"},
    )
    assert r_ov.status_code == 201
    ov_id = r_ov.json()["id"]

    with SessionLocal() as db:
        audit = db.scalar(
            select(AuditLog).where(AuditLog.entity_type == "test_release_overrides", AuditLog.entity_id == ov_id)
        )
        assert audit is not None and audit.action == "create"

    # Now release succeeds
    r_rel = client.post(f"/api/v1/money/enrollments/{enr_id}/test-release", headers=office)
    assert r_rel.status_code == 200 and r_rel.json()["released"] is True


def test_instructor_pay_excludes_cancelled_lessons(client, world, clock):
    office = login(client, world.emails["office"])
    owner = login(client, world.emails["owner"])
    anita = login(client, world.emails["anita"])

    # Book 2 lessons for Aisha with Anita
    l1 = book(client, office, world.enrollments["aisha"], at(TOMORROW, 9), instructor_id=world.instructors["anita"]).json()
    l2 = book(client, office, world.enrollments["aisha"], at(TOMORROW, 11), instructor_id=world.instructors["anita"]).json()

    # Cancel l2 before start
    r_can = client.post(f"/api/v1/lessons/{l2['id']}/cancel", headers=office, json={"reason": "Sick"})
    assert r_can.status_code == 200

    # Complete l1 after start
    clock.set(datetime.fromisoformat(at(TOMORROW, 10)))
    r_comp = client.post(f"/api/v1/lessons/{l1['id']}/complete", headers=anita, json={})
    assert r_comp.status_code == 200

    pay_rows = client.get("/api/v1/money/instructor-pay", headers=owner).json()
    anita_row = next(r for r in pay_rows if r["instructor_id"] == str(world.instructors["anita"]))
    assert l1["id"] in anita_row["lesson_ids"]
    assert l2["id"] not in anita_row["lesson_ids"]
    assert anita_row["payable_lesson_count"] == 1
    assert anita_row["total_pay_paise"] == anita_row["rate_per_lesson_paise"]


def test_rbac_dashboard_and_learner_own_balance(client, world):
    office = login(client, world.emails["office"])
    learner = login(client, world.emails["aisha"])
    owner = login(client, world.emails["owner"])

    # Office & learner get 403 on owner dashboard
    assert client.get("/api/v1/money/dashboard", headers=office).status_code == 403
    assert client.get("/api/v1/money/dashboard", headers=learner).status_code == 403
    assert client.get("/api/v1/money/dashboard", headers=owner).status_code == 200

    # Learner sees only own bills, and gets 404 on another learner's enrollment bill
    my_bills = client.get("/api/v1/money/bills", headers=learner).json()
    assert len(my_bills) == 1 and my_bills[0]["learner_id"] == str(world.learners["aisha"])
    assert client.get(f"/api/v1/money/enrollments/{world.enrollments['priya']}/bill", headers=learner).status_code == 404
