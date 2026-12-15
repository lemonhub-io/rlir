#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the P0 file inventory for kernel/ at the RLIR baseline.

Every path in `kernel/` gets exactly one work package. The script fails if a
path matches no rule, so an unclassified file cannot be silently dropped.

Run from the repository root; the pinned commit must be available:

    python3 Documentation/rlir/inventory.py
"""
import subprocess
import sys

BASE = "0c2bc7e77f8a46125d6da37a048612fe7dd4be24"

# Directory defaults, longest prefix first.
DIRS = [
    ("trace/", "B", "observability"),
    ("events/", "B", "observability"),
    ("debug/", "B", "observability"),
    ("kcsan/", "B", "observability"),
    ("gcov/", "B", "observability"),
    ("bpf/", "C", "bpf"),
    ("sched/", "P6", "scheduling"),
    ("futex/", "P6", "scheduling"),
    ("time/", "P5", "time and interrupts"),
    ("irq/", "P5", "time and interrupts"),
    ("locking/", "P7", "synchronization"),
    ("rcu/", "P7", "synchronization"),
    ("power/", "E", "platform and power"),
    ("dma/", "E", "platform and power"),
    ("module/", "D", "dynamic code"),
    ("livepatch/", "D", "dynamic code"),
    ("liveupdate/", "D", "dynamic code"),
    ("cgroup/", "A", "resource control"),
    ("printk/", "P8", "special execution paths"),
    ("entry/", "P8", "special execution paths"),
    ("unwind/", "P8", "special execution paths"),
    ("tests/", "F", "build and tests"),
    ("configs/", "F", "build and tests"),
]

# Root-level files. Each entry: path suffix -> (package, default owner note).
ROOT = {
    "range.c": ("P1", "unit range"),
    "resource.c": ("P2", "unit resource_alignment plus remaining C"),
    "params.c": ("P2", ""),
    "sysctl.c": ("P2", ""),
    "notifier.c": ("P2", ""),
    "watch_queue.c": ("P2", "pipe-backed notification buffer"),
    "sysctl-test.c": ("F", "test-only"),
    "resource_kunit.c": ("F", "test-only"),
    "async.c": ("P3", ""),
    "irq_work.c": ("P3", ""),
    "kthread.c": ("P3", ""),
    "padata.c": ("P3", ""),
    "task_work.c": ("P3", ""),
    "workqueue.c": ("P3", ""),
    "workqueue_internal.h": ("P3", "shared with workqueue.c"),
    "compat.c": ("P4", ""),
    "cred.c": ("P4", "owns credential objects"),
    "exit.c": ("P4", ""),
    "exit.h": ("P4", "shared with exit.c"),
    "fork.c": ("P4", "owns publication of new tasks"),
    "groups.c": ("P4", ""),
    "pid.c": ("P4", "owns PID objects"),
    "pid_namespace.c": ("P4", ""),
    "pid_sysctl.h": ("P4", "shared with pid*.c"),
    "ptrace.c": ("P4", ""),
    "regset.c": ("P4", ""),
    "signal.c": ("P4", "owns pending signal state"),
    "sys.c": ("P4", ""),
    "sys_ni.c": ("P4", "syscall stubs"),
    "uid16.c": ("P4", ""),
    "uid16.h": ("P4", "shared with uid16.c"),
    "user.c": ("P4", "owns user_struct accounting"),
    "user_namespace.c": ("P4", "owns namespace objects"),
    "nsproxy.c": ("P4", ""),
    "nscommon.c": ("P4", ""),
    "nstree.c": ("P4", "owns namespace tree state"),
    "kcmp.c": ("P4", ""),
    "utsname.c": ("P4", "owns UTS namespaces"),
    "utsname_sysctl.c": ("P4", ""),
    "vhost_task.c": ("P4", ""),
    "exec_domain.c": ("P4", "legacy stub"),
    "cpu.c": ("P5", "owns CPU objects"),
    "softirq.c": ("P5", ""),
    "smp.c": ("P5", ""),
    "smpboot.c": ("P5", ""),
    "smpboot.h": ("P5", "shared with smpboot.c"),
    "stop_machine.c": ("P5", ""),
    "up.c": ("P5", "uniprocessor stubs"),
    "freezer.c": ("P6", ""),
    "rseq.c": ("P6", ""),
    "panic.c": ("P8", ""),
    "extable.c": ("P8", ""),
    "context_tracking.c": ("P8", ""),
    "kstack_erase.c": ("P8", "stack handling"),
    "scs.c": ("P8", "stack handling"),
    "user-return-notifier.c": ("P8", ""),
    "capability.c": ("A", ""),
    "seccomp.c": ("A", ""),
    "ucount.c": ("A", "owns per-user and per-namespace counts"),
    "audit.c": ("A", ""),
    "audit.h": ("A", "shared by audit*.c"),
    "audit_fsnotify.c": ("A", ""),
    "audit_tree.c": ("A", ""),
    "audit_watch.c": ("A", ""),
    "auditfilter.c": ("A", ""),
    "auditsc.c": ("A", ""),
    "acct.c": ("A", "process accounting"),
    "taskstats.c": ("A", ""),
    "tsacct.c": ("A", ""),
    "delayacct.c": ("A", "task accounting"),
    "tracepoint.c": ("B", ""),
    "kprobes.c": ("B", ""),
    "relay.c": ("B", ""),
    "kcov.c": ("B", ""),
    "profile.c": ("B", "profiling"),
    "latencytop.c": ("B", "latency diagnostics"),
    "hung_task.c": ("B", "lockup diagnostics"),
    "fail_function.c": ("B", "fault injection via tracing"),
    "watchdog.c": ("F", "lockup detector"),
    "watchdog_buddy.c": ("F", "lockup detector"),
    "watchdog_perf.c": ("F", "lockup detector"),
    "backtracetest.c": ("F", "test-only"),
    "torture.c": ("F", "test framework"),
    "scftorture.c": ("F", "test framework"),
    "kallsyms_selftest.c": ("F", "test-only"),
    "kallsyms_selftest.h": ("F", "test-only"),
    "module_signature.c": ("D", ""),
    "kallsyms.c": ("D", ""),
    "kallsyms_internal.h": ("D", "shared with kallsyms.c"),
    "jump_label.c": ("D", ""),
    "static_call.c": ("D", ""),
    "static_call_inline.c": ("D", ""),
    "cfi.c": ("D", ""),
    "ksyms_common.c": ("D", ""),
    "dma.c": ("E", ""),
    "iomem.c": ("E", ""),
    "cpu_pm.c": ("E", ""),
    "reboot.c": ("E", ""),
    "kexec.c": ("E", ""),
    "kexec_core.c": ("E", ""),
    "kexec_elf.c": ("E", ""),
    "kexec_file.c": ("E", ""),
    "kexec_internal.h": ("E", "shared by kexec*.c"),
    "crash_core.c": ("E", ""),
    "crash_dump_dm_crypt.c": ("E", ""),
    "crash_reserve.c": ("E", ""),
    "vmcore_info.c": ("E", ""),
    "elfcorehdr.c": ("E", ""),
    "bounds.c": ("F", "build-time bounds check"),
    "configs.c": ("F", "embedded configuration"),
    "exec_state.c": ("P4", "exec state interfaces"),
    "ksysfs.c": ("P2", "sysfs boot attributes"),
    "stacktrace.c": ("P8", "stack tracing support"),
    "umh.c": ("P3", "user-mode helpers"),
    "crash_core_test.c": ("F", "test-only"),
    "kheaders.c": ("F", "embedded headers"),
    "gen_kheaders.sh": ("F", "generator for kheaders.c"),
    "configs.c": ("F", "embedded configuration"),
    "Makefile": ("F", "Kbuild glue"),
    ".gitignore": ("F", "Kbuild glue"),
    "Kconfig.freezer": ("F", "Kconfig glue"),
    "Kconfig.hz": ("F", "Kconfig glue"),
    "Kconfig.kexec": ("F", "Kconfig glue"),
    "Kconfig.locks": ("F", "Kconfig glue"),
    "Kconfig.preempt": ("F", "Kconfig glue"),
}

KIND = {".c": "code", ".h": "header", ".bc": "aux", ".sh": "aux"}


def package_for(path):
    if path in ROOT:
        return ROOT[path]
    for prefix, pkg, what in DIRS:
        if path.startswith(prefix):
            return pkg, what
    return None


def kind_of(path):
    if path.endswith("Makefile") or path.endswith("Kconfig") or "/Kconfig" in path:
        return "aux"
    if path.endswith(".kunitconfig") or path.endswith(".config"):
        return "aux"
    if path.endswith(".gitignore") or path.endswith("kdb_cmds") or path.endswith("README"):
        return "aux"
    for ext, kind in KIND.items():
        if path.endswith(ext):
            return kind
    return "aux"


def main():
    out = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", BASE, "--", "kernel/"],
        check=True, capture_output=True, text=True).stdout.split()
    rows, missing = [], []
    for full in out:
        path = full[len("kernel/"):]
        got = package_for(path)
        if got is None:
            missing.append(path)
            continue
        pkg, note = got
        blob = subprocess.run(["git", "show", f"{BASE}:{full}"],
                              check=True, capture_output=True).stdout
        loc = blob.count(b"\n")
        rows.append((path, kind_of(path), str(loc), pkg, note))
    if missing:
        sys.exit("unclassified: " + " ".join(missing))

    with open("Documentation/rlir/inventory.tsv", "w") as f:
        f.write("path\tkind\tlines\twork_package\towner_note\n")
        for row in rows:
            f.write("\t".join(row) + "\n")

    totals = {}
    for _, kind, loc, pkg, _ in rows:
        count, lines = totals.get(pkg, (0, 0))
        totals[pkg] = (count + 1, lines + int(loc))
    print(f"{len(rows)} files, {sum(int(r[2]) for r in rows)} lines")
    for pkg, (count, lines) in sorted(totals.items()):
        print(f"{pkg}\t{count}\t{lines}")


if __name__ == "__main__":
    main()
