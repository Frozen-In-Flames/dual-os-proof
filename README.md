# Dual-OS Proof Tier Scaffold

Software scaffold for the dual-OS system: one device loads two operating
systems, both visible at once, working from one central repository, with
explicitly promoted data from both sides building personalized AI. Source
architecture: dual-OS architecture, December 23, 2026.

Status: scaffold only. The dual-OS product is not built. No guest has
booted on hardware from this code, and no compositor, hypervisor control
plane, vault service, or training pipeline exists yet.

## Claims

1. The host is Frozen In Flames OS, extended with a hypervisor control
   plane and a system-owned compositor. The two visible operating systems
   are guests. The host owns display composition, input focus, device
   arbitration, snapshots, and policy.
2. First infrastructure proof: two Debian ARM64 guests. First product
   proof: Debian ARM64 beside Android ARM64. Ordinary KVM first; no claim
   that guests are safe from a compromised host.
3. The central repository is a signed, content-addressed project vault.
   Guests receive explicit mounts or copied artifacts, never ambient
   access to the whole vault. Sharing is off by default.
4. Every layout reserves a host-only focus strip. Guest surfaces are
   clipped below it in split, stacked, floating, and fullscreen layouts,
   so a guest-drawn fake border cannot obscure or imitate it.
5. AI training uses the owned architecture and checkpoint lineage only,
   behind a training gate separate from the promotion gate. Dual-OS
   retained-copy fine-tuning is a license condition; the separate
   Polyglot Procedural dev kit uses opt-in terms instead. The two
   projects' proofs and hardware qualification do not transfer.

## Implications

- Config, layout, and isolation contracts can be tested before hardware
  is selected, and the same contracts become the acceptance tests for the
  proof-tier board (a Raspberry Pi 5 class ARM64 host is a plausible
  candidate, not a qualified saleable kit).
- The negative isolation proof is expressible as unit tests now and as
  on-device checks later, with the same assertions.

## Methods

- `dual_os/config.py`: configuration schema (dataclasses plus a JSON
  Schema document) and validation: exactly two guests, unique ids and
  workspaces, KVM architecture matching, focus-strip minimum, RAM floors,
  no ambient vault access, clipboard/drag-and-drop gated on sharing, and
  saleable-kit requirements (IOMMU/SMMU, graphics virtualization,
  16 GB RAM, 256 GB storage) kept separate from proof-tier requirements.
- `dual_os/layout.py`: host focus-strip layout model for split, stacked,
  floating, and fullscreen; floating proposals are clipped to the guest
  area; a guest painting a fake strip presents nothing over the real one.
- `dual_os/policy.py`: sharing-off-by-default vault model: per-guest
  workspaces, promotion gate, copy-in import, separate training gate,
  conflict-fork-preserving sync, exclusive clipboard/device leases.
- `examples/`: proof-tier Debian+Debian and Debian+Android configs.
- `profiles/arm64/`: concrete ARM64 host profiles (Debian+Debian proof,
  Debian+Android product) with `dual_os/arm64_profile.py` validation:
  ARM64 host and guests only, ordinary KVM only, sharing off, and a
  boot-evidence gate. ARM64 boot is UNVERIFIED: no hardware run.

Run the tests (Python 3.10+, standard library only):

```
python3 -m unittest discover -s tests -v
```

## Proofs

Proven by the test suite in this repository (model level):

- Both ARM64 profiles validate against the contract; x86_64 host,
  amd64 guest, emulation hypervisor, sharing-on, and evidence-free
  verified-boot claims are rejected.
- Both example configs validate; malformed configs are rejected,
  including shared workspaces, KVM architecture mismatch, ambient vault
  access, and saleable-kit claims without IOMMU/SMMU.
- The host strip is reserved and untouched by guest surfaces in all four
  layouts, including a guest attempting to paint a fake strip.
- Sharing-off negative isolation: neither guest can read the other
  guest's workspace, enumerate the vault, read unpromoted artifacts,
  import a promoted artifact while sharing is off, read the other
  guest's clipboard, or use a device lease it does not hold.
- Promoted copies carry hash provenance; offline edits from both guests
  synchronize as preserved versions, not silent overwrites; promotion
  alone does not enter the training manifest.

UNPROVEN:

- Two Debian ARM64 guests booting concurrently on ARM64 hardware,
  visible in split view. UNPROVEN: no hardware run.
- Host strip authority in a real compositor against a real guest.
  UNPROVEN.
- Debian ARM64 beside Android ARM64 with measured CPU, memory,
  graphics, input, and thermal behavior. UNPROVEN.
- Vault file movement with hash and provenance on device, guest-crash
  isolation, and the promoted-manifest training run with checkpoint
  save/reload/evaluate. UNPROVEN.
- Any Quest or headset surface. UNPROVEN: not attempted.
- Saleable-kit tier hardware qualification. UNPROVEN.

## License

Apache-2.0. See `LICENSE`.
