#!/bin/sh
# Smoke test against a running server: ./scripts/smoke.sh http://localhost:8000   Owner: M3.
set -e
BASE="${1:-http://localhost:8000}"
echo "healthz:"; curl -fsS "$BASE/healthz/"; echo
for path in /login/ /register/; do
  code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE$path"); echo "$path -> $code"; [ "$code" = "200" ]
done
code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/catalogue/"); echo "/catalogue/ (anonymous) -> $code"; [ "$code" = "302" ]
code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/api/catalog/cart/"); echo "/api/catalog/cart/ (anonymous) -> $code"; [ "$code" = "401" ]
echo "smoke OK"
