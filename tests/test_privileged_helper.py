import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from m686_privileged import build_command, validate_profile_text  # noqa: E402


class PrivilegedHelperTests(unittest.TestCase):
    def test_read_uses_only_fixed_m686_read_arguments(self):
        self.assertEqual(
            build_command("read", "/opt/redragon/mouse_m908"),
            ["/opt/redragon/mouse_m908", "-R", "-", "-M", "686"],
        )

    def test_apply_button_routes_one_named_button_to_the_narrow_cli_mode(self):
        command = build_command(
            "apply-button", "/opt/redragon/mouse_m908", "/tmp/profile with spaces.ini",
            button="button_side_1",
        )
        self.assertEqual(command, [
            "/opt/redragon/mouse_m908", "-c", "/tmp/profile with spaces.ini", "-M", "686",
            "--write-button", "button_side_1",
        ])

    def test_apply_dpi_and_lighting_use_narrow_cli_modes(self):
        self.assertEqual(
            build_command("apply-dpi", "/opt/redragon/mouse_m908", "/tmp/profile.ini"),
            ["/opt/redragon/mouse_m908", "-c", "/tmp/profile.ini", "-M", "686", "--write-dpi"],
        )
        self.assertEqual(
            build_command("apply-lighting", "/opt/redragon/mouse_m908", "/tmp/profile.ini"),
            ["/opt/redragon/mouse_m908", "-c", "/tmp/profile.ini", "-M", "686", "--write-lighting"],
        )

    def test_helper_rejects_full_profile_apply_and_bad_button(self):
        with self.assertRaises(ValueError):
            build_command("apply", "/opt/redragon/mouse_m908", "/tmp/profile.ini")
        with self.assertRaises(ValueError):
            build_command(
                "apply-button", "/opt/redragon/mouse_m908", "/tmp/profile.ini",
                button="shell",
            )

    def test_helper_sanitizes_config_to_validated_m686_fields(self):
        source = (ROOT / "profiles/user-read-profile1.ini").read_text(encoding="utf-8")
        cleaned = validate_profile_text(source, led_mode="rainbow")
        self.assertIn("[profile1]", cleaned)
        self.assertIn("dpi3=1600", cleaned)
        self.assertIn("lightmode=rainbow", cleaned)
        self.assertNotIn("Battery level", cleaned)

    def test_helper_rejects_config_without_required_profile(self):
        with self.assertRaises(ValueError):
            validate_profile_text("[profile2]\ndpi1=400\n", led_mode="rainbow")


if __name__ == "__main__":
    unittest.main()
