# SecureCheck — Privacy-First Password Strength Checker

SecureCheck is a full-stack, privacy-focused web application built with **HTML5 / CSS3 / Vanilla JavaScript**, **Python Flask**, and **MySQL**, designed to run locally on **Windows**.

---

## 1. Project Structure

```text
project/
├── backend/
│   ├── app.py              # Flask REST API & static frontend server
│   ├── config.py           # Environment variable configuration
│   ├── database.py         # SQLAlchemy engine & atomic MySQL upsert
│   ├── models.py           # ORM model for daily_strength_stats
│   ├── requirements.txt    # Python dependencies
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── checks.py       # POST /api/checks
│   │   └── statistics.py   # GET /api/stats and GET /api/stats/daily
│   └── tests/
│       └── test_api.py     # Automated API & privacy tests
├── database/
│   └── schema.sql          # MySQL database & table creation script
├── frontend/
│   ├── index.html          # Password Strength Checker page
│   ├── analytics.html      # Strength Analysis & Statistics Dashboard page
│   ├── style.css           # Responsive styling
│   └── script.js           # Client-side password evaluator & Canvas chart
├── .dockerignore           # Excludes .venv, .git, and docs from Docker build context
├── .env.example            # Template environment file
├── .gitignore
├── Dockerfile              # Container image definition for Flask + frontend
├── k8s/                    # Stage 3 Kubernetes-only manifests (App + in-cluster MySQL)
│   └── hybrid/             # Stage 4 Hybrid manifests (App on K8s -> MySQL on VM)
├── KUBERNETES_GUIDE.md     # Beginner-friendly Kubernetes & Minikube walkthrough
├── deploy-ubuntu-nginx.sh  # Automated Ubuntu VM + Gunicorn + MySQL + Nginx setup
├── deploy-docker.sh        # Automated two-container Docker deployment script
├── UBUNTU_SETUP.md         # Step-by-step manual Ubuntu + Nginx setup guide
├── SecureCheck-Docker-Deployment-Guide.pdf
├── SecureCheck-VM-vs-Containers-Comparison.pdf
└── README.md
```

---

## 2. Privacy & Security Design

- **100% Client-Side Evaluation**: Password checks (length, uppercase, lowercase, numbers, special characters, common passwords, and predictable patterns) run strictly in the browser in `frontend/script.js`.
- **Zero-Knowledge Backend**: The actual password is **never** sent to Flask, **never** logged, **never** saved in `localStorage` or `sessionStorage`, and **never** stored or hashed in MySQL.
- **Category-Only Payload**: `POST /api/checks` accepts only `{"category": "weak" | "medium" | "strong"}` and rejects any payload containing extra fields.

---

## 3. Database Setup on Windows (MySQL)

1. Make sure **MySQL Server** (MySQL Installer / MySQL Workbench / XAMPP MariaDB) is installed and running on port `3306`.
2. Run [`database/schema.sql`](database/schema.sql) in MySQL Workbench, phpMyAdmin, or PowerShell:

   ```powershell
   mysql -u root -p < database/schema.sql
   ```

3. Create the application database user and grant privileges:

   ```sql
   CREATE USER IF NOT EXISTS 'securecheck_user'@'localhost' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';
   CREATE USER IF NOT EXISTS 'securecheck_user'@'127.0.0.1' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';
   GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'localhost';
   GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'127.0.0.1';
   FLUSH PRIVILEGES;
   ```

---

## 4. Environment Configuration

Edit `.env` (copied from `.env.example`) with your MySQL credentials:

```env
FLASK_ENV=development
FLASK_DEBUG=false
APP_HOST=127.0.0.1
APP_PORT=5000

DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=securecheck
DB_USER=securecheck_user
DB_PASSWORD=YOUR_STRONG_PASSWORD
```

---

## 5. Installing Python Dependencies & Running on Windows

Open PowerShell in the project root folder:

```powershell
# 1. (Recommended) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Start the Flask backend (also serves the frontend)
python backend\app.py
```

Then open **`http://127.0.0.1:5000`** in your browser.

> **Important:** Open `http://127.0.0.1:5000` (served by Flask), or if you open `frontend/index.html` via VS Code Live Server, ensure `python backend\app.py` is running so the dashboard can reach the API.

---

## 6. Running on Ubuntu VM with Nginx

For full step-by-step instructions, see [`UBUNTU_SETUP.md`](UBUNTU_SETUP.md).

### Option A: Automated Setup Script (Recommended)

Run [`deploy-ubuntu-nginx.sh`](deploy-ubuntu-nginx.sh) on the Ubuntu VM. It installs `mysql-server`, `nginx`, Python dependencies (automatically provisioning Python 3.12 via `uv` on older Ubuntu versions such as 20.04), configures `securecheck.service` (Gunicorn on `127.0.0.1:5001`), and sets up Nginx on port `80`:

```bash
chmod +x deploy-ubuntu-nginx.sh
DB_PASSWORD='YOUR_STRONG_PASSWORD' ./deploy-ubuntu-nginx.sh
```

### Option B: Manual Setup (from [`UBUNTU_SETUP.md`](UBUNTU_SETUP.md))

1. **Install system packages and start MySQL:**
   ```bash
   sudo apt update
   sudo apt install -y python3 python3-venv python3-pip mysql-server nginx
   sudo systemctl enable --now mysql nginx
   ```
   *(Note: [`backend/requirements.txt`](backend/requirements.txt) and Python union type hints require Python &ge; 3.10; on Ubuntu 20.04 use Python 3.12 or [`deploy-ubuntu-nginx.sh`](deploy-ubuntu-nginx.sh).)*

2. **Import the schema and create the MySQL user:**
   ```bash
   sudo mysql < database/schema.sql
   sudo mysql -e "CREATE USER IF NOT EXISTS 'securecheck_user'@'localhost' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';"
   sudo mysql -e "CREATE USER IF NOT EXISTS 'securecheck_user'@'127.0.0.1' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';"
   sudo mysql -e "GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'localhost';"
   sudo mysql -e "GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'127.0.0.1';"
   sudo mysql -e "FLUSH PRIVILEGES;"
   ```

3. **Configure `.env` and install Python dependencies:**
   ```bash
   cp .env.example .env
   sed -i 's/DB_PASSWORD=.*/DB_PASSWORD=YOUR_STRONG_PASSWORD/' .env
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r backend/requirements.txt
   ```

4. **Start the backend:**
   ```bash
   # Foreground (testing)
   python3 backend/app.py

   # Or background (keeps running after closing SSH)
   nohup .venv/bin/python backend/app.py > app.log 2>&1 < /dev/null &
   ```

5. **Configure Nginx (`/etc/nginx/sites-available/securecheck`) as a reverse proxy:**
   ```nginx
   server {
       listen 80;
       server_name _;

       location / {
           proxy_pass http://127.0.0.1:5000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```
   Enable the site and reload Nginx:
   ```bash
   sudo ln -sf /etc/nginx/sites-available/securecheck /etc/nginx/sites-enabled/securecheck
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo nginx -t
   sudo systemctl restart nginx
   ```
   *(If running alongside the Docker deployment below, run the VM backend on port `5001` and set `proxy_pass http://127.0.0.1:5001;` so it does not collide with Docker's port `5000`.)*

6. **Verify:**
   ```bash
   curl http://127.0.0.1/api/health
   ```
   Then open **`http://<UBUNTU_IP>`** in your browser.

---

## 7. Running with Docker Containers

This deployment runs the Flask application ([`Dockerfile`](Dockerfile)) and MySQL 8.0 as **two containers on the same Docker network** (`securecheck-net`), storing MySQL data in a **named volume** (`securecheck-db-data`) so data survives container restarts.

### Option A: Automated Docker Script

```bash
chmod +x deploy-docker.sh
DB_PASSWORD='YOUR_STRONG_PASSWORD' MYSQL_ROOT_PASSWORD='YOUR_ROOT_PASSWORD' ./deploy-docker.sh
```

### Option B: Manual Docker Commands

1. **Create the shared network and persistent volume:**
   ```bash
   docker network create securecheck-net
   docker volume create securecheck-db-data
   ```

2. **Start the MySQL container (`securecheck-db`) with the volume and schema:**
   ```bash
   docker run -d --name securecheck-db --network securecheck-net \
     -e MYSQL_ROOT_PASSWORD='YOUR_ROOT_PASSWORD' \
     -e MYSQL_DATABASE=securecheck \
     -e MYSQL_USER=securecheck_user \
     -e MYSQL_PASSWORD='YOUR_STRONG_PASSWORD' \
     -v securecheck-db-data:/var/lib/mysql \
     -v "$(pwd)/database/schema.sql:/docker-entrypoint-initdb.d/schema.sql:ro" \
     mysql:8.0
   ```

3. **Build the application image and run `securecheck-app` on the same network:**
   ```bash
   docker build -t securecheck-app .
   docker run -d --name securecheck-app --network securecheck-net \
     -p 5000:5000 \
     -e DB_HOST=securecheck-db \
     -e DB_PORT=3306 \
     -e DB_NAME=securecheck \
     -e DB_USER=securecheck_user \
     -e DB_PASSWORD='YOUR_STRONG_PASSWORD' \
     securecheck-app
   ```

4. **Verify health and volume persistence across restarts:**
   ```bash
   curl http://localhost:5000/api/health
   curl -X POST http://localhost:5000/api/checks -H "Content-Type: application/json" -d '{"category":"strong"}'
   docker restart securecheck-db securecheck-app
   sleep 5
   curl http://localhost:5000/api/stats
   ```
   Then open **`http://<HOST_IP>:5000`** in your browser.

---

## 8. Running on Kubernetes with Minikube (Ubuntu)

The [`k8s/`](k8s/) directory contains the Kubernetes YAML manifests to deploy **SecureCheck** as a **2-replica Flask Deployment** exposed via a **`NodePort` Service**, backed by a persistent **MySQL 8.0** Deployment.

> **New to Kubernetes?** Read [`KUBERNETES_GUIDE.md`](KUBERNETES_GUIDE.md) for a step-by-step explanation of Pods, Deployments, Services, EndpointSlices, ConfigMaps, Secrets, PVCs, and troubleshooting.

### 8.1 Kubernetes Manifests (`k8s/`)

| File | Resource | Purpose |
| :--- | :--- | :--- |
| [`k8s/configmap.yaml`](k8s/configmap.yaml) | `ConfigMap` | Non-sensitive app environment variables (`DB_HOST=securecheck-db`, `APP_PORT=5000`) |
| [`k8s/mysql-init-configmap.yaml`](k8s/mysql-init-configmap.yaml) | `ConfigMap` | `schema.sql` mounted into MySQL on first startup |
| [`k8s/secret.yaml`](k8s/secret.yaml) | `Secret` | Database user and password credentials (replace defaults outside Minikube) |
| [`k8s/mysql-pvc.yaml`](k8s/mysql-pvc.yaml) | `PersistentVolumeClaim` | Persistent `1Gi` storage for `/var/lib/mysql` |
| [`k8s/mysql-deployment.yaml`](k8s/mysql-deployment.yaml) | `Deployment` | Single-replica `mysql:8.0` database (`strategy: Recreate`) |
| [`k8s/mysql-service.yaml`](k8s/mysql-service.yaml) | `Service` | Internal `ClusterIP` Service (`securecheck-db:3306`) |
| [`k8s/app-deployment.yaml`](k8s/app-deployment.yaml) | `Deployment` | 2-replica `securecheck-app` Flask Deployment with MySQL wait initContainer and health probes |
| [`k8s/app-service.yaml`](k8s/app-service.yaml) | `Service` | `NodePort` Service (`securecheck-service`, port `5000` -> `nodePort: 30080`) |

### 8.2 Start Minikube, Build Image & Deploy (2 Replicas + Service)

```bash
# 1. Start a local cluster with Minikube (Docker driver on Ubuntu)
minikube start --driver=docker
minikube status
kubectl get nodes

# 2. Build the application image directly into Minikube (uses .dockerignore)
minikube image build -t securecheck-app:latest .

# 3. Apply all Kubernetes manifests and wait for rollouts
kubectl apply -f k8s/
kubectl rollout status deployment/securecheck-db
kubectl rollout status deployment/securecheck-app
kubectl get deployments,pods,svc

# 4. Expose and verify the Service
minikube service securecheck-service --url
curl "$(minikube service securecheck-service --url)/api/health"
```

*(You can also open `http://$(minikube ip):30080` directly in a browser on Ubuntu.)*

### 8.3 Self-Healing (Delete a Pod & Observe Replacement)

```bash
kubectl get pods -l app=securecheck-app
kubectl delete pod <pod-name>
kubectl get pods -l app=securecheck-app -w
```

Deleting one Pod causes the `securecheck-app` ReplicaSet to immediately create a replacement Pod and restore `2/2` Ready replicas. Press `Ctrl+C` to exit watch mode.

### 8.4 Scaling (2 -> 4 Replicas in One Command)

```bash
# Scale from 2 to 4 replicas
kubectl scale deployment/securecheck-app --replicas=4

# Wait for the new Pods to initialize and pass /api/health
kubectl rollout status deployment/securecheck-app

# Verify 4/4 Ready Pods and 4 active Service endpoints
kubectl get deployment securecheck-app
kubectl get pods -l app=securecheck-app
kubectl get endpointslices -l kubernetes.io/service-name=securecheck-service
```

*(Note: Immediately after `kubectl scale`, newly created Pods briefly appear as `0/1 Pending` / `Init:0/1` for a few seconds until `wait-for-mysql` and `/api/health` complete. Using `kubectl get endpointslices` avoids the `v1 Endpoints` deprecation warning in Kubernetes v1.33+.)*

### 8.5 Scale Back or Clean Up (Kubernetes-Only Mode)

```bash
# Scale back down to 2 replicas
kubectl scale deployment/securecheck-app --replicas=2

# Remove all Stage 3 Kubernetes-only resources
kubectl delete -f k8s/
```

*(Note: `kubectl apply -f k8s/` and `kubectl delete -f k8s/` are non-recursive, so they only affect Stage 3 Kubernetes-only files and never touch `k8s/hybrid/`.)*

---

## 9. Running the Hybrid Deployment (VM + Containers + Kubernetes)

The [`k8s/hybrid/`](k8s/hybrid/) directory implements **Stage 4 (Hybrid)** by combining all three deployment techniques without changing application code:

```text
Browser / curl
      │
      ▼  http://<minikube-ip>:30080
┌──────────────────────────────────────────────────────────┐
│ Kubernetes Service: securecheck-service (NodePort :30080)│
│ Load-balances across Ready Pods in Minikube              │
└──────────────┬─────────────────────────┬─────────────────┘
               │                         │
               ▼                         ▼
┌──────────────────────────┐  ┌──────────────────────────┐
│ Pod: securecheck-app-... │  │ Pod: securecheck-app-... │  (Stage 2 image on Stage 3 K8s)
│ Container: securecheck-  │  │ Container: securecheck-  │
│ app:latest (:5000)       │  │ app:latest (:5000)       │
└──────────────┬───────────┘  └──────────────┬───────────┘
               │                             │
               └──────────────┬──────────────┘
                              ▼  <VM_IP>:3306
               ┌─────────────────────────────┐
               │ Stage 1 Ubuntu VM           │
               │ Native mysql.service (:3306)│
               │ Storage: /var/lib/mysql     │
               └─────────────────────────────┘
```

**How all three techniques work together (and where Docker is):**
- **Virtual Machine (Stage 1) — Database Host:** Native `mysql.service` runs directly on the Ubuntu VM (`192.168.56.130:3306`, `/var/lib/mysql`). Stateful databases need durable disk storage and stable lifecycle isolation; keeping MySQL on the VM ensures data survives even if every Kubernetes Pod is deleted or scaled.
- **Containers / Docker (Stage 2) — Application Packaging & Runtime:** Every Kubernetes Pod in Stage 4 runs the **Docker container image (`securecheck-app:latest`)** built from [`Dockerfile`](Dockerfile) (and Minikube itself runs with `--driver=docker`). Stage 2's standalone `docker run` containers on port `5000` are separate; in Hybrid mode, Docker's role is packaging the reproducible Flask + frontend container image inside each Pod.
- **Kubernetes (Stage 3) — Orchestration:** Minikube runs `securecheck-app:latest` as a `Deployment` (`replicas: 2` -> `4`) behind `securecheck-service` (`NodePort: 30080`), providing self-healing, load balancing, and one-command scaling while connecting to the VM's MySQL at `192.168.56.130:3306`.

### 9.1 Hybrid Manifests (`k8s/hybrid/`)

| File | Resource | Purpose |
| :--- | :--- | :--- |
| [`k8s/hybrid/configmap.yaml`](k8s/hybrid/configmap.yaml) | `ConfigMap` (`securecheck-hybrid-config`) | Sets `DB_HOST` to the Ubuntu VM IP address (`DB_PORT=3306`, `DB_NAME=securecheck`) |
| [`k8s/hybrid/secret.yaml`](k8s/hybrid/secret.yaml) | `Secret` (`securecheck-hybrid-secrets`) | Stores `DB_USER` and `DB_PASSWORD` matching the VM's native MySQL user |
| [`k8s/hybrid/app-deployment.yaml`](k8s/hybrid/app-deployment.yaml) | `Deployment` (`securecheck-app`) | 2-replica Flask Deployment with `wait-for-vm-mysql` initContainer and health probes |
| [`k8s/hybrid/app-service.yaml`](k8s/hybrid/app-service.yaml) | `Service` (`securecheck-service`) | `NodePort` Service (`port: 5000` -> `nodePort: 30080`) |

### 9.2 One-Time Ubuntu VM MySQL Preparation (Stage 1 DB Access)

On the Ubuntu VM (`Docker-Host`), native MySQL listens only on `127.0.0.1` by default. Allow connections from the Minikube network and create the `'securecheck_user'@'%'` grant (Stage 1 Nginx/Gunicorn continues working via `127.0.0.1`):

```bash
# 1. Bind MySQL on all VM interfaces (so Minikube Pods can reach <VM_IP>:3306)
sudo sed -i 's/^\s*bind-address\s*=.*/bind-address = 0.0.0.0/' /etc/mysql/mysql.conf.d/mysqld.cnf
sudo systemctl restart mysql

# 2. Grant access to securecheck_user from the Minikube/Docker network
#    (Use the exact DB_PASSWORD configured in your VM .env file)
sudo mysql -e "CREATE USER IF NOT EXISTS 'securecheck_user'@'%' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';"
sudo mysql -e "ALTER USER 'securecheck_user'@'%' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';"
sudo mysql -e "GRANT ALL PRIVILEGES ON securecheck.* TO 'securecheck_user'@'%';"
sudo mysql -e "FLUSH PRIVILEGES;"

# 3. If UFW firewall is active, allow MySQL traffic from Minikube/Docker subnets
sudo ufw status
# If active:
# sudo ufw allow from 192.168.49.0/24 to any port 3306 proto tcp
```

### 9.3 Deploy & CLI Test (Hybrid Mode)

If Stage 3 (`k8s/`) is currently running in Minikube, stop Stage 3 first so there is no in-cluster `securecheck-db` Pod and `securecheck-app` runs solely in Hybrid mode:

```bash
# 1. Remove Stage 3 Kubernetes-only resources (ignore NotFound if clean)
kubectl delete -f k8s/ --ignore-not-found

# 2. Verify/update your Ubuntu VM IP in k8s/hybrid/configmap.yaml (pre-set to 192.168.56.130)
#    If your VM IP differs, update DB_HOST in k8s/hybrid/configmap.yaml (and DB_PASSWORD in k8s/hybrid/secret.yaml)
hostname -I

# 3. Ensure securecheck-app:latest is built in Minikube and apply Hybrid manifests
minikube image build -t securecheck-app:latest .
kubectl apply -f k8s/hybrid/
kubectl rollout status deployment/securecheck-app
kubectl get deployments,pods,svc

# 4. Verify Hybrid health and write a check through Kubernetes -> VM MySQL
K8S_URL="$(minikube service securecheck-service --url)"
curl -fsS "${K8S_URL}/api/health" && echo ""
curl -fsS -X POST "${K8S_URL}/api/checks" -H "Content-Type: application/json" -d '{"category":"strong"}' && echo ""
curl -fsS "${K8S_URL}/api/stats" && echo ""

# 5. Confirm the row was written to the VM's native MySQL database
sudo mysql -e "SELECT * FROM securecheck.daily_strength_stats;"

# 6. Show data survives Pod deletion (self-healing) and scale 2 -> 4 replicas
kubectl delete pod -l app=securecheck-app --wait=false
kubectl rollout status deployment/securecheck-app
curl -fsS "${K8S_URL}/api/stats" && echo ""

kubectl scale deployment/securecheck-app --replicas=4
kubectl rollout status deployment/securecheck-app
kubectl get pods -l app=securecheck-app
```

### 9.4 Verify Hybrid Mode Through the GUI (Windows Browser)

1. Forward port `8080` on the VM to `securecheck-service`:
   ```bash
   kubectl port-forward --address 0.0.0.0 svc/securecheck-service 8080:5000
   ```
2. Open **`http://192.168.56.130:8080/`** in your Windows browser (or `minikube service securecheck-service --url` inside the VM).
3. **Verify it is reading/writing the VM database (not an in-cluster DB):**
   - Open `http://192.168.56.130:8080/analytics` (Hybrid) and `http://192.168.56.130/analytics` (Stage 1 VM Nginx) — both show the **exact same counts**, while Docker (`http://192.168.56.130:5000/analytics`) keeps its own separate counts.
   - Submit a password check at `http://192.168.56.130:8080/` and refresh both `/analytics` pages — both increment together.
   - In another terminal, confirm no `securecheck-db` Pod exists (`kubectl get pods`), delete a `securecheck-app` Pod (`kubectl delete pod <pod-name>`), and refresh `http://192.168.56.130:8080/analytics` — all data remains intact.

### 9.5 Switching Between Kubernetes-Only (Stage 3) and Hybrid (Stage 4)

- **Return to Kubernetes-Only (Stage 3):**
  ```bash
  kubectl delete -f k8s/hybrid/ --ignore-not-found
  kubectl apply -f k8s/
  kubectl rollout status deployment/securecheck-db
  kubectl rollout status deployment/securecheck-app
  kubectl get deployments,pods,svc
  ```
  *(You will now see `securecheck-db` running inside Kubernetes again alongside `securecheck-app`, and `http://192.168.56.130:8080/analytics` uses Kubernetes' `securecheck-mysql-pvc` instead of the VM's MySQL.)*

- **Switch back to Hybrid (Stage 4):**
  ```bash
  kubectl delete -f k8s/ --ignore-not-found
  kubectl apply -f k8s/hybrid/
  kubectl rollout status deployment/securecheck-app
  kubectl get deployments,pods,svc
  ```

---

## 10. REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Checks Flask backend status and MySQL connectivity |
| `GET` | `/api/live` | Lightweight backend liveness check |
| `POST` | `/api/checks` | Accepts `{"category": "weak" \| "medium" \| "strong"}` and atomically increments today's count |
| `GET` | `/api/stats` | Returns overall totals and recent daily records |
| `GET` | `/api/stats/daily?days=14` | Returns chronological daily series for the dashboard chart |

---

## 11. Running Automated Tests

```powershell
python -m pytest backend\tests\test_api.py -v
```
