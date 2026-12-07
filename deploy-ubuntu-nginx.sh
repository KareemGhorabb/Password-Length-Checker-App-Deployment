#!/usr/bin/env bash
# Automates deploying SecureCheck (Flask + MySQL in Docker) behind Nginx on Ubuntu.
# Idempotent: safe to re-run to rebuild/redeploy the app while preserving DB volume data.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Configuration (override via environment variables if desired) ---
SERVER_NAME="${SERVER_NAME:-_}"
APP_PORT="${APP_PORT:-5000}"

NETWORK_NAME="${NETWORK_NAME:-securecheck-net}"
VOLUME_NAME="${VOLUME_NAME:-securecheck-db-data}"
DB_CONTAINER="${DB_CONTAINER:-securecheck-db}"
APP_CONTAINER="${APP_CONTAINER:-securecheck-app}"
APP_IMAGE="${APP_IMAGE:-securecheck-app}"

DB_NAME="${DB_NAME:-securecheck}"
DB_USER="${DB_USER:-securecheck_user}"
DB_PASSWORD="${DB_PASSWORD:-change_me_to_a_strong_password}"
MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-root_secret}"

NGINX_SITE_NAME="securecheck"
NGINX_AVAIL="/etc/nginx/sites-available/${NGINX_SITE_NAME}"
NGINX_ENABLED="/etc/nginx/sites-enabled/${NGINX_SITE_NAME}"

if [ "$(id -u)" -ne 0 ]; then
    SUDO="sudo"
else
    SUDO=""
fi

log() {
    printf '[deploy] %s\n' "$*"
}

fail() {
    printf '[deploy] ERROR: %s\n' "$*" >&2
    exit 1
}

ensure_dependencies() {
    local need_update=0
    local pkgs=()

    if ! command -v curl >/dev/null 2>&1; then
        pkgs+=(curl)
        need_update=1
    fi

    if ! command -v nginx >/dev/null 2>&1; then
        pkgs+=(nginx)
        need_update=1
    fi

    if ! command -v docker >/dev/null 2>&1; then
        pkgs+=(docker.io)
        need_update=1
    fi

    if [ "$need_update" -eq 1 ]; then
        log "Installing missing packages: ${pkgs[*]}"
        $SUDO apt-get update -y
        DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y "${pkgs[@]}"
    fi

    $SUDO systemctl enable --now docker
    $SUDO systemctl enable --now nginx

    if docker info >/dev/null 2>&1; then
        DOCKER="docker"
    elif $SUDO docker info >/dev/null 2>&1; then
        DOCKER="$SUDO docker"
    else
        fail "Docker daemon is not reachable."
    fi
}

ensure_network_and_volume() {
    if ! $DOCKER network inspect "$NETWORK_NAME" >/dev/null 2>&1; then
        log "Creating Docker network: $NETWORK_NAME"
        $DOCKER network create "$NETWORK_NAME" >/dev/null
    else
        log "Docker network already exists: $NETWORK_NAME"
    fi

    if ! $DOCKER volume inspect "$VOLUME_NAME" >/dev/null 2>&1; then
        log "Creating Docker volume: $VOLUME_NAME"
        $DOCKER volume create "$VOLUME_NAME" >/dev/null
    else
        log "Docker volume already exists: $VOLUME_NAME"
    fi
}

ensure_database() {
    if [ ! -f "$PROJECT_DIR/database/schema.sql" ]; then
        fail "Missing $PROJECT_DIR/database/schema.sql"
    fi

    if $DOCKER ps -a --format '{{.Names}}' | grep -qx "$DB_CONTAINER"; then
        log "Existing DB container found ($DB_CONTAINER); starting it if stopped..."
        $DOCKER start "$DB_CONTAINER" >/dev/null
        # Ensure it is attached to the shared network
        if ! $DOCKER network inspect "$NETWORK_NAME" --format '{{range .Containers}}{{.Name}} {{end}}' | grep -qw "$DB_CONTAINER"; then
            $DOCKER network connect "$NETWORK_NAME" "$DB_CONTAINER"
        fi
    else
        log "Starting new MySQL container: $DB_CONTAINER"
        $DOCKER run -d \
            --name "$DB_CONTAINER" \
            --restart unless-stopped \
            --network "$NETWORK_NAME" \
            -e MYSQL_ROOT_PASSWORD="$MYSQL_ROOT_PASSWORD" \
            -e MYSQL_DATABASE="$DB_NAME" \
            -e MYSQL_USER="$DB_USER" \
            -e MYSQL_PASSWORD="$DB_PASSWORD" \
            -v "${VOLUME_NAME}:/var/lib/mysql" \
            -v "${PROJECT_DIR}/database/schema.sql:/docker-entrypoint-initdb.d/schema.sql:ro" \
            mysql:8.0 >/dev/null
    fi

    log "Waiting for MySQL ($DB_CONTAINER) to accept connections..."
    local attempt=0
    local max_attempts=30
    while [ "$attempt" -lt "$max_attempts" ]; do
        if $DOCKER exec -e MYSQL_PWD="$DB_PASSWORD" "$DB_CONTAINER" mysqladmin ping -h 127.0.0.1 -u "$DB_USER" --silent >/dev/null 2>&1; then
            log "MySQL is ready."
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 2
    done

    fail "MySQL did not become ready in time. Check: $DOCKER logs $DB_CONTAINER"
}

deploy_app_container() {
    if [ ! -f "$PROJECT_DIR/Dockerfile" ]; then
        fail "Missing $PROJECT_DIR/Dockerfile"
    fi

    log "Building Docker image: $APP_IMAGE"
    $DOCKER build -t "$APP_IMAGE" "$PROJECT_DIR"

    if $DOCKER ps -a --format '{{.Names}}' | grep -qx "$APP_CONTAINER"; then
        log "Replacing existing app container: $APP_CONTAINER"
        $DOCKER rm -f "$APP_CONTAINER" >/dev/null
    fi

    log "Starting app container ($APP_CONTAINER) bound to 127.0.0.1:${APP_PORT}"
    $DOCKER run -d \
        --name "$APP_CONTAINER" \
        --restart unless-stopped \
        --network "$NETWORK_NAME" \
        -p "127.0.0.1:${APP_PORT}:5000" \
        -e DB_HOST="$DB_CONTAINER" \
        -e DB_PORT=3306 \
        -e DB_NAME="$DB_NAME" \
        -e DB_USER="$DB_USER" \
        -e DB_PASSWORD="$DB_PASSWORD" \
        "$APP_IMAGE" >/dev/null

    log "Waiting for Flask backend health endpoint..."
    local attempt=0
    local max_attempts=20
    while [ "$attempt" -lt "$max_attempts" ]; do
        if curl -fsS "http://127.0.0.1:${APP_PORT}/api/health" >/dev/null 2>&1; then
            log "Flask backend is healthy and connected to MySQL."
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 2
    done

    fail "App health check failed. Inspect logs with: $DOCKER logs $APP_CONTAINER"
}

configure_nginx() {
    log "Writing Nginx site configuration: $NGINX_AVAIL"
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

    # Avoid default site conflict when catching all hostnames on port 80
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
    log "Verifying end-to-end response through Nginx (http://127.0.0.1/api/health)..."
    local health_response
    health_response="$(curl -fsS http://127.0.0.1/api/health)"
    log "Nginx health response: $health_response"

    if [ "$DB_PASSWORD" = "change_me_to_a_strong_password" ] || [ "$MYSQL_ROOT_PASSWORD" = "root_secret" ]; then
        log "WARNING: Default database passwords are in use. Set DB_PASSWORD and MYSQL_ROOT_PASSWORD for production."
    fi

    log "Deployment complete! Open http://<VM-IP>/ in your browser."
}

main() {
    ensure_dependencies
    ensure_network_and_volume
    ensure_database
    deploy_app_container
    configure_nginx
    verify_deployment
}

main "$@"
