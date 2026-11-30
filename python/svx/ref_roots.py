"""Generate typed native calls while original SV ref formals are still alive."""
from dataclasses import dataclass, replace
from functools import cache
import json


def _has_root_formals(method):
    return (not method.is_static
            and any(p.direction in {'ref', 'const ref'} for p in method.parameters))


def _has_source_formals(method):
    return any(p.direction in {'ref', 'const ref'} for p in method.parameters)


def has_native_self(method):
    return method.canonical_id.startswith(('sv://', 'svpkg://')) and not method.pure_virtual


def has_typed_target(method):
    # Python proxies have an SV entry, but not a native base body.
    return has_native_self(method) or (method.canonical_id.startswith('py://') and not method.pure_virtual)


def supports_root_call(method):
    return _has_source_formals(method) and (has_native_self(method) or bool(method.ref_native_methods))


@cache
def _structural_collection(binding):
    identity = getattr(binding, 'svtypes_identity_json', None)
    if identity is not None:
        return json.loads(identity).get('kind') == 'collection'
    if not hasattr(binding, 'runtime_spec'):
        return False
    import svtypes
    from .inheritance import _codec_from_spec
    return isinstance(_codec_from_spec(binding.runtime_spec()),
                      (svtypes.Array, svtypes.DynArray, svtypes.AssocArray))


def _same_native_type(left, right):
    # Python declaration codecs and SV-discovered codecs can describe the same
    # native variable without sharing their Python import spelling.
    if (left.unified_type_name != right.unified_type_name
            or left.encoding_descriptor != right.encoding_descriptor):
        return False
    # Collections have structural identity: a typedef and its expanded native
    # declaration denote the same array type. Keep scalar native checks (e.g.
    # signedness); handle endpoints are checked separately with _same_handle.
    return (left.sv == right.sv
            or getattr(left, 'handle', None) is not None or getattr(right, 'handle', None) is not None
            or _structural_collection(left) or _structural_collection(right))


def _same_handle(left, right):
    if left is None or right is None:
        return left is right
    # The value codec already checks the collection shape. These describe the
    # native endpoint, not the source container holding that endpoint.
    return (left.kind, left.target_type_name, left.sv_type, left.operations) == (
        right.kind, right.target_type_name, right.sv_type, right.operations)


@dataclass(frozen=True)
class _NativeMember:
    sv: str
    unified_type_name: str
    encoding_descriptor: tuple
    direction: str
    handle: object = None
    array_bounds: tuple[int, ...] = ()


def native_layout_member(parameter, node, codec):
    import svtypes

    handle = parameter.handle
    if handle is not None and isinstance(codec, svtypes.RemoteRef):
        handle = replace(handle, collection_binding=None)
    return _NativeMember(node['sv'], svtypes.unified_type_name(codec),
                         tuple(sorted(svtypes.encoding_descriptor(codec).to_dict().items())),
                         parameter.direction, handle)


def native_path_binding(method, parameter):
    """Select a typed lvalue without acquiring another native holding frame."""
    import svtypes
    from .inheritance import _collect_sv_ref_native_layout

    if parameter.ref_layout_json is None:
        return None
    _, nodes, select = _collect_sv_ref_native_layout(method, parameter, emit_accessors=False)
    members = {}
    for path, info in nodes.items():
        node, codec = info[:2]
        member = native_layout_member(parameter, node, codec)
        members[path] = (parameter.type_binding if not path else member), member.handle

    def matches(path, target):
        member, handle = members[path]
        return (_same_native_type(member, target.type_binding) and _same_handle(handle, target.handle)
                and not (parameter.direction == 'const ref' and target.direction == 'ref'))

    def bind(target, expression, operation, selected, failed):
        if not any(matches(path, target) for path in nodes):
            return None

        def choose(info, actual):
            return selected(actual) if matches(info[7], target) else failed('incompatible native Ref path type')

        return select((), expression, 0, operation, choose, failed)

    return bind


def fixed_member_actuals(method, *, include_fields=True, cache=None):
    """Describe fixed subslot shapes, without expanding array elements."""
    import svtypes
    from .inheritance import _codec_from_spec
    from .ref_generation import route_cache

    refs = _ref_parameters(method)
    fields = method.ref_native_fields if include_fields else ()
    shared = cache if cache is not None else route_cache('fixed_members')
    identity_key = (('identity', id(method.parameters), id(fields))
                if isinstance(method.parameters, tuple) and isinstance(fields, tuple) else None)
    if shared is not None and identity_key is not None:
        previous = shared.get(identity_key)
        if previous is not None:
            return previous[2]
    key = ('method', refs, fields)
    if shared is not None:
        try:
            previous = shared.get(key)
        except TypeError:
            shared = None
        else:
            if previous is not None:
                if identity_key is not None:
                    shared[identity_key] = (method.parameters, fields, previous)
                return previous

    result = []

    def visit(kind, identity, binding, layout_json, expression, direction, handle):
        layout = json.loads(layout_json) if layout_json else {}
        if not layout.get('members') and not layout.get('element'):
            return
        variable = ('variable', kind, identity, binding, layout_json, expression, direction, handle)
        if shared is not None and variable in shared:
            result.extend(shared[variable])
            return
        start = len(result)
        codec = _codec_from_spec(binding.runtime_spec())

        def members(value, node, path, native, bounds=()):
            descriptor = svtypes.FieldDescriptor(value)
            if isinstance(value, svtypes.Array):
                children = [('*', descriptor.resolve_path(svtypes.FieldPath().index(0)).codec,
                             node.get('element', {}),
                             native + f'[($left({native}) + (($left({native}) <= $right({native})) ? '
                             f'{{index{len(bounds)}}} : -{{index{len(bounds)}}}))]', (*bounds, len(value)))]
            elif isinstance(value, svtypes.SvStruct) and not descriptor.schema_descriptor.schema.get('packed'):
                children = [(field['name'], descriptor.resolve_path(svtypes.FieldPath().member(field['name'])).codec,
                             node.get('members', {}).get(field['name'], {}), native + '.' + field['name'], bounds)
                            for field in descriptor.schema_descriptor.schema['fields']]
            else:
                return
            for name, child, child_node, child_expression, child_bounds in children:
                child_path = (*path, name)
                child_handle = (replace(handle, collection_binding=None)
                                if handle is not None and isinstance(child, svtypes.RemoteRef) else handle)
                child_type = _NativeMember(
                    child_node.get('sv') or svtypes.sv_type_expression(child),
                    svtypes.unified_type_name(child),
                    tuple(sorted(svtypes.encoding_descriptor(child).to_dict().items())), direction,
                    handle=child_handle, array_bounds=child_bounds)
                result.append(((kind, identity, child_path), child_expression,
                               child_type))
                members(child, child_node, child_path, child_expression, child_bounds)

        members(codec, layout, (), expression)
        if shared is not None:
            shared[variable] = tuple(result[start:])

    for index, parameter in enumerate(refs):
        visit('root', parameter.name, parameter.type_binding, parameter.ref_layout_json,
              f'_svx__root_{index}', parameter.direction, parameter.handle)
    for identity, field in fields:
        visit('field', identity, field.type_binding, field.ref_layout_json, 'this.' + field.name, 'ref', field.handle)
    result = tuple(result)
    if shared is not None:
        shared[key] = result
        if identity_key is not None:
            shared[identity_key] = (method.parameters, fields, result)
    return result


def bind_native_methods(methods, *, targets=None, member_facts=None):
    candidates = tuple(replace(method, ref_native_methods=(), ref_native_candidates=())
                       for method in (methods if targets is None else targets)
                       if _has_source_formals(method) and has_typed_target(method))
    candidate_refs = tuple((target, tuple(p for p in target.parameters
                                        if p.direction in {'ref', 'const ref'}))
                           for target in candidates)
    children_by_source = {}
    member_facts = {} if member_facts is None else member_facts

    def can_bind(source, by_type, target, refs):
        if source.timing == 'function' and target.timing == 'task':
            return False
        for parameter in refs:
            actuals = by_type.get(parameter.type_binding.unified_type_name, ())
            if any(_same_native_type(parameter.type_binding, binding) and parameter.handle == handle
                   and (writable or parameter.direction == 'const ref')
                   for binding, handle, writable in actuals):
                return True
        children = children_by_source.get(source.canonical_id)
        if children is None:
            children = {}
            for _, _, actual in fixed_member_actuals(source, cache=member_facts):
                children.setdefault(actual.unified_type_name, []).append(actual)
            children_by_source[source.canonical_id] = children
        return any(
            any(_same_native_type(p.type_binding, child) and _same_handle(p.handle, child.handle)
                   and not (child.direction == 'const ref' and p.direction == 'ref')
                for child in children.get(p.type_binding.unified_type_name, ()))
            for p in refs)

    def bind(source):
        roots = tuple(p for p in source.parameters if p.direction in {'ref', 'const ref'})
        if not roots:
            return replace(source, ref_native_candidates=candidates) if source.timing == 'function' else source
        # Names only prefilter; can_bind retains native, encoding and endpoint checks.
        by_type = {}
        for parameter in roots:
            by_type.setdefault(parameter.type_binding.unified_type_name, []).append(
                (parameter.type_binding, parameter.handle, parameter.direction != 'const ref'))
        for _, field in source.ref_native_fields:
            by_type.setdefault(field.type_binding.unified_type_name, []).append(
                (field.type_binding, field.handle, True))
        return replace(source, ref_native_candidates=candidates, ref_native_methods=tuple(
            target for target, refs in candidate_refs
            if (target.canonical_id != source.canonical_id or not has_native_self(source))
            and can_bind(source, by_type, target, refs)))

    return tuple(bind(source) for source in methods)


def bind_callback_fields(methods, portions):
    """A callback bridge sees the fields of its actual language boundary."""
    fields = {field.name: (owner.canonical_id + '.' + field.name, field)
              for owner in portions for field in owner.fields}
    result = []
    member_facts = {}
    for method in methods:
        if not _has_source_formals(method):
            result.append(method)
            continue
        contextual = replace(method, ref_native_fields=() if method.is_static else tuple(fields.values()))
        targets = method.ref_native_candidates or (method, *method.ref_native_methods)
        result.extend(bind_native_methods((contextual,), targets=targets, member_facts=member_facts))
    return tuple(result)


def bind_lineage_methods(manifest, contexts):
    from .inheritance import _sv_class_reference
    declarations = {source.canonical_id: source for target in manifest.classes
                    for source in (*target.base_lineage, target)}
    if not any(_has_source_formals(method) for source in declarations.values() for method in source.methods):
        return manifest
    native_methods = tuple(
        replace(method, ref_native_receiver=_sv_class_reference(portion))
        for portion in declarations.values() for method in portion.methods if has_typed_target(method)
    ) + tuple(replace(item.method, ref_native_receiver=item.package) for item in manifest.callables)
    updates = {}
    for identity, source in declarations.items():
        ancestors = contexts.get(identity, ())
        portions = (*ancestors, source)
        # Native lookup is lexical: never route a hidden base field's identity
        # to a same-named derived declaration through an unqualified this.field.
        visible_fields = {field.name: (portion.canonical_id + '.' + field.name, field)
                          for portion in portions for field in portion.fields}
        methods = tuple(replace(method, ref_native_fields=() if method.is_static else tuple(visible_fields.values()),
                                ref_native_receiver=_sv_class_reference(source) if method.is_static else method.ref_native_receiver)
                        if _has_source_formals(method) else method for method in source.methods)
        updates[identity] = bind_native_methods(methods, targets=native_methods), tuple(visible_fields.values())
    if not updates:
        return manifest

    def update(source):
        if source.canonical_id not in updates:
            return source
        methods, fields = updates[source.canonical_id]
        return replace(source, methods=methods, ref_native_fields=fields)

    return replace(manifest, callables=tuple(replace(item, method=replace(
        item.method, ref_native_receiver=item.package)) for item in manifest.callables), classes=tuple(
        replace(update(target), base_lineage=tuple(update(source) for source in target.base_lineage))
        for target in manifest.classes))


def _ref_parameters(method):
    from .ref_generation import route_cache
    shared = route_cache('parameters') if isinstance(method.parameters, tuple) else None
    if shared is not None:
        previous = shared.get(id(method.parameters))
        if previous is not None:
            return previous[1]
    result = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    if shared is not None:
        shared[id(method.parameters)] = (method.parameters, result)
    return result


def root_formal_indices(method, target=None):
    """Keep direct/fixed source actuals; moving captures use separate lease routes."""
    callee = target or method
    roots = _ref_parameters(method)
    if callee.ref_receiver_id is None:
        return tuple(range(len(roots)))
    refs = _ref_parameters(callee)
    if roots == refs:
        return tuple(range(len(roots)))
    from .ref_generation import route_cache
    shared = route_cache('root_formals')
    identity_key = ('identity', id(roots), id(refs))
    if shared is not None:
        previous = shared.get(identity_key)
        if previous is not None:
            return previous[2]
    key = (roots, refs)
    if shared is not None:
        source_prototype = _root_source_prototype(roots)
        target_prototype = _root_source_prototype(refs)
        if source_prototype is not None and target_prototype is not None:
            key = source_prototype, target_prototype
        try:
            previous = shared.get(key)
        except TypeError:
            shared = None
        else:
            if previous is not None:
                shared[identity_key] = (roots, refs, previous)
                return previous
    members = fixed_member_actuals(method, include_fields=False)
    retained = []
    for index, root in enumerate(roots):
        if any(_same_native_type(root.type_binding, parameter.type_binding)
               and root.handle == parameter.handle
               and not (root.direction == 'const ref' and parameter.direction == 'ref')
               for parameter in refs) or any(
            identity == root.name and _same_native_type(member, parameter.type_binding)
            and _same_handle(member.handle, parameter.handle)
            and not (member.direction == 'const ref' and parameter.direction == 'ref')
            for (_, identity, _), _, member in members for parameter in refs):
            retained.append(index)
    result = tuple(retained)
    if shared is not None:
        shared[key] = result
        shared[identity_key] = (roots, refs, result)
    return result


def _root_source_prototype(roots):
    from .ref_generation import route_cache
    if route_cache('root_name_variance') is False:
        return None
    from .ref_generation import _closed_function_signature

    cache = route_cache('root_prototypes')
    previous = cache.get(id(roots)) if cache is not None else None
    if previous is not None:
        return previous[1]
    closed = _closed_function_signature(tuple(
        parameter.handle.sv_type if parameter.handle else parameter.type_binding.sv
        for parameter in roots))
    result = tuple(replace(parameter, name='') for parameter in roots) if closed else None
    if cache is not None:
        cache[id(roots)] = roots, result
    return result


def _root_source_geometry(roots, geometry):
    if not geometry:
        return geometry
    from .ref_generation import route_cache

    cache = route_cache('root_geometry')
    key = id(roots), id(geometry)
    previous = cache.get(key) if cache is not None else None
    if previous is not None:
        return previous[2]
    indices = {parameter.name: index for index, parameter in enumerate(roots)}
    result = tuple(((kind, indices[name] if kind == 'root' else name, path), expression, native)
                   for (kind, name, path), expression, native in geometry)
    if cache is not None:
        cache[key] = roots, geometry, result
    return result


@dataclass(frozen=True, eq=False)
class _RootSignatureGroup:
    members: tuple
    identity: tuple
    identity_hash: int
    indices: dict

    def __hash__(self):
        return self.identity_hash

    def __eq__(self, other):
        return (self is other or isinstance(other, _RootSignatureGroup)
                and self.identity_hash == other.identity_hash and self.identity == other.identity)


def prepare_root_signatures(targets):
    """Share typed selection, not receiver ownership or native method bodies."""
    from .ref_generation import route_cache
    groups = route_cache('root_signature_groups')
    if groups is None:
        return
    groups.clear()
    targets = tuple(targets)
    if len(targets) < 2:
        return
    from .ref_generation import _closed_function_signature
    profiles = {}
    for target in targets:
        if target.ref_receiver_id is None or target.is_static:
            continue
        refs = _ref_parameters(target)
        native = receiver_types(target)
        if not refs or not _closed_function_signature(native):
            continue
        key = target.timing, tuple(replace(parameter, name='') for parameter in refs), native
        try:
            profiles.setdefault(key, {})[target.canonical_id] = target
        except TypeError:
            continue
    for signature, members in profiles.items():
        if len(members) > 1:
            identity = signature, tuple((target.canonical_id, target.ref_receiver_id) for target in members.values())
            group = _RootSignatureGroup(tuple(members.values()), identity, hash(identity),
                                        {identity: index for index, identity in enumerate(members)})
            for target in group.members:
                groups[target.canonical_id] = group


def _root_signature_group(target):
    from .ref_generation import route_cache
    groups = route_cache('root_signature_groups')
    return groups.get(target.canonical_id) if groups is not None and target.ref_receiver_id is not None else None


def root_call_name(method, target=None):
    callee = target or method
    group = _root_signature_group(callee)
    shared = key = memo = identity = None
    if callee.ref_receiver_id is not None:
        from .ref_generation import route_cache
        shared = route_cache('roots')
        if shared is not None:
            if (isinstance(method.parameters, tuple) and isinstance(method.ref_native_fields, tuple)
                    and isinstance(callee.parameters, tuple) and isinstance(callee.ref_native_fields, tuple)):
                memo = route_cache('root_names')
                identity = (id(method), id(callee), target is None)
                previous = memo.get(identity)
                if previous is not None:
                    return previous[2]
            source_roots = _ref_parameters(method)
            prototype = _root_source_prototype(source_roots)
            roots = tuple((index, (source_roots if prototype is None else prototype)[index])
                          for index in root_formal_indices(method, target))
            geometry = fixed_member_actuals(method) if len(roots) != len(source_roots) else ()
            if prototype is not None:
                geometry = _root_source_geometry(source_roots, geometry)
            # Typed routes call the receiver interface, not a native class qualifier.
            key = (roots, len(source_roots), method.ref_native_fields, geometry,
                   method.is_static, receiver_capability(method),
                   ((group, callee.timing)
                    if group else (callee.canonical_id, callee.ref_receiver_id,
                                   callee.timing, _ref_parameters(callee))))
            try:
                previous = shared.get(key)
            except TypeError:
                shared = None  # Legacy custom factory arguments need not be hashable.
            else:
                if previous is not None:
                    if memo is not None:
                        memo[identity] = (method, callee, previous)
                    return previous
    if target is None:
        name = f'_svx__root_invoke_{len(method.name)}_{method.name}'
    else:
        index = next((index for index, item in enumerate(method.ref_native_methods)
                      if item.canonical_id == target.canonical_id), 0)
        name = (f'_svx__root_route_{len(method.name)}_{method.name}_{index}_'
                f'{len(target.name)}_{target.name}')
    if shared is not None:
        shared[key] = name
        if memo is not None:
            memo[identity] = (method, callee, name)
    return name


def bind_receiver_ids(manifest):
    declarations = {owner.canonical_id: owner for target in manifest.classes
                    for owner in (*target.base_lineage, target)}
    methods = {method.canonical_id: method for owner in declarations.values() for method in owner.methods
               if _has_source_formals(method) and has_typed_target(method)}
    methods.update((item.method.canonical_id, item.method) for item in manifest.callables
                   if _has_source_formals(item.method))
    identities = {identity: f'_svx__ref_{methods[identity].name}_{index}'
                  for index, identity in enumerate(sorted(methods))}
    from .inheritance import _has_sv_task_borrow_layout, _manifest_lineage_contexts, _codec_from_spec
    from .ref_layout import has_moving_elements
    contexts = _manifest_lineage_contexts(manifest)
    eligible = {method.canonical_id: method for owner in declarations.values() for method in owner.methods
                if method.virtual or owner.language == 'python'
                    or any(ancestor_method.name == method.name and ancestor_method.virtual
                           for ancestor in contexts.get(owner.canonical_id, owner.base_lineage)
                           for ancestor_method in ancestor.methods)}
    functions = {identity: method for identity, method in eligible.items()
                 if method.timing == 'function'
                 and all(p.ref_layout_json is not None for p in method.parameters
                         if p.direction in {'ref', 'const ref'})}
    if not methods and not functions:
        return manifest
    def has_collection(node):
        return 'element' in node or any(has_collection(child) for child in node.get('members', {}).values())

    capture_fields = tuple(field for owner in declarations.values() for field in owner.fields
                           if field.ref_layout_json is not None and has_collection(json.loads(field.ref_layout_json)))
    # Field codecs can name generated value types which are not installed yet.
    from .value_exports import value_modules
    moving_fields = False
    if functions and capture_fields:
        with value_modules(manifest.value_types):
            moving_fields = any(has_moving_elements(_codec_from_spec(field.type_binding.runtime_spec()))
                                for field in capture_fields)
    callbacks = {identity: method for identity, method in eligible.items()
                 if _has_sv_task_borrow_layout(method) or moving_fields and identity in functions}
    if not methods and not callbacks:
        return manifest
    captures = {identity: f'_svx__ref_capture_{callbacks[identity].name}_{index}'
                for index, identity in enumerate(sorted(callbacks))}

    native_bindings, target_bindings, target_sequences = {}, {}, {}

    def bind_target(target):
        previous = target_bindings.get(id(target))
        if previous is None:
            previous = target, replace(target, ref_receiver_id=identities.get(target.canonical_id))
            target_bindings[id(target)] = previous
        return previous[1]

    def bind_targets(targets):
        if not isinstance(targets, tuple):
            return tuple(bind_target(target) for target in targets)
        previous = target_sequences.get(id(targets))
        if previous is None:
            previous = targets, tuple(bind_target(target) for target in targets)
            target_sequences[id(targets)] = previous
        return previous[1]

    def bind_native(method):
        previous = native_bindings.get(id(method))
        if previous is None:
            bound = replace(method, ref_receiver_id=identities.get(method.canonical_id),
                            ref_capture_id=captures.get(method.canonical_id),
                            ref_native_methods=bind_targets(method.ref_native_methods),
                            ref_native_candidates=bind_targets(method.ref_native_candidates))
            previous = method, bound
            native_bindings[id(method)] = previous
        return previous[1]

    groups = {}
    target_profiles, target_profile_ids, target_set_profiles = {}, {}, {}

    def target_profile(target):
        previous = target_profile_ids.get(id(target))
        if previous is None:
            facts = (target.canonical_id, target.ref_receiver_id, target.timing,
                     target.is_static, target.parameters, target.return_type,
                     target.return_handle, target.pure_virtual)
            previous = target, target_profiles.setdefault(facts, len(target_profiles))
            target_profile_ids[id(target)] = previous
        return previous[1]

    def target_set_profile(targets):
        previous = target_set_profiles.get(id(targets))
        if previous is None:
            previous = targets, frozenset(target_profile(target) for target in targets)
            target_set_profiles[id(targets)] = previous
        return previous[1]

    for identity in sorted(functions):
        method = bind_native(functions[identity])
        has_roots = _has_source_formals(method)
        if method.timing != 'function':
            continue
        if has_roots:
            if not receiver_capability(method):
                continue
            targets = ((method,) if has_native_self(method) else ()) + method.ref_native_methods
        else:
            if method.ref_capture_id is None:
                continue
            # Field-only callbacks have no original actuals or native self route.
            # Their ordinary arguments remain in each public callback entry.
            targets = ()
        if any(target.ref_receiver_id is None for target in targets):
            continue
        try:
            facts = frozenset(target_profile(target) for target in targets)
            held_targets = method.ref_native_candidates or (method, *method.ref_native_methods)
            if not has_roots:
                held_targets = tuple(target for target in held_targets
                                     if _has_source_formals(target) and target.timing == 'function')
            held_facts = target_set_profile(held_targets)
            key = (_ref_parameters(method), method.ref_native_fields, method.is_static,
                   has_roots and has_native_self(method), facts, held_facts)
            groups.setdefault(key, []).append(identity)
        except TypeError:
            continue  # Custom unhashable declarations retain their existing independent controller.
    controllers = {}
    families = {}
    for members in groups.values():
        if len(members) > 1:
            members = tuple(members)
            if all(identity in captures for identity in members):
                profile = captures[members[0]] + '_controller'
                controllers.update((identity, (profile, members)) for identity in members)
            else:
                profile = 'function-family:' + members[0]
            families.update((identity, profile) for identity in members)

    def bind(method):
        bound = bind_native(method)
        profile, members = controllers.get(method.canonical_id, (None, ()))
        return replace(bound, ref_controller_id=profile, ref_controller_sources=members,
                       ref_function_family=families.get(method.canonical_id))

    targets = tuple(replace(methods[identity], ref_receiver_id=identities[identity],
                            ref_native_methods=(), ref_native_candidates=()) for identity in sorted(methods))
    callback_sources = tuple(bind(callbacks[identity]) for identity in sorted(callbacks))

    def owner(source):
        return replace(source, methods=tuple(bind(method) for method in source.methods), ref_native_targets=targets,
                       ref_callback_sources=callback_sources)

    return replace(manifest, callables=tuple(replace(item, method=bind(item.method)) for item in manifest.callables),
                   classes=tuple(replace(owner(target), base_lineage=tuple(
        owner(source) for source in target.base_lineage)) for target in manifest.classes))


def receiver_method_name(method):
    return method.ref_receiver_id.replace('_svx__ref_', '_svx__ref_call_', 1)


def receiver_types(method):
    from .inheritance import _sv_value_type, _sv_handle_value_type
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    return tuple(_sv_handle_value_type(p.handle) if p.handle else _sv_value_type(p.type_binding) for p in refs)


def receiver_type(method):
    return f'svx_call_records_pkg::{method.ref_receiver_id}#(' + ', '.join(receiver_types(method)) + ')'


def receiver_capability(method):
    from .ref_generation import route_cache
    shared = route_cache('receivers')
    if shared is not None:
        previous = shared.get(id(method))
        if previous is not None:
            return previous[1]
    targets = ((method,) if has_native_self(method) else ()) + method.ref_native_methods
    result = bool(targets) and all(target.is_static or target.ref_receiver_id is not None for target in targets)
    if shared is not None:
        shared[id(method)] = (method, result)
    return result


def emit_receiver_interfaces(manifest):
    from .inheritance import _all_manifest_classes, _transport_owners
    from .ref_fields import emit_interface, prepare_interfaces, interface_identity
    owners = tuple(_transport_owners(manifest))
    methods = {method.ref_receiver_id: method for owner in owners
               for method in owner.methods if method.ref_receiver_id is not None}
    from .ref_field_roots import emit_interfaces
    sources = {source.ref_capture_id: source for owner in _all_manifest_classes(manifest)
               for source in owner.ref_callback_sources}
    lines = emit_interfaces(sources.values())
    if methods:
        from .ref_leases import emit_binding_templates
        lines.extend(emit_binding_templates(methods.values()))
    else:
        from .generated_names import type_declaration_cache
        cache = type_declaration_cache()
        if cache is not None:
            cache['ref_binding_templates'] = {}
            cache['ref_preparation_templates'] = {}
            cache['ref_local_bindings'] = set()
    prepare_interfaces(methods.values(), owners=owners)
    field_interfaces = set()
    for identity, method in sorted(methods.items()):
        field_identity = interface_identity(method)
        if field_identity not in field_interfaces:
            lines.extend(emit_interface(method))
            field_interfaces.add(field_identity)
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        parameters = ', '.join(f'type T{i} = int' for i in range(len(refs)))
        actuals = ', '.join(f'{p.direction} T{i} _svx__argument_{i}' for i, p in enumerate(refs))
        kind = 'task' if method.timing == 'task' else 'function void'
        lines.extend([f'  interface class {identity}#({parameters});',
                      f'    pure virtual {kind} {receiver_method_name(method)}(',
                      '      ref byte unsigned request[$], inout bit ok, output chandle response,',
                      f'      inout string error, {actuals});', '  endclass', ''])
    return lines


def _root_route_targets(method):
    own = (('_svx__invoke', None),) if _has_source_formals(method) and has_native_self(method) else ()
    return (*own, *(('_svx__invoke:' + target.canonical_id, target)
                   for target in method.ref_native_methods))


def root_slots(method):
    return tuple(route for route, _ in _root_route_targets(method))


def root_routes(method):
    return tuple((route, root_call_name(method, target)) for route, target in _root_route_targets(method))


def root_calls(method, arguments):
    result = []
    for route, target in _root_route_targets(method):
        group = _root_signature_group(target or method)
        actuals = tuple(arguments[index] for index in root_formal_indices(method, target))
        if group:
            actuals += (str(group.indices[(target or method).canonical_id]),)
        result.append((route, root_call_name(method, target), actuals))
    return tuple(result)


def _root_signature_metadata(group):
    from .generated_names import name_for
    from .ref_generation import route_cache

    cache = route_cache('root_signature_metadata')
    previous = cache.get(group)
    if previous is not None:
        return [], *previous
    name = name_for(('root_signature_metadata', group), lambda: 'root_signature_' + group.members[0].name)
    count = len(group.members)
    lines = [f'    localparam string {name}[{count}] = \'{{' + ', '.join(
        json.dumps(member.canonical_id) for member in group.members) + '};']
    arguments = {}
    for depth in range(len(_ref_parameters(group.members[0]))):
        names = tuple(_ref_parameters(member)[depth].name for member in group.members)
        if len(set(names)) == 1:
            arguments[depth] = json.dumps(names[0])
        else:
            table = name + f'_arg{depth}'
            lines.append(f'    localparam string {table}[{count}] = \'{{' + ', '.join(map(json.dumps, names)) + '};')
            arguments[depth] = table + '[_svx__target_index]'
    context = name + '[_svx__target_index]'
    cache[group] = context, arguments
    return lines, context, arguments


def _root_receiver_body(callee, arguments):
    from .ref_fields import interface_type as field_interface, binder_name

    identity = json.dumps(callee.canonical_id)
    return [f'      {receiver_type(callee)} _svx__receiver;',
            '      svx_dispatchable _svx__target;',
            f'      {field_interface(callee)} _svx__provider;',
            '      bit [63:0] _svx__field_owner;',
            f'      _svx__target = _svx__ref_lookup_receiver({identity}, _svx__receiver_id, error);',
            '      if (_svx__target == null) begin ok = 0; return; end',
            '      if (!$cast(_svx__receiver, _svx__target)) begin',
            f'        ok = 0; error = $sformatf({json.dumps(callee.canonical_id + ": receiver %0d has no compatible native Ref entry")}, _svx__receiver_id); return;', '      end',
            '      if (fields != null) begin',
            '        if (fields.target != _svx__target) begin',
            f'          ok = 0; error = $sformatf({json.dumps(callee.canonical_id + ": field binding target does not match retained Ref receiver %0d")}, _svx__receiver_id); return;', '        end',
            '        foreach (fields.ref_ids[i]) if (fields.ref_ids[i] == -1) begin',
            '          _svx__field_owner = fields.field_owners[i]; break;', '        end',
            '        if (!svx_inheritance_registry::objects.exists(_svx__field_owner) ||',
            '            !$cast(_svx__provider, svx_inheritance_registry::objects[_svx__field_owner])) begin',
            f'          ok = 0; error = $sformatf("{callee.canonical_id}: field owner %0d has no compatible native Ref entry", _svx__field_owner); return;',
            '        end',
            f'        _svx__provider.{binder_name(callee)}(fields, 0, _svx__field_owner, {arguments});',
            '        ok = fields.ok; response = fields.response; error = fields.error; return;',
            '      end',
            f'      _svx__receiver.{receiver_method_name(callee)}(request, ok, response, error, {arguments});']


def emit_root_call(method, target=None):
    import svtypes
    from .inheritance import _emit_sv_core_method, _sv_parameters, _sv_ref_type_declaration

    source_refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    callee = target or method
    group = _root_signature_group(callee)
    if group:
        callee = group.members[0]
    refs = tuple(p for p in callee.parameters if p.direction in {'ref', 'const ref'})
    all_roots = tuple(replace(p, name=f'_svx__root_{i}') for i, p in enumerate(source_refs))
    roots = tuple(all_roots[index] for index in root_formal_indices(method, target))
    selected = tuple(replace(p, name=f'_svx__selected_{i}') for i, p in enumerate(refs))
    name = root_call_name(method, target)
    core = name + '_call'
    native_base_type = callee.ref_native_receiver if target is not None or callee.is_static else None
    typed_receiver = callee.ref_receiver_id is not None
    wire_receiver = receiver_capability(method)
    receiver = ((native_base_type + '::') if callee.is_static else
                '_svx__base::' if native_base_type is not None else 'super.')
    from .ref_generation import route_cache
    emitted = route_cache('root_bodies') if typed_receiver else None
    if emitted is not None:
        if name in emitted:
            return []
        emitted.add(name)
    lines = [] if typed_receiver else _emit_sv_core_method(callee, receiver, core,
                                ref_actuals=tuple(p.name for p in selected), request_bytes=True,
                                receiver_type=None if callee.is_static else native_base_type,
                                static=method.is_static)
    if group:
        metadata, method_context, argument_contexts = _root_signature_metadata(group)
        lines.extend(metadata)
    kind = 'task' if callee.timing == 'task' else 'function'
    qualifier = 'static ' if method.is_static else ''
    return_type = '' if kind == 'task' else 'void '
    receiver_argument = ('_svx__receiver_id, ' if wire_receiver else '') + ('_svx__target_index, ' if group else '')
    field_argument = 'fields, ' if typed_receiver else ''
    control = (('input bit [63:0] _svx__receiver_id, ' if wire_receiver else '') +
               ('input int _svx__target_index, ' if group else '') +
               'input int selectors[$], input longint local_ids[$], ' +
               ('input _svx__ref_native_call fields, ' if typed_receiver else '') +
               'ref byte unsigned request[$], inout bit ok, '
               'output chandle response, inout string error')
    root_names = [p.name for p in roots]
    members = fixed_member_actuals(method)
    rank = max((len(candidate.array_bounds) for _, _, candidate in members), default=0)
    aliases = tuple(name + f'_Local{i}' for i in range(len(refs)))
    lines.extend('    typedef ' + _sv_ref_type_declaration(parameter, alias) + ';'
                 for parameter, alias in zip(refs, aliases))
    root_declarations = {parameter.name: _sv_parameters(replace(method, parameters=(parameter,)))
                         for parameter in roots}
    selected_declarations = tuple(_sv_parameters(replace(method, parameters=(parameter,)))
                                  for parameter in selected)
    from .ref_generation import _closed_function_signature
    target_cache = route_cache('root_targets') if typed_receiver else None
    target_key = None
    if target_cache is not None and _closed_function_signature((*selected_declarations, control)):
        target_key = ((group if group else
                       (callee.canonical_id, callee.ref_receiver_id, receiver_type(callee))),
                      callee.is_static, qualifier, kind, selected_declarations, control)

    def diagnostic(suffix, depth=None):
        if not group:
            return json.dumps(callee.canonical_id + ('.' + refs[depth].name if depth is not None else '') + suffix)
        if depth is None:
            return '{' + method_context + ', ' + json.dumps(suffix) + '}'
        return '{' + method_context + ', ".", ' + argument_contexts[depth] + ', ' + json.dumps(suffix) + '}'
    # Each stage adds one real ref formal. This is linear in the number of
    # stages, rather than emitting every possible argument permutation.
    next_required = frozenset()
    next_name = None
    source_indices = {parameter.name: index for index, parameter in enumerate(source_refs)}
    for depth in range(len(refs), -1, -1):
        if depth == len(refs) and target_key is not None:
            previous = target_cache.get(target_key)
            if previous is not None:
                next_name = previous
                continue
        start = len(lines)
        required = set(next_required)
        forwarded_roots = ([all_roots[index].name for index in sorted(next_required)]
                           if typed_receiver else root_names)
        lines.append('')
        if depth == len(refs):
            arguments = ', '.join(p.name for p in selected)
            if typed_receiver:
                if group:
                    lines.append('      case (_svx__target_index)')
                    for index, member in enumerate(group.members):
                        lines.extend([f'        {index}: begin // {member.canonical_id}',
                                      *('    ' + line for line in _root_receiver_body(member, arguments)),
                                      '        end'])
                    lines.extend(['        default: begin',
                                  '          ok = 0; error = "unknown retained Ref target index";',
                                  '        end', '      endcase'])
                else:
                    lines.extend(_root_receiver_body(callee, arguments))
            else:
                lines.append(f'      {core}(request, ok, response, error, {arguments});')
        else:
            lines.extend([f'      _svx__typed_ref_slot#({aliases[depth]}) local_slot;',
                          '      int local_index;',
                          *([f'      {aliases[depth]} field_value;'] if typed_receiver else [])])
            lines.append(f'      case (selectors[{depth}])')
            for index, candidate in enumerate(source_refs):
                if (not _same_native_type(candidate.type_binding, refs[depth].type_binding)
                        or candidate.handle != refs[depth].handle):
                    continue
                if candidate.direction == 'const ref' and refs[depth].direction == 'ref':
                    continue
                required.add(index)
                arguments = forwarded_roots + [p.name for p in selected[:depth]] + [all_roots[index].name]
                lines.append(f'        {index}: {next_name}(' + ', '.join(arguments) +
                             ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);')
            for index, (_, field) in enumerate(method.ref_native_fields, start=len(source_refs)):
                if (not _same_native_type(field.type_binding, refs[depth].type_binding)
                        or field.handle != refs[depth].handle):
                    continue
                arguments = forwarded_roots + [p.name for p in selected[:depth]] + ['this.' + field.name]
                lines.append(f'        {index}: {next_name}(' + ', '.join(arguments) +
                             ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);')
            for index, (member, expression, candidate) in enumerate(
                    members, start=len(source_refs) + len(method.ref_native_fields)):
                if (not _same_native_type(candidate, refs[depth].type_binding)
                        or not _same_handle(candidate.handle, refs[depth].handle)
                        or candidate.direction == 'const ref' and refs[depth].direction == 'ref'):
                    continue
                if member[0] == 'root':
                    required.add(source_indices[member[1]])
                arguments = forwarded_roots + [p.name for p in selected[:depth]] + [expression]
                indices = {f'index{i}': f'selectors[{len(refs) + depth * rank + i}]'
                           for i in range(len(candidate.array_bounds))}
                arguments[-1] = expression.format(**indices)
                call = f'{next_name}(' + ', '.join(arguments) + ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);'
                if candidate.array_bounds:
                    checks = ' && '.join(f'{indices[f"index{i}"]} >= 0 && {indices[f"index{i}"]} < {size}'
                                         for i, size in enumerate(candidate.array_bounds))
                    error = diagnostic(': fixed Ref element index is out of range', depth)
                    lines.extend([f'        {index}: begin', f'          if ({checks}) {call}',
                                  f'          else begin ok = 0; error = {error}; end',
                                  '        end'])
                else:
                    lines.append(f'        {index}: {call}')
            message = diagnostic(': incompatible retained Ref selector', depth)
            arguments = forwarded_roots + [p.name for p in selected[:depth]] + ['local_slot.value']
            suffix = ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);'
            call = f'{next_name}(' + ', '.join(arguments) + suffix
            field_placeholder = []
            if typed_receiver:
                field_actuals = forwarded_roots + [p.name for p in selected[:depth]] + ['field_value']
                field_placeholder = [f'          if (fields != null && local_index >= 0 && local_index < local_ids.size() && local_ids[local_index] == -1) begin',
                                     f'            {next_name}(' + ', '.join(field_actuals) + suffix,
                                     '            return;', '          end']
            lines.extend(['        default: begin',
                          f'          local_index = -1 - selectors[{depth}];',
                          *field_placeholder,
                          '          if (local_index < 0 || local_index >= local_ids.size() ||',
                          '              !_svx__ref_slot_store::slots.exists(local_ids[local_index]) ||',
                          '              !$cast(local_slot, _svx__ref_slot_store::slots[local_ids[local_index]])) begin',
                          f'            ok = 0; error = {message}; return;', '          end',
                          f'          {call}', '        end',
                          '      endcase'])
        retained_names = ([all_roots[index].name for index in sorted(required)]
                          if typed_receiver else root_names)
        declarations = ', '.join((*[root_declarations[item] for item in retained_names],
                                  *selected_declarations[:depth]))
        formals = ', '.join(filter(None, (declarations, control)))
        stage = f'{name}_{depth}'
        if depth == len(refs) and target_key is not None:
            from .generated_names import name_for
            stage = name_for(('root_native_target', target_key), lambda: 'root_target_' + callee.name)
            target_cache[target_key] = stage
        lines[start] = f'    {qualifier}{kind} {return_type}{stage}({formals});'
        next_name = stage
        if typed_receiver:
            next_required = frozenset(required)
        lines.extend([f'    end{kind}', ''])
    declarations = ', '.join(root_declarations.values())
    entry_roots = ([all_roots[index].name for index in sorted(next_required)]
                   if typed_receiver else root_names)
    entry_prefix = ', '.join(entry_roots) + ', ' if entry_roots else ''
    lines.extend([
        f'    {qualifier}{kind} {return_type}{name}(' + (declarations + ', ' if declarations else '') +
        ('input int _svx__target_index, ' if group else '') + 'input svx_field_operation operation,',
        '      output bit ok, output chandle response, output string error);',
        '      int selectors[$];', '      longint local_ids[$];', '      int offset = 0;',
        '      bit has_locals = 0;', '      byte unsigned bytes[$];',
        *(['      bit has_fields = 0;', '      _svx__ref_native_call fields;',
           '      svx_field_operation field_request;'] if typed_receiver else []),
        *(['      bit [63:0] _svx__receiver_id;'] if wire_receiver else []),
        '      response = null; ok = 0; error = "";',
        '      if (operation.code != 9 || !operation.has_payload) begin',
        '        error = "native root call requires an invocation payload"; return;', '      end',
        '      svtypes_pkg::queue_packer#(int, svtypes_pkg::int_packer)::unpack(selectors, operation.payload, offset);',
        *([f'      {svtypes.sv_packer_expression(svtypes.Bit[64]())}::unpack(_svx__receiver_id, operation.payload, offset);'] if wire_receiver else []),
        f'      if (selectors.size() != {len(refs) * (1 + rank)} || offset > operation.payload.size()) begin',
        '        error = "invalid retained Ref selector count"; return;', '      end',
        f'      for (int i = 0; i < {len(refs)}; i++) if (selectors[i] < 0) has_locals = 1;',
        '      if (has_locals)',
        '        svtypes_pkg::queue_packer#(longint, svtypes_pkg::longint_packer)::unpack(local_ids, operation.payload, offset);',
        '      if (offset > operation.payload.size()) begin',
        '        error = "truncated retained Ref local identities"; return;', '      end',
        '      for (int i = offset; i < operation.payload.size(); i++) bytes.push_back(operation.payload[i]);',
        *(['      foreach (local_ids[i]) if (local_ids[i] == -1) has_fields = 1;',
           '      if (has_fields) begin',
           '        field_request = new(); field_request.code = 9; field_request.has_payload = 1;',
           '        field_request.payload = bytes;',
           '        _svx__ref_decode_call(field_request, fields, ok, error);', '        if (!ok) return;',
           '        if (!fields.has_fields) begin',
           f'          ok = 0; error = {diagnostic(": field route payload contains no foreign field selectors")}; return;', '        end',
           f'        if (fields.ref_ids.size() != {len(refs)}) begin',
           f'          ok = 0; error = $sformatf({diagnostic(f": field route expected {len(refs)} Ref arguments, got %0d")}, fields.ref_ids.size()); return;', '        end',
           f'        if (fields.method_id != {method_context if group else json.dumps(callee.canonical_id)}) begin',
           f'          ok = 0; error = $sformatf({diagnostic(": field route method mismatch, got %s")}, fields.method_id); return;', '        end',
           '        bytes = fields.request;', '      end'] if typed_receiver else []),
        '      ok = 1;',
        f'      {next_name}(' + entry_prefix + receiver_argument + 'selectors, local_ids, ' + field_argument + 'bytes, ok, response, error);',
        f'    end{kind}', '',
    ])
    return lines
