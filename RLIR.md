<!-- SPDX-License-Identifier: GPL-2.0-only -->

# RLIR: Rewrite Linux in Rust

**Project role:** The implementing assistant serves as executive secretary
(see [section 5](#executive-secretary)); it maintains records and reports
status, and cannot approve its own work.

**Status:** Two selectable units build and boot on x86_64 SMP: the five
`kernel/range.c` functions and `resource_alignment()` from `kernel/resource.c`.
Both providers pass the same KUnit contracts, and the C selections boot.
[Pilot evidence](Documentation/rlir/targets/x86_64-smp.md#pilot-evidence).

| Item | State | Open gate |
| --- | --- | --- |
| P0 inventory | Complete: 754 files, 598,682 lines, one package each | Maintainer agreement on package boundaries |
| `range` | Accepted on target | Subdirectory audit |
| `resource_alignment` | Accepted on target | None |

Maintainer review of `Documentation/rlir/` and `RLIR.md` completed on
2026-12-15 with no blocking findings. It flagged inconsistent annotation style,
which is now a fixed column and role vocabulary rather than free text.

Unmodified-kernel comparison and 0.1 publication remain open. The inventory is
in [Documentation/rlir/inventory.md](Documentation/rlir/inventory.md), with one
row per baseline path in `inventory.tsv`.

| Decision | Scope |
| --- | --- |
| Reference | Linux 7.4-rc7 at `0c2bc7e77f8a46125d6da37a048612fe7dd4be24` |
| Long-term objective | Replace the implementation logic under the top-level `kernel/` directory, including its subdirectories |
| First target | x86_64 SMP under QEMU, two virtual CPUs, fixed initramfs, serial console |
| First release | RLIR 0.1: replace all five public functions in `kernel/range.c` in a bootable kernel with a build-time C fallback |
| Second unit | `resource_alignment()` in `kernel/resource.c`, the first pure calculation outside the pilot file |
| First decision | Can we change the implementation language without changing callers, observable behavior, or the ability to recover? |

The two pilots are in implementation. Later milestones describe
technical dependencies, not commitments to ship entire subsystems on a schedule.
If the pilot fails, document the blocker before expanding the scope.

## 1. What counts as a rewrite

Migrate one **unit** at a time. A unit is a set of behaviors that can be
specified, selected at build time, reviewed, and reverted together. It may span
several files. Give each mutable state transition one owner, even when several
units share the underlying object.

Preserve the reference kernel's userspace ABI and the interfaces used by in-tree
callers on the declared configurations. This does not promise a stable internal
ABI across kernel versions or compatibility with out-of-tree binary modules.

| Claim | Evidence required |
| --- | --- |
| Unit accepted on a target | Rust provides the production behavior, the corresponding C algorithm is absent from the selected link, and the unit's acceptance criteria pass on that target. |
| Target release complete | Every in-scope behavior enabled by the published target configurations is accepted. The kernels build and boot from the recorded inputs. Publish disabled features and known limitations. |
| Directory rewrite complete | Every baseline implementation, including conditional branches, private header logic, and tests, is accounted for. No C algorithm, unresolved configuration gap, or unregistered exception remains. |

A target release may retain C fallbacks for other configurations. It cannot be
called a directory rewrite. Moving an algorithm outside `kernel/`, disabling a
feature, or wrapping a C implementation in Rust does not count as migration.

### Scope and inventory

- **Include** production, debug, and test logic in `kernel/`, including inline
  functions and behavioral macros in private headers. This includes `bpf/`,
  `dma/`, `power/`, and other conditionally built subdirectories.
- **Retain where necessary** Kconfig, Kbuild, scripts, declarations, shared
  layouts, linker registrations, and minimal ABI adapters. Record why each
  adapter is needed and what it does. Policy, permission checks, state changes,
  and reclamation algorithms belong in the implementation, not in adapters.
- **Track separately** integration changes in `rust/`, `include/`, `init/`,
  `arch/`, `scripts/`, and `tools/testing/`. The implementations of other
  top-level subsystems and the existing `rust/kernel/` library are outside scope.

The original `tokei kernel/` estimate was 383,497 lines of C and headers across
514 C files and 156 headers. This is a size estimate, not a translation quota.
Use the reference Git tree for the file inventory, Kbuild and linker output for
what a target actually contains, and a reviewed behavior inventory for progress.
None of these lists can substitute for the other two.

## 2. RLIR 0.1 execution plan

Start with [`kernel/range.c`](kernel/range.c). It is built unconditionally,
modifies caller-owned arrays, calls the kernel sorter, and reports a partial
failure. It exercises a real C boundary without requiring a new allocator,
scheduler, or locking primitive.

### Step 1: Freeze the reference environment

The release owner records the following in `Documentation/rlir/targets/x86_64-smp.md`:

1. Reference commit, toolchain versions, Rust availability check, configuration
   inputs, resolved `.config`, and exact build commands. Follow the kernel's
   [Rust quick start](Documentation/rust/quick-start.rst). Use separate `O=`
   directories for the reference and candidate; never reuse generated objects.
2. QEMU version, machine and CPU models, accelerator, memory size, `-smp 2`,
   kernel command line, serial capture command, and boot timeout. Pin the
   initramfs by digest and retain its build recipe or a retrievable artifact.
3. A success condition: `/init` verifies that both CPUs are online, prints
   `RLIR_BOOT_OK` on the serial console, and shuts down. A timeout, panic,
   missing marker, or failed CPU check is a failure. Record any pre-existing
   warnings so that new diagnostics can be distinguished from baseline noise.

Build and boot the reference with Rust infrastructure enabled if supported.
Save the known-good image, configuration, and serial log. If this cannot be done,
resolve the environment issue before attributing failures to the port.

Capture the baseline file list with `git ls-tree -r --name-only <reference> -- kernel/`.
Open a detailed manifest entry for `range` only. Leave other files explicitly
unclassified until their work packages are planned. A complete subsystem audit
is not a prerequisite for testing the migration method.

### Step 2: Specify the C contract before writing Rust

Start with [`include/linux/range.h`](include/linux/range.h) and all in-tree
callers, including architecture-specific early boot code. Record the source of
`az` (capacity) and `nr_range` (prefix length), the initialized fields, writable
extent, possible aliases, and whether a null pointer can accompany a zero count.
Distinguish caller guarantees from behavior that depends on undefined C operations.
If a necessary precondition cannot be established, block that interface rather
than silently strengthening its contract.

For the examples below, `[a,b)` describes the endpoint behavior of the mutation
routines. Do not generalize this notation to every user of `struct range`:
`range_len()` in the public header computes `end - start + 1`. Leave the header
helpers unchanged.

| Function | Required behavior | Example that distinguishes an incorrect port |
| --- | --- | --- |
| `add_range` | Return the original count without writing if `start >= end` or the prefix is full. Otherwise write only the next slot and increment the count. | With one occupied slot and capacity two, append into an unwritten tail without reading it. A subsequent append must leave both slots unchanged. |
| `add_range_with_merge` | Reject `start >= end`. Skip slots with `end == 0`. Merge overlaps and touching endpoints in scan order. Shift the suffix down, zero the vacated slot, recheck the shifted element, then append the result. | A full prefix `[1,3), [5,7)` plus `[3,5)` becomes `[1,7), (0,0)` with count one. Checking capacity before merging would fail. |
| `subtract_range` | Ignore `start >= end`. Scan the entire capacity. Delete, trim, or split occupied slots. Put the right fragment in the first free slot. If none exists, log the error and still truncate the left fragment. | With capacity one, `[10,30)` minus `[15,20)` leaves `[10,15)` and emits `subtract_range: run out of slot in ranges` when logging is enabled. |
| `clean_sort_range` | Fill holes from the last occupied slots, clear moved-from slots, count the occupied prefix, sort it by start, and return its length. | `(0,0), [8,9), [2,4)` becomes `[2,4), [8,9), (0,0)` with count two. |
| `sort_range` | Sort only the specified prefix by unsigned start. Do not promise stable ordering for equal starts. | Sort the first two of `[8,9), [2,4), [1,2)`. The third slot must remain unchanged. |

The unit owner first records the capacity-one subtraction result on C. It is
the pilot's regression case because an apparently reasonable rollback would
change observable behavior. Keep the expected result independent of the Rust
implementation. Use a built-in, test-only C KUnit caller for both selections so
that the test exercises the public declarations without exporting new symbols.
Capture the diagnostic from the kernel log separately from the array assertion.

Add focused assertions as each function lands. Compare counts, defined fields,
required zeroing, untouched initialized slots, and specified diagnostics. Never
compare padding or uninitialized storage. A passing output check cannot prove
that the implementation avoided reading an uninitialized slot; review the
accesses against the caller inventory.

### Step 3: Introduce a reversible build boundary

Use native Kbuild and Kconfig, `no_std`, and the kernel's Rust crates, bindings,
and helpers. Do not introduce a standalone Cargo runtime, a module entry point,
or a second representation of kernel objects.

- Add a default-off `CONFIG_RLIR` dependent on `CONFIG_RUST` and a default-off
  `CONFIG_RLIR_RANGE` dependent on `CONFIG_RLIR`.
- In [`kernel/Makefile`](kernel/Makefile), select exactly one of `range.o` and
  `range_rs.o` at the existing position between `async.o` and `smpboot.o`.
  Do not change callers or add runtime dispatch. Keep the original C path
  usable when Rust is disabled.
- Use `kernel/range_rs.rs` for the built-in replacement. Preserve the five C
  names, calling conventions, widths, visibility, and configuration conditions.
  Reuse the kernel `sort` implementation and match its comparator ABI. Keep the
  original function name in the subtraction diagnostic.

Land the selectable Rust object only when it provides all five functions.
During development, implement append and merge first, subtraction second, and
compaction and sorting last. Keep the C selection buildable at every step.

### Step 4: Review the unsafe boundary

Do not turn `az` into a slice of initialized `struct range` values by default.
`add_range` needs writable storage for the new slot, not initialized spare
capacity. Use raw writes or an uninitialized-storage abstraction. For merge,
account for overlapping moves. For subtraction and compaction, justify reading
`end` across the capacity and `start` wherever the algorithm consumes it.
For sorting, establish that the prefix passed to the comparator is valid.

Check signed counts before converting them to Rust sizes under the documented
caller contract. Handle zero-length cases without constructing invalid Rust
references. Document alignment, lifetime, exclusivity, and who guarantees each
condition. Preserve early-boot usability: no new heap allocation, sleep point,
panic on valid input, or unwinding across the C boundary.

### Step 5: Accept or reject the pilot

Use two builds of the **same candidate revision** with the same test code and
Rust infrastructure. Change only `CONFIG_RLIR_RANGE`; record and explain any
additional differences in the resolved configurations. The unmodified reference
from step 1 anchors the comparison if the shared integration changes behavior.

| Gate | Evidence to retain | Reject if |
| --- | --- | --- |
| Selection | Kbuild object membership, link map or equivalent provenance, and final symbol table | Any of the five functions is missing, duplicated, or supplied by the wrong implementation. A symbol name alone does not identify its provider. |
| Behavior | Shared KUnit results and the expected capacity diagnostic, tied to each selection | A required result differs, an assertion was skipped, or the diagnostic is missing on a logging-enabled target. |
| Safety | Caller inventory and reviewed unsafe preconditions | An access, callback, or execution-context assumption remains unjustified. |
| Boot | Serial transcript for the selected Rust image | The boot condition fails or a new warning remains unexplained. |
| Recovery | Bootable C selection, saved image digest, configuration, and rebuild command | Disabling the selector does not restore the C provider and a working boot. |

Reuse the C comparison build as the recovery image. Do not run a third build
merely to demonstrate rollback. A boot marker proves that userspace ran; it does
not prove that any particular range function executed.

Publish 0.1 only when all gates pass. Otherwise retain the last known-good image,
record the failed gate and its owner, and keep the selector off. The release
report must distinguish tested behavior, reviewed assumptions, and open coverage
gaps. It must not claim equivalence on untested configurations.

## 3. Rules for subsequent units

### Interfaces and ownership

Keep one authoritative instance of shared objects such as `task_struct` and
run queues. Distinguish borrowed access, owned references, lock-protected access,
and temporary RCU visibility. Change a private layout only after all creation,
access, and destruction paths are controlled. Document when addresses held by
lists, callbacks, or hardware must remain pinned and when that constraint ends.

Prefer existing Rust abstractions. Use narrow helpers for macros, bitfields,
static inlines, and configuration-dependent layouts that bindings cannot express.
Verify symbol exports, namespaces, versions, and section placement where relevant.
For syscalls, include compat wrappers, user-memory access, partial success,
interruption, and restart semantics in the contract.

### Safety and concurrency

For every unsafe operation, identify the precondition, its guarantor, and the
event that invalidates it. Keep an interface unsafe if safe callers could violate
its assumptions. Review the following where applicable:

- **Context:** sleeping, allocation flags, interrupt and preemption state, CPU
  migration, lock order, and PREEMPT_RT differences. Guards must not cross task
  or CPU boundaries that invalidate their guarantees.
- **Ordering:** identify publication, observation, removal, and reclamation
  events. Keep existing kernel primitives until their replacements have a
  justified memory-ordering contract. Neither plain reads nor `volatile` alone
  establish equivalence to `READ_ONCE`.
- **Lifetime:** distinguish removal from lookup, last reference, reader exit,
  callback completion, and free. A borrow protected only by RCU cannot escape
  the read-side critical section.
- **Failure:** specify partial commits, cleanup order, error codes, destructor
  context, overflow, shifts, truncation, and time wraparound. Expected resource
  exhaustion must not panic.
- **Generated code:** check early boot, NMI, crash, and scheduler paths for
  unavailable services, recursive logging, instrumentation, and stack growth.
  Preserve `noinstr`, init/exit sections, per-CPU storage, exception tables,
  static keys, and linker-collected entries where required.

### Evidence proportional to risk

Before running a check, name the failure it can detect. Use the smallest relevant
scenario and reuse existing evidence when its inputs and assumptions still hold.
The following are alternatives selected by risk, not a mandatory test suite.

| Risk | Evidence and decision rule |
| --- | --- |
| Userspace regression | A relevant `tools/testing/selftests/` case must preserve return values, signals, visible state, and cleanup on failure. |
| Ownership or locking error | Pair a state-transition review with a targeted lockdep, KASAN, KCSAN, or torture scenario. State what the tool cannot observe. A clean run is not a safety proof. |
| Incorrect memory ordering | Map the actual operations to a [Linux Kernel Memory Model](tools/memory-model/) argument and identify forbidden outcomes. Separately justify Rust aliasing, data-race, and compiler assumptions. |
| Entry or hot-path code generation | Inspect the relevant sections, disassembly, stack usage, or objtool findings for a specific prohibited call or transformation. |
| Suspected performance regression | Agree on a workload, metric, environment, and tolerance before an authorized comparison. Make no performance claim without data. |

The release owner decides when a wider matrix is warranted. Use a suitably
provisioned environment for expensive builds and prolonged concurrency tests.
Consider arm64 next for architecture and ordering differences. Track 32-bit,
endianness, UP, preemption, and RT variants separately. Mark untested targets
**unknown** and unsupported toolchain or architecture combinations **blocked**.

## 4. Dependency-driven roadmap

Use Rust callers of existing synchronization primitives before replacing the
primitives themselves. In a dependency cycle, leave one provider in C and cut
at an interface with explicit state ownership. Do not switch both sides at once.
Each row below is a planning area; its examples are not an exhaustive file list.

| Phase | First boundary, then expansion | Decision before expanding |
| --- | --- | --- |
| P0: inventory | Every baseline path assigned to a package, shared state given one owner | Done; see `Documentation/rlir/inventory.md` |
| P1: 0.1 | Reference environment and `range.c` | Do all five pilot gates pass? |
| P2: Basic services | Local calculations in `resource.c`, parsing in `params.c` and `sysctl.c`, then registration and `notifier.c` | Are invalid input, partial writes, unregister, and concurrent readers specified? |
| P3: Asynchronous work | `task_work.c` and `irq_work.c` transitions, then kthreads, async work, workqueues, and padata | Can each queued item be traced through execution, cancellation, requeue, drain, and CPU offline without duplicate use or premature free? |
| P4: Task lifetime | PID allocation and pre-publication cleanup, then fork, exit, wait, signals, ptrace, credentials, groups, namespaces, and compat paths | Is each reference transfer, publication point, and failure path accounted for? |
| P5: Time and interrupts | Time conversion, clocks and timers, then IRQ, softirq, SMP, CPU hotplug, and stop-machine paths | Are wraparound, in-flight callbacks, IPI completion, and hotplug ordering preserved? |
| P6: Scheduling and waits | Statistics and policy, then run queues, wakeups, balancing, switching, futexes, rseq, and freezing | With existing locks and RCU, do tasks retain unique ownership and make progress without lost wakeups? |
| P7: Synchronization | Locking helpers and slow paths, then individual primitives, RCU callbacks, grace periods, and reader coordination | Does each primitive have an ordering argument and a dependency review covering scheduling, IRQs, preemption, and reclamation? |
| P8: Special execution paths | Entry, context tracking, unwinding, exception tables, panic, low-level printk, and instrumentation | Are section, register, stack, recursion, and instrumentation constraints satisfied for the target? |
| P9: Reconciliation | Reconcile the inventory, parallel work, private headers, tests, adapters, and remaining C providers | Which completion claim in section 1 does the evidence support? |

Three transitions require additional design work before implementation:

1. **Task publication.** Draw the lifecycle from allocation through first run,
   exit, wait, and final release. Mark transfers of PID, credential, namespace,
   file-table, address-space, and cgroup references. A published task cannot be
   destroyed as if initialization had failed before publication.
2. **Scheduling.** Compare pure policy decisions on snapshots only. Never run
   two state-changing selectors on a live run queue. Specify ownership during
   migration between CPUs, preserve the architecture switch interface, and
   assess progress and policy invariants rather than identical execution traces.
3. **Locks and RCU.** Derive requirements from actual callers. Document
   linearization points where applicable, forbidden outcomes, preemption points,
   and wakeup dependencies. Check for indirect recursion through allocation,
   tracing, or logging. Retain the existing provider if the argument is incomplete.

### Parallel work packages

After 0.1, teams may specify these contracts independently. Switch providers only
when the required interfaces are stable. Assign unlisted files during inventory
review rather than treating omission from the roadmap as an exclusion.

| Package | Scope and acceptance focus |
| --- | --- |
| Resource control and isolation | `cgroup/`, user counts, task accounting, audit, capabilities, and seccomp: preserve hierarchical charges, migration rollback, authorization decisions, and audit ordering. |
| Observability | Tracing, events, probes, relay, debugging, coverage, and sanitizers: keep independent diagnostics available while preserving event formats, visibility, and recursion protection. |
| BPF | `bpf/` object lifetimes, maps, verification, and execution: use a versioned compatibility corpus. Unexplained changes in decisions, output, reference release, or charging block selection. |
| Dynamic code | Modules, live patching and updates, symbols, jump labels, static calls, and CFI: preserve load failure cleanup, quiescence before unload, and synchronization during updates. |
| Platform and power | DMA, I/O memory, power management, reboot, kexec, crash handling, and vmcore metadata: separate emulator evidence from claims requiring physical hardware. |
| Build and tests | Generated inputs, embedded configurations and headers, KUnit, torture, and watchdog code: retain an independent oracle while replacing the implementation under test. |

Use 0.2 through 0.5 as provisional review points for P2–P3, P4–P5, P6, and
P7–P8 respectively. Select the next bounded unit based on the preceding review.
Reserve 1.0 for P9 on a published target set, including all enabled parallel
work. Directory completion is a separate claim. Estimate effort from contract,
implementation, review, and blocker costs, not lines translated per day.

## 5. Records, decisions, and recovery

Maintain `Documentation/rlir/manifest.tsv` with one row per unit and target.
Use stable IDs and keep parent-to-child mappings when units split. Store detailed
contracts and evidence indexes alongside the manifest; keep large images and
logs in retrievable artifact storage with digests.

```text
unit_id  parent_id  target_id  baseline_paths  symbols  config_guard
owner  dependencies  state_owner  rust_paths  contract  unsafe_assumptions
evidence  remaining_c  status  blocker  review  rollback_ref
```

The field list wraps here for readability. Use one tab-separated header in the
actual file. Advance a row only when its evidence supports the new state:

| State | Required record |
| --- | --- |
| Inventoried | Baseline paths, configuration guard, owner, and dependencies |
| Specified | Reviewed behavior, state ownership, safety preconditions, and acceptance criteria |
| Selectable | Mutually exclusive providers, build instructions, and a recovery point |
| Accepted | Target-specific link, behavior, safety, and recovery evidence |
| C retired | All dependent targets covered, last recoverable C revision archived, obsolete provider and selector removed |

A blocker can apply at any state. Record the missing capability, responsible
person, and condition for resuming. Report accepted and retired units separately,
with the inventory denominator, unclassified files, remaining C algorithms,
adapters, unresolved assumptions, and target gaps. Do not use Rust line counts
or the number of `unsafe` blocks as completion metrics.

The subsystem owner reviews behavior and downstream effects. A Rust reviewer
checks FFI, initialization, aliasing, and destruction. A concurrency or
architecture reviewer signs off on relevant ordering and generated-code
constraints. The release owner records the decision, limitations, and recovery
instructions. Follow the kernel's [contribution process](Documentation/process/),
including licensing, generated-content disclosure, and human DCO certification.

### Executive secretary

The implementing assistant acts as executive secretary of the RLIR project team.
The role is administrative: it keeps records accurate, complete, and traceable,
and it states gate status as it finds it.

Responsibilities:

- Maintain `manifest.tsv`, `inventory.tsv`, and the target and evidence records;
  run the generators instead of editing their output by hand.
- Draft contracts, review packets, milestone reports, and patch series for the
  responsible humans to act on.
- Report each unit's state, blockers, remaining C, and open assumptions without
  rounding up, and record judgment calls where a boundary was chosen.
- Prepare reproducibility artifacts: configurations, digests, build and boot
  logs, and recovery instructions.

Limits:

- It cannot approve its own unit, close a gate, or confirm a review; those
  remain with the named reviewer or owner.
- It cannot certify the DCO, add a `Signed-off-by`, or send anything to upstream
  on a human's behalf.
- It records dissent and unresolved objections rather than resolving them, and
  it does not edit evidence to match a desired status.
- Where it performed a review itself, the record says so and marks the review as
  pending maintainer confirmation, as in the pilot records today.

Secretary notes live with the artifact they describe, so a reader does not need
the project history to interpret a status row.

**Rollback:** Boot the saved image if the candidate cannot start. Otherwise
rebuild with the smallest affected selector disabled and restore the recorded
configuration. Never swap providers while they own live state. If a target still
requires C, retain its fallback. Before retirement, verify that the archived
revision and required Git objects are retrievable; a shallow checkout alone is
not a recovery plan.

**Baseline changes:** Keep 0.1 pinned. For a later rebase, separate upstream
fixes, semantic changes, and refactoring. Assess fixes against both providers
while they coexist. Update affected contracts and invalidate only evidence whose
inputs or assumptions changed.
