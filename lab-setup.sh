#!/usr/bin/env bash
#
# lab-setup.sh - Configuración de una sala de computación.
#
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ignacio Saavedra
#
# Configura el equipo como Profesor (servidor Epoptes) o como Alumno
# (cliente Epoptes + bloqueo de distracciones, cuentas, USBGuard...).
#
# Uso rápido:
#   sudo ./lab-setup.sh                              # modo interactivo
#   sudo ./lab-setup.sh --role profesor
#   sudo ./lab-setup.sh --config perfiles/sala.json --yes
#   sudo ./lab-setup.sh --config perfiles/sala.json --dry-run
#   sudo ./lab-setup.sh --revert --yes
#
# El perfil JSON completo está documentado en README.md y en
# profiles/ejemplo.json.

set -Eeuo pipefail

VERSION="2.1.0"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------------------------------------------------------------------------
# Valores por defecto (se pueden sobrescribir con --config perfil.json)
# ---------------------------------------------------------------------------
ROLE=""
CONFIG_FILE=""
DRY_RUN=0
ASSUME_YES=0
VERBOSE=0
REVERT=0
USB_ACTION=""
USB_MINUTES=""
LOG_FILE="${LAB_SETUP_LOG:-}"

TEACHER_HOSTNAME="profesor"
TEACHER_HOST=""
TEACHER_IP=""
NETWORK_METHOD="dhcp"
STATIC_IP=""
STATIC_GATEWAY=""
STATIC_DNS=""
EPOPTES_USER="${SUDO_USER:-${USER:-root}}"
COMMON_PASSWORD=""
FORCE_PASSWORD_CHANGE="false"
STUDENT_SHELL="/bin/bash"
ALUMNOS_GROUP="alumnos"
BLOCK_MODE="hosts"
BROWSER_POLICIES="true"
VSCODE_MODE="auto"
USBGUARD_MODE="new-devices"
FORCE_XORG="true"
UPGRADE="false"
UNATTENDED_UPGRADES="false"
INSTALL_GUI_DEPS="true"

STUDENT_USERS=()
STUDENT_PASSWORDS=()
BLOCK_DOMAINS=()
PACKAGES=()

# Dominios bloqueados por defecto (juegos, streaming, distracción).
DEFAULT_BLOCK_DOMAINS=(
  "roblox.com"
  "minecraft.net"
  "store.steampowered.com"
  "poki.com"
  "crazygames.com"
  "twitch.tv"
  "friv.com"
  "y8.com"
)

# Paquetes de programación por defecto.
DEFAULT_PACKAGES=(
  git
  build-essential
  python3
  python3-pip
  python3-venv
  default-jdk
)

# Estado persistente (backups para --revert).
STATE_DIR="/var/lib/lab-setup"
HOSTS_BEGIN="# BEGIN LAB-SETUP (managed block, do not edit)"
HOSTS_END="# END LAB-SETUP"
CLIENT_CONF_DIR="/etc/epoptes/client"
CLIENT_CONF_OLD="/etc/epoptes/client.conf"
REINICIO_PENDIENTE=0

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
log()  { printf '%s\n' "$*"; }
warn() { printf 'Aviso: %s\n' "$*"; }
die()  { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

on_error() {
  local ec=$1 line=$2 cmd=$3
  printf '\nERROR (línea %s): el comando falló con código %s:\n  %s\n' \
    "$line" "$ec" "$cmd" >&2
  exit "$ec"
}
trap 'on_error $? $LINENO "$BASH_COMMAND"' ERR

need_cmd() { command -v "$1" >/dev/null 2>&1; }

usage() {
  cat <<EOF
lab-setup $VERSION - Configuración de una sala de computación (Epoptes)

Uso: sudo ./lab-setup.sh [OPCIONES]

Opciones:
  --role profesor|alumno   Rol del equipo. Si se omite, se pregunta o se
                           toma del perfil.
  --config ARCHIVO         Perfil JSON con toda la configuración.
  --dry-run                Muestra lo que haría sin cambiar nada.
  --yes                    No pregunta nada; usa los valores del perfil.
  --verbose                Muestra cada comando ejecutado.
  --revert                 Restaura los archivos modificados por lab-setup.
  --usb ACCION [MIN]       Controla los pendrives USB de este equipo:
                           allow, allow MIN, block o status.
  --help                   Muestra esta ayuda.
  --version                Muestra la versión.

Ejemplos:
  sudo ./lab-setup.sh
  sudo ./lab-setup.sh --role profesor
  sudo ./lab-setup.sh --config profiles/ejemplo.json --yes
  sudo ./lab-setup.sh --config profiles/ejemplo.json --dry-run
EOF
}

run() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] %s\n' "$*"
    return 0
  fi
  if [ "$VERBOSE" -eq 1 ]; then printf '+ %s\n' "$*"; fi
  "$@"
}

run_ok() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] %s\n' "$*"
    return 0
  fi
  if [ "$VERBOSE" -eq 1 ]; then printf '+ %s\n' "$*"; fi
  "$@" || true
}

# ---------------------------------------------------------------------------
# Backups y archivos gestionados (para --revert)
# ---------------------------------------------------------------------------
backup_file() {
  local f=$1 dest
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] backup de %s\n' "$f"
    return 0
  fi
  mkdir -p "$STATE_DIR/backups"
  if [ -e "$f" ]; then
    dest="$STATE_DIR/backups/${f//\//_}"
    if [ ! -e "$dest" ]; then cp -a "$f" "$dest"; fi
    if ! grep -qxF "$f" "$STATE_DIR/backed-files" 2>/dev/null; then
      printf '%s\n' "$f" >> "$STATE_DIR/backed-files"
    fi
  else
    if ! grep -qxF "$f" "$STATE_DIR/created-files" 2>/dev/null; then
      printf '%s\n' "$f" >> "$STATE_DIR/created-files"
    fi
  fi
}

# write_file RUTA  (contenido por stdin)
write_file() {
  local f=$1 tmp
  backup_file "$f"
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] escribir %s:\n' "$f"
    sed 's/^/    /'
    return 0
  fi
  mkdir -p "$(dirname "$f")"
  tmp=$(mktemp)
  cat > "$tmp"
  mv "$tmp" "$f"
}

# ---------------------------------------------------------------------------
# Lectura de perfiles JSON (requiere python3, presente en Ubuntu/Debian)
# ---------------------------------------------------------------------------
require_python() {
  if need_cmd python3; then return 0; fi
  log ">> Instalando python3 (necesario para los perfiles JSON)..."
  if [ "$DRY_RUN" -eq 1 ]; then
    log "[dry-run] apt-get install -y python3"
  else
    apt-get install -y python3
  fi
  need_cmd python3 || die "python3 es necesario para leer perfiles JSON (--config)."
}

json_get() { # ARCHIVO CLAVE.PUNTO VALOR_POR_DEFECTO
  python3 - "$1" "$2" "${3-}" <<'PY'
import json, sys
path, key, default = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    print(default)
    raise SystemExit(0)
cur = data
for part in key.split("."):
    if isinstance(cur, dict) and part in cur:
        cur = cur[part]
    else:
        print(default)
        raise SystemExit(0)
if cur is None:
    print(default)
elif isinstance(cur, bool):
    print("true" if cur else "false")
elif isinstance(cur, (int, float)):
    print(cur)
elif isinstance(cur, str):
    print(cur)
else:
    print(json.dumps(cur))
PY
}

json_lines() { # ARCHIVO CLAVE  -> un elemento por línea
  python3 - "$1" "$2" <<'PY'
import json, sys
path, key = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    raise SystemExit(0)
cur = data
for part in key.split("."):
    cur = cur.get(part) if isinstance(cur, dict) else None
if isinstance(cur, list):
    for item in cur:
        print(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False))
PY
}

json_students() { # ARCHIVO -> usuario<TAB>contraseña por línea
  python3 - "$1" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    raise SystemExit(0)
students = data.get("students")
if not isinstance(students, list):
    raise SystemExit(0)
for st in students:
    if isinstance(st, str):
        print(f"{st}\t")
    elif isinstance(st, dict):
        user = str(st.get("user", "")).strip()
        pwd = str(st.get("password", "") or "")
        if user:
            print(f"{user}\t{pwd}")
PY
}

cfg() { # CLAVE DEFECTO
  local key=$1 def=${2-}
  if [ -z "$CONFIG_FILE" ]; then printf '%s' "$def"; return 0; fi
  json_get "$CONFIG_FILE" "$key" "$def"
}

cfg_bool() { # CLAVE DEFECTO
  local v
  v=$(cfg "$1" "$2")
  case "$v" in
    true|1|yes|si|sí) printf 'true' ;;
    *)                printf 'false' ;;
  esac
}

# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------
while [ "$#" -gt 0 ]; do
  case "$1" in
    --role)    ROLE="${2:-}"; shift 2 ;;
    --config)  CONFIG_FILE="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --yes|-y)  ASSUME_YES=1; shift ;;
    --verbose|-v) VERBOSE=1; shift ;;
    --revert)  REVERT=1; shift ;;
    --usb)
      USB_ACTION="status"
      shift
      if [ "$#" -gt 0 ] && [ "${1#--}" = "$1" ]; then USB_ACTION="$1"; shift; fi
      if [ "$#" -gt 0 ] && [[ "$1" =~ ^[0-9]+$ ]]; then USB_MINUTES="$1"; shift; fi
      ;;
    --help|-h) usage; exit 0 ;;
    --version) printf 'lab-setup %s\n' "$VERSION"; exit 0 ;;
    *) printf 'Opción desconocida: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

if [ "$EUID" -ne 0 ] && [ "$DRY_RUN" -eq 0 ] && [ "$USB_ACTION" != "status" ]; then
  printf 'Este script necesita permisos de administrador.\nEjecútalo como: sudo %s\n' "$0" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Log y bloqueo de instancia
# ---------------------------------------------------------------------------
if [ -z "$LOG_FILE" ]; then
  if [ "$EUID" -eq 0 ]; then LOG_FILE="/var/log/lab-setup.log"
  else LOG_FILE="${TMPDIR:-/tmp}/lab-setup.log"; fi
fi
mkdir -p "$(dirname "$LOG_FILE")" 2>/dev/null || true
if ( : >> "$LOG_FILE" ) 2>/dev/null; then
  exec > >(tee -a "$LOG_FILE") 2>&1
else
  warn "No se puede escribir el log en $LOG_FILE; se usa /tmp/lab-setup.log."
  LOG_FILE="/tmp/lab-setup.log"
  exec > >(tee -a "$LOG_FILE") 2>&1
fi

log "lab-setup $VERSION - $(date '+%Y-%m-%d %H:%M:%S')"
log "Log: $LOG_FILE"

LOCK_FILE="/run/lab-setup.lock"
if [ "$EUID" -ne 0 ]; then LOCK_FILE="/tmp/lab-setup.lock"; fi
exec 9>"$LOCK_FILE"
if ! flock -n 9; then die "Otra instancia de lab-setup está en ejecución."; fi

# ---------------------------------------------------------------------------
# Comprobaciones del sistema
# ---------------------------------------------------------------------------
if ! need_cmd apt-get; then
  if [ "$DRY_RUN" -eq 1 ]; then
    warn "apt-get no existe en este sistema; el dry-run sigue sin validar paquetes."
  else
    die "Este script requiere una distribución basada en Debian/Ubuntu (apt-get)."
  fi
fi

if [ "$DRY_RUN" -eq 0 ]; then
  if ! timeout 6 bash -c '</dev/tcp/1.1.1.1/443' 2>/dev/null; then
    warn "No se detecta conexión a internet; las instalaciones pueden fallar."
  fi
fi

# ---------------------------------------------------------------------------
# Perfil de configuración
# ---------------------------------------------------------------------------
load_config() {
  [ -n "$CONFIG_FILE" ] || return 0
  [ -f "$CONFIG_FILE" ] || die "No existe el perfil: $CONFIG_FILE"
  require_python
  if ! python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$CONFIG_FILE" 2>/dev/null; then
    die "El perfil no es JSON válido: $CONFIG_FILE"
  fi

  ROLE="${ROLE:-$(cfg role '')}"
  TEACHER_HOSTNAME=$(cfg teacher_hostname "$TEACHER_HOSTNAME")
  TEACHER_HOST=$(cfg teacher_host "$TEACHER_HOST")
  TEACHER_IP=$(cfg teacher_ip "$TEACHER_IP")
  NETWORK_METHOD=$(cfg network_method "$NETWORK_METHOD")
  STATIC_IP=$(cfg static_ip "$STATIC_IP")
  STATIC_GATEWAY=$(cfg static_gateway "$STATIC_GATEWAY")
  STATIC_DNS=$(cfg static_dns "$STATIC_DNS")
  EPOPTES_USER=$(cfg epoptes_user "$EPOPTES_USER")
  COMMON_PASSWORD=$(cfg common_password "$COMMON_PASSWORD")
  FORCE_PASSWORD_CHANGE=$(cfg_bool force_password_change "$FORCE_PASSWORD_CHANGE")
  STUDENT_SHELL=$(cfg student_shell "$STUDENT_SHELL")
  BLOCK_MODE=$(cfg block_mode "$BLOCK_MODE")
  BROWSER_POLICIES=$(cfg_bool browser_policies "$BROWSER_POLICIES")
  VSCODE_MODE=$(cfg vscode "$VSCODE_MODE")
  USBGUARD_MODE=$(cfg usbguard_mode "$USBGUARD_MODE")
  FORCE_XORG=$(cfg_bool force_xorg "$FORCE_XORG")
  UPGRADE=$(cfg_bool upgrade "$UPGRADE")
  UNATTENDED_UPGRADES=$(cfg_bool unattended_upgrades "$UNATTENDED_UPGRADES")
  INSTALL_GUI_DEPS=$(cfg_bool install_gui_deps "$INSTALL_GUI_DEPS")

  mapfile -t STUDENT_USERS < <(json_students "$CONFIG_FILE" | cut -f1)
  mapfile -t STUDENT_PASSWORDS < <(json_students "$CONFIG_FILE" | cut -f2)

  mapfile -t BLOCK_DOMAINS < <(json_lines "$CONFIG_FILE" blocked_domains)
  mapfile -t PACKAGES < <(json_lines "$CONFIG_FILE" packages)
}

load_config

TEACHER_HOST="${TEACHER_HOST:-${TEACHER_HOSTNAME}.local}"

if [ ${#STUDENT_USERS[@]} -eq 0 ]; then
  STUDENT_USERS=("TerceroTP" "CuartoTP" "Visitas")
fi
if [ ${#BLOCK_DOMAINS[@]} -eq 0 ]; then
  BLOCK_DOMAINS=("${DEFAULT_BLOCK_DOMAINS[@]}")
fi
if [ ${#PACKAGES[@]} -eq 0 ]; then
  PACKAGES=("${DEFAULT_PACKAGES[@]}")
fi

# ---------------------------------------------------------------------------
# --revert
# ---------------------------------------------------------------------------
remove_hosts_block() {
  [ -f /etc/hosts ] || return 0
  if grep -qF "$HOSTS_BEGIN" /etc/hosts; then
    log ">> Quitando el bloque gestionado de /etc/hosts..."
    backup_file /etc/hosts
    if [ "$DRY_RUN" -eq 0 ]; then
      local tmp
      tmp=$(mktemp)
      awk -v b="$HOSTS_BEGIN" -v e="$HOSTS_END" '
        $0 == b { skip = 1; next }
        $0 == e { skip = 0; next }
        !skip
      ' /etc/hosts > "$tmp"
      cat "$tmp" > /etc/hosts
      rm -f "$tmp"
    fi
  fi
}

do_revert() {
  local f dest
  if [ "$ASSUME_YES" -eq 0 ] && [ -t 0 ]; then
    read -rp "¿Restaurar los archivos modificados por lab-setup? [s/N] " r
    case "$r" in s|S|si|sí|y|Y|yes) ;; *) log "Cancelado."; return 0 ;; esac
  fi

  log "== Revirtiendo cambios de lab-setup =="
  remove_hosts_block

  if [ -f "$STATE_DIR/backed-files" ]; then
    while IFS= read -r f; do
      dest="$STATE_DIR/backups/${f//\//_}"
      if [ -e "$dest" ]; then
        log ">> Restaurando $f"
        if [ "$DRY_RUN" -eq 0 ]; then cp -a "$dest" "$f"; fi
      fi
    done < "$STATE_DIR/backed-files"
  else
    log "   No hay archivos respaldados."
  fi

  if [ -f "$STATE_DIR/created-files" ]; then
    while IFS= read -r f; do
      if [ -e "$f" ]; then
        log ">> Eliminando $f (creado por lab-setup)"
        if [ "$DRY_RUN" -eq 0 ]; then rm -f "$f"; fi
      fi
    done < "$STATE_DIR/created-files"
  fi

  if [ -f /etc/dnsmasq.d/lab-setup.conf ]; then
    log ">> Eliminando /etc/dnsmasq.d/lab-setup.conf"
    if [ "$DRY_RUN" -eq 0 ]; then rm -f /etc/dnsmasq.d/lab-setup.conf; fi
  fi

  log ""
  log "Reversión terminada. Revisa /etc/hosts y reinicia los servicios"
  log "afectados (avahi-daemon, usbguard, epoptes-client, dnsmasq) si aplica."
  log "Las cuentas de alumno creadas NO se eliminan automáticamente."
}

if [ "$REVERT" -eq 1 ]; then
  do_revert
  exit 0
fi

# ---------------------------------------------------------------------------
# Control de USB en el aula (--usb / comando lab-usb)
# ---------------------------------------------------------------------------
usb_control() {
  local action=$1 minutes=${2:-} blocked

  case "$action" in
    status)
      if systemctl is-active --quiet usbguard.service 2>/dev/null; then
        log "USBGuard: ACTIVO (los dispositivos USB nuevos están bloqueados)."
      else
        log "USBGuard: INACTIVO (los pendrives están permitidos)."
      fi
      if systemctl is-active --quiet lab-usb-reblock.timer 2>/dev/null; then
        log "Re-bloqueo automático programado: sí."
      fi
      if [ -f /etc/usbguard/rules.conf ]; then
        log "Reglas USBGuard: $(grep -cve '^[[:space:]]*$' /etc/usbguard/rules.conf || true) líneas en /etc/usbguard/rules.conf."
      fi
      return 0
      ;;
    allow|block) ;;
    *)
      die "Acción USB inválida: $action (usa allow, block o status)."
      ;;
  esac

  if ! need_cmd usbguard; then
    if [ "$DRY_RUN" -eq 1 ]; then
      warn "USBGuard no está instalado; el dry-run continúa simulando."
    else
      die "USBGuard no está instalado en este equipo. Configúralo primero como Alumno."
    fi
  fi

  if [ "$action" = "allow" ]; then
    log ">> Habilitando pendrives USB..."
    if need_cmd usbguard && [ "$DRY_RUN" -eq 0 ]; then
      blocked=$(usbguard list-devices -b 2>/dev/null | awk '{print $1}' || true)
      if [ -n "$blocked" ]; then
        # shellcheck disable=SC2086
        run_ok usbguard allow-device -p $blocked
      fi
    fi
    run systemctl stop usbguard.service
    run_ok systemctl stop lab-usb-reblock.timer
    if [ -n "$minutes" ]; then
      if ! [[ "$minutes" =~ ^[0-9]+$ ]] || [ "$minutes" -eq 0 ]; then
        die "Minutos inválidos: $minutes"
      fi
      run systemd-run --on-active="${minutes}min" --unit=lab-usb-reblock --collect systemctl start usbguard.service
      log "USB habilitado $minutes minutos; luego se bloqueará solo."
    else
      log "USB habilitado hasta ejecutar: lab-usb block"
    fi
  else
    log ">> Bloqueando pendrives USB de nuevo..."
    run_ok systemctl stop lab-usb-reblock.timer
    run systemctl start usbguard.service
    log "USB bloqueado."
  fi
}

if [ -n "$USB_ACTION" ]; then
  usb_control "$USB_ACTION" "$USB_MINUTES"
  exit 0
fi

# ---------------------------------------------------------------------------
# Rol
# ---------------------------------------------------------------------------
if [ -z "$ROLE" ]; then
  if [ -t 0 ] && [ "$ASSUME_YES" -eq 0 ]; then
    printf '\nSelecciona el rol de este equipo:\n  1) Profesor\n  2) Alumno\n\n'
    read -rp "Opción [1-2]: " opt
    case "$opt" in
      1) ROLE="profesor" ;;
      2) ROLE="alumno" ;;
      *) die "Opción inválida." ;;
    esac
  else
    die "Debes indicar el rol: --role profesor|alumno o \"role\" en el perfil."
  fi
fi
case "$ROLE" in
  profesor|alumno) ;;
  *) die "Rol inválido: $ROLE (usa profesor o alumno)." ;;
esac

# ---------------------------------------------------------------------------
# Utilidades de sistema
# ---------------------------------------------------------------------------
apt_update()  { run apt-get update; }
apt_install() {
  [ "$#" -gt 0 ] || return 0
  run apt-get install -y "$@"
}

generate_password() {
  if need_cmd openssl; then
    openssl rand -hex 6
  else
    ( set +o pipefail; LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 12 )
    printf '\n'
  fi
}

prepare_passwords() {
  local i p
  for i in "${!STUDENT_USERS[@]}"; do
    p="${STUDENT_PASSWORDS[$i]:-}"
    if [ -z "$p" ]; then
      if [ -n "$COMMON_PASSWORD" ]; then
        p="$COMMON_PASSWORD"
      elif [ "$ASSUME_YES" -eq 1 ] || [ ! -t 0 ]; then
        p=$(generate_password)
      else
        read -rsp "Contraseña para ${STUDENT_USERS[$i]} (vacío = generar): " p
        printf '\n'
        if [ -z "$p" ]; then p=$(generate_password); fi
      fi
      STUDENT_PASSWORDS[$i]="$p"
    fi
    if [ "${#p}" -lt 8 ]; then
      warn "la contraseña de ${STUDENT_USERS[$i]} es débil (menos de 8 caracteres)."
    fi
  done
}

show_passwords() {
  local i out has_tty=0
  if ( : >/dev/tty ) 2>/dev/null; then has_tty=1; fi
  if [ "$has_tty" -eq 0 ] && [ "${LAB_SETUP_SHOW_PASSWORDS:-0}" != "1" ]; then
    log "Contraseñas de alumnos: no se muestran (sin terminal). Usa LAB_SETUP_SHOW_PASSWORDS=1 si quieres verlas."
    return 0
  fi
  out="Contraseñas de las cuentas de alumno:"
  out+=$'\n'
  for i in "${!STUDENT_USERS[@]}"; do
    out+=$(printf '  %-12s %s' "${STUDENT_USERS[$i]}" "${STUDENT_PASSWORDS[$i]:-?}")
    out+=$'\n'
  done
  if [ "$has_tty" -eq 1 ]; then printf '%s' "$out" > /dev/tty; else printf '%s' "$out"; fi
}

# ---------------------------------------------------------------------------
# ROL: PROFESOR
# ---------------------------------------------------------------------------
configure_network() {
  local conn="" args

  if ! need_cmd nmcli; then
    warn "NetworkManager (nmcli) no está disponible; configura la red manualmente."
    return 0
  fi
  conn=$(nmcli -t -f NAME connection show --active | head -n1 || true)
  if [ -z "$conn" ]; then
    warn "no hay una conexión activa de NetworkManager."
    return 0
  fi

  if [ "$NETWORK_METHOD" = "static" ]; then
    [ -n "$STATIC_IP" ] || die "network_method=static requiere static_ip en el perfil."
    log ">> Configurando IP fija ($STATIC_IP) en '$conn'..."
    args=(ipv4.method manual ipv4.addresses "$STATIC_IP")
    if [ -n "$STATIC_GATEWAY" ]; then args+=(ipv4.gateway "$STATIC_GATEWAY"); fi
    if [ -n "$STATIC_DNS" ]; then args+=(ipv4.dns "$STATIC_DNS"); fi
    run nmcli connection modify "$conn" "${args[@]}"
  else
    log ">> Dejando la red en modo DHCP..."
    run nmcli connection modify "$conn" ipv4.method auto
  fi
  run nmcli connection up "$conn"
}

configure_teacher() {
  log ""
  log "== Configurando este equipo como PROFESOR =="
  apt_update
  if [ "$UPGRADE" = "true" ]; then
    log ">> Actualizando paquetes del sistema..."
    run apt-get -y upgrade
  fi
  apt_install epoptes avahi-daemon

  log ">> Nombre de red: $TEACHER_HOSTNAME ($TEACHER_HOST)"
  run hostnamectl set-hostname "$TEACHER_HOSTNAME"

  configure_network

  log ">> Habilitando Avahi (publica $TEACHER_HOST en la red local)..."
  run systemctl enable avahi-daemon
  run systemctl restart avahi-daemon

  if [ -n "$EPOPTES_USER" ] && id "$EPOPTES_USER" &>/dev/null; then
    if id -nG "$EPOPTES_USER" | grep -qw epoptes; then
      log "   $EPOPTES_USER ya pertenece al grupo epoptes."
    else
      log ">> Agregando a $EPOPTES_USER al grupo epoptes..."
      run usermod -aG epoptes "$EPOPTES_USER"
    fi
  else
    warn "el usuario '$EPOPTES_USER' no existe; no se añadió al grupo epoptes."
  fi

  if need_cmd ufw && ufw status 2>/dev/null | grep -q "Status: active"; then
    log ">> Abriendo puertos en UFW (789/tcp Epoptes, 22/tcp SSH)..."
    run ufw allow 789/tcp
    run ufw allow 22/tcp
  fi

  log ""
  log "============================================"
  log " Profesor configurado correctamente."
  log " - Este equipo responde como: $TEACHER_HOST"
  log " - Abre la app 'Epoptes' desde el menú de aplicaciones."
  log " - Cierra sesión y vuelve a entrar para que el grupo"
  log "   epoptes tome efecto."
  log "============================================"
}

# ---------------------------------------------------------------------------
# ROL: ALUMNO
# ---------------------------------------------------------------------------
create_client_config() {
  local ip=$1
  run mkdir -p "$CLIENT_CONF_DIR"
  write_file "$CLIENT_CONF_DIR/client.conf" <<EOF
# Generado por lab-setup: servidor de Epoptes
SERVER=$ip
EOF
  # Algunas versiones de epoptes-client leen /etc/epoptes/client.conf.
  if [ -f "$CLIENT_CONF_OLD" ]; then
    write_file "$CLIENT_CONF_OLD" <<EOF
SERVER=$ip
EOF
  fi
}

resolve_teacher_ip() {
  local ip="$TEACHER_IP"
  if [ -z "$ip" ] && need_cmd avahi-resolve-host-name; then
    log ">> Buscando al profesor en la red ($TEACHER_HOST)..." >&2
    ip=$(avahi-resolve-host-name -4 "$TEACHER_HOST" 2>/dev/null | awk '{print $2}' || true)
  fi
  if [ -z "$ip" ]; then
    if [ "$DRY_RUN" -eq 1 ]; then
      warn "no se pudo resolver $TEACHER_HOST en el dry-run; se simula con 192.168.1.10." >&2
      ip="192.168.1.10"
    elif [ "$ASSUME_YES" -eq 1 ] || [ ! -t 0 ]; then
      die "No se encontró $TEACHER_HOST en la red. Indica teacher_ip en el perfil."
    else
      read -rp "   No se encontró al profesor. IP del profesor: " ip
    fi
  fi
  [ -n "$ip" ] || die "No se indicó la IP del profesor."
  printf '%s' "$ip"
}

create_student_accounts() {
  local i u p
  log ">> Creando cuentas de alumnos..."
  prepare_passwords
  run groupadd -f "$ALUMNOS_GROUP"

  for i in "${!STUDENT_USERS[@]}"; do
    u="${STUDENT_USERS[$i]}"
    p="${STUDENT_PASSWORDS[$i]:-}"
    if id "$u" &>/dev/null; then
      log "   $u ya existe, se omite la creación."
    else
      run useradd -m -s "$STUDENT_SHELL" "$u"
      if [ "$DRY_RUN" -eq 1 ]; then
        log "[dry-run] asignar contraseña a $u"
      else
        printf '%s:%s\n' "$u" "$p" | chpasswd
      fi
      log "   $u creado."
    fi
    run usermod -aG "$ALUMNOS_GROUP" "$u"
    run_ok gpasswd -d "$u" sudo
    run_ok gpasswd -d "$u" adm
    if [ "$FORCE_PASSWORD_CHANGE" = "true" ]; then
      run chage -d 0 "$u"
    fi
  done
  log "   Cuentas de alumno: ${STUDENT_USERS[*]} (sin privilegios de administrador)."
}

install_vscode() {
  local mode="$VSCODE_MODE"
  case "$mode" in
    none)
      log ">> VS Code: omitido por configuración."
      return 0 ;;
    auto)
      if need_cmd snap; then mode="snap"
      elif need_cmd flatpak; then mode="flatpak"
      elif need_cmd apt-cache && apt-cache show code >/dev/null 2>&1; then mode="deb"
      else
        warn "no se encontró snap, flatpak ni el paquete 'code'; VS Code no se instala."
        return 0
      fi ;;
  esac
  case "$mode" in
    snap)    log ">> Instalando VS Code (snap)...";    run snap install code --classic ;;
    flatpak) log ">> Instalando VS Code (flatpak)..."; run flatpak install -y flathub com.visualstudio.code ;;
    deb)     log ">> Instalando VS Code (deb)...";     apt_install code ;;
    *)       warn "modo de VS Code desconocido: $mode" ;;
  esac
}

setup_usbguard() {
  case "$USBGUARD_MODE" in
    disabled)
      log ">> USBGuard: desactivado por configuración."
      run_ok systemctl disable --now usbguard.service
      ;;
    all-hid)
      apt_install usbguard
      log ">> USBGuard: solo teclado/ratón (HID) permitido; el resto bloqueado."
      log "   Cuidado: también bloqueará pendrives, cámaras y otros USB."
      if [ "$DRY_RUN" -eq 1 ]; then
        log "[dry-run] escribir /etc/usbguard/rules.conf (HID + dispositivos actuales + bloqueo)"
      else
        backup_file /etc/usbguard/rules.conf
        {
          printf '# Generado por lab-setup: HID permitido, resto bloqueado.\n'
          printf 'allow with-interface one-of { 03:*:* }\n'
          usbguard generate-policy 2>/dev/null || true
          printf 'block\n'
        } > /etc/usbguard/rules.conf
      fi
      run systemctl enable usbguard.service
      run systemctl restart usbguard.service
      ;;
    *)
      apt_install usbguard
      log ">> USBGuard: dispositivos actuales permitidos, nuevos bloqueados."
      if [ ! -s /etc/usbguard/rules.conf ]; then
        if [ "$DRY_RUN" -eq 1 ]; then
          log "[dry-run] usbguard generate-policy > /etc/usbguard/rules.conf"
        else
          usbguard generate-policy > /etc/usbguard/rules.conf
        fi
      else
        log "   Ya existe una política de USBGuard; se conserva."
      fi
      run systemctl enable usbguard.service
      run systemctl restart usbguard.service
      ;;
  esac
}

# Instala el comando 'lab-usb' que el profesor usa en remoto (Epoptes) para
# habilitar o bloquear los pendrives de los alumnos.
install_usb_helper() {
  local self src="/usr/local/sbin/lab-setup"
  self=$(readlink -f "$0")
  log ">> Instalando el comando 'lab-usb' para el aula..."
  if [ "$DRY_RUN" -eq 1 ]; then
    log "[dry-run] copiar $self en $src"
    log "[dry-run] crear /usr/local/bin/lab-usb"
    return 0
  fi
  if [ "$self" != "$src" ]; then
    write_file "$src" < "$self"
    chmod 755 "$src"
  fi
  write_file /usr/local/bin/lab-usb <<'EOF'
#!/bin/bash
# lab-usb - controla los pendrives USB de este equipo.
# Lo usa el profesor desde Epoptes: lab-usb allow [MIN] | block | status
exec /usr/local/sbin/lab-setup --usb "$@"
EOF
  chmod 755 /usr/local/bin/lab-usb
}

print_hosts_block() {
  local d
  printf '%s\n' "$HOSTS_BEGIN"
  for d in "${BLOCK_DOMAINS[@]}"; do
    printf '0.0.0.0 %s\n:: %s\n' "$d" "$d"
  done
  printf '%s\n' "$HOSTS_END"
}

setup_hosts_block() {
  local tmp
  log ">> Bloqueando ${#BLOCK_DOMAINS[@]} dominios en /etc/hosts..."
  backup_file /etc/hosts
  if [ "$DRY_RUN" -eq 1 ]; then
    print_hosts_block | sed 's/^/    /'
    return 0
  fi
  tmp=$(mktemp)
  awk -v b="$HOSTS_BEGIN" -v e="$HOSTS_END" '
    $0 == b { skip = 1; next }
    $0 == e { skip = 0; next }
    !skip
  ' /etc/hosts > "$tmp"
  print_hosts_block >> "$tmp"
  cat "$tmp" > /etc/hosts
  rm -f "$tmp"
}

setup_dns_block() {
  log ">> Bloqueando ${#BLOCK_DOMAINS[@]} dominios con dnsmasq..."
  apt_install dnsmasq
  {
    printf '# Generado por lab-setup: dominios bloqueados\n'
    for d in "${BLOCK_DOMAINS[@]}"; do
      printf 'address=/%s/0.0.0.0\n' "$d"
    done
  } | write_file /etc/dnsmasq.d/lab-setup.conf
  run systemctl restart dnsmasq
}

firefox_policy_json() {
  local i d last=$(( ${#BLOCK_DOMAINS[@]} - 1 ))
  printf '{\n  "policies": {\n    "WebsiteFilter": {\n      "Block": [\n'
  for i in "${!BLOCK_DOMAINS[@]}"; do
    d="${BLOCK_DOMAINS[$i]}"
    printf '        "*://%s/*",\n        "*://*.%s/*"' "$d" "$d"
    if [ "$i" -lt "$last" ]; then printf ','; fi
    printf '\n'
  done
  printf '      ],\n      "Exceptions": []\n    },\n    "OfferToSaveLogins": false\n  }\n}\n'
}

chromium_policy_json() {
  local i d last=$(( ${#BLOCK_DOMAINS[@]} - 1 ))
  printf '{\n  "URLBlocklist": [\n'
  for i in "${!BLOCK_DOMAINS[@]}"; do
    d="${BLOCK_DOMAINS[$i]}"
    printf '    "%s",\n    "*.%s"' "$d" "$d"
    if [ "$i" -lt "$last" ]; then printf ','; fi
    printf '\n'
  done
  printf '  ],\n  "IncognitoModeAvailability": 1\n}\n'
}

setup_browser_policies() {
  log ">> Aplicando políticas de navegador (Firefox y Chromium/Chrome)..."
  firefox_policy_json | write_file /etc/firefox/policies/policies.json
  chromium_policy_json | write_file /etc/chromium/policies/managed/lab-setup.json
  chromium_policy_json | write_file /etc/opt/chrome/policies/managed/lab-setup.json
}

force_xorg() {
  local conf=""
  if [ -f /etc/gdm3/custom.conf ]; then
    conf="/etc/gdm3/custom.conf"
  elif [ -f /etc/gdm/custom.conf ]; then
    conf="/etc/gdm/custom.conf"
  fi

  if [ -n "$conf" ]; then
    log ">> Forzando sesión Xorg en $conf (Epoptes no controla Wayland)..."
    backup_file "$conf"
    if [ "$DRY_RUN" -eq 0 ]; then
      if grep -qE '^[[:space:]]*WaylandEnable=' "$conf"; then
        sed -i -E 's/^[[:space:]]*WaylandEnable=.*/WaylandEnable=false/' "$conf"
      elif grep -qE '^[[:space:]]*#.*WaylandEnable=' "$conf"; then
        sed -i -E 's/^[[:space:]]*#.*WaylandEnable=.*/WaylandEnable=false/' "$conf"
      elif grep -q '^\[daemon\]' "$conf"; then
        sed -i '/^\[daemon\]/a WaylandEnable=false' "$conf"
      else
        printf '\n[daemon]\nWaylandEnable=false\n' >> "$conf"
      fi
    fi
    REINICIO_PENDIENTE=1
  elif [ -d /etc/lightdm ]; then
    log ">> LightDM detectado: normalmente ya usa Xorg, no hace falta cambiarlo."
  elif [ -d /etc/sddm.conf.d ] || [ -f /etc/sddm.conf ]; then
    log ">> SDDM detectado: forzando servidor X11..."
    write_file /etc/sddm.conf.d/lab-setup.conf <<'EOF'
[General]
DisplayServer=x11
EOF
    REINICIO_PENDIENTE=1
  else
    warn "no se detectó GDM, LightDM ni SDDM; revisa manualmente la sesión gráfica."
  fi
}

setup_unattended_upgrades() {
  log ">> Activando actualizaciones automáticas de seguridad..."
  apt_install unattended-upgrades
  write_file /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
  run systemctl enable --now unattended-upgrades
}

configure_student() {
  local ip
  log ""
  log "== Configurando este equipo como ALUMNO =="
  apt_update
  if [ "$UPGRADE" = "true" ]; then
    log ">> Actualizando paquetes del sistema..."
    run apt-get -y upgrade
  fi
  apt_install epoptes-client avahi-utils

  ip=$(resolve_teacher_ip)
  log ">> Profesor: $ip"

  log ">> Configurando cliente de Epoptes..."
  create_client_config "$ip"
  run systemctl enable epoptes-client
  run systemctl restart epoptes-client

  create_student_accounts

  log ">> Instalando herramientas de programación..."
  apt_install "${PACKAGES[@]}"

  install_vscode
  setup_usbguard
  if [ "$USBGUARD_MODE" != "disabled" ]; then
    install_usb_helper
  fi

  if [ "$BLOCK_MODE" = "dnsmasq" ]; then
    setup_dns_block
  else
    setup_hosts_block
  fi
  if [ "$BROWSER_POLICIES" = "true" ]; then
    setup_browser_policies
  fi
  if [ "$FORCE_XORG" = "true" ]; then
    force_xorg
  fi
  if [ "$UNATTENDED_UPGRADES" = "true" ]; then
    setup_unattended_upgrades
  fi

  log ""
  log "============================================"
  log " Alumno configurado correctamente."
  log " - Conectado al profesor en: $ip"
  log " - ${#BLOCK_DOMAINS[@]} dominios bloqueados."
  log " - Cuentas de alumno: ${STUDENT_USERS[*]} (sin sudo)."
  log " - USB bloqueado por defecto. El profesor puede controlarlo"
  log "   desde Epoptes (ejecutar comando como root en los alumnos):"
  log "     lab-usb allow        # habilitar pendrives"
  log "     lab-usb allow 20     # habilitar 20 minutos y re-bloquear"
  log "     lab-usb block        # bloquear de nuevo"
  log "     lab-usb status       # ver estado"
  if [ "$REINICIO_PENDIENTE" -eq 1 ]; then
    log " - Sesión forzada a Xorg: reinicia el equipo para que tome efecto."
  fi
  log "============================================"
  show_passwords
}

# ---------------------------------------------------------------------------
# Requisitos de la GUI de escritorio (si está junto al script)
# ---------------------------------------------------------------------------
install_gui_deps() {
  local gui="$SCRIPT_DIR/gui/lab_setup_gui.py"
  local req="$SCRIPT_DIR/requirements.txt"
  local venv="/opt/lab-setup/venv"
  local py="python3"

  [ -f "$gui" ] || return 0
  if [ "$INSTALL_GUI_DEPS" != "true" ]; then
    log ">> GUI detectada; instalación de dependencias omitida (install_gui_deps=false)."
    return 0
  fi

  log ">> Preparando dependencias de la GUI de escritorio..."
  if python3 -c 'import PySide6' 2>/dev/null; then
    log "   PySide6 ya está disponible."
  else
    log "   PySide6 no está instalado; se instala en $venv..."
    apt_install python3-venv python3-pip
    run python3 -m venv "$venv"
    run "$venv/bin/pip" install --upgrade pip
    if [ -f "$req" ]; then
      run "$venv/bin/pip" install -r "$req"
    else
      run "$venv/bin/pip" install 'PySide6>=6.5,<7'
    fi
  fi

  if ! need_cmd pkexec; then
    run_ok apt-get install -y policykit-1
    if ! need_cmd pkexec; then run_ok apt-get install -y pkexec; fi
  fi

  if [ -x "$venv/bin/python" ]; then py="$venv/bin/python"; fi
  write_file /usr/local/bin/lab-setup-gui <<EOF
#!/bin/sh
exec $py $gui "\$@"
EOF
  run chmod 755 /usr/local/bin/lab-setup-gui
  log "   Abre la GUI con: lab-setup-gui"
}

# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------
log "Rol: $ROLE"
if [ "$DRY_RUN" -eq 1 ]; then
  log "Modo simulación (--dry-run): no se cambiará nada."
fi

case "$ROLE" in
  profesor) configure_teacher ;;
  alumno)   configure_student ;;
esac

install_gui_deps

log ""
log "Listo."
