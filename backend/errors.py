"""Public error responses exclude caller values, internal queries and driver messages."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException

from etl.utils.exceptions import DatabaseError
from etl.utils.logger import get_logger


class Problem(BaseModel):
    code: str
    message: str
    fields: list[str] = Field(default_factory=list)


_MESSAGES = {
    401: ("unauthorized", "Giriş bilgileri veya oturum geçersiz."),
    403: ("forbidden", "Bu işleme izin verilmiyor."),
    409: ("account_conflict", "Kullanıcı adı veya e-posta kullanımda."),
    429: ("too_many_attempts", "Çok fazla deneme yapıldı. Biraz bekleyin."),
    404: ("not_found", "Kayıt veya adres bulunamadı."),
    405: ("method_not_allowed", "Bu HTTP yöntemi desteklenmiyor."),
    422: ("invalid_request", "İstek parametrelerini kontrol edin."),
    500: ("internal_error", "Katalog yanıtı hazırlanamadı."),
    503: ("database_unavailable", "Veritabanına şu an erişilemiyor."),
}
RESPONSES = {code: {"model": Problem, "description": msg}
             for code, (_, msg) in _MESSAGES.items() if code in {404, 422, 500, 503}}


def problem_response(status: int, fields: list[str] | None = None, headers: dict | None = None) -> JSONResponse:
    code, message = _MESSAGES.get(status, ("http_error", "İstek tamamlanamadı."))
    data = Problem(code=code, message=message, fields=fields or [])
    return JSONResponse(data.model_dump(), status_code=status, headers=headers)


def register_errors(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return problem_response(exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = set()
        for issue in exc.errors():
            loc = issue["loc"]
            if issue["type"] == "extra_forbidden":
                fields.add("query")
            elif len(loc) >= 2 and loc[0] in ("query", "path"):
                fields.add(str(loc[1]))
        return problem_response(422, sorted(fields))

    @app.exception_handler(DatabaseError)
    @app.exception_handler(PyMongoError)
    async def unavailable(request: Request, exc: Exception) -> JSONResponse:
        get_logger(__name__).warning("Backend database error %s", type(exc).__name__)
        return problem_response(503, headers={"Retry-After": "5"})

    @app.exception_handler(ValidationError)
    @app.exception_handler(ResponseValidationError)
    @app.exception_handler(Exception)
    async def internal(request: Request, exc: Exception) -> JSONResponse:
        get_logger(__name__).error("Backend response error %s", type(exc).__name__)
        return problem_response(500)
