"""Dual-OS proof-tier scaffold: config schema, layout model, isolation policy.

Software model only. No guest has booted on hardware from this code.
"""
from .arm64_profile import load_arm64_profile, validate_arm64_profile
from .config import CONFIG_JSON_SCHEMA, ConfigError, DualOsConfig
from .layout import Rect, compute_layout, guest_can_draw_over_strip
from .policy import Artifact, Denied, Vault

__all__ = ["CONFIG_JSON_SCHEMA", "ConfigError", "DualOsConfig", "Rect",
           "compute_layout", "guest_can_draw_over_strip", "Artifact", "Denied", "Vault",
           "load_arm64_profile", "validate_arm64_profile"]
