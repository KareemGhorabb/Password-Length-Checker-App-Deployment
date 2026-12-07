#!/usr/bin/env bash
# Automates deploying SecureCheck directly on an Ubuntu VM (no Docker):
#   Native MySQL Server + Python venv (Gunicorn/Flask) systemd service + Nginx reverse proxy.
# Idempotent: safe to re-run after pulling code updates.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Configuration (override via environment variables if desired) ---
SERVER_NAME="${SERVER_NAME:-_}"
APP_PORT="${APP_PORT:-5000}"

DB_NAME="${DB_NAME:-securecheck}"
DB_USER="${DB_USER:-securecheck_user}"
DB_PASSWORD="${DB_PASSWORD:-change_me_to_a_strong_password}"
MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-}"

SERVICE_NAME="securecheck"
SERVICE_USER="${SERVICE_USER:-$(stat -c '%U' "$PROJECT_DIR")}"
SERVICE_GROUP="${SERVICE_GROUP:-$(stat -c '%G' "$PROJECT_DIR")}"
VENV_DIR="${PROJECT_DIR}/.venv"
ENV_FILE="${PROJECT_DIR}/.env"

NGINX_AVAIL="/etc/nginx/sites-available/${SERVICE_NAME}"
NGINX_ENABLED="/etc/nginx/sites-enabled/${SERVICE_NAME}"
SYSTEMD_UNIT="/etc/systemd/system/${SERVICE_NAME}.service"

if [ "$(id -u)" -ne 0 ]; then
    SUDO="sudo"
else
    SUDO=""
fi

log() {
    printf '[vm-deploy] %s\n' "$*"
}

fail() {
    printf '[vm-deploy] ERROR: %s\n' "$*" >&2
    exit 1
}

install_packages() {
    local pkgs=(python3 python3-venv python3-pip mysql-server nginx curl)
    log "Updating apt and installing required packages: ${pkgs[*]}"
    $SUDO apt-get update -y
    DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y "${pkgs[@]}"

    $SUDO systemctl enable --now mysql
    $SUDO systemctl enable --now nginx
}

run_mysql_root() {
    if [ -n "$MYSQL_ROOT_PASSWORD" ]; then
        MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root "$@"
    else
        $SUDO mysql -u root "$@"
    fi
}

setup_mysql() {
    if [ ! -f "$PROJECT_DIR/database/schema.sql" ]; then
        fail "Missing $PROJECT_DIR/database/schema.sql"
    fi

    log "Applying database schema from database/schema.sql..."
    run_mysql_root < "$PROJECT_DIR/database/schema.sql"

    log "Configuring MySQL user '${DB_USER}' and privileges on '${DB_NAME}'..."
    local escaped_pw="${DB_PASSWORD//\'/\'\'}"
    run_mysql_root <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${escaped_pw}';
CREATE USER IF NOT EXISTS '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${escaped_pw}';
ALTER USER '${DB_USER}'@'localhost' IDENTIFIED BY '${escaped_pw}';
ALTER USER '${DB_USER}'@'127.0.0.1' IDENTIFIED BY '${escaped_pw}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'localhost';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL
}

find_python_310_plus() {
    local candidate
    for candidate in python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" >/dev/null 2>&1; then
            if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
                command -v "$candidate"
                return 0
            fi
        fi
    done

    if [ -x /usr/local/bin/uv ]; then
        local uv_py
        if uv_py="$(UV_PYTHON_INSTALL_DIR=/opt/python-uv /usr/local/bin/uv python find 3.12 2>/dev/null)"; then
            echo "$uv_py"
            return 0
        fi
    fi

    return 1
}

ensure_python_312() {
    if PYTHON_BIN="$(find_python_310_plus)"; then
        log "Using Python >= 3.10: ${PYTHON_BIN} ($("$PYTHON_BIN" --version))"
        return 0
    fi

    log "System Python is older than 3.10 (required by Flask==3.1.0 and type hints). Installing Python 3.12 via uv..."
    if [ ! -x /usr/local/bin/uv ]; then
        curl -LsSf https://astral.sh/uv/install.sh | $SUDO env UV_UNMANAGED_INSTALL=/usr/local/bin sh
    fi

    $SUDO mkdir -p /opt/python-uv
    $SUDO env UV_PYTHON_INSTALL_DIR=/opt/python-uv /usr/local/bin/uv python install 3.12
    $SUDO chmod -R a+rX /opt/python-uv

    PYTHON_BIN="$(UV_PYTHON_INSTALL_DIR=/opt/python-uv /usr/local/bin/uv python find 3.12)"
    log "Installed Python: ${PYTHON_BIN} ($("$PYTHON_BIN" --version))"
}

setup_python_app() {
    if [ ! -f "$PROJECT_DIR/backend/requirements.txt" ]; then
        fail "Missing $PROJECT_DIR/backend/requirements.txt"
    fi

    ensure_python_312

    # Recreate .venv if an older Python (< 3.10) venv already exists
    if [ -x "${VENV_DIR}/bin/python" ]; then
        if ! "${VENV_DIR}/bin/python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
            log "Removing existing Python < 3.10 virtual environment at ${VENV_DIR}..."
            rm -rf "$VENV_DIR"
        fi
    fi

    log "Creating/updating Python virtual environment in ${VENV_DIR}..."
    if [ ! -d "$VENV_DIR" ]; then
        if [ -x /usr/local/bin/uv ] && [[ "$PYTHON_BIN" == /opt/python-uv/* ]]; then
            UV_PYTHON_INSTALL_DIR=/opt/python-uv /usr/local/bin/uv venv --seed --python "$PYTHON_BIN" "$VENV_DIR"
        else
            "$PYTHON_BIN" -m venv "$VENV_DIR"
        fi
    fi

    "${VENV_DIR}/bin/pip" install --upgrade pip
    "${VENV_DIR}/bin/pip" install -r "$PROJECT_DIR/backend/requirements.txt" gunicorn

    log "Writing environment file: ${ENV_FILE}"
    cat > "$ENV_FILE" <<EOF
FLASK_ENV=production
FLASK_DEBUG=false
APP_HOST=127.0.0.1
APP_PORT=${APP_PORT}

DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=${DB_NAME}
DB_USER=${DB_USER}
DB_PASSWORD=${DB_PASSWORD}
EOF
    chmod 600 "$ENV_FILE"
    if [ "$(id -u)" -eq 0 ]; then
        chown -R "${SERVICE_USER}:${SERVICE_GROUP}" "$VENV_DIR" "$ENV_FILE"
    fi
}

setup_systemd_service() {
    log "Creating systemd service: ${SYSTEMD_UNIT} (running as ${SERVICE_USER}:${SERVICE_GROUP})"
    $SUDO tee "$SYSTEMD_UNIT" >/dev/null <<EOF
[Unit]
Description=SecureCheck Flask Application (Gunicorn)
After=network.target mysql.service
Requires=mysql.service

[Service]
Type=simple
User=${SERVICE_USER}
Group=${SERVICE_GROUP}
WorkingDirectory=${PROJECT_DIR}/backend
EnvironmentFile=${ENV_FILE}
ExecStart=${VENV_DIR}/bin/gunicorn --workers 2 --bind 127.0.0.1:${APP_PORT} --preload app:app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

    $SUDO systemctl daemon-reload
    $SUDO systemctl enable "$SERVICE_NAME"
    $SUDO systemctl restart "$SERVICE_NAME"

    log "Waiting for Gunicorn/Flask backend on 127.0.0.1:${APP_PORT}..."
    local attempt=0
    local max_attempts=20
    while [ "$attempt" -lt "$max_attempts" ]; do
        if curl -fsS "http://127.0.0.1:${APP_PORT}/api/health" >/dev/null 2>&1; then
            log "Backend is healthy and connected to local MySQL."
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 2
    done

    fail "Backend failed health check. Inspect logs with: $SUDO journalctl -u ${SERVICE_NAME} -n 50 --no-pager"
}

configure_nginx() {
    log "Writing Nginx reverse proxy config: ${NGINX_AVAIL}"
    $SUDO tee "$NGINX_AVAIL" >/dev/null <<EOF
server {
    listen 80;
    server_name ${SERVER_NAME};

    client_max_body_size 1m;

    location / {
        proxy_pass http://127.0.0.1:${APP_PORT};
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_connect_timeout 10s;
        proxy_read_timeout 60s;
    }
}
EOF

    $SUDO ln -sfn "$NGINX_AVAIL" "$NGINX_ENABLED"

    if [ "$SERVER_NAME" = "_" ] && [ -e /etc/nginx/sites-enabled/default ]; then
        log "Removing default Nginx site symlink to avoid port 80 conflict"
        $SUDO rm -f /etc/nginx/sites-enabled/default
    fi

    log "Validating and reloading Nginx..."
    $SUDO nginx -t
    $SUDO systemctl reload nginx

    if command -v ufw >/dev/null 2>&1 && $SUDO ufw status | grep -q "Status: active"; then
        log "Allowing HTTP/Nginx traffic through UFW..."
        $SUDO ufw allow 'Nginx Full' >/dev/null || $SUDO ufw allow 80/tcp >/dev/null
    fi
}

verify_deployment() {
    log "Verifying end-to-end health through Nginx (http://127.0.0.1/api/health)..."
    local health_response
    health_response="$(curl -fsS http://127.0.0.1/api/health)"
    log "Nginx health response: ${health_response}"

    if [ "$DB_PASSWORD" = "change_me_to_a_strong_password" ]; then
        log "WARNING: Default DB_PASSWORD is in use. Re-run with DB_PASSWORD='...' for production."
    fi

    log "Native VM deployment complete! Access the app at http://<VM-IP>/"
}

main() {
    install_packages
    setup_mysql
    setup_python_app
    setup_systemd_service
    configure_nginx
    verify_deployment
}

main "$@"
