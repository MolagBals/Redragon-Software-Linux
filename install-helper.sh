#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this installer with sudo: sudo $0" >&2
    exit 1
fi

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BIN="$ROOT/build/mouse_m908"
HELPER="$ROOT/m686_privileged.py"
MODEL="$ROOT/m686_gui_model.py"
POLICY="$ROOT/packaging/org.redragon.m686.policy"
DEST=/usr/local/libexec/redragon-m686

for file in "$BIN" "$HELPER" "$MODEL" "$POLICY"; do
    if [ ! -f "$file" ]; then
        echo "Required file missing: $file" >&2
        exit 1
    fi
done

install -d -o root -g root -m 0755 "$DEST"
install -o root -g root -m 0755 "$BIN" "$DEST/mouse_m908"
install -o root -g root -m 0755 "$HELPER" "$DEST/helper"
install -o root -g root -m 0644 "$MODEL" "$DEST/m686_gui_model.py"
install -D -o root -g root -m 0644 "$POLICY" /usr/share/polkit-1/actions/org.redragon.m686.policy

printf 'Installed root-owned M686 helper and PolicyKit actions.\n'
printf 'Launch the GUI as your normal user: python3 "%s/m686_gui.py"\n' "$ROOT"
