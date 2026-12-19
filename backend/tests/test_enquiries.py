"""Enquiries module tests: dedupe/merge, pipeline transitions, trial booking, conversion, age, RBAC, audit, outbox."""
from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal, engine
from app.core.models import AuditLog, OutboxEvent
from app.modules.courses.models import Enrollment
from app.modules.learners.models import Learner
from tests.conftest import DAY0, TOMORROW, at, book, code, login


def _trail(entity_id):
    with SessionLocal() as s:
        return s.scalars(
            select(AuditLog).where(AuditLog.entity_id == entity_id).order_by(AuditLog.seq)
        ).all()


def _create_enquiry(client, headers, world, **overrides):
    payload = {
        "name": "Ananya Menon",
        "phone": "+91 98470 99999",
        "source": "whatsapp",
        "course_id": str(world.courses["car"]),
        "preferred_time": "Morning 07:00-09:00",
        "pickup_needed": False,
        "woman_instructor_preference": "none",
        "consent_to_message": True,
        "gender": "female",
        "date_of_birth": "2000-05-15",
        "notes": "Initial WhatsApp enquiry",
    }
    payload.update(overrides)
    return client.post("/api/v1/enquiries", headers=headers, json=payload)


def test_duplicate_open_enquiry_blocked_and_merged_with_audit(client, world):
    h = login(client, world.emails["office"])
    r1 = _create_enquiry(client, h, world)
    assert r1.status_code == 201
    eid = r1.json()["id"]

    # Second open enquiry with same phone (even with different spacing) is blocked with 409.
    r2 = _create_enquiry(
        client, h, world, phone="+919847099999", source="call", notes="Called to follow up"
    )
    assert r2.status_code == 409
    assert code(r2) == "DUPLICATE_OPEN_ENQUIRY"
    assert r2.json()["error"]["details"]["existing_enquiry_id"] == eid

    # Merge into existing open enquiry preserves both histories in notes + audit_log.
    rm = client.post(
        f"/api/v1/enquiries/{eid}/merge",
        headers=h,
        json={"source": "call", "preferred_time": "Evening 17:00", "notes": "Called to follow up"},
    )
    assert rm.status_code == 200
    body = rm.json()
    assert "Initial WhatsApp enquiry" in body["notes"]
    assert "Called to follow up" in body["notes"]
    assert body["preferred_time"] == "Evening 17:00"

    trail = _trail(eid)
    assert [a.action for a in trail] == ["create", "update"]
    assert "notes" in trail[1].changes
    assert "Initial WhatsApp enquiry" in trail[1].changes["notes"][0]
    assert "Called to follow up" in trail[1].changes["notes"][1]


def test_illegal_status_jumps_and_lost_reason_rejected(client, world):
    h = login(client, world.emails["office"])
    eid = _create_enquiry(client, h, world).json()["id"]

    # Cannot jump straight from new -> enrolled or new -> trial_booked.
    r_jump_enrolled = client.post(
        f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "enrolled"}
    )
    assert r_jump_enrolled.status_code == 422 and code(r_jump_enrolled) == "INVALID_STATE_TRANSITION"

    r_jump_trial = client.post(
        f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "trial_booked"}
    )
    assert r_jump_trial.status_code == 422 and code(r_jump_trial) == "INVALID_STATE_TRANSITION"

    # Cannot convert directly from new.
    r_conv_new = client.post(f"/api/v1/enquiries/{eid}/convert", headers=h, json={})
    assert r_conv_new.status_code == 422 and code(r_conv_new) == "INVALID_STATE_TRANSITION"

    # Lost requires a reason.
    r_lost_no_reason = client.post(
        f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "lost"}
    )
    assert r_lost_no_reason.status_code == 422 and code(r_lost_no_reason) == "LOST_REASON_REQUIRED"

    # Valid transition: new -> contacted -> lost (with reason).
    assert (
        client.post(f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "contacted"}).status_code
        == 200
    )
    r_lost = client.post(
        f"/api/v1/enquiries/{eid}/transition",
        headers=h,
        json={"status": "lost", "lost_reason": "Joined closer to home"},
    )
    assert r_lost.status_code == 200 and r_lost.json()["status"] == "lost"

    # Terminal state cannot transition back.
    r_reopen = client.post(
        f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "contacted"}
    )
    assert r_reopen.status_code == 422 and code(r_reopen) == "INVALID_STATE_TRANSITION"


def test_trial_booking_respects_instructor_conflict_and_preserves_countdown(client, world):
    h = login(client, world.emails["office"])

    # Book Anita tomorrow at 09:00 for an existing learner.
    clash = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=world.instructors["anita"])
    assert clash.status_code == 201

    eid = _create_enquiry(client, h, world).json()["id"]
    client.post(f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "contacted"})

    # Trial booking at the same time with Anita is rejected by the real scheduling engine.
    r_conflict = client.post(
        f"/api/v1/enquiries/{eid}/book-trial",
        headers=h,
        json={"starts_at": at(TOMORROW, 9), "instructor_id": str(world.instructors["anita"])},
    )
    assert r_conflict.status_code == 409 and code(r_conflict) == "SLOT_CONFLICT_INSTRUCTOR"

    # Booking at a free slot (11:00) succeeds and moves enquiry to trial_booked.
    r_ok = client.post(
        f"/api/v1/enquiries/{eid}/book-trial",
        headers=h,
        json={"starts_at": at(TOMORROW, 11), "instructor_id": str(world.instructors["anita"])},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["enquiry"]["status"] == "trial_booked"
    assert r_ok.json()["lesson"]["instructor"]["id"] == str(world.instructors["anita"])

    # Converting after trial creates a full package enrollment with zero lessons consumed/reserved.
    r_conv = client.post(f"/api/v1/enquiries/{eid}/convert", headers=h, json={})
    assert r_conv.status_code == 200
    enrollment_id = r_conv.json()["enrollment_id"]
    with SessionLocal() as s:
        enr = s.get(Enrollment, uuid.UUID(enrollment_id))
        assert enr.lessons_included == 3
        assert enr.lessons_reserved == 0
        assert enr.lessons_consumed == 0
        assert enr.lessons_remaining == 3


def test_conversion_is_idempotent_with_documents_and_outbox(client, world):
    h = login(client, world.emails["office"])
    eid = _create_enquiry(client, h, world, woman_instructor_preference="required").json()["id"]
    client.post(f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "contacted"})

    r1 = client.post(f"/api/v1/enquiries/{eid}/convert", headers=h, json={})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["created_learner"] is True
    assert d1["created_enrollment"] is True
    assert d1["enquiry"]["status"] == "enrolled"
    assert {doc["doc_type"]: doc["status"] for doc in d1["documents"]} == {
        "id_proof": "pending",
        "address_proof": "pending",
        "photos": "pending",
    }

    # Second click does not duplicate learner or enrollment.
    r2 = client.post(f"/api/v1/enquiries/{eid}/convert", headers=h, json={})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["created_learner"] is False
    assert d2["created_enrollment"] is False
    assert d2["learner_id"] == d1["learner_id"]
    assert d2["enrollment_id"] == d1["enrollment_id"]

    with SessionLocal() as s:
        learner_count = s.scalar(
            select(func.count()).select_from(Learner).where(Learner.phone == "+919847099999")
        )
        enr_count = s.scalar(
            select(func.count()).select_from(Enrollment).where(Enrollment.learner_id == uuid.UUID(d1["learner_id"]))
        )
        assert learner_count == 1
        assert enr_count == 1

        # Outbox events emitted once each.
        evts = s.scalars(
            select(OutboxEvent).where(OutboxEvent.aggregate_id == uuid.UUID(eid)).order_by(OutboxEvent.occurred_at)
        ).all()
        # The test clock is frozen, so both rows share occurred_at: compare as a multiset.
        assert sorted(e.event_type for e in evts) == ["enquiries.EnquiryConverted", "enquiries.EnquiryCreated"]

    # Document checklist update is audited.
    r_doc = client.patch(
        f"/api/v1/enquiries/learners/{d1['learner_id']}/documents/id_proof",
        headers=h,
        json={"status": "collected", "notes": "Aadhaar verified"},
    )
    assert r_doc.status_code == 200
    assert r_doc.json()["status"] == "collected"
    assert r_doc.json()["collected_at"] is not None
    doc_trail = _trail(uuid.UUID(r_doc.json()["id"]))
    assert [a.action for a in doc_trail] == ["create", "update"]


def test_under_age_enrollment_for_car_course_rejected(client, world):
    h = login(client, world.emails["office"])
    # DAY0 is 2027-03-01; born 2010-01-01 -> 17 years old (< 18 for car).
    underage_dob = date(DAY0.year - 17, 1, 1).isoformat()
    eid = _create_enquiry(client, h, world, date_of_birth=underage_dob).json()["id"]
    client.post(f"/api/v1/enquiries/{eid}/transition", headers=h, json={"status": "contacted"})

    r = client.post(f"/api/v1/enquiries/{eid}/convert", headers=h, json={})
    assert r.status_code == 422
    assert code(r) == "UNDER_AGE_FOR_COURSE"
    assert r.json()["error"]["details"]["min_age"] == 18


def test_rbac_instructor_and_learner_cannot_list_or_manage_enquiries(client, world):
    h_office = login(client, world.emails["office"])
    eid = _create_enquiry(client, h_office, world).json()["id"]

    for role_key in ("anita", "vikram"):  # instructor, learner
        h = login(client, world.emails[role_key])
        assert code(client.get("/api/v1/enquiries", headers=h)) == "PERMISSION_DENIED"
        assert client.get("/api/v1/enquiries", headers=h).status_code == 403
        assert client.get(f"/api/v1/enquiries/{eid}", headers=h).status_code == 403
        assert _create_enquiry(client, h, world, phone="+91 98470 88888").status_code == 403
        assert client.post(f"/api/v1/enquiries/{eid}/convert", headers=h, json={}).status_code == 403

    # Owner can list and read.
    h_owner = login(client, world.emails["owner"])
    r_list = client.get("/api/v1/enquiries", headers=h_owner)
    assert r_list.status_code == 200 and r_list.json()["total"] == 1


def test_db_constraints_reject_bypass_inserts(client, world):
    h = login(client, world.emails["office"])
    eid = _create_enquiry(client, h, world).json()["id"]

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO enquiries (id, branch_id, name, phone, source, course_id, "
                    "pickup_needed, woman_instructor_preference, consent_to_message, status) "
                    "VALUES (:id, :bid, 'Dup', '+919847099999', 'call', :cid, false, 'none', false, 'new')"
                ),
                {"id": uuid.uuid4(), "bid": world.branch_id, "cid": world.courses["car"]},
            )

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE enquiries SET status = 'lost', lost_reason = NULL WHERE id = :id"),
                {"id": uuid.UUID(eid)},
            )
