# Generation And Incremental Builds

This is the operational authority for discovery, generation, freshness and
generated-file ownership. Command names and manifest keys are catalogued in the
[API reference](SVX_API_REFERENCE.md); importing existing project inputs is
specified in [Build Inputs](SVX_BUILD_INPUTS.md). Keep project-specific command
arguments in the project's build script, not in several copied check recipes.

## Choose The Operation

### Export Timing Report

Add `--timings` to an ordinary export command to print an opt-in wall-clock
report after the operation:

```sh
svx export -f project.f --package drivers_pkg --out generated --timings
```

The report includes compile-configuration import, discovery, actual SV
preprocessing/parsing and library search, semantic compilation (including reuse
checks), generation, and total export time. Indentation denotes nested phases;
each phase includes its children, so do not add parent and child times together.
Repeated phases show accumulated time and call counts. Only phases actually
executed appear; an incremental reuse may have no discovery or generation rows.
Total time also includes validation and output handling outside the named
phases, but excludes Python interpreter startup and command-line parsing.

Discovery now separates declaration/type mapping and source type conversion;
generation separates manifest/input validation, Python and SV emission, contract
layout, call-record type construction, support layout and artifact metadata.
`Self / uninstrumented` shows a parent's elapsed time minus its directly measured
children. It includes that stage's own work and work without a finer timer; it
is not extra time to add to the parent and is not necessarily parsing time.
The report remains a phase summary, not a complete function-level profiler.
Class value member inventory and registration have separate rows. Member
inventory includes lazy semantic queries for class-local typedefs and inherited
members; this work is not necessarily included in the initial parsing row.
Repeated aliases reuse native member facts within one export, without dropping
their distinct public names or reusing ASTs across changed source compilations.
Native signature validation separates expected-type preparation, probe parsing,
semantic binding and member comparisons. Python generation separates declaration
emission from contract layout; SV generation separately reports call-record
construction, SV rendering and projection emission. Moving work into a named
child reduces `Self / uninstrumented` without necessarily making the operation
faster: compare the enclosing phase and total time to judge actual improvements.
Output handling is further split into path/ownership preflight, input overwrite
protection, obsolete-file inventory scanning, manual-edit snapshot/content checks,
inventory/hash serialization, directory preparation, existing-content comparison,
staging and atomic replacement. CLI publication reuses its completed preflight;
standalone source writers perform their own preflight. Unchanged output has comparison costs but no
staging/replacement rows. These clocks are disabled unless `--timings` is enabled.

Ordinary export passes its discovered manifest directly to the generator in
memory. It does not reload that manifest, repeat source enrichment, audit Python
imports, fingerprint discovery inputs, or build compatibility artifact metadata.
Necessary source/type/signature checks and wire conversions still run. Output
hash snapshots are opt-in through `--protect-generated` or artifact auditing;
they are not simulation-time checks. Default generation retains output ownership,
input-path and deletion safety checks without computing output hashes.

The opt-in audited path reuses verified framework-import classifications, immutable source
primitive metadata and matching call-record types only within the current
command. Module origin, source-path and aliased framework-root changes remain
checked; mutable user type declarations are not treated as primitive-cache hits.
Record reuse distinguishes native bindings, concrete codec classes, allocated
names and type-reference mode. These caches neither reuse changed semantic ASTs
nor change the persistent incremental-export contract or generated wire format.

Native class spellings and lexical paths are reused within their owning source
analysis. The name entries retain their semantic compilation owner, so a symbol
cannot outlive the C++ graph that defines it. Alias publication and the active
instance are still resolved on each use; a new analysis does not inherit old
symbol names. This does not cache mutable Python declarations.

Discovery publishes its already-built source value annotations after validating
their public identity and schema, instead of rebuilding the same enum or struct.
Codegen-name views still construct their own declarations, and temporary module
publication retains its normal restoration behavior.

Source discovery also reuses successful intrinsic semantic conversions and
SvTypes metadata created from source-owned declarations within one command.
Returned metadata is copied so per-member spelling changes remain independent.
Named enum/struct resolution, owner registration and alias publication still run
in the current scope; arbitrary mutable Python declarations are not memoized.
SV projection generation builds shared ancestry prefixes once, indexes generated
children for membership checks, and formats an internal record label only when
that name is first allocated. These changes preserve target selection, collision
avoidance and the generated file contents; they do not cache simulator objects.

Source-method checks index the nearest declaring ancestor once per class rather
than searching its method list for every exported method. Demand-driven library
search retains its original candidate order while scanning only newly loaded
library trees. Separate-unit libraries do not reparse explicit roots; shared-unit
libraries still reconstruct the root macro environment, but do not reparse earlier
libraries. Nested associative-field access emits each child operation subtree
once, retaining missing-key checks, terminal insertion and deletion behavior.
Value discovery limits typedef enumeration to packages eligible for the current
selectors; all original parse inputs remain present, and referenced types from
other packages are still discovered on demand. Private name allocation retains
the next unused suffix per prefix, preserving existing collision results without
restarting suffix searches. Output ownership preflight reads only the generated
header prefix; unchanged-content comparisons still run. Hash-based manual-edit
protection runs only when requested.

Each field emission shares one concrete root codec between its accessors and
addressed operations, without retaining mutable codecs across exports. Internal
call records materialize a declaration once with their transport policies. Legacy
Python codec factories retain their declared arguments; policy changes apply to
an independent returned declaration, not to the user factory's signature or a
shared descriptor. Default field emission does not build a relocation AST:
only `--use-type-reference` needs that parse and owner-dependency check to rewrite
the original member into a typed kernel parameter. Source validation, protocol
checks and generated operations are unchanged.
SV emission constructs call records inside its already-installed codegen-name
view. Independent record construction still installs and restores its own view;
the optimization does not reuse declarations across generation commands.
Deep field emission reads immutable schema views directly when it only needs
type structure; it does not copy complete schema and encoding descriptors for
each read-only traversal.
Native Ref field helpers reuse their already-materialized root codec while still
validating the complete native layout. Ordinary field helpers do not format
unused retained-root declarations; callback-bound field and method helpers keep
the root declarations they require. Leaf layout traversal does not query
packed-member metadata when there are no members to visit.
Fixed Ref subslot facts are reused within one native binding boundary, one
generated contract group or one generated SV class. Parameter and field shapes,
native identities, directions and layouts remain part of the keys. Field facts
can be reused between methods without rebuilding their codecs, while root-only
holding routes do not inspect unrelated object fields. These fact tables are
discarded after their local operation; they do not reuse semantic ASTs or mutable
codec instances between commands.
Task and function field-capture providers also share eligibility facts for the
same immutable public type bindings within one owner emission. Each fact is a
moving-element boolean, not a mutable codec. Different native bindings are
rechecked; legacy or unhashable declarations retain fresh-codec behavior.
Standalone generation has its own fact scope, and actual helper rendering
constructs an independent codec when necessary. This avoids rebuilding
fixed arrays and their element objects just to repeat the same capture test.

Methods with compatible Ref signatures can share typed routing implementations
inside the same generated SV class. Their public method entries remain
beside the operations; equivalent private call sites resolve directly to the
shared route, and forwarding retains the original caller's diagnostic
context. This shares generated code only, not runtime slots, captured actuals,
receivers or invocation state. Sharing ends at the class boundary and at the end
of generation. Classes without Ref callbacks do not load this machinery.
Private direct/fixed-root routing functions omit source parameters that none of
their native target formals can use. Original Ref indices, fixed-subslot ranks,
field selectors and wire decoding are retained, and the outer callback still
owns every original argument. Routes with different selector layouts stay
separate. Moving-element lease routes, external slots and field-owner binding
remain available; callable targets are not removed by this optimization.
Class-local generation queries reuse immutable Ref parameter sequences and
receiver capabilities. Identical Ref prototypes require no projection query;
unpruned routes use their complete declarations as the geometry key. Field loops
that dispatch through a controller enumerate slot IDs without calculating unused
root helper names. These changes do not alter generated source or runtime data.
Compatible task callback entries belonging to one field owner also reuse their
stateless field-holding helper. Each entry passes its original caller identity
explicitly; field storage, held arguments and service lifetimes remain distinct.
This avoids cloning the same field-routing implementation for every callback.
Compatible function callbacks share complete typed holding implementations and
field-provider interfaces. Their public entries and per-call source identities
remain separate. Each invocation has its own SV ref activation and state;
sharing a function definition does not share its live arguments. Fixed-only
synchronous pumps use a local structure passed by reference, without creating a
holding object or lease registry. Moving captures and tasks keep their existing
lifetime-managed state and leases. Original-root
target tables stay in the common holding implementation, with the own-call alias
selected from the current invocation's source. No forwarding-only dispatcher or
additional runtime holding layer is introduced. Root-only Ref callbacks, including
fixed scalar roots, can share a pump without generating unused field-capture
interfaces. Choosing that internal pump does not enable field or moving-element
borrowing capabilities.
Functions without original Ref arguments also share compatible field-borrow
services. Their ordinary Input/Output/Inout arguments and return values remain
in the individual callback entries; only the field service definitions are
shared. Each invocation retains independent state and its original method ID.
Task and function field holders use one stateless static definition scope for native
Ref calls. Terminal target calls and argument-selection stages with identical
complete typed signatures and bodies are emitted once in that scope. Holders
call those implementations directly; no forwarding function, object allocation
or additional runtime dispatcher is inserted. The original typed holder still
owns every live Ref activation and supplies the original actual variables and
diagnostic context. Different native types, directions or selection bodies
remain distinct. Target-specific calls remain separate even when compatible
argument-selection stages are shared. These auxiliary definitions stay with field support;
the actual source-method operation is not moved or split.
Task and function stages are never merged across their timing boundaries.
Task holds, service processes, delay execution and cancellation supervision
remain in their original activations; only static native-call definitions are
shared. Task entry names are allocated per source and actual declaration so
different holder-local names cannot collide in the shared definition scope.
Captured/root routing also shares its terminal target stage within a generated
class. After every actual has been selected, that stage needs only the invocation
and the selected native Ref arguments, not the held variable, original roots or
source context. Intermediate stages still retain their original activation and
perform the same selector, path and lifetime checks. Target identity, native Ref
types/directions and task/function/static capabilities distinguish shared stages.
Provider and receiver validation stay in the terminal body; call sites reference
it directly without adding a dispatcher or another call level.
When a route's eligible targets have identical native Ref parameter metadata
and timing, they can use one argument-selection chain. The existing method-ID
dispatch then happens in the terminal stage, after the actual variables have
been bound, instead of before separate copies of that chain. Each target keeps
its own receiver cast, field-provider binding and actual method call. An
error-only outer guard preserves unknown-target diagnostic priority; failed
selection retains the original source and selected target in its message.
This does not add a dispatch to each Ref read/write or share live storage.
Targets with different prototypes retain their individual selection routes.
Intermediate stages are generated from the final call backwards. Each keeps the
original source variables needed by its own selection or any later stage, with
the original Ref indices and path checks unchanged. Only stages with identical
complete native signatures and emitted bodies share an implementation; different
diagnostics, readonly paths or native endpoints remain distinct when they change
the body. The outer holding activation still owns all original variables.

Repeated held-variable binding shapes use parameterized auxiliary mixins in
`svx_call_records_pkg`. Each adapter inherits the binding methods and its own
typed state; the helpers use the existing implicit receiver and nonvirtual
native invocation, without another object, forwarding layer or virtual entry.
Unique shapes stay inline. Actual source-method operations and protocol handling
remain in their existing locations. This reduces generated source duplication,
not the number of native type specializations required by the compiler.

Generated source volume is an optimization concern alongside export time. Keep
core source-level operations visible and locally editable. For auxiliary code,
first remove redundant functionality and duplicate implementations; required
helpers may then use compact common implementations or macros, even when those
helpers are less readable. Do not fragment core logic merely to shorten the main
file. Count all support files and, when macros are used, their expanded footprint;
relocating or hiding repeated code is not elimination of its compilation cost.
Repeated immutable Ref field IDs, native method IDs and fixed-path tables use
named constants within each Python support file when that reduces source text.
Only strings and nested tuples are shared, not SvTypes carriers, receivers or
mutable invocation state. Each complete call contract retains its own flags and
signature; equal metadata does not make two contracts interchangeable. Mutable,
unrepeated and tiny values stay inline. These constants contain literal data and
do not introduce imports, registration calls or runtime validation.

Public SvTypes identities are opaque metadata, not source identifiers. They can
contain spaces from parameterized handle targets, such as multiple type arguments
or string parameter values. SVX validates the complete identity and encoding
descriptor against the resolved SvTypes declaration; native source expressions
and Python identifiers retain their separate syntax checks.

Audited export reuses its validated discovery model within the same command,
after checking the on-disk manifest and discovery provenance. Independent
`inheritance-gen` still loads and validates its inputs normally. Output groups
are preflighted together before publication, without repeating the same checks
inside the writer. Incremental reuse still performs fresh content verification
twice; deterministic framework directory traversal does not cache old digests.
`--check` still regenerates expected outputs before comparing them, and an
incremental hit is not guaranteed to be faster than a small complete export.

Contract relocation indexes each Python lexical scope once instead of rescanning
its imports and assignments for every generated call. SV support extraction
assembles nonoverlapping edits in one pass rather than copying the whole source
for each extracted declaration. Package-import collection skips import-free
declarations using a negative text guard, then uses parser nodes for candidates;
macro-expanded and subroutine-local imports still contribute dependencies.
These optimizations apply to direct and audited exports and leave emitted code,
declaration order, naming, shadowing decisions and wire contracts unchanged.

Input overwrite protection indexes existing input file identities once per
generation call, preserving symbolic-link and hard-link protection without
probing every input for every output. When all outputs are new, canonical path
checks do not require input identity probes. Direct-export startup registrations
are collected while emitting factory and dispatcher declarations, rather than
parsing the entire generated bridge again to find their initializers. The
generated startup entry and registration order are unchanged; support layout
still parses and checks generated SV before publication.

Within an ordinary export, discovery and generation use the same resolved
filelists, defines and include configuration. A later export command rereads
the project inputs; this is not persistent configuration caching. Python contract
layout indexes lexical scopes and registration statements in one traversal and
does not revisit operands already verified as literal data. Nonliteral calls,
shadowing and generated-name collision protection retain their existing behavior.

Ordinary separate-bridge Python method contracts pass structured data directly
into support layout, avoiding an intermediate large literal render/parse round trip. The
published Python files retain the same readable contract format. Ordinary native
signature probes are parsed as one batch; source-unit and owner-local probes
remain in their original semantic owners. A failed probe parse falls back to
individual parsing to preserve declaration-specific diagnostics. Expected-type
preparation reuses intrinsic declarations and the fixed named value declarations
published by the current SV export, including their containers. Arbitrary Python
factories and mutable, undeclared named types are not assumed immutable. Transport
codec prototype reuse remains intrinsic and operation-local.
Named-type aliases are found by identifier lookup rather than scanning every
exported alias for each member. Signature checks reuse one original-naming view
per validation and pass their prepared codec to collection typedef rendering;
later commands rebuild the view from their current inputs.
Member validation reads each method's formal list once, reuses resolved closed
type names within the same probe scope, and reuses successful canonical type-pair
comparisons within one compilation. Each actual member and its qualifiers are
still checked; expressions and return/formal resolution contexts stay distinct.
The member-comparison timer includes Slang's lazy member/type resolution, not
only `isMatching` calls; compare the enclosing signature-validation time as well.
Signature/type-binding caches have no entry-count cap and are released with the
operation. The separate process-local syntax-string cache also has no entry cap;
it stores only grammar results, not semantic ASTs or simulator state.

The same flag works with `--incremental` and `--check`, does not change generated
files or cache eligibility, and is disabled by default. Failed exports print
a partial report marked `failed` before propagating the original error.

### SystemVerilog Type References

`svx export`, `svx inheritance-gen`, and `svx svtypes-gen` generate without
SystemVerilog `type(expression)` references by default. Pass
`--use-type-reference` to the generation command to enable them when the target
tool supports them. This is a generation option, not a simulator runtime
setting. Changing it requires regenerating and recompiling the SV output;
incremental export and artifact checks distinguish the two modes. Integrated
output preserves the supplied SV source as written, including any type
references already present in that source.
Native struct adapters use the validated concrete widths of packed fields in
helper type arguments, rather than deriving them from a function's value
parameter. This keeps different closed generic struct views type-correct.

### Generated Implementation Edits

`svx export` keeps executable member logic together rather than minimizing the
main file's line count. Pure Python contract data lives under `python/svx_support`;
registration calls remain beside their owning declarations, without numbered
registration trampolines. Shared SV call records live under `support/` beside
the generated SV roots. Keep these required data/codec files when building;
they are not optional diagnostic sidecars.

Private Request/Response envelopes explicitly disable field randomization,
coverage, plusargs and dump participation. Their SvTypes encoding descriptors,
pack/unpack implementation and object-graph protocol remain unchanged. This
policy does not disable features on user-declared SvTypes objects or exported
native design classes. Standard SvTypes support methods may still be emitted;
SVX does not rewrite or strip the dependency's protocol implementation.
Python contract literals use fixed four-space nesting rather than aligning
under long method IDs or constant names. Parameter names and directions stay
beside their type records, and constructor metadata uses the same formatting.
Dictionary order, tuples, descriptors and registration order remain unchanged;
long atomic type names and fingerprints are not split or rewritten. This is
generation-time formatting only, with no additional runtime formatting logic.
Repeated complete type specifications are declared once in that module's
existing support file, using readable `_svx__type_*` constants. Method and
constructor contracts reference those same read-only descriptions; nominal
types with different identities or descriptors are never merged merely because
their bit layouts match. Mutable SvTypes values, record instances and call
buffers are not shared. No new data directory or runtime type resolver is added.

Generated `SVMirror` classes inherit the common existing-object binding,
projected-field selection and initialization rollback from `SVMirror`.
Constructors keep their original signatures, explicit constructor argument
mapping and native allocation call; their final binding/rollback uses the
shared `_svx_finish_created_object` helper. Methods still show the canonical
target and actual arguments locally, rather than using a reflective dispatcher.
Generated VIF endpoints expose short `_svx__core_*` functions/tasks containing the
actual signal access or native method call. Dispatch, constructor decoding,
field operations and callbacks stay in the same SV file, not numbered includes.
Public callback methods contain their necessary conversions, error handling and
copy-out, with no wrapper whose sole purpose is forwarding to another method.
For a contract-preserving native access repair, edit the named core function;
for a conversion or copy-out repair, follow the complete local callback/dispatch.
Mirrored class methods, static methods and exported package functions/tasks use
the same layout. Their SV core names include the source class or package and
member name; a numeric suffix distinguishes collisions.
Private handle, collection and call-record labels describe their source member
or value shape instead of encoding every character of a URI or fingerprint.
These artifact-local names do not replace stable wire identities.
Class fields similarly have a short `_svx__core_field_*` entry that operates on
the original SV variable. In the default mode its path operations execute in
the same class scope; with `--use-type-reference`, a type-parameterized kernel
accesses the original field by `ref`. Neither mode allocates a second field.
Whole-value accessors for ordinary fields in the default mode, and VIF signal
accessors, use small macros from [svx_accessors.svh](../sv/svx_accessors.svh):

```systemverilog
`SVX_FIELD_ACCESSORS(StatusType, _svx__core_read_status,
                     _svx__core_write_status, this.status)
```

The arguments show the exact native member and stable getter/setter names.
Types containing array dimensions or template commas use a local typedef.
Read-only or write-only VIF signals use the getter or setter macro alone.
The generated source includes this one framework header; retain the SVX include
root from the normal build setup. The optional ref kernel and native-handle
adapters keep their existing explicit binding paths. Deep member/index/key
operations still address the original SV storage directly, without reading and
writing back the complete container through a getter/setter.

For an emergency change, replace a single accessor macro with ordinary functions
using the same type and names: the getter returns the member, and the setter
assigns its input to that member. No manifest, decoder, registration, or other
file needs to change. Complex methods, virtual callbacks, `super` calls and
constructor order are not hidden in these macros.

Private Ref case macros in the field support header reuse concrete controller
calls, not the original user operation. Each invocation still expands to one
ordinary case item; several invocations can share a source line. This compresses
auxiliary text without regrouping case labels or adding runtime dispatch.
Definitions and cleanup remain local to the generated artifact.

For generated SV instance, static and VIF callable methods, each
`_svx__core_*` owns the complete request/operation/response path. Short local
Request aliases expose `decode`; response aliases expose `encode`. Unused reverse
payload conveniences are not generated. Constructor requests retain `encode`
for their `encode_arguments` factory; all records keep SvTypes `pack`/`unpack`.
A response additionally
exposes `from_request` only when inout initial values or caller-sized output
buffers need copying. Otherwise the core creates it directly with `rsp = new();`.
Ordinary output fields retain their declared initialization. The core directly
calls the original method with request/response members. Native-handle adapters
still perform their required typed reference conversion. Payload queues, offsets
and record pack/unpack stay inside the record interfaces, reusing SvTypes codecs.
`SVX_INVOKE_CORE` handles common success/error initialization at dispatch.
Task dispatch contains only task methods; function dispatch owns function methods
and field operations. Empty task interfaces retain only their rejection or
delegation path, rather than repeating all function cases.

Split output groups factory declarations and registration templates in one
`support/<root>_factories.svh`. Conditional include sections preserve each
declaration's original package and position; factories are not hoisted across
later native class definitions. The generated root retains the corresponding
include points and the ordinary construction logic.

Ordinary SV-root mirrors preserve constructor parameter order, concrete types
and discovered SV defaults. Their new() calls super.new(...) explicitly and
uses `SVX_BIND_CONSTRUCTED_OBJECT` for common registration/companion rollback.
Its request expression calls a constructor-record `encode_arguments` interface;
record allocation, field assignment and encoding do not appear in new(). The
macro evaluates this expression only for SV-initiated creation (identity zero).
Mirrors with virtual callbacks instead use `SVX_COMPLETE_CONSTRUCTED_RECEIVER`:
a private constructor context permits the existing receiver-reservation path to
bind the same Python instance before a virtual call inside the original SV
constructor, following the [constructor contract](CROSS_LANGUAGE_INHERITANCE_LINEAGE.md).
These mirrors still encode constructor arguments only when the caller did not
supply a paired identity.
For native-handle constructor parameters, a typed constructor-request adapter
performs native-to-wire conversion in the same factory support file; new() still
passes only its original arguments. No encoding is performed on the already
paired, nonzero-identity path.
The factory supplies identity through a private constructor context, not an
extra positional argument. A trailing optional identity argument remains for
compatibility with existing manually derived bridge code; normal callers need
not provide it. Special alternating-lineage constructors retain their explicit
ordering and binding paths. SV constructor defaults are not evaluated as Python
expressions: Python callers still supply the generated constructor arguments.
Closed source class parameters retain resolved integer width and signedness in
generated references: for example, an unsigned `'hffff` default becomes
`32'd65535`, not the signed decimal expression `65535`. The same spelling policy
is used for base classes, native handle adapters and signature validation.
For SV-initiated bridge construction, load the generated Python modules first.
An explicitly registered Python-derived class remains preferred; if none is
registered, the loaded source Mirror binds the existing SV instance without
allocating another one. This does not automatically register a UVM factory type.

In split output, ordinary default-mode value fields are bound using concrete-type
macros in a single `support/<root>_fields.svh`. A binding supplies only its private
name, original native member and stable field identity. The macro includes its
concrete native type, accessor functions and whole/deep operation implementation;
it expands inside the owning class and directly accesses that original member.
Fields with identical concrete-type operation bodies share one definition;
different nominal enum types remain separate even when their layouts match.
Field helper roles use distinct private prefixes (`_svx__field_`, `_svx__type_`,
`_svx__read_`, `_svx__write_`), rather than adding `_type`/`_read`/`_write` to a
function name. Thus ordinary fields such as data/data_type/data_read/data_write
cannot collide with each other's generated helpers. Repeated root payload
read/write plumbing lives in `SVX_FIELD_READ_PAYLOAD`/`SVX_FIELD_WRITE_PAYLOAD`;
type-specific operations and addressed local mutations remain in the field macro.
Macros are undefined after their generated root. Handle adapters and optional
type-reference kernels retain explicit specialized paths where applicable.
This shares repeated generated operations; it does not create secondary storage
or turn local writes into whole-container read/modify/write. To change a single
binding manually, replace its macro invocation with an explicit implementation
under the same private function name. Changing a shared macro affects all fields
bound through it.
Function Ref field holders delegate original-root operations to their existing
typed controller, rather than repeating its target table in every holding loop.
The controller still validates the exact target and reports unknown routes with
the originating method and route context. Typed holding activations and native
member operations remain in place; this does not copy Ref values or relax
native type, constness or alias-identity checks.
For a selected method, the optional artifact inventory's `member_locations`
table points to its generated Python call and SV core operation. These are
generation-time locations, not runtime authority; manual edits can shift lines.

Bridge dispatch methods use the `_svx__` internal prefix so that source methods
such as `svx_invoke` retain their original names. Generated SV that implements
the older dispatcher method names must be regenerated when updating to this
runtime; preserve and reapply any manual patches before regenerating.

Compile the generated roots using `-F generated/sources.f` (or
`-F generated/sv/sources.f` for integrated output). The filelist owns their order
and include search path. Do not compile `.svh` fragments as separate units.
Keep the original project inputs and framework runtime in their existing build
positions; the generated filelist is not a replacement for the entire build.

For startup without an artifact inventory, set `SVX_BOOTSTRAP` to
`generated/python/svx_bootstrap.py` and leave `SVX_ARTIFACT_MANIFEST` unset.
Call the generated SV initialization entry after `svx_init()` as usual.
The bootstrap imports declarations and finishes deferred bindings without
reading artifact JSON or comparing generated-file hashes. The legacy artifact
startup path retains its existing validation behavior.

A local implementation repair that preserves signatures and transport contracts
can be made directly in the corresponding core file. Reload Python in a fresh
simulation; recompile changed SV. Neither action requires regeneration or hash
updates when using bootstrap startup. Changing a wire layout still requires
matching implementations on both ends. Essential reference and decoding checks
remain. Normal SVX codec use and exported-constant imports do not compare
generated field-type descriptor snapshots. These snapshots live in `svx_audits`,
separate from executable call contracts; bootstrap does not import them.
To explicitly audit registered snapshots against the current Python codecs, call
`svx.validate_generated_contracts()`. It reports affected members, but cannot
prove that manually edited SV code has the same layout. Explicit artifact checks
and SvTypes checked decoding remain distinct operations.

Successful calls do not collect diagnostic call paths by default. Errors retain
their cause and object/member context. For detailed nested paths, explicitly use
`with svx.trace_inheritance_calls():` around the calls being investigated.
Internal transport records have randomization, automatic coverage, plusargs and
dumping disabled on both language sides. User-authored SvTypes objects retain
their own options.

For generated cross-language calls, SVX prepares codec calling conventions and
reference-traversal plans once when each request/response schema is first used.
Steady-state calls do not repeatedly inspect pack/unpack signatures or recreate
field codecs for reference checks. Plain scalar and statically reference-free
container fields need no reference traversal. Live reference targets and object
liveness, argument directions, payload size and complete decoding remain checked
on each relevant call. Plans belong to their registered contract, not a global
cache of live values or simulator handles.

Explicit generation `--check` still reports differences from generator output.
With `--protect-generated` (also enabled by artifact auditing), regeneration refuses to replace
or retire files that differ from that snapshot, unless they already exactly
match the new output. Use a fresh output directory to review changes, or pass
`--overwrite-generated` to explicitly permit replacement. This is a generation
protection only, not a runtime requirement. In this opt-in mode, without a usable baseline, SVX
cannot identify edits, so it conservatively refuses to replace differing files
or retire old files without explicit permission. For a single SV output, a
matching recorded artifact snapshot can also establish the previous state.
The same opt-in protection applies to single-file `--sv-out` output. Direct
generated-source writers accept `protect=True` and `overwrite=True`.
Without protection, generation does not read or write hash baselines, including
old baselines left by a protected run. It can replace owned generated files;
preserve manual patches before regenerating. Non-generated-file and input-path
protection and safe obsolete-file ownership checks always remain active.
These generation records are not
runtime inputs and require no manual checksum maintenance.
These manual implementation edits are distinct from changing discovery inputs
in the table below. Regeneration is a separate action and may replace generated
code when explicitly permitted; preserve a local patch before replacement.

| Change | Required refresh | SV/native rebuild |
|---|---|---|
| Tracked Python implementation only | Discovery, then generation; matching bridges keep their timestamps | No |
| Python method direction, type, result or timing | Discovery and affected adapters | Affected SV adapters |
| SvTypes schema or projected field declaration | Types and affected adapters | Affected generated SV |
| SV method body | Refresh recorded inputs and integrated copies, if used | Changed original or integrated SV |
| SV interface, modport, method signature or closed specialization | Discovery and affected views/adapters | Affected SV |
| Declared signal paths only | Import and validate on the next simulation startup | Only if design sources changed |
| Native runtime or embedded Python ABI | Matching native build and artifacts | Native and affected SV |

Do not recompile an unchanged bridge merely because source evidence changed.
Byte-identical manifests, bridges and inventories preserve their timestamps.
Use a fresh simulation process to load changed Python; shutdown is terminal,
not a reload mechanism. Initial imports through svx_load compile current source;
already imported modules retain ordinary Python caching.

## One Project Recipe

During development, rerun the original discovery command, then its generation
command. Both commands validate sources and ownership before publishing output;
an interactive refresh does not require immediately repeating them as checks.

For a build, CI or release gate without modifying existing artifacts, run the
same commands with --check, in order:

```sh
python -m svx inheritance-manifest \
  --python-module checks.base_monitor \
  --sv-declarations sv-inheritance-declarations.json \
  --out inheritance.json --check &&
python -m svx inheritance-gen \
  --manifest inheritance.json \
  --python-out generated/python --sv-out generated/mirrors.sv \
  --artifact-manifest generated/svx-artifacts.json --check
```

An artifact check compares against its supplied manifest; it cannot substitute
for checking discovery. If discovery is stale, refresh it before generation.
Handwritten manifests have no discovery evidence: maintain their contracts and
external build dependencies explicitly. Do not add invented provenance records.

These commands are generic templates. Prefer the example's generate.py or an
equivalent project command that already owns the complete input arguments.

## Project Configuration Adapters

Keep long project selections in a configuration file of your own format. A trusted
Python adapter translates it to the existing command's arguments:

```sh
svx export --config project.json --config-parser tools/svx_config.py
svx export --config project.json --config-parser tools/svx_config.py --check
```

The adapter script defines
`svx_args(config_path: pathlib.Path, argv: list[str]) -> list[str]`.
SVX passes an absolute path to the existing configuration file and every token
after the parser script path, unchanged and in order. Return individual
argument tokens, not a shell command, subcommand name, or shell-quoted string:

```python
import json
from pathlib import Path

def svx_args(config_path: Path, argv: list[str]) -> list[str]:
    settings = json.loads(config_path.read_text(encoding="utf-8"))
    return ["--package", *settings["packages"],
            "-f", str(config_path.parent / settings["filelist"]),
            "--out", str(config_path.parent / settings["output"]), *argv]
```

The file format belongs to the adapter: JSON, TOML or an existing project's format
need no additional SVX schema. Non-standard parsers must be installed in the CLI's
Python environment. This is executable Python, not a sandbox; only run trusted
adapters. The script runs as __svx_cli_config__, not __main__.

--config-parser is an argument boundary, not just another option. Write it in
full. Put --config and all options intended directly for SVX before it. Everything
after its script path belongs exclusively to the adapter, including unknown
options, positional values, --help, --debug and a literal --. The adapter may
parse these with argparse or another library, consume them, or explicitly return
them to SVX; SVX never forwards them a second time. The example above deliberately
forwards them unchanged, so its trailing --check reaches SVX. Both
--config-parser script.py and --config-parser=script.py support this boundary.

Repeat --config before the boundary to combine files in order using the same
--config-parser. Each call receives a fresh copy of the same trailing argv.
Expanded options precede explicit CLI options before the boundary.
Single-valued options such as --out use the
last value; repeatable selections, filelists and defines accumulate under their
normal CLI rules rather than replacing earlier lists. Both options are required
together; adapter output cannot recursively include them. --help before the
boundary executes no adapter; after it, the adapter handles help and may exit
normally (for example through argparse). SVX --debug must precede the boundary
to preserve exception tracebacks; a trailing --debug belongs to the adapter.

Paths returned by the adapter retain normal CLI semantics: the invocation working
directory is unchanged. Resolve paths relative to config_path.parent explicitly
when that is what your format intends; original filelists still follow their
--sv-build-directory/-f/-F rules. Each invocation, including --check and
--incremental, reruns the adapter and passes its effective arguments to the same
discovery, provenance and generation paths. This is not a separate generator or
a cache of configuration results.

The [SV export example](../examples/sv_export/README.md#generate) includes a complete
configuration file and adapter. Configuration adapters are available on the other
CLI subcommands too; return only arguments supported by the chosen command.

## Direct SV Export

Before selecting an unfamiliar project's APIs, inspect its existing inputs:

```sh
svx inspect -f project.f --sv-elaboration packages
svx inspect -f project.f --kind class type --name 'drivers_pkg::*' --json
```

inspect is read-only and does not produce a manifest, generated code or cache.
It shares the build-input importer and demand-driven library selection with
export. Its JSON contains declarations with kind, symbol, lexical scope,
physical source location, compilation-unit identity and export_status/reason;
it also lists parsed physical dependencies. Package entries list imported
package names. --kind and --name filter the displayed declarations, not the
source inputs needed for preprocessing and library resolution.

The inventory includes package declarations, classes, typedefs, parameter/
localparam statements and non-class functions/tasks. Subroutine-local types and
class methods are not separate export targets. Package-owned declarations
marked selectable have an eligible scope; this is not a promise that every
concrete type or signature can be represented. Actual export performs semantic
qualification. A typedef is reported as a type declaration even if subsequent
semantic resolution discovers that it aliases a class.

Compilation-unit entries also include compilation_unit_index for indexed
selection. Standalone $unit value typedefs and unit-level constants are
selectable as described below. Compilation-unit classes, including nested ones,
are selectable too and use $unit::Class or $unit::Outer::Inner in the report. Module/interface/program
and generate owners retain separate lexical scope components. Module/interface
classes and generate-owned classes are marked requires-instance: select a real elaborated owner, not just
the source definition name. Instance-owned type and root constant snapshots are
also requires-instance; runtime use in class signatures remains unfinished.
Actual signatures and visibility still
require qualification; see [Instance-Owned Classes](#instance-owned-classes).
Finding a declaration does not make every signature exportable. Independently
compiled inputs keep distinct compilation_unit keys, including same-named $unit
classes. Included declarations retain the owning compilation unit and their
physical source location, unaffected by logical `line remapping.

This is a preprocessed declaration inventory, not an elaborated instance tree.
Both generate branches may appear; loop bodies appear once, not once per lane.
Anonymous generate blocks use a source-position marker, never a guessed genblk
instance name. Conditional-preprocessor branches follow the original macros.
No DUT instance elaboration is performed. With --sv-elaboration packages,
hierarchy-only library requests are skipped as described below; explicit source
files and package/VIF lookup dependencies remain inputs.

For an existing SV package class or value typedef, select the target and reuse the original build
inputs. No Python subclass, Mirror stub or declaration JSON is required:

```sh
svx export --class drivers_pkg::Driver -f design.f --out generated
svx export --package drivers_pkg -f design.f --out generated
svx export --constant config_pkg::DEPTH -f design.f --out generated-constants
svx export --callable tools_pkg::check tools_pkg::wait_ready -f design.f --out generated-calls
svx export --type types_pkg::State types_pkg::Packet -f design.f --out generated
```

The default output contains inheritance.json, python/, mirrors.sv, support/ and
sources.f. The manifest is a readable snapshot, not an intermediate file reloaded
during export. No discovery evidence or artifacts.json is produced by default.
Add `--audit` when you need file-backed discovery evidence and a compatibility
artifact manifest; `--incremental` implicitly uses that audited workflow. Use a
new directory when switching an existing audited export to direct output, or
continue passing `--audit`, so old audit records cannot be mistaken for current
ones. Add python/ to the simulation
import path, configure its svx_bootstrap.py as described above, and compile
the generated -F sources.f after the original classes and runtime packages. Before calling
generated constructors/methods, explicitly register their factories and dispatchers:

```systemverilog
svx_init();
svx_exports_pkg::initialize();
svx_load("verification.entry");
svx_start("verification.run");
```

The generated initialize function is synchronous and idempotent within the
simulation. It registers generated factories/dispatchers, not application
objects. It also provides explicit references to the generated packages when
the project analyzes files in separate compiler invocations; relying only on
package-variable initializers can leave their registries empty in that flow.
The command prints the generated startup entry; audited output also records it
as systemverilog_startup. It is build/startup
guidance, not a command executed by Python or by artifact loading.
Pure type/constant exports have no runtime registrations and need no such entry.

The command prints flushed progress messages for configuration import, discovery,
Python/SV generation, support layout, output validation and writing (or checking).
It does not print per-symbol Python import statements or type/constant listings.
Public names still follow the documented mapping, for example
`from svx_mirror.drivers_pkg import Driver`.
It uses the same discovery and code-generation implementations through an
in-memory path, not a separate manifest or runtime. Use a dedicated output
directory. `export --check` rediscovers and compares the manifest and generated
code without modifying their outputs. It does not require audit records.
Publication/ownership
rules below apply to each operation; the entire command is not a multi-file
transaction. A failure does not mean that every output was rolled back.

Selection options repeat or accept multiple values, and support quoted shell-style
patterns. An unqualified class name is accepted only when it is unambiguous;
otherwise the diagnostic lists qualified choices. Package
selection exports its owned classes, value typedefs, compile-time constants and functions/tasks,
not imported or re-exported declarations.
Imports and ancestors still participate in semantic resolution and lineage;
they are not implicitly extra targets. `--recursive-packages` explicitly selects
owned declarations in transitively imported packages. `--exclude-class 'pkg::Internal*'`
removes unwanted targets. A selector matching nothing reports an error.

For ordinary SV classes exported together, the generated Python
mirrors preserve inheritance between selected ancestors and descendants, including
ancestors in another package and the qualified
[lexically visible source owners](#lexically-visible-sv-ancestors). For example, selecting base_pkg::Base and
drivers::Driver produces svx_mirror.base_pkg.Base and svx_mirror.drivers.Driver,
with Driver inheriting Base. isinstance/issubclass follow this relationship.
Inherited field declarations are shared, and constructing Driver allocates only
the complete SV Driver object, not an additional Base object. Module/class loading
resolves bases on demand, so either public module may be imported first.
This does not promote every lineage entry to an export target: select a base
explicitly, or select its owning package, to obtain its independent public mirror.
The same rule applies to consecutive SV classes inside a source-managed
alternating chain. In A(SV) -> B(Python) -> C(SV) -> CLeaf(SV), the public Python
CLeaf inherits C; C keeps the Python B portion in its ancestry. A Python boundary
is not skipped merely because an earlier SV ancestor is also exported. Ordinary
SV class families in that same package retain their own inheritance independently.
This does not claim every nested, specialized or non-package lineage is qualified.

Independent Python declarations may be selected in the same invocation with
--python-module. Their presence does not change the ordinary SV package mirrors'
inheritance, constructor ownership or Python override registration. Both separate
bridges and --integrated source copies retain the explicit startup initializer;
independent original source files retain their compilation-unit boundaries and
macro isolation. A manifest containing both languages is not, by itself, an
alternating-language inheritance chain: the latter requires actual cross-language
edges and still follows the source-managed lineage placement rules.

When an alternating chain and independent classes are exported together, the
source-managed output also reports svx_exports_pkg::initialize() as its startup
entry. Call it after svx_init() and before loading Python or constructing paired
objects, just as for separate direct-export bridges. It explicitly registers the
generated factories/dispatchers, does not construct user objects, and is
idempotent. Do not rely on initializers in otherwise unreferenced helper packages
being retained across separate native compilation steps. A selected ancestor
already serving as a chain bridge is generated once, not again as an independent
helper.

By default, discovery exposes accessible methods and fields. For a narrow API
or a large library, add `--member status --member advance`, or
`--member 'drivers_pkg::Driver.*'`. A bare pattern matches member names throughout
the selected lineage; a qualified pattern matches its declaring class and name.
`--exclude-member` takes precedence. Constructors are still discovered from SV
signatures and are unaffected by member filters. Unknown included members reject
instead of silently producing an empty API. Local members are not exposed;
protected members use the existing gateways. Advanced explicit declarations
remain authoritative rather than being rewritten by these filters.

For package-based APIs, add --sv-elaboration packages to avoid design-instance
analysis and RTL library loading driven only by module instantiations:

```sh
svx export --package drivers_pkg -f project.f --sv-elaboration packages --out generated
```

The default all retains the existing behavior. The explicit packages policy
preserves every supplied source, source order, macro and include path. All
explicit sources are still preprocessed and syntax-checked; it is not a textual
deletion of DUT code or a way to ignore syntax errors. Package imports/scoped
type references and restricted-VIF dependencies still perform demand-driven
library lookup in the original directory/extension order, including imports
declared inside modules. Only hierarchy-instantiation-driven library requests
are omitted. Thus a large RTL tree reached solely through -y need not be loaded,
but RTL files explicitly listed in project.f are still parsed. No directory is
globbed and no source definition is rewritten or relocated.

Semantic probes use an internal empty analysis top instead of implicit design
tops; that top is not generated, compiled or added to the runtime. The frontend
is already lazy, so changing top selection alone need not improve performance.
Savings depend on the avoided library graph, not just signal or instance count.
Use all when analysis needs design-instance-dependent types or bindings.

Discovery evidence and generation-input records preserve this policy.
--check replays it: edits to explicit sources and selected package/VIF library
dependencies invalidate evidence; an earlier matching library candidate also
invalidates selection. Unselected DUT-only library files are not dependencies
of a packages-mode export. This is not permission to omit those files from the
original simulation build. The same option is available on inheritance-manifest
and inheritance-gen; use the same mode throughout a manual pipeline. svx export
forwards it to both steps automatically. This is selective analysis, not a
persistent parse cache or completed incremental parsing.

When independent RTL files are explicit filelist entries, opt in to removing
specific **parse roots** without maintaining a second filelist:

```sh
svx compile-config -f project.f --exclude-source rtl/datapath.sv
svx export --package drivers_pkg -f project.f --exclude-source rtl/datapath.sv \
  --sv-elaboration packages --out generated
```

Repeat --exclude-source for each exact file path, relative to the current working
directory (not the filelist directory). Unknown paths and removing every input
are errors. The retained sources keep their original order; compile-config lists
excluded_parse_inputs and export reports each removed root. The original build
recipe remains recorded unchanged. This only changes export analysis, never
the simulator build or the generated replacement rules for retained sources.
With --integrated, keep excluded roots in their original simulator compile
positions; they have no source_replacements entry because SVX did not rewrite them.

This operation requires separate compilation units. A shared unit (including
-mfcu or --single-unit in the original build) is rejected because removal may
change macro propagation or compilation-unit declarations. It is not a blacklist
for dependencies: a removed root can still be read through an include or required
library lookup and then remains freshness-checked. Removing a required package
or base declaration without another valid source produces an error, not a dummy
type or a truncated inheritance chain. An edit confined to a genuinely unused
removed root does not invalidate --check or --incremental reuse; selected
declaration/header/library changes still do. Use the same exclusions on both
manual inheritance-manifest and inheritance-gen commands; export forwards them.

For repeated direct SV exports, --incremental enables opt-in result-level reuse:

```sh
svx export --package drivers_pkg -f project.f --incremental --out generated
svx export --package drivers_pkg -f project.f --incremental --out generated --check
```

SVX writes a local generated/.svx-export-cache.json after a successful full
export. It records the actual source images, parser-observed include lookups,
library lookup results (including misses), request/framework fingerprint and
all generated-output digests. A warm operation independently checks source
contents and replays native header selection plus the existing ordered library
lookup, then checks again before returning. An earlier include/library candidate,
newly satisfiable library reference, changed source/macro/build input, framework
or generated file prevents reuse. Touching an unchanged file does not require a
refresh. Both separate and direct integrated layouts are supported.

A verified hit skips SV parsing, discovery and generation; it does not import or
execute cached Python code. Cache JSON is local optimization data, not a new
manifest contract or a file to edit/publish. An absent, incompatible or damaged
entry falls back to the ordinary full operation. Unknown files at the reserved
cache path are not overwritten. Executable Python declaration/explicit
declaration inputs still run the full audited pipeline rather than assuming
their import-time behavior is deterministic. Runtime-only Python test changes
do not require regeneration unless those files are explicit generation inputs.

Omit --incremental to bypass reuse. --incremental --refresh-cache forces the
ordinary operation and refreshes a valid local entry on success. --check always
remains read-only, including the cache itself; a cold check does not create one.
The CLI reports whether reuse occurred and why it selected the full path.
This is whole-export no-op reuse: a changed dependency currently reruns the full
frontend. Per-compilation-unit AST reuse and changed-unit-only parsing are not
provided. SVX deliberately retains a fresh full frontend after dependency changes
rather than maintaining a modified parser or reusing potentially stale source
buffers. The existing unchanged-result cache and command-local syntax sharing
remain supported. Reconsider finer-grained reuse only when measured project
refresh costs justify the additional parser and process-lifetime complexity.

The current direct selectors cover package classes, concrete supported
specializations, enums, packed structs, value typedefs and package functions/tasks.
Enum/struct dependencies in selected signatures and fields are generated automatically. Scalar and
container aliases use public SvTypes declarations. Standalone value export does
not require any class target, native runtime or SVX simulation startup: generated
Python modules import SvTypes only. Generation itself needs the source frontend.

Values retain the public name svx_mirror.<package>.<type>. Private
_svx_value_types modules separate declarations from mirror contract registration
to avoid import cycles; they re-export the same public class objects, with the
public __module__, not a second wrapper type. SV transport helpers use unique
private names while preserving the exact public SvTypes schema and encoding.
This permits same-named native types in different packages without renaming the
public types. Packed member writes decode into a temporary before assigning the
addressed leaf; they do not pass an illegal packed member as a ref actual or
read/modify/write its whole parent.

A selected class may define multiple enum typedefs and fixed arrays of each:

```systemverilog
class Driver;
  typedef enum bit [2:0] { A_IDLE=0, A_RUN=1 } first_t;
  typedef enum bit [2:0] { B_IDLE=0, B_RUN=2 } second_t;
  first_t first[3];
  second_t second[3];
endclass
```

The enums remain distinct nominal types despite equal widths. Their Python
types are Driver.first_t and Driver.second_t. Fields and method input/output
arrays retain their unpacked dimensions; helper typedefs are distinct and
declared after their element types.

--exclude-type removes optional value targets, but an excluded type needed by a
selected signature or value declaration rejects with the dependency location.
Current SvTypes boundaries still apply: unions, X/Z enum
literals/four-state enums, unsupported container bounds/range orientations, and
enum names colliding with SvTypes interfaces are not silently approximated.

### Struct-Kind Contract Migration

The public contract uses SvStruct for unpacked values and SvPackedStruct for
packed values. Existing Python declarations intended to remain packed must
migrate explicitly; reusing the old base would change their SV semantics.
Structs remain non-null by-value composites, not class handles. A handle member
retains its own reference semantics without giving the enclosing struct identity.

The new path requires svtypes.struct-kinds.v1. Boundary identities and source
schemas must recursively carry an explicit packed boolean; encoding fingerprints
alone cannot distinguish the two SV types. Missing packing metadata requires
regeneration, not a guessed default. Generated type modules check capability on
import, and manifests require it for both direct and nested struct boundaries.
Do not enable the capability locally to bypass an incomplete dependency.

Source discovery and generation cover nested values, strings, reals, supported
collections and struct constants. Native structs retain their original typedef;
SvTypes supplies the byte packers. Native class-handle members and their supported
containers convert through the same typed session registry as ordinary handle
arguments, retaining shared references and null without cloning referents.

Real dependency integration verifies function parameters/returns, task output/
inout, whole/local field writes, by-value copy isolation, X/Z preservation and
SV-to-Python virtual callbacks with super(). The source and assertions are in
[struct_kinds.sv](../tests/integration/struct_kinds.sv) and
[struct_kinds_entry.py](../tests/integration/struct_kinds_entry.py). Standalone
native codec tests additionally check shared/null handles in fixed/dynamic arrays,
queues and associative arrays. Development capability fixtures are not used as
runtime qualification. Constraint/randomization/coverage backend qualification
is separate from this export and value-transport contract.

Package export also selects owned parameter/localparam values. --constant
selects them independently, with qualified/unique short names or patterns;
--exclude-constant removes optional snapshots. Imported parameters may be used
to evaluate expressions without becoming export targets. --recursive-packages
explicitly expands ownership selection. Constants share the public
svx_mirror.<package> namespace with the exported types/classes.

These are compile-time snapshots evaluated by the SV frontend, not live SV
variables. They are decoded with the public SvTypes codec into ordinary values
(int/string/real, enum values, LogicValue, SvStruct or supported containers).
Changing a mutable Python snapshot does not change the native declaration.
Zero/empty values, signedness, wide integers and X/Z in Logic are preserved;
X/Z cannot silently pass through a two-state integer codec. Required named value
types are generated automatically. Pure constants, like pure types, need only
SvTypes at import time and no running simulator. Runtime const variables and
runtime instance fields are not compile-time snapshots.
Ordinary class parameter/localparam declarations are also selectable, for example
--constant 'pkg::Limits::*' publishes Limits.WIDTH and Limits.Nested.DEPTH in
svx_mirror.pkg. Package selection includes its ordinary classes' declared
constants, including non-parameterized class aliases; --exclude-constant applies
normally. Only selecting constants creates value namespaces, not extra mirror
classes/factories. If their owner class is also selected, snapshots attach to the
actual mirror and selected Python base classes preserve inherited lookup. These
are still copies: modifying an int, packed-struct or container snapshot cannot
change the original SV constant. Explicit $unit class selectors follow the same
namespace rule. Package-owned parameterized classes can use complete SV defaults
or a concrete typedef alias already present in the project. Their constants and
named values retain actual specialization widths, including nominal enum/packed
struct types and type parameters. Equivalent aliases share the same Python value
type; different specializations do not collapse into the template's default type.
Inherited constants may be explicitly selected through the derived class name.
Package selection still follows declared ownership, not every inherited alias;
explicit selectors and required signature dependencies can request those aliases.
Missing required arguments are never filled with guessed types or values.
Closed `$unit` class aliases also expose their own value types and constants.
Runnable package source and both class/function-only paths are in
[the closed-alias example](../examples/sv_export/README.md#closed-class-aliases).
Constant manifests use schema2.2.0 with unchanged generator ABI2: optional
constants entries contain symbol, public SvTypes identity/schema/encoding descriptor
and canonical hex data encoded exclusively by that codec. The public encoding
descriptor is verified while generating; import only decodes the value.
`svx.validate_generated_contracts()` explicitly checks constant encoding snapshots.
An incompatible dependency encoding requires regeneration; without the explicit
audit, import does not promise to detect every encoding change. --check also validates their input
configuration and generated output.

Default template owner references use schema2.7.0, with unchanged generator ABI2
and SvTypes data encoding. Value/constant entries may record default_class_owners:
a list of qualified class-name prefixes of their logical symbol. These names
remain ordinary public Python paths; only native SV references add #() at those
owner segments, for example pkg::Config#()::Mode. The generator uses this recorded
structure rather than inferring parameter defaults again. Entries reject duplicate,
unrelated or non-identifier owners; they do not accept arbitrary source expressions.

--callable selects package functions/tasks directly, and --exclude-callable
excludes optional functions/tasks from direct or package selection. Python imports
the original function name from svx_mirror.<package>; there is no user-visible
carrier class or object-construction step. Importing a package does not request
export of the functions it imports. The original SV declaration, static local
variables, package state and scheduling remain native.

Export reports up to ten independent discovery errors before stopping. Use
`--max-errors 20` to increase the limit, or `--max-errors 1` to stop on the first
error. Each diagnostic identifies the affected declaration or member and its
reason. Unsafe-to-continue parsing or dependency failures can stop discovery
earlier. Any error prevents publication of generated code; existing output files
are not replaced with partial results.
When a public function name collides with a generated support import or builtin,
only generated internal references receive private aliases; the public function
name, formal names, contract strings and source formatting are retained.

Every formal parameter remains in its source order. Pass ordinary values for
inputs, svx.Output() for outputs and svx.Inout(value) for inouts. Functions return
their ordinary result; tasks return None and execute their delay/wait in SV.
For a package DPI-C import, an input or inout open array such as
`input int unsigned values[]` is exposed as a SvTypes dynamic array; its DPI C
implementation remains the project's responsibility and receives the standard
open-array handle.
For output DPI open arrays, the Python caller supplies the buffer capacity:

```python
values = svx.Output([0] * 128)
read_data(values)
assert len(values.value) == 128
```

SVX sends the supplied buffer through SvTypes, preserves its allocation across
the internal wrapper and copies the filled result back. The original DPI
declaration remains `output`; the internal wrapper uses `inout` only to retain
the allocated buffer. C fills the existing elements and must not resize it.
For a one-dimensional open array, `svx.Output()` or `svx.Output([])` supplies an
empty buffer. Initial elements
must be valid for the declared SvTypes element type; they are not API inputs.
Discovery uses schema2.8.0 and records `dpi_output_buffer: true` on these output
parameters so that manifest replay preserves the same allocation contract.

This relies on simulator support for preallocated dynamic-array actuals to an
output DPI open-array formal, beyond the restriction in IEEE 1800 section 7.7.
It is not a guarantee for every simulator. Where unsupported, use a fixed-size
SV wrapper or an inout API. Ordinary SV functions and tasks with output dynamic
arrays are unchanged and may allocate a different result length in SV.
The existing function-callback guard rejects task/wait operations; no Python
async scheduler is introduced. All formals in the generated Python signature
must be supplied. ref/const-ref remain unsupported. Names that cannot form valid
Python syntax reject before generation rather than emitting broken wrappers.

Required values and opaque class/restricted-VIF handles use the same SvTypes
bindings as class methods. Referencing a class only as a handle does not export
that class. Class handle results retain their public SvTypes RemoteRefValue
contract (target type and object number); selecting that class adds its mirror
API, not an implicit replacement of every handle result with a Python instance.
Concrete parameterized class handles may use their SV spelling directly, such as
`Packet`, `Packet#(16)` or `Typed#(bit [7:0])`; a typedef is not required. Default
and explicit parameter values are resolved from the source. Different concrete
specializations retain distinct handle contracts, including in parameters,
returns, constructors and fields.
Restricted VIF results use the existing generated view adapter.
Compile the generated bridge after the original packages and runtime,
and initialize/start SVX as in the examples; unlike pure values, invoking a
function/task requires a live SV endpoint. Runtime exceptions/cancellation follow
the existing call boundary, not a separate package-function protocol.

Callable manifests use schema2.3.0 and unchanged generator ABI2. Optional callables
entries pair a qualified symbol with an existing method-shaped signature. Its
static flag means receiver-free dispatch, not rewriting the source function's
variable lifetime. The private svpkg://<package>#<name> route uses the existing
static registry/record transport. No synthetic class enters root.classes or
the public Python API.

Ordinary package callable `ref` and `const ref` parameters use the existing
typed static gateway and scoped Ref-slot preparation, not a separate invocation
protocol. Discovery retains the const direction rather than rejecting all Ref
callables. Python-local actuals preserve aliases and normal value directions;
whole-container Ref remains available without dynamic-element permission.
Native SV signatures must themselves be legal, including their variable lifetime.
Python `@staticmethod` declarations can be marked by `@inheritance_method` in
either order. Discovery unwraps only the descriptor for inspection and retains
the callable, annotations and original parameters. Static callbacks reuse the
original-root source graph, but never acquire implicit `this.field` candidates.
Their original-root function/task helpers are static and dispatch compatible
native instance targets through the same typed receiver core. Compatible static
methods and package function/task targets are also included in the source graph:
their retained-formal helper invokes the declared native scope directly, without
an instance cast or copying the Ref value. Instance virtual callbacks use the
same graph and dispatch path. Target task writes remain observable while the
call is in progress. Function sources do not acquire task targets, and const
sources cannot be selected for writable Ref formals. Local-slot calls remain
the existing preparation path. Mixed original/local Ref calls reuse that same
scoped local storage: generated stages select original native lvalues directly,
or look up a typed local slot by its full-width identity. A target is eligible
when at least one of its Ref formals can select a source root/member; its other
actuals may be local variables of different types. Const permission and timing
are still checked for each actual selection. Local identities are framed with
the existing SvTypes queue codec only when needed; an all-original call does
not allocate temporary Ref slots. No original reference is silently copied.
Normal return and cancellation both retire local bindings and restore their
Python storage. Independently captured moving-element combinations remain a
separate boundary, not an implicit consequence of this mixed-root support.

For instance, static and package targets, foreign fixed fields and whole-container fields
can also join an original-root call. The root stages retain native arguments;
foreign field entries are delegated to the existing typed field provider, which
replaces only the selected field actuals and reaches the same native receiver
core. The established native-call decoder and field-selector encoding are reused.
Field preparation registers the provider even when no local variables need
temporary slots. Original roots and external fields are never relocated into
copy-in/copy-out temporaries. Static/package dispatchers implement the same typed
receiver interfaces as instance gateways and delegate to one retained-actual
core. A common dispatcher emitter serves standalone and lineage projections,
so either registration path has the same capabilities. Receiver-free Ref calls
resolve their registered static owner rather than allocating a source instance.

Python-source proxies expose the same typed Ref interfaces. Their retained-actual
core calls `this.method(...)` to reach the Python callback; it does not call a
fabricated native base implementation. Both standalone proxies and natural
lineage projections emit this entry, and ordinary local-slot preparation delegates
to the same core. Their existing constructors and implementation factories are
unchanged. A qualified route identifies the Python method even when forwarding
between two instances of the same class; receiver identity selects the target.
Explicit native ancestor calls retain their original qualified-base behavior.
The [proxy Ref fixture](../tests/integration/ref_static_entry.py) covers nested
instance/static views, function/task calls, value-direction boundaries and
cancellation without moving or copying the original SV Ref actuals.

Package-owned nested classes are selected by their complete source name, for
example --class 'drivers_pkg::Outer::Inner'. Discovery walks class scopes,
resolves imported and lexically scoped bases through the semantic frontend, and
keeps lexical ownership separate from inheritance. Required ancestors remain
context rather than extra class targets. Package selection includes owned nested
classes and public class aliases too; local/protected typedef aliases are not
silently exposed outside their native owner.

Python publishes this type as svx_mirror.drivers_pkg.Outer.Inner. Import Outer
from svx_mirror.drivers_pkg and access its Inner attribute; Outer is not a Python
submodule. __name__ remains Inner and __module__/__qualname__ describe the public
package/scoped name. An unselected owner becomes a namespace holder, not another
native mirror target or allocated object. A selected owner is its real mirror
class. Private definition modules re-export the same type object; native helpers
still extend the original drivers_pkg::Outer::Inner. Scoped helper names use
component boundaries, not ambiguous underscore flattening or public-name hashes.
The [nested class example](../examples/sv_scoped/README.md) verifies both forms.

Public value typedefs inside these classes use the same lexical names. For
example, --type 'drivers_pkg::Outer::Packet' exports
svx_mirror.drivers_pkg.Outer.Packet without also selecting Outer as a native
class target. Enum/packed-struct dependencies are discovered automatically,
including when they occur in a selected class's arguments or fields. Package
selection includes public nested value typedefs; local/protected typedefs are
not standalone public targets. A method that requires an inaccessible named
enum/struct dependency fails discovery with that type's visibility and declared
use site rather than producing an external bridge that cannot name it.
A selected owner's mirror holds these same
SvTypes type objects, not duplicate definitions. Original native types remain
in their source scope. Named values retain their public module/qualname and
the public SvTypes identity can resolve them after import.

Package-owned nested classes and supported nested value typedefs are qualified.
Concrete instance-owned classes use the owner-bound paths described below,
including lexical nested-class selection. Alternating source-managed lineages
combined with automatic value/package-call records still need owner-aware
placement; this is an implementation gap, not a native-language restriction.
No class is relocated to a synthetic package to bypass its source ownership.
Existing explicit Python declaration frontends retain their own
SvTypes declarations; direct SV selectors derive their named values from SV.
Direct SV exports can use either separate bridges or the integrated source-copy
layout described below, including supported automatic value declarations,
nested classes/class aliases, constants and package functions/tasks.
Unsupported selected
members fail with a location/reason, including ref/const-ref and automatically
discovered static fields. Narrow selection is explicit user intent, not automatic
loss of unsupported endpoints. Native class handles do not automatically select
their target classes. See the runnable [direct export example](../examples/sv_export/README.md).

The same selectors are available on inheritance-manifest when discovery and
generation must be separate build steps. Package selection does not imply that
every possible SV type or other symbol is supported; unsupported selected types
report a reason before publishing the discovered manifest.

Class typedefs retain the original class's base-resolution scope. For example,
an alias of `library_pkg::Registry#(...)` in `consumer_pkg` still inherits
`library_pkg::Base` when Registry declared `extends Base`; an unrelated
`consumer_pkg::Base` does not change that lineage. Import chains and class-owned
typedef aliases follow the same rule.

For a typedef of a closed generic class, discovery also records `native_type`
(manifest schema 2.10). The bridge uses this exact underlying specialization in
its `extends` declaration rather than extending the typedef; this avoids tool
failures in qualified base-method and constructor calls. The exported class name,
Python import path, public SV alias and canonical object ID remain unchanged.
The metadata survives a separate `inheritance-manifest` / `inheritance-gen`
workflow. Source validation checks that it matches the original class type;
it is not a second inheritance edge or another generation target.

For source-discovered `ref` / `const ref` parameters, schema 2.11 also retains
`ref_layout`: native SV types for each unpacked-container element, associative
key and struct member. A class or virtual-interface handle is a leaf, not an
instruction to traverse the referenced object's members. This generation-only
metadata preserves exact lvalue types even behind source typedefs; it does not
change the SvTypes value encoding or add export targets. Python-declared
methods derive the same layout from their standard SvTypes declarations after
native handle types have been resolved. Container dimensions use the public
SV variable declaration, not the normalized type-expression ordering. Decorator
metadata is not mutated by discovery. The layout survives separate
manifest discovery and code generation. For task methods whose Ref parameters
all retain this layout, fresh generation emits the matching typed borrowing
services and registers their method capability automatically. No hand-written
holder is required. This generated capability is not user permission: obtaining
SV-backed dynamic-element Ref is disabled by default. Python setup must call
`svx.enable_dynamic_element_refs(assume_stable=True)` and all SV/Python processes
must preserve referenced element paths until every forwarded Ref returns. SVX
cannot reliably detect arbitrary SV structural mutations. See the
[permission contract](SVX_API_REFERENCE.md#dynamic-element-ref-permission).
Older artifacts without that capability
retain their fixed-slot path; regenerating both sides keeps the contract and SV
services paired. Moving-root function callbacks use an automatically paired
`ref_function_borrows` contract flag and synchronous function pump. Existing
scalar/fixed-only function callbacks keep their direct loop when the selected
project has no moving projected fields. With such fields, functions with complete
native Ref layouts receive the synchronous field-provider route, but still do
not generate moving holders for their fixed roots or packed members. The shared native-layout collector supplies exact
declarations, accessors and selection to both task and function routes.

Historical integration fixtures also delete/rebuild containers during an active
element Ref to stress implementation cleanup and identity. They explicitly opt
in for internal testing, but deliberately exceed the public stability promise;
their success is not a supported-user guarantee for structural mutation.

Fresh concrete SV instance-method bridges also pair an optional
`ref_root_calls` call-contract capability with typed original-root binders.
When Python calls the same receiver's native base implementation using
that callback's original Ref formals, the owning SV activation passes those
formals directly into the native operation. Typed stages select one argument
at a time, preserving reordering and aliases without emitting every permutation.
Optional `ref_native_fields` metadata lists the source callback class's visible
projected field IDs in the same order as the generated typed candidates. A
whole-field actual on the matching receiver selects a native `this.field`
lvalue; incompatible native types/handle declarations have no candidate branch.
No field read, migration or copyout is used to obtain that actual. Optional
`ref_native_methods` metadata advertises compatible concrete instance Ref methods from
the exported SV class declarations, including unrelated classes. Their binders
retain the source callback's real Ref formals. Only
type/handle-compatible candidates are emitted; const roots cannot become
writable Ref formals, and function callbacks cannot route into tasks.
Source-frame field identities select both inherited and derived-only whole
fields, including when the target method belongs to a native ancestor.
Lineage normalization updates every canonical class description consistently;
it does not promote ancestor descriptions to additional generation targets.
Natural method lookup keeps the original inheritance order. Explicit ancestor
IDs also have distinct binders, including same-named shadowed methods; each
uses a local base typedef and `Base::method` to select the original native
implementation. Hidden base fields are not redirected through unqualified
`this.field`. An explicit ancestor call is distinct from natural virtual lookup.
The route still requires the owning callback, but the target may be another
registered inheritance object. Optional `ref_receiver_calls` pairs the selector
request with a SvTypes 64-bit receiver identity. Each concrete Ref method has a
private typed interface entry. Its implementation selects the original SV base
method on that receiver, decodes the ordinary request and encodes the response.
Both temporary-slot calls and original-root calls delegate to this same core;
the source binder does not duplicate the target's business logic. Interface
templates live with the generated transport support and require no source-class
types until specialization in the receiver bridge. Field selectors remain bound
to the source callback's object, not the target object. Missing/incompatible
entries report the target method ID and receiver identity.
For inherited Ref callbacks, the generated callback route additionally identifies
its SV bridge boundary. A private contract under that route supplies the bridge's
visible fields, fixed subpaths and compatible native targets. The canonical
method contract still supplies the original formal signature and explicit base
implementation. Python selects the boundary's Ref context when creating the
callback frame; SV emits its matching selectors. An ancestor-declared callback
can therefore forward fields added by that generated derived boundary, without
inventing a different method ID or migrating the field into a temporary slot.
This does not discover fields of arbitrary unexported dynamic subclasses.
Optional `ref_native_paths` pairs fixed struct/array selectors with
their source root or field identity and member path. Generated binders pass the
original `root.member` or `this.field.member` lvalue, not a decoded value, to the
target's Ref formal. Array dimensions use wildcard shapes plus runtime logical
indices, not one generated branch per element. The existing SvTypes integer-queue
selector prefix carries a fixed-size index area per Ref actual; its size follows
the source callback's maximum fixed-array rank. Bounds are checked before binding.
Nested structs, fixed arrays, mixed paths and whole nested aggregate actuals use
the same route; const source members cannot select writable targets. Existing fixed-slot
borrow tokens may be resolved by their owning SVX backend, but live moving-slot
tokens are never converted back to an index/key.
Optional `ref_lease_calls` advertises a native instance Ref method. Python
forwards the existing live lease identity, method ID, receiver identity, native
slot selectors and ordinary request. Zero selectors name the held actual;
positive selectors name scoped native storage for Python-local actuals. A `-1`
selector names an exposed SV field slot; paired SvTypes queues carry owner IDs
and canonical field IDs. Selectors below `-1` identify original callback roots
by ordinal. Paired path queues also carry fixed subpaths of those roots; their
owner IDs are zero. These metadata queues are absent when neither fields nor
original roots occur.
Fixed field paths reuse the existing field-operation path representation,
transported as a SvTypes queue of Bit8 queues. Path descriptors carry no value
operation. Native binders match member names and bounded array indices against
discovered fixed shapes, and pass the original member/element lvalue. Array
shape generation does not expand individual elements. Existing moving-element
tokens still follow the holder route and are never converted to paths.
The selectors use the existing SvTypes LongInt queue encoding. The native task pump
resolves that lease to its existing holder endpoint. A generated typed adapter
invokes the same receiver core. A typed stage per Ref formal selects either the
holder's actual variable or a local carrier's native slot value. The generator
emits adapter variants for distinct declared Ref types, not the product of all
argument combinations, and imposes no extra arity limit. Const binding is checked
per formal: a read-only held slot cannot supply a writable formal, but writable
local actuals in that call are allowed. Ordinary Input/Output/Inout and return records are not
reimplemented by this adapter. Preparation registers the typed adapter factory
through the existing native Ref preparation entry.
This preserves queue/dynamic/associative element identity even after removal or
container replacement, and reuses existing holder cancellation and cleanup.
The captured-slot route requires an owning task frame and one retained slot, possibly aliased across
multiple Ref formals and combined with scoped Python-local actuals. Local aliases
reuse one migration identity. Restoration and release use the existing scoped
storage patch, including the latest local values after native cancellation.
For SV fields, typed per-method binding entries receive the already-bound
Ref formals and replace field placeholders with actual members. Each step
advances one formal; when owners differ it calls the next owner's typed entry,
carrying all prior actuals by Ref. After every field is bound, the same native
receiver core executes. This supports multiple owners and field aliases without
copying values, generating argument combinations or requiring owner methods to
have Ref parameters. Only exposed compatible fields have binding cases. The
owner identity comes from the request, not a possibly incomplete constructor's
internal receiver ID. Public readonly location metadata is checked before native
binding, in addition to the native const permissions.
For field actuals without a captured slot, the same adapters start through the
existing native Ref runtime service. A typed bootstrap variable supplies only
the adapter's unused held-type parameter; no caller formal may select it. Every
actual instead resolves to an SV field or a scoped local slot before the native
core executes. Function stages/providers are generated as functions, while
task stages/providers remain tasks. The runtime has matching function/task
entries, so an SV function callback never enters a task to obtain a field Ref.
Concrete generated no-Ref function callbacks also execute through the common checked body adapter,
which establishes their internal element borrows without changing their formals.
The shared entry's call key includes the actual receiver and method identity;
it must not collapse distinct nested calls into a generic-entry cycle.
Private generation catalogs are shared across class descriptions and are not
manifest inputs or extra class-generation targets. Manifests without native Ref
methods do not build these catalogs.
When an element is captured from an original Ref root or a mapped field, the generated holder and
relative child holders also retain all source callback roots as real Ref
formals. Source-specific typed stages can then combine that held actual with
whole roots or fixed struct/array subpaths, scoped local slots and projected
fields. Runtime root ordinals select only compatible generated source branches;
readonly roots cannot become writable formals. Parent-container mutation and
element removal preserve the held actual independently of the root's new
contents. Pure-virtual callback sources keep their root identities even when no
direct native-base root route exists. Native candidates span all selected
classes, including flat class sets without any inheritance lineage.
Mapped-field owners implement typed capture interfaces for the originating
callback's root signature. The callback passes its real roots to that entry,
and the holder keeps them as Ref formals throughout capture, child acquisition
and native forwarding. A field-only owner can supply this entry without having
Ref business methods. The private callback catalog and capture IDs are generated
context, not new manifest inputs or additional class-generation targets. Existing
field-type holding templates still share the operation code; they are not
replaced by a second value protocol or a second native business implementation.
See [root/held integration](../tests/integration/ref_root_lease_tb.sv) for native
function/task forwarding, mixed owners, live writes and cancellation.
Distinct leases still require further integration. No saved DPI address,
new index lookup or copy-in/copy-out stands in for the held variable. Regenerate
both sides together.
For a function's moving root actual, the holder is a nested ordinary SV function
activation. Its loop uses the existing nonblocking Ref step operation, not a task
endpoint or background holder. Native forwarding selects the same typed receiver
entry; function stages cannot select task targets. Local slots retain the same
scoped-storage behavior. Exceptions retire the active capture, and subsequent
captures receive fresh identities in that function frame. See the
[function integration](../tests/integration/ref_function_lease_tb.sv) for queue,
dynamic and associative roots, native function calls, aliases, const permissions,
exception recovery and zero-time cleanup. Queue value SET uses unpacked
concatenation, `queue = {field_wire}`, to construct replacement storage instead
of relying on a plain temporary assignment. The String test strictly requires
the old held element to stay separate from the new queue and records pure SV
variable-assignment/concatenation baselines. Fixed-array SET keeps ordinary
assignment so existing fixed element slots are not replaced.
When a queue's wire element declaration differs from its native SV declaration
(for example `byte`, `shortint`, or unsigned integer forms), the bridge retains
the native queue typedef and converts before concatenation:
`queue = {NativeQueue'(field_wire)}`. The exact type comes from the existing
native lvalue layout, including named typedefs and nested paths. This preserves
fresh replacement storage without treating an equal wire width as the complete
SV element type. Both generation modes use this rule; the default mode does not
require a `type(...)` expression.
For function callbacks with Ref formals, moving projected fields reuse that
function holder and layout selector, including fields on another owner. A typed
function-only field provider receives the original roots and a controller for
their originating receiver. Original-root native routes return through that
controller; held/root/local/field mixed calls use the existing typed native
entry. No task provider, extra business implementation or copied original-root
storage is involved. Both ordinary field setters and path-aware queue SET use
fresh queue construction; the ordinary queue accessor macro is
`SVX_QUEUE_FIELD_ACCESSORS`. See the
[field integration](../tests/integration/ref_function_field_tb.sv).
Function callbacks without Ref formals use the same synchronous frame and
function provider. Zero-root interfaces omit empty type-parameter lists and
argument separators; no dummy parameter is added to the public method. Static
callbacks with no original roots do not need a `this` controller. With explicit
stable-path consent, additional Ref actuals use the existing typed field/root
binder rather than starting simultaneous function captures. Each stage selects
one real SV lvalue and passes it by ref to the next stage, including dynamic
indices, associative keys and supported nested members. It does not enumerate
the product of argument combinations, copy values or add a worker. An active
Input temporary may supply the current holding activation without also being a
Ref actual of the native call. Scalar/fixed-only function signatures keep their direct loops
when the selected project has no moving projected fields.
Input/Output/Inout and return values keep their existing SvTypes call records.
When a Python value formal is forwarded to a native Ref, the scoped-storage
experiment temporarily binds that formal's local storage, not its original
caller. Nested forwarding reuses the same temporary slot. The binding restores
the local value before the enclosing direction contract performs its normal
copyout; exception/cancellation cleanup does not publish an outer value formal.
An unassigned Python-local Output remains an error before allocation; the
[SV callback Output contract](SVX_API_REFERENCE.md) instead carries the
initial value of the actual SV formal. Scoped local storage is part of the
isolated dependency patch, not a new released SvTypes API.
The root route is not a saved-address or value-copy mechanism and is independent
of the experimental Python-local migration patch. Existing artifacts must be
regenerated; the capability alone cannot enable code absent from their SV side.
Pure-virtual SV callbacks and Python-introduced callbacks advertise
`ref_root_self=False` and only emit binders for concrete SV target methods.
Python methods introduced between SV ancestors and descendants can forward
their retained formals to those ancestors without acquiring a fictitious native
self implementation. No helper calls the nonexistent pure base;
an explicit attempt reports its canonical method ID and the pure-base reason.
Direct-root helper names include the source name length, so suffix-like native
method names such as `probe`, `probe_call` and `probe_0` do not collide with
helper core/stage names. These are private names; public source names stay intact.
Other-owner fields, class/VIF handle slots and multiple stable element paths
are covered by the typed field and element fixtures. Dynamic element paths
require the explicit stability promise; this does not promise identity after
arbitrary container deletion or replacement. Final bidirectional qualification
and the public dependency contract remain open.
The fixed-member fixture covers unrelated target receivers, explicit base
selection on a derived target, source field ownership and cancellation.
The four-level integration fixture
covers explicit ancestor selection and Python-introduced function/task forwarding,
including live original actuals, projected members and cancellation cleanup.
Native Ref compatibility compares the SV type spelling, nominal unified type
and wire encoding, not the Python codec import path. A projected Python
`svtypes.Int()` field and an SV-discovered `int` formal may therefore share a
native binding even when one codec is module-backed and the other uses a
standard SvTypes identity. Different native spelling, nominal type, encoding
or handle declaration still does not produce a candidate.
Alternating source-managed layouts collect native collection typedefs from
Ref signatures as well as ordinary call-record fields. A Ref-only queue method
therefore still gets its required alias even when no Request/Response record
contains the queue, or when the artifact has no ordinary call records at all.
The root invocation keeps request bytes in SV-managed queues and decodes its
ordinary request record before native execution. It does not keep a native
request payload awaiting cleanup after a timed operation that can be disabled.

Every generated task callback registers its live frame with the existing
independent process supervisor, including time spent in a direct native root
call. Normal completion unregisters the frame; external disable wakes the
suspended Python stack for cleanup without leaving it waiting for a dead SV
process. Function callbacks still execute without advancing simulation time.
Protected invocation cancellation first closes its independent Ref evaluators
in reverse order, before waiting for any legacy DPI Python stack to unwind.
The native close operation still defers destruction of an evaluator executing
a protected native call. A closing-frame marker remains until normal retirement
or owner termination, so a late service continuation reports cancellation rather
than trying to resume an already-closed Python frame. Unknown unrelated IDs
keep their normal error. This ordering also preserves the latest value when a
Python-local field is temporarily bound to a native slot across nested callbacks.
After the worker has stopped, internal cancellation signals discard their
traceback references so completed callback locals do not depend on automatic
Python garbage collection. User exceptions retain their diagnostic tracebacks.

Schema 2.12 retains the same optional `ref_layout` on source-discovered instance
fields, including fields declared in ancestor classes. Each field keeps its
declaring owner and native typedef/member types; excluded and local fields are
not collected. The metadata survives a separate manifest/generation workflow
without entering the runtime value contract. Metadata alone does not enable
typed owner-field borrowing: that also requires the generated provider and
task-frame entry described below. Existing fixed-slot field behavior is
unchanged. Legacy/manual field declarations may omit this layout.
Collecting native layout information does not request additional value exports;
otherwise-unused internal typedefs stay unexported. Unpacked dimensions are
validated in declarator position, including string, real and shortreal arrays.
Fresh native bridges also emit a private optional field-capture provider for
moving-container fields, with typed holding services shared by native type.
Its member routing stays in the class; reusable services live in the existing
field macro support. Task callbacks without root Ref formals use a common
ref-free pump to connect Python field borrowing to the native provider, retaining
the existing parameter list and Input/Output/Inout behavior. The body is checked
even when its legacy parameters have no SvTypes annotations. Borrow tokens are
call-scoped, and closing the frame does not close the whole field owner or
invalidate a different concurrent frame. The owner-field integration fixture
also exercises nested struct/queue scalars and class/interface handle slots
after their outer container entries are deleted.
Handwritten dispatchable classes need not implement the private provider, and
legacy artifacts remain valid without it; regenerate both sides to enable this
new task path. Current SV/native runtimes also route direct `svx_start` exports
through this frame and the existing invocation supervisor. SV orchestrates the
frame directly; native functions only check readiness and report errors under
the configured policy. There is no outer C-to-SV startup callback and no extra
generated Ref parameter. A statically initialized SV supervisor, outside the
user's fork tree, retires ended scopes in the same simulation time after a
scheduler handoff. Potentially blocking native calls and Python children share
an independent executor, so external kill/disable can cancel their public waiter
without abandoning the native stack. Ordinary Ref access stays on its direct
path. See the [Ref lifecycle contract](SVX_API_REFERENCE.md#experimental-python-api)
for cleanup, cancellation and remaining support boundaries.
Export bodies follow the same checked-source rules as
task callback bodies, including named carrier declarations and rejection of
actual carrier escapes. Ordinary Python syntax, including lambdas and
generators, is not itself forbidden; deferred work must not capture a Ref.
Older SV runtimes keep their legacy startup behavior without the new field
capability. Fresh task bridges with root Ref formals reuse the same provider and
lease table through a joined typed continuation, retaining their original Ref
arguments while owner-member slots are held. No Ref actual is copied into a
class field or passed through an unjoined child process. Both a root queue element
and an owner queue element can remain bound after deletion from their containers;
cancellation retires the frame and its leases without closing the owner.
Instance functions with native Ref formals, and instance/static functions
without Ref formals, use the function-only provider
described above. Repeated identical stable paths share a native activation;
releasing one alias does not invalidate another. Additional independent stable
paths bind to actual SV variables through the same typed entry; separate arbitrary
holding activations are still not merged. The user must preserve the selected
paths throughout nested forwarding and waits, while value writes remain live.
Typed routing stages declare their temporary variables at function scope, not
inside selector branches. Handle element matching checks both the SvTypes value
codec and native endpoint metadata: a class/VIF declaration is not compared to
the textual `remote_ref` wire declaration. Packed struct holders retain the whole
variable; they do not generate illegal independent Ref actuals for its bit fields.
Fixed-member discovery propagates the same endpoint metadata through array
dimensions, for both original formals and declaration-owned fields. Scalar leaves
do not retain the parent collection binding. Codec shape and native endpoint
checks remain separate when discovering a compatible native method or binder.

Compatible function Ref sources can share a typed controller when their closed
Ref signatures, source-field layouts, timing, receiver capabilities and callable
targets agree. Each callback retains its own source identity in its per-call
state, so native self calls, explicit foreign calls and error context remain
source-specific. Compatible capture interfaces and complete holding functions can
share definitions; live holding activations and storage remain independent.
Complete pump profiles retain Ref parameter names as well as native type/layout,
direction and target capability. Different profiles keep separate implementations.
Shared field helpers receive the actual field identity, so diagnostics identify
the selected field rather than the first same-typed field in the generated class.

Root Ref value accessors can also share one function definition within a generated
SV class when their complete type binding, native layout, direction and static
capability agree. Each call supplies its original method/parameter diagnostic
context; parameter names do not force duplicate type operations. Standalone
emission and legacy unhashable type declarations retain independent accessors.
This does not merge live variables or change the per-call holding activation.

Native Ref layouts keep source enum/struct typedef names, not their generated
codec helper names. An outer collection over a named inner array preserves that
alias boundary, for example `Row rows[2]` when `Row` itself is a queue typedef.
Generated holders put unpacked dimensions after the formal name; dimensions
hidden inside `Row` are not repeated on the declaration.

Packed bit/logic ranges do not need a zero lower bound. Native declarations keep
ranges such as `[19:16]`, `[-2:-5]`, `[2:5]` and `[5:4][2:5]`; SvTypes represents
their width, signedness, state domain and packed shape. Transfer preserves bit
significance: the left endpoint is the most significant position, even for an
ascending range. Python receives a SvTypes packed value, not an SV-indexed array;
the original numeric SV indices are not Python indices. This applies to fields,
method arguments/results and packed struct members. It does not change the
separate support rules for unpacked-array indices.

## Compilation-Unit Values

A value declaration does not have to live in an SV package. For compilation-unit
typedefs, including public types nested in nonparameterized unit classes, and
unit-level parameter/localparam snapshots:

```sh
svx inspect --sv-source examples/sv_scoped/unit_values.sv --kind type constant --json
svx export --type '$unit::*' --constant '$unit::*' \
  --sv-source examples/sv_scoped/unit_values.sv --out generated
PYTHONPATH=generated/python python examples/sv_scoped/unit_values.py
```

Supported values use the same public SvTypes declarations/codecs as package
exports. Native symbols stay $unit::Mode or $unit::Holder::Payload; no SV package
or duplicate native type is invented. Generated Python imports use
svx_mirror_unit.unit_<index>, for example:

```python
from svx_mirror_unit.unit_0 import Mode, Packet, INITIAL, Holder
assert Mode.ACTIVE == INITIAL.mode.value
payload = Holder.Payload()
```

The index is the preprocessed compilation-unit index reported by inspect's
compilation_unit_index, in original parser-unit order. Shared inputs have one
unit; independently parsed inputs retain separate indices. Added implicit
library units retain their own parse-unit identity. These are not hierarchy
paths or simulator object handles. Reordering/re-grouping compiler inputs may
change indices, so refresh using the same original configuration as the build.

An unambiguous bare selector such as --type Mode is accepted. If different units
define Mode, the diagnostic lists $unit[0]::Mode, $unit[1]::Mode, and so on.
Select one explicitly with --type '$unit[1]::Mode', or export all with the quoted
$unit::* pattern. Each unit gets a different Python module, even when native
declarations share a name. Real packages retain svx_mirror.<package>; a legal
SV package named __unit__ does not collide with compilation-unit values.

Unit value/constant entries use schema2.4.0 and add source_scope with
kind=compilation_unit and a nonnegative integer index. The native symbol remains
unindexed; the scope descriptor disambiguates it. These fields describe source
ownership, not another value wire format. Python values retain their exact
public SvTypes identity/schema/encoding descriptor. Alias declarations reuse the
underlying type object. A namespace such as Holder is not a generated class
constructor merely because Holder.Payload was exported.

Type/constant-only imports require SvTypes, not the SVX native runtime or a
simulation. They produce no registration startup entry. They can be bundled
with unrelated package runtime exports; unit snapshots are not incorrectly
imported into package call records. Root-level unit enums/packed structs and
containers of them can be used by classes in that same unit: their call records
are emitted in the original owner. A package or different independent unit
cannot reference those native types. Same-unit class-owned enum/struct runtime
signatures are supported. For a closed specialization, declare a native alias
such as `typedef Driver#(8) Wide;`. Select `--class Wide` to export its runtime
bridge, or `--type 'Wide::State'` to export only the value type. A direct
alias such as `typedef Driver#(8)::State WideState;` is selectable as
`--type WideState`. Different specializations retain their own native types
and widths. See the [parameterized unit fixture](../tests/integration/parameterized_unit_values.sv).
Existing SvTypes value-kind
limits still apply, including unsupported four-state enums. Struct-kind migration
and its qualification status are described above; unpacked layout must never be
silently treated as packed.

## Instance-Owned Values

Use the same --type and --constant selectors with concrete module, interface,
program or active generate owner paths. No declaration JSON or runtime startup
is required for these snapshots:

```sh
svx export --type 'tb_instance_values.*.Mode' 'tb_instance_values.*.Alias' \
  'tb_instance_values.*.Payload' 'tb_instance_values.*.Word' \
  'tb_instance_values.*.Packets' 'tb_instance_values.*.Modes' \
  'tb_instance_values.a.Holder::Tag' 'tb_instance_values.lanes[*].Index' \
  --constant 'tb_instance_values.*.W' 'tb_instance_values.*.DEFAULT_MODE' \
  'tb_instance_values.*.DEFAULT_PAYLOAD' 'tb_instance_values.lanes[*].ID' \
  -f examples/sv_scoped/instance_values.f --out .tmp/instance-values
```

Python publishes owner-local names in the existing instance namespace, for
example svx_mirror_instance.tb_instance_values.a.classes.Mode. --type selection
can include typedef aliases and public types nested inside classes; selecting
Holder::Tag creates a Holder namespace, not a Holder constructor. Primitive and
container aliases use standard SvTypes declarations. Enum/packed-struct nominal
names include the concrete owner, so equal-parameter instances never overwrite
each other's Python types. Typedef aliases preserve their underlying identity.
Constants are evaluated snapshots, not live hierarchical signal reads.

The manifest retains the original owner-local symbol and source_scope with
kind=instance, path and native container; discovery emits schema2.6.0. Scope
selectors, array-index encoding and ambiguity rules match instance class
selection. Package selection does not implicitly select instance values.
The hierarchy must be elaborated: --sv-elaboration packages cannot serve these
selectors. Inactive owners and unsupported concrete SvTypes schemas reject.

Selecting a class automatically collects value dependencies from its own scope
and supported [lexical ancestors](#lexically-visible-sv-ancestors), using its
fields, constructor and method signatures. No separate --type list is needed:

```sh
svx export --class 'tb_instance_runtime_values.*.Driver' \
  -f examples/sv_scoped/instance_runtime_values.f --out .tmp/instance-runtime-values
```

Compile the source replacements and startup unit printed by export (also listed
in artifacts.json with `--audit`), not
the original file alongside its replacement. Module and interface adapters bind
native typedefs as type arguments; program adapters keep declarations in the
original lexical owner. Public codecs remain standard SvTypes codecs. The
[runtime example](../examples/sv_scoped/README.md#instance-owned-runtime-values)
checks live enum/struct fields, enum/struct/array/queue method transport,
constructor arguments, virtual callbacks, static calls and output/inout tasks.
Equal-parameter owners retain separate Python nominal identities.

Generate-owned scalar enum runtime paths are also qualified, including signed
9/70bit constructor/field/function/task/static values, output/inout and Python
virtual callbacks; see [Generate-Owned Classes](#generate-owned-classes).
Same-owner generate enum/packed-struct values and containers also have native
qualification, for direct generate declarations and class-owned types. The
[complete runtime example](../examples/sv_scoped/README.md#generate-runtime-values)
checks whole/local storage operations and X/Z, not only snapshot selection.
Other cross-owner native type dependencies, advanced VIF operation type bindings and
parameterized-class named values remain unfinished. Native class handles use
the qualified [source-owner handle path](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#native-source-owners). See the
[snapshot example](../examples/sv_scoped/README.md#instance-owned-type-snapshots)
for standalone Python imports and native reference results.

## Compilation-Unit Classes

Classes declared directly in a compilation unit do not need a wrapper package
or handwritten manifest:

```sh
svx export --class Driver -f examples/sv_scoped/unit_classes.f \
  --sv-elaboration packages --out generated
```

The command resolves Driver's source package/unit ancestry, constructors,
methods and selected fields. A unique short name is enough; use the quoted
'$unit[1]::Driver' selector when independent units declare the same name.
'$unit::*' selects unit class declarations; unsupported owner/signature layouts
are reported, not silently dropped. Package selection continues to
select package-owned declarations only. The parsed unit index follows the
original independent/shared compilation grouping, not a new generated grouping.

Inherited static methods are registered under their declaring class identity,
including package and same-unit ancestors that are not export targets. Shared
ancestors are registered once per unit bridge; selecting two children does not
allocate or export additional ancestor constructor targets. Python calls the
inherited method through the selected child's ordinary mirror type.

Nested classes use the same workflow. An unambiguous lexical selector such as
Outer::Inner is accepted; '$unit[1]::Outer::Inner' disambiguates owners. Python
publishes the original class at svx_mirror_unit.unit_1.Outer.Inner, with
__name__=Inner and __qualname__=Outer.Inner. Selecting only Inner creates an
Outer namespace, not an exported or allocated Outer object. Selecting Outer too
attaches Inner to its real mirror class. OtherOuter.Inner, Outer_Inner and
case-distinct outer.Inner retain separate identities, including internal files.

Python imports the unchanged class name from svx_mirror_unit.unit_0. Native
symbols remain $unit::Driver. Because packages cannot access unit-local types,
export automatically selects source-copy integration for these targets, even
without --integrated. Replace the original inputs with the reported source
copies; do not compile both. Also compile generated/sv/exports.sv, last in the
artifact's systemverilog_compile_order. Prepare the SVX/SvTypes runtime packages
before those replacements as described in the build guide.

Instantiate one generated startup module in the top and initialize it before
loading Python:

```systemverilog
svx_exports exports();
initial begin
  svx_init();
  exports.initialize();
  svx_load("my_tests");
  svx_start("my_tests.run");
end
```

This module links each owner-local factory/static dispatcher explicitly; do not
rely on unused compilation-unit global initializers. It also initializes any
package exports in the same artifact. There is no extra polling/service loop,
source-class relocation or second object model. Shared inputs remain one unit;
independent inputs remain separate. --check and --incremental cover the startup
source as well as every replacement.

The [runnable example](../examples/sv_scoped/README.md#classes-without-a-package)
checks Python construction, inherited and local native fields, a timed
output/inout task, static calls and virtual dispatch through an original SV
base handle. The [nested unit example](../examples/sv_scoped/README.md#nested-compilation-unit-classes)
also passes same-owner root/class-owned enums, packed structs and enum arrays, preserves
X/Z during partial field writes, and verifies source typedef shadowing does not
change the selected native type. Nominal dependencies are automatic; use
--type UnitModes when the public container typedef alias itself is wanted.
Class-owned nominal types keep their complete native name, such as
$unit::Outer::Inner::State; inherited methods retain their original declaring
type even when a subclass declares its own State with identical literal names.
Use --type Outer::Inner::States for an explicitly wanted nested container alias.
Cross-unit native type dependencies and alternating
unit-owned cross-language lineages still need additional placement support;
these implementation gaps report errors rather than manufacturing packages.
Native class handles and their nested containers are supported through the
same [typed handle adapters](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#native-source-owners),
without exporting every referenced class.

## Instance-Owned Classes

Export classes from real module/interface instances using the original inputs:

```sh
svx export --class 'tb_instance_classes.*.Driver' \
  -f examples/sv_scoped/instance_classes.f --out generated
svx export --class 'tb.lanes[1].agent.Driver' -f project.f --out generated
```

There is no prototype package, Mirror stub or handwritten declaration JSON.
A unique short name is accepted; ambiguity reports concrete instance paths.
Class namespaces still use ::, for example tb.agent.Outer::Inner. Numeric
hierarchy indices are literal and [*] selects array elements. Patterns and
--exclude-class use the same names; --member tb.agent.Driver.method can select
an exact declaring class/member. Imported package selection does not implicitly
add instance-owned targets.

The frontend reuses original top selections from -top/--top-module build
arguments. A concrete target resolves only its owner instead of walking
unrelated DUT subtrees; short names and hierarchy patterns require broader
instance discovery to establish matches and ambiguity. Raw original syntax is
shared within discovery, with before/after input validation kept independent.
--sv-elaboration packages remains the faster path for package/unit declarations,
but cannot resolve instance targets. Read-only inspect still lists lexical
definitions, not elaborated paths.

Each target keeps its native class and evaluated specialization. Python names
retain the original simple name under svx_mirror_instance.<owner>.classes; parent and
child owner namespaces may both expose classes. Source scope/identity details
are defined once in the [manifest contract](SVX_API_REFERENCE.md#manifest-field-inventory).
Bound adapters receive native source/ancestor types through type parameters,
without relocating or redeclaring user classes. Generated source replacements
and the same svx_exports.initialize startup are used as for unit exports.

The [complete example](../examples/sv_scoped/README.md#instance-owned-classes)
has source-only CLI/check/native qualification: same-parameter owners retain
separate live context, another owner has13bit instead of8bit fields, native
construction/inherited fields/static methods/2ns output-inout and original-SV-
handle Python callbacks pass. Interface nonstatic source-only export is also
qualified, including static functions/tasks and inherited protected static
members. Static interface gateways are inserted into the original interface's
source copy and initialized by the same startup, without allocating a source
object. Scalar owner-parameter guards keep each gateway in its matching
specialization; string, real and four-state scalar parameters are retained.
For owner type parameters, SVX compares the elaborated native type before
instantiating a gateway. An owner may close with a macro that expands only to
its closing keyword. See the
[typed interface fixture](../tests/integration/instance_owner_type_parameters.sv).
Structured value parameters, library-only owner replacement and macros
that expand to several owner declarations still need additional placement support.
Same-owner named values follow the runtime-value rules above; native class
handles follow the [source-owner handle rules](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#native-source-owners).
Owner-local VIF constructor/member/method handles also use the same typed
endpoint path; see the [qualified operation scope](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#owner-local-virtual-interfaces).
VIF member typedefs are resolved in the native interface scope using the existing
handle analysis; supported structural aliases need no extra declaration JSON or
export target. Package-callable-only exports use this same enrichment path.
Parameterized VIF handles resolve defaults, value/type arguments and modports
against each actual specialization. Different widths and array lengths retain
separate endpoint identities; equivalent default/explicit forms share one.
See [parameterized VIF identities](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#virtual-interface-handles).
See the [VIF operation type rules](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#owner-local-virtual-interfaces)
for supported nominal values and handle directions, and for operations that
require integrated output. In a shared compilation unit, a package export can
combine alternating lineage with package functions and tasks. Their call
records follow native type declarations, so package enum and struct values
work without changing the original definitions. Class fields and methods can
also use native enum and struct values across packages in the same compilation
unit. SVX places records after their native type declarations and before the
bridge that first uses them. A type used only by a later derived class can stay
in that class's package; later bridges import existing shared records instead
of declaring a second SV record type. Use `--sv-compilation-unit` when the
packages are supplied as separate files in one unit.

Package functions and tasks in this layout can also exchange scalar package
class handles without making their classes additional export targets. VIF
handles and supported handle collections use the same typed adapters as
class bridges. See the [VIF placement rules](CROSS_LANGUAGE_HANDLE_ADAPTERS.md#virtual-interface-handles).
Every native type must be visible to each class bridge that actually uses it.

## Lexically Visible SV Ancestors

An instance-owned class can inherit an accessible class in the same compilation
unit, or in its enclosing module/generate scopes. These are native SV inheritance
edges, not new cross-language boundaries. Module/interface/program/generate
targets with a compilation-unit base, and generate targets with an enclosing
module base, have native qualification. Base and derived class-owned enums,
packed structs, inherited live fields, static methods and output/inout tasks
keep their native definitions and normal construction order.

For example, with SharedBase declared at compilation-unit scope and Driver in
tb.a/tb.b, select both to obtain their Python type relationship:

```sh
svx export --class SharedBase 'tb.*.Driver' -f original.f --out generated
```

Inside an initialized Python entry:

```python
from svx_mirror_unit.unit_0 import SharedBase
from svx_mirror_instance.tb.a.classes import Driver

assert issubclass(Driver, SharedBase)
item = Driver(7)
assert isinstance(item, SharedBase)
```

Only the complete native Driver object is allocated; its original new function
calls the SV base constructor. Inherited Python descriptors address that same
object, rather than creating another member entity or base object. A Python
subclass override still receives a virtual call through the original SV base
handle, and super() invokes the native implementation.

Selecting only Driver retains its full base_lineage and inherited surface, but
does not create an independent callable SharedBase mirror/factory. Required
SharedBase.State/Packet value declarations may still be exported. Exact class
selectors follow required ancestor owners in the existing semantic compilation;
this does not enable an unrelated full-hierarchy scan or extra export targets.
See the [source fixture](../tests/integration/lexical_ancestry.sv).

This does not make declarations in independent compilation units or unrelated
instances visible. Cross-owner type-parameter placement remains separate work.
Visible ancestor/descendant nominal types whose native spellings shadow each
other currently diagnose a missing qualified-alias layout; they are not merged
or rebound to a different width. As with other export failures, discovery may
have published its manifest before a later generation diagnostic.

## Generate-Owned Classes

Classes inside active generate blocks use the same export command and original
build inputs. For the complete [generate example](../examples/sv_scoped/README.md#generate-owned-classes):

```sh
svx export --class 'tb_generate_classes.*.lane[*].active.Driver' \
  -f examples/sv_scoped/generate_classes.f --out generated
```

The class remains in its original generate block. Local adapter classes, call
records and factories are inserted into source copies; no native class type is
passed out through a bound module's type parameter. Startup is still a single
svx_exports.initialize. The example verifies six real owners,8/9/13/14bit
fields, constructor/state independence, inherited statics, a1ns output/inout
task and original SV-handle virtual callbacks into Python.

Scalar enum members and call values use local typed conversion packers in the
original generate owner. These delegate bytes and offsets to the ordinary
SvTypes bit codec through an equal-width temporary, then cast locally back to
the original enum. The enum is not relocated or replaced by another stored
field, and its SvTypes identity, encoding descriptor and call prototype remain
unchanged. No extra CLI setting or type JSON is required. The
[enum source fixture](../tests/integration/generate_enum_classes.sv) covers
parameter-dependent9/70bit signed enums, constructors, live fields, static
results, function/task output/inout and virtual methods. Native qualification
also checks callbacks through the existing explicit object handoff and enum
fields combined with restricted VIF/typedef operations. Enum-containing
collections and generate-owned struct runtime layouts use the same existing
SvTypes codecs and source-owner bridge.

For a complete project, export the original filelist of
[Generate Runtime Values](../examples/sv_scoped/README.md#generate-runtime-values).
It keeps enum, packed struct, fixed/dynamic arrays, enum queues, string-indexed
struct maps and nested map-of-queue fields in their original Driver class inside
generate. Native8/13bit owners verify whole and addressed writes, unchanged
siblings/empty containers, X/Z readback through original SV getters,
constructors/static calls, output/inout tasks and enum/struct/array virtual
callbacks with Python super(). Only Driver is selected; required named values
are discovered automatically, and unused intermediate container aliases are not
extra Python export targets. This qualification covers the shown same-owner
module-generate layouts, not arbitrary owner type parameters, cross-owner native
dependencies or alternating owner lineages.

Parent parameter guards are captured before each child generate construct.
Genvar guards are evaluated in their own lexical scope, so an inner localparam
with the same name does not change which original lane is selected. Both module
and interface containers and unnamed explicit begin/end blocks have native
qualification. Implicit genblk names come from actual elaboration; inspect
continues to show lexical anonymous markers, not invented runtime paths. A
unique short class name can discover the concrete path automatically. Inactive
branches are never export targets.

Keep the artifact's source replacements and compile order, and do not compile
originals a second time. Parameterized owner type/structured values, late
parameter guard placement, single-item generate constructs without begin/end,
macro anchors and library-only source replacement remain unfinished layouts.
These diagnose explicitly; they are not permanent restrictions on legal SV.

## Program-Owned Classes

Use the same original-input workflow:

```sh
svx export --class 'tb_program_classes.*.Driver' \
  -f examples/sv_scoped/program_classes.f --out generated
```

Original classes and complete adapters remain in the program; no module is
instantiated inside it and no external caller references a program-local type
or function by hierarchy. Generated owner callbacks register with the existing
SV inheritance registry. svx_exports.initialize dispatches these callbacks just
as it does for module/interface/generate owners.

Program declaration initialization occurs after a module's active-zero initial
process can start. Therefore selecting program targets makes initialize a task;
call it from initial/task code after svx_init and before loading/starting Python.
It waits on the native registration event at the same simulation time, rather
than polling, inserting a fixed delay or using Python async execution. The
artifact records timing=task. Without program targets the entry stays a function.
Keep the original program's own initial/$finish behavior; the exporter does not
add a process that keeps it alive or change its lifetime.

The [complete example](../examples/sv_scoped/README.md#program-owned-classes)
verifies time-zero startup, same-parameter independent owners, native fields,
inherited static methods, a1ns output/inout task and virtual dispatch from an
original SV class handle back into Python. It configures program state through
exported methods, not illegal external variable access. Program generate owners
use the same local-adapter and initializer contract. Complex owner/source layouts
listed above remain unfinished, not a separate public API.

## Integrated Source Output

For direct SV exports, one command can discover the API and generate an
integrated source copy:

```sh
svx export --package drivers_pkg -f project.f --integrated --out generated
```

Single-input and shared-compilation-unit builds write generated/sv/source.sv
instead of generated/mirrors.sv. Multiple independent compilation units instead
write ordered generated/sv/units/000000_<name>.sv, 000001_<name>.sv, and so on,
one per supplied input. Compile these in place of the supplied original SV
inputs, never alongside them, preserving the original independent/shared unit
semantics. Do not combine independent files into one include wrapper. Python
imports remain under generated/python. With `--audit`, compatibility metadata
is written to generated/artifacts.json.
The original sources are not edited; active includes are copied with logical
source locations, and original classes/types stay in their original package and
lexical scope. The normal bridge renderer supplies the same Python/SV contract,
not another inheritance implementation. The complete call-record package follows
the original native packages, so native enums/nested value types exist before
record aliases and codecs refer to them. Bridges follow the last original
package and precede subsequent top modules/units, including the explicit
svx_exports_pkg::initialize startup entry described above.
No duplicate native class or value declaration is created by relocation.

This direct layout covers selected SV classes, nested classes/class aliases,
standalone supported value types/constants and package callables. It also
preserves normal Python subclass callbacks through the generated native mirror.
It does not yet implement owner-scoped records for alternating source-managed
lineages that use automatically derived values/package callables; such requests
report the unfinished layout instead of emitting invalid forward references.
Multiple independent units currently support this direct SV layout; alternating
cross-language source-managed chains still require the supported shared-unit
layout and owner-local record work described above.

The artifact adds source_replacements, an ordered list of objects with sources
(original inputs) and output (generated replacement), plus
systemverilog_compile_order. Every path is relative to the artifact directory.
A shared-unit replacement lists all original inputs; independent replacements
each list one input. Use this mapping in the original build recipe rather than
guessing which files to remove or sorting filenames independently. Preserve
original macros/includes/options and compile the runtime first unless it is
already among the original inputs. The generated ownership inventory, --check,
obsolete-file cleanup and --incremental no-op reuse cover every replacement.

The underlying inheritance-gen command also supports qualified same-package or
already supported alternating language chains:

```sh
python -m svx inheritance-gen \
  --manifest inheritance.json \
  --sv-source bus_if.sv --sv-source drivers.sv --sv-compilation-unit \
  --python-out generated/python --sv-integrated-dir generated/sv \
  --artifact-manifest generated/svx-artifacts.json
```

Compile generated/sv/source.sv instead of the listed originals, never both.
Runtime packages precede it. Input order, definitions and include paths must
match the project build. Use --sv-compilation-unit only when the original build
actually shares a compilation unit. Direct SV targets preserve independent units
without this flag; shared-unit alternating chains retain their existing path.
--sv-integrated-dir, --sv-stage-dir and --sv-out are mutually exclusive.
Integrated mode produces copies of supplied source units; it is not a request
to infer every class as a generation target. Original sources are not edited.

Original -f/-F filelists, compiler argv, definitions, includes and ordered lazy
libraries can supply this context directly; see [Build Inputs](SVX_BUILD_INPUTS.md).
Do not maintain a second hand-expanded dependency list just for SVX.

## Source Evidence

`inheritance-manifest` (also used by `export --audit` and `export --incremental`)
writes the normalized manifest and a sibling
<manifest-name>.svx-discovery.json. Keep them together. The record binds the
manifest contract to selected source paths, source bytes and parsing context.
Generation validates this evidence before materializing classes or codec factories.

Ordinary Python dependencies compiled during discovery are recorded automatically;
they do not need a duplicate explicit file list for generation. Generation also
records ordinary user imports compiled while materializing codecs and adapters.
--python-source FILE audits additional explicit files without importing them.
It fingerprints bytes but cannot certify which bytes created an old cached class.

Audited filesystem imports compile current source instead of trusting timestamp/
size bytecode caches, including parent imports and lazy codec imports. Imported
bytes and consumed input selections are checked again before results are returned
or files are published. A change or disappearance rejects the command. Source
guards do not undo arbitrary Python import/codec-factory side effects, lock the
filesystem, or create a transactional source snapshot.

Repeated imports reuse path resolution only within that audited operation, with
file identity/metadata checks invalidating the lookup when its target changes.
This does not cache source acceptance: framework membership and consumed-source
evidence are still checked on each import, and source-byte validation remains
independent. It does not authorize previously unverified cached user modules.

Cached user modules require current validated prior evidence. A changed or
unaudited cached definition requires a fresh command process, not hash editing
or a new explicit source flag. Fresh processes recompute ordinary import sets
and retire unused dependencies. Standard-library, SVX, SvTypes and parser
implementation imports are not automatic application records; explicit sources
and consumed-source overwrite/stability protection remain in effect. Installed
third-party packages and same-name user modules are not blanket-excluded.

Checks replay file-backed Python module selection, participating namespace
ancestors and their ordered directories. They also replay selected SV includes,
ordered source units, macros and compilation-unit mode. A newly preferred module,
header or library candidate invalidates old evidence even if old files still
exist or have identical bytes. Rediscover old records lacking these inventories.
SV-backed validation needs the manifest optional dependency even when generation
does not repeat --sv-source. Custom importers, arbitrary existing object references,
dynamic package-path changes and unrelated external build inputs are not certified.

## Publication And Ownership

Discovery prepares changed manifest/record files before publication. A handled
publication error attempts to restore previous bytes, permissions and timestamps
and remove newly published members; incomplete recovery reports saved originals.
This pair publication is not crash-atomic or multi-writer-safe. Use one writer
per output pair. Readers reject mismatched or incomplete evidence.

Generation validates contracts, renders metadata and preflights paths before
replacing output. Each manifest uses dedicated generated roots. Inventories and
the previous artifact identify owned files; only obsolete entries with matching
generated headers, hashes and current-root ownership can be retired. Modified
files, reassigned outputs and unrelated user files are preserved or rejected.
Do not delete inventories to bypass a conflict or redirect packages with symlinks.
Absolute/traversing paths, duplicate identities and noncanonical inventory entries
are invalid. The gate checks the inventories themselves, not only bridge text.

Generated-file replacement is atomic per file, not across the complete output set.
After interrupted generation, rerun generation and check before building. Lost
inventories can be reconstructed from valid artifact ownership; if both ownership
records are lost, the generator cannot infer historical ownership automatically.

## Recovery And Diagnostics

Expected CLI declaration/filesystem errors report a location and reason and return
2. Put --debug before the subcommand for their traceback. Unexpected implementation
errors retain tracebacks without that flag.

For stale source, rerun discovery then generation in a fresh process. If only
recorded Python inputs changed, refresh records without rewriting matching bridges.
For damaged artifact metadata, restore a known-good copy; if none exists, preserve
the damaged metadata for diagnosis, remove only that generated artifact manifest
and regenerate from the full inputs. Keep inventories and handwritten sources;
do not clear the generated tree. Missing discovery provenance requires rediscovery,
not fabrication of a replacement record.

## Frontend Scope And Cost

Python modules provide explicit decorated declarations. CLI selectors or SV
metadata select exposed classes/members; supplied sources validate semantic kinds, directions,
types, qualifiers, inherited members, typedefs and closed specializations.
Native handle metadata does not add referenced classes as generation targets.
Source discovery is not arbitrary whole-project class inference or proof of every
initializer, policy, source form or codec implementation. Exact inheritance rules
belong to [Lineage](CROSS_LANGUAGE_INHERITANCE_LINEAGE.md); opaque handles and VIF
views belong to [Handle Adapters](CROSS_LANGUAGE_HANDLE_ADAPTERS.md).

Refresh cost includes Python imports/codec materialization, SV parsing and source
selection, manifest checks and adapter generation. It grows with the observed
graph and filesystem latency. Unchanged output timestamps avoid recompilation;
they do not make checks constant-time. Measure the entire refresh/check/run path
on the actual project, not only the number of requested classes.

Importing build inputs preserves source/filelist order while using set-based
duplicate checks, avoiding a quadratic scan of large source lists. Filelists,
environment expansion and filesystem paths are still read again for validation;
this is not cached compiler configuration. Exclusion-path matching runs only
when `--exclude-source` is supplied and resolves each candidate once per match.

Within one `inheritance-manifest` discovery operation, source consumers share
raw syntax trees and their source manager. Class ancestry, value selection and
instance discovery also share the default semantic compilation when the actual
syntax trees, library context and elaboration mode are identical. Python Proxy
placeholders are enriched separately for each discovery context; semantic probes
use separate compilations rather than adding checks to the shared source graph.
Generation-time native-handle and virtual-interface enrichment has its own
semantic analysis scope. On replayable, stable inputs, initial dependency capture
owns the raw syntax trees and their source manager. Discovery and generation
borrow these same trees only after fresh content/include/library validation and
exact parser-option matching. They do not share mutable semantic compilations.
Immutable class-declaration facts are shared with their owning raw tree as well;
returned fact dictionaries remain separate, and imported-base/alias resolution
still uses the current semantic context rather than a cached resolved graph.
Within an analysis scope, declaration inventory and target selection also share
immutable package-import names for the exact same syntax node. Imports inside
subroutines remain dependencies; only the inventory's declaration walk skips
subroutine bodies, whose local declarations are not externally named export
targets. Distinct trees and later analysis scopes do not share these import facts.
Python Proxy member enrichment is reapplied for the current declaration context.
In the explicit audited workflow, initial and final input observations independently re-read current source bytes
and replay parser-recorded include/library lookups. Within one CLI operation,
discovery and generation may reuse a proven dependency graph after those fresh
checks; changed or non-replayable selections use the full parser path. This does
not accept a tree after its source or lookup choices have changed. The observation
scope ends with the command; it is not changed-unit AST incrementality or a
persistent parse cache. Opt-in unchanged-result reuse remains a separate layer.
Within one manifest normalization, identical intrinsic SvTypes bindings reuse
their validated immutable metadata. Mutable codec/field instances and user-defined
type bindings are not shared by this optimization, and the metadata table ends
with that normalization. Class-owned value aliases are registered on demand:
pending class views are expanded in their original order before a named-value
lookup, while explicitly selected values retain their ordinary discovery path.
This avoids traversing unused factory/type-alias graphs for class-only exports;
it does not trim selected classes, their lineage, or referenced value types.
For SV-only discovery selections, provenance validation can use one fresh proof
replay to check both the recorded byte digests and the current include/library
choices. It does not immediately hash those same SV files a second time within
that validation. Each later validation still reads current bytes again; missing
or invalid proofs retain the ordinary source checks and parser fallback. Python
module selections retain their independent validation path.
Source-copy integration can borrow the explicit root trees and physical buffer
IDs from the same proof, retaining original source order and compilation-unit
grouping. Original roots are recorded before demand-driven library loading;
library units stay separate from source replacements. Caller-provided text must
match each retained buffer exactly, in addition to the fresh dependency/lookup
and parser-option checks. Transformed or newline-normalized text, ambiguous root
ownership, and unmatched groups fall back to parsing the provided text. No old
source manager is overlaid or updated with new file contents.
Explicit external source managers and parser options that cannot be verified
retain their independent parser path. Expanded includes, generated scaffolds,
source-copy placement and semantic probe snippets may still require their own
parsing; raw-source reuse is not a claim that all generated-text processing
disappears or that end-to-end time necessarily improves.
Proof contexts use the current physical identity of existing include directories,
so equivalent path spellings can share dependency observations. Directory order
and duplicate entries remain intact; the actual compiler inputs are not rewritten.
Unresolvable directory paths retain their spelling, and symlink retargeting is
checked again on later observations.
Non-replayable selections remain uncached and use the dependencies from that
fresh parse without parsing them a second time. A source/lookup change detected
during capture still forces another fresh parse rather than accepting old data.

### Selected Source Declarations

The frontend imports decorated Python modules and consumes explicit SV JSON
declaration metadata or direct class/package selectors. `--sv-source` supplies
semantic context and VIF declarations; it alone does not select export targets.
Direct selection discovers accessible members and SV constructor signatures.
Python constructor parameters come from declarations, not arbitrary `__init__`
bodies. Selected methods retain effective virtual/static/pure-virtual
qualifiers. Conflicting source metadata rejects before manifest replacement;
local members cannot be exposed, while protected members use derived gateways.

`--python-module` selects decorated classes defined in that module, not classes
merely re-exported by its `__init__.py`. Select the defining module. Mirror-only
stubs supply discovery context but are not export targets. A zero-target error
identifies these cases; adding sources alone does not select a class.

For the explicit Python declaration frontend, enum and packed-struct discovery reuses concrete public SvTypes
declarations visible in the selected Python modules or their ancestor modules.
It compares ordered members/values or fields and recursive width, signedness
and state domain with SV. A typedef retains its native spelling but uses the
underlying value's SvTypes identity. Missing or ambiguous matches need explicit
metadata. Direct SV selectors instead synthesize the public declarations and
their required dependencies, as described above.

A parameterized SV class must resolve to a closed specialization. Default
integral/string value parameters and named class typedefs are discoverable;
localparams are not specialization arguments. X/Z-containing integral values
cannot be flattened to manifest integers and need explicit metadata. A named
typedef such as `typedef Base#(byte, 4) ByteBase;` supplies a stable class identity
without generating the template as another target. Different named
specializations stay distinct. Inline non-default bases need a named typedef
or explicit specialization metadata, not substitution with a default instance.

Specialization `sv_type` metadata accepts SV type syntax, including packed
dimensions (`bit [7:0]`, `logic signed [1:0][15:0]`) and qualified names.
Complex type syntax is checked with the optional `manifest` parser dependency,
not a character whitelist. Project sources still determine semantic validity;
accepting a type expression does not imply support for every value codec.
Canonical SvTypes collection and packer descriptions are interpreted through
SvTypes declaration/template APIs, not parsed verbatim as native type source.
Invalid types report their original spelling, manifest field path and enclosing
class. Member errors also identify their method/parameter or field; loading a
manifest adds its filename. Source syntax errors include the diagnostic reason,
line/column and offending source line.

Native handle typedefs and closed defaults are normalized across fields,
constructors, formals/results and Python declarations. A named closed class
typedef supplies its RemoteRef target identity; unnamed parameterized handles
need explicit identities. Alias-only edits preserve matching manifests;
incompatible static types for one target reject. Source-absent opaque types keep
their explicit spelling and are not source-validated. These handle rules do not
turn referenced classes into generation targets; see
[Handle Adapters](CROSS_LANGUAGE_HANDLE_ADAPTERS.md) for endpoint support.

## Evidence Format

The manifest's discovery_provenance has schema_version and a canonical relative
path. The referenced record has schema_version, contract_sha256, sources and
configuration. Source entries use unique canonical relative paths and lowercase
SHA-256 digests. The manifest/record cannot be their own source dependencies.
The contract digest covers sorted compact ASCII JSON without the provenance key.

Configuration retains python_modules, python_selections, python_namespaces,
python_sources, sv_declarations, sv_sources, sv_dependencies, sv_predefines,
sv_undefines, sv_include_dirs and source_mode. Selection records pair module names
with source paths; namespace records pair module names with ordered directory
paths. Imported original build recipes are replayed as described in Build Inputs.
Applications must not hand-author these records to certify cached definitions.

Generated artifact metadata can be inspected for public generated type names.
Call records, constructor envelopes, object IDs, registration functions and
field-operation envelopes remain private ABI, not application extension hooks.
The API reference owns their public/private classification.
