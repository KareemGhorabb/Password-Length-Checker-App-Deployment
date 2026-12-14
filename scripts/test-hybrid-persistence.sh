#!/usr/bin/env bash
# HYBRID MODEL - proves "data is still present after the application Pods are deleted".
# Run on the host. Writes N checks through the app, deletes ALL app Pods,
# waits for Kubernetes to recreate them, and confirms the counter did not drop.
# Also confirms the rows really live on the VM (optional, if VM_IP + DB_PASSWORD are given).

set -euo pipefail
N="${N:-5}"
URL="${URL:-$(minikube service securecheck-service --url | head -n1)}"
total() { curl -fsS "$URL/api/stats" | python3 -c 'import sys,json; print(json.load(sys.stdin)["totals"]["total_checks"])'; }
say()   { printf '\n=== %s\n' "$*"; }

say "1. Total before: $(total)"
BEFORE=$(total)

say "2. Recording $N anonymous checks through the app on Kubernetes"
for i in $(seq 1 "$N"); do
    curl -fsS -X POST "$URL/api/checks" -H 'Content-Type: application/json' -d '{"category":"strong"}' >/dev/null
done
AFTER_WRITE=$(total); echo "Total now: $AFTER_WRITE (expected $((BEFORE+N)))"
[ "$AFTER_WRITE" -eq $((BEFORE+N)) ] || { echo "FAIL: writes not visible"; exit 1; }

say "3. Deleting ALL application Pods"
kubectl get pods -l app=securecheck-app
kubectl delete pod -l app=securecheck-app --wait=true
kubectl rollout status deployment/securecheck-app --timeout=180s
kubectl get pods -l app=securecheck-app

say "4. Waiting for the service to answer again"
for i in $(seq 1 30); do curl -fsS "$URL/api/health" >/dev/null 2>&1 && break; sleep 2; done

AFTER_DELETE=$(total)
say "5. Total after Pod deletion: $AFTER_DELETE (expected $AFTER_WRITE)"
if [ "$AFTER_DELETE" -eq "$AFTER_WRITE" ]; then
    echo "PASS: data survived. The database is outside the Pods, on the virtual machine."
else
    echo "FAIL: data changed."; exit 1
fi

if [ -n "${VM_IP:-}" ] && [ -n "${DB_PASSWORD:-}" ] && command -v mysql >/dev/null; then
    say "6. Same data read directly from the VM's MySQL"
    MYSQL_PWD="$DB_PASSWORD" mysql -h "$VM_IP" -u "${DB_USER:-securecheck_user}" securecheck \
        -e "SELECT stat_date, weak_count, medium_count, strong_count FROM daily_strength_stats ORDER BY stat_date DESC LIMIT 3;"
else
    echo; echo "(Optional) on the VM:  sudo mysql -e 'SELECT * FROM securecheck.daily_strength_stats;'"
fi
