# Dual-OS ARM64 Profile

Concrete ARM64 host profile for the dual-OS proof tier: Frozen In
Flames OS host on ARM64, ordinary KVM, two ARM64 guests visible at
once, signed content-addressed vault, sharing off by default.

ARM64 boot: UNVERIFIED. No guest has booted on ARM64 hardware from
this code. The profiles in this directory are configuration contracts
and acceptance checklists for the first hardware run, not boot proof.

## Claims

1. `profile.json` is the first infrastructure proof: two Debian ARM64
   guests on an ARM64 host under KVM, 8 GB RAM minimum, software
   graphics, split layout below a 32 px host-only focus strip.
2. `debian-android.json` is the first product proof: Debian ARM64
   beside Android ARM64, 16 GB RAM minimum, same host contract.
3. This profile is separate from the current Frozen OS / FreeBSD
   x86_64/amd64 profile. ARM64 needs its own image, profile, and
   proof; nothing transfers between the two.
4. Ordinary KVM first. No claim that guests are safe from a
   compromised host, and no protected-guest claim.
5. Proof tier may use virtual devices and software rendering on a
   Raspberry Pi 5 class board. That board class is a candidate, not a
   qualified saleable kit; saleable-kit tier additionally requires
   IOMMU/SMMU coverage and a documented graphics virtualization path.

## Implications

- The same validation that rejects malformed configs in CI becomes
  the acceptance gate on device: arch match, KVM, focus strip,
  sharing-off isolation, vault provenance.
- A profile cannot claim verified boot without evidence. Validation
  rejects `boot_status: verified` unless board, host image hash,
  guest image hashes, and a recording or log reference are present.

## Methods

- `dual_os/arm64_profile.py`: profile validation (ARM64 host and
  guests only, KVM only, sharing off, boot-evidence gate) deriving
  the general `DualOsConfig` for full contract validation.
- `tests/test_arm64_profile.py`: both shipped profiles validate;
  x86_64 host, amd64 guest, emulation hypervisor, sharing-on, and
  evidence-free verified-boot claims are rejected.

## Proofs

Proven by the test suite (model level): both ARM64 profiles validate
against the dual-OS contract, and every rejection above fires.

UNPROVEN:

- ARM64 boot of either profile on hardware. UNVERIFIED: no hardware
  run, no host image, no guest images.
- Host strip authority in a real compositor against a real guest.
  UNPROVEN.
- Debian ARM64 beside Android ARM64 with measured CPU, memory,
  graphics, input, and thermal behavior. UNPROVEN.
- Saleable-kit tier hardware qualification. UNPROVEN.
