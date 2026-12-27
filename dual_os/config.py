"""Dual-OS proof-tier configuration schema and validation.

Model of the Dec 23, 2026 architecture: Frozen In Flames OS host with a
hypervisor control plane and system-owned compositor; two visible guests;
signed content-addressed vault; sharing off by default.

This module validates configuration only. It boots nothing.
"""
from __future__ import annotations

from dataclasses import dataclass, field

GUEST_KINDS = ("debian-arm64", "android-arm64", "chromiumos", "freebsd-arm64", "freebsd-amd64", "other")
LAYOUTS = ("split", "stacked", "floating", "fullscreen")
GRAPHICS_MODES = ("software", "accelerated")
HYPERVISORS = ("kvm", "kvm-protected-experimental", "tcg-emulation")
TIERS = ("proof", "saleable-kit")

# JSON Schema (draft 2020-12 subset) for the same contract, for external tooling.
CONFIG_JSON_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "DualOsConfig",
    "type": "object",
    "required": ["tier", "host", "guests", "layout", "sharing", "vault"],
    "properties": {
        "tier": {"enum": list(TIERS)},
        "host": {
            "type": "object",
            "required": ["arch", "hypervisor", "ram_gb", "focus_strip_px"],
            "properties": {
                "arch": {"enum": ["arm64", "x86_64"]},
                "hypervisor": {"enum": list(HYPERVISORS)},
                "ram_gb": {"type": "number", "minimum": 8},
                "storage_gb": {"type": "number", "minimum": 32},
                "focus_strip_px": {"type": "integer", "minimum": 16},
                "iommu_smmu": {"type": "boolean"},
                "graphics_virtualization": {"type": "boolean"},
            },
        },
        "guests": {
            "type": "array", "minItems": 2, "maxItems": 2,
            "items": {
                "type": "object",
                "required": ["id", "kind", "arch", "workspace"],
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "kind": {"enum": list(GUEST_KINDS)},
                    "arch": {"enum": ["arm64", "x86_64"]},
                    "workspace": {"type": "string", "minLength": 1},
                    "graphics": {"enum": list(GRAPHICS_MODES)},
                    "network": {"enum": ["off", "nat", "bridged"]},
                },
            },
        },
        "layout": {"enum": list(LAYOUTS)},
        "sharing": {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "default": False},
                "clipboard": {"type": "boolean", "default": False},
                "drag_and_drop": {"type": "boolean", "default": False},
            },
        },
        "vault": {
            "type": "object",
            "required": ["signed", "content_addressed"],
            "properties": {
                "signed": {"type": "boolean"},
                "content_addressed": {"type": "boolean"},
                "cloud_sync": {"type": "boolean"},
                "ambient_guest_access": {"type": "boolean", "const": False},
            },
        },
    },
}


class ConfigError(ValueError):
    pass


@dataclass
class Guest:
    id: str
    kind: str
    arch: str
    workspace: str
    graphics: str = "software"
    network: str = "nat"


@dataclass
class Host:
    arch: str
    hypervisor: str
    ram_gb: float
    focus_strip_px: int
    storage_gb: float = 64
    iommu_smmu: bool = False
    graphics_virtualization: bool = False


@dataclass
class Sharing:
    enabled: bool = False          # off by default, per architecture claim 6
    clipboard: bool = False
    drag_and_drop: bool = False


@dataclass
class VaultConfig:
    signed: bool = True
    content_addressed: bool = True
    cloud_sync: bool = True
    ambient_guest_access: bool = False  # guests never get ambient vault access


@dataclass
class DualOsConfig:
    tier: str
    host: Host
    guests: list
    layout: str = "split"
    sharing: Sharing = field(default_factory=Sharing)
    vault: VaultConfig = field(default_factory=VaultConfig)

    @classmethod
    def from_dict(cls, d: dict) -> "DualOsConfig":
        try:
            cfg = cls(
                tier=d["tier"],
                host=Host(**d["host"]),
                guests=[Guest(**g) for g in d["guests"]],
                layout=d.get("layout", "split"),
                sharing=Sharing(**d.get("sharing", {})),
                vault=VaultConfig(**d.get("vault", {})),
            )
        except (KeyError, TypeError) as e:
            raise ConfigError(f"malformed config: {e}") from e
        cfg.validate()
        return cfg

    def validate(self) -> None:
        errs = []
        if self.tier not in TIERS:
            errs.append(f"tier must be one of {TIERS}")
        if self.layout not in LAYOUTS:
            errs.append(f"layout must be one of {LAYOUTS}")
        if len(self.guests) != 2:
            errs.append("exactly two guests are required")
        ids = [g.id for g in self.guests]
        if len(set(ids)) != len(ids):
            errs.append("guest ids must be unique")
        ws = [g.workspace for g in self.guests]
        if len(set(ws)) != len(ws):
            errs.append("guests must not share a workspace")
        for g in self.guests:
            if g.kind not in GUEST_KINDS:
                errs.append(f"guest {g.id}: unknown kind {g.kind!r}")
            if g.graphics not in GRAPHICS_MODES:
                errs.append(f"guest {g.id}: graphics must be one of {GRAPHICS_MODES}")
            # KVM accelerates only guests matching the host architecture.
            if self.host.hypervisor.startswith("kvm") and g.arch != self.host.arch:
                errs.append(
                    f"guest {g.id}: arch {g.arch} cannot use KVM on {self.host.arch} host "
                    "(use tcg-emulation, labeled slow, or match the arch)")
        if self.host.focus_strip_px < 16:
            errs.append("host focus strip must reserve at least 16px in every layout")
        if self.host.ram_gb < 8:
            errs.append("proof tier requires at least 8 GB RAM")
        if any(g.kind == "android-arm64" for g in self.guests) and self.host.ram_gb < 16:
            errs.append("16 GB RAM preferred/required here when an Android guest is present")
        if self.vault.ambient_guest_access:
            errs.append("ambient guest access to the vault is forbidden; mounts/copies are explicit")
        if not (self.vault.signed and self.vault.content_addressed):
            errs.append("vault must be signed and content-addressed")
        if self.sharing.clipboard and not self.sharing.enabled:
            errs.append("clipboard sharing requires sharing.enabled")
        if self.sharing.drag_and_drop and not self.sharing.enabled:
            errs.append("drag-and-drop requires sharing.enabled")
        if self.tier == "saleable-kit":
            if not self.host.iommu_smmu:
                errs.append("saleable-kit tier requires IOMMU/SMMU coverage for DMA-capable devices")
            if not self.host.graphics_virtualization:
                errs.append("saleable-kit tier requires a documented graphics virtualization path")
            if self.host.ram_gb < 16 or self.host.storage_gb < 256:
                errs.append("saleable-kit baseline is 16 GB RAM and 256 GB storage")
        if errs:
            raise ConfigError("; ".join(errs))
