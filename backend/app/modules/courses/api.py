from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES
from app.modules.courses import service
from app.modules.courses.schemas import CourseCreate, CourseOut, CourseUpdate, EnrollmentCreate, EnrollmentOut

router = APIRouter(tags=["courses"], responses=ERROR_RESPONSES)


@router.get("/courses", response_model=list[CourseOut])
def list_courses(include_inactive: bool = False, ctx: Context = Depends(get_ctx)):
    return service.list_courses(ctx, include_inactive=include_inactive)


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(body: CourseCreate, ctx: Context = Depends(get_ctx)):
    return service.create_course(ctx, body)


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.get_course(ctx, course_id)


@router.patch("/courses/{course_id}", response_model=CourseOut)
def update_course(course_id: uuid.UUID, body: CourseUpdate, ctx: Context = Depends(get_ctx)):
    return service.update_course(ctx, course_id, body)


@router.get("/enrollments", response_model=list[EnrollmentOut], tags=["enrollments"])
def list_enrollments(learner_id: uuid.UUID | None = None,
                     status: str | None = Query(None, pattern="^(active|completed|cancelled)$"),
                     ctx: Context = Depends(get_ctx)):
    return [EnrollmentOut.build(e) for e in service.list_enrollments(ctx, learner_id=learner_id, status=status)]


@router.post("/enrollments", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED, tags=["enrollments"])
def enroll(body: EnrollmentCreate, ctx: Context = Depends(get_ctx)):
    return EnrollmentOut.build(service.enroll(ctx, body))


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentOut, tags=["enrollments"])
def get_enrollment(enrollment_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return EnrollmentOut.build(service.get_enrollment(ctx, enrollment_id))


@router.post("/enrollments/{enrollment_id}/cancel", response_model=EnrollmentOut, tags=["enrollments"])
def cancel_enrollment(enrollment_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return EnrollmentOut.build(service.cancel_enrollment(ctx, enrollment_id))
