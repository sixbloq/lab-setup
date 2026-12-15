# Lab Setup

Herramienta de configuración para salas de computación con **Epoptes**.
Configura un equipo como **Profesor** (servidor) o **Alumno** (cliente),
con cuentas de estudiante, bloqueo de distracciones, USBGuard y más.

[English](#english) · [Español](#español)

---

# English

## What it is

`lab-setup` is a CLI engine (`lab-setup.sh`) plus a desktop GUI
(`gui/lab_setup_gui.py`) to provision a school computer lab:

- **Teacher role**: installs Epoptes and Avahi, publishes the machine as
  `profesor.local` on the LAN, optionally configures DHCP or a static IP,
  adds the admin user to the `epoptes` group and opens the needed ports.
- **Student role**: installs the Epoptes client, connects it to the teacher,
  creates non-admin student accounts, installs programming packages,
  blocks distracting websites (hosts file, dnsmasq and/or browser policies),
  enforces an Xorg session (required by Epoptes), sets up USBGuard and
  optional unattended security upgrades.

The GUI builds a JSON profile and runs the engine with `pkexec`, so the
same configuration can be saved and reused across every machine.

## Requirements

- Debian/Ubuntu-based lab machines (`apt-get`, `systemd`).
- `bash` 4.4+, `python3` (used to read JSON profiles).
- Optional: `avahi`, `snap` or `flatpak` for VS Code, `ufw`, `dnsmasq`.
- For the GUI: Python 3 with **PySide6** and `pkexec` (PolicyKit).

```bash
# GUI dependencies (Ubuntu example)
sudo apt install python3-pip policykit-1
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

If `gui/` sits next to `lab-setup.sh`, running the script prepares these
dependencies automatically (PySide6 in `/opt/lab-setup/venv` when needed)
and creates the `lab-setup-gui` launcher. Set `install_gui_deps: false` in
the profile to skip it.

## Quick start

```bash
git clone <repo> lab-setup && cd lab-setup
chmod +x lab-setup.sh

# Teacher machine (interactive)
sudo ./lab-setup.sh --role profesor

# Student machine using a saved profile
sudo ./lab-setup.sh --config profiles/ejemplo.json --yes

# Preview everything without changing anything
./lab-setup.sh --config profiles/ejemplo.json --dry-run

# GUI
python3 gui/lab_setup_gui.py
```

## CLI reference

```
lab-setup.sh [OPTIONS]

  --role profesor|alumno   Device role (otherwise asked or read from profile)
  --config FILE            JSON profile with the full configuration
  --dry-run                Show what it would do, change nothing
  --yes                    Never ask; use profile values
  --verbose                Print every command executed
  --revert                 Restore files modified by lab-setup
  --usb ACTION [MIN]       Control USB drives on this machine:
                           allow, allow MIN, block, status
  --help                   Show help
  --version                Show version
```

Everything is logged to `/var/log/lab-setup.log` (or `/tmp/lab-setup.log`
when not root). A lock file prevents two instances from running at once.

## Profile format

Profiles are plain JSON. See [`profiles/ejemplo.json`](profiles/ejemplo.json).

| Key | Type | Default | Meaning |
|---|---|---|---|
| `role` | `"profesor"` / `"alumno"` | asked | Device role |
| `teacher_hostname` | string | `profesor` | Network name of the teacher machine |
| `teacher_host` | string | `<hostname>.local` | Name students resolve |
| `teacher_ip` | string | auto (Avahi) | Teacher IP if mDNS is unavailable |
| `network_method` | `"dhcp"` / `"static"` | `dhcp` | Teacher network mode |
| `static_ip`, `static_gateway`, `static_dns` | string | `""` | Used when static |
| `epoptes_user` | string | current user | Added to the `epoptes` group |
| `student_shell` | string | `/bin/bash` | Shell for student accounts |
| `common_password` | string | `""` | Fallback password for students |
| `force_password_change` | bool | `false` | `chage -d 0` on each account |
| `students` | list of `{user, password}` | 3 demo accounts | Accounts to create |
| `blocked_domains` | list of strings | games/streaming list | Domains to block |
| `block_mode` | `"hosts"` / `"dnsmasq"` | `hosts` | Blocking method |
| `browser_policies` | bool | `true` | Firefox/Chromium policy files |
| `packages` | list of strings | dev toolchain | Packages for the lab |
| `vscode` | `"auto"`, `"snap"`, `"deb"`, `"flatpak"`, `"none"` | `auto` | VS Code install method |
| `usbguard_mode` | `"new-devices"`, `"all-hid"`, `"disabled"` | `new-devices` | USB policy |
| `force_xorg` | bool | `true` | Disable Wayland (GDM) / force X11 |
| `upgrade` | bool | `false` | `apt-get upgrade` first |
| `unattended_upgrades` | bool | `false` | Enable automatic security updates |
| `install_gui_deps` | bool | `true` | Prepare PySide6/PolicyKit when the GUI is next to the script |

Passwords are never written to the log. Generated passwords are printed
only on the terminal (or with `LAB_SETUP_SHOW_PASSWORDS=1`).

## GUI

`gui/lab_setup_gui.py` (PySide6, bilingual ES/EN, light/dark theme):

![Lab Setup GUI - student configuration](docs/gui-alumno.png)

More screenshots in [`docs/`](docs/).

- **Device role** – teacher or student.
- **Teacher** – hostname, Epoptes admin user, DHCP/static network.
- **Student** – teacher server/IP, editable account table with password
  generation, blocklist editor (import/export), package picker, USBGuard,
  Xorg, VS Code and update options.
- **Advanced** – dry-run, verbose, command preview.
- **Run** – configuration summary, live engine output, progress and
  authorization through `pkexec`.
- **Profiles** – save/load the whole configuration as JSON.

`Ctrl+Enter` applies the configuration.

## Reverting

Every touched file is backed up under `/var/lib/lab-setup/` before being
modified:

```bash
sudo ./lab-setup.sh --revert --yes
```

This restores original files, removes files created by lab-setup and strips
the managed block from `/etc/hosts`. Student accounts are **not** deleted
automatically.

## USB control in the classroom

Student machines get a `lab-usb` helper. The teacher selects the clients in
Epoptes and runs it as root ("Execute command"):

| Command | Effect |
|---|---|
| `lab-usb allow` | Enables USB drives until blocked again |
| `lab-usb allow 20` | Enables USB for 20 minutes, then blocks automatically |
| `lab-usb block` | Blocks USB devices again |
| `lab-usb status` | Shows the current state |

On the student machine itself the same actions are available with
`sudo ./lab-setup.sh --usb allow|block|status`.

## Troubleshooting

- **Students can't find the teacher**: both machines must be on the same
  LAN with Avahi allowed (mDNS, UDP 5353), or set `teacher_ip` in the profile.
  Firewalls must allow TCP 789 and SSH 22.
- **Epoptes doesn't see or control screens**: the student session must be
  Xorg. Check that `WaylandEnable=false` took effect after a reboot.
- **Blocking can be bypassed**: `/etc/hosts` doesn't stop DNS-over-HTTPS or
  VPNs. Use `block_mode: "dnsmasq"` together with browser policies.
- **A USB stick is blocked**: temporarily on the student machine run
  `sudo systemctl stop usbguard` (or do it remotely from Epoptes) and
  `sudo systemctl start usbguard` to re-enable.
- **`all-hid` USB mode**: it blocks every non-HID USB device, including
  webcams, Wi-Fi dongles and pendrives. Use it only when you know the hardware.
- **GUI can't elevate**: install PolicyKit/`pkexec` or launch the GUI as root.
- **Logs**: `/var/log/lab-setup.log`.

## Project structure

```
lab-setup/
├── README.md            # This file (EN + ES)
├── requirements.txt     # GUI Python dependencies
├── lab-setup.sh         # CLI engine
├── gui/
│   └── lab_setup_gui.py # PySide6 desktop GUI
└── profiles/
    └── ejemplo.json     # Example profile
```

## Security notes

- Protect profile files containing passwords (`chmod 600`); the GUI creates
  temporary profiles with `600` and removes them after each run.
- Change the demo passwords, and prefer long random ones.
- Epoptes relies on SSH keys distributed to the clients; keep the teacher
  machine trusted on the lab network.

## License

Lab Setup is free software released under the **GNU General Public License
v3.0 or later** (GPL-3.0-or-later). You can redistribute it and/or modify it
under the terms of the GPL as published by the Free Software Foundation.
See [LICENSE](LICENSE) for the full text.

Copyright (C) 2026 Ignacio Saavedra.

---

# Español

## Qué es

`lab-setup` es un motor CLI (`lab-setup.sh`) más una GUI de escritorio
(`gui/lab_setup_gui.py`) para preparar una sala de computación escolar:

- **Rol Profesor**: instala Epoptes y Avahi, publica el equipo como
  `profesor.local` en la red local, permite configurar DHCP o IP fija,
  añade al administrador al grupo `epoptes` y abre los puertos necesarios.
- **Rol Alumno**: instala el cliente de Epoptes, lo conecta al profesor,
  crea cuentas de alumno sin privilegios, instala paquetes de programación,
  bloquea sitios de distracción (hosts, dnsmasq y/o políticas de navegador),
  fuerza la sesión Xorg (necesaria para Epoptes), configura USBGuard y
  actualizaciones automáticas de seguridad opcionales.

La GUI genera un perfil JSON y ejecuta el motor con `pkexec`, así que la
misma configuración se puede guardar y reutilizar en todos los equipos.

## Requisitos

- Equipos Debian/Ubuntu (`apt-get`, `systemd`).
- `bash` 4.4+, `python3` (se usa para leer perfiles JSON).
- Opcional: `avahi`, `snap` o `flatpak` para VS Code, `ufw`, `dnsmasq`.
- Para la GUI: Python 3 con **PySide6** y `pkexec` (PolicyKit).

```bash
# Dependencias de la GUI (ejemplo en Ubuntu)
sudo apt install python3-pip policykit-1
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Si `gui/` está junto a `lab-setup.sh`, al ejecutar el script se preparan estas
dependencias automáticamente (PySide6 en `/opt/lab-setup/venv` si hace falta)
y se crea el lanzador `lab-setup-gui`. Pon `install_gui_deps: false` en el
perfil para omitirlo.

## Inicio rápido

```bash
git clone <repo> lab-setup && cd lab-setup
chmod +x lab-setup.sh

# Equipo del profesor (interactivo)
sudo ./lab-setup.sh --role profesor

# Equipo alumno con un perfil guardado
sudo ./lab-setup.sh --config profiles/ejemplo.json --yes

# Ver todo sin cambiar nada
./lab-setup.sh --config profiles/ejemplo.json --dry-run

# GUI
python3 gui/lab_setup_gui.py
```

## Referencia del CLI

```
lab-setup.sh [OPCIONES]

  --role profesor|alumno   Rol del equipo (si no, pregunta o lo toma del perfil)
  --config ARCHIVO         Perfil JSON con toda la configuración
  --dry-run                Muestra lo que haría sin cambiar nada
  --yes                    No pregunta; usa los valores del perfil
  --verbose                Muestra cada comando ejecutado
  --revert                 Restaura los archivos modificados por lab-setup
  --usb ACCION [MIN]       Controla los pendrives USB de este equipo:
                           allow, allow MIN, block, status
  --help                   Muestra la ayuda
  --version                Muestra la versión
```

Todo queda en `/var/log/lab-setup.log` (o `/tmp/lab-setup.log` sin root).
Un archivo de bloqueo impide dos ejecuciones simultáneas.

## Formato del perfil

Los perfiles son JSON simple. Ver [`profiles/ejemplo.json`](profiles/ejemplo.json).

| Clave | Tipo | Valor por defecto | Significado |
|---|---|---|---|
| `role` | `"profesor"` / `"alumno"` | se pregunta | Rol del equipo |
| `teacher_hostname` | string | `profesor` | Nombre de red del profesor |
| `teacher_host` | string | `<nombre>.local` | Nombre que resuelven los alumnos |
| `teacher_ip` | string | auto (Avahi) | IP del profesor si no hay mDNS |
| `network_method` | `"dhcp"` / `"static"` | `dhcp` | Modo de red del profesor |
| `static_ip`, `static_gateway`, `static_dns` | string | `""` | Solo con IP fija |
| `epoptes_user` | string | usuario actual | Se añade al grupo `epoptes` |
| `student_shell` | string | `/bin/bash` | Shell de las cuentas |
| `common_password` | string | `""` | Contraseña común de respaldo |
| `force_password_change` | bool | `false` | `chage -d 0` por cuenta |
| `students` | lista `{user, password}` | 3 cuentas de ejemplo | Cuentas a crear |
| `blocked_domains` | lista de strings | juegos/streaming | Dominios a bloquear |
| `block_mode` | `"hosts"` / `"dnsmasq"` | `hosts` | Método de bloqueo |
| `browser_policies` | bool | `true` | Políticas de Firefox/Chromium |
| `packages` | lista de strings | herramientas dev | Paquetes del aula |
| `vscode` | `"auto"`, `"snap"`, `"deb"`, `"flatpak"`, `"none"` | `auto` | Método de instalación |
| `usbguard_mode` | `"new-devices"`, `"all-hid"`, `"disabled"` | `new-devices` | Política USB |
| `force_xorg` | bool | `true` | Desactiva Wayland (GDM) / fuerza X11 |
| `upgrade` | bool | `false` | `apt-get upgrade` primero |
| `unattended_upgrades` | bool | `false` | Actualizaciones automáticas |
| `install_gui_deps` | bool | `true` | Prepara PySide6/PolicyKit si la GUI está junto al script |

Las contraseñas nunca se escriben en el log. Las contraseñas generadas se
muestran solo en la terminal (o con `LAB_SETUP_SHOW_PASSWORDS=1`).

## GUI

`gui/lab_setup_gui.py` (PySide6, bilingüe ES/EN, tema claro/oscuro):

![GUI de Lab Setup - ejecución](docs/gui-ejecutar.png)

Más capturas en [`docs/`](docs/).

- **Rol del equipo** – profesor o alumno.
- **Profesor** – nombre del equipo, usuario Epoptes, red DHCP/IP fija.
- **Alumno** – servidor/IP del profesor, tabla de cuentas editable con
  generador de contraseñas, editor de dominios (importar/exportar), selector
  de paquetes, USBGuard, Xorg, VS Code y actualizaciones.
- **Avanzado** – dry-run, verbose y vista previa del comando.
- **Ejecutar** – resumen de la configuración, salida en vivo del motor,
  progreso y autorización mediante `pkexec`.
- **Perfiles** – guardar/cargar toda la configuración como JSON.

`Ctrl+Enter` aplica la configuración.

## Revertir cambios

Cada archivo tocado se respalda en `/var/lib/lab-setup/` antes de modificarse:

```bash
sudo ./lab-setup.sh --revert --yes
```

Restaura los archivos originales, elimina los creados por lab-setup y quita
el bloque gestionado de `/etc/hosts`. Las cuentas de alumno **no** se eliminan
automáticamente.

## Control de USB en el aula

Los equipos alumnos reciben el comando `lab-usb`. El profesor selecciona los
clientes en Epoptes y lo ejecuta como root ("Ejecutar comando"):

| Comando | Efecto |
|---|---|
| `lab-usb allow` | Habilita los pendrives hasta volver a bloquear |
| `lab-usb allow 20` | Habilita USB 20 minutos y luego bloquea solo |
| `lab-usb block` | Vuelve a bloquear los dispositivos USB |
| `lab-usb status` | Muestra el estado actual |

En el propio equipo alumno las mismas acciones están disponibles con
`sudo ./lab-setup.sh --usb allow|block|status`.

## Solución de problemas

- **Los alumnos no encuentran al profesor**: ambos equipos deben estar en la
  misma red y Avahi debe estar permitido (mDNS, UDP 5353), o indica
  `teacher_ip` en el perfil. El cortafuegos debe permitir TCP 789 y SSH 22.
- **Epoptes no ve ni controla las pantallas**: la sesión del alumno debe ser
  Xorg. Comprueba que `WaylandEnable=false` se aplicó tras reiniciar.
- **El bloqueo se puede saltar**: `/etc/hosts` no detiene DNS-over-HTTPS ni
  VPN. Usa `block_mode: "dnsmasq"` junto con las políticas de navegador.
- **Un pendrive está bloqueado**: en el equipo alumno ejecuta
  `sudo systemctl stop usbguard` (o hazlo en remoto desde Epoptes) y
  `sudo systemctl start usbguard` para volver a bloquear.
- **Modo USB `all-hid`**: bloquea todo lo que no sea teclado/ratón, incluido
  webcams, adaptadores Wi-Fi USB y pendrives. Úsalo solo si conoces el hardware.
- **La GUI no puede elevar permisos**: instala PolicyKit/`pkexec` o abre la GUI
  como root.
- **Logs**: `/var/log/lab-setup.log`.

## Estructura del proyecto

```
lab-setup/
├── README.md            # Este archivo (EN + ES)
├── requirements.txt     # Dependencias Python de la GUI
├── lab-setup.sh         # Motor CLI
├── gui/
│   └── lab_setup_gui.py # GUI de escritorio en PySide6
└── profiles/
    └── ejemplo.json     # Perfil de ejemplo
```

## Notas de seguridad

- Protege los perfiles que contengan contraseñas (`chmod 600`); la GUI crea
  perfiles temporales con permisos `600` y los borra al terminar cada ejecución.
- Cambia las contraseñas de ejemplo y prefiere contraseñas largas y aleatorias.
- Epoptes se apoya en claves SSH distribuidas a los clientes; mantén el equipo
  del profesor en una red de confianza.

## Licencia

Lab Setup es software libre bajo la **GNU General Public License v3.0 o
posterior** (GPL-3.0-or-later). Puedes redistribuirlo y/o modificarlo bajo
los términos de la GPL publicada por la Free Software Foundation.
Consulta [LICENSE](LICENSE) para el texto completo.

Copyright (C) 2026 Ignacio Saavedra.
