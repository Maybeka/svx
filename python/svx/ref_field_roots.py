"""Typed field-capture entries that retain an originating callback's roots."""

from dataclasses import replace
from .generated_names import sv_name_scope


def capture_name(method):
    if method.timing == 'function' and method.ref_controller_id is not None:
        return method.ref_controller_id.removesuffix('_controller')
    return method.ref_capture_id


def entry_name(method):
    return capture_name(method).replace('_svx__ref_capture_', '_svx__capture_roots_', 1)


def interface_type(method):
    from .ref_roots import receiver_types
    types = receiver_types(method)
    return ('svx_call_records_pkg::' + capture_name(method)
            + ('#(' + ', '.join(types) + ')' if types else ''))


def emit_interfaces(methods):
    lines = []
    controllers = set()
    captures = set()
    for method in sorted(methods, key=lambda item: item.ref_capture_id):
        if method.timing == 'function':
            if capture_name(method) in captures:
                continue
            captures.add(capture_name(method))
            from .ref_function_fields import controller_name, emit_interfaces as emit_function_interfaces
            identity = controller_name(method)
            lines.extend(emit_function_interfaces(method, include_controller=identity not in controllers))
            controllers.add(identity)
            continue
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        types = ', '.join(f'type T{i} = int' for i in range(len(refs)))
        formals = ', '.join(f'{p.direction} T{i} _svx__source_{i}' for i, p in enumerate(refs))
        lines.extend([f'  interface class {method.ref_capture_id}#({types});',
                      f'    pure virtual task {entry_name(method)}(',
                      '      input string field_id, input svx_pkg::svx_field_operation operation,',
                      '      input svx_pkg::_svx__ref_service_endpoint endpoint,',
                      '      input svx_pkg::_svx__ref_service_leases leases, ' + formals + ');',
                      '  endclass', ''])
    return lines


def root_formals(method):
    from .inheritance import _sv_parameters
    roots = tuple(replace(p, name=f'_svx__source_{i}') for i, p in enumerate(
        p for p in method.parameters if p.direction in {'ref', 'const ref'}))
    return _sv_parameters(replace(method, parameters=roots)), ', '.join(p.name for p in roots)


def field_capture_codec(binding, facts=None):
    """Reuse eligibility facts, never a mutable codec between callback emitters."""
    cache = facts if binding.svtypes_identity_json is not None else None
    if cache is not None:
        try:
            previous = cache.get(binding)
        except TypeError:
            cache = None  # Preserve legacy/unhashable declaration behavior.
        else:
            if previous is not None:
                return previous, None
    from .inheritance import _codec_from_spec
    from .ref_layout import has_moving_elements
    codec = _codec_from_spec(binding.runtime_spec())
    moving = has_moving_elements(codec)
    if cache is not None:
        cache[binding] = moving
    return moving, codec


class FieldHolderProfiles:
    """Class-local semantic keys shared by planning and holder emission."""

    def __init__(self):
        self.sources = {}
        self.sequences = {}
        self.descriptions = {}
        self.profiles = {}

    def key(self, source):
        previous = self.sources.get(id(source))
        if previous is not None:
            return previous[1]
        from .inheritance import Method, Parameter

        roots = tuple(p for p in source.parameters if p.direction in {'ref', 'const ref'})
        targets = source.ref_native_candidates or (source, *source.ref_native_methods)
        previous = self.sequences.get(id(targets))
        if previous is None:
            descriptor = tuple((target.canonical_id, target.ref_receiver_id, target.ref_native_receiver,
                                target.timing, target.is_static) for target in targets)
            try:
                hash(descriptor)
            except TypeError:
                return None
            target_index = self.descriptions.setdefault(descriptor, len(self.descriptions))
            # Retain frozen sequences; equal distinct sequences still intern.
            frozen_targets = type(targets) is tuple and all(type(target) is Method for target in targets)
            if frozen_targets:
                self.sequences[id(targets)] = targets, target_index
        else:
            target_index = previous[1]
            frozen_targets = True
        profile = roots, source.timing, source.is_static, target_index
        try:
            hash(profile)
        except TypeError:
            return None
        index = self.profiles.setdefault(profile, len(self.profiles))
        if (type(source) is Method and type(source.parameters) is tuple and frozen_targets
                and all(type(parameter) is Parameter for parameter in source.parameters)):
            self.sources[id(source)] = source, index
        return index


def accessor_timings(sources, *, holder_profiles=None):
    if len(sources) < 2:
        return ()
    profiles = {'function': set(), 'task': set()}
    for source in sources:
        if source.timing == 'function':
            profile = capture_name(source)
        else:
            if holder_profiles is None:
                holder_profiles = FieldHolderProfiles()
            profile = holder_profiles.key(source)
            if profile is None:
                profile = 'legacy', id(source)
        profiles[source.timing].add(profile)
    return tuple(timing for timing, shapes in profiles.items() if len(shapes) > 1)


@sv_name_scope()
def emit_providers(owners, generated_name, *, lease_definitions_out=None):
    sources = {}
    for source in sorted((source for owner in owners for source in owner.ref_callback_sources),
                         key=lambda item: item.canonical_id):
        sources.setdefault(capture_name(source), source)
    if not sources:
        return [], [], ()
    from .inheritance import _emit_sv_field_ref_helpers
    from .ref_root_leases import FieldLeaseDefinitions

    helpers, entries, interfaces = [], [], []
    helper_cache = {}
    function_leases = {}
    field_facts = {}
    holder_profiles = (FieldHolderProfiles() if any(source.timing == 'task' for source in sources.values())
                       else None)
    lease_definitions = FieldLeaseDefinitions(f'_svx__field_{generated_name}_ref_calls',
        accessor_timings=accessor_timings(sources.values(), holder_profiles=holder_profiles))
    for source in sorted(sources.values(), key=lambda item: item.ref_capture_id):
        if source.timing == 'function':
            from .ref_function_fields import emit_provider
            body, capture = emit_provider(owners, generated_name, source,
                                          shared_leases=function_leases, field_facts=field_facts,
                                          lease_definitions=lease_definitions)
        else:
            body, capture = _emit_sv_field_ref_helpers(owners, generated_name,
                callback_source=source, helper_cache=helper_cache, field_facts=field_facts,
                lease_definitions=lease_definitions, holder_profiles=holder_profiles)
        if capture:
            helpers.extend(body)
            entries.extend(capture)
            interfaces.append(interface_type(source))
    if lease_definitions_out is not None:
        if lease_definitions.lines or lease_definitions.dispatchers:
            lease_definitions_out.append(lease_definitions)
        return helpers, entries, tuple(interfaces)
    return [*lease_definitions.emit(), *helpers], entries, tuple(interfaces)
