import copy
import json
import pathlib
import unittest

from dual_os import ConfigError
from dual_os.arm64_profile import load_arm64_profile, validate_arm64_profile

PROFILES = pathlib.Path(__file__).parent.parent / "profiles" / "arm64"


def proof_profile():
    return json.loads((PROFILES / "profile.json").read_text())


class Arm64ProfileTests(unittest.TestCase):
    def test_debian_debian_profile_valid_and_boot_unverified(self):
        profile, cfg = load_arm64_profile(PROFILES / "profile.json")
        self.assertEqual(profile["boot_status"], "unverified")
        self.assertIsNone(profile["boot_evidence"])
        self.assertEqual(cfg.host.arch, "arm64")
        self.assertEqual(cfg.host.hypervisor, "kvm")
        self.assertEqual([g.kind for g in cfg.guests],
                         ["debian-arm64", "debian-arm64"])
        self.assertFalse(cfg.sharing.enabled)

    def test_debian_android_profile_valid(self):
        profile, cfg = load_arm64_profile(PROFILES / "debian-android.json")
        self.assertEqual(profile["boot_status"], "unverified")
        self.assertEqual([g.kind for g in cfg.guests],
                         ["debian-arm64", "android-arm64"])
        self.assertGreaterEqual(cfg.host.ram_gb, 16)

    def test_rejects_x86_64_host(self):
        p = proof_profile(); p["host"]["arch"] = "x86_64"
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)

    def test_rejects_amd64_guest(self):
        p = proof_profile()
        p["guests"][0].update(kind="freebsd-amd64", arch="x86_64")
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)

    def test_rejects_emulation_hypervisor(self):
        p = proof_profile(); p["host"]["hypervisor"] = "tcg-emulation"
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)

    def test_rejects_sharing_enabled_by_default(self):
        p = proof_profile(); p["sharing"]["enabled"] = True
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)

    def test_rejects_verified_boot_without_evidence(self):
        p = proof_profile(); p["boot_status"] = "verified"
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)
        p["boot_evidence"] = {"board": "example-board"}
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)

    def test_verified_boot_with_full_evidence_validates(self):
        p = proof_profile()
        p["boot_status"] = "verified"
        p["boot_evidence"] = {
            "board": "example-board",
            "host_image_sha256": "0" * 64,
            "guest_image_sha256": ["1" * 64, "2" * 64],
            "recording_or_log": "evidence/boot-recording.mp4",
        }
        validate_arm64_profile(p)  # passes the evidence gate

    def test_rejects_single_guest_and_ambient_vault(self):
        p = proof_profile(); p["guests"] = p["guests"][:1]
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)
        p = proof_profile(); p["vault"]["ambient_guest_access"] = True
        with self.assertRaises(ConfigError):
            validate_arm64_profile(p)

    def test_profile_does_not_mutate_input(self):
        p = proof_profile(); snapshot = copy.deepcopy(p)
        validate_arm64_profile(p)
        self.assertEqual(p, snapshot)


if __name__ == "__main__":
    unittest.main()
