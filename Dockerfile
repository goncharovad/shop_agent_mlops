# Образ сервиса агента поддержки: только то, что нужно для /ask, без MLflow и Airflow
FROM python:3.13-slim

WORKDIR /app

COPY requirements-service.txt .
RUN pip install --no-cache-dir -r requirements-service.txt

COPY agent/ agent/
COPY app/ app/
COPY pipeline/ pipeline/
COPY prompts/ prompts/
COPY shop/ shop/

ENV PROMPT_VERSION=v2 \
    LLM_MODE=real \
    PYTHONUNBUFFERED=1

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
