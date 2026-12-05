# SVX Public API Reference

Status: current public contract for SVX 1.2.

## Stable Python API

The following names exported from `svx` are stable:

- registration: `export`, `test`, `list_exports`;
- simulator services: `display`, `delay`, `fork_join`, `fork_join_any`, and
  `fork_join_none`;
- simulator metadata and command-line configuration: `SimulatorInfo`,
  `simulator_info`, and `plusargs`;
- process handles: `ProcessGroup` and `ProcessStatus`, including `status()`,
  `await_()`, `kill()`, and `kill_running()`;
- channels: `Payload`, `Channel`, `channel`, the typed role classes, and their
  corresponding factory functions: `ReqChannel`, `RspChannel`, `MonChannel`,
  `ConfigChannel`, `ReqRspChannel`, `req_channel`, `rsp_channel`, `mon_channel`,
  `config_channel`, and `reqrsp_channel`;
- inheritance lifecycle: `close_instance`;
- explicit generated-contract audit: `validate_generated_contracts` (see
  [generated implementation edits](SVX_GENERATION_WORKFLOW.md#generated-implementation-edits));
- optional call diagnostics: `trace_inheritance_calls` is a context manager;
  detailed call-path collection is off by default. Ordinary errors still retain
  their original cause and the affected object/member boundary;
- inheritance declarations: `Task`, `Function`, `Input`, `Output`, `Inout`,
  `inheritance_parameter`, `inheritance_method`,
  `inheritance_class`, `sv_class_handle`, `virtual_interface_handle`,
  `SVMirror`, `sv_mirror`, and
  `manifest_from_declarations`;
- hierarchical access: `Signal`, `SignalSubscription`, and `declare_signal`;
- runtime and errors: `RuntimeState`, `runtime_state`, the `SVXError` hierarchy,
  `SVXContextError`, `SVXExportError`, `SVXChannelError`, `SVXInheritanceError`,
  `SVXRemoteError`, `SVXSignalError`, `FATAL`, `REPORT`, `set_exception_policy`,
  `get_exception_policy`, and package metadata `__version__`.

Timing, process, channel, and hierarchy operations require an active SVX execution context. Handles
from a stopped session are stale. Typed values cross the boundary only through
public SvTypes descriptors and codecs.
SVX requires SvTypes `>=1.6.0,<2.0.0` and its callable public TypeSpec
normalization/identity APIs. An incomplete dependency is rejected at startup
and declaration/canonical-manifest generation, not diagnosed as an invalid
user annotation merely because a dependency API is missing.
Startup also requires `SvObject.codec_template()` before allocating its session.
This checkout also requires the public SvTypes entry points
`run_with_variable_calls` and `run_with_variable_formals`. Use the matching
editable SvTypes checkout during development; a matching version number alone
does not establish those capabilities. Import errors identify
missing API names and the installation action. Python, SV and `libsvx` must share
the full product version, so rebuild the native library and SV runtime when
upgrading. The [release contract](RELEASE.md) owns current installation,
compatibility and qualification requirements.
The runtime supports one initialized session per simulator process; shutdown is
terminal, not an invitation to call `svx_init()` again.
SVX owns the default codec session used by its channels and inheritance services.
Applications must not close it or clear its registries while the runtime is
ready. Independent application codecs own separate sessions; resetting the
default SvTypes registry is not resetting SVX's active session.
The runtime uses the public `CodecSession(retain_objects=False)` contract so that
its value-graph registry does not keep otherwise unreachable decoded objects alive.
SvTypes 1.6.0 supplies this API. Older builds without it are rejected with an
update instruction.
See [channel object lifetime](#channel-object-lifetime).

`close_instance(instance)` releases an allocated cross-language pair without
requiring application access to generated private object-ID attributes.
`close_instance(object_id=...)` also accepts the existing nonzero unsigned
64-bit integer form. Boolean, zero, negative and oversized IDs are rejected.
For an instance, an existing native binding must refer to that same receiver.
Repeated close is idempotent within an active context; it does not revive an
object or alter its saved identity. Projected fields and retained field views
remain invalid after close, while unprojected Python-local fields remain usable.
Release also removes the receiver's own SvTypes codec-session registration;
it does not close the shared session or remove registrations of other objects.
This operation does not dispose arbitrary native class/VIF handles or RemoteRef
values. User methods named `close` are not replaced by a generated lifecycle
method. Python close uses a nonblocking DPI function bridge, including from
SV function callbacks. Cleanup hooks and their attribute lookup cannot delay,
wait, or start SV processes. Both registries are retired before the SV gateway
reports a cleanup failure and terminates the simulation, even under REPORT.

`ProcessGroup.kill()` requests cooperative cancellation and waits for its children
to finish unwinding before returning. It is idempotent for an already killed group;
`kill_running()` is an alias. A process cannot synchronously kill a group containing
itself. Stopped-session handles fail instead of acting on a new session.
Use `finally` for cleanup and do not swallow the internal cancellation exception.
Dropping a group handle does not cancel its children. The runtime retains their
execution state until they return, and reclaims completed unreferenced groups at
the next fork or shutdown. `svx_shutdown()` first cancels and joins tracked
children, while their cleanup still has access to channels and object registries.
As with `kill()`, a user SV task that does not observe cancellation must return
before shutdown can finish; shutdown cannot forcibly unwind arbitrary Python
or foreign task code. The embedded interpreter is retained until simulator exit.

When SV disables an active DPI task call, object/static inheritance task bridges
propagate the internal cancellation exception rather than wrapping it as a
remote-method failure. Python `finally` blocks still run. An interrupted call
does not copy out `Output`/`Inout` holders, although writes already performed by
the SV method are not rolled back. Nested SV-to-Python task callbacks acknowledge
disable after releasing their execution context and callback frame. A new
ordinary exception raised during cleanup remains an error, not cancellation.
This is distinct from cooperative `kill()`: arbitrary user SV tasks still need
to return or observe cooperative cancellation before `kill()` can finish.

Function callbacks and constructors reject SVX task/wait operations before dispatch.
In a real SV function callback or constructor this includes `svx.delay(0)`,
blocking channel put/get/peek, `fork_join` / `fork_join_any`, and waiting on
a process group. These calls are fatal even if they could finish immediately;
use `try_put_payload` / `try_get_payload` for nonblocking channel access.
`svx.fork_join_none(...)` is different: it schedules detached children without
waiting or advancing the caller. The group handle is available before any
child starts. As in SV, a child becomes runnable when the launching process
blocks or terminates; the child can delay even when launched from a function.
An SV task called from the child runs its statements preceding its first wait
in that branch's scheduling region. A zero delay yields within that region;
it is neither a Python sleep nor an extra yield by the parent.
The launch does not extend the lifetime of the function's formals. Framework
cleanup hooks still cannot start new work. Recompile `svx_pkg` together with
the native runtime to use the nonblocking launch gateway.
Catching your own Python exception and then completing the
callback normally is still allowed. In a task callback, simulation delays
remain available.
Function methods and projected field operations use nonblocking SV function gateways.
Manifest declarations do not statically analyze arbitrary Python method bodies.
Regenerate all bridge artifacts when updating the generator/runtime together.

`REPORT` applies to exported entry functions and process children. Generated
inheritance/constructor failures remain fatal under either exception policy.

`svx._native`, `svx._registry`, raw inheritance bind/call helpers, generated
registration helpers, and names
beginning with an underscore are private runtime ABI and may not be called by
user code.

Generated Python mirrors keep the foreign class method prototype: every
declared `input`, `output`, and `inout` formal remains present and in the same
order. For Python-to-SV calls, inputs accept values or standard SvTypes variables;
output/inout actuals can be standard writable SvTypes variables. SvTypes creates
independent value-direction formals and publishes output/inout values only after
normal return. Foreign-call cancellation or failure does not begin copy-out. The older
`svx.Inout(value)` / `svx.Output()` holders remain entrance adapters to that same
direction path. A function returns its
ordinary Python result; a task returns `None`. Generated SvTypes request and
response records remain private transport implementation details.
See the [SV methods](../tests/integration/checked_sv_directions.sv) and
[Python caller](../tests/integration/checked_sv_directions_entry.py) for a timed
call, observation during the call, cancellation/reentry and collection copy-out.

Passing the same writable variable as both `Ref` and `Inout` does not merge
the two formals. For an initial value of 10, writing 21 through `Ref` changes
the actual immediately; the `Inout` formal still contains 10. Assigning 31
to that formal leaves the actual at 21 until successful return publishes 31.
If the callback raises or the response fails decoding, the actual remains 21.
Two output formals are independent too: the Python caller publishes them in
declaration order, not in order of assignment in the method body. See the
[alias testbench](../tests/integration/alias_commit_tb.sv) and its
[Python counterpart](../tests/integration/alias_commit_entry.py).

Collection arguments accept plain lists/maps or materialized SvTypes
Array/DynArray/Queue/AssocArray descriptors; the latter supply their public
.value snapshot without changing the formal prototype. Automatic collection
coverage is disabled in private generated call records, not in user declarations.
Enum call-record fields also disable automatic coverage and plusarg parsing:
class-owned enum literals are not imported into the record's scope. These
transport-only options do not change the public enum schema or wire encoding.
The checked SvTypes encoding descriptor must remain unchanged by that policy.
Functions without a value result are supported, including virtual void callbacks
with copy-out parameters. They return `None` in Python. A formal named `result`
is an ordinary parameter, not an application-visible return-record slot.
Internal return slots and method-local names avoid declared parameter names
deterministically; users need not rename parameters to accommodate bridge locals.
Field values use normal SvTypes generated object access, including `.value` for scalar
descriptors. Inheritance callbacks must be synchronous ordinary Python
functions; coroutine functions and awaitable results are rejected fatally.

`ref` and `const ref` are under active implementation, not part of the stable
inheritance contract. See [Experimental Python API](#experimental-python-api)
for the supported direction and remaining boundaries.

The concise Python declaration form uses `@svx.inheritance_method` directly:
an unwrapped concrete SvTypes type `T` or `svx.Input[T]` declares `input`; `svx.Output[T]`
and `svx.Inout[T]` declare their respective parameter directions.
while `-> svx.Task`, `-> svx.Function`, or `-> svx.Function[T]` declares task
or function transport and, in the last form, the SvTypes result binding. These
describe the parameter and result contract, not independent Python value types. Each Python
parameter declares its own direction; no annotation changes the direction of a
subsequent parameter. `Output[T]` and `Inout[T]` remain in their declared
position and receive mutable copy-out carriers. The explicit
`parameters=`, `return_type=`, and `timing=` form remains supported, but it
cannot be mixed with the corresponding prototype annotation. This
classification does not apply to `@svx.export` or `@svx.test`: those are
entered through the task-shaped `svx_start` boundary.

When SV invokes an annotated Python method, SvTypes supplies scoped formals
without changing the method's signature or parameter order. Read or write each
formal through `.value`, including ordinary `T`/`Input[T]` parameters. Input
and Inout start as independent copies of their inputs. Output starts with
the SV formal's initial value, not the caller's old value: for example,
`output logic [7:0]` starts at all X. Leaving it untouched still copies
that value back. To use this behavior, regenerate both sides with SvTypes
providing `run_with_variable_formals`. A standalone Python
`svtypes.run_checked` call still starts its own Output unassigned.
Output and Inout publish only on normal return, after all
destinations have been prepared. This also applies to methods with no Ref
parameters, including static and explicit-base callbacks. Declared directions
must match the SV prototype; a `const ref` uses a Ref formal with a readonly
binding. Keeping a Python name for a formal does not keep the formal alive:
after the call, neither that name nor a member view obtained through it can
read or write the expired slot. A detached value snapshot remains usable. Untyped
explicit-manifest implementations without Ref retain their existing value/holder
convention. An explicit `parameters=` declaration containing `ref` or `const ref`
also supplies the checked Python parameter contract, including the other
parameter directions in that method; duplicate annotations are not required.
Runtime declaration loading uses SvTypes type identities, not the optional SV
source parser. Source syntax and native type validation remain generation-time
checks.

For an SV caller, the original SV call expression still determines evaluation
and selection of an Output/Inout destination. Python receives the formal, not
the caller's index expression; SVX does not evaluate that expression again.
The [copyout testbench](../tests/integration/ref_copyout_target_tb.sv) compares
matching SV virtual calls with Python overrides while queues change, dynamic
arrays resize and index variables change. It also checks that disabling a call
does not publish Output and that a subsequent call still works.

Generated Python call forwarders use SvTypes' `checked_call_gateway` within
SVX's scoped generated-library boundary. This preserves the actual variables
until the shared invocation layer applies their Input/Output/Inout contract
once, including calls made from a checked Python callback. User methods remain
checked; the generated marker does not propagate to an overriding user method.
No additional user decorator is needed for this forwarding path.

For static checking, SVX makes these declaration markers transparent:
`Input[T]` is treated as `T`, `Function[T]` as its ordinary result type `T`,
and `Task` as `None`. `Output[T]` and `Inout[T]` are typed carriers whose
`.value` has type `T`, so this concise form remains usable in Pyright and LSPs.

An SV source method marked `"static": true` is exposed as a generated Python
`@staticmethod`. It uses a generated class dispatcher, has no object ID, and
calls the qualified SV static implementation. Static and `virtual` are mutually
exclusive; a Python subclass may shadow the name locally but cannot override
the SV static member across the boundary.

Python-source `"static": true` declarations are accepted as logical manifest
data and require a source `@staticmethod`. Standalone Python-source proxies
generate static function/task bridges with receiver ID 0; importing the generated
Python module registers the declared source methods without constructing an
instance. Generated Python static views use the same class-level dispatcher.
Function callbacks cannot wait; task callbacks retain synchronous SV timing.
Python discovery also accepts `@staticmethod` together with
`@svx.inheritance_method`, in either decorator order. Its actual parameter list
is retained without adding/removing a receiver, including a static parameter
literally named `self`. Static declarations are nonvirtual; a marked
`@classmethod` or pure-virtual static declaration is rejected with the method
context rather than silently omitted.
SV-root alternating projections also declare their Python static source by its
manifest symbol. The first callback resolves that exact source class, never a
dynamic derived receiver; generated modules avoid eagerly importing a source
that itself imports its mirror. Qualified static calls retain class ownership
when an SV or Python child hides the same name. Source-integrated generation
supports qualified Python-root alternating chains and independent per-ancestor
constructor signatures. Natural Python `super().__init__(...)` arguments are
evaluated once and routed before the corresponding SV base construction;
arbitrary lineage shapes and source layouts are not implied.

Foreign class and virtual-interface formals use a concrete
`svtypes.RemoteRef[target]` as the SvTypes type. Add
`handle=svx.sv_class_handle(target, sv_type)` or
`handle=svx.virtual_interface_handle(target, sv_type)` to the explicit
`inheritance_parameter` declaration; a function result uses the corresponding
`return_handle=` on `inheritance_method`. An external class handle is opaque in
Python and can only be retained, passed, or returned. A virtual-interface
handle decodes to its generated restricted view in untyped value-call callbacks.
Annotated callbacks, with or without Ref, use SvTypes carriers and their RemoteRef values, as
described below. Run the manifest/generator
command with `--sv-source` to derive that view's visible signals, tasks, and
functions from the static interface/modport declaration.

Constructor input parameters use the same concrete handle declarations. Generated
SV constructors expose the native class or VIF type; their private request record
contains only RemoteRef values. Factories decode those references before new,
and SV-initiated construction encodes native handles before Python initialization.
VIF arguments reach Python as generated views, including a transport-only view
when no operations were exposed. Nulls retain the ordinary RemoteRef null
representation; unknown or incompatible handles fail rather than constructing
an object with a reinterpreted pointer. Per-ancestor constructor records are
private generated transport, not a user-facing constructor API. Qualified
alternating chains, including Python-root chains, use the integrated source path.

## Channel Object Lifetime

Typed `get`, `peek` and `try_get` use SVX's non-owning SvTypes identity registry.
No additional session argument or manual transaction-release call is required.
Retaining a returned object or a graph edge keeps it live; repeated messages and
`peek` followed by `get` resolve a surviving identity to the same Python instance.
When nothing owns the decoded graph, ordinary Python garbage collection can
reclaim it, including cycles and detached children. No exact collection time is
promised, and object numbers are not reused.

A later complete payload can reconstruct a collected value. A reference-only
payload naming a collected object is rejected as unresolved; code that relies on
such a later reference must retain the object, not only its number. Standard
SvTypes packing supplies a complete graph for each top-level message. Wire
descriptors and checked decoding are unchanged.

This does not release cross-language pairs: the native binding registry owns
their Python companions until explicit `close_instance` or shutdown. It does not
dispose `RemoteRef` targets, change an application-owned SvTypes session or clear
the SV-side registry. Independently created `CodecSession()` instances retain
their existing owning default; applications can explicitly select
`retain_objects=False` for their own outbound value graphs.

The [migration example](../examples/project_migration/scenarios.py) receives
ordinary transactions without manual cleanup and reuses one outbound request.
Its SV adapter retires flat value records explicitly; a graph protocol must
account for nested SV objects as well.

## Simulator Information and Plusargs

`svx.simulator_info()` returns a frozen `SimulatorInfo` object with `product`,
`version`, `argv` (a tuple of original simulator arguments), and `argc`.
The first query calls the C VPI service in `libsvx`; later queries return the
cached object. It does not create a system task or call back into SV.
The runtime must be built with VPI headers. Query it while SVX is loading a
module or executing Python in the simulator; importing `svx` alone is lazy and
does not query VPI. Access from an SVX Python callback is marshalled to the
simulator thread when necessary.

`svx.plusargs` reads this argument snapshot and parses all `+NAME[=VALUE]`
arguments on its first lookup. Both attribute and bracket access return exactly
`str` or `None`; there is no automatic numeric conversion or typed suffix API.

```python
info = svx.simulator_info()
print(info.product, info.version)

raw_count = svx.plusargs.COUNT
count = 100 if raw_count is None else int(raw_count)
text = svx.plusargs['TEXT']
enabled = svx.plusargs.FLAG is not None
assert svx.plusargs.MISSING is None
```

Names are case-sensitive and matched exactly. `+FLAG` and `+FLAG=` both produce
the empty string, not `None`; use `is not None` or `'FLAG' in svx.plusargs` for
presence. Values preserve whitespace, leading zeros, and embedded `=` or `+`.
For repeated names, the first occurrence wins. Brackets also support names that
are not Python identifiers, such as `svx.plusargs['trace.depth']`. Internal Python
attribute names remain accessible through brackets as well. The collection is
read-only; iteration yields names. Neither `sys.argv` nor the SV plusargs system
functions are used, and failed initial queries do not cache an empty result.

## Hierarchical Signal Access

`declare_signal(path, codec)` declares one whole packed HDL object using a
two-state or four-state SvTypes codec. Import the declaration module before
runtime initialization so startup can validate every path, width and type.
`Signal.path` is the declared path; `read()` decodes its current value,
`write(value)` deposits a codec-encoded value, `force(value)` forces it, and
`release()` releases that force. These operations require active context.
The service uses direct C VPI from the existing DPI context, not a system task.

Always release temporary forces in `try/finally`. Shutdown invalidates handles
but does not release those forces. SVX does not maintain nested force stacks
or provide a force context manager; a release follows the HDL object's own
semantics, not restoration of a saved Python value. Use this API for occasional
diagnostics, not bulk sampling. See the [runnable signal example](../examples/hierarchical_signal_access/README.md).

## Signal Subscriptions

`Signal.read()` reads the current HDL value. `Signal.subscribe()` creates an
independent `SignalSubscription`, seeded with the current value, then maintained
by native value-change notifications. No Python callback runs on signal changes.
Both paths decode using the declared SvTypes codec, including X/Z preservation
for `Logic` and X/Z rejection for two-state codecs.

```python
with status.subscribe() as latest:
    initial = latest.read()
    svx.delay(10, "ns")
    observed = latest.read()
```

`latest.path` is the declared path; `latest.read()` returns a newly decoded value
from owned cached data. It does not perform a fresh HDL read or advance time.
The cache is the **latest notified value**, not a clocked snapshot or an event
history. Notifications can lag assignments within the current scheduling region;
intermediate changes may coalesce. Use `Signal.read()` for an immediate read.
A delay of zero is not a general guarantee that NBA and downstream logic settled.

`latest.close()` removes this subscription only and is idempotent. Closed or
shutdown-invalidated subscriptions reject reads with `SVXSignalError`. Use a
`with` block or close explicitly in an active SVX execution context; garbage
collection does not close a subscription. Shutdown removes remaining
subscriptions. These operations retain the normal simulator-context requirement.

Subscriptions suit a small number of frequently inspected, infrequently changing
control/status signals. Each change has callback and copy overhead; subscribing
is not guaranteed to improve performance. Keep intensive sampling in SV.

## Optional Waveform API

The `waveform` module (`svx.waveform`) and `SVXWaveformError` provide optional
simulator-owned recording.
`waveform.capabilities()` returns a `frozenset` containing `string_scopes`,
`dynamic_depth`, `pause_resume`, `switch_file`, `add_scope`, and `finish_restart`
when a compatible bridge and direct hierarchical validation are available;
otherwise it is empty. Import alone does not activate a backend. Runtime
initialization discovers the compiled bridge, not a simulator brand name.

| Call | Behavior |
|---|---|
| `begin(path, *, scopes=[(scope, depth), ...])` | Validate all scopes, then start a fresh selection; requires idle state |
| `pause()` / `resume()` | Suspend/resume recording, not simulation; repeated same-state calls are harmless |
| `add_scope(path, depth=0)` | Add a module scope, without removing previous signals or reconstructing history |
| `switch_file(path)` | Continue the selection in a new file, preserving recording/paused state |
| `flush()` | Flush buffers without ending recording |
| `finish()` | Close all backend outputs and return to idle; idempotent |
| `state()` | Return `waveform.State.IDLE`, `RECORDING`, or `PAUSED` |

Control calls require a simulator-owned task context; function callbacks reject
them. Scope names are runtime strings, depth is a nonnegative signed32 integer:
1 means current scope,2 includes the next level,0 means all descendants. Paths
accept text and `PathLike[str]`; parent directories must exist. Existing and
previously used filenames are rejected. Errors use `SVXWaveformError` or
`SVXContextError`. Capability availability is not proof of every individual
signal's visibility or every internal dumper/disk operation succeeding.

The supplied FSDB wrapper is enabled by the SV preprocessor macro
`SVX_ENABLE_FSDB_WAVEFORM`; it requires an external dumping backend and native
direct VPI support. It is excluded by default. Compile the optional wrapper as
a capability probe before enabling it in a build. The interface owns a global
session; do not mix it with independent SV/Tcl dump control. Finish before
shutdown. See the bilingual [waveform example](../examples/waveform_control/README.md).

## Experimental Python API

`Ref` aliases the public SvTypes ref annotation. Generated SV-to-Python callbacks
and Python-to-SV calls support the synchronous paths described below, including
live access, nested forwarding and cancellation cleanup. Integration uses public
SvTypes storage and argument interfaces, not experimental modules or private
borrow-purpose hooks. The reviewed 40-scenario matrix passes with both default
generation and `--use-type-reference`, including the native paths described
below. Qualification is bounded by the explicit usage contract, not a promise
that every possible type, inheritance and concurrency combination is supported.

Default Ref qualification includes SV calls to Python static function/task
callbacks, with original Ref formals forwarded through the existing typed route
to compatible native SV **instance** methods selected in the same manifest.
Static helpers do not construct the Python source class or invent an instance
receiver. Python-local carriers can also call native SV static methods and
package functions/tasks, using the same scoped slots and Input/Output/Inout
records as instance calls. A whole-container Ref does not require dynamic-element
permission. See the [static/package Python fixture](../tests/integration/ref_static_entry.py)
and [SV testbench](../tests/integration/ref_static_tb.sv).
The generated Python static view of a Python source can also pass local Ref
slots through its SV proxy and back into that Python source. Having no native
SV base body is not the same as an SV pure-virtual member with no implementation.
Both static callbacks and instance virtual-method callbacks can forward their
original Ref slots to compatible SV static methods and package function/task
targets. Generated selectors retain real SV ref formals and invoke the closed
native scope directly; no receiver instance or copied Ref value is introduced.
The static example checks same-actual aliases, mixed Input/Output/Inout, and an
independent SV process observing a write before a target task returns. These
checks cover Ref actuals selected from the originating callback's root graph.

A call may also mix those original slots with newly declared Python-local
SvTypes variables. Only the local variables use scoped native storage; the
original SV formals are passed directly and never copied into temporary slots.
Repeated local actuals share one native slot. The same path serves instance,
static and package function/task targets and preserves ordinary parameter
directions. Native task writes to an original variable remain visible before
return; cancelling the call restores local storage and retires its temporary
slots without waiting for garbage collection.
An Input formal, or an already assigned Output/Inout formal, can also be
forwarded as a nested Ref to its own private variable. Input changes do not
escape to its caller; Output/Inout still publish only at their normal return
boundary. Forwarding does not initialize an unassigned Python-local Output;
an incoming SV Output already has its SV formal's initial value.

The [mixed Ref example](../tests/integration/ref_mixed_roots_entry.py) and
[SV testbench](../tests/integration/ref_mixed_roots_tb.sv) cover Int/String
local aliases, const original slots, local enum/struct, fixed/dynamic arrays,
queues and associative arrays as whole-container Ref. This does not establish
arbitrary mixtures of independently captured dynamic **elements**; their
separate opt-in and implementation boundaries still apply.

For native instance, static and package function/task targets, original callback Ref slots can also be
mixed with mapped fields of other SV objects, including fixed array elements,
struct submembers and whole containers, plus local variables. SVX reuses the
existing typed field binder: it passes each actual native field by reference,
not a temporary value populated by a getter. Multiple owners and repeated
references to the same field preserve aliasing. Calls with no Python-local Ref
actuals do not allocate temporary Ref slots.

See the [foreign-field example](../tests/integration/ref_foreign_fields_entry.py)
and [SV testbench](../tests/integration/ref_foreign_fields_tb.sv). They check
external writes while the task is running, updates visible before native return,
normal directions and cancellation cleanup across all three target kinds.
Static/package targets reuse their lightweight dispatchers and the same typed
Ref core; they do not create an instance of the source class or copy field values.
Dynamic element references use the separate stable-path opt-in below; the
field/element fixtures cover multiple independent stable paths, not arbitrary
container mutation during Ref use.

### Dynamic-Element Ref Permission

References obtained in Python from SV-backed queue, dynamic-array or associative
array elements are **disabled by default**, for both `ref` and `const ref`.
This includes fixed members nested beneath such an element. Ordinary members,
fixed-array elements and whole-container Ref remain available; a whole container
may be resized when none of its elements has an outstanding Ref. Reading or
writing an element's value does not itself require this permission.

The experimental `enable_dynamic_element_refs` entry requires explicit acceptance
of the stability requirement during Python setup:

```python
import svx
import svtypes

svx.enable_dynamic_element_refs(assume_stable=True)

def increment(value: svtypes.Ref[svtypes.Int]):
    value.value += 1

# Inside a checked callback: increment(self.words[0]) is now permitted.
```

The keyword is required and must be exactly `True`. Permission is process-wide
and lasts until interpreter exit; generation does not enable it automatically.
Until every nested or forwarded Ref returns, **all SV and Python processes** must
keep each referenced element's path stable: no deletion, index-shifting insert,
container resize, or replacement of a containing container. Modifying the
element's value is allowed. This is a user promise, not a runtime proof: SVX
cannot reliably detect all structural changes performed by SV code and does not
promise correct identity behavior after a violation. Opt-in does not make
unimplemented Ref combinations supported.

The check applies when SVX obtains an element reference from mapped SV storage
or forwards an explicit external path. A scalar Ref actual already supplied by
SV has no element-origin metadata: SVX cannot distinguish `method(variable)`
from `method(queue[index])` in the SV caller. Those native actuals remain subject
to SV's own reference rules. Pure Python-local SvTypes storage follows SvTypes'
rules, not this SV-storage opt-in.

Default rejection includes the slot or owner/field, path, reason and enabling
call. See the [Python policy example](../tests/integration/ref_dynamic_policy_entry.py)
and [SV testbench](../tests/integration/ref_dynamic_policy_tb.sv) for default
rejection and stable-path opt-in across function/task callbacks.

Ordinary Input/Output/Inout arguments do not require that opt-in. In checked
code, actual expressions follow normal Python evaluation order. Input copies
in at call entry after all actual expressions have finished; an explicit
`.value` expression is already a value and is not reevaluated. It does not
occupy an SV element Ref frame. The SVX backend captures the
addressed destination for Output/Inout and publishes their independent formal
values only on normal return. An index/key is evaluated once; copyout writes
that address, not a retained old element after a container changes. Multiple
ordinary element arguments therefore do not require simultaneous Ref leases.
SVX selects this addressed-copyout behavior through the public SvTypes backend
policy; other backends retain their existing default slot-binding behavior.
It grants no permission to acquire a real dynamic-element Ref.

For an exported SV method such as `virtual function void update(ref int count)`,
the Python override keeps its original parameter position:

```python
def update(self, count: svx.Ref[svtypes.Int]) -> svx.Function:
    count.value += 1
```

The carrier accesses the live SV formal; it is not an input/output snapshot.
`const ref` in the SV declaration makes that storage read-only. Attempting to
write the live SV slot is a simulation fatal, even under `REPORT`. This does
not deep-freeze an object reached through a handle, or change the behavior of
an ordinary Python-owned read-only binding. A Python name cannot extend a
borrow past its callback: keep a value snapshot for later use, not a live
slot. The checked Python convention can also reject storing the carrier.
Function callbacks cannot invoke timing operations.

Function callbacks also exercise live enum, packed/unpacked struct, string,
real/shortreal, container-root and class/interface-handle Ref access. Fixed-array
elements can be forwarded to checked Ref helpers. Two formals bound to the same
actual observe each other's writes immediately; an ordinary nested SV function
can observe those writes before the callback returns. These are not copy-out
updates. The [function type fixture](../tests/integration/ref_function_types_entry.py)
and [testbench](../tests/integration/ref_function_types_tb.sv) cover these cases,
including const write rejection and callback-frame reclamation. Dynamic-element
borrowing from functions uses the explicit stable-path permission above and
the function-only providers described below.
For these RemoteRef carriers, a decoded null handle is a `RemoteRefValue` whose
`object_number` is zero; assigning `None` clears the SV slot but does not change
that read representation.

Freshly generated task callbacks support nested Ref helpers on unpacked-container
elements. Native layouts are discovered from SV declarations or Python methods'
standard SvTypes parameter declarations. The selected SV variable remains the same
while the user keeps its path stable under the explicit permission above.
The index expression is evaluated once, but SVX does not make index evaluation
and native capture atomic. Synchronize other SV/Python processes so they preserve
the path throughout the operation, not merely after a helper has started.
The internal
[nested-binding regression](../tests/integration/ref_nested_binding_tb.sv)
and
[ordered controls](../tests/integration/ref_binding_order_control_tb.sv)
also stress deletion and replacement. Those tests intentionally exceed the
public stability promise; passing them does not make mutation during an element
Ref supported.

The generator registers this method capability with its matching SV services;
this does not replace the explicit dynamic-element permission. See the complete
[SV source](../tests/integration/ref_cli_borrow.sv),
[Python override](../tests/integration/ref_cli_borrow_entry.py) and
[testbench](../tests/integration/ref_cli_borrow_tb.sv).
For a Python-declared task exposed through an SV proxy, see the
[Python class](../tests/integration/ref_python_origin.py) and
[SV caller](../tests/integration/ref_python_origin_tb.sv).
For struct and handle containers, iterating `.value` yields values rather than
new variable aliases. A struct value is an independent field mapping; a handle
value retains the referenced object's identity, including repeated references
and nulls. Read `.value` again to observe later SV changes. Forward an indexed
carrier to an explicitly typed Ref helper when the original element slot must
remain live across a wait. The
[aggregate callback regression](../tests/integration/ref_export_entry.py) and
[SV testbench](../tests/integration/ref_export_tb.sv) exercise both forms,
including internal deletion stress beyond the supported stability promise.
Older manifests without native Ref layout retain their existing fixed-slot
behavior. Instance function callbacks with native Ref layouts can capture one moving
element from an original Ref root or a projected field, including another
owner's field, through synchronous SV function activations. Original Ref roots
remain available during that capture. The
[field example](../tests/integration/ref_function_field_entry.py) and
[testbench](../tests/integration/ref_function_field_tb.sv) exercise same-owner
and foreign-owner fields, scalar and moving original roots, String queue
replacement, native calls, sequential captures and exception cleanup at zero
simulation time. Static function callbacks also retain original Ref formals
while borrowing another object's moving field element, without constructing
an instance of the static source class. The field example verifies scalar and
whole-queue roots with a source constructor that deliberately raises if called.
Instance and static function callbacks without Ref formals also support field
captures, including callbacks with no arguments at all; their ordinary
Input/Output/Inout prototype is unchanged. Repeated borrows of
the same stable path share a native capture until the final borrow retires.
Additional independent stable element paths use the typed native routes under
the explicit stability promise; the first capture remains live until its final
borrow retires. Both callback directions, function/task entries, mixed parameter
directions, nested forwarding, live updates and cancellation have passed the
reviewed scenario qualification in both generation modes.

Native packed index bounds are retained beneath supported unpacked containers;
the SvTypes value contract still uses bit significance, width and shape. Native
ranges with the same wire layout can require distinct SV ref typedefs.
A repeated receiver/method in the same blocking invocation chain is rejected
with the call chain, including chains that mix ordinary and Ref callbacks.
Independent SV execution contexts are tracked separately. This is a
cross-language invocation guard, not a restriction on ordinary Python recursion
or general detection of resource deadlocks. Nested callbacks inherit their
causal caller's context rather than another interleaved SV process's context.
Independent SV processes can therefore call the same receiver and method while
an earlier call waits. Each callback retains its own Ref frame and borrowed
elements; completion need not follow entry order. The
[CLI borrowing testbench](../tests/integration/ref_cli_borrow_tb.sv) includes this
case with concurrent container insertion/deletion and final service cleanup.

Class and VIF handle slots use `Ref[svtypes.RemoteRef[target]]`. Their `.value`
is an immutable `svtypes.RemoteRefValue`; assign another value or `None` to change
the original SV slot. Input handle parameters in these checked callbacks are
independent SvTypes carriers, not legacy untyped view arguments. A generated VIF
view can wrap the handle value explicitly, for example
`svx_vif.my_bus_if.full.Full(handle.value)` after importing that generated module.
The resulting view represents the captured handle value, not a new alias of the
Ref variable slot.

Within a live callback Ref or a projected object field, a path through struct
members and fixed-array slots can be forwarded to a checked Python Ref helper
without copying the slot:

```python
def bump(value: svx.Ref[svtypes.Int]):
    value.value += 1

def update_fixed(self, words: svx.Ref[svtypes.Array[svtypes.Int, 2]]) -> svx.Function:
    bump(words[0])
```

The same helper can receive `self.samples[0]` when `samples` is a projected
fixed-array field. The helper follows the declared fixed slot even if SV reassigns
the array while a task waits. Its lease expires on return, cancellation or backend closure, and
readonly storage remains readonly. Freshly generated task callbacks with no
`ref` / `const ref` formals also support moving projected-field elements. Their
common synchronous frame asks the field's registered owner to retain the actual
SV slot, including when the owner differs from the current receiver:

```python
class PythonOwner(Owner):
    def work(self, mode) -> svx.Task:
        bump(self.values[1])  # values is an exported SV queue field
```

With the current SV and native runtime, `svx_start` exports use the same frame:

```python
@svx.export(name='sample.update')
def update():
    bump(driver.values[1])
```

The export uses SvTypes to bind actuals at calls with declared parameter
directions. It does not opt the whole Python body into `svtypes.run_checked`.
For example, assigning a local carrier to a second name or storing it in a
dictionary is ordinary Python. When a helper needs an actual SV slot, declare
its Ref formal explicitly. Retaining a Python reference does not extend that
formal's lifetime or grant write access to a const actual. Read its value
while the formal is active if the value will be needed later.
`svx_start` still checks runtime readiness and applies its configured
exception policy. An older SV runtime without the new internal startup entry
keeps its legacy startup path; that path does not gain moving-field Ref support.
SV drives this frame directly; C performs readiness checks and applies the
exception policy, without an outer exported-SV startup callback. A private
SV supervisor created during static initialization retires ended field-service
scopes without another SVX call. Cleanup runs when that independent process is
scheduled at the same simulation time, not before the disabling process can
execute its next statement. The supervisor is outside the user's fork tree.
Projected SV tasks, delays, channel operations and group waits run in the
calling SV process's scheduling region. The Python worker waits for the result
without keeping a native activation on the timed SV stack. Forks start real
SV child branches; join waits for all, join_any for the first, and join_none
does not yield. Other native services that require a protected activation use
an independent executor. External `process.kill()` or `disable` stops the
public waiter and requests cancellation; pending work and payload ownership
are retired without undoing completed SV effects. The generated-entry regression
checks `finally`, frame weak references, field leases and concurrent-call isolation.
Queued work cancelled before execution does not run its body. Cancellation also
propagates to nested Python children; ordinary completion does not cancel detached
children. A subsequent `svx_start` waits for already abandoned executor jobs to
finish cleanup before running its entry. This does not add simulation-time polling
or promise interruption of arbitrary Python loops or uncooperative foreign code.
While closing an abandoned frame, nonblocking native cleanup such as
`svx.display()` is serviced on the simulator thread. Its Ref bindings are already
invalid, and a new task/wait operation does not restart execution during cleanup.

No extra Ref parameter is needed. Dynamic field elements still require the
explicit stable-path opt-in above; ordinary fixed fields do not. The field borrow expires at
helper return, cancellation or frame closure without closing the owner itself.
The [owner-field example](../tests/integration/ref_owner_fields_entry.py) and
[testbench](../tests/integration/ref_owner_fields_tb.sv) exercise another owner,
kill/finally, reentry, concurrent calls, nested struct/queue members and
class/interface handle slots. Their additional low-level retained-slot deletion
probes do not extend the supported stable-path contract for Python-obtained
dynamic element Ref. A handle carrier's `.value` remains a
`RemoteRefValue`, not an implicit mirror-object conversion.

Task callbacks with root Ref formals can also borrow owner fields. The typed
task continues to hold its original Ref arguments while the shared field provider
holds each selected member slot. Root-container elements and member-container
elements can therefore be forwarded together while both element paths remain stable.
The [mixed root/member example](../tests/integration/ref_root_owner_fields_entry.py)
and [testbench](../tests/integration/ref_root_owner_fields_tb.sv) cover live updates,
stable element paths, cancellation, reentry and frame reclamation.

Function callbacks use typed, function-only field providers; they do not create
a task or permit timing operations. Fresh generation is required to obtain these
providers and the common callback frame. If a retained
fixed slot contains a queue or aggregate, normal
`.value` operations use the existing typed field channel. Append, insert, pop
and indexed edits are not translated into whole-value copyback. Stable borrowing
of dynamic children requires the explicit stable-path promise and the matching
generated native layout, for either a function or a task callback.

Live scalar/aggregate operations, class/VIF handle replacement, handle collection
paths, and nested callbacks have passed local and native integration tests.
Python-local element borrowing follows the local SvTypes slot identity rules;
it is distinct from the opt-in for mapped SV elements. Generated Python-to-SV
class calls use the public SvTypes `relocated_slot` scoped-storage interface.
It temporarily binds the existing Python variable
to a typed SV slot; repeated actuals and nested forwarding share that slot.
On normal return or cancellation, the latest value is restored to local storage
and the temporary slot is retired. A stable borrow of a Python-local container
element follows that element's original carrier, including after it is moved or
removed from the container. Function, task, static-method, mixed-direction and
external-disable flows have focused tests. Native generated tests cover scalar,
four-state, array/queue/map, enum, unpacked-struct and class/VIF handle values.
Existing SV-backed external slots and their borrowed subelements are not
migrated by this interface; native routes reuse them rather than silently copying.
The public storage contract alone does not qualify every reverse-Ref combination.

SVX imports `relocated_slot` directly from `svtypes`; no experimental storage
module or private borrow-purpose ContextVar is required. Backends distinguish
ordinary value operations from true Ref acquisition using
`current_borrow_purpose()` / `BorrowPurpose`. Temporary value access does not
grant Ref permission. The public `validate_ref_borrow` hook checks forwarded
borrow tokens, and `value_arguments_by_path` selects addressed Output/Inout
copyout without enabling Ref. Storage preparation or cleanup failures retain
their stage, cause and restoration status in `StorageRelocationError` rather
than silently dropping a failed readback or release.

An original SV callback's root Ref parameters have a separate direct route for
calling the same receiver's native base implementations, for example
`super().update(count)` or another exported method visible through that SV
class's declared base lineage.
The original SV activation passes the actual ref formals
into the native operation; it does not migrate them or create temporary values.
Parameter reordering, repeated actuals, mixed directions, nested callbacks and
timed task calls retain their normal SV behavior. This route uses public
SvTypes slot metadata and does not require temporary local-slot relocation. Regenerate
both sides to obtain the paired `ref_root_calls` capability and typed helpers.

A Python Input/Output/Inout formal is a local variable at that call boundary.
Passing it onward to an SV Ref formal aliases this local variable, not the
original caller's actual. The public scoped-storage interface temporarily
gives the local formal its own native slot and restores its latest value on
return or cancellation. Outer Input never copies back; outer Output/Inout
still copy back only on successful return. An Output must have a value before it
is forwarded as a readable or Ref actual; the initial value of a native SV
formal satisfies this requirement. A Ref forwarded through another Ref
continues to alias the original actual instead. The direction-matrix fixture
covers all 16 direction pairs for both functions and timed tasks, including
the distinction between live writes and boundary copyout.

SV member actuals passed into that original callback retain their original
slots, including while the caller replaces or releases its object handle.
Within that callback, Python may also pass a whole projected
member visible to the source callback's SV class, for example
`super().update(self.count)`. The generated binder passes `this.count` directly
as the native actual. Mixed root/member arguments and repeated member aliases
retain native identity, including during task delays and cancellation. Members
on other mapped objects and calls without an enclosing Ref callback use the
typed field routes described below; they are not copied as a fallback. Fixed struct members, including
nested structs, may also be forwarded from the original Ref or a projected
whole field, for example `self.update(packet.header.count)` or
`self.update(self.stored.header.count)`. Their generated selectors bind the
original SV member directly, including aliases and timed calls. This does not
resolve a moving container element by its old index/key. Fixed-array elements,
multidimensional arrays and fixed struct/array combinations use the same route;
an entire fixed-array member or row may also be passed as a Ref actual. Negative
Python indices are normalized by SvTypes before selecting the native element.
Code size follows the type shape rather than the array length. Dynamic-element
forwarding uses the explicit permission and typed native routes described below. The ordinary exporter
still requires explicit metadata for non-zero-based unpacked declarations; this
route does not remove that existing discovery boundary.
Cross-method targets use their own argument names, directions and call records;
they need not have the same number of Ref formals as the source callback.
Function callbacks do not expose task targets, and const roots cannot bind a
writable Ref formal. An explicit ancestor call, such as `Base.update(self, count)`,
selects that ancestor's original implementation even if a descendant overrides
the same name; ordinary `super()` retains the Python method-resolution order.
Python intermediate classes may also introduce new Ref methods: their SV proxy
retains the original actuals while the Python body forwards them to exported SV
ancestor methods. These Python methods have no native implementation of their own.
Original callback Ref actuals can also be forwarded through a generated
`svx_py` instance or static method view back to the Python implementation. This uses the
same typed SV entry as native targets, retaining the original Ref slots;
it does not pretend that the Python class has a native SV base body. Both
function and task entries are covered by the
[proxy Ref example](../tests/integration/ref_static_entry.py), including two
instances of the same Python class, nested Output/Inout boundaries and cancellation.
Instance entries invoke the generated SV proxy's `this.method`, not a nonexistent
native base body. Direct checked Python helper calls remain supported without
an unnecessary SV roundtrip.
The target may be another registered mirror/proxy object, including an unrelated
exported SV class. Its compatible concrete instance Ref method must be present in the
same manifest. For example, `sink.update(packet.count)` retains the source
callback's member slot while executing the native method on `sink`.
An explicit `Base.update(target, count)` still selects Base's original native
implementation on the target, not a same-named derived override. The source
actual's owner does not change when the target receiver changes.
The target must expose the generated typed Ref entry; this does not add method
access to opaque/unmapped handles. Fields exposed by mapped objects, including
supported fixed struct/array subpaths, can
participate alongside a captured moving slot, including fields on multiple
different owners. Multiple stable paths share the typed binder; this does not
permit combining unrelated frames or arbitrary retained captures. Root-captured elements and mapped fields have the
additional mixed/direct routes described below.
Within an owning task callback, an already captured moving element can also be
forwarded directly to an exported SV method. The existing SV holder invokes the
method with its real Ref formal; it does not look up the old index/key or create
a migration slot for that captured variable. The same call may also contain
Python-local Ref actuals, which use scoped native storage migration, and
SV field slots, which remain in their original owner. Ref actuals
can have different declared types. Aliases of a local carrier share its migrated
slot, while aliases of the captured variable keep its original holder:

```python
def edit_held(value: svtypes.Ref[svtypes.Int]):
    sink.edit(value, value)       # Both native Ref formals alias this held slot.
    sink.advance(value, 2)        # A native task may wait while the slot stays live.
```

This route covers mutable and const native calls, including a const captured
actual alongside writable local actuals. Local storage is restored on normal
return, exception or cancellation; cancellation retains actual writes already
made but does not run the native task's remaining body. Ordinary Output/Inout
still publish only when their enclosing call returns normally.
The integration fixture
[captured elements](../tests/integration/ref_lease_native_entry.py) exercises
queue/root and owner-field elements, dynamic-array replacement and associative
key deletion/replacement, mixed Int/String actuals, non-first captured argument
positions, local aliases, Output/Inout, live writes during a task wait and
cancellation. It additionally verifies two field-only SV owner instances,
same-named fields on different instances, repeated field aliases, const-held
with a writable field, and live field changes during a task wait. Owner and
declaration IDs select fields; no field value is copied or migrated.
Fixed struct members and array elements use the same mechanism, including
multidimensional paths and negative-index aliases. Array paths use runtime
indices with declared bounds, not a generated case for every element. This
does not turn an independently retained moving-element token into an index.
An element captured from an original SV Ref root or a mapped object field may also be combined with the
callback's other original Ref formals, their fixed struct/array subpaths,
projected fields and local carriers. For example, the
[root/held fixture](../tests/integration/ref_root_lease_entry.py) forwards a
queue element alongside an Int root, a struct array element, a String root and
a local Int. The generated holder retains those original root formals too;
neither roots nor the captured element migrate into temporary slots. Native
functions and tasks use the same native operation entry, and native writes to
the parent queue do not redirect a captured element after deletion. Pure-virtual
callback sources work without requiring a native base implementation.
Field capture has a typed entry for the originating callback's root signature;
the owner may be the callback receiver or a different mapped object, including
an owner with no Ref methods of its own. Both retain the original roots rather
than copying them into a helper object. The same fixture covers both owners,
live writes and cancellation, including distinct root formals aliasing one SV
variable.
After explicit stable-path opt-in, additional independent elements from the
callback's original Ref containers or mapped owners can share the same native
call. The existing typed binder selects their real SV lvalues by declaration
and path; it does not copy their values into transport slots or create another
holder. This includes associative keys and supported nested struct/array paths.
The stability promise applies through every forwarded Ref call and task wait.
It does not permit independently retained captures from unrelated frames to be
combined, or promise element identity after structural changes.

For functions, fresh native-layout exports also retain a moving root element
inside an ordinary SV function activation. Python helpers stay synchronous and
continue to use `svtypes.Ref[T]` and `.value`; the generated loop does not fork a
holder task or advance simulation time. The captured actual can be forwarded to
another typed Python helper or a native SV function, including aliases, original
root formals and scoped Python-local actuals. Exceptions release the active
capture before a later capture in the same callback; writes already made remain
visible. Timing operations are still prohibited.
See the [function source](../tests/integration/ref_function_lease.sv),
[Python overrides](../tests/integration/ref_function_lease_entry.py) and
[native testbench](../tests/integration/ref_function_lease_tb.sv).
Queue value replacement is emitted using unpacked concatenation to construct a
fresh queue. The fixture strictly checks that later writes to a captured String
element do not change the new queue, and includes pure SV assignment baselines.
This avoids relying on plain temporary-queue assignment to retain outdated
element references. Instance functions with native Ref formals also support captures of
their own or another owner's moving field elements after explicit opt-in, using typed function-only
providers and the original receiver's root routes. See the
[field testbench](../tests/integration/ref_function_field_tb.sv).
Function callbacks without Ref formals use the same function-only provider;
they do not acquire a hidden Ref parameter, task or timing wait. The field
fixture covers instance/static callbacks, Int/String elements, fixed fields,
ordinary value directions and repeated same-path actuals. Additional independent
stable-path Ref actuals reuse the typed binder instead of acquiring simultaneous
function captures. The fixture also covers cross-owner and deep struct/array
paths, nested helper forwarding, Input temporary reads before differently typed
Ref arguments, mixed Output/Inout, live SV writes during a task wait and disable
followed by a fresh call. Function parts remain zero-time. Unsupported capture
combinations report an error rather than silently copying a value; arbitrary
simultaneously retained function captures are not a supported contract.
The field fixture also forwards independent elements through two distinct
generated Python instance views, including task cancellation with no Output/Inout
copyout. The [type fixture](../tests/integration/ref_function_types_entry.py)
combines enum, packed/unpacked struct, real/shortreal and class/VIF handle elements,
including class-first and VIF-first keyword argument evaluation.
Fixed class/VIF handle array elements retain their native endpoint metadata too,
whether selected from an original Ref formal or a mapped object field. Native
replacement, null assignment and same-element const aliases affect the original
SV variables, not copied handle slots.
Packed structs support whole-variable native Ref. Their packed members and bit
slices are not independent native SV Ref actuals; ordinary member access and
value-direction arguments are unaffected.

Mapped SV fields and their supported fixed subpaths can also be passed to native
Ref methods without a captured moving slot or a Ref parameter on the enclosing
callback. For example, with mapped `sink`, `first_owner` and `second_owner`:

```python
seen = sink.observe_update(first_owner.packet.samples[2], second_owner.grid[1][2])
scratch = svtypes.Int(5)
sink.advance_mix(first_owner.count, scratch, second_owner.label, 2)
```

Pass the field carrier, not its `.value` snapshot. Fields keep their SV storage;
`scratch` uses scoped native storage and is restored on return or cancellation.
The first call may run in an SV function callback without advancing time. The
second is a task call and requires a task-capable context. Function callbacks
with concrete generated targets but without Ref formals use the same checked
body execution as Ref callbacks, so their internal fixed-element arguments
obtain stable borrows. Direct field
calls preserve receiver/method identity across the shared runtime entry: legal
nested calls remain distinct, while recursive blocking cycles are rejected.
Pure-virtual source callbacks can forward their original Ref parameters to
concrete methods visible through the declared SV lineage. They do not acquire a base implementation
of their own: calling `super()` for that pure method reports a pure-virtual
native-base error before any temporary Ref allocation.
Within a derived callback, both inherited whole fields and fields newly declared
by that derived SV class can bind an inherited method's Ref formal. Source-frame
field identities select the actual, rather than the target method's field list.
Native member lookup retains the visible derived declaration; a hidden base
field identity is not redirected to a same-named derived slot. The integration
fixture covers a four-level alternating chain, including Python-introduced
function/task forwarding and cancellation; other lineage combinations still
require qualification.
An inherited callback uses the field universe of the generated SV bridge that
receives it, rather than only the ancestor that declared its signature. Thus a
Python override of an inherited callback may forward the bridge's derived-only
fields and fixed array elements to SV Ref methods. The method's parameter order,
types and explicit ancestor implementation do not change. This is a generated
boundary view, not runtime reflection over arbitrary, unexported descendants.
The root-route integration fixture verifies function/task forwarding, external
writes during a task wait and cancellation without copyout or retained frames.

The integration example [Ref through an alternating chain](../tests/integration/ref_alternating_entry.py)
uses `A(SV) -> B(Python) -> C(SV) -> D(Python)` with ordinary synchronous
functions/tasks and `super()`. Its [SV source](../tests/integration/ref_alternating.sv)
and [consumer](../tests/integration/ref_alternating_tb.sv) verify scalar, queue
and class-handle Ref actuals, each layer's fields, mixed Input/Output/Inout/Ref,
writes during task waits and cancellation. Mixed-direction tasks keep Ref live
while Output/Inout publish only on return. The Inout formal retains its
entry-time copy even if the caller writes the actual during the wait. A/B/C fields
remain SV-backed; D-only fields remain Python-local after normal return and
cancellation. The D-local native-Ref path uses the public SvTypes
`relocated_slot` interface described above.
This fixture qualifies the shown types, directions and membership paths, not all possible
alternating-lineage signatures or independent child-slot combinations.

`publish_object` (`publish_object(name, instance)`) explicitly hands an already-bound live
cross-language object to an SV consumer using `SVX_GET_OBJECT`. It does not
publish arbitrary Python objects, transfer ownership, or provide reflective
lookup. This handoff API is experimental, not part of the stable Python API.

All names in `svx.__all__` are classified in the stable or experimental sections
above. An importable name in another module is not thereby a public application
API; private generated/native bridges remain private.

## Stable CLI

All subcommands accept --config FILE and --config-parser PYTHON together. The
trusted parser defines svx_args(config_path: pathlib.Path, argv: list[str]) and
returns a sequence of argument strings for that subcommand. All tokens after
the --config-parser script path are passed only to the parser; direct SVX
options and --config files must precede that boundary. See
[Project Configuration Adapters](SVX_GENERATION_WORKFLOW.md#project-configuration-adapters)
for ordered composition, explicit-option precedence and path handling.

Expected SVX declaration and filesystem errors are printed to stderr with a
nonzero exit status (2). Place `--debug` before the subcommand to retain their
Python traceback, for example `svx --debug inheritance-gen ...`. Unexpected
implementation exceptions are not suppressed.

- `svx share`, `svx native-source`, `svx sv-files`, `svx libs`, and
  `svx compile-flags` locate installed build inputs.
- `svx compile-config` inspects original filelists or an exported compiler argv
  without executing the build. Both inheritance commands accept `--sv-filelist`,
  `--sv-relative-filelist`, `--sv-build-directory` and `--sv-build-command`.
  Imported configuration and original input files participate in freshness
  checks. See [build input import](SVX_BUILD_INPUTS.md) for path conventions,
  precedence, supported options, implicit libraries and explicit rejections.
- `svx svtypes-gen` generates SystemVerilog declarations and optional typed
  channel helpers from SvTypes modules. With `--out`, byte-identical output
  preserves its existing timestamp instead of triggering downstream rebuilds.
  `--use-type-reference` enables SystemVerilog `type(expression)` references;
  the default does not emit them. The same option is available for `svx export`
  and `svx inheritance-gen`.
- `svx inspect` lists preprocessed SV declarations and lexical owners from the
  same original build inputs. `--kind` and `--name` filter the display; `--json`
  includes locations, compilation units and current export-availability reasons.
  It writes no generated files and does not elaborate instances. Scope eligibility
  is not semantic type/signature qualification. See the
  [generation workflow](SVX_GENERATION_WORKFLOW.md#direct-sv-export) for the inventory
  contract and unfinished owner-bound scopes.
- `svx export` discovers selected SV package or compilation-unit classes and generates their Python
  mirrors and SV bridges in one dedicated `--out` directory. `--class` and
  `--package` select targets; `--recursive-packages`, `--exclude-class`,
  `--member` and `--exclude-member` control selection. `--check` verifies both
  discovery and generation. See [Direct SV Export](SVX_GENERATION_WORKFLOW.md#direct-sv-export)
  for ownership/import semantics, output paths and current type/scope limits.
  The default pipeline passes the discovered manifest in memory directly to
  generation, without discovery provenance or compatibility artifact reports.
  `--audit` enables those records; `--incremental` implicitly enables that
  workflow. Required type checks and output ownership protection remain enabled
  in either mode; output-hash manual-edit protection requires `--protect-generated`
  or the audited workflow.
  `--type` selects named value typedefs as public SvTypes declarations;
  `--exclude-type` excludes optional value targets. Package selection includes
  owned classes, supported value typedefs and parameter/localparam snapshots.
  `--constant` selects these compile-time constants independently;
  ordinary class declarations retain their nesting, for example
  --constant 'pkg::Limits::*' publishes svx_mirror.pkg.Limits.WIDTH. Constants-only
  owners are namespaces; selected mirrors receive those attributes directly.
  Package class templates use complete SV defaults or existing closed typedef
  aliases; inherited constants can be selected through derived names. Necessary
  specialized value types are discovered for classes and package functions alike.
  `--exclude-constant` excludes snapshots. Required signature/constant value types are
  discovered automatically, not duplicated in Python by the user.
  `--callable` selects package functions/tasks; `--exclude-callable` excludes them.
  Package selection includes owned functions/tasks. Generated Python functions
  preserve all formal positions and use the existing output/inout holders.
  Package-owned nested classes accept full names such as pkg::Outer::Inner and
  publish the same type object at svx_mirror.pkg.Outer.Inner. An unselected
  lexical owner is a namespace, not another constructor target. Public nested
  value typedefs likewise accept --type pkg::Outer::Packet and publish
  svx_mirror.pkg.Outer.Packet as a real SvTypes declaration; see the workflow
  for supported layouts and unfinished non-package instance bindings.
  Native class handles also work for compilation-unit/module/interface/program/
  generate-owned API classes, retaining concrete-owner identity without making
  referenced classes export targets. See
  [source-owner handles](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#native-source-owners)
  for the qualified constructor/member/container/callback scope and remaining gaps.
  Distinct native handle targets retain separate adapters and collection bindings
  even when package/class spellings would collide after underscore flattening.
  Source-owner VIF constructor/field/method bindings reuse shared typed endpoints
  across owners. Signal access remains restricted by the declared modport;
  supported structural typedefs in VIF members resolve from the native source
  scope without additional declaration metadata, including callable-only exports.
  Supported VIF signal and operation types, including when source integration
  is required, are defined in
  [owner-local VIFs](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#owner-local-virtual-interfaces).
  `--sv-elaboration packages` skips design-instance elaboration and DUT-only
  hierarchy-instantiation library requests while retaining explicit source
  preprocessing and package/VIF dependencies. Default all is unchanged.
  `--exclude-source FILE` removes an exact explicit parse root, preserving the
  original build recipe and retained source order. Shared compilation units reject
  removal; include/library dependencies are not disabled. `compile-config` reports
  `excluded_parse_inputs`. See the workflow for path and freshness rules.
  `--integrated` emits original source copies and the existing bridges instead
  of mirrors.sv. Single/shared-unit inputs use sv/source.sv; independent direct
  SV inputs use ordered sv/units/*.sv replacements. The artifact describes
  source_replacements and systemverilog_compile_order. Preserve original unit
  boundaries and replace, rather than also compile, the original inputs.
  Package-owned direct SV runtime bindings provide svx_exports_pkg::initialize(); call it after svx_init
  and before loading/starting Python to explicitly register generated bindings.
  See the workflow for the supported lineage layouts.
  `--incremental` reuses a complete unchanged direct-SV export after source,
  include/library choice, framework and output verification. `--refresh-cache`
  requires --incremental and forces the full operation. `--check` does not write
  cache data. Changed dependencies still rerun the full frontend; see the
  workflow for eligibility and invalidation details.
  `--timings` prints optional inclusive phase and total wall times, including
  discovery, parsing and generation. It also works with --check and --incremental;
  it does not change generated artifacts or reuse eligibility. See the
  [timing report](SVX_GENERATION_WORKFLOW.md#export-timing-report) for interpretation.
  Compilation-unit values accept --type/--constant '$unit::*', bare unique names,
  or owner-qualified selectors such as '$unit[1]::Mode'. They publish at
  svx_mirror_unit.unit_<index>, not a fabricated native SV package. See
  [Compilation-Unit Values](SVX_GENERATION_WORKFLOW.md#compilation-unit-values)
  for scope metadata, source grouping and current owner-local runtime limits.
  Compilation-unit classes, including nested classes, accept --class Outer::Inner
  or indexed '$unit[1]::Outer::Inner'. export automatically emits original source
  replacements and one svx_exports startup module; call its initialize method
  after svx_init. Python types live at svx_mirror_unit.unit_1.Outer.Inner.
  Instance classes accept concrete paths such as --class tb.agent.Driver or
  --class 'tb.lanes[1].agent.Driver'; unique short names, patterns and exclusions
  use the same source-driven discovery. Original build top selection is reused.
  Python types publish at svx_mirror_instance.tb.agent.classes.Driver. See
  [Instance-Owned Classes](SVX_GENERATION_WORKFLOW.md#instance-owned-classes)
  for source replacements, initialization, performance and remaining boundaries.
  Root and class-owned enum/struct dependencies can be transported by classes in their own unit;
  package/cross-unit access and specialization-aware nominal layouts remain separate
  restrictions. See [Compilation-Unit Classes](SVX_GENERATION_WORKFLOW.md#compilation-unit-classes).
- `svx inheritance-gen` validates a manifest and generates Python mirrors,
  SystemVerilog mirrors, and an optional compatibility artifact manifest.
  `--check` verifies that all three requested output groups are current.
  `--sv-source` scans interface declarations for restricted VIF views.
  `--sv-integrated-dir DIR` emits source replacements in place of supplied
  originals; it is mutually exclusive with `--sv-out`, `--sv-output-dir` and `--sv-stage-dir`.
  `--sv-output-dir DIR` emits editable roots, support includes and a relative
  `sources.f`; compile that list with `-F`. `--sv-out` retains single-text output.
  `--protect-generated` opts into output-hash snapshots and manual-edit protection;
  artifact auditing also enables it. `--overwrite-generated` bypasses this
  optional protection, including an unreadable snapshot. Default generation does
  not read/write hash baselines and replaces files that it owns; non-generated
  files, input paths and unrelated files remain protected.
  Direct SV inputs may retain independent units. Supported alternating chains
  use --sv-compilation-unit when the original build actually shares one unit.
  See [Generation And Incremental Builds](SVX_GENERATION_WORKFLOW.md)
  for refresh order, input evidence, ownership, unchanged-output handling and recovery.
- `svx inheritance-migrate` converts the supported legacy manifest to the
  declarative schema without evaluating source expressions.
- `svx inheritance-manifest` normalizes decorated Python classes and versioned
  SV declaration metadata or direct `--sv-class`/`--sv-package` selectors to the
  sole inheritance manifest schema. `--class`/`--package` are aliases, with the
  same filters as export. `--check` rejects a stale output.

## Callback Integration Generator

`svx.callbacks.Callback(name, timing)` and
`svx.callbacks.CallbackAdapter(class_id, callbacks)` are public extension
interfaces for callback-only integrations with an existing SV framework.
`timing` is explicitly `"function"` or `"task"`; this form declares a
synchronous Python instance method with only `self` and no transported result.
For a typed value callback, use `Callback.from_method(Source.method)` with
a concrete instance method declared by `@svx.inheritance_method`. It uses the
same SvTypes argument, result, and copy-out contract as inheritance methods.
Typed callback adapters do not support Ref parameters or handle transport.
The companion constructor takes no user arguments; field projection and
cross-language inheritance remain separate from this interface.

An adapter can also declare `services=("name", ...)` for nonblocking
Python-to-SV operations on the same companion. Each service has no user
arguments or returned value. The renderer emits a service-provider interface
with an SV function for each name; the provider returns success or an error
message to the bridge. Pass the provider as the second argument of the
generated constructor and call `CallbackAdapter.call_service(self, "name")`
from the bound Python instance. The compiled service shape is checked along
with the callback shape. Adapters without services keep their original
constructor and generated contract.

For a native function taking or returning values, supply
`typed_services=(Callback.from_method(NativeSignatures.method), ...)`.
These annotated methods declare the interface only; the SV provider implements
their prototypes. Call `CallbackAdapter.call_service(self, "method", arg=value)`
with named arguments and consume its return value. Output and Inout use the
same SvTypes copy-out behavior as other SVX calls. Typed services do not accept
task, Ref or handle signatures.

Call `adapter.register_type(Source)` while loading the Python module, and
`adapter.render_sv("SourceCallbacks")` at generation time. The latter emits a
class inside the consumer's chosen package, which must import `svx_pkg`.
For typed callbacks, also import `svtypes_pkg`. Render each typed callback
shape at most once per package; reuse that adapter for matching companions.
Construct it with `new()` from an SV function, then call its declared methods.
For runtime-selected implementations, `new(python_class_id)` selects another
registered adapter with exactly the same ordered callbacks, including timings
and typed signatures.
An unknown class or incompatible callback contract fails before construction.
Both forms use the same SVX object factory, binding and callback dispatch;
the runtime selector does not introduce a second instance lifecycle.
The emitted code alone owns object registration, call framing, DPI calls
and construction rollback; consumers must not copy or edit that private glue.
Generation is deterministic for the same adapter declaration and class name.
For a reusable framework bridge, `adapter.profile_id` identifies its ordered
callback and service shape independently of companion class IDs.
`adapter.render_sv(..., service_interface="ExistingInterface")` reuses an SV
service provider interface with matching methods.
`callback.render_sv_override("endpoint")` emits a typed SV virtual override:
it uses the original superclass implementation until its adapter member is
bound, then forwards calls through that member. The native compiler checks
the override against the superclass prototype.

The original Python class is not modified or replaced. Its instance is bound
before `__init__` runs and is retained until SVX shutdown. Construction and
function callbacks reject blocking operations; task callbacks use normal SVX
timing and cancellation. Python exceptions follow the normal fatal SVX policy.
Initialize/load SVX before constructing adapters, and shut it down after the
host framework completes. This interface does not replace the host's factory,
scheduler, phase system or objection policy.

## Stable SystemVerilog API

User code imports `svx_pkg` and uses `svx_init`,
`svx_init_with_signal_declarations`, `svx_load`, `svx_start`, `svx_run_test`,
and `svx_shutdown`. Channel byte helpers and generated typed helpers are also
stable.

The `svx_inheritance_registry`, dispatcher/factory interfaces, DPI
imports/exports other than the explicitly listed payload API, and generated
adapter registration/dispatch entry points are implementation ABI.
They are public only to generated SVX code and must not be called directly by
application code. The stable low-level `svx_channel_*_payload` tasks are an
untyped SV channel API; application code normally uses byte or generated typed
helpers instead.

The stable channel application entry points are:

- `svx_channel_put_payload`, `svx_channel_get_payload`,
  `svx_channel_peek_payload`, `svx_channel_try_put_payload`, and
  `svx_channel_try_get_payload`;
- `svx_channel_put_bytes`, `svx_channel_put_byte_queue`,
  `svx_channel_try_put_bytes`, and `svx_channel_try_put_byte_queue`;
- `svx_payload_from_bytes`, `svx_payload_from_byte_queue`, and
  `svx_payload_to_byte_queue`;
- raw payload allocation/access: `svx_payload_create`, `svx_payload_push_byte`,
  `svx_payload_size`, `svx_payload_get_byte`, and `svx_payload_destroy`;
- raw payload metadata: `svx_payload_kind`, `svx_payload_type_name`,
  `svx_payload_content_type`, `svx_payload_unified_type_name`,
  `svx_payload_encoding_fingerprint`, `svx_payload_binary_format_version`, and
  `svx_payload_set_encoding_descriptor`.

Generated typed channel helpers (`svx_put_<Type>`, `svx_get_<Type>`, and
`svx_try_get_<Type>`) are stable application adapters. Their internal validation
helpers, channel registry/classes, cancellation-aware DPI variants, process
manager/enums, field envelopes, raw inheritance create/invoke/release gateways,
and all remaining package implementation symbols are private. Resource-limit
constants describe fixed runtime limits, not per-user configuration controls.

The complete support-package declaration inventory below is checked against
the package syntax. A private symbol does not become supported merely because
it can be imported from `svx_pkg`.

`SVX_GET_OBJECT` is experimental and paired with `publish_object`.
`SVX_PY_PROXY` is a source-discovery marker with no runtime expansion; it is
not an executable proxy or a standalone generated-code replacement. Its use
must follow the supported staged-generation workflow. Include guards are not
application interfaces; `svx_signal.sv` is a compatibility include with no
signal dispatcher.

For a Python-owned constructible root, the generated public package also exposes
`<Class>Factory#(Implementation)`. Application startup constructs one instance
after `svx_init()` and before Python constructs the paired object. The selected
SV class extends the generated Proxy and provides `new(object_id, ...arguments)`:
the opaque ID is forwarded to `super.new`, not allocated or bound by application
code. The generated factory handles typed request decoding and registry setup.
Select one implementation for each Python root per run. `<Class>Factory` is a
reserved helper name in that generated package; conflicting projected names
are rejected. This public implementation-selection helper is distinct from
the private `svx_factory` interface and registry operations.

## Compatibility

SVX 1.x accepts inheritance manifest major 2, generator ABI 2, and generated
artifact manifest major 1. Initialization rejects incompatible
Python/native/SystemVerilog product or runtime ABI, SvTypes major and missing
required public capabilities. Manifest consumers check their schema and generator
ABI. Typed channels retain checked SvTypes decoding and descriptor compatibility.

Default bootstrap startup imports generated declarations without reading an
artifact inventory or checking generated-file hashes. Generated call codecs do
not compare descriptor snapshots on import or on each call, including exported
constants. `validate_generated_contracts()` explicitly loads `svx_audits` snapshots
for the imported generated modules and audits their codecs. The legacy artifact-manifest loader
also performs its inventory validation. These optional checks are not guarantees
of the default startup path. See [generated implementation edits](SVX_GENERATION_WORKFLOW.md#generated-implementation-edits).

Internal Python/SV call records disable randomization, automatic coverage,
plusarg handling and dumping. Generated Python mirror fields disable automatic
coverage; this does not change user-authored SvTypes declarations or explicitly
declared covergroups. Argument directions, Ref rules and wire decoding remain
core semantics, not optional diagnostics.

The current function/task gateway implementation uses runtime ABI 3. Upgrade
the native library and SV support files together and regenerate bridge artifacts;
ABI 1 native libraries and compatibility artifacts are rejected at initialization.

The generated artifact manifest keeps `classes` as the explicitly requested
target IDs. Its `generated_types` table also includes actual ancestor bridge
types needed by those targets, with their public Python/SV qualified names.
Callable and constructor records cover lineage declarations, and `types`
includes field codecs as well as argument/result codecs for startup validation.
This metadata coverage does not generate user ancestor classes or change the
target list. Request/response record names and return slots remain private ABI;
applications return ordinary Python values rather than constructing records.

For an unpacked SV struct, a checked Python caller receives a detached field
mapping, not a variable carrier. For example, `packet = owner.copy_packet()`
followed by `packet["tag"] = 29` does not modify `owner.packet`. Pass the
mapping (or a declared struct variable) as an input to an SV method to copy
its value. A class handle inside the struct retains its object identity.
In contrast, `owner.packet.tag.value = 29` writes the live SV field. When
replacing a field containing handles, an invalid object number is an error,
not a null assignment; validation precedes replacement of that field.

Raw payload APIs are untyped integration facilities. They do not define the
wire contract of typed channels, inheritance calls, or hierarchical access.

## Support-Package Declaration Inventory

SV visibility does not imply a supported application interface. Members of
private classes inherit their private classification.

### Package Declarations

| Classification | Group | Symbols |
|---|---|---|
| Stable | Lifecycle | `svx_init`, `svx_init_with_signal_declarations`, `svx_load`, `svx_start`, `svx_run_test`, `svx_shutdown` |
| Stable | Raw channels | `svx_channel_put_payload`, `svx_channel_get_payload`, `svx_channel_peek_payload`, `svx_channel_try_put_payload`, `svx_channel_try_get_payload`, `svx_channel_put_bytes`, `svx_channel_put_byte_queue`, `svx_channel_try_put_bytes`, `svx_channel_try_put_byte_queue` |
| Stable | Payload conversion | `svx_payload_from_bytes`, `svx_payload_from_byte_queue`, `svx_payload_to_byte_queue` |
| Stable | Payload allocation and access | `svx_payload_create`, `svx_payload_push_byte`, `svx_payload_size`, `svx_payload_get_byte`, `svx_payload_destroy` |
| Stable | Payload metadata | `svx_payload_kind`, `svx_payload_type_name`, `svx_payload_content_type`, `svx_payload_unified_type_name`, `svx_payload_encoding_fingerprint`, `svx_payload_binary_format_version`, `svx_payload_set_encoding_descriptor` |
| Fixed Limit | Resource bounds | `SVX_MAX_FORK_NUM`, `SVX_CHANNEL_CAPACITY`, `SVX_MAX_PAYLOAD_BYTES` |
| Private | Runtime metadata | `SVX_SV_RUNTIME_ABI_VERSION`, `SVX_SV_PRODUCT_VERSION` |
| Private | Runtime DPI imports | `svx_runtime_init`, `svx_runtime_init_with_signal_declarations`, `svx_runtime_load`, `svx_runtime_start`, `svx_runtime_shutdown`, `svx_runtime_abi_version`, `svx_runtime_state_name` |
| Private | Process types | `svx_process_manager`, `svx_proc_man`, `e_proc_state`, `e_svx_fork_join_type`, `e_svx_time_unit` |
| Private | Process implementation | `svx_process__exec`, `svx_process__set_svobj_idx`, `set_proc_index`, `start_process`, `proc_status_svx`, `kill_proc_svx`, `request_cancel_proc_svx`, `await_proc_svx`, `delay_svx`, `fork_svx`, `_svx__fork_none_svx`, `_svx__detached_start`, `_svx__process_begin` |
| Private | Protected execution | `_svx__execution`, `_svx__execution_job`, `_svx__execution_ownership`, `_svx__process_chain`, `_svx__execution_enter`, `_svx__execution_leave`, `_svx__process_cancel_unstarted`, `_svx__ref_execute_native`, `_svx__ref_step_native` |
| Private | Enum members | `FINISHED`, `RUNNING`, `WAITING`, `SUSPENDED`, `KILLED`, `NOT_CREATED`, `REMOVED`, `FORK_JOIN`, `FORK_JOIN_ANY`, `FORK_JOIN_NONE`, `SVX_TIME_S`, `SVX_TIME_MS`, `SVX_TIME_US`, `SVX_TIME_NS`, `SVX_TIME_PS`, `SVX_TIME_FS` |
| Private | Channel storage and cancellation | `svx_channel`, `svx_channel_registry`, `svx_channel_put_payload_cancelable`, `svx_channel_get_payload_cancelable`, `svx_channel_peek_payload_cancelable` |
| Private | Generated payload validation | `svx_require_svtypes_payload`, `svx_require_svtypes_wire_payload`, `svx_payload_to_checked_byte_queue`, `svx_require_unpacked_all` |
| Private | Object and session interfaces | `svx_dispatchable`, `svx_function_dispatchable`, `svx_static_function_dispatchable`, `svx_static_dispatchable`, `svx_factory`, `svx_external_handle`, `svx_session_resource`, `svx_owner_initializer` |
| Private | Generated handle codec adapters | `_svx__handle_codec`, `_svx__handle_codec_adapter` |
| Private | Object registries | `svx_object_id_allocator`, `svx_external_handle_registry`, `svx_inheritance_registry` |
| Private | Typed class reference adapters | `svx_class_reference`, `svx_class_reference_endpoint` |
| Private | Callback execution isolation | `svx_callback_contexts`, `svx_inheritance_context_id`, `_svx__python_callback_depth` |
| Private | Ref callback frames and invocation supervision | `svx_ref_begin`, `svx_ref_step`, `svx_ref_step_task`, `svx_ref_close`, `_svx__ref_retire`, `_svx__projected_target`, `_svx__delay_arguments`, `_svx__task_failure`, `_svx__mailbox_arguments`, `_svx__mailbox_commit`, `_svx__mailbox_call`, `_svx__group_arguments`, `_svx__wait_members`, `_svx__invocation`, `_svx__ref_cancel_call`, `_svx__export_invocation`, `_svx__run_export`, `_svx__runtime_start_ready`, `_svx__runtime_start_error` |
| Private | Staged construction context | `svx_construction_frame`, `svx_construction_context`, `svx_constructor_ids`, `svx_constructor_cache`, `svx_constructor_cache_registry` |
| Private | Field envelopes | `svx_field_operation`, `svx_field_take_u32`, `svx_field_take_bytes`, `svx_field_operation_unpack` |
| Private | Ref services | `_svx__ref_service_request`, `_svx__ref_service_context`, `_svx__ref_service_endpoint`, `_svx__ref_service_leases`, `_svx__ref_task_state`, `_svx__ref_function_state`, `_svx__ref_session`, `_svx__ref_function`, `_svx__ref_lease`, `_svx__ref_scalar`, `_svx__ref_field_owner`, `_svx__ref_task_pump` |
| Private | Native Ref actual storage | `_svx__ref_slot`, `_svx__typed_ref_slot`, `_svx__ref_slot_factory`, `_svx__typed_ref_factory`, `_svx__ref_slot_store`, `_svx__ref_slot_service` |
| Private | Single-Ref binding | `_svx__ref_single_slots`, `_svx__ref_single_function`, `_svx__ref_single_task`, `_svx__const_ref_single_function`, `_svx__const_ref_single_task`, `_svx__ref_single_factory` |
| Private | Primitive sequence Ref operations | `_svx__ref_sequence`, `_svx__ref_queue_storage`, `_svx__ref_array_storage` |
| Private | Typed native Ref invocation | `_svx__ref_value_call`, `_svx__const_ref_value_call`, `_svx__ref_native_call`, `_svx__ref_native_factory`, `_svx__ref_native_calls`, `_svx__ref_path_bytes`, `_svx__ref_lookup_receiver`, `_svx__ref_decode_call`, `_svx__ref_invoke_lease` |
| Private | Object dispatch and lifecycle | `svx_create_object`, `svx_create_object_function`, `svx_invoke_object`, `svx_invoke_object_function`, `svx_invoke_static`, `svx_invoke_static_function`, `svx_release_object`, `svx_release_object_function`, `svx_publish_object`, `svx_require_published_object` |
| Private | Inheritance DPI imports | `svx_inheritance_call_python`, `svx_inheritance_call_python_function`, `svx_inheritance_shutdown`, `svx_inheritance_release_python`, `svx_inheritance_release_python_function`, `svx_inheritance_create_python`, `svx_inheritance_create_python_function` |
| Private | Fatal reporting implementation | `svx_fatal_svx` |
| Private | Optional waveform bridge | `svx_waveform_bridge_abi`, `svx_waveform_execute` |

Stable raw payload calls are untyped integration facilities, not a second typed
wire protocol. Fixed limits describe runtime bounds; do not override them
independently of the matching native runtime.

### Generated Interfaces

This inventory covers the support package, not manifest-dependent names.
Generated public classes, typed channel adapters, and implementation-selection
factories are classified in [the API reference](SVX_API_REFERENCE.md).
Their registration, request/response records, field endpoints, and raw dispatch
methods are private generated ABI even when SV makes them accessible.

Direct SV export's svx_exports_pkg::initialize() is a public generated startup
entry, not a private dispatcher. Its function name is also recorded by
systemverilog_startup in the artifact. See the generation workflow for ordering.

`SVX_GET_OBJECT` is an experimental application macro. `SVX_PY_PROXY` is a
source-discovery declaration marker, not a runtime bridge. Include guards and
internal macro expansion names are not application interfaces.

## Manifest Field Inventory

The table below inventories the current inheritance-manifest parser, not a
claim that every accepted logical lineage is executable. Stable fields are
versioned by `schema_version` and `generator_abi_version`; their values and
cross-field rules remain subject to validation. Unknown keys are rejected.
Canonical SvTypes identity objects are validated by SvTypes, not by a second
SVX type schema.

| Object | Classification | Accepted Fields | Rules |
|---|---|---|---|
| root | Stable | `schema_uri`, `schema_version`, `generator_abi_version`, `required_runtime_capabilities`, `classes`, `discovery_provenance`, `value_types`, `constants`, `callables` | The first five fields are required; classes contains only explicit class generation targets and may be empty when value_types, constants or callables is nonempty. Optional discovery_provenance requires validated file-backed evidence. Source-generated values use schema2.1.0; constants use schema2.2.0; callables use schema2.3.0; unit value scope uses schema2.4.0; unit class scope uses schema2.5.0; instance value scope uses schema2.6.0; generator ABI2 is unchanged. |
| class | Stable | `canonical_id`, `language`, `symbol`, `methods`, `constructor`, `specialization`, `fields`, `base_lineage`, `source_scope`, `native_type` | ID, language and symbol required; methods, fields and lineage default empty; constructor and specialization optional. Lineage entries cannot contain base_lineage. Unit-owned class discovery emits schema2.5 and the source_scope descriptor below. Schema2.10 adds optional SV-only native_type: the exact underlying closed class type used only for bridge inheritance, without changing public symbol or ID. Its syntax is validated; source validation also checks class-type equivalence. |
| method | Stable | `canonical_id`, `name`, `parameters`, `return_type`, `return_handle`, `timing`, `virtual`, `pure_virtual`, `static` | ID, name, return_type, timing and virtual required; parameters default empty; pure_virtual and static default false; return_handle optional. |
| parameter | Stable | `name`, `type`, `direction`, `handle`, `dpi_output_buffer`, `sv_default`, `ref_layout` | Name and type required; direction defaults input independently for each parameter; handle optional. dpi_output_buffer defaults false; schema2.8 discovery marks DPI output open-array buffers for caller-supplied capacity, only on package callable output arrays. Schema2.9 adds optional nonempty sv_default expressions for preserving original SV constructor defaults; these do not become Python default expressions. Schema2.11 adds optional ref_layout for native container/member types on ref/const-ref parameters; it is generation metadata, not value encoding or a runtime capability flag. input/output/inout are stable; ref/const ref follow the experimental classification above. |
| field | Stable | `name`, `type`, `handle`, `ref_layout` | Name and type required; optional handle uses the same static endpoint metadata as parameters. Schema2.12 source discovery retains optional ref_layout for native element/member types, using the same layout shape as Ref parameters. This is generation metadata, not a moving-element borrowing capability or another value encoding. Legacy fields may omit it. Declaration defaults come from the SvTypes declaration, not an extra manifest initializer key. |
| constructor | Stable | `initiator`, `parameters` | Initiator required, python or sv; parameters default empty and must be input. Per-ancestor transport records are generated privately. |
| type_binding | Stable | `unified_type_name`, `svtypes`, `python`, `sv`, `sv_packer`, `encoding_descriptor` | Exactly one of canonical svtypes or legacy python; other fields required. Identity and encoding are compared with the materialized codec. Native SV type/packer expressions receive syntax validation, not a semantic equivalence proof; canonical collection metadata uses public SvTypes declaration/template APIs. The string void is accepted only in return positions. |
| encoding_descriptor | Stable | `unified_type_name`, `encoding_fingerprint`, `binary_format_version` | All required by comparison with the public SvTypes encoding descriptor. |
| python_factory | Legacy | `module`, `symbol`, `args`, `kwargs` | Module and symbol required; args and kwargs default empty. New source declarations emit canonical SvTypes identities. |
| handle | Stable | `kind`, `target_type_name`, `sv_type`, `operations` | First three required; kind is sv_class or virtual_interface. Operations default empty and are allowed only for virtual_interface. |
| vif_operation | Stable | `operation`, `member`, `method` | Required; operation is task, function, signal_read or signal_write. Method uses the method shape, with virtual and pure_virtual default false. |
| specialization | Stable | `arguments` | Nonempty ordered array; only an SV source class may specialize. |
| specialization_type_argument | Stable | `kind`, `type` | Required; kind is type and type is a non-void type binding. |
| specialization_value_argument | Stable | `kind`, `sv_type`, `value` | Required; kind is value, with normalized JSON scalar literal and concrete SV type. |

The owner-local class backend preserves compilation-unit ownership through
source_scope={"kind":"compilation_unit","index":N}, where N is a nonnegative
integer, not a Boolean. Its native symbol stays $unit::Class and its canonical
ID is sv://unit/N/Class (closed ancestor specializations may append a specialization path). Python mirrors keep the source name in
svx_mirror_unit.unit_N.Class. Package bridge emission rejects these declarations;
the bridge must remain in the owning compilation unit. The export CLI discovers
this metadata automatically and emits owner-local source replacements plus a
single svx_exports startup module. Users do not need to handcraft source_scope.
See [Compilation-Unit Classes](SVX_GENERATION_WORKFLOW.md#compilation-unit-classes)
for source grouping, startup and remaining owner-local layouts.

The instance-bound class backend additionally accepts source_scope with
kind=instance, path=<concrete native hierarchy path>, and optional container
(module by default, interface or program otherwise). Normalization records the
container explicitly. Its symbol is the
owner-local class name, such as Driver or Outer::Inner, not a fabricated package.
For tb.a / Driver the canonical ID is sv://instance/tb/a/class/Driver and the Python
type is svx_mirror_instance.tb.a.classes.Driver. Instance modules are Python packages so
parent and child owners may both expose types. Array indices use reversible
svx_scope_<name-length>_<name>_p<index> components (_m<index> for negative
indices); the reserved owner name classes, native identifiers starting svx_scope_ and Python keywords use an
id_ escape. There are no hashes. Case-insensitive output path collisions reject.

Generated bind modules/interfaces receive the original class and ancestor types through
SV type parameters; they neither relocate nor redeclare user classes. The
existing startup module initializes their factories/static dispatchers after
svx_init. Artifact instance_bindings records each class ID, native instance
path, bridge design unit/kind/instance and initializer. The export CLI discovers
these bindings directly from real source hierarchy and evaluated member types;
users do not maintain handwritten instance manifests. Interface static gateways
remain inside source copies of the original interface, under scalar owner
specialization guards. instance_bindings.initialization_key identifies the
owner callback in the existing SV inheritance registry; an optional
static_initialization_key identifies the owner-local static gateway. The same
startup invokes both callbacks. Legacy initialize/static_initialize paths for
non-program owners remain diagnostic locations, not the startup dispatch path. Static
ancestors register once per canonical class, even when also selected as targets.
These gateways do not allocate source objects. Interface owner type/structured
parameters, library-only replacement and macro-generated owner endings still
need placement support.
These are implementation gaps, not bans on legal SV class
declarations. Instance-owned nominal values, handle adapters, alternating
lineage also need additional support.

The same instance source_scope.path may name an active generate block. Its
container still identifies the nearest original module/interface/program, not a new
native instance. Source integration keeps complete adapters local to that
generate scope. Such instance_bindings entries use bridge_kind=generate,
bridge_instance=<local block name>, and initialization_key=<registry key>;
they omit bridge_module because no bound design unit is created. The startup
module handles both placements identically. Named/unnamed explicit begin/end
blocks retain their actual hierarchy names and class identities. See
[Generate-Owned Classes](SVX_GENERATION_WORKFLOW.md#generate-owned-classes).

Program classes likewise retain local adapters; direct program owners report
bridge_kind=program and omit illegal external initialize paths. When any
program target is selected, systemverilog_startup_module adds timing=task. The
same initialize entry waits for declaration-time callbacks through a named SV
event, without advancing simulation time or depending on Python scheduling.
Non-program-only outputs retain a function entry. See
[Program-Owned Classes](SVX_GENERATION_WORKFLOW.md#program-owned-classes).

Unit-class artifacts add systemverilog_startup_module with module=svx_exports
and method=initialize. Their systemverilog_compile_order includes the startup
source after every source replacement. source_replacements describes only
original-to-generated input replacements, not the extra startup file. Ordinary
package-only exports keep the existing systemverilog_startup entry instead.

The discovery CLI emits a manifest plus validated file-backed provenance.
Optional callables entries contain exactly symbol and method. symbol identifies
a package-owned function/task; method uses the existing method object shape,
with canonical ID svpkg://<package>#<name>, static true and virtual/pure_virtual
false. static selects receiver-free transport and does not alter the original
SV subroutine lifetime. See [Direct SV Export](SVX_GENERATION_WORKFLOW.md#direct-sv-export).

Optional constants entries contain symbol, svtypes, schema,
encoding_descriptor and data, plus source_scope for compilation-unit or instance entries;
data is one complete public SvTypes encoding in canonical lowercase hex.
These are generated compile-time snapshots, not a new transport codec or live
parameter access API. See [Direct SV Export](SVX_GENERATION_WORKFLOW.md#direct-sv-export).

Optional value_types entries contain symbol, svtypes and schema: the
native SV symbol, public SvTypes identity, and public SchemaDescriptor.schema.
The frontend checks them by constructing the public declaration and comparing
its identity/schema. This is not a second SVX value schema or executable source
expression. Aliases reuse the original type identity. Generated public names
are svx_mirror.<package>.<type>; private declaration modules contain the same
class objects, not extra public wrapper classes.
Compilation-unit entries additionally require source_scope with exactly
kind=compilation_unit and a nonnegative integer index (not a Boolean). Their
native symbol starts with $unit:: and public module is svx_mirror_unit.unit_<index>.
The native symbol plus its owner index identifies a declaration; same-named
values in different units are not merged. See the generation workflow for
the index convention, same-owner root/class-owned value transport and unfinished
specialization-aware record layouts.
Instance-owned value/constant entries use source_scope with kind=instance, path
and optional module/interface/program container, normalized to module by default.
The symbol is owner-local (for example Mode or Holder::Tag); names are published
in svx_mirror_instance.<encoded-owner>.classes. Source discovery emits schema2.6.0.
These values support type declarations and compile-time snapshots. Classes
automatically collect same-owner value dependencies for live fields, constructors
and method transport; module/interface/program runtime paths are qualified.
Supported lexically visible SV ancestors also contribute their needed value
declarations. Selecting both base and derived classes preserves their Python
inheritance without allocating another native base object; exact selectors
discover required ancestor owners in the same semantic compilation. See
[Lexically Visible SV Ancestors](SVX_GENERATION_WORKFLOW.md#lexically-visible-sv-ancestors)
for the qualified scopes and name-shadowing boundary.
Generate-owned scalar enum constructors, live fields and function/task/static
transport are also qualified, with output/inout and Python virtual callbacks.
Same-owner generate enum/packed-struct fields and containers also support the
qualified whole/addressed storage and call workflows; see
[Generate Runtime Values](../examples/sv_scoped/README.md#generate-runtime-values).
Other cross-owner native dependencies, owner type parameters and specialization-aware
named-value combinations remain unfinished. See
[Instance-Owned Values](SVX_GENERATION_WORKFLOW.md#instance-owned-values).
Their format, source-selection checks, caching boundaries and publication rules
are specified in [Generation And Incremental Builds](SVX_GENERATION_WORKFLOW.md).
`load_manifest(path)` and `inheritance-gen` validate evidence before materializing
classes/codecs; `parse_manifest` requires `source_path` when evidence is present.
A manifest without evidence remains valid as an explicitly maintained contract.

Generated artifact manifests are generator/runtime validation metadata. Applications
can use executable bootstrap startup without loading them; the legacy artifact
startup path retains validation. Generated core implementations may be patched
within the boundaries in the generation workflow. The support protocol remains private.
Applications
may inspect their public type-name mappings but must not hand-author private
call records, fingerprints, paths or ownership inventories. Constructor records,
dispatch functions, registration helpers and field operation envelopes remain
private ABI; their names are not extension hooks. Applications must not allocate
or interpret bridge object IDs. The typed implementation-selection constructor
described above is the explicit exception for forwarding its opaque ID to
super.new; that documented forwarding does not expose registry or DPI APIs.
Use the generated public mirror/proxy classes and typed implementation-selection
factories instead. [Lineage scope](CROSS_LANGUAGE_INHERITANCE_LINEAGE.md#executable-scope) defines
the supported construction and dispatch shapes.
