# SecureCheck — Beginner's Guide to Kubernetes & Minikube (Ubuntu)

New to Kubernetes? This guide explains **every concept, YAML file, and command** used to run **SecureCheck** on a local **Minikube** cluster on Ubuntu.

---

## 1. Why Kubernetes? (Docker vs. Kubernetes)

In [`deploy-docker.sh`](deploy-docker.sh), Docker runs **one** MySQL container and **one** Flask container on a single host. That works well for a single instance, but if the Flask container crashes or traffic increases, you have to manage restarts, copies, and load balancing yourself.

**Kubernetes (k8s)** automates container orchestration around a **desired state**:
- You declare *"I want 2 copies of `securecheck-app` running at all times."*
- Kubernetes continuously watches the cluster and makes reality match your declaration—automatically replacing crashed/deleted Pods (**self-healing**) and adding/removing copies on demand (**scaling**).

---

## 2. Core Kubernetes Concepts (Explained with SecureCheck)

| Concept | Plain-English Meaning | How SecureCheck Uses It |
| :--- | :--- | :--- |
| **Minikube** | A tool that runs a full single-node Kubernetes cluster locally (inside a Docker container on Ubuntu). | Lets you practice real `kubectl` workflows locally without cloud servers. |
| **Pod** | The smallest unit in Kubernetes. It wraps one or more containers plus a temporary Pod IP address. | Each copy of `securecheck-app` runs in its own Pod; MySQL runs in its own Pod. |
| **ReplicaSet** | Ensures an exact number of identical Pods are always running. | Managed automatically by a Deployment—recreates a Pod if one is deleted. |
| **Deployment** | A declarative controller for stateless/managed Pods (creates a ReplicaSet, handles updates & scaling). | `securecheck-app` (`replicas: 2`) and `securecheck-db` (`replicas: 1`). |
| **Service** | A stable virtual IP, DNS name, and load balancer in front of Pods (whose IPs change on restart). | `securecheck-db` (`ClusterIP`) for internal DB traffic; `securecheck-service` (`NodePort`) for external traffic. |
| **EndpointSlice** | The live list of **Ready** Pod IPs currently receiving traffic from a Service. | Automatically updates from 2 Pod IPs to 4 Pod IPs when you scale up. |
| **ConfigMap** | Stores non-sensitive configuration key-value pairs or config files outside container images. | App env vars (`DB_HOST`, `APP_PORT`) and MySQL's `schema.sql`. |
| **Secret** | Stores sensitive values (passwords/tokens) separately from code and ConfigMaps. | Database username and passwords (`DB_USER`, `DB_PASSWORD`, `MYSQL_ROOT_PASSWORD`). |
| **PersistentVolumeClaim (PVC)** | Requests durable disk storage that survives Pod restarts and deletions. | Keeps MySQL's `/var/lib/mysql` data safe even if the `securecheck-db` Pod restarts. |
| **Init Container** | A helper container that must finish successfully before the main app container starts. | `wait-for-mysql` waits until `securecheck-db:3306` is accepting connections. |
| **Probes (`liveness` / `readiness`)** | Health checks Kubernetes calls periodically on your container. | `/api/live` (restart Pod if frozen) and `/api/health` (only send traffic when DB is connected). |

---

## 3. Architecture Overview

```text
Browser / curl
      │
      ▼  http://<minikube-ip>:30080
┌────────────────────────────────────────────────────────┐
│ Service: securecheck-service (NodePort :30080 -> :5000)│
│ Load-balances traffic across Ready Pods in EndpointSlice│
└──────────────┬─────────────────────────┬───────────────┘
               │                         │
               ▼                         ▼
┌──────────────────────────┐  ┌──────────────────────────┐
│ Pod: securecheck-app-... │  │ Pod: securecheck-app-... │  (2 replicas -> 4 when scaled)
│ Flask (:5000)            │  │ Flask (:5000)            │
└──────────────┬───────────┘  └──────────────┬───────────┘
               │                             │
               └──────────────┬──────────────┘
                              ▼  DNS: securecheck-db:3306
               ┌─────────────────────────────┐
               │ Service: securecheck-db     │
               │ (ClusterIP — internal only) │
               └──────────────┬──────────────┘
                              ▼
               ┌─────────────────────────────┐
               │ Pod: securecheck-db-...     │
               │ MySQL 8.0 (:3306)           │
               └──────────────┬──────────────┘
                              ▼
               ┌─────────────────────────────┐
               │ PVC: securecheck-mysql-pvc  │
               │ (/var/lib/mysql, 1Gi)       │
               └─────────────────────────────┘
```

Notice why **Service** names matter:
- Flask connects to `DB_HOST=securecheck-db`. Inside the cluster, Kubernetes DNS resolves `securecheck-db` to the MySQL Service automatically—even if the MySQL Pod restarts and gets a brand-new Pod IP.
- Users connect to `securecheck-service` on NodePort `30080`. Kubernetes automatically splits requests across whichever `securecheck-app` Pods are currently `Ready` (2 Pods initially, 4 Pods after scaling).

---

## 4. Every File in [`k8s/`](k8s/) Explained

| File | Kubernetes Resource | What It Does |
| :--- | :--- | :--- |
| [`k8s/configmap.yaml`](k8s/configmap.yaml) | `ConfigMap` (`securecheck-app-config`) | Sets `FLASK_ENV=production`, `FLASK_DEBUG=false`, `APP_HOST=0.0.0.0`, `APP_PORT=5000`, `DB_HOST=securecheck-db`, `DB_PORT=3306`, `DB_NAME=securecheck`. |
| [`k8s/mysql-init-configmap.yaml`](k8s/mysql-init-configmap.yaml) | `ConfigMap` (`securecheck-mysql-init`) | Holds `schema.sql` (`daily_strength_stats` table) mounted into MySQL's `/docker-entrypoint-initdb.d/` on first startup. |
| [`k8s/secret.yaml`](k8s/secret.yaml) | `Secret` (`securecheck-secrets`) | Stores development database credentials (`DB_USER`, `DB_PASSWORD`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD`). Replace defaults for any shared/production cluster. |
| [`k8s/mysql-pvc.yaml`](k8s/mysql-pvc.yaml) | `PersistentVolumeClaim` (`securecheck-mysql-pvc`) | Reserves `1Gi` of `ReadWriteOnce` storage so password-strength statistics persist across Pod restarts. |
| [`k8s/mysql-deployment.yaml`](k8s/mysql-deployment.yaml) | `Deployment` (`securecheck-db`) | Runs 1 `mysql:8.0` Pod with `strategy: Recreate` (ensuring the old Pod releases the disk before a new Pod mounts it) and `mysqladmin ping` health probes. |
| [`k8s/mysql-service.yaml`](k8s/mysql-service.yaml) | `Service` (`securecheck-db`) | Exposes MySQL on port `3306` **only inside the cluster** (`ClusterIP`). |
| [`k8s/app-deployment.yaml`](k8s/app-deployment.yaml) | `Deployment` (`securecheck-app`) | Runs **`replicas: 2`** of `securecheck-app:latest`, waits for MySQL via the `wait-for-mysql` init container, and checks `/api/live` + `/api/health`. |
| [`k8s/app-service.yaml`](k8s/app-service.yaml) | `Service` (`securecheck-service`) | Exposes the Flask Pods on **`NodePort` `30080`** -> container port `5000` (chosen so it never conflicts with port `80`, `5000`, or `5001` on Ubuntu). |

Also see [`.dockerignore`](.dockerignore), which keeps `.venv/`, `.git/`, and docs out of the Docker image build context so `minikube image build` stays fast.

---

## 5. Step-by-Step Walkthrough (Commands & What Happens)

### Step 1 — Start a Local Cluster with Minikube

```bash
minikube start --driver=docker
minikube status
kubectl get nodes
```

- `minikube start --driver=docker` boots a Kubernetes control plane + worker node inside a Docker container on Ubuntu.
- `kubectl get nodes` confirms the `minikube` node is `Ready`.

---

### Step 2 — Build the Application Image Inside Minikube

```bash
minikube image build -t securecheck-app:latest .
```

**Why this command matters:** Minikube has its own isolated container storage separate from your host Docker daemon. Building directly with `minikube image build` puts `securecheck-app:latest` inside Minikube's node so `imagePullPolicy: IfNotPresent` in [`k8s/app-deployment.yaml`](k8s/app-deployment.yaml) finds it immediately without trying to download from Docker Hub.

---

### Step 3 — Deploy the Application (2 Replicas) & Service

```bash
kubectl apply -f k8s/
kubectl rollout status deployment/securecheck-db
kubectl rollout status deployment/securecheck-app
kubectl get deployments,pods,svc
```

What happens behind the scenes:
1. `kubectl apply -f k8s/` sends all 8 YAML files to the Kubernetes API server.
2. `securecheck-db` starts MySQL, initializes `schema.sql`, and passes `mysqladmin ping`.
3. Only **after** `securecheck-db` becomes `Ready` does the `securecheck-db` Service register an endpoint—allowing the `wait-for-mysql` init container in both `securecheck-app` Pods to finish and launch Flask.
4. Both `securecheck-app` Pods pass `/api/health` (`200 OK`) and show `1/1 Running`.

---

### Step 4 — Access and Verify the Service

```bash
minikube service securecheck-service --url
curl "$(minikube service securecheck-service --url)/api/health"
```

Expected response:
```json
{"database":"connected","service":"securecheck-api","status":"ok"}
```

You can also open `http://$(minikube ip):30080` in your browser.

---

### Step 5 — Observe Self-Healing (Delete a Pod)

```bash
kubectl get pods -l app=securecheck-app
kubectl delete pod <pod-name>
kubectl get pods -l app=securecheck-app -w
```

*(Press `Ctrl+C` once the new Pod shows `1/1 Running`.)*

**What you are observing:**
- `-l app=securecheck-app` filters Pods by label so MySQL isn't included.
- Deleting one Pod drops the actual count from `2` to `1`.
- The `ReplicaSet` immediately notices `1 != 2` (desired state) and schedules a brand-new Pod with a new random suffix (e.g., `securecheck-app-66c4487b4b-xxxxx`) to restore `2/2` Ready replicas.

---

### Step 6 — Scale from 2 to 4 Replicas in One Command

```bash
kubectl scale deployment/securecheck-app --replicas=4
kubectl rollout status deployment/securecheck-app
kubectl get deployment securecheck-app
kubectl get pods -l app=securecheck-app
kubectl get endpointslices -l kubernetes.io/service-name=securecheck-service
```

**Why you may briefly see `0/1 Pending` right after `kubectl scale`:**
If you run `kubectl get pods` less than a second after `kubectl scale`, Kubernetes has just created the 2 new Pod objects (`AGE: 0s`–`1s`). Each new Pod still needs a few seconds to:
1. Be scheduled onto the `minikube` node (`Pending` -> `Init:0/1`)
2. Run `wait-for-mysql` (`Init:0/1` -> `PodInitializing`)
3. Start Flask and pass `/api/health` (`0/1 Running` -> `1/1 Running`)

Running `kubectl rollout status deployment/securecheck-app` waits until all 4 Pods are `Ready`, and `kubectl get endpointslices -l kubernetes.io/service-name=securecheck-service` shows all **4 Pod IPs** registered behind `securecheck-service` (without the `v1 Endpoints` deprecation warning seen in Kubernetes v1.33+).

---

### Step 7 — Scale Back Down or Clean Up (Optional)

```bash
# Scale back to 2 replicas
kubectl scale deployment/securecheck-app --replicas=2

# Remove all Stage 3 Kubernetes-only resources
kubectl delete -f k8s/

# Stop Minikube without deleting the cluster
minikube stop
```

---

## 6. Stage 4 Hybrid Mode (`k8s/hybrid/`) — Kubernetes + Containers + VM

In **Kubernetes-only mode** (`k8s/`), both Flask and MySQL run inside Minikube.
In **Hybrid mode** (`k8s/hybrid/`), **all three technologies from Stages 1–3 work together**:
- **Virtual Machine (Stage 1):** Runs the native `mysql.service` database (`<VM_IP>:3306`) on durable VM disk (`/var/lib/mysql`).
- **Docker / Containers (Stage 2):** Packages the Flask + frontend code into the **`securecheck-app:latest` container image** (and Minikube runs on `--driver=docker`). Every Kubernetes Pod is running that Docker image inside its container. *(You don't route traffic to Stage 2's standalone `docker run` container on `:5000`; Docker's role here is the container image inside the Pods.)*
- **Kubernetes (Stage 3):** Schedules, heals, load-balances, and scales (`2` -> `4` replicas) those `securecheck-app:latest` container Pods while pointing `DB_HOST` at the VM's IP (`192.168.56.130:3306`).

### Why Use Two Separate Folders (`k8s/` vs. `k8s/hybrid/`)?
`kubectl apply -f k8s/` is **non-recursive**, so it ignores `k8s/hybrid/`. That lets you test each mode cleanly without mixing them:
- **Kubernetes-only:** `kubectl delete -f k8s/hybrid/ --ignore-not-found && kubectl apply -f k8s/`
- **Hybrid:** `kubectl delete -f k8s/ --ignore-not-found && kubectl apply -f k8s/hybrid/`

### Cluster & Resource Inventory (At a Glance)

| Mode | Clusters | Nodes | Deployments | Pods (Default -> Scaled) | Services | PVC (K8s Disk) | Database Location |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Stage 3 (Kubernetes-only)** | 1 (`minikube`) | 1 (`minikube`) | 2 (`securecheck-app`, `securecheck-db`) | 3 (`2 app + 1 db`) -> **5** (`4 app + 1 db`) | 2 (`securecheck-service`, `securecheck-db`) | 1 (`securecheck-mysql-pvc`, `1Gi`) | Inside Minikube (`securecheck-db` Pod) |
| **Stage 4 (Hybrid)** | 1 (`minikube`) | 1 (`minikube`) | 1 (`securecheck-app`) | 2 (`2 app`) -> **4** (`4 app`) | 1 (`securecheck-service`) | 0 (uses VM disk) | Native `mysql.service` on Ubuntu VM (`/var/lib/mysql`) |

*(Plus Kubernetes' built-in system Pods in the `kube-system` namespace—CoreDNS, etcd, kube-apiserver, storage-provisioner, etc.—which Minikube manages automatically.)*

---

## 7. Beginner Troubleshooting Cheat Sheet

| Symptom | Likely Cause | Command to Inspect / Fix |
| :--- | :--- | :--- |
| `ErrImageNeverPull` or `ImagePullBackOff` | Image wasn't built inside Minikube's container runtime. | Run `minikube image build -t securecheck-app:latest .` |
| Pod stays `Pending` > 30s | Node is low on CPU/RAM or PVC isn't bound yet. | `kubectl describe pod <pod-name>` (check `Events` at the bottom) |
| Pod stays `Init:0/1` | Flask Pods are waiting for `securecheck-db:3306`. | `kubectl get pods` & `kubectl logs deployment/securecheck-db` |
| Pod stays `0/1 Running` (Not Ready) | `/api/health` returned `503` (DB connection issue). | `kubectl logs <pod-name>` |
| Want to see live Flask logs | Inspect stdout from one or all replicas. | `kubectl logs -l app=securecheck-app --tail=50` |
