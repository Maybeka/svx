# Changelog

All notable changes to SVX are documented in this file.

## Unreleased

- Require pyslang 12.2 or newer within major version 12 for the optional
  `manifest` extra. Preserve include lookup replay and source locations with
  the new bindings, and provide a CentOS 7 dependency wheel build recipe.
- Reuse repeated held-variable Ref binding definitions through typed auxiliary
  mixins, retaining implicit receivers, live aliases and nonvirtual native calls.
  Keep unique binding shapes inline and preserve per-invocation state.
- Share native Ref binding suffixes after their held actual is no longer used,
  retaining selected live references, const aliases and task lifetimes without
  additional forwarding calls. Keep tails inline when only one type can use them.
- Prepare typed slots once per native Ref signature, retaining explicit held
  type and const permissions, original diagnostic order and one direct call.
- Share per-call state declarations and the direct native invocation across one
  method's different held-type Ref adapters through a local base class, without
  extra objects, forwarding calls or shared mutable state between invocations.
- Share receiver and typed-slot preparation between mutable and read-only Ref
  call entries, retaining mode-specific permissions and direct native binding.
- Reuse the existing read-only Ref binding tail after the last formal that
  needs a writable held actual, preserving aliases without copying values.
- Reuse compatible native Ref root routes across differently named source
  parameters, preserving public signatures, original argument positions and
  fixed-member layouts instead of generating duplicate helper families.
- Share identical native root Ref target calls within their original class and
  static context, retaining each source's real-argument selection and lifetime.
- Avoid schema and fingerprint construction when classifying known scalar Ref
  layouts; retain recursive layout checks for containers and composite types.
- Reuse existing scope-independent field Ref bindings directly from method
  holders, without duplicate native selection chains or new runtime wrappers.
- Share compatible zero-time Ref argument-selection chains for native function
  targets across function and task callers, retaining task holding lifetimes.
- Reuse compatible native-function Ref call helpers across function and task
  callbacks, preserving static and instance boundaries and direct calls.
- Reuse complete static Ref binding plans before rendering repeated selection
  functions, preserving the generated source and native type boundaries.
- Keep task Ref request decoding, cancellation handling and lease operations in
  one shared runtime implementation, leaving typed variable selection and native
  method calls in the generated code.
- Remove unused native Ref forwarding arguments and directly reuse complete
  compatible dispatchers within each owner, without adding a call layer.
- Share repeated field-Ref target routes within their original definition scope,
  retaining native argument declarations, per-source exception branches and
  diagnostics. Small tables and anonymous or dependent native types stay inline.
- Reuse typed native-call selection stages across task field holders as well,
  keeping task/function definitions separate and preserving the original live
  activations, simulation delays, cancellation ownership and diagnostics.
- Share identical typed argument-selection stages and native target calls across
  function field holders in one stateless definition scope, instead of cloning
  each target graph for every originating Ref signature. Calls remain direct;
  actual variables, source diagnostics and holding lifetimes stay independent.
- Share field-borrow services between compatible function callbacks without
  original Ref arguments, retaining each method's public signature, identity,
  per-call state and native implementation.
- Keep fixed-only synchronous Ref pump state in a local structure passed by
  reference, without allocating a holding object or lease registry. Moving
  captures and tasks retain their existing lifetime-managed state.
- Share complete compatible function Ref holding families and field-provider
  interfaces, retaining per-call aliases, source diagnostics and cleanup without
  adding a dispatcher. Root-only callbacks, including fixed scalar Ref, do not
  need field interfaces or broader borrowing capabilities.
- Keep the actual selected field identity in shared function-field diagnostics.
- Share equivalent typed root Ref accessors within each generated SV class,
  passing the original caller's diagnostic context explicitly and retaining
  native type/layout, const, handle and static boundaries.
- Share compatible function Ref controllers by complete closed prototypes,
  field layouts and native target sets, retaining per-call origin and separate
  capture interfaces instead of duplicating the same target table per source.
- Call shared captured-Ref implementations directly from task and function
  holders, removing forwarding-only routines while preserving caller context.
- Share identical own-receiver and foreign-receiver typed Ref helper families,
  retaining dynamic receiver selection, complete target prototypes and timing
  boundaries; untyped native calls keep their class qualifiers.
- Format original-root dispatch cases once per function Ref emitter instead of
  rebuilding identical labels and calls for each holding loop; output is unchanged.
- Index native Ref compatibility candidates by validated type name before the
  full native, encoding, handle and const checks, including nested fixed-member
  candidates; retain all field identities, paths and array bounds.
- Forward field-held function Ref root operations through the existing typed
  controller once, removing duplicated route tables and their obsolete text-macro
  optimizer while preserving live aliases and native target checks.
- Omit unused request encoders and response decoders from private call records,
  retaining constructor argument encoding and the full SvTypes codec API.
- Extract Ref source roots, fields and target parameters once per native-call
  binding pass instead of rebuilding them for each method pair; generated code
  and native compatibility checks are unchanged.
- Avoid instance declaration inventory traversal for exact package-qualified
  class export targets; short names, patterns and instance paths retain discovery.
- Reuse canonical type keys within each generated Python contract file instead
  of serializing the same live specification repeatedly; no cross-command cache.
- Extract class methods, constructor and fields in one member pass, avoiding
  repeated signature parsing when constructors are absent or declared late.
- Use deterministic `scandir` traversal for framework fingerprints while
  retaining fresh two-pass content verification and directory-symlink boundaries.
- Reuse the validated discovery model within audited export, checking its
  on-disk manifest and provenance before generation.
- Reuse CLI output preflight results during publication; independent writers
  still perform ownership, obsolete-file and manual-edit checks.
- Report framework fingerprint costs separately in export timings.
- Materialize internal call-record declarations once, and reuse a concrete field
  codec through accessor and addressed-operation emission.
- Avoid per-field relocation parsing when type-reference generation is disabled;
  the enabled mode retains its AST rewrite and owner-dependency checks.
- Preserve legacy custom codec factory signatures when applying transport-only
  policies, without changing shared declaration defaults or retrying factory errors.
- Retain exact native integer queue types for whole-value replacement, including
  byte/shortint and unsigned forms, while preserving fresh element storage and
  the existing Ref lifetime behavior in both generation modes.
- Reuse native class spellings and lexical paths within their owning semantic
  analysis, retaining compilation lifetimes while keeping alias and instance
  selection live; no reuse of changed semantic graphs across commands.
- Publish already-built source value annotations during discovery while retaining
  schema and identity validation; codegen-name views remain independent.
- Read immutable schema views during deep field emission instead of copying
  complete schema and encoding descriptors for read-only operations.
- Build SV call records within the emitter's existing codegen-name view instead
  of rebuilding all named value declarations in a nested view; standalone
  record construction retains its own isolated view.
- Reuse field codecs in native Ref helper generation, avoid formatting unused
  root formals, and query packed-member metadata only for layouts with members.
  Native layout validation and retained callback-root declarations are unchanged.
- Accept public SvTypes identities containing spaces, including class handles
  with multiple parameters or string parameter values. Type identity and encoding
  metadata still must match the resolved SvTypes declaration exactly.
- Share equivalent typed Ref routing bodies within each generated SV class,
  preserving public method entries, slot lifetimes and caller-specific diagnostics.
  This avoids severe generated-text and memory growth with many compatible Ref
  methods. Equivalent private call sites reference the shared route directly;
  classes without Ref callbacks do not load the sharing machinery.
- Reuse compatible stateless field-holding helpers across task callbacks of the
  same owner, passing caller identity explicitly and retaining separate runtime
  storage and capture lifetimes.
- Share compatible static captured-value routes between function field helpers,
  retaining their existing typed controllers and individual synchronous loops.
- Reuse fixed Ref subslot facts within binding and generation operations, and
  skip object-field traversal for routes that only consume original parameters.
  Native types, field identities, directions and generated output are preserved.
- Omit unused source arguments from private typed Ref root routes and share
  equivalent remaining implementations, preserving original selectors, decoder
  layout, callback argument lifetimes and external slot/field forwarding.
- Avoid repeated route-label searches, receiver-capability scans and projection
  queries for identical Ref prototypes; reuse immutable parameter lists only
  within the current generated class, without changing emitted source.
- Share compatible captured/root Ref selector and terminal stages within a
  generated class, passing only the actuals and source variables the remaining
  call uses. Original holding activations, selector checks and caller diagnostics
  remain; no extra runtime dispatch is added.
- Share repeated immutable Ref field, method and path tables within generated
  Python support files. Distinct call contracts remain independent; mutable,
  unrepeated or smaller inline values are not replaced by shared constants.
- Reuse field capture eligibility within one owner emission across task and
  function callbacks, avoiding repeated codec construction for fixed fields.
  Actual helper rendering still uses independent codecs when needed.
- Reuse immutable SV collection declarations within their generated-name scope
  and value-type view, avoiding repeated carrier construction and formatting.
  Native aliases, name collisions and call-record qualification remain intact;
  explicit codecs and legacy declarations retain fresh rendering.
- Construct private response records directly when no copy-in fields exist,
  omitting empty response-initializer helpers. Inout values and caller-sized
  DPI output buffers retain their existing request-to-response initialization.
- Index repeated Ref fact and route-name queries by retained immutable owners
  within one generation scope, while preserving structural sharing between
  equivalent declarations and fresh handling of mutable or unhashable inputs.
- Normalize mirror handle arguments before checked Input/Inout preparation,
  including handle collections, without detaching Ref slots or standard variables.
- Preserve the causal Python constructor context across synchronous virtual
  callbacks, including function callbacks using the Ref service dispatcher;
  task callbacks retain independent evaluator lifetimes.

## 1.2.0 - 2026-11-14

- Require SvTypes `>=1.6.0,<2.0.0` for public non-owning codec sessions and
  optional auxiliary diagnostics. Rebuild the native library and SV support
  together with the Python package; the runtime and generator ABIs are unchanged.

- Make detailed inheritance tracing opt-in through `trace_inheritance_calls()`;
  retain original errors and boundary context without collecting successful-call traces.
- Disable automatic coverage and other auxiliary policies on internal call records.
- Keep encoding snapshots in lazily loaded `svx_audits` modules, outside generated
  field declarations and executable contracts; constant imports no longer audit them.
- Make output hash protection explicit with `--protect-generated` (also enabled
  by artifact auditing), preserving output ownership and input-path safety checks.

- Loads generated bootstrap modules and their source dependencies without stale
  timestamp bytecode, matching ordinary runtime module loading.
- Avoids serializing unused field descriptors on the native storage path while
  preserving custom transport metadata.
- Uses the public SvTypes non-owning codec session so unreachable received graphs
  are reclaimed automatically while live objects keep their identities through
  `CodecSession(retain_objects=False)`.
- Updates the migration example's Python and SV value-record retirement and
  corrects Ref, default-audit and current-release documentation.

## 1.1.0 - 2026-11-14

- Adds synchronous bidirectional `ref` and `const ref` across generated instance,
  static and package function/task boundaries, preserving native aliases and
  scoped Python-local storage through public SvTypes APIs.
- Preserves ordinary Python behavior while enforcing explicit Ref lifetime,
  readonly and carrier-escape contracts. Dynamic SV element Ref remains disabled
  unless users explicitly promise stable paths.
- Protects callback/native stacks during kill/disable and handles independent
  SV processes, nested callbacks and non-LIFO completion without stale contexts.
- Fixes cross-package class aliases and packed-range preservation, and updates
  handle fixtures and import auditing for the public SvTypes checked loader.
- Adds simulator information and lazy raw-string plusargs access.
- Resolves the Python interpreter and embedding library together in native
  builds, avoiding a library from a different installed Python minor version.
- Excludes local-only generated example outputs from source distributions.
- Records the qualified 40-scenario Ref contract in the API and Cookbook.
- Requires SvTypes `>=1.5.0,<2.0.0` for its public checked-call and scoped-storage
  APIs. Missing APIs fail with named errors and an installation action.

### Earlier Changes Since 1.0.0

- Adds the public `svx.callbacks` generation interface for synchronous,
  callback-only integrations with an existing SV framework. Consumers declare
  function/task callbacks; generated adapters own companion construction,
  private transport and function-context enforcement.

- Requires SvTypes 1.5.0, including the prior codec, external-storage and field-policy fixes.
  Missing or noncallable normalization/identity APIs fail early instead of
  being misreported as invalid user annotations.
- Checks the explicit `ExpectedType` in experimental `SVX_GET_OBJECT`, rather
  than relying only on the destination variable's potentially broader type.

- Allows `close_instance` to take a cross-language instance directly, retaining
  integer-ID callers and preventing release through a different bound receiver.
  Uses a nonblocking release gateway for function callbacks and rejects waiting
  cleanup hooks.
- Validates SV method parameter/return types semantically during source-backed
  manifest discovery, including expanded ancestors and closed specializations.
  Preserves unpacked declarator dimensions and SV implicit type-group rules.

- Preflights inheritance output paths and ownership before replacing artifacts,
  refusing user-file collisions and parent-symlink directory escapes.
- Reports expected CLI errors concisely with exit status 2; the global `--debug`
  option retains tracebacks, while programmatic exception behavior is unchanged.
- Includes referenced SVG and Excalidraw architecture assets in the source
  distribution and validates published local document links.
- Recognizes SV method parameters declared in the method body, preserving
  their formal order and output directions during source discovery.
- Resolves exposed inherited methods and implicit virtual overrides during SV
  source validation, including package-qualified parameterized bases.
- Uses public SvTypes field-path queries for indexed collection element codecs;
  associative-array key/value codec access still needs public-contract work.
- Checks exposed SV method timing and formal order/directions during source
  discovery, recognizes pure virtual prototypes, and preserves inherited SV
  argument directions/types in VIF methods. VIF void functions are supported.
- Validates closed SV specialization parameter counts and type/value order
  during source discovery, rescans edited source instead of reusing cached
  contents, and does not treat ordinary parser warnings as syntax failures.
- Generates Python views for declared SV-owned fields without redeclaring or
  shadowing their inherited SV storage, including alternating inheritance targets.
- Preserves unchanged output timestamps for the SvTypes CLI generation wrapper
  and manifest migration, not only inheritance artifacts.
- Explicitly classifies experimental object handoff and public raw payload
  entry points separately from private generated/native bridge interfaces.
- Refreshes discovered field codecs after class redefinition and rejects
  collisions with user-defined symbols instead of silently reusing them.
- Retains active child execution state when a process-group handle is collected,
  and drains children before shutdown closes their channels and object registries.
- Removes completed processes' cancellation metadata instead of accumulating it.
- Locates support/native sources beside the imported package for target installs,
  avoiding unnecessary `SVX_SHARE_DIR` setup and mixed-installation discovery.
- Advances the internal runtime/SV ABI to 3 for separate nonblocking gateways,
  including object release; incompatible older libraries and artifacts fail
  initialization.
- Generates typed SV implementation-selection factories for constructible
  Python roots, removing handwritten private-ABI glue from published examples.
- Preserves unchanged generated files and their timestamps to avoid unnecessary
  recompilation during iterative development.
- Separates nonblocking inheritance/field dispatch from task dispatch and enforces
  function-callback restrictions, including constructors.
- Invalidates released projected fields, clears foreign-handle endpoint caches on
  shutdown, and rejects unknown modports during generation.
- Makes process-group kill a cleanup completion barrier and tracks generator-owned
  outputs to remove obsolete artifacts without deleting user files.

## 1.0.0 - 2026-09-29

- Updates the SvTypes integration to the 1.2 public `Bit` and `Logic` codecs.
- Requires SvTypes 1.3 for public SystemVerilog declaration and packer
  rendering used by automatic projected-field manifest discovery.
- Keeps constrained randomization, coverage collection, and UCIS handling in
  SvTypes; SVX transports explicitly prepared typed values without implicitly
  randomizing or sampling them.
- Reorganizes example documentation around current adoption paths and adds
  generated cross-language inheritance and hierarchical signal-access examples.
- Adds manifest-declared SV static-member mirrors with class-level dispatch
  that does not allocate or require a foreign object ID.
- Narrows cross-language inheritance parameters to `input`, `output`, and
  `inout`; `ref` and `const ref` are explicitly outside the SVX ABI.

- Improves generated Python and SystemVerilog inheritance artifacts with
  deterministic provenance headers, structural sections, readable call
  contracts, and boundary comments without changing their runtime ABI.
- Requires the stable SvTypes `1.x` contract and validates its runtime
  capabilities before user code runs.
- Adds deterministic runtime initialization and shutdown states, stale process
  handling, process failure propagation, and initialization rollback.
- Adds declarative inheritance manifest v2, safe v1 migration, `RemoteRef`
  validation, callback-cycle diagnostics, generated artifact hashes, atomic
  generation, and stale-output checking.
- Adds Python decorators, versioned SV declaration metadata, and the
  `inheritance-manifest` command as front ends that normalize to manifest v2.
- Adds generated SvTypes request/response record contracts, completion-time
  copy-out response values, runtime validation of call-record identities, and
  generator ABI 2. Legacy concatenated argument streams are no longer accepted.
- Adds typed channel encoding descriptors, first-use type binding, bounded
  queues, payload limits, and deterministic cleanup.
- Integrates hierarchical access directly into `libsvx`, validates every
  declared path before runtime readiness, and retains SvTypes descriptors for
  each declaration.
- Adds Python/native/SystemVerilog product-version handshake checks and
  reproducible source and wheel contents for Python, SystemVerilog, and native
  consumer builds.
- Adds `native-source` discovery so an installed wheel can build `libsvx`
  without a repository checkout.

## 0.1.0 - 2026-07-12

Initial release of the split SVX repository.

- Provides simulator-hosted Python execution with simulator-owned timing,
  fork/join, error policy, and binary payload channels.
- Uses versioned SvTypes `0.1.x` as the sole typed-value contract.
- Provides generated, manifest-driven cross-language inheritance with typed
  arguments/results, lifecycle handling, and callback-cycle rejection.
- Provides predeclared hierarchical signal read, write, force, and release
  through a direct VPI C service called from an SV DPI context.
- Adds source/runtime installation guidance, CMake install rules, a Python CLI
  entry point, packaged SV support files, and release verification gates.
