# SecureCheck — Stage 4: Hybrid Deployment (VM + Containers + Kubernetes)

Course project CET 322, Stage 4. **No new application code.** It reuses:

| Stage | Reused artifact | Role in the hybrid |
| :--- | :--- | :--- |
| 1 – Virtual machine | Ubuntu VM with MySQL (`deploy-ubuntu-nginx.sh`) | **Hosts the database** |
| 2 – Containers | Image `securecheck-app` (`Dockerfile`) | **Packages the application** |
| 3 – Kubernetes | `k8s/app-deployment.yaml`, `k8s/app-service.yaml` on minikube | **Runs and scales the application** |

## 1. Architecture diagram

```text
                    Browser / curl / TA
                          │  http://<minikube-ip>:30080
                          ▼
 ┌──────────────────────────────  HOST LAPTOP  ───────────────────────────────┐
 │                                                                             │
 │  ┌───────────── KUBERNETES (minikube) ─────────────┐                        │
 │  │ Service securecheck-service (NodePort 30080)     │                        │
 │  │            │ load-balances                       │                        │
 │  │   ┌────────┴────────┐                            │                        │
 │  │   ▼                 ▼        (2 → 4 replicas)    │                        │
 │  │ ┌─────────┐    ┌─────────┐   CONTAINERS built    │                        │
 │  │ │ Pod app │    │ Pod app │   from the Stage-2    │                        │
 │  │ │ Flask   │    │ Flask   │   image               │                        │
 │  │ └────┬────┘    └────┬────┘                       │                        │
 │  │      └──────┬───────┘  DB_HOST=securecheck-db     │                        │
 │  │             ▼                                     │                        │
 │  │ Service securecheck-db (no selector)              │                        │
 │  │ + Endpoints → VM_IP:3306                          │                        │
 │  └─────────────┬─────────────────────────────────────┘                        │
 │                │  TCP 3306 (VirtualBox bridged / host-only network)           │
 │  ┌─────────────▼──────── VIRTUAL MACHINE (Ubuntu, VirtualBox) ─────────────┐ │
 │  │  MySQL 8  (bind 0.0.0.0:3306)  →  /var/lib/mysql  (data on VM disk)       │ │
 │  └───────────────────────────────────────────────────────────────────────────┘ │
 └─────────────────────────────────────────────────────────────────────────────┘
```

## 2. Why each component is placed where it is (for the report)

- **Database → virtual machine.** A database is stateful and long-lived. On a VM it has its own OS, a persistent disk and a fixed IP, and it keeps running when the application Pods are deleted, rescheduled or scaled. This mirrors real clouds, where databases often sit on dedicated VMs (or managed services).
- **Application → container.** The app is stateless and identical on every copy. A container image packages it with its dependencies, so it starts in seconds and behaves the same everywhere.
- **Container orchestration → Kubernetes.** The stateless app benefits from what Kubernetes adds: replicas, load balancing through a Service, self-healing when a Pod dies, and scaling from 2 to 4 with one command. Kubernetes is deliberately *not* used for the data, so Pod deletion cannot lose it.
- **How the app finds the database.** The Pods use `DB_HOST=securecheck-db`. A Service with no selector plus a hand-written Endpoints object map that name to the VM's IP. The app manifest is unchanged from Stage 3; only what the name points to changes.

## 3. How to do it — step by step

Prerequisites: Stage 1 VM works (`deploy-ubuntu-nginx.sh` was run), Stage 2 image builds, Stage 3 minikube works. Confirm the cluster can reach the VM in Week 11 (see section 7).

### Step A — Give the VM a network the host can reach
VirtualBox → VM → Settings → Network: use **Bridged Adapter**, or keep NAT on Adapter 1 and add **Adapter 2 = Host-only** (usually `192.168.56.x`). Inside the VM, `hostname -I` shows the IP. Test from the host: `ping <VM_IP>`.

### Step B — Open MySQL on the VM (run ON the VM)
```bash
cd Password-Length-Checker-App-Deployment-main
DB_PASSWORD='YOUR_STRONG_PASSWORD' ALLOWED_CIDR=192.168.56.0/24 ./scripts/hybrid-vm-db-setup.sh
```
This binds MySQL to `0.0.0.0`, creates `securecheck_user@'%'`, and opens port 3306 (restricted to the given subnet). Existing data is kept. Use the same password as the VM deployment.

### Step C — Check reachability from the host
```bash
nc -zv <VM_IP> 3306          # should say "succeeded"
```

### Step D — Deploy the app on Kubernetes pointing to the VM (run ON the host)
```bash
VM_IP=<VM_IP> DB_PASSWORD='YOUR_STRONG_PASSWORD' ./scripts/deploy-hybrid.sh
```
The script: removes the Stage-3 in-cluster MySQL, loads the Stage-2 image into minikube, tests that minikube can reach `VM_IP:3306`, creates the Secret from your password (nothing is committed), applies `k8s/hybrid/vm-db-service.yaml` and the Stage-3 app manifests, waits for the rollout and calls `/api/health`.

Manual equivalent:
```bash
kubectl delete deploy/securecheck-db svc/securecheck-db --ignore-not-found
sed "s/VM_IP_PLACEHOLDER/<VM_IP>/" k8s/hybrid/vm-db-service.yaml | kubectl apply -f -
kubectl create secret generic securecheck-secrets --from-literal=DB_USER=securecheck_user --from-literal=DB_PASSWORD='YOUR_STRONG_PASSWORD' --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/configmap.yaml -f k8s/app-deployment.yaml -f k8s/app-service.yaml
curl "$(minikube service securecheck-service --url)/api/health"
# → {"database":"connected","service":"securecheck-api","status":"ok"}
```

### Step E — Show it works (checkpoint 3 / demo)
```bash
kubectl get pods -l app=securecheck-app -o wide     # 2 Running
kubectl get svc,endpoints securecheck-db            # Endpoints = VM_IP:3306
kubectl scale deployment/securecheck-app --replicas=4
```

### Step F — Prove data survives Pod deletion
```bash
VM_IP=<VM_IP> DB_PASSWORD='YOUR_STRONG_PASSWORD' ./scripts/test-hybrid-persistence.sh
```
It records checks, deletes **all** app Pods, waits for replacements and prints `PASS` when the total is unchanged; it can also show the same rows read directly on the VM.
For the live demo, by hand: open `/analytics.html`, note the totals → `kubectl delete pod <pod chosen by TA>` → refresh: data intact.

## 4. Answers to the checkpoint questions
- **Why is the database on a virtual machine?** Persistent, stateful, own disk and fixed IP; unaffected by Pod lifecycle (section 2).
- **How does the application find it?** `DB_HOST=securecheck-db` → Service without selector → Endpoints → `VM_IP:3306`.

## 5. Measurements for Table 7 (Hybrid column)
| Measure | How to measure |
| :--- | :--- |
| Time to start the service | `kubectl delete pod -l app=securecheck-app`, then time until `/api/health` returns 200 (`time kubectl rollout status deploy/securecheck-app`); add VM boot time if you count a cold start. |
| Disk space used | VM disk (`df -h`, VDI size) + `minikube ssh -- docker images securecheck-app` + minikube node disk. |
| Memory used when idle | VM: `free -m`; Pods: `kubectl top pods` (needs `minikube addons enable metrics-server`); minikube node: `minikube ssh -- free -m`. |
| Behaviour when the application is stopped | `kubectl delete pod` → replaced automatically, data intact; stop the **VM database** → app turns not-ready (`/api/health` 503), recovers when MySQL is back (`sudo systemctl stop/start mysql`). |
| Effort to run four copies | One command: `kubectl scale deployment/securecheck-app --replicas=4`. |

## 6. Failure behaviour worth noting in the report
The VM is a single point of failure for data: if it stops, Pods stay Running but fail readiness and receive no traffic. The Deployment self-heals the *app*, not the *database*. This is the trade-off of the hybrid design.

## 7. Troubleshooting
| Symptom | Cause / fix |
| :--- | :--- |
| `deploy-hybrid.sh`: "minikube cannot reach VM_IP:3306" | Wrong VM network mode (NAT only → unreachable). Use Bridged or Host-only; check `ping`; `ss -tlnp \| grep 3306` on VM shows `0.0.0.0:3306`; ufw rule. |
| Init container stuck "Waiting for securecheck-db:3306" | Endpoints IP wrong: `kubectl get endpoints securecheck-db`; re-run with correct `VM_IP`. |
| App logs `Access denied for user` | Password in Secret ≠ password on VM. Re-run both scripts with the same `DB_PASSWORD`. |
| `Host ... is not allowed to connect` | `hybrid-vm-db-setup.sh` not run (user only for localhost). |
| Pods `ErrImageNeverPull` / `ImagePullBackOff` | Image missing in minikube: `minikube image load securecheck-app:latest`. |
| VM IP changed after reboot | Re-render: `VM_IP=<new> ./scripts/deploy-hybrid.sh` (consider a fixed host-only IP or DHCP reservation). |
| Minikube on Windows/Hyper-V/Docker driver cannot reach host-only network | Use Bridged networking, or the accepted alternative (Kubernetes inside the VM) after agreeing with the TA in Week 11. |

## 8. Accepted alternative
Run minikube and the containers inside the VM; then `VM_IP` = the VM's own IP as seen from minikube (or use `host.minikube.internal`). Agree this with the teaching assistant in Week 11.

## 9. Security notes
Do not commit real passwords. `deploy-hybrid.sh` creates the Secret from the environment. Restrict port 3306 with `ALLOWED_CIDR`. The app only ever stores aggregate counts, never passwords.
