#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Run one already-built x86_64 pilot image, never an implicit build matrix.
set -eu
out=$(realpath "${1:?usage: boot.sh BUILD_DIR [QEMU options...]}")
shift
here=$(dirname "$(realpath "$0")")
work=$out/rlir
mkdir -p "$work"
cd "$work"
cp "${BUSYBOX:-/usr/bin/busybox}" busybox
cp "$here/init" init
touch -d @0 busybox init
"$out/scripts/gen_init_cpio" -t 0 -o initramfs.cpio - <<'EOF'
dir /bin 0755 0 0
dir /dev 0755 0 0
dir /sys 0755 0 0
nod /dev/console 0600 0 0 c 5 1
file /bin/busybox busybox 0755 0 0
file /init init 0755 0 0
EOF
image=$out/arch/x86/boot/bzImage
sha256sum "$image" "$out/.config" initramfs.cpio > SHA256SUMS
qemu-system-x86_64 --version > qemu.version
if ! timeout 90 qemu-system-x86_64 -machine pc-i440fx-8.2,accel=tcg \
	-cpu qemu64 -smp 2 -m 512M -display none -serial stdio -monitor none \
	-no-reboot -nic none -kernel "$image" -initrd initramfs.cpio \
	-append 'console=ttyS0,115200 rdinit=/init panic=-1 kunit.filter_glob=rlir-*' "$@" >serial.log 2>&1; then
	tail -n 20 serial.log >&2
	exit 1
fi
if grep -Eq 'Kernel panic|BUG:|WARNING:|not ok ' serial.log; then
	echo "Unexpected kernel or test failure in $work/serial.log" >&2
	exit 1
fi
grep -E '^RLIR_BOOT_OK[[:space:]]*$' serial.log
if grep -q '^CONFIG_RLIR_RANGE_KUNIT_TEST=y$' "$out/.config"; then
	grep -F 'subtract_range: run out of slot in ranges' serial.log
	grep -E 'ok [0-9]+ range_contract[[:space:]]*$' serial.log
	grep -E 'ok [0-9]+ rlir-range[[:space:]]*$' serial.log
fi
if grep -q '^CONFIG_RLIR_RESOURCE_ALIGNMENT_KUNIT_TEST=y$' "$out/.config"; then
	grep -E 'ok [0-9]+ resource_alignment_contract[[:space:]]*$' serial.log
	grep -E 'ok [0-9]+ rlir-resource-alignment[[:space:]]*$' serial.log
fi
