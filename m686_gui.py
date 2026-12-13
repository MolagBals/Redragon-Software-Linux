#!/usr/bin/env python3
"""Minimal Tk GUI for editing the captured M686 profile 1."""
from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import messagebox, ttk

from m686_gui_model import BUTTON_ACTIONS, BUTTONS, LED_MODES, M686Profile

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / "profiles" / "user-read-profile1.ini"
USER_CONFIG = Path.home() / ".config" / "redragon-m686" / "pending.ini"
HELPER = Path("/usr/local/libexec/redragon-m686/helper")


def build_pkexec_command(
    action: str,
    pkexec: str,
    helper: str | Path,
    button: str | None = None,
) -> list[str]:
    if action == "apply-button" and button in BUTTONS:
        return [str(pkexec), str(helper), action, button]
    if action in {"apply-dpi", "apply-lighting"} and button is None:
        return [str(pkexec), str(helper), action]
    if action in {"read", "apply"} and button is None:
        return [str(pkexec), str(helper), action]
    raise ValueError("Only fixed read, apply, DPI, lighting, or per-button actions are allowed.")


def save_profile(path: str | Path, profile: M686Profile) -> None:
    profile.validate()
    target = Path(path)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.parent.is_symlink() or target.is_symlink():
        raise ValueError("Refusing a symlinked profile path.")
    fd, temp_name = tempfile.mkstemp(prefix=".m686-", dir=target.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(profile.to_ini())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
        os.chmod(target, 0o600)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


def load_profile() -> tuple[M686Profile, bool]:
    if USER_CONFIG.is_file() and not USER_CONFIG.is_symlink():
        return M686Profile.from_ini(USER_CONFIG.read_text(encoding="utf-8")), False
    return M686Profile.from_ini(SNAPSHOT.read_text(encoding="utf-8"), led_mode="rainbow"), True


def _changed_buttons(base: M686Profile, current: M686Profile) -> list[str]:
    return [button for button in BUTTONS if base.buttons.get(button) != current.buttons.get(button)]


def read_live_profile() -> tuple[M686Profile | None, str]:
    """Read profile 1 from the device through the root-owned helper."""
    pkexec = shutil.which("pkexec")
    if not pkexec:
        return None, "pkexec was not found."
    if not HELPER.is_file():
        return None, "the privileged helper is not installed."
    command = build_pkexec_command("read", pkexec, HELPER)
    try:
        result = subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=120
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"live read failed: {exc}"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or f"exit status {result.returncode}").strip()
        return None, f"live read failed: {detail}"
    try:
        # The device reader does not print lightmode. The caller keeps the last
        # known template for display and does not treat lighting as verified.
        profile = M686Profile.from_ini(result.stdout, led_mode="rainbow")
    except ValueError as exc:
        return None, f"live read returned an invalid profile: {exc}"
    return profile, ""


def _battery_text(profile: M686Profile) -> str:
    return "unknown" if profile.battery_percent is None else f"{profile.battery_percent}%"


def compare_readback(expected: M686Profile, actual: M686Profile) -> list[str]:
    """Compare the fields the M686 reader actually exposes."""
    issues: list[str] = []
    if expected.report_rate != actual.report_rate:
        issues.append(
            f"poll rate expected {expected.report_rate} Hz, device reports {actual.report_rate} Hz"
        )
    if expected.dpi != actual.dpi:
        issues.append(
            "DPI expected "
            + "/".join(str(value) for value in expected.dpi)
            + ", device reports "
            + "/".join(str(value) for value in actual.dpi)
        )
    for button in BUTTONS:
        expected_action = expected.buttons.get(button)
        actual_action = actual.buttons.get(button)
        if expected_action != actual_action:
            issues.append(
                f"{button} expected {expected_action}, device reports {actual_action}"
            )
    return issues


def merge_live_profile(live: M686Profile, fallback: M686Profile) -> M686Profile:
    """Use live DPI/buttons/rate but keep the last known lighting template.

    The M686 reader does not print lightmode, so lighting cannot be treated as
    read back from the device.
    """
    return replace(live, led_mode=fallback.led_mode)


class M686App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Redragon M686 Vampire Elite")
        self.root.minsize(610, 580)
        self.profile, self.loaded_snapshot = load_profile()
        self.led_var = tk.StringVar(value=self.profile.led_mode)
        self.dpi_vars = [tk.StringVar(value=str(v)) for v in self.profile.dpi]
        self.button_vars = {
            key: tk.StringVar(value=self.profile.buttons[key]) for key in BUTTONS
        }
        self.status_var = tk.StringVar(value=self._snapshot_status())
        self.battery_var = tk.StringVar(value=f"Battery: {_battery_text(self.profile)}")
        self.live_read_ok = False
        self._build()
        self._refresh_from_device()

    def _snapshot_status(self) -> str:
        battery = _battery_text(self.profile)
        stage = "unknown" if self.profile.active_dpi_stage is None else str(self.profile.active_dpi_stage)
        source = "captured device read" if self.loaded_snapshot else "saved local profile"
        return f"Loaded {source}; captured battery {battery}; active DPI stage at capture: {stage}. Not a live read."

    def _build(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="Profile 1 settings", font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="The upstream M686 writer only targets profile 1. Switch profiles on the mouse; profile 2 editing is not supported here.",
            wraplength=570,
        ).pack(anchor="w", pady=(3, 8))
        ttk.Label(outer, textvariable=self.status_var, wraplength=570).pack(anchor="w", pady=(0, 12))

        ttk.Label(
            outer,
            text=f"Polling rate: {self.profile.report_rate} Hz (read-only; the current upstream M686 writer has no polling-rate write implementation).",
            wraplength=570,
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(outer, textvariable=self.battery_var, wraplength=570).pack(anchor="w", pady=(0, 8))

        dpi = ttk.LabelFrame(outer, text="DPI stages (100–16000, step 100)", padding=8)
        dpi.pack(fill="x", pady=8)
        for index, variable in enumerate(self.dpi_vars, 1):
            row = ttk.Frame(dpi)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=f"Stage {index}", width=16).pack(side="left")
            ttk.Spinbox(row, from_=100, to=16000, increment=100, textvariable=variable, width=12).pack(side="left")
            if self.profile.active_dpi_stage == index:
                ttk.Label(row, text="active at captured read").pack(side="left", padx=8)

        buttons = ttk.LabelFrame(outer, text="Buttons", padding=8)
        buttons.pack(fill="x", pady=8)
        button_labels = {
            "button_left": "Left click",
            "button_right": "Right click",
            "button_middle": "Middle click",
            "button_side_1": "Side button 1",
            "button_side_2": "Side button 2",
            "button_side_3": "Side button 3",
            "button_dpi_up": "DPI up",
            "button_dpi_down": "DPI down",
        }
        for key in BUTTONS:
            row = ttk.Frame(buttons)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=button_labels[key], width=16).pack(side="left")
            ttk.Combobox(row, textvariable=self.button_vars[key], values=BUTTON_ACTIONS, state="readonly", width=20).pack(side="left")

        lighting = ttk.Frame(outer)
        lighting.pack(fill="x", pady=8)
        ttk.Label(lighting, text="Lighting template", width=19).pack(side="left")
        ttk.Combobox(lighting, textvariable=self.led_var, values=LED_MODES, state="readonly", width=12).pack(side="left")
        ttk.Label(lighting, text="Rainbow is inferred from the captured report bytes; custom color is unsupported.", wraplength=360).pack(side="left", padx=8)

        ttk.Label(
            outer,
            text="Experimental writer: writes persistent settings and has not been validated on this device. Keep another pointing device available. The captured report data suggests both profiles currently use the rainbow template.",
            wraplength=570,
            foreground="#8a3b00",
        ).pack(anchor="w", pady=(8, 12))

        controls = ttk.Frame(outer)
        controls.pack(fill="x", side="bottom")
        ttk.Button(controls, text="Refresh from device", command=self._refresh_from_device).pack(side="left", padx=(0, 8))
        ttk.Button(controls, text="Save locally", command=self.save).pack(side="left")
        ttk.Button(controls, text="Apply to mouse…", command=self.apply).pack(side="right")

    def _current_profile(self) -> M686Profile:
        return self.profile.with_gui_changes(
            dpi=[int(var.get()) for var in self.dpi_vars],
            buttons={key: variable.get() for key, variable in self.button_vars.items()},
            led_mode=self.led_var.get(),
        )

    def _load_profile_into_widgets(self, profile: M686Profile) -> None:
        for index, value in enumerate(profile.dpi):
            self.dpi_vars[index].set(str(value))
        for key in BUTTONS:
            self.button_vars[key].set(profile.buttons[key])
        self.led_var.set(profile.led_mode)
        self.battery_var.set(f"Battery: {_battery_text(profile)}")

    def _refresh_from_device(self) -> None:
        if not shutil.which("pkexec") or not HELPER.is_file():
            self.live_read_ok = False
            self.status_var.set(
                "Live read unavailable: privileged helper not installed. "
                "Showing saved/captured profile; not a live read."
            )
            return
        self.status_var.set("Reading device settings…")
        self.root.update_idletasks()
        live, error = read_live_profile()
        if live is None:
            self.live_read_ok = False
            self.status_var.set(
                f"Live read failed: {error} Showing saved/captured profile; not a live read."
            )
            return
        merged = merge_live_profile(live, self.profile)
        self.profile = merged
        self.loaded_snapshot = False
        self.live_read_ok = True
        self._load_profile_into_widgets(merged)
        self.status_var.set(
            f"Live read from device (profile 1): DPI and buttons are current; "
            f"battery is {_battery_text(merged)}. "
            "Lighting mode is not reported by this backend, so it is not read back."
        )

    def save(self) -> None:
        try:
            profile = self._current_profile()
            save_profile(USER_CONFIG, profile)
            self.profile = profile
            self.loaded_snapshot = False
            self.status_var.set("Saved locally. No device settings were sent.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Invalid profile", str(exc), parent=self.root)

    def apply(self) -> None:
        try:
            profile = self._current_profile()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Invalid profile", str(exc), parent=self.root)
            return

        changed_buttons = _changed_buttons(self.profile, profile)
        changed_dpi = self.profile.dpi != profile.dpi
        changed_led = self.profile.led_mode != profile.led_mode
        if not (changed_buttons or changed_dpi or changed_led):
            if self.live_read_ok:
                messagebox.showinfo(
                    "No changes",
                    "No supported settings differ from the loaded profile.",
                    parent=self.root,
                )
            else:
                messagebox.showinfo(
                    "No changes from saved profile",
                    "No supported settings differ from the saved/captured profile, but the device was not read at startup. "
                    "Use Refresh from device before concluding the mouse needs no changes.",
                    parent=self.root,
                )
            return

        actions = []
        if changed_dpi:
            actions.append(("DPI settings", "apply-dpi"))
        if changed_led:
            actions.append(("lighting template", "apply-lighting"))
        for button in changed_buttons:
            actions.append((f"button {button}", "apply-button", button))

        warning = ""
        if not self.live_read_ok:
            warning = (
                "The device was not read at startup, so the current values are from the saved/captured "
                "profile. The first readback will show whether they match the device. "
            )

        if not messagebox.askyesno(
            "Apply M686 changes?",
            f"{warning}This sends: {', '.join(label for label, *_ in actions)}. "
            "The upstream backend is experimental. The app will read the device back after each action "
            "and will only report success when the readback matches. Continue only if you have exported "
            "the original profile in the official Windows app and have another mouse available.",
            icon="warning",
            parent=self.root,
        ):
            return

        pkexec = shutil.which("pkexec")
        if not pkexec or not HELPER.is_file():
            messagebox.showerror(
                "Privileged helper not installed",
                "Install the root-owned helper and PolicyKit actions using the project install script, then restart this app.",
                parent=self.root,
            )
            return

        try:
            save_profile(USER_CONFIG, profile)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Could not save pending profile", str(exc), parent=self.root)
            return

        applied = []
        failures = []
        warnings = []
        verified = self.profile
        for item in actions:
            label, action = item[0], item[1]
            button = item[2] if len(item) > 2 else None
            command = build_pkexec_command(action, pkexec, HELPER, button=button)
            write_error = ""
            try:
                result = subprocess.run(command, check=False, capture_output=True, text=True, timeout=100)
            except (OSError, subprocess.TimeoutExpired) as exc:
                failures.append(f"{label}: {exc}")
                break
            if result.returncode != 0:
                write_error = (result.stderr or result.stdout or f"Exit status {result.returncode}").strip()

            # Advance the expected state first, then ask the device what it holds.
            if action == "apply-dpi":
                verified = replace(verified, dpi=profile.dpi)
            elif action == "apply-button" and button is not None:
                buttons = dict(verified.buttons)
                buttons[button] = profile.buttons[button]
                verified = replace(verified, buttons=buttons)
            elif action == "apply-lighting":
                verified = replace(verified, led_mode=profile.led_mode)

            actual, read_error = read_live_profile()
            if actual is None:
                if write_error:
                    detail = (
                        f"{label}: write command exited with status {result.returncode}, "
                        f"but live readback failed: {read_error}"
                    )
                    detail += f"; write output: {write_error}"
                else:
                    detail = f"{label}: write returned success, but live readback failed: {read_error}"
                failures.append(detail)
                break
            issues = compare_readback(verified, actual)
            if issues:
                displayed = merge_live_profile(actual, self.profile)
                self.profile = displayed
                self._load_profile_into_widgets(displayed)
                failure = f"{label}: readback mismatch: " + "; ".join(issues)
                if write_error:
                    failure += f"; write command also reported: {write_error}"
                failures.append(failure)
                break

            applied.append(label)
            if write_error:
                warnings.append(
                    f"{label}: the write command exited with status {result.returncode}, "
                    "but the device readback matches; treating it as applied."
                )
            displayed = merge_live_profile(actual, profile)
            self.profile = displayed
            self._load_profile_into_widgets(displayed)

        if failures:
            # Show whatever the device actually holds, even if the final readback failed.
            actual, final_error = read_live_profile()
            if actual is not None:
                displayed = merge_live_profile(actual, self.profile)
                self.profile = displayed
                self._load_profile_into_widgets(displayed)
            completed = ", ".join(applied) if applied else "nothing"
            detail = "\n".join(failures)
            if warnings:
                detail = "Warnings:\n- " + "\n- ".join(warnings) + "\n\n" + detail
            if actual is None:
                detail += f"\n\nFinal readback also failed: {final_error}"
            messagebox.showerror(
                "Apply not fully verified",
                f"Completed: {completed}.\n\nFailed:\n{detail}\n\n"
                "The device was not fully verified. The pending profile contains the attempted changes; "
                "the device may have only part of them. Restore the exported original profile if needed.",
                parent=self.root,
            )
            return

        note = (
            " Lighting mode is not reported by this backend, so it was not read back; verify it visually."
            if changed_led
            else " The device reader does not report lighting mode, so lighting was not part of the readback."
        )
        if warnings:
            note += " " + " ".join(warnings)
        messagebox.showinfo(
            "M686 changes finished",
            f"Sent: {', '.join(applied)}. "
            "DPI, poll rate, and button mappings were read back and match the device."
            + note,
            parent=self.root,
        )
        self.status_var.set(
            f"Applied and read back: {', '.join(applied)}; DPI/poll rate/buttons match the device." + note
        )


def main() -> None:
    root = tk.Tk()
    M686App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
