#!/usr/bin/env bash
# Automates the containerized SecureCheck deployment:
#   1. Creates Docker network (securecheck-net) and persistent volume (securecheck-db-data)
#   2. Runs MySQL 8.0 container (securecheck-db) with schema.sql and the named volume
#   3. Builds the Flask app image from Dockerfile and runs securecheck-app on the same network
# Idempotent: safe to re-run to rebuild/redeploy the app while preserving DB volume data.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Configuration (override via environment variables if desired) ---
NETWORK_NAME="${NETWORK_NAME:-securecheck-net}"
VOLUME_NAME="${VOLUME_NAME:-securecheck-db-data}"
DB_CONTAINER="${DB_CONTAINER:-securecheck-db}"
APP_CONTAINER="${APP_CONTAINER:-securecheck-app}"
APP_IMAGE="${APP_IMAGE:-securecheck-app}"
HOST_PORT="${HOST_PORT:-5000}"

DB_NAME="${DB_NAME:-securecheck}"
DB_USER="${DB_USER:-securecheck_user}"
DB_PASSWORD="${DB_PASSWORD:-change_me_to_a_strong_password}"
MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-root_secret}"

if [ "$(id -u)" -ne 0 ]; then
    SUDO="sudo"
else
    SUDO=""
fi

log() {
    printf '[docker-deploy] %s\n' "$*"
}

fail() {
    printf '[docker-deploy] ERROR: %s\n' "$*" >&2
    exit 1
}

ensure_docker() {
    if ! command -v docker >/dev/null 2>&1; then
        if command -v apt-get >/dev/null 2>&1; then
            log "Docker not found; installing docker.io..."
            $SUDO apt-get update -y
            DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y docker.io
            $SUDO systemctl enable --now docker
        else
            fail "Docker is not installed. Please install Docker Engine and re-run."
        fi
    elif command -v systemctl >/dev/null 2>&1; then
        $SUDO systemctl enable --now docker >/dev/null 2>&1 || true
    fi

    if docker info >/dev/null 2>&1; then
        DOCKER="docker"
    elif $SUDO docker info >/dev/null 2>&1; then
        DOCKER="$SUDO docker"
    else
        fail "Docker daemon is not running or not reachable."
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
        if ! $DOCKER network inspect "$NETWORK_NAME" --format '{{range .Containers}}{{.Name}} {{end}}' | grep -qw "$DB_CONTAINER"; then
            $DOCKER network connect "$NETWORK_NAME" "$DB_CONTAINER"
        fi
    else
        log "Starting MySQL container: $DB_CONTAINER"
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

    log "Building application image: $APP_IMAGE"
    $DOCKER build -t "$APP_IMAGE" "$PROJECT_DIR"

    if $DOCKER ps -a --format '{{.Names}}' | grep -qx "$APP_CONTAINER"; then
        log "Replacing existing app container: $APP_CONTAINER"
        $DOCKER rm -f "$APP_CONTAINER" >/dev/null
    fi

    log "Starting application container ($APP_CONTAINER) on port ${HOST_PORT} -> 5000"
    $DOCKER run -d \
        --name "$APP_CONTAINER" \
        --restart unless-stopped \
        --network "$NETWORK_NAME" \
        -p "${HOST_PORT}:5000" \
        -e DB_HOST="$DB_CONTAINER" \
        -e DB_PORT=3306 \
        -e DB_NAME="$DB_NAME" \
        -e DB_USER="$DB_USER" \
        -e DB_PASSWORD="$DB_PASSWORD" \
        "$APP_IMAGE" >/dev/null
}

verify_deployment() {
    log "Waiting for Flask backend health endpoint (http://127.0.0.1:${HOST_PORT}/api/health)..."
    local attempt=0
    local max_attempts=20
    local health_response=""

    while [ "$attempt" -lt "$max_attempts" ]; do
        if command -v curl >/dev/null 2>&1; then
            if health_response="$(curl -fsS "http://127.0.0.1:${HOST_PORT}/api/health" 2>/dev/null)"; then
                log "Health check passed: $health_response"
                break
            fi
        else
            if health_response="$($DOCKER exec "$APP_CONTAINER" python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/api/health', timeout=3).read().decode())" 2>/dev/null)"; then
                log "Health check passed: $health_response"
                break
            fi
        fi
        attempt=$((attempt + 1))
        sleep 2
    done

    if [ -z "$health_response" ]; then
        fail "Health check did not pass in time. Check: $DOCKER logs $APP_CONTAINER"
    fi

    log "Running containers:"
    $DOCKER ps --filter "name=^/${DB_CONTAINER}$" --filter "name=^/${APP_CONTAINER}$"

    if [ "$DB_PASSWORD" = "change_me_to_a_strong_password" ] || [ "$MYSQL_ROOT_PASSWORD" = "root_secret" ]; then
        log "WARNING: Default database passwords are in use. Set DB_PASSWORD and MYSQL_ROOT_PASSWORD for production."
    fi

    log "Containerized deployment complete! Open http://<HOST-IP>:${HOST_PORT}/"
}

main() {
    ensure_docker
    ensure_network_and_volume
    ensure_database
    deploy_app_container
    verify_deployment
}

main "$@"
