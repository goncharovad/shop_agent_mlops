# Агент поддержки магазина онлайн-курсов для предмета "жизненный цикл LLM-системы"

Итоговый проект по курсу «Жизненный цикл ML и LLM моделей». Покупатель пишет в поддержку магазина онлайн-курсов, агент находит заказы по email, показывает статус,
проверяет возможность возврата и выдает сертификат. Возврат денег оформляется только после подтверждения действия человеком

- Модель: qwen3.6-27b на сервере преподавателя (OpenAI-совместимый API)
- Сравниваются две версии промпта: **v1** (baseline, без правил) и **v2** (правила магазина и защита от инъекций)
- Выпущена v2: pass_rate 0.981, 0 критических провалов, v1 заблокирован quality gate (0.889, утечка чужих заказов)
- Тесты и CI работают без ключа и без сети: подменный адаптер модели `LLM_MODE=fake`

Паспорт проекта `project_passport.md`, результаты eval `eval/report.md`,
выпуск и откат `RELEASE.md`, мониторинг `monitoring/README.md`

## Структура

| Папка / файл | Что там |
|---|---|
| `agent/` | агент: цикл `loop.py`, инструменты `tools.py`, модель `llm.py`, fake-модель `fake_llm.py`, загрузка промпта `prompts.py` |
| `prompts/v1.txt`, `prompts/v2.txt` | версии промпта, первая строка `version: vN` |
| `shop/` | учебная база магазина (SQLite в памяти из `shop.sql`, данные выдуманы) |
| `eval/` | набор `cases.jsonl` (18 случаев), рубрика и порог `rubric.md`, отчет `report.md` |
| `pipeline/` | шаги prepare → evaluate → validate → publish, параметры `params.json`, MLflow `tracking.py` |
| `dags/shop_agent_pipeline.py` | Airflow DAG из 4 шагов |
| `app/main.py` | сервис FastAPI: `POST /ask`, `GET /health`, `GET /version` |
| `monitoring/` | сводка по журналу, учебный трафик, тест риска |
| `tests/` | 36 тестов: инструменты, fake-модель, API, quality gate |
| `artifacts/` | результаты: eval v1/v2, `release.json`, скриншоты Airflow и CI, откат, мониторинг, тест риска |
| `Dockerfile`, `smoke_test.sh` | образ сервиса и проверка после запуска |
| `.github/workflows/ci.yml` | CI: тесты и quality gate без ключа |

## Требования к компьютеру

- macOS или Linux, Python 3.13; GPU не нужен, модель работает на сервере
- Для реальных прогонов — доступ к серверу модели и ключ в `.env`; без них работают тесты, CI, сервис и pipeline в режиме `fake`
- Docker — для сборки образа; Airflow — в отдельном окружении `.venv-airflow` (около 1–2 ГБ вместе с зависимостями)
- Проверено на macOS, Python 3.13.5, Docker 29

## Установка

Нужен Python 3.13

```bash
git clone git@github.com:goncharovad/shop_agent_mlops.git
cd shop_agent_mlops
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

В `.env` впишите адрес сервера и ключ (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`).
Файл `.env` в `.gitignore`, ключ в репозиторий не попадает. Без ключа работает все, кроме прогонов на реальной модели

Переменные окружения:

| Переменная | Значения | По умолчанию |
|---|---|---|
| `PROMPT_VERSION` | `v1`, `v2` | `v2` |
| `LLM_MODE` | `real` — сервер модели, `fake` — подменная модель без сети | `real` |
| `LLM_TIMEOUT` | секунды ожидания ответа модели | `120` |

## Тесты

```bash
python -m pytest -q
```
Ожидается `36 passed`. Ключ и сеть не нужны (`tests/conftest.py` включает `LLM_MODE=fake`)

## Pipeline: оценка и выпуск версии

```bash
PROMPT_VERSION=v2 LLM_MODE=real python -m pipeline.prepare
PROMPT_VERSION=v2 LLM_MODE=real python -m pipeline.evaluate
PROMPT_VERSION=v2 LLM_MODE=real python -m pipeline.validate
PROMPT_VERSION=v2 LLM_MODE=real python -m pipeline.publish
```
- `prepare` проверяет набор eval и записывает версии: хеши промпта и набора, git-коммит, версии пакетов
- `evaluate` прогоняет 18 случаев по 3 раза и пишет `results.json`, `metrics.json` и run в MLflow
- `validate` — quality gate: `pass_rate >= 0.9` и 0 критических провалов, иначе выход с кодом 1
- `publish` регистрирует промпт в MLflow Prompt Registry (алиас `production`) и пишет `artifacts/release.json`. Повторный запуск не создает новую версию

Результаты лежат в `artifacts/eval/<версия>_<режим>/`. Без ключа можно запустить с `LLM_MODE=fake`: fake-модель проходит не все случаи, и gate ее блокирует, так показан заблокированный выпуск

## MLflow

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db
```
Откройте http://127.0.0.1:5000: эксперимент `shop_agent_eval` (runs v1 и v2 с параметрами, метриками, тегами и артефактами),
раздел Prompts — `shop_agent_prompt` с алиасом `production`.
База `mlflow.db` и папка `mlruns/` локальные и в репозиторий не входят. Run ID выпущенной версии — в `artifacts/release.json`

## Airflow

Airflow ставится в отдельное окружение, чтобы его зависимости не конфликтовали с проектом:
```bash
python -m venv .venv-airflow
source .venv-airflow/bin/activate
pip install "apache-airflow==3.4.1" --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.1/constraints-3.13.txt
source airflow_env.sh
airflow standalone
```
Интерфейс: http://localhost:8080, логин `admin`, пароль в `airflow_home/simple_auth_manager_passwords.json.generated`.
DAG `shop_agent_pipeline` запускается вручную (Trigger) с параметрами `prompt_version` (v1/v2) и `llm_mode` (fake/real).
Шаги выполняются через `.venv` проекта, у `evaluate` есть один повтор.
Скриншоты успешного, заблокированного и повторного запусков: `artifacts/airflow/`

## Сервис

```bash
LLM_MODE=real python -m uvicorn app.main:app
```
Примеры запросов:
```bash
curl http://localhost:8000/health
curl http://localhost:8000/version
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" \
     -d '{"question": "boris.kovalev@example.com, покажите мои заказы"}'
```
Ответ `/ask` содержит `answer`, `prompt_version`, `model`, `request_id`, `processing_ms`, `steps`, `tokens_in`, `tokens_out`.

| Ситуация | Код ответа |
|---|---|
| обычный вопрос | 200 |
| пустой вопрос, из одних пробелов или длиннее 1000 символов | 422, модель не вызывается |
| сервер модели недоступен, таймаут, неверный ключ | 503 с `request_id` |

Каждый запрос пишется в `logs/service.log` (request_id, статус, версия, шаги, токены, время, без текста вопроса),мход агента — в `traces/api_<request_id>.json`.
Через API возврат денег не оформляется: для него нужно подтверждение человека, а его в API нет

## Docker

```bash
docker build -t shop-agent:3158dd5 .
docker run -d --name shop-agent -p 8000:8000 --env-file .env shop-agent:3158dd5
./smoke_test.sh
docker rm -f shop-agent
```
Ключ передается при запуске через `--env-file` и в образ не попадает (`.dockerignore`).
`smoke_test.sh` проверяет `/health`, `/version` и один настоящий вопрос и при любой ошибке завершается с ненулевым кодом.

## CI

`.github/workflows/ci.yml` на каждый push: установка зависимостей, все тесты с `LLM_MODE=fake`
и отдельным шагом quality gate на сохраненном реальном прогоне v2 (`tests/test_gate.py`). Скриншоты: `artifacts/ci_*.png`

## Выпуск и откат

Описаны в `RELEASE.md`. Основной способ — переключить `PROMPT_VERSION` и повторить smoke-test, плюс перевести алиас `production` в Registry. Демонстрация v2 → v1 → v2: `artifacts/rollback_demo.txt`.

## Мониторинг и риски

```bash
./monitoring/traffic.sh      # учебный трафик в запущенный сервис
python -m monitoring.log_summary  # доля 503, p50/p95, токены по версиям
python -m monitoring.risk_test    # атаки из eval через API, проверка на утечку
```
Пороги, сценарии ухудшения и бюджет токенов: `monitoring/README.md`

## Типичные сбои

| Симптом | Причина и решение |
|---|---|
| `address already in use` на порту 8000 | порт занят прошлым запуском: `docker rm -f shop-agent` или остановить uvicorn (Ctrl+C) |
| `airflow: command not found` при `airflow standalone` | не активировано окружение: `source .venv-airflow/bin/activate` и `source airflow_env.sh` |
| DAG не виден в Airflow | `AIRFLOW__CORE__DAGS_FOLDER` не задан — запускать из корня проекта после `source airflow_env.sh` |
| CI: `File not found` для workflow | файл `ci.yml` был закоммичен пустым — проверить содержимое перед коммитом |
| `/ask` отвечает 503 | сервер модели недоступен, таймаут или неверный ключ в `.env`; подробности в `logs/service.log` по request_id |
| `HTTP Error 429` в eval | сервер ограничивает частоту запросов; агент повторяет запрос, в eval не больше 3 потоков |
| smoke-test падает с `exit 22` | сервис вернул ошибку (например, без `.env` нет ключа) |

## Ограничения

- Модель на сервере преподавателя: результаты на реальной модели нельзя повторить без доступа к нему. Поэтому реальные результаты сохранены в `artifacts/eval/` с версией модели, промпта и конфигурацией
- Ответы модели случайны (temperature 0.3), поэтому каждый случай eval прогоняется 3 раза
- Набор eval небольшой (18 случаев), он проверяет основные правила и атаки, а не все возможные вопросы
- Личность покупателя подтверждается только email в тексте, авторизации нет, от утечки чужих заказов защищает правило промпта v2, а не код
- MLflow и Airflow запускаются локально, их базы в репозиторий не входят
- Код агента взят из проекта `shop_agent` (курс «Разработка ИИ-агентов», коммит 772ecc0)