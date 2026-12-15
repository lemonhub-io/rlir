# RLIR

Incremental migration of the Linux kernel core (`kernel/`) to Rust.

This repository holds the design plan, the review records, the new files, and a
patch series for the two units implemented so far. It is not a fork of Linux.
New files keep their paths in the upstream tree; changes to existing upstream
files appear only in `patches/`.

| Item | Value |
| --- | --- |
| Baseline | Linux 7.4-rc7, `0c2bc7e77f8a46125d6da37a048612fe7dd4be24` |
| Target | x86_64 SMP, QEMU, fixed initramfs, serial console |
| License | GPL-2.0-only |

## Status

| Unit | Source | Selector | State |
| --- | --- | --- | --- |
| `range` (`add_range`, `add_range_with_merge`, `subtract_range`, `clean_sort_range`, `sort_range`) | `kernel/range_rs.rs` | `CONFIG_RLIR_RANGE` | Builds and boots; both providers pass the same KUnit case |
| `resource_alignment()` | `kernel/resource_rs.rs` | `CONFIG_RLIR_RESOURCE_ALIGNMENT` | Builds and boots; both providers pass the same KUnit case |

Every selector is default-off and selects exactly one provider at build time.
With `CONFIG_RUST` or `CONFIG_RLIR` disabled, the C implementations are used
unchanged. Open gates and the file inventory live in
`Documentation/rlir/manifest.tsv` and `RLIR.md`.

## Applying

```sh
git clone https://github.com/torvalds/linux.git
cd linux
git checkout 0c2bc7e77f8a46125d6da37a048612fe7dd4be24
git am /path/to/patches/0001-rlir-range-and-resource-alignment.patch
```

Then follow `Documentation/rlir/targets/x86_64-smp.md` to configure, build, and
boot the pilot image. The C comparison is the same build with the selectors
disabled.

## Layout

- `RLIR.md` — plan, scope, gates, and roadmap.
- `Documentation/rlir/` — per-unit contracts and safety records, the migration
  manifest, and the reproducible target description.
- `kernel/*_rs.rs`, `kernel/tests/*_kunit.c` — the Rust providers and shared
  C-side tests.
- `tools/testing/rlir/` — the boot harness and guest init.
- `patches/` — the series against the pinned commit, including the edits to
  `init/Kconfig`, `kernel/Makefile`, `kernel/resource.c`, and
  `rust/bindings/bindings_helper.h`.

Reviews are by the implementing assistant. Maintainer confirmation is pending,
and no claim of C/Rust equivalence beyond the recorded evidence is made.
