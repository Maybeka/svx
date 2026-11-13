# SVX Public API Reference

Status: release-candidate API classification for SVX 1.0.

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
SVX requires SvTypes `>=1.4.2,<2.0.0` and its callable public TypeSpec
normalization/identity APIs. An incomplete dependency is rejected at startup
and declaration/canonical-manifest generation, not diagnosed as an invalid
user annotation merely because a dependency API is missing.
Startup also requires `SvObject.codec_template()` before allocating its session.
SvTypes `1.4.2` includes the codec and external-field fixes required by SVX;
the older `1.4.1` release is not sufficient. See the
[release dependency note](RELEASE_1.0.0.md#compatibility).
The runtime supports one initialized session per simulator process; shutdown is
terminal, not an invitation to call `svx_init()` again.
SVX owns the codec session used by its channels and inheritance services.
Applications must not close it or clear its registries while the runtime is
ready. Independent application codecs own separate sessions; resetting the
default SvTypes registry is not resetting SVX's active session.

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
order. `input` is passed as its decoded value. `svx.Inout(value)` and
`svx.Output()` are mutable copy-out carriers whose `.value` is read or assigned
by Python and is updated after a Python-to-SV call. A function returns its
ordinary Python result; a task returns `None`. Generated SvTypes request and
response records remain private transport implementation details.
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

Inheritance manifests reject `ref` and `const ref`; SVX does not expose a
cross-language lvalue-alias capability. Use an explicit SvTypes object or
getter/setter API when an application needs mutable behavior across the boundary.

The concise Python declaration form uses `@svx.inheritance_method` directly:
an unwrapped concrete SvTypes type `T` or `svx.Input[T]` declares `input`; `svx.Output[T]`
and `svx.Inout[T]` declare their respective parameter directions.
while `-> svx.Task`, `-> svx.Function`, or `-> svx.Function[T]` declares task
or function transport and, in the last form, the SvTypes result binding. These
are declaration-only annotations, not Python runtime value types. Each Python
parameter declares its own direction; no annotation changes the direction of a
subsequent parameter. `Output[T]` and `Inout[T]` remain in their declared
position and receive mutable copy-out carriers. The explicit
`parameters=`, `return_type=`, and `timing=` form remains supported, but it
cannot be mixed with the corresponding prototype annotation. This
classification does not apply to `@svx.export` or `@svx.test`: those are
entered through the task-shaped `svx_start` boundary.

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
handle decodes to its generated restricted view. Run the manifest/generator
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
  workflow. Output manual-edit protection and required type checking remain
  enabled in either mode.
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
  Package-defined enum/packed-struct VIF signals and operations also resolve
  automatically, with native type binding for input/output/inout and supported
  containers. Interface-local nominal types still need additional binding.
  Qualified operation types and remaining bindings are defined in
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
  `--overwrite-generated` explicitly permits replacing recorded manual edits.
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
`timing` is explicitly `"function"` or `"task"`; callbacks are synchronous
Python instance methods with only `self`, and no transported return value.
The companion constructor takes no user arguments. Argument/return transport,
field projection and cross-language inheritance use the inheritance generator
instead of this narrower interface.

Call `adapter.register_type(Source)` while loading the Python module, and
`adapter.render_sv("SourceCallbacks")` at generation time. The latter emits a
class inside the consumer's chosen package, which must import `svx_pkg`.
Construct it with `new()` from an SV function, then call its declared methods.
For runtime-selected implementations, `new(python_class_id)` selects another
registered adapter with exactly the same ordered callback names and timings.
An unknown class or incompatible callback contract fails before construction.
Both forms use the same SVX object factory, binding and callback dispatch;
the runtime selector does not introduce a second instance lifecycle.
The emitted code alone owns object registration, empty call framing, DPI calls
and construction rollback; consumers must not copy or edit that private glue.
Generation is deterministic for the same adapter declaration and class name.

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
artifact manifest major 1. It rejects incompatible Python/native/SystemVerilog product or runtime ABI,
generator ABI, manifest major, SvTypes major, formal capability names, encoding descriptor,
or generated file hash before dispatch.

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
| Private | Process implementation | `svx_process__exec`, `svx_process__set_svobj_idx`, `set_proc_index`, `start_process`, `proc_status_svx`, `kill_proc_svx`, `request_cancel_proc_svx`, `await_proc_svx`, `delay_svx`, `fork_svx` |
| Private | Enum members | `FINISHED`, `RUNNING`, `WAITING`, `SUSPENDED`, `KILLED`, `NOT_CREATED`, `REMOVED`, `FORK_JOIN`, `FORK_JOIN_ANY`, `FORK_JOIN_NONE`, `SVX_TIME_S`, `SVX_TIME_MS`, `SVX_TIME_US`, `SVX_TIME_NS`, `SVX_TIME_PS`, `SVX_TIME_FS` |
| Private | Channel storage and cancellation | `svx_channel`, `svx_channel_registry`, `svx_channel_put_payload_cancelable`, `svx_channel_get_payload_cancelable`, `svx_channel_peek_payload_cancelable` |
| Private | Generated payload validation | `svx_require_svtypes_payload`, `svx_require_svtypes_wire_payload`, `svx_payload_to_checked_byte_queue`, `svx_require_unpacked_all` |
| Private | Object and session interfaces | `svx_dispatchable`, `svx_function_dispatchable`, `svx_static_function_dispatchable`, `svx_static_dispatchable`, `svx_factory`, `svx_external_handle`, `svx_session_resource`, `svx_owner_initializer` |
| Private | Object registries | `svx_object_id_allocator`, `svx_external_handle_registry`, `svx_inheritance_registry` |
| Private | Typed class reference adapters | `svx_class_reference`, `svx_class_reference_endpoint` |
| Private | Callback execution isolation | `svx_callback_contexts`, `svx_inheritance_context_id` |
| Private | Staged construction context | `svx_construction_frame`, `svx_construction_context`, `svx_constructor_ids`, `svx_constructor_cache`, `svx_constructor_cache_registry` |
| Private | Field envelopes | `svx_field_operation`, `svx_field_take_u32`, `svx_field_take_bytes`, `svx_field_operation_unpack` |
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
| class | Stable | `canonical_id`, `language`, `symbol`, `methods`, `constructor`, `specialization`, `fields`, `base_lineage`, `source_scope` | ID, language and symbol required; methods, fields and lineage default empty; constructor and specialization optional. Lineage entries cannot contain base_lineage. Unit-owned class discovery emits schema2.5 and the source_scope descriptor below. |
| method | Stable | `canonical_id`, `name`, `parameters`, `return_type`, `return_handle`, `timing`, `virtual`, `pure_virtual`, `static` | ID, name, return_type, timing and virtual required; parameters default empty; pure_virtual and static default false; return_handle optional. |
| parameter | Stable | `name`, `type`, `direction`, `handle`, `dpi_output_buffer`, `sv_default` | Name and type required; direction defaults input independently for each parameter; handle optional. dpi_output_buffer defaults false; schema2.8 discovery marks DPI output open-array buffers for caller-supplied capacity, only on package callable output arrays. Schema2.9 adds optional nonempty sv_default expressions for preserving original SV constructor defaults; these do not become Python default expressions. ref and const ref rejected. |
| field | Stable | `name`, `type`, `handle` | Name and type required; optional handle uses the same static endpoint metadata as parameters. Declaration defaults come from the SvTypes declaration, not an extra manifest initializer key. |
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
