"""HTTP layer: parse -> call service -> serialize. No business rules here."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, Query, status

from app.core.context import Context
from app.core.deps import get_ctx
from app.core.schemas import ERROR_RESPONSES, Page
from app.modules.enquiries import service
from app.modules.enquiries.schemas import (
    BookTrialIn,
    BookTrialOut,
    ConvertEnquiryIn,
    DocumentOut,
    DocumentUpdateIn,
    EnquiryConvertOut,
    EnquiryCreate,
    EnquiryMergeIn,
    EnquiryOut,
    EnquiryUpdate,
    TransitionStatusIn,
)
from app.modules.lessons.schemas import LessonOut

router = APIRouter(prefix="/enquiries", tags=["enquiries"], responses=ERROR_RESPONSES)


@router.get("", response_model=Page[EnquiryOut])
def list_enquiries(
    status_filter: str | None = Query(None, alias="status"),
    source: str | None = None,
    q: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    ctx: Context = Depends(get_ctx),
):
    rows, total = service.list_enquiries(ctx, status=status_filter, source=source, q=q, limit=limit, offset=offset)
    return Page(items=[EnquiryOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=EnquiryOut, status_code=status.HTTP_201_CREATED)
def create_enquiry(body: EnquiryCreate, ctx: Context = Depends(get_ctx)):
    return service.create_enquiry(ctx, body)


@router.get("/{enquiry_id}", response_model=EnquiryOut)
def get_enquiry(enquiry_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.get_enquiry(ctx, enquiry_id)


@router.patch("/{enquiry_id}", response_model=EnquiryOut)
def update_enquiry(enquiry_id: uuid.UUID, body: EnquiryUpdate, ctx: Context = Depends(get_ctx)):
    return service.update_enquiry(ctx, enquiry_id, body)


@router.post("/{enquiry_id}/merge", response_model=EnquiryOut)
def merge_enquiry(enquiry_id: uuid.UUID, body: EnquiryMergeIn, ctx: Context = Depends(get_ctx)):
    return service.merge_enquiry(ctx, enquiry_id, body)


@router.post("/{enquiry_id}/transition", response_model=EnquiryOut)
def transition_status(enquiry_id: uuid.UUID, body: TransitionStatusIn, ctx: Context = Depends(get_ctx)):
    return service.transition_status(ctx, enquiry_id, body)


@router.post("/{enquiry_id}/book-trial", response_model=BookTrialOut)
def book_trial(enquiry_id: uuid.UUID, body: BookTrialIn, ctx: Context = Depends(get_ctx)):
    enquiry, lesson, note = service.book_trial(ctx, enquiry_id, body)
    return BookTrialOut(
        enquiry=EnquiryOut.model_validate(enquiry),
        lesson=LessonOut.build(lesson, ctx.now, note=note),
    )


@router.post("/{enquiry_id}/convert", response_model=EnquiryConvertOut)
def convert_to_learner(
    enquiry_id: uuid.UUID,
    body: ConvertEnquiryIn = Body(default_factory=ConvertEnquiryIn),
    ctx: Context = Depends(get_ctx),
):
    enquiry, learner, enrollment, created_learner, created_enrollment, docs, login_email, temp_password = (
        service.convert_to_learner(ctx, enquiry_id, body)
    )
    return EnquiryConvertOut(
        enquiry=EnquiryOut.model_validate(enquiry),
        learner_id=learner.id,
        enrollment_id=enrollment.id,
        created_learner=created_learner,
        created_enrollment=created_enrollment,
        documents=[DocumentOut.model_validate(d) for d in docs],
        login_email=login_email,
        temp_password=temp_password,
    )


@router.get("/learners/{learner_id}/documents", response_model=list[DocumentOut])
def list_learner_documents(learner_id: uuid.UUID, ctx: Context = Depends(get_ctx)):
    return service.list_learner_documents(ctx, learner_id)


@router.patch("/learners/{learner_id}/documents/{doc_type}", response_model=DocumentOut)
def update_learner_document(
    learner_id: uuid.UUID,
    doc_type: str,
    body: DocumentUpdateIn,
    ctx: Context = Depends(get_ctx),
):
    return service.update_learner_document(ctx, learner_id, doc_type, body)
