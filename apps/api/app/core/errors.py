"""RFC 9457 problem+json errors. Business code raises AppError subclasses."""

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = structlog.get_logger()

_TITLES = {
    400: "Requête invalide",
    401: "Authentification requise",
    403: "Action non autorisée",
    404: "Ressource introuvable",
    409: "Conflit",
    410: "Ressource expirée",
    413: "Fichier trop volumineux",
    415: "Type de fichier non supporté",
    422: "Données invalides",
    423: "Compte temporairement verrouillé",
    429: "Trop de requêtes",
    500: "Erreur interne",
    502: "Service externe indisponible",
    503: "Service indisponible",
}


class AppError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        detail: str | None = None,
        *,
        errors: list[dict[str, str]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = errors
        self.headers = headers


def not_found(detail: str | None = None) -> AppError:
    """Out-of-tenant / unassigned / missing resources all look identical (no 403 leak)."""
    return AppError(404, "resource_not_found", detail)


def forbidden(code: str = "permission_denied", detail: str | None = None) -> AppError:
    return AppError(403, code, detail)


def _problem(
    request: Request,
    status: int,
    code: str,
    detail: str | None,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://lingua.app/errors/{code}",
        "title": _TITLES.get(status, "Erreur"),
        "status": status,
        "code": code,
        "instance": request.url.path,
        "request_id": getattr(request.state, "request_id", None),
    }
    if detail:
        body["detail"] = detail
    if errors:
        body["errors"] = errors
    return JSONResponse(
        body, status_code=status, media_type="application/problem+json", headers=headers
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return _problem(request, exc.status, exc.code, exc.detail, exc.errors, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(p) for p in e.get("loc", ())[1:]),
                "code": str(e.get("type", "invalid")),
                "message": str(e.get("msg", "")),
            }
            for e in exc.errors()
        ]
        return _problem(request, 422, "validation_error", None, errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "resource_not_found" if exc.status_code == 404 else "http_error"
        return _problem(request, exc.status_code, code, None)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=request.url.path)
        return _problem(request, 500, "internal_error", None)
