"""ARM64 host profile for the dual-OS proof tier.

A profile pins one concrete host/guest combination (ARM64 host, ordinary
KVM, two ARM64 guests, sharing off) so the acceptance checks for the
first hardware run are testable before hardware is selected.

ARM64 boot is UNVERIFIED: no guest has booted on ARM64 hardware from
this code. A profile may only claim ``boot_status: verified`` when it
carries boot evidence (board, host image hash, guest image hashes, and
a recording or log reference); validation rejects a verified claim
without that evidence.
"""
from __future__ import annotations

import json
import pathlib

from .config import ConfigError, DualOsConfig

BOOT_STATUSES = ("unverified", "verified")
ARM64_GUEST_KINDS = ("debian-arm64", "android-arm64", "freebsd-arm64")


def validate_arm64_profile(profile: dict) -> DualOsConfig:
    """Validate an ARM64 profile dict; return the derived DualOsConfig."""
    errs = []
    if profile.get("arch") != "arm64":
        errs.append("profile arch must be arm64")
    boot_status = profile.get("boot_status", "unverified")
    if boot_status not in BOOT_STATUSES:
        errs.append(f"boot_status must be one of {BOOT_STATUSES}")
    if boot_status == "verified":
        evidence = profile.get("boot_evidence") or {}
        for field in ("board", "host_image_sha256", "guest_image_sha256",
                      "recording_or_log"):
            if not evidence.get(field):
                errs.append(
                    f"boot_status verified requires boot_evidence.{field}; "
                    "ARM64 boot is UNVERIFIED without it")
    host = profile.get("host", {})
    if host.get("arch") != "arm64":
        errs.append("host arch must be arm64 (separate image/profile/proof "
                    "from the x86_64/amd64 Frozen OS profile)")
    if host.get("hypervisor") != "kvm":
        errs.append("ARM64 proof profile requires ordinary KVM; "
                    "tcg-emulation and protected-guest modes are separate profiles")
    guests = profile.get("guests", [])
    if len(guests) != 2:
        errs.append("exactly two guests are required")
    for guest in guests:
        if guest.get("arch") != "arm64":
            errs.append(f"guest {guest.get('id')}: arch must be arm64")
        if guest.get("kind") not in ARM64_GUEST_KINDS:
            errs.append(
                f"guest {guest.get('id')}: kind {guest.get('kind')!r} is not "
                f"an ARM64 guest kind {ARM64_GUEST_KINDS}")
    sharing = profile.get("sharing", {})
    if sharing.get("enabled"):
        errs.append("ARM64 proof profile ships sharing off by default")
    if errs:
        raise ConfigError("; ".join(errs))

    # Derive the general dual-OS config and run its full validation.
    derived = {
        "tier": "proof",
        "host": {
            "arch": "arm64",
            "hypervisor": "kvm",
            "ram_gb": host.get("ram_gb_minimum", 8),
            "storage_gb": host.get("storage_gb_minimum", 64),
            "focus_strip_px": host.get("focus_strip_px", 32),
            "iommu_smmu": bool(host.get("iommu_smmu_required", False)),
            "graphics_virtualization": bool(
                host.get("graphics_virtualization_required", False)),
        },
        "guests": [
            {"id": g["id"], "kind": g["kind"], "arch": "arm64",
             "workspace": g["workspace"],
             "graphics": g.get("graphics", "software"),
             "network": g.get("network", "nat")}
            for g in guests
        ],
        "layout": profile.get("layout", "split"),
        "sharing": sharing,
        "vault": profile.get("vault", {}),
    }
    return DualOsConfig.from_dict(derived)


def load_arm64_profile(path) -> tuple[dict, DualOsConfig]:
    profile = json.loads(pathlib.Path(path).read_text())
    return profile, validate_arm64_profile(profile)
