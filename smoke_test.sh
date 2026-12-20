#!/bin/bash
# Smoke-test сервиса: /health, /version и один вопрос к /ask, при любой ошибке код выхода не 0
set -e
URL="${1:-http://localhost:8000}"
curl -fsS "$URL/health"; echo
curl -fsS "$URL/version"; echo
curl -fsS -X POST "$URL/ask" -H "Content-Type: application/json" \
     -d '{"question": "boris.kovalev@example.com, покажите мои заказы"}'; echo
echo "smoke-test пройден: $URL"
