from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.shared.errors import (
    AccessDenied,
    AuthenticationRequired,
    Conflict,
    DependencyUnavailable,
    InvalidInput,
    RateLimitExceeded,
    ResourceNotFound,
)


def install_error_handlers(app: FastAPI) -> None:
    codes: dict[type[Exception], int] = {
        AuthenticationRequired: 401,
        AccessDenied: 403,
        ResourceNotFound: 404,
        Conflict: 409,
        InvalidInput: 422,
        DependencyUnavailable: 503,
        RateLimitExceeded: 429,
    }

    async def domain_error(_: Request, error: Exception) -> JSONResponse:
        code = codes[type(error)]
        headers = {"Cache-Control": "no-store"}
        if code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        if isinstance(error, RateLimitExceeded):
            headers["Retry-After"] = str(error.retry_after)
        return JSONResponse(status_code=code, content={"detail": str(error)}, headers=headers)

    async def database_error(_: Request, error: Exception) -> JSONResponse:
        conflict = isinstance(error, IntegrityError)
        return JSONResponse(
            status_code=409 if conflict else 503,
            content={
                "detail": "La operación entra en conflicto con los datos existentes."
                if conflict
                else "El servicio de datos no está disponible."
            },
            headers={"Cache-Control": "no-store"},
        )

    for exception in codes:
        app.add_exception_handler(exception, domain_error)
    app.add_exception_handler(SQLAlchemyError, database_error)

    async def validation_error(_: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, RequestValidationError)
        # Pydantic errors can otherwise echo whole bodies or supplied credentials.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {key: issue[key] for key in ("type", "loc", "msg")} for issue in error.errors()
                ]
            },
            headers={"Cache-Control": "no-store"},
        )

    async def unexpected_error(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": "No se ha podido completar la operación."},
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
            },
        )

    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(Exception, unexpected_error)
