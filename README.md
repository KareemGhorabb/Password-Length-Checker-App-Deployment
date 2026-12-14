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
├── k8s/                    # Kubernetes manifests (Deployment, Service, MySQL, PVC, ConfigMap, Secret)
│   └── hybrid/             # Stage 4: Service + Endpoints pointing to the database on the VM
├── scripts/                # Stage 4 hybrid scripts (VM DB setup, deploy, persistence test)
├── HYBRID_GUIDE.md         # Stage 4: hybrid deployment guide, diagram and measurements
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

### 8.5 Scale Back or Clean Up

```bash
# Scale back down to 2 replicas
kubectl scale deployment/securecheck-app --replicas=2

# Or remove all deployed Kubernetes resources
kubectl delete -f k8s/
```

---

## 9. REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Checks Flask backend status and MySQL connectivity |
| `GET` | `/api/live` | Lightweight backend liveness check |
| `POST` | `/api/checks` | Accepts `{"category": "weak" \| "medium" \| "strong"}` and atomically increments today's count |
| `GET` | `/api/stats` | Returns overall totals and recent daily records |
| `GET` | `/api/stats/daily?days=14` | Returns chronological daily series for the dashboard chart |

---

## 10. Running Automated Tests

```powershell
python -m pytest backend\tests\test_api.py -v
```


---

## 11. Hybrid Deployment (VM database + Kubernetes application)

Stage 4 combines all three techniques: **MySQL on the Ubuntu VM**, the **Docker image** built in Stage 2, run as a **Kubernetes Deployment** on minikube that connects to the VM's IP. Full guide, diagram and measurements: [`HYBRID_GUIDE.md`](HYBRID_GUIDE.md).

```bash
# On the VM (opens MySQL to the cluster; data is kept)
DB_PASSWORD='YOUR_STRONG_PASSWORD' ALLOWED_CIDR=192.168.56.0/24 ./scripts/hybrid-vm-db-setup.sh

# On the host (deploys the app to minikube, pointing to the VM)
VM_IP=<VM_IP> DB_PASSWORD='YOUR_STRONG_PASSWORD' ./scripts/deploy-hybrid.sh

# Prove data survives deletion of all application Pods
VM_IP=<VM_IP> DB_PASSWORD='YOUR_STRONG_PASSWORD' ./scripts/test-hybrid-persistence.sh
```
