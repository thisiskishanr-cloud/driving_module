"""Readiness score: a pure, deterministic function. No I/O, no clock, no randomness, no LLM.

FORMULA (readiness-v1)
----------------------
Inputs
  * skill ratings from the learner's completed lessons (instructor-entered, 1..5 per skill);
  * finished practice-test attempts (score 0..100; an attempt that ran out of time scores 0).

Applicable skills
  car: clutch, brake, steering, hill_start, parking, road_awareness
  two_wheeler: the same minus clutch (training two-wheelers are gearless scooters).

1. Per skill: take the RECENT_RATINGS (=3) most recent ratings of that skill (by lesson start time,
   ties broken by lesson id), average them: skill_mean in [1, 5]. Normalise: (skill_mean - 1) / 4.
   A skill that has never been rated contributes 0.
2. skill_component    = average of the normalised values over the applicable skills, in [0, 1].
3. practice_component = best score among the RECENT_ATTEMPTS (=3) most recent finished attempts / 100,
   or 0 with no attempt.
4. score = round_half_up(100 * (0.7 * skill_component + 0.3 * practice_component)), 0..100.
   Instructor ratings weigh 0.7 and the practice test 0.3: on-road skill matters more.

"Ready for test" needs every gate to pass:
  * G1 score >= 70;
  * G2 every applicable skill has at least one rating, and its skill_mean >= 3.0;
  * G3 the best recent practice score >= 60.

All arithmetic uses Fractions, so the same inputs give the same score bit for bit, in any order.
`inputs_hash` is a SHA-256 of the canonical inputs, so a reviewer can check that two results were
computed from the same data.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from app.modules.progress.models import SKILLS

FORMULA_VERSION = "readiness-v1"
SKILL_WEIGHT = Fraction(7, 10)
PRACTICE_WEIGHT = Fraction(3, 10)
RECENT_RATINGS = 3
RECENT_ATTEMPTS = 3
READY_SCORE = 70
MIN_SKILL_MEAN = Fraction(3)
MIN_PRACTICE_SCORE = 60
FORMULA_TEXT = (
    "score = round_half_up(100 × (0.7 × skill_component + 0.3 × practice_component)); "
    "skill_component = mean over applicable skills of (mean of last 3 ratings − 1) / 4 (unrated = 0); "
    "practice_component = best of last 3 finished practice scores / 100. "
    "Ready when score ≥ 70, every applicable skill rated with mean ≥ 3, and best recent practice ≥ 60."
)


@dataclass(frozen=True)
class RatingInput:
    lesson_id: uuid.UUID
    lesson_starts_at: datetime
    scores: dict[str, int | None]


@dataclass(frozen=True)
class AttemptInput:
    attempt_id: uuid.UUID
    finished_at: datetime
    score_percent: int


def applicable_skills(vehicle_type: str) -> tuple[str, ...]:
    return tuple(s for s in SKILLS if not (vehicle_type == "two_wheeler" and s == "clutch"))


def _round_half_up(x: Fraction) -> int:
    return int((x * 2 + 1) // 2)


def _dec(x: Fraction, places: int = 4) -> float:
    """Display only: a rounded float for JSON. All decisions use the exact Fraction."""
    return round(float(x), places)


def inputs_hash(vehicle_type: str, ratings: list[RatingInput], attempts: list[AttemptInput]) -> str:
    canon = {
        "formula": FORMULA_VERSION,
        "vehicle_type": vehicle_type,
        "ratings": sorted(
            [[str(r.lesson_id), r.lesson_starts_at.isoformat(), [r.scores.get(s) for s in SKILLS]] for r in ratings]),
        "attempts": sorted([[str(a.attempt_id), a.finished_at.isoformat(), a.score_percent] for a in attempts]),
    }
    return hashlib.sha256(json.dumps(canon, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def compute_readiness(vehicle_type: str, ratings: list[RatingInput], attempts: list[AttemptInput]) -> dict:
    skills = applicable_skills(vehicle_type)
    newest_first = sorted(ratings, key=lambda r: (r.lesson_starts_at, str(r.lesson_id)), reverse=True)

    per_skill = []
    normalised_sum = Fraction(0)
    all_skills_ok = True
    for skill in skills:
        used = [(r.lesson_id, r.scores[skill]) for r in newest_first if r.scores.get(skill) is not None]
        used = used[:RECENT_RATINGS]
        if used:
            mean = Fraction(sum(v for _, v in used), len(used))
            normalised = (mean - 1) / 4
        else:
            mean, normalised = None, Fraction(0)
        ok = mean is not None and mean >= MIN_SKILL_MEAN
        all_skills_ok &= ok
        normalised_sum += normalised
        per_skill.append({
            "skill": skill,
            "ratings_used": [{"lesson_id": str(lid), "score": v} for lid, v in used],
            "mean": _dec(mean) if mean is not None else None,
            "normalised": _dec(normalised),
            "meets_minimum": ok,
        })
    skill_component = normalised_sum / len(skills)

    recent = sorted(attempts, key=lambda a: (a.finished_at, str(a.attempt_id)), reverse=True)[:RECENT_ATTEMPTS]
    best = max((a.score_percent for a in recent), default=None)
    practice_component = Fraction(best or 0, 100)

    exact = 100 * (SKILL_WEIGHT * skill_component + PRACTICE_WEIGHT * practice_component)
    score = _round_half_up(exact)
    gates = [
        {"gate": "G1", "rule": f"score ≥ {READY_SCORE}", "value": score, "passed": score >= READY_SCORE},
        {"gate": "G2", "rule": f"every applicable skill rated, mean ≥ {MIN_SKILL_MEAN}",
         "value": [p["skill"] for p in per_skill if not p["meets_minimum"]], "passed": all_skills_ok},
        {"gate": "G3", "rule": f"best recent practice score ≥ {MIN_PRACTICE_SCORE}",
         "value": best, "passed": best is not None and best >= MIN_PRACTICE_SCORE},
    ]
    return {
        "formula_version": FORMULA_VERSION,
        "formula": FORMULA_TEXT,
        "vehicle_type": vehicle_type,
        "weights": {"skills": _dec(SKILL_WEIGHT), "practice": _dec(PRACTICE_WEIGHT)},
        "skills": per_skill,
        "skill_component": _dec(skill_component),
        "practice": {
            "attempts_used": [{"attempt_id": str(a.attempt_id), "finished_at": a.finished_at.isoformat(),
                               "score_percent": a.score_percent} for a in recent],
            "best_recent_score": best,
            "component": _dec(practice_component),
        },
        "exact_score": f"{exact.numerator}/{exact.denominator}",
        "score": score,
        "gates": gates,
        "ready_for_test": all(g["passed"] for g in gates),
        "rated_lessons": len(ratings),
        "inputs_hash": inputs_hash(vehicle_type, ratings, attempts),
    }
