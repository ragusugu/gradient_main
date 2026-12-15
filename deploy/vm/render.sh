#!/usr/bin/env bash
# Render the systemd unit templates for this VM into OUT_DIR. Installs nothing.
#
#   APP_DIR=/path/to/this/checkout KEY_VAULT=my-vault deploy/vm/render.sh OUT_DIR
#
# Optional: APP_USER (default: current user), HOME_DIR (default: that user's home).
# Values must not contain "#" (used as the sed delimiter).
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
out=${1:?usage: APP_DIR=... KEY_VAULT=... render.sh OUT_DIR}
: "${APP_DIR:?set APP_DIR to the checkout the service runs from}"
: "${KEY_VAULT:?set KEY_VAULT to the Azure Key Vault name}"
APP_USER=${APP_USER:-$(id -un)}
HOME_DIR=${HOME_DIR:-$(getent passwd "$APP_USER" | cut -d: -f6)}

render() {
  sed -e "s#@APP_DIR@#${APP_DIR}#g" \
      -e "s#@HOME@#${HOME_DIR}#g" \
      -e "s#@APP_USER@#${APP_USER}#g" \
      -e "s#@KEY_VAULT@#${KEY_VAULT}#g" "$1"
}

mkdir -p "$out/gradient-main-api.service.d"
render "$here/gradient-main-api.service.in" > "$out/gradient-main-api.service"
render "$here/gradient-main-api.postgres.conf.in" \
  > "$out/gradient-main-api.service.d/postgres.conf"
echo "rendered into $out"
