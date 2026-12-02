#!/usr/bin/env bash
# Roteiro de verificação da API (Etapa 3). Requer curl e python no PATH.
set -euo pipefail
API="${API:-http://localhost:8000}"
SAMPLE="02_nf_ok_acima_limite.pdf"

echo "1) reset"
curl -fsS -X POST "$API/api/dev/reset" >/dev/null

echo "2) enviar exemplo 02"
RESP=$(curl -fsS -X POST "$API/api/samples/$SAMPLE/submit")
ID=$(printf '%s' "$RESP" | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')
echo "   invoice_id=$ID"

wait_status() {
  local wanted="$1"
  for _ in $(seq 1 60); do
    local current
    current=$(curl -fsS "$API/api/invoices/$ID" | python -c 'import json,sys; print(json.load(sys.stdin)["status"])')
    if [ "$current" = "$wanted" ]; then return 0; fi
    sleep 0.5
  done
  echo "   TIMEOUT esperando $wanted" >&2
  return 1
}

echo "3) esperar WAITING_APPROVAL"
wait_status WAITING_APPROVAL

echo "4) decisão como operadora deve dar 403"
CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST \
  -H 'X-User-Role: operator' -H 'Content-Type: application/json' \
  -d '{"action":"approve"}' "$API/api/admin/invoices/$ID/decision")
[ "$CODE" = "403" ] || { echo "   esperado 403, veio $CODE" >&2; exit 1; }

echo "5) aprovar como gestor"
curl -fsS -X POST -H 'X-User-Name: Bruno' -H 'X-User-Role: manager' -H 'Content-Type: application/json' \
  -d '{"action":"approve","comment":"Aprovado no smoke test"}' \
  "$API/api/admin/invoices/$ID/decision" >/dev/null

echo "6) esperar SCHEDULED"
wait_status SCHEDULED

echo "7) reenviar o mesmo PDF deve dar 409"
CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$API/api/samples/$SAMPLE/submit")
[ "$CODE" = "409" ] || { echo "   esperado 409, veio $CODE" >&2; exit 1; }

echo "8) arquivo que não é PDF deve dar 400"
CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST -F 'file=@../AGENTS.md;filename=nao.pdf' "$API/api/invoices")
[ "$CODE" = "400" ] || { echo "   esperado 400, veio $CODE" >&2; exit 1; }

echo "SMOKE OK"
