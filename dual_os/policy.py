"""Sharing-off-by-default vault and lease policy (negative isolation model).

Rules modeled from the architecture:
- Each guest writes only to its assigned workspace.
- Sharing is off by default. Imported material is copied into the receiving
  guest; returned material is untrusted until promoted.
- Guests never enumerate the full vault or read unpromoted artifacts.
- A promotion gate moves selected artifacts into the shared project area;
  a separate training gate promotes eligible records into a dataset manifest.
- Clipboard and device leases belong to one guest at a time.
- Synchronization preserves conflict forks; it never silently overwrites.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


class Denied(PermissionError):
    pass


@dataclass
class Artifact:
    name: str
    data: bytes
    source_guest: str
    owner: str
    promoted: bool = False        # into the shared project area
    training_eligible: bool = False
    parent_hash: str | None = None

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass
class Vault:
    """Signed, content-addressed vault model. Guests get explicit copies,
    never ambient access."""
    guests: list
    sharing_enabled: bool = False
    _workspaces: dict = field(default_factory=dict)   # guest_id -> {name: Artifact}
    _shared: dict = field(default_factory=dict)       # hash -> Artifact (promoted)
    _leases: dict = field(default_factory=dict)       # device -> guest_id
    _clipboard: dict = field(default_factory=dict)    # guest_id -> bytes

    def __post_init__(self):
        self._workspaces = {g: {} for g in self.guests}

    def _check_guest(self, guest: str) -> None:
        if guest not in self._workspaces:
            raise Denied(f"unknown guest {guest!r}")

    # --- workspace isolation -------------------------------------------------
    def write(self, guest: str, name: str, data: bytes, owner: str = "") -> Artifact:
        self._check_guest(guest)
        prev = self._workspaces[guest].get(name)
        art = Artifact(name=name, data=data, source_guest=guest,
                       owner=owner or guest,
                       parent_hash=prev.hash if prev else None)
        self._workspaces[guest][name] = art
        return art

    def read_own(self, guest: str, name: str) -> bytes:
        self._check_guest(guest)
        art = self._workspaces[guest].get(name)
        if art is None:
            raise Denied(f"{guest} has no artifact {name!r} in its own workspace")
        return art.data

    def read_other_workspace(self, guest: str, other: str, name: str) -> bytes:
        """Negative path: always denied, sharing on or off. Cross-guest
        transfer happens only through promotion plus an explicit copy."""
        self._check_guest(guest); self._check_guest(other)
        raise Denied("guests cannot read another guest's workspace")

    def list_own(self, guest: str) -> list:
        self._check_guest(guest)
        return sorted(self._workspaces[guest])

    def enumerate_vault(self, guest: str) -> list:
        self._check_guest(guest)
        raise Denied("guests cannot enumerate the full vault")

    # --- promotion gates -----------------------------------------------------
    def promote(self, guest: str, name: str) -> Artifact:
        """Host-side gate: move a selected artifact into the shared area."""
        self._check_guest(guest)
        art = self._workspaces[guest].get(name)
        if art is None:
            raise Denied(f"nothing to promote: {name!r}")
        art.promoted = True
        self._shared[art.hash] = art
        return art

    def import_copy(self, guest: str, artifact_hash: str) -> Artifact:
        """Receiving guest gets a copy of a promoted artifact, in its own
        workspace, marked untrusted until it promotes its own version."""
        self._check_guest(guest)
        if not self.sharing_enabled:
            raise Denied("sharing is off by default; enable it explicitly first")
        src = self._shared.get(artifact_hash)
        if src is None:
            raise Denied("artifact is not promoted; unpromoted artifacts are unreadable")
        copy = Artifact(name=src.name, data=src.data, source_guest=guest,
                        owner=guest, parent_hash=src.hash)
        self._workspaces[guest][src.name] = copy
        return copy

    def read_unpromoted(self, guest: str, artifact_hash: str) -> bytes:
        self._check_guest(guest)
        raise Denied("unpromoted artifacts are not readable by other guests")

    def training_manifest(self, guest: str) -> list:
        """Training gate is separate from the promotion gate."""
        self._check_guest(guest)
        return [a.hash for a in self._shared.values() if a.training_eligible]

    def mark_training_eligible(self, artifact_hash: str) -> None:
        art = self._shared.get(artifact_hash)
        if art is None:
            raise Denied("only promoted artifacts can enter the training gate")
        art.training_eligible = True

    # --- conflict-preserving sync ---------------------------------------------
    def sync_versions(self, name: str) -> list:
        """Offline edits from both guests synchronize as preserved versions,
        never silent overwrites: every distinct hash for a name is kept."""
        seen = {}
        for ws in self._workspaces.values():
            art = ws.get(name)
            if art:
                seen[art.hash] = art
        for art in self._shared.values():
            if art.name == name:
                seen[art.hash] = art
        return sorted(seen.values(), key=lambda a: a.hash)

    # --- clipboard and device leases -------------------------------------------
    def set_clipboard(self, guest: str, data: bytes) -> None:
        self._check_guest(guest)
        self._clipboard[guest] = data

    def read_clipboard(self, guest: str, owner: str) -> bytes:
        self._check_guest(guest); self._check_guest(owner)
        if guest != owner and not self.sharing_enabled:
            raise Denied("another guest's clipboard is not readable while sharing is off")
        if guest != owner:
            raise Denied("clipboard transfer requires an explicit copy, not a direct read")
        return self._clipboard.get(guest, b"")

    def acquire_lease(self, guest: str, device: str) -> None:
        self._check_guest(guest)
        holder = self._leases.get(device)
        if holder is not None and holder != guest:
            raise Denied(f"{device} lease is held by {holder}")
        self._leases[device] = guest

    def release_lease(self, guest: str, device: str) -> None:
        self._check_guest(guest)
        if self._leases.get(device) == guest:
            del self._leases[device]

    def use_device(self, guest: str, device: str) -> None:
        self._check_guest(guest)
        if self._leases.get(device) != guest:
            raise Denied(f"{guest} does not hold the {device} lease")
