from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES, ist_iso
from app.modules.fleet import service
from app.modules.fleet.schemas import (
    AbsenceIn,
    AbsenceOut,
    AffectedLessonOut,
    BlockOut,
    BreakdownIn,
    CandidateOut,
    ClaimOut,
    FineIn,
    FineOut,
    FuelIn,
    FuelLogOut,
    JobRunOut,
    LessonRefOut,
    NoteIn,
    OfferOut,
    PapersIn,
    ProfileOut,
    QueueItemOut,
    ReassignIn,
    ResolveIn,
    ServiceIn,
    VehicleCardOut,
    WaitlistEntryOut,
    WaitlistIn,
)
from app.modules.learners.models import Learner
from app.modules.lessons import service as lessons
from app.modules.lessons.models import Instructor, Lesson

router = APIRouter(prefix="/fleet", tags=["fleet"], responses=ERROR_RESPONSES)


def _card_out(c: service.VehicleCard) -> VehicleCardOut:
    v = c.vehicle
    return VehicleCardOut(
        id=v.id, registration_number=v.registration_number, make_model=v.make_model, vehicle_type=v.vehicle_type,
        transmission=v.transmission, is_active=v.is_active, insurance_expires_on=v.insurance_expires_on,
        profile=ProfileOut.model_validate(c.profile) if c.profile else None, badges=c.badges,
        schedulable=c.blocked is None,
        blocked=BlockOut(code=c.blocked.code, message=c.blocked.message) if c.blocked else None,
        upcoming_lessons=c.upcoming_lessons, last_km_per_litre=c.last_km_per_litre, open_items=c.open_items)


def _cands(cs: list[service.Candidate]) -> list[CandidateOut]:
    return [CandidateOut(id=c.id, label=c.label, ok=c.ok, reason_code=c.reason_code, reason=c.reason) for c in cs]


def _affected_out(ctx: Context, lesson: Lesson, *, vehicles: bool, instructors: bool) -> AffectedLessonOut:
    return AffectedLessonOut(
        lesson_id=lesson.id, starts_at=lesson.starts_at, starts_at_local=ist_iso(lesson.starts_at),
        learner_name=lesson.learner.full_name, requires_woman_instructor=lesson.requires_woman_instructor,
        instructor_id=lesson.instructor_id, instructor_name=lesson.instructor.full_name,
        vehicle_id=lesson.vehicle_id,
        vehicle_registration=lesson.vehicle.registration_number if lesson.vehicle else None,
        lesson_type=lesson.lesson_type,
        vehicles=_cands(service.suggest_vehicles(ctx, lesson)) if vehicles and lesson.vehicle_id else [],
        instructors=_cands(service.suggest_instructors(ctx, lesson)) if instructors else [])


# ---- vehicles --------------------------------------------------------------------------
@router.get("/vehicles", response_model=list[VehicleCardOut])
def list_vehicles(ctx: Context = Depends(get_ctx)):
    return [_card_out(c) for c in service.fleet_overview(ctx)]


@router.get("/vehicles/{vehicle_id}", response_model=VehicleCardOut)
def get_vehicle(vehicle_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _card_out(service.vehicle_card(ctx, vehicle_id))


@router.put("/vehicles/{vehicle_id}/papers", response_model=VehicleCardOut)
def save_papers(vehicle_id: uuid.UUID, body: PapersIn, ctx: Context = Depends(get_ctx)):
    service.save_papers(ctx, vehicle_id, body)
    return _card_out(service.vehicle_card(ctx, vehicle_id))


@router.post("/vehicles/{vehicle_id}/service", response_model=VehicleCardOut)
def record_service(vehicle_id: uuid.UUID, body: ServiceIn, ctx: Context = Depends(get_ctx)):
    service.record_service(ctx, vehicle_id, body)
    return _card_out(service.vehicle_card(ctx, vehicle_id))


@router.get("/vehicles/{vehicle_id}/fuel", response_model=list[FuelLogOut])
def list_fuel(vehicle_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.fuel_logs(ctx, vehicle_id)


@router.post("/vehicles/{vehicle_id}/fuel", response_model=FuelLogOut, status_code=status.HTTP_201_CREATED)
def log_fuel(vehicle_id: uuid.UUID, body: FuelIn, ctx: Context = Depends(get_ctx)):
    return service.log_fuel(ctx, vehicle_id, body)


@router.post("/vehicles/{vehicle_id}/breakdown", response_model=VehicleCardOut)
def report_breakdown(vehicle_id: uuid.UUID, body: BreakdownIn, ctx: Context = Depends(get_ctx)):
    service.report_breakdown(ctx, vehicle_id, reason=body.reason, at=body.at)
    return _card_out(service.vehicle_card(ctx, vehicle_id))


@router.post("/vehicles/{vehicle_id}/restore", response_model=VehicleCardOut)
def restore_vehicle(vehicle_id: uuid.UUID, body: NoteIn, ctx: Context = Depends(get_ctx)):
    service.restore_vehicle(ctx, vehicle_id, body.note)
    return _card_out(service.vehicle_card(ctx, vehicle_id))


@router.get("/vehicles/{vehicle_id}/affected-lessons", response_model=list[AffectedLessonOut])
def vehicle_affected(vehicle_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return [_affected_out(ctx, ls, vehicles=True, instructors=False)
            for ls in service.affected_by_vehicle(ctx, vehicle_id)]


@router.get("/lessons/{lesson_id}/suggestions", response_model=AffectedLessonOut)
def lesson_suggestions(lesson_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    ctx.require("fleet.manage")
    return _affected_out(ctx, lessons.get_lesson(ctx, lesson_id), vehicles=True, instructors=True)


@router.post("/lessons/{lesson_id}/reassign", response_model=LessonRefOut)
def reassign(lesson_id: uuid.UUID, body: ReassignIn, ctx: Context = Depends(get_ctx)):
    return service.reassign(ctx, lesson_id, vehicle_id=body.vehicle_id, instructor_id=body.instructor_id,
                            reason=body.reason)


# ---- instructor absences ---------------------------------------------------------------
def _absence_out(ctx: Context, a) -> AbsenceOut:
    return AbsenceOut(id=a.id, instructor_id=a.instructor_id,
                      instructor_name=lessons.get_instructor(ctx, a.instructor_id).full_name,
                      starts_at=a.starts_at, ends_at=a.ends_at, reason=a.reason, status=a.status)


@router.post("/absences/request", response_model=AbsenceOut, status_code=status.HTTP_201_CREATED)
def request_leave(body: AbsenceIn, ctx: Context = Depends(get_ctx)):
    a = service.request_leave(ctx, starts_at=body.starts_at, ends_at=body.ends_at, reason=body.reason)
    return _absence_out(ctx, a)


@router.get("/absences/mine", response_model=list[AbsenceOut])
def list_my_absences(ctx: Context = Depends(get_ctx)):
    return [_absence_out(ctx, a) for a in service.list_my_absences(ctx)]


@router.post("/absences/{absence_id}/approve", response_model=AbsenceOut)
def approve_absence(absence_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _absence_out(ctx, service.approve_absence(ctx, absence_id))


@router.post("/absences/{absence_id}/reject", response_model=AbsenceOut)
def reject_absence(absence_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _absence_out(ctx, service.reject_absence(ctx, absence_id))


@router.delete("/absences/{absence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_absence(absence_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    service.delete_absence(ctx, absence_id)


@router.post("/instructors/{instructor_id}/absences", response_model=AbsenceOut, status_code=status.HTTP_201_CREATED)
def report_absence(instructor_id: uuid.UUID, body: AbsenceIn, ctx: Context = Depends(get_ctx)):
    a = service.report_absence(ctx, instructor_id, starts_at=body.starts_at, ends_at=body.ends_at,
                               reason=body.reason)
    return _absence_out(ctx, a)


@router.get("/absences", response_model=list[AbsenceOut])
def list_absences(ctx: Context = Depends(get_ctx)):
    return [_absence_out(ctx, a) for a in service.list_absences(ctx)]


@router.get("/absences/{absence_id}/affected-lessons", response_model=list[AffectedLessonOut])
def absence_affected(absence_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return [_affected_out(ctx, ls, vehicles=False, instructors=True)
            for ls in service.affected_by_absence(ctx, absence_id)]


# ---- fines -----------------------------------------------------------------------------
def _fine_out(ctx: Context, f) -> FineOut:
    instructor = ctx.db.get(Instructor, f.instructor_id) if f.instructor_id else None
    learner = ctx.db.get(Learner, f.learner_id) if f.learner_id else None
    return FineOut(id=f.id, vehicle_id=f.vehicle_id,
                   vehicle_registration=lessons.get_vehicle(ctx, f.vehicle_id).registration_number,
                   occurred_at=f.occurred_at, occurred_at_local=ist_iso(f.occurred_at), amount_paise=f.amount_paise,
                   offence=f.offence, challan_number=f.challan_number, status=f.status, lesson_id=f.lesson_id,
                   instructor_name=instructor.full_name if instructor else None,
                   learner_name=learner.full_name if learner else None)


@router.post("/fines", response_model=FineOut, status_code=status.HTTP_201_CREATED)
def record_fine(body: FineIn, ctx: Context = Depends(get_ctx)):
    return _fine_out(ctx, service.record_fine(ctx, body))


@router.get("/fines", response_model=list[FineOut])
def list_fines(vehicle_id: uuid.UUID | None = None, ctx: Context = Depends(get_ctx)):
    return [_fine_out(ctx, f) for f in service.list_fines(ctx, vehicle_id=vehicle_id)]


# ---- office queue ----------------------------------------------------------------------
@router.get("/queue", response_model=list[QueueItemOut])
def list_queue(status: str | None = "open", kind: str | None = None, ctx: Context = Depends(get_ctx)):
    return service.list_queue(ctx, status=status or None, kind=kind)


@router.post("/queue/{item_id}/resolve", response_model=QueueItemOut)
def resolve_item(item_id: uuid.UUID, body: ResolveIn, ctx: Context = Depends(get_ctx)):
    return service.resolve_item(ctx, item_id, body.resolution)


# ---- waitlist --------------------------------------------------------------------------
def _entry_out(ctx: Context, e) -> WaitlistEntryOut:
    offer = service.open_offer_for(ctx, e)
    live = e.status in ("waiting", "offered")
    return WaitlistEntryOut(
        id=e.id, learner_id=e.learner_id, learner_name=ctx.db.get(Learner, e.learner_id).full_name,
        enrollment_id=e.enrollment_id, starts_at=e.starts_at, starts_at_local=ist_iso(e.starts_at),
        lesson_type=e.lesson_type, status=e.status, position=service.waitlist_position(ctx, e) if live else None,
        lesson_id=e.lesson_id, offer=OfferOut.model_validate(offer) if offer else None)


@router.post("/waitlist", response_model=WaitlistEntryOut, status_code=status.HTTP_201_CREATED)
def join_waitlist(body: WaitlistIn, ctx: Context = Depends(get_ctx)):
    e = service.join_waitlist(ctx, enrollment_id=body.enrollment_id, starts_at=body.starts_at,
                              lesson_type=body.lesson_type)
    return _entry_out(ctx, e)


@router.get("/waitlist", response_model=list[WaitlistEntryOut])
def list_waitlist(day_from: date | None = None, day_to: date | None = None, ctx: Context = Depends(get_ctx)):
    return [_entry_out(ctx, e) for e in service.list_waitlist(ctx, day_from=day_from, day_to=day_to)]


@router.post("/waitlist/{entry_id}/withdraw", response_model=WaitlistEntryOut)
def withdraw(entry_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return _entry_out(ctx, service.withdraw(ctx, entry_id))


@router.post("/waitlist/offers/{offer_id}/claim", response_model=ClaimOut)
def claim(offer_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    offer, lesson = service.claim_offer(ctx, offer_id)
    return ClaimOut(offer_id=offer.id, lesson_id=lesson.id, starts_at=lesson.starts_at)


@router.post("/waitlist/offers/{offer_id}/decline", response_model=OfferOut)
def decline(offer_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.decline_offer(ctx, offer_id)


# ---- jobs ------------------------------------------------------------------------------
@router.post("/jobs/run", response_model=JobRunOut)
def run_jobs(ctx: Context = Depends(get_ctx)):
    return service.run_jobs(ctx)
