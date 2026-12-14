# SecureCheck — Project & Deployment Context

Use this file to restore context after restarting your device or starting a new chat session.
- **Conversation ID:** `6f862b9e-7860-462b-8c67-99a4c0ddb668`
- **Workspace:** `C:\Users\karee\Downloads\Password-Length-Checker-App-Deployment`
- **Ubuntu Target Host:** `Docker-Host` (Ubuntu 20.04 `focal`, MySQL 8.0, Nginx 1.18, Docker)

---

## 1. Repository Artifacts Added
- `Dockerfile` — Builds `securecheck-app` (`python:3.12-slim`), installs `backend/requirements.txt`, copies `backend/` and `frontend/`, excludes `.env`, runs as non-root `appuser` on port `5000`, healthcheck on `/api/live`.
- `deploy-docker.sh` — Automates two-container Docker deployment (`securecheck-net` network, `securecheck-db-data` volume, `securecheck-db` MySQL 8.0 container, `securecheck-app` container on port `5000`).
- `deploy-ubuntu-nginx.sh` — Automates native VM deployment (installs `python3`, `mysql-server`, `nginx`, provisions Python 3.12 via `uv` in `/opt/python-uv` because Ubuntu 20.04 ships Python 3.8.2 while `Flask==3.1.0` and `| None` type hints require Python >= 3.10, sets up `.venv` + `gunicorn` systemd service `securecheck.service` on `127.0.0.1:5001`, and configures Nginx on port `80`).
- `README.md` — Updated with both Section 6 (Ubuntu VM + Nginx from `UBUNTU_SETUP.md` & `deploy-ubuntu-nginx.sh`) and Section 7 (Docker containers & `deploy-docker.sh`).
- `SecureCheck-Docker-Deployment-Guide.pdf` — 3-page repeatable deployment guide for the Docker setup.
- `SecureCheck-VM-vs-Containers-Comparison.pdf` — 2-page comparison & architecture diagram for the cloud project discussion.

---

## 2. Two Side-by-Side Deployments on `Docker-Host`

| Deployment | Entry Port | App Process / Runtime | Database & Storage |
| :--- | :--- | :--- | :--- |
| **Native VM (Nginx)** | `0.0.0.0:80` | Nginx -> Gunicorn (`127.0.0.1:5001`, `securecheck.service`, `.venv` Python 3.12) | Native `mysql.service` (`127.0.0.1:3306`, host `/var/lib/mysql`, `.env`) |
| **Docker Containers** | `0.0.0.0:5000` | `securecheck-app` (`python:3.12-slim` -> `backend/app.py`) | `securecheck-db` (`mysql:8.0`) on `securecheck-net`, persisted in `securecheck-db-data` (`/var/lib/docker/volumes/securecheck-db-data/_data`) |

### Key Gotchas Resolved
- **Port collision solved:** `deploy-ubuntu-nginx.sh` defaults `APP_PORT=5001` behind Nginx (`:80`) so it does not collide with `securecheck-app` on `:5000`.
- **Ubuntu 20.04 Python version solved:** `deploy-ubuntu-nginx.sh` installs `uv` (`/usr/local/bin/uv`) + Python 3.12 (`/opt/python-uv`) when system `python3` is `< 3.10`.
- **MySQL volume password behavior:** `MYSQL_PASSWORD` in `docker run` only initializes an empty `securecheck-db-data` volume; subsequent runs read the password from MySQL's `mysql.user` table inside `/var/lib/mysql`. Both `securecheck-app` and `securecheck-db` were verified aligned using the configured `DB_PASSWORD` (default dev placeholder in scripts: `change_me_to_a_strong_password`).

---

## 3. Verified State Before Reboot
- `curl http://localhost/api/health` -> `{"database":"connected","service":"securecheck-api","status":"ok"}`
- `curl http://localhost:5000/api/health` -> `{"database":"connected","service":"securecheck-api","status":"ok"}`
- `sudo ss -tulpn | grep 5001` -> `gunicorn` listening on `127.0.0.1:5001`
- `http://localhost/api/stats` and `http://localhost:5000/api/stats` returned independent DB counts.
- `docker restart securecheck-db securecheck-app` preserved recorded checks in `securecheck-db-data`.
- Both Docker containers (`--restart unless-stopped`) and VM services (`systemctl enable` for `mysql`, `nginx`, `securecheck`, `docker`) are configured to start automatically after a VM reboot.

---

## 4. Quick Demo / Check Commands After Reboot
```bash
sudo ss -tulpn | grep -E ':(80|5000|5001)\b'
docker ps
sudo systemctl status securecheck --no-pager
curl http://localhost/api/health && curl http://localhost/api/stats
curl http://localhost:5000/api/health && curl http://localhost:5000/api/stats
docker inspect securecheck-db --format '{{json .Mounts}}'
docker network inspect securecheck-net
docker exec securecheck-app getent hosts securecheck-db
```
