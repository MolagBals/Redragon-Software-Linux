#!/usr/bin/python3
"""Root-owned narrow command helper for the M686 Tk GUI."""
from __future__ import annotations

import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys
import tempfile

from m686_gui_model import BUTTONS, M686Profile

LIBEXEC = Path("/usr/local/libexec/redragon-m686")
BINARY = LIBEXEC / "mouse_m908"
MAX_CONFIG_BYTES = 8192


def build_command(
    action: str,
    binary: str | Path,
    config_path: str | Path | None = None,
    *,
    button: str | None = None,
) -> list[str]:
    executable = str(binary)
    if action == "read" and config_path is None and button is None:
        return [executable, "-R", "-", "-M", "686"]
    if action == "apply-button" and config_path is not None and button in BUTTONS:
        return [
            executable, "-c", str(config_path), "-M", "686",
            "--write-button", str(button),
        ]
    if action == "apply-dpi" and config_path is not None:
        return [executable, "-c", str(config_path), "-M", "686", "--write-dpi"]
    if action == "apply-lighting" and config_path is not None:
        return [executable, "-c", str(config_path), "-M", "686", "--write-lighting"]
    raise ValueError("Only fixed read, per-button apply, DPI, and lighting actions are allowed.")


def validate_profile_text(text: str, led_mode: str = "rainbow") -> str:
    profile = M686Profile.from_ini(text, led_mode=led_mode)
    return profile.to_ini()


def _user_config(uid: int) -> Path:
    home = Path(pwd.getpwuid(uid).pw_dir)
    config_dir = home / ".config" / "redragon-m686"
    if config_dir.is_symlink():
        raise ValueError("Refusing a symlinked M686 config directory.")
    if config_dir.resolve() != config_dir:
        raise ValueError("Refusing a redirected M686 config directory.")
    return config_dir / "pending.ini"


def _read_user_config(path: Path, uid: int) -> str:
    if path.is_symlink():
        raise ValueError("Refusing a symlinked profile file.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("Profile must be a regular file.")
        if metadata.st_uid != uid:
            raise ValueError("Profile must be owned by the authenticated user.")
        if metadata.st_mode & 0o022:
            raise ValueError("Profile must not be group- or world-writable.")
        if metadata.st_size > MAX_CONFIG_BYTES:
            raise ValueError("Profile file is too large.")
        with os.fdopen(fd, "r", encoding="utf-8", errors="strict", closefd=False) as stream:
            return stream.read(MAX_CONFIG_BYTES + 1)
    finally:
        os.close(fd)


def _apply_narrow(action: str, uid: int) -> int:
    profile_path = _user_config(uid)
    profile_text = _read_user_config(profile_path, uid)
    if len(profile_text.encode("utf-8")) > MAX_CONFIG_BYTES:
        raise ValueError("Profile file is too large.")
    clean_text = validate_profile_text(profile_text)
    fd, temp_name = tempfile.mkstemp(prefix="m686-", suffix=".ini", dir="/run")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(clean_text)
        command = build_command(action, BINARY, temp_name)
        result = subprocess.run(command, check=False, timeout=90)
        return result.returncode
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def _run(action: str, uid: int, button: str | None = None) -> int:
    if action == "read":
        result = subprocess.run(build_command("read", BINARY), check=False, timeout=90)
        return result.returncode

    if action == "apply-button" and button in BUTTONS:
        return _apply_narrow(action, uid)

    if action in {"apply-dpi", "apply-lighting"}:
        return _apply_narrow(action, uid)

    raise ValueError("Allowed actions are: read, apply-button <button>, apply-dpi, apply-lighting.")


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if os.geteuid() != 0:
        print("Run this helper only through pkexec.", file=sys.stderr)
        return 126
    valid_read = arguments == ["read"]
    valid_button = len(arguments) == 2 and arguments[0] == "apply-button" and arguments[1] in BUTTONS
    valid_narrow = len(arguments) == 1 and arguments[0] in {"apply-dpi", "apply-lighting"}
    if not (valid_read or valid_button or valid_narrow):
        print(
            "Usage: redragon-m686-helper read | apply-button BUTTON | apply-dpi | apply-lighting",
            file=sys.stderr,
        )
        return 2
    try:
        raw_uid = os.environ.get("PKEXEC_UID")
        if raw_uid is None or not raw_uid.isdecimal():
            raise ValueError("pkexec did not provide the caller UID.")
        action = arguments[0]
        button = arguments[1] if valid_button else None
        return _run(action, int(raw_uid), button)
    except subprocess.TimeoutExpired:
        print("M686 operation timed out.", file=sys.stderr)
        return 124
    except (OSError, ValueError, KeyError) as exc:
        print(f"M686 helper refused the request: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
