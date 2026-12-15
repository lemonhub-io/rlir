#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build the P0 file inventory for kernel/ at the RLIR baseline.

Every path in `kernel/` gets exactly one work package. The script fails if a
path matches no rule, so an unclassified file cannot be silently dropped.

Run from the repository root; the pinned commit must be available:

    python3 Documentation/rlir/inventory.py
"""
import re
import subprocess
import sys

BASE = "0c2bc7e77f8a46125d6da37a048612fe7dd4be24"

# Directory defaults, longest prefix first.
# Files that hold a mutable object named in inventory.md. Only these carry an
# object label; everything else is plain code, a shared header, glue, or test.
OWNERS = {
    "sched/core.c": "runqueue",
    "fork.c": "task publication",
    "exit.c": "task teardown",
    "signal.c": "pending signals",
    "cred.c": "credentials",
    "user.c": "user accounting",
    "ucount.c": "user and namespace counts",
    "nsproxy.c": "namespace objects",
    "nstree.c": "namespace tree",
    "task_work.c": "task work list",
    "pid.c": "pid objects",
    "user_namespace.c": "user namespaces",
    "utsname.c": "uts namespaces",
    "resource.c": "resource tree",
    "time/timer.c": "timer wheel",
    "irq/irqdesc.c": "irq descriptors",
    "workqueue.c": "workqueue pools",
    "printk/printk_ringbuffer.c": "printk ring buffer",
    "trace/ring_buffer.c": "trace ring buffers",
    "events/core.c": "perf event contexts",
    "bpf/syscall.c": "bpf objects",
    "module/main.c": "module descriptors",
    "cpu.c": "cpu objects",
    "cgroup/cgroup.c": "cgroup hierarchy",
}

TEST_RE = re.compile(
    r"(^|[/_-])(test|tests|kunit|selftest|torture|benchmark|wdtest)([/_.-]|$)")

DIRS = [
    ("trace/", "B"),
    ("events/", "B"),
    ("debug/", "B"),
    ("kcsan/", "B"),
    ("gcov/", "B"),
    ("bpf/", "C"),
    ("sched/", "P6"),
    ("futex/", "P6"),
    ("time/", "P5"),
    ("irq/", "P5"),
    ("locking/", "P7"),
    ("rcu/", "P7"),
    ("power/", "E"),
    ("dma/", "E"),
    ("module/", "D"),
    ("livepatch/", "D"),
    ("liveupdate/", "D"),
    ("cgroup/", "A"),
    ("printk/", "P8"),
    ("entry/", "P8"),
    ("unwind/", "P8"),
    ("tests/", "F"),
    ("configs/", "F"),
]

# Root-level files: path -> package.
ROOT = {
    "range.c": "P1",
    "resource.c": "P2",
    "params.c": "P2",
    "sysctl.c": "P2",
    "notifier.c": "P2",
    "watch_queue.c": "P2",
    "sysctl-test.c": "F",
    "resource_kunit.c": "F",
    "async.c": "P3",
    "irq_work.c": "P3",
    "kthread.c": "P3",
    "padata.c": "P3",
    "task_work.c": "P3",
    "workqueue.c": "P3",
    "workqueue_internal.h": "P3",
    "compat.c": "P4",
    "cred.c": "P4",
    "exit.c": "P4",
    "exit.h": "P4",
    "fork.c": "P4",
    "groups.c": "P4",
    "pid.c": "P4",
    "pid_namespace.c": "P4",
    "pid_sysctl.h": "P4",
    "ptrace.c": "P4",
    "regset.c": "P4",
    "signal.c": "P4",
    "sys.c": "P4",
    "sys_ni.c": "P4",
    "uid16.c": "P4",
    "uid16.h": "P4",
    "user.c": "P4",
    "user_namespace.c": "P4",
    "nsproxy.c": "P4",
    "nscommon.c": "P4",
    "nstree.c": "P4",
    "kcmp.c": "P4",
    "utsname.c": "P4",
    "utsname_sysctl.c": "P4",
    "vhost_task.c": "P4",
    "exec_domain.c": "P4",
    "cpu.c": "P5",
    "softirq.c": "P5",
    "smp.c": "P5",
    "smpboot.c": "P5",
    "smpboot.h": "P5",
    "stop_machine.c": "P5",
    "up.c": "P5",
    "freezer.c": "P6",
    "rseq.c": "P6",
    "panic.c": "P8",
    "extable.c": "P8",
    "context_tracking.c": "P8",
    "kstack_erase.c": "P8",
    "scs.c": "P8",
    "user-return-notifier.c": "P8",
    "capability.c": "A",
    "seccomp.c": "A",
    "ucount.c": "A",
    "audit.c": "A",
    "audit.h": "A",
    "audit_fsnotify.c": "A",
    "audit_tree.c": "A",
    "audit_watch.c": "A",
    "auditfilter.c": "A",
    "auditsc.c": "A",
    "acct.c": "A",
    "taskstats.c": "A",
    "tsacct.c": "A",
    "delayacct.c": "A",
    "tracepoint.c": "B",
    "kprobes.c": "B",
    "relay.c": "B",
    "kcov.c": "B",
    "profile.c": "B",
    "latencytop.c": "B",
    "hung_task.c": "B",
    "fail_function.c": "B",
    "watchdog.c": "F",
    "watchdog_buddy.c": "F",
    "watchdog_perf.c": "F",
    "backtracetest.c": "F",
    "torture.c": "F",
    "scftorture.c": "F",
    "kallsyms_selftest.c": "F",
    "kallsyms_selftest.h": "F",
    "module_signature.c": "D",
    "kallsyms.c": "D",
    "kallsyms_internal.h": "D",
    "jump_label.c": "D",
    "static_call.c": "D",
    "static_call_inline.c": "D",
    "cfi.c": "D",
    "ksyms_common.c": "D",
    "dma.c": "E",
    "iomem.c": "E",
    "cpu_pm.c": "E",
    "reboot.c": "E",
    "kexec.c": "E",
    "kexec_core.c": "E",
    "kexec_elf.c": "E",
    "kexec_file.c": "E",
    "kexec_internal.h": "E",
    "crash_core.c": "E",
    "crash_dump_dm_crypt.c": "E",
    "crash_reserve.c": "E",
    "vmcore_info.c": "E",
    "elfcorehdr.c": "E",
    "bounds.c": "F",
    "configs.c": "F",
    "exec_state.c": "P4",
    "ksysfs.c": "P2",
    "stacktrace.c": "P8",
    "umh.c": "P3",
    "crash_core_test.c": "F",
    "kheaders.c": "F",
    "gen_kheaders.sh": "F",
    "configs.c": "F",
    "Makefile": "F",
    ".gitignore": "F",
    "Kconfig.freezer": "F",
    "Kconfig.hz": "F",
    "Kconfig.kexec": "F",
    "Kconfig.locks": "F",
    "Kconfig.preempt": "F",
}

KIND = {".c": "code", ".h": "header", ".bc": "aux", ".sh": "aux"}


def package_for(path):
    if path in ROOT:
        return ROOT[path]
    for prefix, pkg in DIRS:
        if path.startswith(prefix):
            return pkg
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


def role_of(path, kind):
    if kind == "aux":
        return "glue", ""
    if TEST_RE.search(path):
        return "test", ""
    if path in OWNERS:
        return "owner", OWNERS[path]
    if kind == "header":
        return "shared", ""
    return "code", ""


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
        pkg = got
        kind = kind_of(path)
        role, obj = role_of(path, kind)
        blob = subprocess.run(["git", "show", f"{BASE}:{full}"],
                              check=True, capture_output=True).stdout
        loc = blob.count(b"\n")
        rows.append((path, kind, str(loc), pkg, role, obj))
    if missing:
        sys.exit("unclassified: " + " ".join(missing))

    with open("Documentation/rlir/inventory.tsv", "w") as f:
        f.write("path\tkind\tlines\twork_package\trole\tobject\n")
        for row in rows:
            f.write("\t".join(row) + "\n")

    totals = {}
    for _, _, loc, pkg, _, _ in rows:
        count, lines = totals.get(pkg, (0, 0))
        totals[pkg] = (count + 1, lines + int(loc))
    print(f"{len(rows)} files, {sum(int(r[2]) for r in rows)} lines")
    roles = {}
    for _, _, _, _, role, _ in rows:
        roles[role] = roles.get(role, 0) + 1
    print(" ".join(f"{k}={v}" for k, v in sorted(roles.items())))
    for pkg, (count, lines) in sorted(totals.items()):
        print(f"{pkg}\t{count}\t{lines}")


if __name__ == "__main__":
    main()
