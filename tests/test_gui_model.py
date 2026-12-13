import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from m686_gui_model import M686Profile  # noqa: E402


class M686ProfileTests(unittest.TestCase):
    def test_parses_profile1_snapshot_values(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        profile = M686Profile.from_ini(source, led_mode="rainbow")
        self.assertEqual(profile.report_rate, 1000)
        self.assertEqual(profile.dpi, [400, 800, 1600, 2000, 2400])
        self.assertEqual(profile.active_dpi_stage, 3)
        self.assertEqual(profile.battery_percent, 30)
        self.assertEqual(profile.buttons["button_side_3"], "profile_switch")
        self.assertEqual(profile.led_mode, "rainbow")

    def test_serialization_includes_known_led_mode_and_all_buttons(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        profile = M686Profile.from_ini(source, led_mode="rainbow")
        ini = profile.to_ini()
        self.assertIn("[profile1]", ini)
        self.assertIn("report_rate=1000", ini)
        self.assertIn("dpi5=2400", ini)
        self.assertIn("button_side_1=backward", ini)
        self.assertIn("lightmode=rainbow", ini)
        self.assertNotIn("[profile2]", ini)

    def test_single_button_edit_changes_only_requested_mapping(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        profile = M686Profile.from_ini(source, led_mode="rainbow")
        changed = profile.with_single_button_change("button_side_1", "forward")
        self.assertEqual(changed.buttons["button_side_1"], "forward")
        self.assertEqual(changed.buttons["button_side_2"], profile.buttons["button_side_2"])
        self.assertEqual(changed.dpi, profile.dpi)
        self.assertEqual(changed.report_rate, profile.report_rate)
        self.assertEqual(changed.led_mode, profile.led_mode)

    def test_gui_changes_preserve_read_only_polling_rate(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        profile = M686Profile.from_ini(source, led_mode="rainbow")
        changed = profile.with_gui_changes(
            dpi=[500, 1000, 2000, 4000, 8000],
            buttons=profile.buttons,
            led_mode="off",
        )
        self.assertEqual(changed.report_rate, 1000)
        self.assertEqual(changed.dpi[0], 500)
        self.assertEqual(changed.led_mode, "off")

    def test_rejects_invalid_dpi_and_requires_a_left_click(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        profile = M686Profile.from_ini(source, led_mode="rainbow")
        profile.dpi[0] = 401
        with self.assertRaises(ValueError):
            profile.validate()
        profile.dpi[0] = 400
        profile.buttons["button_left"] = "none"
        profile.buttons["button_side_1"] = "backward"
        with self.assertRaises(ValueError):
            profile.validate()

    def test_rejects_unsupported_rate_or_led_mode(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        profile = M686Profile.from_ini(source, led_mode="rainbow")
        profile.report_rate = 333
        with self.assertRaises(ValueError):
            profile.validate()
        profile.report_rate = 1000
        profile.led_mode = "breathing"
        with self.assertRaises(ValueError):
            profile.validate()


if __name__ == "__main__":
    unittest.main()
