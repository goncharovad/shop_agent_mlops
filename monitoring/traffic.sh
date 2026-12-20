#!/bin/bash
URL="${1:-http://localhost:8000}"
while IFS= read -r question; do
  code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$URL/ask" \
         -H "Content-Type: application/json" -d "{\"question\": \"$question\"}")
  echo "$code  $question"
done < monitoring/questions.txt