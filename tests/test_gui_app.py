import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import m686_gui  # noqa: E402
from m686_gui import build_pkexec_command, save_profile, M686App  # noqa: E402
from m686_gui_model import M686Profile  # noqa: E402


def _profile(source: str) -> M686Profile:
    return M686Profile.from_ini(source, led_mode="rainbow")


def _read_sequence(*results):
    results = list(results)
    index = 0

    def fake():
        nonlocal index
        if index < len(results):
            result = results[index]
            index += 1
            return result
        return results[-1]

    return mock.Mock(side_effect=fake)


class GuiAppTests(unittest.TestCase):
    def test_pkexec_commands_are_fixed_and_narrow(self):
        self.assertEqual(
            build_pkexec_command("apply", "/usr/bin/pkexec", "/helper"),
            ["/usr/bin/pkexec", "/helper", "apply"],
        )
        self.assertEqual(
            build_pkexec_command("read", "/usr/bin/pkexec", "/helper"),
            ["/usr/bin/pkexec", "/helper", "read"],
        )
        self.assertEqual(
            build_pkexec_command(
                "apply-button", "/usr/bin/pkexec", "/helper", button="button_left"
            ),
            ["/usr/bin/pkexec", "/helper", "apply-button", "button_left"],
        )
        self.assertEqual(
            build_pkexec_command("apply-dpi", "/usr/bin/pkexec", "/helper"),
            ["/usr/bin/pkexec", "/helper", "apply-dpi"],
        )
        self.assertEqual(
            build_pkexec_command("apply-lighting", "/usr/bin/pkexec", "/helper"),
            ["/usr/bin/pkexec", "/helper", "apply-lighting"],
        )
        with self.assertRaises(ValueError):
            build_pkexec_command(
                "apply-button", "/usr/bin/pkexec", "/helper", button="shell"
            )
        with self.assertRaises(ValueError):
            build_pkexec_command(
                "apply-dpi", "/usr/bin/pkexec", "/helper", button="button_left"
            )
        with self.assertRaises(ValueError):
            build_pkexec_command("shell", "/usr/bin/pkexec", "/helper")

    def test_read_live_profile_parses_device_output(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        live_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        with mock.patch.object(
            m686_gui.subprocess,
            "run",
            mock.Mock(
                return_value=subprocess.CompletedProcess([], 0, live_source, "")
            ),
        ):
            profile, error = m686_gui.read_live_profile()
        self.assertEqual(error, "")
        self.assertIsNotNone(profile)
        self.assertEqual(profile.dpi[0], 4000)
        self.assertEqual(profile.dpi[1:], [800, 1600, 2000, 2400])

    def test_read_live_profile_executes_helper_read_action(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        live_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            live_path = tmp_path / "live.ini"
            live_path.write_text(live_source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text(f"#!/bin/sh\ncat {live_path}\n", encoding="utf-8")
            helper.chmod(0o700)
            with mock.patch.multiple(
                m686_gui,
                HELPER=helper,
                build_pkexec_command=mock.Mock(
                    return_value=[str(helper), "read"]
                ),
                shutil=mock.Mock(
                    which=mock.Mock(return_value="/usr/bin/pkexec")
                ),
            ):
                profile, error = m686_gui.read_live_profile()
                m686_gui.build_pkexec_command.assert_called_once_with(
                    "read", "/usr/bin/pkexec", helper
                )
        self.assertEqual(error, "")
        self.assertIsNotNone(profile)
        self.assertEqual(profile.dpi[0], 4000)

    def test_launch_read_uses_helper_read_action(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        live_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        info = []
        errors = []
        root = tk.Tk()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                user_config = tmp_path / "pending.ini"
                user_config.write_text(source, encoding="utf-8")
                helper = tmp_path / "helper"
                helper.write_text(f"#!/bin/sh\ncat {tmp_path / 'live.ini'}\n", encoding="utf-8")
                helper.chmod(0o700)
                (tmp_path / "live.ini").write_text(live_source, encoding="utf-8")
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    build_pkexec_command=mock.Mock(
                        return_value=[str(helper), "read"]
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.profile.dpi[0], 4000)
                    self.assertEqual(app.dpi_vars[0].get(), "4000")
                    self.assertIn("Live read from device", app.status_var.get())
                    self.assertEqual(errors, [])
                    m686_gui.build_pkexec_command.assert_called_once_with(
                        "read", "/usr/bin/pkexec", helper
                    )
        finally:
            root.destroy()

    def test_launch_read_shows_live_battery(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        live_source = source.replace("dpi1=400\n", "dpi1=4000\n").replace(
            "Battery level: 30 %", "Battery level: 85 %"
        )
        live = _profile(live_source)
        root = tk.Tk()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                user_config = tmp_path / "pending.ini"
                user_config.write_text(source, encoding="utf-8")
                helper = tmp_path / "helper"
                helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                helper.chmod(0o700)
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(live, "")),
                    shutil=mock.Mock(which=mock.Mock(return_value="/usr/bin/pkexec")),
                ):
                    app = M686App(root)
                    self.assertEqual(app.profile.battery_percent, 85)
                    self.assertEqual(app.battery_var.get(), "Battery: 85%")
                    self.assertIn("battery is 85%", app.status_var.get())
        finally:
            root.destroy()

    def test_compare_readback_detects_dpi_and_button_mismatches(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        old = _profile(source)
        changed_source = source.replace("dpi1=400\n", "dpi1=4000\n").replace(
            "button_side_1=backward\n", "button_side_1=forward\n"
        )
        new = _profile(changed_source)
        issues = m686_gui.compare_readback(old, new)
        self.assertTrue(any("DPI expected" in issue for issue in issues))
        self.assertTrue(
            any("button_side_1 expected backward" in issue for issue in issues)
        )

    def test_launch_read_replaces_snapshot_with_live_values(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        live_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        live = _profile(live_source)
        info = []
        errors = []
        root = tk.Tk()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                user_config = tmp_path / "pending.ini"
                user_config.write_text(source, encoding="utf-8")
                helper = tmp_path / "helper"
                helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                helper.chmod(0o700)
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(live, "")),
                    subprocess=mock.Mock(run=mock.Mock(side_effect=AssertionError("must not run"))),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.profile.dpi[0], 4000)
                    self.assertEqual(app.dpi_vars[0].get(), "4000")
                    self.assertIn("Live read from device", app.status_var.get())
                    self.assertEqual(errors, [])
        finally:
            root.destroy()

    def test_launch_read_failure_falls_back_and_says_not_live(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(None, "auth cancelled")),
                    subprocess=mock.Mock(run=mock.Mock(side_effect=AssertionError("must not run"))),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.profile.dpi[0], 400)
                    self.assertEqual(app.dpi_vars[0].get(), "400")
                    self.assertIn("Live read failed", app.status_var.get())
                    self.assertIn("not a live read", app.status_var.get())
                    self.assertEqual(app.battery_var.get(), "Battery: 30%")
                    self.assertEqual(errors, [])
            finally:
                root.destroy()

    def test_read_live_profile_reports_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
            helper.chmod(0o700)
            with mock.patch.multiple(
                m686_gui,
                HELPER=helper,
                build_pkexec_command=mock.Mock(return_value=[str(helper), "read"]),
                shutil=mock.Mock(
                    which=mock.Mock(return_value="/usr/bin/pkexec")
                ),
            ):
                profile, error = m686_gui.read_live_profile()
        self.assertIsNone(profile)
        self.assertIn("live read failed", error)

    def test_read_live_profile_reports_invalid_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nprintf 'not an ini\\n'\n", encoding="utf-8")
            helper.chmod(0o700)
            with mock.patch.multiple(
                m686_gui,
                HELPER=helper,
                build_pkexec_command=mock.Mock(return_value=[str(helper), "read"]),
                shutil=mock.Mock(
                    which=mock.Mock(return_value="/usr/bin/pkexec")
                ),
            ):
                profile, error = m686_gui.read_live_profile()
        self.assertIsNone(profile)
        self.assertIn("invalid profile", error)

    def test_apply_dpi_with_fake_helper_reads_back(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old_source = source
        info = []
        errors = []
        root = tk.Tk()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                live_path = tmp_path / "live.ini"
                live_path.write_text(old_source, encoding="utf-8")
                pending = tmp_path / "pending.ini"
                pending.write_text(old_source, encoding="utf-8")
                helper = tmp_path / "helper"
                helper.write_text(
                    "#!/bin/sh\n"
                    f'LIVE={live_path}\n'
                    'if [ "$1" = "read" ]; then cat "$LIVE"; exit 0; fi\n'
                    'if [ "$1" = "apply-dpi" ]; then\n'
                    "  sed -i 's/^dpi1=.*/dpi1=4000/' \"$LIVE\"\n"
                    "  exit 0\n"
                    "fi\n"
                    "exit 0\n",
                    encoding="utf-8",
                )
                helper.chmod(0o700)
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=pending,
                    HELPER=helper,
                    build_pkexec_command=mock.Mock(
                        side_effect=lambda action, pkexec, helper_path, button=None: [
                            str(helper_path),
                            action,
                        ] + ([button] if button else [])
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.dpi_vars[0].get(), "400")
                    app.dpi_vars[0].set("4000")
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "M686 changes finished")
                    self.assertIn("read back and match", info[0][1])
                    self.assertEqual(app.profile.dpi[0], 4000)
                    self.assertEqual(app.dpi_vars[0].get(), "4000")
                    self.assertIn("dpi1=4000", pending.read_text(encoding="utf-8"))
        finally:
            root.destroy()

    def test_no_changes_when_not_live_warns_to_refresh(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(None, "auth cancelled")),
                    subprocess=mock.Mock(run=mock.Mock(side_effect=AssertionError("must not run"))),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "No changes from saved profile")
                    self.assertIn("Refresh from device", info[0][1])
            finally:
                root.destroy()

    def test_apply_dpi_nonzero_command_with_matching_readback_succeeds(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        info = []
        errors = []
        root = tk.Tk()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                live_path = tmp_path / "live.ini"
                live_path.write_text(old_source, encoding="utf-8")
                pending = tmp_path / "pending.ini"
                pending.write_text(old_source, encoding="utf-8")
                helper = tmp_path / "helper"
                helper.write_text(
                    "#!/bin/sh\n"
                    f'LIVE={live_path}\n'
                    'if [ "$1" = "read" ]; then cat "$LIVE"; exit 0; fi\n'
                    'if [ "$1" = "apply-dpi" ]; then\n'
                    "  sed -i 's/^dpi1=.*/dpi1=400/' \"$LIVE\"\n"
                    "  exit 1\n"
                    "fi\n"
                    "exit 0\n",
                    encoding="utf-8",
                )
                helper.chmod(0o700)
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=pending,
                    HELPER=helper,
                    build_pkexec_command=mock.Mock(
                        side_effect=lambda action, pkexec, helper_path, button=None: [
                            str(helper_path),
                            action,
                        ] + ([button] if button else [])
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.dpi_vars[0].get(), "4000")
                    app.dpi_vars[0].set("400")
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "M686 changes finished")
                    self.assertIn("read back and match", info[0][1])
                    self.assertIn("status 1", info[0][1])
                    self.assertEqual(app.profile.dpi[0], 400)
                    self.assertEqual(app.dpi_vars[0].get(), "400")
                    self.assertIn("dpi1=400", pending.read_text(encoding="utf-8"))
        finally:
            root.destroy()

    def test_apply_nonzero_command_with_mismatched_readback_fails(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        info = []
        errors = []
        root = tk.Tk()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                live_path = tmp_path / "live.ini"
                live_path.write_text(old_source, encoding="utf-8")
                pending = tmp_path / "pending.ini"
                pending.write_text(old_source, encoding="utf-8")
                helper = tmp_path / "helper"
                helper.write_text(
                    "#!/bin/sh\n"
                    f'LIVE={live_path}\n'
                    f'LOG={tmp_path / "commands.log"}\n'
                    'echo "$1" >> "$LOG"\n'
                    'if [ "$1" = "read" ]; then cat "$LIVE"; exit 0; fi\n'
                    'if [ "$1" = "apply-dpi" ]; then\n'
                    "  exit 1\n"
                    "fi\n"
                    "exit 0\n",
                    encoding="utf-8",
                )
                helper.chmod(0o700)
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=pending,
                    HELPER=helper,
                    build_pkexec_command=mock.Mock(
                        side_effect=lambda action, pkexec, helper_path, button=None: [
                            str(helper_path),
                            action,
                        ] + ([button] if button else [])
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.dpi_vars[0].get(), "4000")
                    app.dpi_vars[0].set("400")
                    app.button_vars["button_side_1"].set("forward")
                    app.apply()
                    self.assertEqual(info, [])
                    self.assertTrue(
                        any("readback mismatch" in str(item) for item in errors)
                    )
                    self.assertTrue(
                        any("Exit status 1" in str(item) for item in errors)
                    )
                    self.assertEqual(app.profile.dpi[0], 4000)
                    self.assertEqual(app.profile.buttons["button_side_1"], "backward")
                    commands = (
                        tmp_path / "commands.log"
                    ).read_text(encoding="utf-8").splitlines()
                    self.assertIn("apply-dpi", commands)
                    self.assertNotIn("apply-button", commands)
        finally:
            root.destroy()

    def test_apply_sends_one_narrow_command_and_then_becomes_noop(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        changed_source = source.replace("button_side_1=backward\n", "button_side_1=forward\n")
        new = _profile(changed_source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=_read_sequence((old, ""), (new, "")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.profile.dpi, [400, 800, 1600, 2000, 2400])
                    self.assertEqual(app.led_var.get(), "rainbow")
                    app.button_vars["button_side_1"].set("forward")
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "M686 changes finished")
                    self.assertIn("read back and match", info[0][1])
                    self.assertEqual(
                        m686_gui.subprocess.run.call_args.args[0],
                        ["/usr/bin/pkexec", str(helper), "apply-button", "button_side_1"],
                    )
                    self.assertEqual(app.profile.buttons["button_side_1"], "forward")
                    self.assertEqual(app.button_vars["button_side_1"].get(), "forward")
                    app.apply()
                    self.assertEqual(m686_gui.subprocess.run.call_count, 1)
                    self.assertTrue(
                        any("No changes" in str(item) for item in info)
                    )
            finally:
                root.destroy()

    def test_apply_multiple_buttons_reads_back_after_each(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        intermediate_source = source.replace(
            "button_side_1=backward\n", "button_side_1=forward\n"
        )
        intermediate = _profile(intermediate_source)
        final_source = intermediate_source.replace(
            "button_side_2=forward\n", "button_side_2=backward\n"
        )
        final = _profile(final_source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=_read_sequence(
                        (old, ""), (intermediate, ""), (final, "")
                    ),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.button_vars["button_side_1"].set("forward")
                    app.button_vars["button_side_2"].set("backward")
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "M686 changes finished")
                    self.assertIn("read back and match", info[0][1])
                    self.assertEqual(app.profile.buttons["button_side_1"], "forward")
                    self.assertEqual(app.profile.buttons["button_side_2"], "backward")
                    self.assertEqual(
                        [call.args[0] for call in m686_gui.subprocess.run.call_args_list],
                        [
                            ["/usr/bin/pkexec", str(helper), "apply-button", "button_side_1"],
                            ["/usr/bin/pkexec", str(helper), "apply-button", "button_side_2"],
                        ],
                    )
                    pending = user_config.read_text(encoding="utf-8")
                    self.assertIn("button_side_1=forward", pending)
                    self.assertIn("button_side_2=backward", pending)
            finally:
                root.destroy()

    def test_apply_dpi_only_sends_dpi_and_reads_back(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        changed_source = source.replace("dpi1=400\n", "dpi1=4000\n")
        new = _profile(changed_source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=_read_sequence((old, ""), (new, "")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    self.assertEqual(app.dpi_vars[0].get(), "400")
                    app.dpi_vars[0].set("4000")
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "M686 changes finished")
                    self.assertIn("read back and match", info[0][1])
                    self.assertEqual(
                        m686_gui.subprocess.run.call_args.args[0],
                        ["/usr/bin/pkexec", str(helper), "apply-dpi"],
                    )
                    self.assertEqual(app.profile.dpi[0], 4000)
                    self.assertEqual(app.dpi_vars[0].get(), "4000")
                    self.assertIn("dpi1=4000", user_config.read_text(encoding="utf-8"))
                    app.apply()
                    self.assertEqual(m686_gui.subprocess.run.call_count, 1)
                    self.assertTrue(
                        any("No changes" in str(item) for item in info)
                    )
            finally:
                root.destroy()

    def test_apply_detects_readback_mismatch_and_shows_actual(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    # The write succeeds but the device still reports the old DPI.
                    read_live_profile=_read_sequence((old, ""), (old, "")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.dpi_vars[0].set("4000")
                    app.apply()
                    self.assertEqual(info, [])
                    self.assertTrue(
                        any("readback mismatch" in str(item) for item in errors)
                    )
                    self.assertEqual(app.profile.dpi[0], 400)
                    self.assertEqual(app.dpi_vars[0].get(), "400")
            finally:
                root.destroy()

    def test_apply_stops_after_readback_mismatch_before_next_action(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    # The DPI write is accepted but the device still reports the old DPI.
                    read_live_profile=_read_sequence((old, ""), (old, "")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.dpi_vars[0].set("4000")
                    app.button_vars["button_side_1"].set("forward")
                    app.apply()
                    self.assertEqual(info, [])
                    self.assertTrue(
                        any("readback mismatch" in str(item) for item in errors)
                    )
                    self.assertEqual(
                        [call.args[0] for call in m686_gui.subprocess.run.call_args_list],
                        [["/usr/bin/pkexec", str(helper), "apply-dpi"]],
                    )
                    self.assertEqual(app.profile.dpi[0], 400)
                    self.assertEqual(app.profile.buttons["button_side_1"], "backward")
            finally:
                root.destroy()

    def test_apply_fails_when_readback_is_unavailable(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(None, "auth cancelled")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.dpi_vars[0].set("4000")
                    app.apply()
                    self.assertEqual(info, [])
                    self.assertTrue(
                        any("live readback failed" in str(item) for item in errors)
                    )
                    self.assertTrue(
                        any("Final readback also failed" in str(item) for item in errors)
                    )
            finally:
                root.destroy()

    def test_apply_lighting_does_not_claim_led_verified(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    # The device reader has no lightmode field: DPI/buttons stay old.
                    read_live_profile=_read_sequence((old, ""), (old, "")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.led_var.set("off")
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "M686 changes finished")
                    self.assertIn("not read back", info[0][1])
                    self.assertEqual(app.profile.led_mode, "off")
            finally:
                root.destroy()

    def test_apply_with_no_changes_does_not_write_pending_or_device(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        old = _profile(source)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "helper"
            helper.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            helper.chmod(0o700)
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(old, "")),
                    subprocess=mock.Mock(
                        run=mock.Mock(
                            return_value=subprocess.CompletedProcess([], 0, "", "")
                        )
                    ),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    app.apply()
                    self.assertEqual(errors, [])
                    self.assertEqual(len(info), 1)
                    self.assertEqual(info[0][0], "No changes")
                    self.assertEqual(m686_gui.subprocess.run.call_count, 0)
                    self.assertIn("dpi1=400", user_config.read_text(encoding="utf-8"))
            finally:
                root.destroy()

    def test_apply_stops_when_the_privileged_helper_is_missing(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(
            encoding="utf-8"
        ) + "lightmode=rainbow\n"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_config = tmp_path / "pending.ini"
            user_config.write_text(source, encoding="utf-8")
            helper = tmp_path / "does-not-exist"
            info = []
            errors = []
            root = tk.Tk()
            try:
                with mock.patch.multiple(
                    m686_gui,
                    USER_CONFIG=user_config,
                    HELPER=helper,
                    read_live_profile=mock.Mock(return_value=(None, "helper missing")),
                    subprocess=mock.Mock(run=mock.Mock(side_effect=AssertionError("must not run"))),
                    messagebox=mock.Mock(
                        askyesno=mock.Mock(return_value=True),
                        showinfo=mock.Mock(side_effect=lambda *a, **k: info.append(a)),
                        showerror=mock.Mock(side_effect=lambda *a, **k: errors.append(a)),
                    ),
                    shutil=mock.Mock(
                        which=mock.Mock(return_value="/usr/bin/pkexec")
                    ),
                ):
                    app = M686App(root)
                    self.assertIn("Live read unavailable", app.status_var.get())
                    self.assertIn("not a live read", app.status_var.get())
                    app.button_vars["button_side_1"].set("forward")
                    app.apply()
                    self.assertEqual(errors, [("Privileged helper not installed", mock.ANY)])
                    self.assertEqual(info, [])
            finally:
                root.destroy()


if __name__ == "__main__":
    unittest.main()