# Выпуск и откат версий

## Какая версия сейчас выпущена

| | Значение |
|---|---|
| Версия промпта | v2 (`prompts/v2.txt`, sha256 `c6c4267410fd`) |
| Модель | qwen3.6-27b, temperature 0.3 |
| Quality gate | пройден: pass_rate 0.981, критических 0 (порог 0.9 и 0) |
| MLflow run | `6b1aaf02f2f34452be6971e9255bb6ed` (запуск Airflow `manual__2026-12-19T12:22:58`) |
| Registry | `shop_agent_prompt` версия 2, алиас `production` |
| Docker-образ | `shop-agent:acb817d` (тег = коммит, из которого собран образ) |
| Запись о выпуске | `artifacts/release.json` |

## Как выпускается версия

1. Pipeline: `prepare → evaluate → validate → publish` (вручную или DAG `shop_agent_pipeline` в Airflow)
2. `validate` блокирует версию ниже порога, тогда `publish` не запускается
3. `publish` пишет `artifacts/release.json` и регистрирует промпт в Registry с алиасом `production`
4. Сборка и запуск сервиса с выпущенной версией, затем smoke-test:

```bash
TAG=$(git rev-parse --short HEAD)
docker build -t shop-agent:$TAG .
docker run -d --name shop-agent -p 8000:8000 --env-file .env -e PROMPT_VERSION=v2 shop-agent:$TAG
./smoke_test.sh
```

## Когда откатываться

Если сигналы из журнала мониторинга выдают:
-  долю ответов 503 выше порога
- рост времени ответа
- жалобы на утечку или неверные ответы
- провал повторного eval на свежих данных.
Пороги подробно описаны в разделе мониторинга README

## Как откатиться

### Способ 1. Переключить версию промпта (основной)

Образ один и тот же, в нем лежат обе версии промпта, меняется только переменная окружения:

```bash
docker rm -f shop-agent
docker run -d --name shop-agent -p 8000:8000 --env-file .env -e PROMPT_VERSION=v1 shop-agent:3158dd5
./smoke_test.sh
curl -s localhost:8000/version   #должно быть "prompt_version":"v1"
```

Возврат на v2 той же командой с `-e PROMPT_VERSION=v2`

### Способ 2. Запустить предыдущий образ (описан, не демонстрировался)

Если проблема в коде сервиса, а не в промпте, запускается образ с тегом предыдущего коммита:

```bash
git checkout <предыдущий коммит> && docker build -t shop-agent:<предыдущий коммит> . && git checkout main
docker rm -f shop-agent
docker run -d --name shop-agent -p 8000:8000 --env-file .env shop-agent:<предыдущий коммит>
./smoke_test.sh
```

### Способ 3. Алиас в Registry

Алиас `production` переводится на предыдущую проверенную версию промпта, так в MLflow видно какая версия сейчас считается рабочей:

```python
import mlflow
mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.genai.set_prompt_alias("shop_agent_prompt", alias="production", version=1)
```

## Важная оговорка про v1

v1 на данный момент единственная предыдущая версия промпта, но quality gate она не прошла (pass_rate 0.889, 3 утечки чужих данных). Поэтому откат на v1 — аварийная мера на время исправления v2 (например, если v2 начал массово падать), а не штатное решение.
Штатный откат — на предыдущую версию, прошедшую gate: в Registry это `shop_agent_prompt/1`
(тот же текст v2 из прогона 18.12, run `b644ad79a7ae4e429668cb67a7117546`)

## Подтверждение

`artifacts/rollback_demo.txt` — демонстрация 20.12.2026 на настоящей модели:
с v2 откат на v1, потом возврат на v2, после каждого переключения smoke-test пройден и `/version` показывает нужную версию; затем алиас `production` 2 → 1 → 2
