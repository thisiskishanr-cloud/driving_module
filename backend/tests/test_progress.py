"""Progress module: instructor-only skill ratings, practice tests, the deterministic readiness score, RBAC."""
from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, time, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal, engine
from app.core.timeutil import ist_datetime
from app.modules.progress import rules
from app.modules.progress.models import PracticeQuestion, SkillRating
from app.modules.progress.question_bank import QUESTIONS
from app.modules.progress.service import QUESTIONS_PER_ATTEMPT
from tests.conftest import TOMORROW, at, book, code, login

FULL = {"clutch": 4, "brake": 5, "steering": 4, "hill_start": 3, "parking": 3, "road_awareness": 4}


def _completed_lesson(client, world, clock, learner: str, instructor: str, hh: int, day=TOMORROW) -> str:
    h = login(client, world.emails["office"])
    r = book(client, h, world.enrollments[learner], at(day, hh), instructor_id=world.instructors[instructor])
    assert r.status_code == 201, r.text
    saved = clock.now()
    clock.set(ist_datetime(day, time(hh, 50)))
    assert client.post(f"/api/v1/lessons/{r.json()['id']}/complete", headers=h, json={}).status_code == 200
    clock.set(saved)
    return r.json()["id"]


def _rate(client, world, instructor: str, lesson_id: str, **scores):
    return client.post("/api/v1/progress/ratings", headers=login(client, world.emails[instructor]),
                       json={"lesson_id": lesson_id, **(scores or FULL)})


# ---- ratings: only the lesson's own instructor -------------------------------------------
def test_instructor_cannot_rate_another_instructors_lesson(client, world, clock):
    lesson = _completed_lesson(client, world, clock, "vikram", "anita", 9)

    other = _rate(client, world, "rahul", lesson)
    assert other.status_code == 404 and code(other) == "NOT_FOUND"          # the lesson is not even visible
    for role in ("office", "owner", "vikram"):
        r = _rate(client, world, role, lesson)
        assert r.status_code == 403 and code(r) == "PERMISSION_DENIED", role

    mine = _rate(client, world, "anita", lesson)
    assert mine.status_code == 201, mine.text
    assert mine.json()["instructor_name"] == "Anita" and mine.json()["hill_start"] == 3
    dup = _rate(client, world, "anita", lesson)
    assert dup.status_code == 409 and code(dup) == "LESSON_ALREADY_RATED"

    # The database refuses a rating whose instructor did not teach the lesson, even via raw SQL.
    other_lesson = _completed_lesson(client, world, clock, "kiran", "deepa", 11)
    with pytest.raises(IntegrityError) as exc:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO skill_ratings (id, branch_id, lesson_id, learner_id, instructor_id, vehicle_type, "
                "lesson_starts_at, brake) VALUES (:id, :b, :l, :lr, :i, 'car', now(), 4)"),
                {"id": uuid.uuid4(), "b": world.branch_id, "l": other_lesson, "lr": world.learners["kiran"],
                 "i": world.instructors["rahul"]})
    assert exc.value.orig.diag.constraint_name == "ck_skill_ratings_lesson_consistent"


def test_rating_rules(client, world, clock):
    h = login(client, world.emails["office"])
    future = book(client, h, world.enrollments["vikram"], at(TOMORROW, 9), instructor_id=world.instructors["anita"])
    r = _rate(client, world, "anita", future.json()["id"])
    assert r.status_code == 422 and code(r) == "LESSON_NOT_COMPLETED"

    bike = _completed_lesson(client, world, clock, "arjun", "rahul", 13)
    r = _rate(client, world, "rahul", bike, clutch=3, brake=4)
    assert r.status_code == 422 and code(r) == "SKILL_NOT_APPLICABLE"
    assert _rate(client, world, "rahul", bike, brake=4, steering=2).status_code == 201

    r = client.post("/api/v1/progress/ratings", headers=login(client, world.emails["anita"]),
                    json={"lesson_id": future.json()["id"], "brake": 6})
    assert r.status_code == 422                                              # 1..5 only
    r = client.post("/api/v1/progress/ratings", headers=login(client, world.emails["anita"]),
                    json={"lesson_id": future.json()["id"]})
    assert r.status_code == 422                                              # at least one skill

    # The instructor's to-do list: their own completed lessons, rated or not.
    todo = client.get("/api/v1/progress/rateable-lessons", headers=login(client, world.emails["rahul"])).json()
    assert [(t["lesson_id"], t["rated"]) for t in todo] == [(bike, True)]


# ---- RBAC ---------------------------------------------------------------------------------
def test_progress_rbac(client, world, clock):
    lesson = _completed_lesson(client, world, clock, "vikram", "anita", 9)
    assert _rate(client, world, "anita", lesson).status_code == 201
    vikram_id = world.learners["vikram"]

    office = login(client, world.emails["office"])
    owner = login(client, world.emails["owner"])
    vikram = login(client, world.emails["vikram"])
    aisha = login(client, world.emails["aisha"])
    anita = login(client, world.emails["anita"])
    rahul = login(client, world.emails["rahul"])

    # Office and owner see every learner's progress.
    for h in (office, owner):
        body = client.get(f"/api/v1/progress/learners/{vikram_id}", headers=h).json()
        assert len(body["ratings"]) == 1 and body["readiness"]["rated_lessons"] == 1
    # The learner (and so the parent using the learner portal) sees their own, and nobody else's.
    me = client.get("/api/v1/progress/me", headers=vikram).json()
    assert me["learner_id"] == str(vikram_id) and len(me["ratings"]) == 1
    assert client.get(f"/api/v1/progress/learners/{vikram_id}", headers=vikram).status_code == 200
    r = client.get(f"/api/v1/progress/learners/{vikram_id}", headers=aisha)
    assert r.status_code == 404 and code(r) == "NOT_FOUND"
    assert client.get(f"/api/v1/progress/learners/{vikram_id}/readiness", headers=aisha).status_code == 404
    assert client.get(f"/api/v1/progress/ratings?learner_id={vikram_id}", headers=aisha).json() == []
    # Instructors: no summaries, no readiness; only the ratings they entered themselves.
    for h in (anita, rahul):
        assert client.get(f"/api/v1/progress/learners/{vikram_id}", headers=h).status_code == 403
        assert client.get(f"/api/v1/progress/learners/{vikram_id}/readiness", headers=h).status_code == 403
    assert len(client.get("/api/v1/progress/ratings", headers=anita).json()) == 1
    assert client.get("/api/v1/progress/ratings", headers=rahul).json() == []
    # Practice: only learners take tests; the answer key is staff-only.
    assert client.post("/api/v1/progress/practice/attempts", headers=office).status_code == 403
    assert client.post("/api/v1/progress/practice/attempts", headers=anita).status_code == 403
    assert client.get("/api/v1/progress/practice/questions", headers=vikram).status_code == 403
    assert len(client.get("/api/v1/progress/practice/questions", headers=office).json()) == 30
    attempt = client.post("/api/v1/progress/practice/attempts", headers=vikram).json()
    assert client.get(f"/api/v1/progress/practice/attempts/{attempt['id']}", headers=aisha).status_code == 404
    r = client.post(f"/api/v1/progress/practice/attempts/{attempt['id']}/submit", headers=aisha,
                    json={"answers": [None] * attempt["total_questions"]})
    assert r.status_code == 404
    assert client.get(f"/api/v1/progress/practice/attempts/{attempt['id']}", headers=office).status_code == 200


# ---- practice tests -----------------------------------------------------------------------
def test_question_bank_has_30_valid_questions(world):
    assert len(QUESTIONS) == 30 and len({q[0] for q in QUESTIONS}) == 30
    assert {q[1] for q in QUESTIONS} == {"road_signs", "rules"}
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(PracticeQuestion)) == 30


def test_practice_attempt_flow_randomised_timed_scored(client, world, clock):
    h = login(client, world.emails["vikram"])
    start = client.post("/api/v1/progress/practice/attempts", headers=h)
    assert start.status_code == 201
    a1 = start.json()
    assert a1["status"] == "in_progress" and a1["total_questions"] == QUESTIONS_PER_ATTEMPT
    assert a1["seconds_left"] == 600
    assert all(q["correct_index"] is None and q["explanation"] is None for q in a1["questions"])   # no key leak
    # Starting again while the clock runs resumes the same attempt.
    assert client.post("/api/v1/progress/practice/attempts", headers=h).json()["id"] == a1["id"]

    r = client.post(f"/api/v1/progress/practice/attempts/{a1['id']}/submit", headers=h, json={"answers": [0]})
    assert r.status_code == 422 and code(r) == "ANSWER_COUNT_MISMATCH"
    r = client.post(f"/api/v1/progress/practice/attempts/{a1['id']}/submit", headers=h,
                    json={"answers": [9] * QUESTIONS_PER_ATTEMPT})
    assert r.status_code == 422 and code(r) == "INVALID_ANSWER"

    key = {q["id"]: q["correct_index"] for q in
           client.get("/api/v1/progress/practice/questions", headers=login(client, world.emails["office"])).json()}
    answers = [key[q["id"]] if i < 12 else None for i, q in enumerate(a1["questions"])]   # 12 of 15 right
    clock.advance(minutes=6)
    done = client.post(f"/api/v1/progress/practice/attempts/{a1['id']}/submit", headers=h,
                       json={"answers": answers}).json()
    assert done["status"] == "submitted" and done["correct_count"] == 12 and done["score_percent"] == 80
    assert all(q["correct_index"] is not None and q["explanation"] for q in done["questions"])  # revealed now
    r = client.post(f"/api/v1/progress/practice/attempts/{a1['id']}/submit", headers=h, json={"answers": answers})
    assert r.status_code == 409 and code(r) == "ATTEMPT_ALREADY_FINISHED"

    # A new attempt draws a new random order.
    a2 = client.post("/api/v1/progress/practice/attempts", headers=h).json()
    assert a2["id"] != a1["id"]
    assert [q["id"] for q in a2["questions"]] != [q["id"] for q in a1["questions"]]
    # Timed: the server clock decides. Past the deadline (plus a 15 s grace) the attempt scores 0.
    clock.advance(minutes=10, seconds=16)
    late = client.post(f"/api/v1/progress/practice/attempts/{a2['id']}/submit", headers=h,
                       json={"answers": [key[q["id"]] for q in a2["questions"]]}).json()
    assert late["status"] == "expired" and late["score_percent"] == 0

    summary = client.get("/api/v1/progress/me", headers=h).json()
    assert [a["score_percent"] for a in summary["attempts"]] == [0, 80]
    assert summary["readiness"]["practice"]["best_recent_score"] == 80


def test_abandoned_attempt_is_closed_as_expired_when_a_new_one_starts(client, world, clock):
    h = login(client, world.emails["vikram"])
    first = client.post("/api/v1/progress/practice/attempts", headers=h).json()
    clock.advance(minutes=30)
    second = client.post("/api/v1/progress/practice/attempts", headers=h).json()
    assert second["id"] != first["id"]
    assert client.get(f"/api/v1/progress/practice/attempts/{first['id']}", headers=h).json()["status"] == "expired"


# ---- readiness: deterministic, traceable --------------------------------------------------
def _inputs(n_ratings=5, n_attempts=4, seed=7):
    rnd = random.Random(seed)
    base = datetime(2027, 2, 1, 4, 30, tzinfo=UTC)
    ratings = [rules.RatingInput(uuid.UUID(int=rnd.getrandbits(128)), base + timedelta(days=i),
                                 {s: rnd.randint(1, 5) for s in rules.SKILLS}) for i in range(n_ratings)]
    attempts = [rules.AttemptInput(uuid.UUID(int=rnd.getrandbits(128)), base + timedelta(days=i, hours=3),
                                   rnd.randint(0, 100)) for i in range(n_attempts)]
    return ratings, attempts


def test_readiness_recomputes_identically_from_the_same_inputs(client, world, clock):
    ratings, attempts = _inputs()
    first = rules.compute_readiness("car", ratings, attempts)
    for _ in range(5):                                         # any input order, any number of runs
        r2, a2 = ratings[:], attempts[:]
        random.shuffle(r2)
        random.shuffle(a2)
        assert rules.compute_readiness("car", r2, a2) == first
    other = rules.compute_readiness("car", ratings[:-1], attempts)
    assert other["inputs_hash"] != first["inputs_hash"]

    # Through the API: two reads of unchanged data give byte-identical results, with every input shown.
    for hh, instr in ((9, "anita"), (11, "deepa")):
        lesson = _completed_lesson(client, world, clock, "vikram", instr, hh)
        assert _rate(client, world, instr, lesson).status_code == 201
    office = login(client, world.emails["office"])
    url = f"/api/v1/progress/learners/{world.learners['vikram']}/readiness"
    r1, r2 = client.get(url, headers=office).json(), client.get(url, headers=office).json()
    assert r1 == r2
    assert [len(s["ratings_used"]) for s in r1["skills"]] == [2] * 6
    assert {g["gate"] for g in r1["gates"]} == {"G1", "G2", "G3"}


def test_readiness_formula_worked_example_and_weighting():
    t = datetime(2027, 2, 1, tzinfo=UTC)
    ids = [uuid.UUID(int=i) for i in range(1, 6)]
    # Six skills all rated 4 -> normalised 0.75; best practice 80 -> 0.8.
    # score = round_half_up(100 * (0.7 * 0.75 + 0.3 * 0.8)) = round_half_up(76.5) = 77
    r = rules.compute_readiness("car", [rules.RatingInput(ids[0], t, {s: 4 for s in rules.SKILLS})],
                                [rules.AttemptInput(ids[1], t, 80)])
    assert r["exact_score"] == "153/2" and r["score"] == 77 and r["ready_for_test"] is True

    # Only the 3 most recent ratings of a skill count; old poor scores drop out.
    history = [rules.RatingInput(ids[i], t + timedelta(days=i), {s: (1 if i == 0 else 5) for s in rules.SKILLS})
               for i in range(4)]
    assert rules.compute_readiness("car", history, [])["skill_component"] == 1.0

    # Instructor ratings outweigh the practice test.
    skills_only = rules.compute_readiness("car", [rules.RatingInput(ids[0], t, {s: 5 for s in rules.SKILLS})], [])
    test_only = rules.compute_readiness("car", [], [rules.AttemptInput(ids[1], t, 100)])
    assert (skills_only["score"], test_only["score"]) == (70, 30)
    assert skills_only["ready_for_test"] is False                     # G3: no practice test passed
    assert [g["passed"] for g in skills_only["gates"]] == [True, True, False]

    # Two-wheelers are not rated on clutch; a missing skill blocks readiness (G2).
    bike = rules.compute_readiness("two_wheeler", [rules.RatingInput(ids[0], t, {"brake": 5, "steering": 5})],
                                   [rules.AttemptInput(ids[1], t, 100)])
    assert "clutch" not in [s["skill"] for s in bike["skills"]]
    assert bike["gates"][1]["value"] == ["hill_start", "parking", "road_awareness"]


def test_rating_counts_appear_in_the_summary_for_the_learner(client, world, clock):
    lesson = _completed_lesson(client, world, clock, "vikram", "anita", 9)
    _rate(client, world, "anita", lesson, brake=2, comment="Brakes late at junctions")
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(SkillRating)) == 1
    me = client.get("/api/v1/progress/me", headers=login(client, world.emails["vikram"])).json()
    assert me["ratings"][0]["brake"] == 2 and me["ratings"][0]["comment"] == "Brakes late at junctions"
    assert me["readiness"]["ready_for_test"] is False


def test_learner_report_draft_edit_submit_and_rbac(client, world, clock):
    lesson_id = _completed_lesson(client, world, clock, "vikram", "anita", 9)
    h_anita = login(client, world.emails["anita"])
    h_rahul = login(client, world.emails["rahul"])
    h_office = login(client, world.emails["office"])
    h_vikram = login(client, world.emails["vikram"])

    # Create draft linked to completed lesson: auto-populates lesson_date & lesson_type.
    r_draft = client.post(
        "/api/v1/progress/reports",
        headers=h_anita,
        json={
            "learner_id": str(world.learners["vikram"]),
            "lesson_id": lesson_id,
            "skill_assessments": {
                "steering_control": "good",
                "mirror_usage": "needs_improvement",
            },
            "strengths": "Smooth steering on straight roads",
            "improvement_areas": "Check mirrors before lane changes",
            "report_status": "draft",
        },
    )
    assert r_draft.status_code == 201, r_draft.text
    draft = r_draft.json()
    assert draft["report_status"] == "draft"
    assert draft["lesson_date"] == TOMORROW.isoformat()
    assert draft["lesson_type"] == "on_road"
    assert draft["submitted_at"] is None
    rid = draft["id"]

    # Learner cannot see drafts; other instructor cannot see/edit; office cannot create/edit.
    assert client.get(f"/api/v1/progress/learners/{world.learners['vikram']}/reports", headers=h_vikram).json() == []
    assert client.patch(f"/api/v1/progress/reports/{rid}", headers=h_rahul, json={"overall_rating": 4}).status_code == 404
    assert client.post(
        "/api/v1/progress/reports",
        headers=h_office,
        json={"learner_id": str(world.learners["vikram"]), "report_status": "draft"},
    ).status_code == 403

    # Author instructor can update draft and submit it.
    r_upd = client.patch(
        f"/api/v1/progress/reports/{rid}",
        headers=h_anita,
        json={
            "overall_rating": 4,
            "learning_progress": "On track",
            "instructor_remarks": "Ready for city traffic practice next",
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["overall_rating"] == 4

    r_sub = client.post(f"/api/v1/progress/reports/{rid}/submit", headers=h_anita)
    assert r_sub.status_code == 200
    submitted = r_sub.json()
    assert submitted["report_status"] == "submitted"
    assert submitted["submitted_at"] is not None

    # Submitted report cannot be edited.
    r_edit_sub = client.patch(
        f"/api/v1/progress/reports/{rid}",
        headers=h_anita,
        json={"instructor_remarks": "Tampered"},
    )
    assert r_edit_sub.status_code == 422 and code(r_edit_sub) == "REPORT_ALREADY_SUBMITTED"

    # Learner and office can now view the submitted report.
    learner_reports = client.get(
        f"/api/v1/progress/learners/{world.learners['vikram']}/reports", headers=h_vikram
    ).json()
    assert len(learner_reports) == 1 and learner_reports[0]["id"] == rid
    office_reports = client.get("/api/v1/progress/reports", headers=h_office).json()
    assert len(office_reports) == 1 and office_reports[0]["instructor_name"] == "Anita"

    # Progress summary endpoints also include submitted learner reports and update readiness.
    me_summary = client.get("/api/v1/progress/me", headers=h_vikram).json()
    assert len(me_summary["reports"]) == 1 and me_summary["reports"][0]["id"] == rid
    assert me_summary["readiness"]["score"] > 0
    staff_summary = client.get(
        f"/api/v1/progress/learners/{world.learners['vikram']}", headers=h_office
    ).json()
    assert len(staff_summary["reports"]) == 1 and staff_summary["reports"][0]["id"] == rid
    assert staff_summary["readiness"]["score"] == me_summary["readiness"]["score"]
    instr_ready = client.get(
        f"/api/v1/progress/instructor/learners/{world.learners['vikram']}/readiness", headers=h_anita
    )
    assert instr_ready.status_code == 200
    assert instr_ready.json()["score"] == me_summary["readiness"]["score"]
