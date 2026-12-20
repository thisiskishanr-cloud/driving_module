from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Body, Depends, Query, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES, ist_iso
from app.modules.lessons import service
from app.modules.lessons.schemas import (
    AvailabilityOut,
    BookLessonIn,
    CancelIn,
    CompleteIn,
    InstructorCreate,
    InstructorOut,
    InstructorRef,
    InstructorUpdate,
    LessonOut,
    SlotOut,
    VehicleCreate,
    VehicleOut,
    VehicleRef,
    VehicleUpdate,
)

router = APIRouter(responses=ERROR_RESPONSES)


# ---- lessons ---------------------------------------------------------------------------
@router.get("/lessons", response_model=list[LessonOut], tags=["lessons"])
def list_lessons(date_from: date | None = Query(None, alias="from", description="IST date, inclusive"),
                 date_to: date | None = Query(None, alias="to", description="IST date, inclusive"),
                 instructor_id: uuid.UUID | None = None, learner_id: uuid.UUID | None = None,
                 enrollment_id: uuid.UUID | None = None,
                 status: str | None = Query(None, pattern="^(scheduled|completed|cancelled|no_show)$"),
                 ctx: Context = Depends(get_ctx)):
    rows = service.list_lessons(ctx, day_from=date_from, day_to=date_to, instructor_id=instructor_id,
                                learner_id=learner_id, enrollment_id=enrollment_id, status=status)
    return [LessonOut.build(r, ctx.now) for r in rows]


@router.post("/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED, tags=["lessons"],
             summary="Book a lesson (instructor/vehicle auto-assigned when omitted)")
def book_lesson(body: BookLessonIn, ctx: Context = Depends(get_ctx)):
    lesson, note = service.book_lesson(ctx, body)
    return LessonOut.build(lesson, ctx.now, note)


@router.get("/lessons/availability", response_model=AvailabilityOut, tags=["lessons"])
def availability(enrollment_id: uuid.UUID, day: date = Query(..., alias="date", description="IST date"),
                 pickup: bool = False, ctx: Context = Depends(get_ctx)):
    slots, reason, enrollment = service.availability(ctx, enrollment_id, day, pickup)
    return AvailabilityOut(
        date=day, enrollment_id=enrollment_id, lesson_minutes=enrollment.course.lesson_minutes, pickup=pickup,
        blocked_reason=reason,
        slots=[SlotOut(starts_at=s.starts_at, starts_at_local=ist_iso(s.starts_at),
                       instructor=InstructorRef(id=s.instructor.id, name=s.instructor.full_name,
                                                gender=s.instructor.gender),
                       vehicle=VehicleRef.model_validate(s.vehicle), note=s.note) for s in slots])


@router.get("/lessons/{lesson_id}", response_model=LessonOut, tags=["lessons"])
def get_lesson(lesson_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return LessonOut.build(service.get_lesson(ctx, lesson_id), ctx.now)


@router.post("/lessons/{lesson_id}/cancel", response_model=LessonOut, tags=["lessons"])
def cancel_lesson(lesson_id: uuid.UUID, body: CancelIn = Body(default_factory=CancelIn),
                  ctx: Context = Depends(get_ctx)):
    return LessonOut.build(service.cancel_lesson(ctx, lesson_id, body.reason), ctx.now)


@router.post("/lessons/{lesson_id}/complete", response_model=LessonOut, tags=["lessons"])
def complete_lesson(lesson_id: uuid.UUID, body: CompleteIn = Body(default_factory=CompleteIn),
                    ctx: Context = Depends(get_ctx)):
    return LessonOut.build(service.complete_lesson(ctx, lesson_id, body.notes), ctx.now)


@router.post("/lessons/{lesson_id}/no-show", response_model=LessonOut, tags=["lessons"])
def no_show(lesson_id: uuid.UUID, body: CompleteIn = Body(default_factory=CompleteIn),
            ctx: Context = Depends(get_ctx)):
    return LessonOut.build(service.mark_no_show(ctx, lesson_id, body.notes), ctx.now)


# ---- resources -------------------------------------------------------------------------
@router.get("/instructors", response_model=list[InstructorOut], tags=["resources"])
def list_instructors(include_inactive: bool = False, ctx: Context = Depends(get_ctx)):
    return service.list_instructors(ctx, include_inactive)


@router.post("/instructors", response_model=InstructorOut, status_code=status.HTTP_201_CREATED, tags=["resources"])
def create_instructor(body: InstructorCreate, ctx: Context = Depends(get_ctx)):
    return service.create_instructor(ctx, body)


@router.patch("/instructors/{instructor_id}", response_model=InstructorOut, tags=["resources"])
def update_instructor(instructor_id: uuid.UUID, body: InstructorUpdate, ctx: Context = Depends(get_ctx)):
    return service.update_instructor(ctx, instructor_id, body)


@router.delete("/instructors/{instructor_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["resources"])
def delete_instructor(instructor_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    service.delete_instructor(ctx, instructor_id)


@router.get("/vehicles", response_model=list[VehicleOut], tags=["resources"])
def list_vehicles(include_inactive: bool = False, ctx: Context = Depends(get_ctx)):
    return service.list_vehicles(ctx, include_inactive)


@router.post("/vehicles", response_model=VehicleOut, status_code=status.HTTP_201_CREATED, tags=["resources"])
def create_vehicle(body: VehicleCreate, ctx: Context = Depends(get_ctx)):
    return service.create_vehicle(ctx, body)


@router.patch("/vehicles/{vehicle_id}", response_model=VehicleOut, tags=["resources"])
def update_vehicle(vehicle_id: uuid.UUID, body: VehicleUpdate, ctx: Context = Depends(get_ctx)):
    return service.update_vehicle(ctx, vehicle_id, body)
