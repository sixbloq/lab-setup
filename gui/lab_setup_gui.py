#!/usr/bin/env python3
"""
lab_setup_gui.py - Interfaz gráfica para lab-setup.sh

SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Ignacio Saavedra

Front-end bilingüe (ES/EN) que arma un perfil JSON y ejecuta el motor
lab-setup.sh con permisos de administrador (pkexec o directamente si ya
se ejecuta como root).

Uso:
    python3 gui/lab_setup_gui.py
    python3 gui/lab_setup_gui.py --smoke-test   # comprobación sin ventana
"""

from __future__ import annotations

import getpass
import json
import os
import pwd
import re
import secrets
import shutil
import string
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

APP_VERSION = "1.0.0"

DEFAULT_DOMAINS = [
    "roblox.com",
    "minecraft.net",
    "store.steampowered.com",
    "poki.com",
    "crazygames.com",
    "twitch.tv",
    "friv.com",
    "y8.com",
]

PACKAGE_CATALOG = [
    "git",
    "build-essential",
    "python3",
    "python3-pip",
    "python3-venv",
    "default-jdk",
    "nodejs",
    "npm",
    "htop",
    "vim",
    "curl",
    "jq",
    "openssh-server",
    "gimp",
]

DEFAULT_PACKAGES = ["git", "build-essential", "python3", "python3-pip", "python3-venv", "default-jdk"]

DEFAULT_ACCOUNTS = ["TerceroTP", "CuartoTP", "Visitas"]

# ---------------------------------------------------------------------------
# Traducciones
# ---------------------------------------------------------------------------
STRINGS: dict[str, dict[str, str]] = {
    "es": {
        "app_title": "Lab Setup",
        "app_subtitle": "Configuración de sala de computación",
        "lang_label": "Idioma",
        "theme_light": "Tema claro",
        "theme_dark": "Tema oscuro",
        "nav_role": "Rol del equipo",
        "nav_teacher": "Profesor",
        "nav_student": "Alumno",
        "nav_advanced": "Avanzado",
        "nav_run": "Ejecutar",
        "nav_profiles": "Perfiles",
        # Rol
        "role_title": "Rol del equipo",
        "role_hint": "Elige cómo se usará este equipo en la sala.",
        "role_teacher_title": "Profesor",
        "role_teacher_desc": "Servidor Epoptes: instala Epoptes, publica profesor.local y abre los puertos necesarios.",
        "role_student_title": "Alumno",
        "role_student_desc": "Cliente Epoptes: se conecta al profesor, crea cuentas, bloquea distracciones y protege el equipo.",
        # Profesor
        "teacher_title": "Equipo del profesor",
        "teacher_hint": "Datos del servidor que verán los alumnos.",
        "field_hostname": "Nombre del equipo",
        "field_hostname_hint": "Los alumnos lo encontrarán como <nombre>.local vía Avahi.",
        "field_epoptes_user": "Usuario administrador de Epoptes",
        "field_epoptes_user_hint": "Se añadirá al grupo epoptes (debe cerrar y abrir sesión después).",
        "net_title": "Red",
        "net_method": "Método de red",
        "net_dhcp": "DHCP (automático)",
        "net_static": "IP fija",
        "field_ip": "Dirección IP",
        "field_ip_ph": "192.168.1.10/24",
        "field_gateway": "Puerta de enlace",
        "field_gateway_ph": "192.168.1.1",
        "field_dns": "Servidor DNS",
        "field_dns_ph": "Opcional, p. ej. 1.1.1.1",
        "teacher_info": "<b>Nota:</b> con el nombre <i>profesor</i>, los equipos alumnos lo encontrarán en la red como <i>profesor.local</i> mediante Avahi/mDNS.",
        # Alumno
        "student_title": "Equipo del alumno",
        "student_hint": "Todo lo que se aplicará en este equipo.",
        "field_teacher_host": "Servidor del profesor",
        "field_teacher_host_ph": "profesor.local",
        "field_teacher_ip": "IP del profesor (opcional)",
        "field_teacher_ip_ph": "Se detecta sola con Avahi",
        "accounts_title": "Cuentas de alumno",
        "accounts_hint": "Se crean sin permisos de administrador.",
        "col_user": "Usuario",
        "col_password": "Contraseña",
        "btn_add_account": "Añadir cuenta",
        "btn_remove_account": "Quitar seleccionada",
        "btn_gen_password": "Regenerar contraseñas",
        "btn_toggle_password": "Mostrar/ocultar",
        "domains_title": "Dominios bloqueados",
        "domains_hint": "Uno por línea. Se bloquean en /etc/hosts, dnsmasq y políticas de navegador.",
        "btn_import_domains": "Importar…",
        "btn_export_domains": "Exportar…",
        "btn_reset_domains": "Restaurar recomendados",
        "packages_title": "Paquetes de programación",
        "packages_hint": "Herramientas disponibles para todos los usuarios del equipo.",
        "extra_packages": "Otros paquetes",
        "extra_packages_ph": "Separados por espacios, p. ej. nodejs npm",
        "options_title": "Seguridad y extras",
        "opt_usbguard": "USBGuard",
        "usb_new": "Bloquear dispositivos nuevos (recomendado)",
        "usb_hid": "Permitir solo teclado y ratón (HID)",
        "usb_off": "Desactivado",
        "opt_vscode": "Visual Studio Code",
        "vscode_auto": "Automático (snap → flatpak → deb)",
        "vscode_snap": "Snap",
        "vscode_deb": "Paquete .deb",
        "vscode_flatpak": "Flatpak",
        "vscode_none": "No instalar",
        "opt_blockmode": "Método de bloqueo",
        "block_hosts": "Archivo hosts (simple)",
        "block_dnsmasq": "dnsmasq (más resistente)",
        "opt_browser": "Aplicar políticas de navegador (Firefox/Chromium)",
        "opt_xorg": "Forzar sesión Xorg (necesario para Epoptes)",
        "opt_unattended": "Activar actualizaciones automáticas de seguridad",
        "opt_password_change": "Forzar cambio de contraseña al primer inicio",
        "opt_upgrade": "Actualizar todos los paquetes antes de configurar",
        # Avanzado
        "adv_title": "Opciones avanzadas",
        "adv_hint": "Solo para diagnóstico.",
        "adv_dryrun": "Modo simulación (--dry-run): no cambia nada",
        "adv_verbose": "Salida detallada (--verbose)",
        "adv_log": "Archivo de log del motor",
        "adv_command": "Comando que se ejecutará",
        "btn_refresh_command": "Actualizar",
        # Ejecutar
        "run_title": "Ejecutar",
        "run_hint": "Revisa el resumen y aplica los cambios.",
        "run_summary_title": "Resumen de la configuración",
        "btn_refresh_summary": "Actualizar resumen",
        "btn_apply": "Aplicar configuración",
        "btn_stop": "Detener",
        "btn_clear": "Limpiar consola",
        "run_console_title": "Salida del motor",
        "run_idle": "Listo para ejecutar.",
        "status_ready": "Listo",
        "status_running": "Ejecutando…",
        "status_done": "Terminado correctamente",
        "status_failed": "Terminó con errores",
        "status_cancelled": "Cancelado",
        "confirm_title": "Confirmar cambios",
        "confirm_apply": "Se aplicarán cambios en el sistema como administrador. ¿Continuar?",
        # Perfiles
        "prof_title": "Perfiles",
        "prof_hint": "Guarda la configuración como JSON para reutilizarla en otros equipos.",
        "btn_save_profile": "Guardar perfil…",
        "btn_load_profile": "Cargar perfil…",
        "btn_preview_profile": "Actualizar vista previa",
        "preview_title": "Vista previa del perfil (JSON)",
        "saved_ok": "Perfil guardado.",
        "loaded_ok": "Perfil cargado.",
        "load_error": "No se pudo leer el perfil: ",
        "save_error": "No se pudo guardar el perfil: ",
        # Resumen y comunes
        "yes": "Sí",
        "no": "No",
        "role_teacher": "Profesor",
        "role_student": "Alumno",
        "sum_role": "Rol",
        "sum_host": "Nombre del profesor",
        "sum_network": "Red",
        "sum_epoptes_user": "Usuario Epoptes",
        "sum_teacher": "Profesor",
        "sum_accounts": "Cuentas",
        "sum_domains": "Dominios bloqueados",
        "sum_packages": "Paquetes",
        "sum_usbguard": "USBGuard",
        "sum_xorg": "Forzar Xorg",
        "sum_vscode": "VS Code",
        "sum_block": "Bloqueo",
        "sum_browser": "Políticas de navegador",
        "sum_unattended": "Actualizaciones automáticas",
        "sum_mode": "Modo",
        "sum_dryrun": "Simulación (sin cambios)",
        "sum_real": "Real (requiere autorización)",
        # Errores
        "err_title": "Revisa la configuración",
        "err_user": "Usuario inválido: ",
        "err_dup": "Usuarios duplicados: ",
        "err_no_users": "Añade al menos una cuenta de alumno.",
        "err_password": "La cuenta {user} no tiene contraseña.",
        "err_static": "Con IP fija debes indicar la dirección IP.",
        "err_domains": "La lista de dominios está vacía.",
        "err_script": "No se encontró lab-setup.sh junto a la GUI.",
        "err_pkexec": "No se encontró pkexec (PolicyKit). Ejecuta la GUI como root o instala polkit.",
    },
    "en": {
        "app_title": "Lab Setup",
        "app_subtitle": "Computer lab configuration",
        "lang_label": "Language",
        "theme_light": "Light theme",
        "theme_dark": "Dark theme",
        "nav_role": "Device role",
        "nav_teacher": "Teacher",
        "nav_student": "Student",
        "nav_advanced": "Advanced",
        "nav_run": "Run",
        "nav_profiles": "Profiles",
        # Role
        "role_title": "Device role",
        "role_hint": "Choose how this computer will be used in the lab.",
        "role_teacher_title": "Teacher",
        "role_teacher_desc": "Epoptes server: installs Epoptes, publishes profesor.local and opens the required ports.",
        "role_student_title": "Student",
        "role_student_desc": "Epoptes client: connects to the teacher, creates accounts, blocks distractions and hardens the machine.",
        # Teacher
        "teacher_title": "Teacher computer",
        "teacher_hint": "Server details that students will see.",
        "field_hostname": "Computer name",
        "field_hostname_hint": "Students will find it as <name>.local through Avahi.",
        "field_epoptes_user": "Epoptes administrator user",
        "field_epoptes_user_hint": "Will be added to the epoptes group (log out and back in afterwards).",
        "net_title": "Network",
        "net_method": "Network method",
        "net_dhcp": "DHCP (automatic)",
        "net_static": "Static IP",
        "field_ip": "IP address",
        "field_ip_ph": "192.168.1.10/24",
        "field_gateway": "Gateway",
        "field_gateway_ph": "192.168.1.1",
        "field_dns": "DNS server",
        "field_dns_ph": "Optional, e.g. 1.1.1.1",
        "teacher_info": "<b>Note:</b> with the name <i>profesor</i>, student computers will find it on the network as <i>profesor.local</i> through Avahi/mDNS.",
        # Student
        "student_title": "Student computer",
        "student_hint": "Everything that will be applied to this machine.",
        "field_teacher_host": "Teacher server",
        "field_teacher_host_ph": "profesor.local",
        "field_teacher_ip": "Teacher IP (optional)",
        "field_teacher_ip_ph": "Auto-detected via Avahi",
        "accounts_title": "Student accounts",
        "accounts_hint": "Created without administrator privileges.",
        "col_user": "User",
        "col_password": "Password",
        "btn_add_account": "Add account",
        "btn_remove_account": "Remove selected",
        "btn_gen_password": "Regenerate passwords",
        "btn_toggle_password": "Show/hide",
        "domains_title": "Blocked domains",
        "domains_hint": "One per line. Blocked in /etc/hosts, dnsmasq and browser policies.",
        "btn_import_domains": "Import…",
        "btn_export_domains": "Export…",
        "btn_reset_domains": "Restore recommended",
        "packages_title": "Programming packages",
        "packages_hint": "Tools available to every user on the machine.",
        "extra_packages": "Other packages",
        "extra_packages_ph": "Space separated, e.g. nodejs npm",
        "options_title": "Security and extras",
        "opt_usbguard": "USBGuard",
        "usb_new": "Block new devices (recommended)",
        "usb_hid": "Allow keyboard and mouse only (HID)",
        "usb_off": "Disabled",
        "opt_vscode": "Visual Studio Code",
        "vscode_auto": "Automatic (snap → flatpak → deb)",
        "vscode_snap": "Snap",
        "vscode_deb": ".deb package",
        "vscode_flatpak": "Flatpak",
        "vscode_none": "Do not install",
        "opt_blockmode": "Blocking method",
        "block_hosts": "Hosts file (simple)",
        "block_dnsmasq": "dnsmasq (harder to bypass)",
        "opt_browser": "Apply browser policies (Firefox/Chromium)",
        "opt_xorg": "Force Xorg session (required by Epoptes)",
        "opt_unattended": "Enable automatic security updates",
        "opt_password_change": "Force password change at first login",
        "opt_upgrade": "Upgrade all packages before configuring",
        # Advanced
        "adv_title": "Advanced options",
        "adv_hint": "Diagnostics only.",
        "adv_dryrun": "Simulation mode (--dry-run): changes nothing",
        "adv_verbose": "Verbose output (--verbose)",
        "adv_log": "Engine log file",
        "adv_command": "Command that will run",
        "btn_refresh_command": "Refresh",
        # Run
        "run_title": "Run",
        "run_hint": "Review the summary and apply the changes.",
        "run_summary_title": "Configuration summary",
        "btn_refresh_summary": "Refresh summary",
        "btn_apply": "Apply configuration",
        "btn_stop": "Stop",
        "btn_clear": "Clear console",
        "run_console_title": "Engine output",
        "run_idle": "Ready to run.",
        "status_ready": "Ready",
        "status_running": "Running…",
        "status_done": "Finished successfully",
        "status_failed": "Finished with errors",
        "status_cancelled": "Cancelled",
        "confirm_title": "Confirm changes",
        "confirm_apply": "Changes will be applied to the system as administrator. Continue?",
        # Profiles
        "prof_title": "Profiles",
        "prof_hint": "Save the configuration as JSON to reuse it on other computers.",
        "btn_save_profile": "Save profile…",
        "btn_load_profile": "Load profile…",
        "btn_preview_profile": "Refresh preview",
        "preview_title": "Profile preview (JSON)",
        "saved_ok": "Profile saved.",
        "loaded_ok": "Profile loaded.",
        "load_error": "Could not read the profile: ",
        "save_error": "Could not save the profile: ",
        # Summary and common
        "yes": "Yes",
        "no": "No",
        "role_teacher": "Teacher",
        "role_student": "Student",
        "sum_role": "Role",
        "sum_host": "Teacher name",
        "sum_network": "Network",
        "sum_epoptes_user": "Epoptes user",
        "sum_teacher": "Teacher",
        "sum_accounts": "Accounts",
        "sum_domains": "Blocked domains",
        "sum_packages": "Packages",
        "sum_usbguard": "USBGuard",
        "sum_xorg": "Force Xorg",
        "sum_vscode": "VS Code",
        "sum_block": "Blocking",
        "sum_browser": "Browser policies",
        "sum_unattended": "Automatic updates",
        "sum_mode": "Mode",
        "sum_dryrun": "Simulation (no changes)",
        "sum_real": "Real (authorization required)",
        # Errors
        "err_title": "Check the configuration",
        "err_user": "Invalid user: ",
        "err_dup": "Duplicate users: ",
        "err_no_users": "Add at least one student account.",
        "err_password": "Account {user} has no password.",
        "err_static": "With a static IP you must provide the IP address.",
        "err_domains": "The domain list is empty.",
        "err_script": "lab-setup.sh was not found next to the GUI.",
        "err_pkexec": "pkexec (PolicyKit) was not found. Run the GUI as root or install polkit.",
    },
}

USB_KEYS = {"new-devices": "usb_new", "all-hid": "usb_hid", "disabled": "usb_off"}
VSCODE_KEYS = {"auto": "vscode_auto", "snap": "vscode_snap", "deb": "vscode_deb", "flatpak": "vscode_flatpak", "none": "vscode_none"}
BLOCK_KEYS = {"hosts": "block_hosts", "dnsmasq": "block_dnsmasq"}

LIGHT_QSS = """
QMainWindow, QWidget#content { background: #f4f6fb; }
QWidget { color: #101828; font-size: 13px; }
QFrame#sidebar { background: #0f172a; }
QLabel#appTitle { color: #ffffff; font-size: 20px; font-weight: 700; }
QLabel#appSubtitle { color: #94a3b8; font-size: 11px; }
QListWidget#nav { background: transparent; border: none; color: #cbd5e1; outline: 0; }
QListWidget#nav::item { padding: 10px 12px; border-radius: 8px; margin: 2px 8px; }
QListWidget#nav::item:selected { background: #2563eb; color: #ffffff; }
QListWidget#nav::item:hover:!selected { background: #1e293b; }
QLabel#pageTitle { font-size: 22px; font-weight: 700; color: #101828; }
QLabel#pageHint { color: #475467; }
QLabel#cardTitle { font-size: 14px; font-weight: 700; color: #101828; }
QLabel#hint { color: #667085; font-size: 12px; }
QFrame#card { background: #ffffff; border: 1px solid #e4e7ec; border-radius: 10px; }
QPushButton { background: #ffffff; border: 1px solid #d0d5dd; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #f9fafb; }
QPushButton:pressed { background: #f2f4f7; }
QPushButton:disabled { color: #98a2b3; background: #f9fafb; }
QPushButton#primary { background: #2563eb; border: none; color: #ffffff; font-weight: 600; padding: 9px 18px; }
QPushButton#primary:hover { background: #1d4ed8; }
QPushButton#primary:disabled { background: #a4c2f7; }
QPushButton#themeBtn { background: transparent; color: #cbd5e1; border: 1px solid #334155; }
QPushButton#themeBtn:hover { background: #1e293b; }
QComboBox#langCombo { background: #1d2939; color: #e5e7eb; border: 1px solid #334155; }
QLineEdit, QComboBox, QSpinBox { background: #ffffff; border: 1px solid #d0d5dd; border-radius: 8px; padding: 7px 10px; min-height: 18px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #2563eb; }
QLineEdit:disabled { background: #f9fafb; color: #98a2b3; }
QComboBox::drop-down { border: none; width: 22px; }
QCheckBox { spacing: 8px; }
QTableWidget { background: #ffffff; border: 1px solid #e4e7ec; border-radius: 8px; gridline-color: #eaecf0; }
QHeaderView::section { background: #f9fafb; border: none; border-bottom: 1px solid #eaecf0; padding: 8px; font-weight: 600; }
QPlainTextEdit { background: #ffffff; border: 1px solid #d0d5dd; border-radius: 8px; padding: 6px; }
QPlainTextEdit#console, QPlainTextEdit#commandPreview, QTextEdit#preview { background: #0b1220; color: #dbe7ff; border: none; border-radius: 8px; font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 12px; }
QTextBrowser#summary { background: #ffffff; border: 1px solid #e4e7ec; border-radius: 8px; padding: 10px; }
QProgressBar { border: none; border-radius: 4px; background: #e4e7ec; max-height: 8px; text-align: center; }
QProgressBar::chunk { background: #2563eb; border-radius: 4px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""

DARK_QSS = """
QMainWindow, QWidget#content { background: #0b1220; }
QWidget { color: #e5e7eb; font-size: 13px; }
QFrame#sidebar { background: #0f172a; }
QLabel#appTitle { color: #ffffff; font-size: 20px; font-weight: 700; }
QLabel#appSubtitle { color: #94a3b8; font-size: 11px; }
QListWidget#nav { background: transparent; border: none; color: #cbd5e1; outline: 0; }
QListWidget#nav::item { padding: 10px 12px; border-radius: 8px; margin: 2px 8px; }
QListWidget#nav::item:selected { background: #2563eb; color: #ffffff; }
QListWidget#nav::item:hover:!selected { background: #1e293b; }
QLabel#pageTitle { font-size: 22px; font-weight: 700; color: #f9fafb; }
QLabel#pageHint { color: #94a3b8; }
QLabel#cardTitle { font-size: 14px; font-weight: 700; color: #f9fafb; }
QLabel#hint { color: #94a3b8; font-size: 12px; }
QFrame#card { background: #111a2c; border: 1px solid #223049; border-radius: 10px; }
QPushButton { background: #1d2939; border: 1px solid #334155; border-radius: 8px; padding: 7px 14px; color: #e5e7eb; }
QPushButton:hover { background: #223049; }
QPushButton:pressed { background: #172033; }
QPushButton:disabled { color: #64748b; background: #0f172a; }
QPushButton#primary { background: #2563eb; border: none; color: #ffffff; font-weight: 600; padding: 9px 18px; }
QPushButton#primary:hover { background: #1d4ed8; }
QPushButton#primary:disabled { background: #1e3a8a; }
QPushButton#themeBtn { background: transparent; color: #cbd5e1; border: 1px solid #334155; }
QPushButton#themeBtn:hover { background: #1e293b; }
QComboBox#langCombo { background: #1d2939; color: #e5e7eb; border: 1px solid #334155; }
QLineEdit, QComboBox, QSpinBox { background: #0f172a; color: #e5e7eb; border: 1px solid #334155; border-radius: 8px; padding: 7px 10px; min-height: 18px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #2563eb; }
QLineEdit:disabled { background: #0b1220; color: #64748b; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #111a2c; color: #e5e7eb; selection-background-color: #2563eb; }
QCheckBox { spacing: 8px; }
QTableWidget { background: #111a2c; border: 1px solid #223049; border-radius: 8px; gridline-color: #1f2a3f; }
QHeaderView::section { background: #0f172a; color: #cbd5e1; border: none; border-bottom: 1px solid #223049; padding: 8px; font-weight: 600; }
QPlainTextEdit { background: #0f172a; color: #e5e7eb; border: 1px solid #334155; border-radius: 8px; padding: 6px; }
QPlainTextEdit#console, QPlainTextEdit#commandPreview, QTextEdit#preview { background: #060b14; color: #dbe7ff; border: none; border-radius: 8px; font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 12px; }
QTextBrowser#summary { background: #111a2c; border: 1px solid #223049; border-radius: 8px; padding: 10px; }
QProgressBar { border: none; border-radius: 4px; background: #1f2a3f; max-height: 8px; text-align: center; }
QProgressBar::chunk { background: #2563eb; border-radius: 4px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #334155; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""


def generate_password(length: int = 12) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def session_user() -> str:
    """Usuario real detrás de sudo/pkexec (útil para el grupo epoptes)."""
    uid = os.environ.get("PKEXEC_UID") or os.environ.get("SUDO_UID")
    if uid:
        try:
            return pwd.getpwuid(int(uid)).pw_name
        except (KeyError, ValueError):
            pass
    return getpass.getuser()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.lang = "es"
        self.theme = "light"
        self._i18n: list[QWidget] = []
        self._combos: list[tuple[QComboBox, list[tuple[str, str]]]] = []
        self._nav_keys: list[str] = []
        self._status_key: str | None = None
        self.proc: QProcess | None = None
        self.profile_path: Path | None = None
        self.script_path = self.find_script()

        self.setWindowTitle("Lab Setup")
        self.resize(1120, 720)
        self.build_ui()
        self.apply_theme()

    # ------------------------------------------------------------------
    # Utilidades de idioma
    # ------------------------------------------------------------------
    def t(self, key: str, **fmt: object) -> str:
        text = STRINGS[self.lang].get(key) or STRINGS["es"].get(key, key)
        return text.format(**fmt) if fmt else text

    def reg(self, widget: QWidget, setter: str, key: str) -> QWidget:
        widget._i18n = (setter, key)  # type: ignore[attr-defined]
        self._i18n.append(widget)
        getattr(widget, setter)(self.t(key))
        return widget

    def combo(self, items: list[tuple[str, str]]) -> QComboBox:
        box = QComboBox()
        for data, key in items:
            box.addItem(self.t(key), data)
        self._combos.append((box, items))
        return box

    def retranslate(self) -> None:
        for widget in self._i18n:
            setter, key = widget._i18n  # type: ignore[attr-defined]
            getattr(widget, setter)(self.t(key))
        for box, items in self._combos:
            for i, (_data, key) in enumerate(items):
                box.setItemText(i, self.t(key))
        for i, key in enumerate(self._nav_keys):
            self.nav.item(i).setText(self.t(key))
        self.table_accounts.setHorizontalHeaderLabels([self.t("col_user"), self.t("col_password")])
        if self._status_key:
            self.status_label.setText(self.t(self._status_key))
        self.refresh_summary()

    def apply_theme(self) -> None:
        QApplication.instance().setStyleSheet(DARK_QSS if self.theme == "dark" else LIGHT_QSS)
        self.btn_theme.setText(self.t("theme_light") if self.theme == "dark" else self.t("theme_dark"))

    def toggle_theme(self) -> None:
        self.theme = "dark" if self.theme == "light" else "light"
        self.apply_theme()
        self.retranslate()

    def set_language(self, index: int) -> None:
        self.lang = "en" if index == 1 else "es"
        self.retranslate()
        self.apply_theme()

    # ------------------------------------------------------------------
    # Búsqueda del motor
    # ------------------------------------------------------------------
    def find_script(self) -> Path | None:
        here = Path(__file__).resolve()
        candidates = [
            here.parent.parent / "lab-setup.sh",
            Path.cwd() / "lab-setup.sh",
            Path.home() / "lab-setup" / "lab-setup.sh",
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return None

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------
    def build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.build_role_page())
        self.stack.addWidget(self.build_teacher_page())
        self.stack.addWidget(self.build_student_page())
        self.stack.addWidget(self.build_advanced_page())
        self.stack.addWidget(self.build_run_page())
        self.stack.addWidget(self.build_profiles_page())
        self.stack.currentChanged.connect(self.on_page_changed)

        root.addWidget(self.build_sidebar())

        content = QWidget()
        content.setObjectName("content")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(26, 22, 26, 16)
        layout.setSpacing(14)
        layout.addWidget(self.stack, 1)
        layout.addLayout(self.build_footer())
        root.addWidget(content, 1)

        shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        shortcut.activated.connect(self.apply_profile)

    def build_sidebar(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("sidebar")
        frame.setFixedWidth(232)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 20, 10, 16)
        layout.setSpacing(10)

        title = QLabel()
        self.reg(title, "setText", "app_title")
        title.setObjectName("appTitle")
        subtitle = QLabel()
        self.reg(subtitle, "setText", "app_subtitle")
        subtitle.setObjectName("appSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self._nav_keys = ["nav_role", "nav_teacher", "nav_student", "nav_advanced", "nav_run", "nav_profiles"]
        for key in self._nav_keys:
            self.nav.addItem(self.t(key))
        self.nav.setCurrentRow(0)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        layout.addWidget(self.nav, 1)

        lang_label = QLabel()
        self.reg(lang_label, "setText", "lang_label")
        lang_label.setObjectName("appSubtitle")
        layout.addWidget(lang_label)
        self.lang_combo = QComboBox()
        self.lang_combo.setObjectName("langCombo")
        self.lang_combo.addItems(["Español", "English"])
        self.lang_combo.currentIndexChanged.connect(self.set_language)
        layout.addWidget(self.lang_combo)

        self.btn_theme = QPushButton()
        self.btn_theme.setObjectName("themeBtn")
        self.btn_theme.clicked.connect(self.toggle_theme)
        layout.addWidget(self.btn_theme)

        version = QLabel(f"v{APP_VERSION}")
        version.setObjectName("appSubtitle")
        layout.addWidget(version)
        return frame

    def build_footer(self) -> QHBoxLayout:
        layout = QHBoxLayout()
        self.status_label = QLabel()
        self.status_label.setObjectName("hint")
        self.set_status("status_ready")
        layout.addWidget(self.status_label)
        layout.addStretch(1)
        self.btn_apply_footer = QPushButton()
        self.btn_apply_footer.setObjectName("primary")
        self.reg(self.btn_apply_footer, "setText", "btn_apply")
        self.btn_apply_footer.clicked.connect(self.apply_profile)
        layout.addWidget(self.btn_apply_footer)
        return layout

    # ------------------------------------------------------------------
    # Páginas
    # ------------------------------------------------------------------
    def page_header(self, layout: QVBoxLayout, title_key: str, hint_key: str) -> None:
        title = QLabel()
        title.setObjectName("pageTitle")
        self.reg(title, "setText", title_key)
        hint = QLabel()
        hint.setObjectName("pageHint")
        hint.setWordWrap(True)
        self.reg(hint, "setText", hint_key)
        layout.addWidget(title)
        layout.addWidget(hint)

    def card(self, title_key: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        if title_key:
            title = QLabel()
            title.setObjectName("cardTitle")
            self.reg(title, "setText", title_key)
            layout.addWidget(title)
        return frame, layout

    def build_role_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.page_header(layout, "role_title", "role_hint")

        card, card_layout = self.card()
        self.radio_teacher = QRadioButton()
        self.reg(self.radio_teacher, "setText", "role_teacher_title")
        self.radio_student = QRadioButton()
        self.reg(self.radio_student, "setText", "role_student_title")
        self.radio_student.setChecked(True)
        desc_teacher = QLabel()
        desc_teacher.setObjectName("hint")
        desc_teacher.setWordWrap(True)
        self.reg(desc_teacher, "setText", "role_teacher_desc")
        desc_student = QLabel()
        desc_student.setObjectName("hint")
        desc_student.setWordWrap(True)
        self.reg(desc_student, "setText", "role_student_desc")
        card_layout.addWidget(self.radio_teacher)
        card_layout.addWidget(desc_teacher)
        card_layout.addSpacing(8)
        card_layout.addWidget(self.radio_student)
        card_layout.addWidget(desc_student)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def build_teacher_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.page_header(layout, "teacher_title", "teacher_hint")

        card, card_layout = self.card("teacher_title")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.inp_hostname = QLineEdit("profesor")
        self.inp_epoptes_user = QLineEdit(session_user())
        form.addRow(self.form_label("field_hostname"), self.inp_hostname)
        form.addRow(QLabel(), self.hint_label("field_hostname_hint"))
        form.addRow(self.form_label("field_epoptes_user"), self.inp_epoptes_user)
        form.addRow(QLabel(), self.hint_label("field_epoptes_user_hint"))
        card_layout.addLayout(form)
        layout.addWidget(card)

        net_card, net_layout = self.card("net_title")
        net_form = QFormLayout()
        net_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.combo_network = self.combo([("dhcp", "net_dhcp"), ("static", "net_static")])
        self.inp_static_ip = QLineEdit()
        self.reg(self.inp_static_ip, "setPlaceholderText", "field_ip_ph")
        self.inp_gateway = QLineEdit()
        self.reg(self.inp_gateway, "setPlaceholderText", "field_gateway_ph")
        self.inp_dns = QLineEdit()
        self.reg(self.inp_dns, "setPlaceholderText", "field_dns_ph")
        net_form.addRow(self.form_label("net_method"), self.combo_network)
        net_form.addRow(self.form_label("field_ip"), self.inp_static_ip)
        net_form.addRow(self.form_label("field_gateway"), self.inp_gateway)
        net_form.addRow(self.form_label("field_dns"), self.inp_dns)
        self.combo_network.currentIndexChanged.connect(self.update_network_fields)
        self.update_network_fields()
        net_layout.addLayout(net_form)
        layout.addWidget(net_card)

        info = QLabel()
        info.setObjectName("hint")
        info.setWordWrap(True)
        self.reg(info, "setText", "teacher_info")
        layout.addWidget(info)
        layout.addStretch(1)
        return page

    def form_label(self, key: str) -> QLabel:
        label = QLabel()
        self.reg(label, "setText", key)
        return label

    def hint_label(self, key: str) -> QLabel:
        label = QLabel()
        label.setObjectName("hint")
        label.setWordWrap(True)
        self.reg(label, "setText", key)
        return label

    def update_network_fields(self) -> None:
        static = self.combo_network.currentData() == "static"
        for widget in (self.inp_static_ip, self.inp_gateway, self.inp_dns):
            widget.setEnabled(static)

    def build_student_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(14)
        self.page_header(layout, "student_title", "student_hint")

        # --- Conexión con el profesor ---
        conn_card, conn_layout = self.card()
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.inp_teacher_host = QLineEdit("profesor.local")
        self.reg(self.inp_teacher_host, "setPlaceholderText", "field_teacher_host_ph")
        self.inp_teacher_ip = QLineEdit()
        self.reg(self.inp_teacher_ip, "setPlaceholderText", "field_teacher_ip_ph")
        form.addRow(self.form_label("field_teacher_host"), self.inp_teacher_host)
        form.addRow(self.form_label("field_teacher_ip"), self.inp_teacher_ip)
        conn_layout.addLayout(form)
        layout.addWidget(conn_card)

        # --- Cuentas ---
        acc_card, acc_layout = self.card("accounts_title")
        acc_layout.addWidget(self.hint_label("accounts_hint"))
        self.table_accounts = QTableWidget(0, 2)
        self.table_accounts.setHorizontalHeaderLabels([self.t("col_user"), self.t("col_password")])
        self.table_accounts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_accounts.verticalHeader().setVisible(False)
        self.table_accounts.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_accounts.verticalHeader().setDefaultSectionSize(36)
        self.table_accounts.setMinimumHeight(150)
        acc_layout.addWidget(self.table_accounts)
        for user in DEFAULT_ACCOUNTS:
            self.add_account_row(user, generate_password())

        buttons = QHBoxLayout()
        self.btn_add_account = QPushButton()
        self.reg(self.btn_add_account, "setText", "btn_add_account")
        self.btn_add_account.clicked.connect(lambda: self.add_account_row("", generate_password()))
        self.btn_remove_account = QPushButton()
        self.reg(self.btn_remove_account, "setText", "btn_remove_account")
        self.btn_remove_account.clicked.connect(self.remove_account_row)
        self.btn_gen_password = QPushButton()
        self.reg(self.btn_gen_password, "setText", "btn_gen_password")
        self.btn_gen_password.clicked.connect(self.regenerate_passwords)
        self.btn_toggle_password = QPushButton()
        self.reg(self.btn_toggle_password, "setText", "btn_toggle_password")
        self.btn_toggle_password.setCheckable(True)
        self.btn_toggle_password.toggled.connect(self.toggle_passwords)
        for button in (self.btn_add_account, self.btn_remove_account, self.btn_gen_password, self.btn_toggle_password):
            buttons.addWidget(button)
        buttons.addStretch(1)
        acc_layout.addLayout(buttons)
        layout.addWidget(acc_card)

        # --- Dominios ---
        dom_card, dom_layout = self.card("domains_title")
        dom_layout.addWidget(self.hint_label("domains_hint"))
        self.domains_edit = QPlainTextEdit("\n".join(DEFAULT_DOMAINS))
        self.domains_edit.setMinimumHeight(130)
        dom_layout.addWidget(self.domains_edit)
        dom_buttons = QHBoxLayout()
        self.btn_import_domains = QPushButton()
        self.reg(self.btn_import_domains, "setText", "btn_import_domains")
        self.btn_import_domains.clicked.connect(self.import_domains)
        self.btn_export_domains = QPushButton()
        self.reg(self.btn_export_domains, "setText", "btn_export_domains")
        self.btn_export_domains.clicked.connect(self.export_domains)
        self.btn_reset_domains = QPushButton()
        self.reg(self.btn_reset_domains, "setText", "btn_reset_domains")
        self.btn_reset_domains.clicked.connect(lambda: self.domains_edit.setPlainText("\n".join(DEFAULT_DOMAINS)))
        dom_buttons.addWidget(self.btn_import_domains)
        dom_buttons.addWidget(self.btn_export_domains)
        dom_buttons.addWidget(self.btn_reset_domains)
        dom_buttons.addStretch(1)
        dom_layout.addLayout(dom_buttons)
        layout.addWidget(dom_card)

        # --- Paquetes ---
        pkg_card, pkg_layout = self.card("packages_title")
        pkg_layout.addWidget(self.hint_label("packages_hint"))
        grid = QGridLayout()
        self.package_checks: dict[str, QCheckBox] = {}
        for i, name in enumerate(PACKAGE_CATALOG):
            check = QCheckBox(name)
            check.setChecked(name in DEFAULT_PACKAGES)
            self.package_checks[name] = check
            grid.addWidget(check, i // 3, i % 3)
        pkg_layout.addLayout(grid)
        extra_form = QFormLayout()
        self.inp_extra_packages = QLineEdit()
        self.reg(self.inp_extra_packages, "setPlaceholderText", "extra_packages_ph")
        extra_form.addRow(self.form_label("extra_packages"), self.inp_extra_packages)
        pkg_layout.addLayout(extra_form)
        layout.addWidget(pkg_card)

        # --- Opciones ---
        opt_card, opt_layout = self.card("options_title")
        opt_form = QFormLayout()
        opt_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.combo_usb = self.combo([("new-devices", "usb_new"), ("all-hid", "usb_hid"), ("disabled", "usb_off")])
        self.combo_vscode = self.combo([("auto", "vscode_auto"), ("snap", "vscode_snap"), ("deb", "vscode_deb"), ("flatpak", "vscode_flatpak"), ("none", "vscode_none")])
        self.combo_blockmode = self.combo([("hosts", "block_hosts"), ("dnsmasq", "block_dnsmasq")])
        opt_form.addRow(self.form_label("opt_usbguard"), self.combo_usb)
        opt_form.addRow(self.form_label("opt_vscode"), self.combo_vscode)
        opt_form.addRow(self.form_label("opt_blockmode"), self.combo_blockmode)
        opt_layout.addLayout(opt_form)

        self.chk_browser = QCheckBox()
        self.reg(self.chk_browser, "setText", "opt_browser")
        self.chk_browser.setChecked(True)
        self.chk_xorg = QCheckBox()
        self.reg(self.chk_xorg, "setText", "opt_xorg")
        self.chk_xorg.setChecked(True)
        self.chk_unattended = QCheckBox()
        self.reg(self.chk_unattended, "setText", "opt_unattended")
        self.chk_pwd_change = QCheckBox()
        self.reg(self.chk_pwd_change, "setText", "opt_password_change")
        self.chk_upgrade = QCheckBox()
        self.reg(self.chk_upgrade, "setText", "opt_upgrade")
        for check in (self.chk_browser, self.chk_xorg, self.chk_unattended, self.chk_pwd_change, self.chk_upgrade):
            opt_layout.addWidget(check)
        layout.addWidget(opt_card)
        layout.addStretch(1)

        scroll.setWidget(page)
        return scroll

    def build_advanced_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.page_header(layout, "adv_title", "adv_hint")

        card, card_layout = self.card()
        self.chk_dryrun = QCheckBox()
        self.reg(self.chk_dryrun, "setText", "adv_dryrun")
        self.chk_verbose = QCheckBox()
        self.reg(self.chk_verbose, "setText", "adv_verbose")
        card_layout.addWidget(self.chk_dryrun)
        card_layout.addWidget(self.chk_verbose)
        log_row = QHBoxLayout()
        log_row.addWidget(self.form_label("adv_log"))
        self.lbl_log = QLabel("/var/log/lab-setup.log")
        self.lbl_log.setObjectName("hint")
        log_row.addWidget(self.lbl_log)
        log_row.addStretch(1)
        card_layout.addLayout(log_row)
        layout.addWidget(card)

        cmd_card, cmd_layout = self.card("adv_command")
        self.command_preview = QPlainTextEdit()
        self.command_preview.setObjectName("commandPreview")
        self.command_preview.setReadOnly(True)
        self.command_preview.setMinimumHeight(120)
        cmd_layout.addWidget(self.command_preview)
        btn = QPushButton()
        self.reg(btn, "setText", "btn_refresh_command")
        btn.clicked.connect(self.update_command_preview)
        cmd_layout.addWidget(btn)
        layout.addWidget(cmd_card)
        layout.addStretch(1)
        self.update_command_preview()
        return page

    def build_run_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.page_header(layout, "run_title", "run_hint")

        summary_card, summary_layout = self.card("run_summary_title")
        self.summary = QTextBrowser()
        self.summary.setObjectName("summary")
        self.summary.setMinimumHeight(150)
        summary_layout.addWidget(self.summary)
        btn_refresh = QPushButton()
        self.reg(btn_refresh, "setText", "btn_refresh_summary")
        btn_refresh.clicked.connect(self.refresh_summary)
        summary_layout.addWidget(btn_refresh)
        layout.addWidget(summary_card)

        console_card, console_layout = self.card("run_console_title")
        self.console = QPlainTextEdit()
        self.console.setObjectName("console")
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(5000)
        self.reg(self.console, "setPlaceholderText", "run_idle")
        console_layout.addWidget(self.console)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        console_layout.addWidget(self.progress)

        controls = QHBoxLayout()
        self.btn_apply = QPushButton()
        self.btn_apply.setObjectName("primary")
        self.reg(self.btn_apply, "setText", "btn_apply")
        self.btn_apply.clicked.connect(self.apply_profile)
        self.btn_stop = QPushButton()
        self.reg(self.btn_stop, "setText", "btn_stop")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_process)
        btn_clear = QPushButton()
        self.reg(btn_clear, "setText", "btn_clear")
        btn_clear.clicked.connect(self.console.clear)
        controls.addWidget(self.btn_apply)
        controls.addWidget(self.btn_stop)
        controls.addWidget(btn_clear)
        controls.addStretch(1)
        console_layout.addLayout(controls)
        layout.addWidget(console_card, 1)
        return page

    def build_profiles_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        self.page_header(layout, "prof_title", "prof_hint")

        card, card_layout = self.card()
        buttons = QHBoxLayout()
        btn_save = QPushButton()
        self.reg(btn_save, "setText", "btn_save_profile")
        btn_save.clicked.connect(self.save_profile)
        btn_load = QPushButton()
        self.reg(btn_load, "setText", "btn_load_profile")
        btn_load.clicked.connect(self.load_profile)
        btn_preview = QPushButton()
        self.reg(btn_preview, "setText", "btn_preview_profile")
        btn_preview.clicked.connect(self.refresh_preview)
        for button in (btn_save, btn_load, btn_preview):
            buttons.addWidget(button)
        buttons.addStretch(1)
        card_layout.addLayout(buttons)
        layout.addWidget(card)

        preview_card, preview_layout = self.card("preview_title")
        self.preview = QTextEdit()
        self.preview.setObjectName("preview")
        self.preview.setReadOnly(True)
        self.preview.setMinimumHeight(300)
        preview_layout.addWidget(self.preview)
        layout.addWidget(preview_card, 1)
        self.refresh_preview()
        return page

    def on_page_changed(self, index: int) -> None:
        if index == 4:  # Ejecutar
            self.refresh_summary()

    # ------------------------------------------------------------------
    # Cuentas
    # ------------------------------------------------------------------
    def add_account_row(self, user: str = "", password: str = "") -> None:
        row = self.table_accounts.rowCount()
        self.table_accounts.insertRow(row)
        self.table_accounts.setItem(row, 0, QTableWidgetItem(user))
        edit = QLineEdit(password)
        edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setStyleSheet("QLineEdit { border: none; background: transparent; }")
        self.table_accounts.setCellWidget(row, 1, edit)

    def remove_account_row(self) -> None:
        row = self.table_accounts.currentRow()
        if row >= 0:
            self.table_accounts.removeRow(row)

    def regenerate_passwords(self) -> None:
        for row in range(self.table_accounts.rowCount()):
            widget = self.table_accounts.cellWidget(row, 1)
            if isinstance(widget, QLineEdit):
                widget.setText(generate_password())

    def toggle_passwords(self, hide: bool) -> None:
        mode = QLineEdit.EchoMode.Password if hide else QLineEdit.EchoMode.Normal
        for row in range(self.table_accounts.rowCount()):
            widget = self.table_accounts.cellWidget(row, 1)
            if isinstance(widget, QLineEdit):
                widget.setEchoMode(mode)

    def accounts(self) -> list[dict[str, str]]:
        result = []
        for row in range(self.table_accounts.rowCount()):
            item = self.table_accounts.item(row, 0)
            widget = self.table_accounts.cellWidget(row, 1)
            user = item.text().strip() if item else ""
            password = widget.text() if isinstance(widget, QLineEdit) else ""
            if user or password:
                result.append({"user": user, "password": password})
        return result

    # ------------------------------------------------------------------
    # Dominios
    # ------------------------------------------------------------------
    def domains(self) -> list[str]:
        seen: list[str] = []
        for line in self.domains_edit.toPlainText().splitlines():
            domain = line.strip().lower()
            if domain and not domain.startswith("#") and domain not in seen:
                seen.append(domain)
        return seen

    def import_domains(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.t("btn_import_domains"), str(Path.home()), "Texto (*.txt *.list);;Todos los archivos (*)")
        if not path:
            return
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            QMessageBox.warning(self, self.t("err_title"), str(exc))
            return
        current = self.domains()
        for line in lines:
            domain = line.strip().lower()
            if domain and not domain.startswith("#") and domain not in current:
                current.append(domain)
        self.domains_edit.setPlainText("\n".join(current))

    def export_domains(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, self.t("btn_export_domains"), str(Path.home() / "dominios.txt"), "Texto (*.txt)")
        if not path:
            return
        try:
            Path(path).write_text("\n".join(self.domains()) + "\n", encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, self.t("err_title"), str(exc))

    # ------------------------------------------------------------------
    # Paquetes
    # ------------------------------------------------------------------
    def packages(self) -> list[str]:
        result = [name for name, check in self.package_checks.items() if check.isChecked()]
        for name in self.inp_extra_packages.text().split():
            if name not in result:
                result.append(name)
        return result

    # ------------------------------------------------------------------
    # Perfil
    # ------------------------------------------------------------------
    def build_profile(self) -> dict[str, object]:
        profile: dict[str, object] = {
            "role": "profesor" if self.radio_teacher.isChecked() else "alumno",
            "teacher_hostname": self.inp_hostname.text().strip() or "profesor",
            "teacher_host": self.inp_teacher_host.text().strip(),
            "teacher_ip": self.inp_teacher_ip.text().strip(),
            "network_method": "static" if self.combo_network.currentData() == "static" else "dhcp",
            "static_ip": self.inp_static_ip.text().strip(),
            "static_gateway": self.inp_gateway.text().strip(),
            "static_dns": self.inp_dns.text().strip(),
            "epoptes_user": self.inp_epoptes_user.text().strip(),
            "student_shell": "/bin/bash",
            "common_password": "",
            "force_password_change": self.chk_pwd_change.isChecked(),
            "students": self.accounts(),
            "blocked_domains": self.domains(),
            "block_mode": self.combo_blockmode.currentData(),
            "browser_policies": self.chk_browser.isChecked(),
            "packages": self.packages(),
            "vscode": self.combo_vscode.currentData(),
            "usbguard_mode": self.combo_usb.currentData(),
            "force_xorg": self.chk_xorg.isChecked(),
            "upgrade": self.chk_upgrade.isChecked(),
            "unattended_upgrades": self.chk_unattended.isChecked(),
        }
        return profile

    def apply_loaded_profile(self, data: dict[str, object]) -> None:
        if data.get("role") == "profesor":
            self.radio_teacher.setChecked(True)
        else:
            self.radio_student.setChecked(True)
        self.inp_hostname.setText(str(data.get("teacher_hostname") or "profesor"))
        self.inp_teacher_host.setText(str(data.get("teacher_host") or ""))
        self.inp_teacher_ip.setText(str(data.get("teacher_ip") or ""))
        self.set_combo(self.combo_network, data.get("network_method", "dhcp"))
        self.inp_static_ip.setText(str(data.get("static_ip") or ""))
        self.inp_gateway.setText(str(data.get("static_gateway") or ""))
        self.inp_dns.setText(str(data.get("static_dns") or ""))
        self.inp_epoptes_user.setText(str(data.get("epoptes_user") or ""))
        self.chk_pwd_change.setChecked(bool(data.get("force_password_change")))
        self.table_accounts.setRowCount(0)
        students = data.get("students") or []
        if isinstance(students, list):
            for student in students:
                if isinstance(student, dict):
                    self.add_account_row(str(student.get("user", "")), str(student.get("password", "")))
        domains = data.get("blocked_domains")
        if isinstance(domains, list) and domains:
            self.domains_edit.setPlainText("\n".join(str(d) for d in domains))
        self.set_combo(self.combo_blockmode, data.get("block_mode", "hosts"))
        self.chk_browser.setChecked(bool(data.get("browser_policies", True)))
        packages = data.get("packages") or []
        extra = []
        if isinstance(packages, list):
            for name in packages:
                name = str(name)
                if name in self.package_checks:
                    self.package_checks[name].setChecked(True)
                else:
                    extra.append(name)
        self.inp_extra_packages.setText(" ".join(extra))
        self.set_combo(self.combo_vscode, data.get("vscode", "auto"))
        self.set_combo(self.combo_usb, data.get("usbguard_mode", "new-devices"))
        self.chk_xorg.setChecked(bool(data.get("force_xorg", True)))
        self.chk_upgrade.setChecked(bool(data.get("upgrade")))
        self.chk_unattended.setChecked(bool(data.get("unattended_upgrades")))
        self.update_network_fields()
        self.refresh_preview()

    @staticmethod
    def set_combo(box: QComboBox, value: object) -> None:
        index = box.findData(value)
        if index >= 0:
            box.setCurrentIndex(index)

    def validate(self) -> list[str]:
        errors: list[str] = []
        profile = self.build_profile()
        users = [str(s["user"]) for s in profile["students"]]  # type: ignore[index]
        if not users:
            errors.append(self.t("err_no_users"))
        for user in users:
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_.-]*$", user):
                errors.append(self.t("err_user") + user)
        duplicates = {u for u in users if users.count(u) > 1}
        if duplicates:
            errors.append(self.t("err_dup") + ", ".join(sorted(duplicates)))
        for student in profile["students"]:  # type: ignore[union-attr]
            if not student.get("password"):
                errors.append(self.t("err_password", user=student.get("user") or "?"))
        if profile["network_method"] == "static" and not profile["static_ip"]:
            errors.append(self.t("err_static"))
        if not profile["blocked_domains"]:
            errors.append(self.t("err_domains"))
        return errors

    # ------------------------------------------------------------------
    # Resumen
    # ------------------------------------------------------------------
    def yesno(self, value: object) -> str:
        return self.t("yes") if value else self.t("no")

    def refresh_summary(self) -> None:
        if not hasattr(self, "summary"):
            return
        profile = self.build_profile()
        role = self.t("role_teacher") if profile["role"] == "profesor" else self.t("role_student")
        rows: list[tuple[str, str]] = [(self.t("sum_role"), role)]
        if profile["role"] == "profesor":
            rows.append((self.t("sum_host"), f"{profile['teacher_hostname']}.local"))
            if profile["network_method"] == "static":
                network = f"{self.t('net_static')}: {profile['static_ip']}"
            else:
                network = self.t("net_dhcp")
            rows.append((self.t("sum_network"), network))
            rows.append((self.t("sum_epoptes_user"), str(profile["epoptes_user"] or "-")))
        else:
            teacher = str(profile["teacher_host"] or "profesor.local")
            if profile["teacher_ip"]:
                teacher += f" ({profile['teacher_ip']})"
            rows.append((self.t("sum_teacher"), teacher))
            rows.append((self.t("sum_accounts"), ", ".join(str(s["user"]) for s in profile["students"])))  # type: ignore[index]
            rows.append((self.t("sum_domains"), str(len(profile["blocked_domains"]))))  # type: ignore[arg-type]
            rows.append((self.t("sum_packages"), str(len(profile["packages"]))))  # type: ignore[arg-type]
            rows.append((self.t("sum_block"), self.t(BLOCK_KEYS.get(str(profile["block_mode"]), "block_hosts"))))
            rows.append((self.t("sum_usbguard"), self.t(USB_KEYS.get(str(profile["usbguard_mode"]), "usb_new"))))
            rows.append((self.t("sum_vscode"), self.t(VSCODE_KEYS.get(str(profile["vscode"]), "vscode_auto"))))
            rows.append((self.t("sum_xorg"), self.yesno(profile["force_xorg"])))
            rows.append((self.t("sum_browser"), self.yesno(profile["browser_policies"])))
            rows.append((self.t("sum_unattended"), self.yesno(profile["unattended_upgrades"])))
        mode = self.t("sum_dryrun") if self.chk_dryrun.isChecked() else self.t("sum_real")
        rows.append((self.t("sum_mode"), mode))

        cells = "".join(
            f"<tr><td style='color:#98a2b3; padding:4px 14px 4px 0'>{label}</td>"
            f"<td style='padding:4px 0'><b>{value}</b></td></tr>"
            for label, value in rows
        )
        self.summary.setHtml(f"<table cellspacing='0'>{cells}</table>")

    # ------------------------------------------------------------------
    # Comando
    # ------------------------------------------------------------------
    def command_parts(self) -> list[str]:
        script = str(self.script_path) if self.script_path else "lab-setup.sh"
        parts: list[str] = []
        if os.geteuid() != 0:
            parts.append("pkexec")
        parts += [script, "--config", "<perfil.json>", "--yes"]
        if self.chk_dryrun.isChecked():
            parts.append("--dry-run")
        if self.chk_verbose.isChecked():
            parts.append("--verbose")
        return parts

    def update_command_preview(self) -> None:
        if hasattr(self, "command_preview"):
            self.command_preview.setPlainText(" ".join(self.command_parts()))

    # ------------------------------------------------------------------
    # Ejecución
    # ------------------------------------------------------------------
    def set_status(self, key: str) -> None:
        self._status_key = key
        if hasattr(self, "status_label"):
            self.status_label.setText(self.t(key))

    def write_temp_profile(self, profile: dict[str, object]) -> Path:
        folder = Path(tempfile.mkdtemp(prefix="lab-setup-gui-"))
        path = folder / "perfil.json"
        path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
        path.chmod(0o600)
        return path

    def apply_profile(self) -> None:
        if self.proc is not None:
            return
        errors = self.validate()
        if errors:
            QMessageBox.warning(self, self.t("err_title"), "\n".join(errors))
            return
        if not self.script_path:
            QMessageBox.critical(self, self.t("err_title"), self.t("err_script"))
            return
        dry_run = self.chk_dryrun.isChecked()
        if not dry_run:
            answer = QMessageBox.question(self, self.t("confirm_title"), self.t("confirm_apply"))
            if answer != QMessageBox.StandardButton.Yes:
                return
        profile = self.build_profile()
        self.profile_path = self.write_temp_profile(profile)

        args = [str(self.script_path), "--config", str(self.profile_path), "--yes"]
        if dry_run:
            args.append("--dry-run")
        if self.chk_verbose.isChecked():
            args.append("--verbose")

        if os.geteuid() == 0:
            program, proc_args = args[0], args[1:]
        elif shutil.which("pkexec"):
            program, proc_args = "pkexec", args
        else:
            QMessageBox.critical(self, self.t("err_title"), self.t("err_pkexec"))
            return

        self.nav.setCurrentRow(4)
        self.console.clear()
        self.progress.setRange(0, 0)
        self.set_status("status_running")
        self.btn_apply.setEnabled(False)
        self.btn_apply_footer.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.update_command_preview()

        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.read_process_output)
        self.proc.finished.connect(self.process_finished)
        self.proc.errorOccurred.connect(self.process_error)
        self.proc.start(program, proc_args)

    def read_process_output(self) -> None:
        if not self.proc:
            return
        data = bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
        cursor = self.console.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.console.setTextCursor(cursor)
        self.console.insertPlainText(data)
        self.console.moveCursor(QTextCursor.MoveOperation.End)

    def process_finished(self, exit_code: int, _status: object) -> None:
        self.progress.setRange(0, 100)
        self.progress.setValue(100 if exit_code == 0 else 0)
        if exit_code == 0:
            self.set_status("status_done")
        elif exit_code in (126, 127):
            self.set_status("status_cancelled")
        else:
            self.set_status("status_failed")
        self.console.appendPlainText(f"\n[lab-setup] código de salida: {exit_code}")
        self.finish_run()

    def process_error(self, _error: object) -> None:
        if self.proc:
            self.console.appendPlainText(f"[lab-setup] error: {self.proc.errorString()}")
        self.set_status("status_failed")
        self.finish_run()

    def finish_run(self) -> None:
        self.btn_apply.setEnabled(True)
        self.btn_apply_footer.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.proc = None
        if self.profile_path:
            shutil.rmtree(self.profile_path.parent, ignore_errors=True)
            self.profile_path = None

    def stop_process(self) -> None:
        if self.proc:
            self.proc.terminate()
            self.set_status("status_cancelled")

    # ------------------------------------------------------------------
    # Perfiles
    # ------------------------------------------------------------------
    def refresh_preview(self) -> None:
        if hasattr(self, "preview"):
            self.preview.setPlainText(json.dumps(self.build_profile(), ensure_ascii=False, indent=2))

    def save_profile(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, self.t("btn_save_profile"), str(Path.home() / "perfil-lab.json"), "JSON (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self.build_profile(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, self.t("err_title"), self.t("save_error") + str(exc))
            return
        self.set_status("status_ready")
        QMessageBox.information(self, "Lab Setup", self.t("saved_ok"))

    def load_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.t("btn_load_profile"), str(Path.home()), "JSON (*.json);;Todos los archivos (*)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("el perfil debe ser un objeto JSON")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, self.t("err_title"), self.t("load_error") + str(exc))
            return
        self.apply_loaded_profile(data)
        self.set_status("status_ready")
        QMessageBox.information(self, "Lab Setup", self.t("loaded_ok"))

    # ------------------------------------------------------------------
    # Cierre
    # ------------------------------------------------------------------
    def closeEvent(self, event: object) -> None:
        if self.proc is not None:
            self.proc.terminate()
            self.proc.waitForFinished(2000)
        super().closeEvent(event)  # type: ignore[arg-type]


def main() -> int:
    smoke = "--smoke-test" in sys.argv
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Lab Setup")
    window = MainWindow()
    if smoke:
        profile = window.build_profile()
        assert profile["role"] in ("profesor", "alumno")
        assert window.validate() == []
        print("GUI smoke test OK")
        return 0
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
