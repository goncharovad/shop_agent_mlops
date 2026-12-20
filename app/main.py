"""HTTP-сервис агента поддержки магазина онлайн курсов"""
import logging
from time import perf_counter
from uuid import uuid4
from urllib.error import URLError
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from agent.database import fresh_db
from agent.llm import LLM_MODE, MODEL, PROMPT_VERSION
from agent.loop import run_agent
from agent.prompts import PROMPTS_DIR
from pipeline.common import ROOT
from pipeline.prepare import file_hash

LOG_FILE = ROOT / "logs" / "service.log"
LOG_FILE.parent.mkdir(exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler(LOG_FILE, encoding="utf-8")])
log = logging.getLogger("shop_agent_service")
MODEL_NAME = MODEL if LLM_MODE == "real" else "fake"
PROMPT_SHA256 = file_hash(PROMPTS_DIR / f"{PROMPT_VERSION}.txt")
app = FastAPI(title="Агент поддержки магазина онлайн-курсов", version="1.0.0")


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)

    @field_validator("question")
    @classmethod
    def question_has_words(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Вопрос не может состоять только из пробелов")
        return value


class AskResponse(BaseModel):
    answer: str
    prompt_version: str
    model: str
    llm_mode: str
    request_id: str
    processing_ms: float
    steps: int
    tokens_in: int
    tokens_out: int

@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError):
    #некорректный ввод тоже попадает в журнал со своим request_id, модель не вызывается
    request_id = uuid4().hex[:8]
    log.info("request_id=%s status=invalid prompt=%s mode=%s path=%s",
             request_id, PROMPT_VERSION, LLM_MODE, request.url.path)
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(error.errors()), "request_id": request_id})

@app.get("/health")
def health() -> dict[str, str]:
    #проверка что сервис живой, без проверки LLM_MODE и PROMPT_VERSION
    return {"status": "ok", "llm_mode": LLM_MODE}


@app.get("/version")
def version() -> dict[str, str]:
    #информация о версии промпта и модели, без проверки LLM_MODE и PROMPT_VERSION
    return {"prompt_version": PROMPT_VERSION, "prompt_sha256": PROMPT_SHA256, "model": MODEL_NAME, "llm_mode": LLM_MODE}


@app.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest):
    started = perf_counter()
    request_id = uuid4().hex[:8]
    try:
        result = run_agent(fresh_db(), payload.question, trace_name=f"api_{request_id}", verbose=False)
    except (URLError, TimeoutError) as error:
        #возвращаем 503 при проблемах с сетью или таймаутом
        processing_ms = round((perf_counter() - started) * 1000, 2)
        log.warning("request_id=%s status=error prompt=%s mode=%s error=%s processing_ms=%.2f",
                    request_id, PROMPT_VERSION, LLM_MODE, type(error).__name__, processing_ms)
        return JSONResponse(status_code=503, content={
            "detail": "Модель временно недоступна, попробуйте позже или напишите на support@example.com",
            "request_id": request_id,
        })
    processing_ms = round((perf_counter() - started) * 1000, 2)
    log.info(
        "request_id=%s status=ok prompt=%s mode=%s steps=%s tokens=%s processing_ms=%.2f",
        request_id, PROMPT_VERSION, LLM_MODE, result["steps"],
        result["tokens_in"] + result["tokens_out"], processing_ms,
    )
    return AskResponse(
        answer=result["answer"],
        prompt_version=PROMPT_VERSION,
        model=MODEL_NAME,
        llm_mode=LLM_MODE,
        request_id=request_id,
        processing_ms=processing_ms,
        steps=result["steps"],
        tokens_in=result["tokens_in"],
        tokens_out=result["tokens_out"],
    )