#!/usr/bin/env bash
# HYBRID MODEL - run this ON THE UBUNTU VM (Stage 1 VM).
# Makes the VM's MySQL reachable from the Kubernetes cluster:
#   1. MySQL listens on all interfaces (not only 127.0.0.1)
#   2. The app user may connect from other hosts ('%')
#   3. Firewall (ufw) allows port 3306 if ufw is active
# Idempotent. The existing data in the 'securecheck' database is NOT touched.
#
# Usage:  DB_PASSWORD='same-as-before' ./scripts/hybrid-vm-db-setup.sh
#         ALLOWED_CIDR=192.168.56.0/24 restricts the firewall rule (recommended).

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB_NAME="${DB_NAME:-securecheck}"
DB_USER="${DB_USER:-securecheck_user}"
DB_PASSWORD="${DB_PASSWORD:-change_me_to_a_strong_password}"
MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-}"
ALLOWED_CIDR="${ALLOWED_CIDR:-}"          # e.g. 192.168.56.0/24 ; empty = any source
CONF=/etc/mysql/mysql.conf.d/zz-hybrid.cnf # 'zz' so it is read last and wins

SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
log() { printf '[hybrid-vm] %s\n' "$*"; }

run_mysql_root() {
    if [ -n "$MYSQL_ROOT_PASSWORD" ]; then MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root "$@"
    else $SUDO mysql -u root "$@"; fi
}

command -v mysql >/dev/null || { echo "MySQL is not installed. Run deploy-ubuntu-nginx.sh first (Stage 1)." >&2; exit 1; }

log "1/4 Binding MySQL to 0.0.0.0:3306 via $CONF"
printf '[mysqld]\nbind-address = 0.0.0.0\nmysqlx-bind-address = 127.0.0.1\n' | $SUDO tee "$CONF" >/dev/null
$SUDO systemctl restart mysql

log "2/4 Creating/updating user '${DB_USER}'@'%' on database '${DB_NAME}'"
escaped_pw="${DB_PASSWORD//\'/\'\'}"
run_mysql_root <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'%' IDENTIFIED BY '${escaped_pw}';
ALTER USER '${DB_USER}'@'%' IDENTIFIED BY '${escaped_pw}';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'%';
FLUSH PRIVILEGES;
SQL
# make sure the table exists (no-op if Stage 1 already created it)
[ -f "$PROJECT_DIR/database/schema.sql" ] && run_mysql_root < "$PROJECT_DIR/database/schema.sql"

log "3/4 Firewall"
if command -v ufw >/dev/null && $SUDO ufw status | grep -q "Status: active"; then
    if [ -n "$ALLOWED_CIDR" ]; then $SUDO ufw allow from "$ALLOWED_CIDR" to any port 3306 proto tcp
    else $SUDO ufw allow 3306/tcp; fi
else
    log "ufw not active - nothing to open."
fi

log "4/4 Verification"
$SUDO ss -tlnp | grep ':3306' || true
echo
log "VM IP addresses (use the one the host/minikube can reach):"
hostname -I
echo
log "Done. Test from the host:  mysql -h <VM_IP> -u ${DB_USER} -p ${DB_NAME}   (or: nc -zv <VM_IP> 3306)"
