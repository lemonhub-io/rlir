<!-- SPDX-License-Identifier: GPL-2.0-only -->

# Resource alignment unit: review record

Baseline `0c2bc7e77f8a46125d6da37a048612fe7dd4be24`. The unit replaces exactly
one function: `resource_alignment()` in `kernel/resource.c`. Its declaration,
`resource_size()`, and the flag definitions stay in `include/linux/ioport.h`.
Every other function in `kernel/resource.c`, including the static
`resource_clip()`, remains C and is a separate unit.

## Contract

`resource_alignment()` classifies the descriptor by the two alignment flags and
returns a value without writing the descriptor, taking a lock, or allocating.

| `flags & (SIZEALIGN | STARTALIGN)` | Result |
| --- | --- |
| `SIZEALIGN` | `end - start + 1`, with the header's unsigned wrap |
| `STARTALIGN` | `start` |
| both or neither | `0` |

Other flag bits are ignored, so an unaligned start still yields the exact
inclusive size. The function does not validate that `start <= end`; the header's
`resource_size()` deliberately computes without a check, and the port keeps
that arithmetic (`wrapping_sub` then `wrapping_add`) rather than reporting an
error or panicking.

## Preconditions and safety

The descriptor must be non-null, aligned, initialized, and readable for the
call. Only shared reads occur, so callers do not need exclusive access, but the
pointer must not be NULL. The Rust port borrows the descriptor only for the
call and retains nothing. The result is a plain integer; no lifetime or
ordering constraint is introduced. Early-boot eligibility follows from the
implementation: one branch chain and two reads.

## Callers

`resource_alignment()` has no direct in-tree caller inside `kernel/`. The
production path is `drivers/pci/setup-res.c`:

- `pci_resource_alignment()` calls it for ordinary BARs after handling SR-IOV
  and CardBus special cases.
- `pci_reassign_resource()` uses that alignment when calling
  `allocate_resource()`.

PCI resource assignment runs after the allocator exists, but the unit itself
still makes no allocator or scheduler assumption. The shared KUnit case calls
the public declaration directly, which is also the only caller on the pilot
image unless PCI reassignment happens.

## Evidence

`kernel/tests/resource_alignment_kunit.c` runs on either provider and pins the
classification, the unaligned-start size, the `end = ~0ULL` wrap to zero, and
the `start > end` result. It does not prove that no invalid read occurs; that
rests on the precondition above and on the single-caller review.
