#!/usr/bin/env bash
# HYBRID MODEL - run this ON THE HOST (the machine running minikube).
#   Database  -> Stage 1 virtual machine (MySQL)
#   App       -> Stage 2 container image, run as a Stage 3 Kubernetes Deployment
#
# Usage:  VM_IP=192.168.56.101 DB_PASSWORD='same-as-on-vm' ./scripts/deploy-hybrid.sh
# Optional: SKIP_IMAGE=1 (image already inside minikube), CLEAN_INCLUSTER_DB=1 (default: remove
#           the in-cluster MySQL from Stage 3 so the name 'securecheck-db' points to the VM).

set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

VM_IP="${VM_IP:-}"
DB_USER="${DB_USER:-securecheck_user}"
DB_PASSWORD="${DB_PASSWORD:-change_me_to_a_strong_password}"
IMAGE="${IMAGE:-securecheck-app:latest}"
CLEAN_INCLUSTER_DB="${CLEAN_INCLUSTER_DB:-1}"

log()  { printf '[hybrid] %s\n' "$*"; }
fail() { printf '[hybrid] ERROR: %s\n' "$*" >&2; exit 1; }

[ -n "$VM_IP" ] || fail "Set VM_IP, e.g.  VM_IP=192.168.56.101 $0"
[[ "$VM_IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "VM_IP must be an IPv4 address (got '$VM_IP')"
command -v kubectl  >/dev/null || fail "kubectl not found"
command -v minikube >/dev/null || fail "minikube not found"
minikube status >/dev/null 2>&1 || { log "Starting minikube..."; minikube start; }

# 1. Remove the Stage 3 in-cluster database (otherwise Service/Endpoints names clash)
if [ "$CLEAN_INCLUSTER_DB" = "1" ]; then
    log "Removing in-cluster MySQL objects (kept in k8s/ for Stage 3, not used in the hybrid)"
    kubectl delete deployment/securecheck-db service/securecheck-db --ignore-not-found
    # NOTE: the PVC is left in place on purpose; delete manually if you want: kubectl delete pvc securecheck-mysql-pvc
fi

# 2. Make the image available inside minikube
if [ "${SKIP_IMAGE:-0}" != "1" ]; then
    if docker image inspect "$IMAGE" >/dev/null 2>&1; then
        log "Loading local Docker image $IMAGE into minikube"
        minikube image load "$IMAGE"
    else
        log "Building $IMAGE inside minikube"
        minikube image build -t "$IMAGE" .
    fi
fi

# 3. Connectivity pre-check from INSIDE the cluster network (fails early with a clear message)
log "Checking that the cluster can reach ${VM_IP}:3306 ..."
if ! minikube ssh -- "timeout 5 bash -c '</dev/tcp/${VM_IP}/3306'" 2>/dev/null; then
    fail "minikube cannot reach ${VM_IP}:3306. Check: VM network mode (bridged / host-only), 'hybrid-vm-db-setup.sh' was run, firewall. See HYBRID_GUIDE.md section 7."
fi
log "Reachable."

# 4. Config + credentials (password comes from the environment, never from git)
kubectl apply -f k8s/configmap.yaml
kubectl create secret generic securecheck-secrets \
    --from-literal=DB_USER="$DB_USER" --from-literal=DB_PASSWORD="$DB_PASSWORD" \
    --dry-run=client -o yaml | kubectl apply -f -

# 5. Service + Endpoints that point 'securecheck-db' at the VM
sed "s/VM_IP_PLACEHOLDER/${VM_IP}/" k8s/hybrid/vm-db-service.yaml | kubectl apply -f -

# 6. App Deployment (2 replicas) + NodePort Service  (same files as Stage 3)
kubectl apply -f k8s/app-deployment.yaml -f k8s/app-service.yaml
kubectl rollout restart deployment/securecheck-app >/dev/null
kubectl rollout status deployment/securecheck-app --timeout=180s

URL="$(minikube service securecheck-service --url | head -n1)"
log "Health check: $URL/api/health"
for i in $(seq 1 15); do
    if out="$(curl -fsS "$URL/api/health" 2>/dev/null)"; then log "OK -> $out"; break; fi
    sleep 2; [ "$i" = 15 ] && fail "Health check failed. kubectl logs deploy/securecheck-app"
done

echo
kubectl get pods -o wide -l app=securecheck-app
kubectl get svc,endpoints securecheck-db securecheck-service
log "Hybrid deployment ready: $URL"
