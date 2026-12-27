import copy
import json
import pathlib
import unittest

from dual_os import (CONFIG_JSON_SCHEMA, ConfigError, DualOsConfig, Denied,
                     Rect, Vault, compute_layout, guest_can_draw_over_strip)

EXAMPLES = pathlib.Path(__file__).parent.parent / "examples"


def proof_config():
    return json.loads((EXAMPLES / "proof-tier-debian-debian.json").read_text())


class ConfigTests(unittest.TestCase):
    def test_proof_tier_example_valid(self):
        cfg = DualOsConfig.from_dict(proof_config())
        self.assertEqual([g.kind for g in cfg.guests], ["debian-arm64", "debian-arm64"])
        self.assertFalse(cfg.sharing.enabled)  # off by default

    def test_product_example_valid(self):
        d = json.loads((EXAMPLES / "product-debian-android.json").read_text())
        cfg = DualOsConfig.from_dict(d)
        self.assertEqual(cfg.guests[1].kind, "android-arm64")

    def test_schema_declares_two_guests_and_no_ambient_access(self):
        self.assertEqual(CONFIG_JSON_SCHEMA["properties"]["guests"]["maxItems"], 2)
        self.assertIs(CONFIG_JSON_SCHEMA["properties"]["vault"]["properties"]
                      ["ambient_guest_access"]["const"], False)

    def test_rejects_one_or_three_guests(self):
        d = proof_config(); d["guests"] = d["guests"][:1]
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)
        d = proof_config(); d["guests"].append(dict(d["guests"][0], id="c", workspace="/c"))
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)

    def test_rejects_shared_workspace_and_duplicate_ids(self):
        d = proof_config(); d["guests"][1]["workspace"] = d["guests"][0]["workspace"]
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)
        d = proof_config(); d["guests"][1]["id"] = d["guests"][0]["id"]
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)

    def test_rejects_kvm_arch_mismatch(self):
        d = proof_config(); d["guests"][0].update(kind="freebsd-amd64", arch="x86_64")
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)

    def test_rejects_ambient_vault_access_and_unsigned_vault(self):
        d = proof_config(); d["vault"]["ambient_guest_access"] = True
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)
        d = proof_config(); d["vault"]["signed"] = False
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)

    def test_rejects_clipboard_without_sharing(self):
        d = proof_config(); d["sharing"] = {"enabled": False, "clipboard": True}
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)

    def test_rejects_missing_focus_strip_and_low_ram(self):
        d = proof_config(); d["host"]["focus_strip_px"] = 0
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)
        d = proof_config(); d["host"]["ram_gb"] = 4
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)

    def test_saleable_tier_requires_iommu_graphics_and_baseline(self):
        d = proof_config(); d["tier"] = "saleable-kit"
        with self.assertRaises(ConfigError): DualOsConfig.from_dict(d)
        d["host"].update(iommu_smmu=True, graphics_virtualization=True,
                         ram_gb=16, storage_gb=256)
        DualOsConfig.from_dict(d)  # passes


class LayoutTests(unittest.TestCase):
    def layout(self, mode, **kw):
        return compute_layout(1920, 1080, 32, mode, ["a", "b"], focused="a", **kw)

    def test_strip_reserved_in_every_layout(self):
        for mode in ("split", "stacked", "floating", "fullscreen"):
            r = self.layout(mode)
            self.assertEqual(r.strip, Rect(0, 0, 1920, 32), mode)
            for rect in r.guests.values():
                self.assertFalse(rect.intersects(r.strip), mode)
                self.assertGreaterEqual(rect.y, 32, mode)

    def test_split_and_stacked_cover_guest_area(self):
        r = self.layout("split")
        self.assertEqual(r.guests["a"].w + r.guests["b"].w, 1920)
        r = self.layout("stacked")
        self.assertEqual(r.guests["a"].h + r.guests["b"].h, 1080 - 32)

    def test_fullscreen_keeps_strip_and_hides_other(self):
        r = self.layout("fullscreen")
        self.assertEqual(r.guests["a"], Rect(0, 32, 1920, 1048))
        self.assertEqual(r.guests["b"].w, 0)

    def test_floating_guest_clipped_below_strip(self):
        r = self.layout("floating", floating={"a": Rect(0, 0, 1920, 1080),
                                               "b": Rect(-50, -50, 400, 400)})
        self.assertEqual(r.guests["a"].y, 32)
        self.assertFalse(r.guests["b"].intersects(r.strip))

    def test_fake_border_cannot_cover_strip(self):
        for mode in ("split", "stacked", "floating", "fullscreen"):
            r = self.layout(mode)
            fake_strip = Rect(0, 0, 1920, 32)  # guest paints a fake host strip
            self.assertFalse(guest_can_draw_over_strip(r, "a", fake_strip), mode)
            self.assertFalse(guest_can_draw_over_strip(r, "b", fake_strip), mode)

    def test_focus_and_leases_reported(self):
        r = self.layout("split", leases={"camera": "b", "microphone": None})
        self.assertEqual(r.focused, "a")
        self.assertEqual(r.leases["camera"], "b")


class IsolationTests(unittest.TestCase):
    """Sharing-off negative proof (architecture proof 3), at model level."""

    def setUp(self):
        self.v = Vault(guests=["a", "b"])  # sharing off by default
        self.art = self.v.write("a", "project.txt", b"alpha")
        self.v.write("b", "project.txt", b"beta")

    def test_own_workspace_readable(self):
        self.assertEqual(self.v.read_own("a", "project.txt"), b"alpha")
        self.assertEqual(self.v.list_own("b"), ["project.txt"])

    def test_cannot_read_other_workspace(self):
        with self.assertRaises(Denied):
            self.v.read_other_workspace("b", "a", "project.txt")

    def test_cannot_enumerate_vault(self):
        with self.assertRaises(Denied):
            self.v.enumerate_vault("b")

    def test_cannot_read_unpromoted_artifact(self):
        with self.assertRaises(Denied):
            self.v.read_unpromoted("b", self.art.hash)
        with self.assertRaises(Denied):  # not promoted: import also denied
            self.v.import_copy("b", self.art.hash)

    def test_promoted_copy_still_blocked_while_sharing_off(self):
        self.v.promote("a", "project.txt")
        with self.assertRaises(Denied):
            self.v.import_copy("b", self.art.hash)

    def test_promoted_copy_flows_when_sharing_enabled(self):
        self.v.sharing_enabled = True
        self.v.promote("a", "project.txt")
        copy_art = self.v.import_copy("b", self.art.hash)
        self.assertEqual(self.v.read_own("b", "project.txt"), b"alpha")
        self.assertEqual(copy_art.parent_hash, self.art.hash)  # provenance intact
        self.assertFalse(copy_art.promoted)  # returned material starts untrusted

    def test_clipboard_isolated(self):
        self.v.set_clipboard("a", b"secret")
        self.assertEqual(self.v.read_clipboard("a", "a"), b"secret")
        with self.assertRaises(Denied):
            self.v.read_clipboard("b", "a")
        self.v.sharing_enabled = True
        with self.assertRaises(Denied):  # still no direct read; explicit copy only
            self.v.read_clipboard("b", "a")

    def test_device_lease_exclusive(self):
        self.v.acquire_lease("a", "camera")
        self.v.use_device("a", "camera")
        with self.assertRaises(Denied):
            self.v.acquire_lease("b", "camera")
        with self.assertRaises(Denied):
            self.v.use_device("b", "camera")
        self.v.release_lease("a", "camera")
        self.v.acquire_lease("b", "camera")

    def test_conflict_forks_preserved_not_overwritten(self):
        versions = self.v.sync_versions("project.txt")
        self.assertEqual({v.data for v in versions}, {b"alpha", b"beta"})

    def test_training_gate_separate_from_promotion(self):
        self.v.promote("a", "project.txt")
        self.assertEqual(self.v.training_manifest("a"), [])  # promoted != training
        self.v.mark_training_eligible(self.art.hash)
        self.assertEqual(self.v.training_manifest("a"), [self.art.hash])
        with self.assertRaises(Denied):
            self.v.mark_training_eligible("0" * 64)

    def test_unknown_guest_denied_everywhere(self):
        for call in (lambda: self.v.read_own("mallory", "project.txt"),
                     lambda: self.v.write("mallory", "x", b"y"),
                     lambda: self.v.enumerate_vault("mallory")):
            with self.assertRaises(Denied):
                call()


if __name__ == "__main__":
    unittest.main()
