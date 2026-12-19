"""Application factory. Routers come from the module registry; core never names a module."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core import registry
from app.core.api import router as core_router
from app.core.config import settings
from app.core.errors import DomainError, translate_integrity_error

API_PREFIX = "/api/v1"
log = logging.getLogger("firstgear")


def _error(status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse(status_code=status,
                        content={"error": {"code": code, "message": message, "details": details or {}}})


def create_app() -> FastAPI:
    mods = registry.load_modules()
    app = FastAPI(title="FirstGear API", version="1.0.0",
                  description="Driving school management — framework core, scheduling engine and "
                              "domain modules. All errors are `{error: {code, message, details}}`.",
                  openapi_url=f"{API_PREFIX}/openapi.json", docs_url=f"{API_PREFIX}/docs")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    app.include_router(core_router, prefix=API_PREFIX)
    for m in mods:
        if m.router is not None:
            app.include_router(m.router, prefix=API_PREFIX)

    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, exc: IntegrityError):
        err = translate_integrity_error(exc)
        return JSONResponse(status_code=err.status_code, content=err.to_dict())

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = {"errors": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]}
        return _error(422, "VALIDATION_ERROR", "Request validation failed.", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 401: "AUTH_REQUIRED"}.get(exc.status_code, "HTTP_ERROR")
        return _error(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error", exc_info=exc)
        return _error(500, "INTERNAL_ERROR", "Unexpected server error.")

    return app


app = create_app()
