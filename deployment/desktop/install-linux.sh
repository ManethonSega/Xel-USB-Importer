#!/bin/sh
# Install a previously verified local development package for the current user.
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
prefix=${1:-"$HOME/.local/opt/xel-desktop-dev"}
case "$prefix" in /*) ;; *) echo "Use an absolute installation directory" >&2; exit 2;; esac
[ -x "$source_dir/XelDesktop/XelDesktop" ] || { echo "Invalid package" >&2; exit 2; }
# Never install into an existing directory or replace an earlier application.
mkdir -p -- "$(dirname -- "$prefix")"
mkdir -m 700 -- "$prefix"
cp -R -- "$source_dir/XelDesktop/." "$prefix/"
if [ "${XEL_NO_SHORTCUT:-0}" != 1 ]; then
    applications=${XDG_DATA_HOME:-"$HOME/.local/share"}/applications
    mkdir -p -- "$applications"
    case "$prefix" in *\"*|*\$*|*\`*|*\\*|*%*) echo "Installed. Start from $prefix/XelDesktop (shortcut path unsupported)."; exit 0;; esac
    (set -C; printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Xel USB Importer (development)' "Exec=\"$prefix/XelDesktop\"" 'Terminal=false' > "$applications/xel-desktop-dev.desktop") || echo "Existing shortcut preserved"
    autostart=${XDG_CONFIG_HOME:-"$HOME/.config"}/autostart
    mkdir -p -- "$autostart"
    (set -C; printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Xel Desktop queue coordinator' "Exec=\"$prefix/XelDesktop\" --coordinator" 'Terminal=false' > "$autostart/xel-desktop-coordinator.desktop") || echo "Existing coordinator startup preserved"
fi
printf 'Installed at %s\n' "$prefix/XelDesktop"
