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


def fixed_member_actuals(method):
    """Describe fixed subslot shapes, without expanding array elements."""
    import svtypes
    from .inheritance import _codec_from_spec

    result = []

    def visit(kind, identity, binding, layout_json, expression, direction, handle):
        layout = json.loads(layout_json) if layout_json else {}
        if not layout.get('members') and not layout.get('element'):
            return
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

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    for index, parameter in enumerate(refs):
        visit('root', parameter.name, parameter.type_binding, parameter.ref_layout_json,
              f'_svx__root_{index}', parameter.direction, parameter.handle)
    for identity, field in method.ref_native_fields:
        visit('field', identity, field.type_binding, field.ref_layout_json, 'this.' + field.name, 'ref', field.handle)
    return tuple(result)


def bind_native_methods(methods, *, targets=None):
    candidates = tuple(replace(method, ref_native_methods=(), ref_native_candidates=())
                       for method in (methods if targets is None else targets)
                       if _has_source_formals(method) and has_typed_target(method))
    children_by_source = {}

    def can_bind(source, target):
        if source.timing == 'function' and target.timing == 'task':
            return False
        roots = tuple(p for p in source.parameters if p.direction in {'ref', 'const ref'})
        fields = tuple(field for _, field in source.ref_native_fields)
        if source.canonical_id not in children_by_source:
            children_by_source[source.canonical_id] = tuple(actual for _, _, actual in fixed_member_actuals(source))
        children = children_by_source[source.canonical_id]
        return any(
            any(_same_native_type(p.type_binding, actual.type_binding) and p.handle == actual.handle
                and not (actual.direction == 'const ref' and p.direction == 'ref')
                for actual in roots)
            or any(_same_native_type(p.type_binding, field.type_binding) and p.handle == field.handle for field in fields)
            or any(_same_native_type(p.type_binding, child) and _same_handle(p.handle, child.handle)
                   and not (child.direction == 'const ref' and p.direction == 'ref') for child in children)
            for p in target.parameters if p.direction in {'ref', 'const ref'})

    return tuple(replace(source, ref_native_candidates=candidates, ref_native_methods=tuple(
        target for target in candidates if (target.canonical_id != source.canonical_id or not has_native_self(source))
        and can_bind(source, target))) if _has_source_formals(source) else
        replace(source, ref_native_candidates=candidates) if source.timing == 'function' else source
        for source in methods)


def bind_callback_fields(methods, portions):
    """A callback bridge sees the fields of its actual language boundary."""
    fields = {field.name: (owner.canonical_id + '.' + field.name, field)
              for owner in portions for field in owner.fields}
    result = []
    for method in methods:
        if not _has_source_formals(method):
            result.append(method)
            continue
        contextual = replace(method, ref_native_fields=() if method.is_static else tuple(fields.values()))
        targets = method.ref_native_candidates or (method, *method.ref_native_methods)
        result.extend(bind_native_methods((contextual,), targets=targets))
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


def root_call_name(method, target=None):
    if target is None:
        return f'_svx__root_invoke_{len(method.name)}_{method.name}'
    index = next((index for index, item in enumerate(method.ref_native_methods)
                  if item.canonical_id == target.canonical_id), 0)
    return (f'_svx__root_route_{len(method.name)}_{method.name}_{index}_'
            f'{len(target.name)}_{target.name}')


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

    def bind(method):
        return replace(method, ref_receiver_id=identities.get(method.canonical_id),
                       ref_capture_id=captures.get(method.canonical_id),
                       ref_native_methods=tuple(replace(target, ref_receiver_id=identities.get(target.canonical_id))
                                                for target in method.ref_native_methods),
                       ref_native_candidates=tuple(replace(target, ref_receiver_id=identities.get(target.canonical_id))
                                                   for target in method.ref_native_candidates))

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
    targets = ((method,) if has_native_self(method) else ()) + method.ref_native_methods
    return bool(targets) and all(target.is_static or target.ref_receiver_id is not None for target in targets)


def emit_receiver_interfaces(manifest):
    from .inheritance import _all_manifest_classes, _transport_owners
    from .ref_fields import emit_interface
    methods = {method.ref_receiver_id: method for owner in _transport_owners(manifest)
               for method in owner.methods if method.ref_receiver_id is not None}
    from .ref_field_roots import emit_interfaces
    sources = {source.ref_capture_id: source for owner in _all_manifest_classes(manifest)
               for source in owner.ref_callback_sources}
    lines = emit_interfaces(sources.values())
    for identity, method in sorted(methods.items()):
        lines.extend(emit_interface(method))
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        parameters = ', '.join(f'type T{i} = int' for i in range(len(refs)))
        actuals = ', '.join(f'{p.direction} T{i} _svx__argument_{i}' for i, p in enumerate(refs))
        kind = 'task' if method.timing == 'task' else 'function void'
        lines.extend([f'  interface class {identity}#({parameters});',
                      f'    pure virtual {kind} {receiver_method_name(method)}(',
                      '      ref byte unsigned request[$], inout bit ok, output chandle response,',
                      f'      inout string error, {actuals});', '  endclass', ''])
    return lines


def root_routes(method):
    own = (('_svx__invoke', root_call_name(method)),) if _has_source_formals(method) and has_native_self(method) else ()
    return (*own, *(
        ('_svx__invoke:' + target.canonical_id, root_call_name(method, target))
        for target in method.ref_native_methods))


def emit_root_call(method, target=None):
    import svtypes
    from .inheritance import _emit_sv_core_method, _sv_parameters, _sv_ref_type_declaration

    source_refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    callee = target or method
    refs = tuple(p for p in callee.parameters if p.direction in {'ref', 'const ref'})
    roots = tuple(replace(p, name=f'_svx__root_{i}') for i, p in enumerate(source_refs))
    selected = tuple(replace(p, name=f'_svx__selected_{i}') for i, p in enumerate(refs))
    name = root_call_name(method, target)
    core = name + '_call'
    native_base_type = callee.ref_native_receiver if target is not None or callee.is_static else None
    typed_receiver = callee.ref_receiver_id is not None
    wire_receiver = receiver_capability(method)
    receiver = ((native_base_type + '::') if callee.is_static else
                '_svx__base::' if native_base_type is not None else 'super.')
    lines = [] if typed_receiver else _emit_sv_core_method(callee, receiver, core,
                                ref_actuals=tuple(p.name for p in selected), request_bytes=True,
                                receiver_type=None if callee.is_static else native_base_type,
                                static=method.is_static)
    kind = 'task' if callee.timing == 'task' else 'function'
    qualifier = 'static ' if method.is_static else ''
    return_type = '' if kind == 'task' else 'void '
    receiver_argument = '_svx__receiver_id, ' if wire_receiver else ''
    field_argument = 'fields, ' if typed_receiver else ''
    control = (('input bit [63:0] _svx__receiver_id, ' if wire_receiver else '') +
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
    # Each stage adds one real ref formal. This is linear in the number of
    # stages, rather than emitting every possible argument permutation.
    for depth in range(len(refs), -1, -1):
        declarations = _sv_parameters(replace(method, parameters=roots + selected[:depth]))
        lines.append(f'    {qualifier}{kind} {return_type}{name}_{depth}({declarations}, {control});')
        if depth == len(refs):
            arguments = ', '.join(p.name for p in selected)
            if typed_receiver:
                from .ref_fields import interface_type as field_interface, binder_name
                message = json.dumps(callee.canonical_id + ': receiver %0d has no compatible native Ref entry')
                lines.extend([f'      {receiver_type(callee)} _svx__receiver;',
                              '      svx_dispatchable _svx__target;',
                              f'      {field_interface(callee)} _svx__provider;',
                              '      bit [63:0] _svx__field_owner;',
                              f'      _svx__target = _svx__ref_lookup_receiver({json.dumps(callee.canonical_id)}, _svx__receiver_id, error);',
                              '      if (_svx__target == null) begin ok = 0; return; end',
                              '      if (!$cast(_svx__receiver, _svx__target)) begin',
                              f'        ok = 0; error = $sformatf({message}, _svx__receiver_id); return;', '      end',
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
                              f'      _svx__receiver.{receiver_method_name(callee)}(request, ok, response, error, {arguments});'])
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
                arguments = root_names + [p.name for p in selected[:depth]] + [roots[index].name]
                lines.append(f'        {index}: {name}_{depth + 1}(' + ', '.join(arguments) +
                             ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);')
            for index, (_, field) in enumerate(method.ref_native_fields, start=len(source_refs)):
                if (not _same_native_type(field.type_binding, refs[depth].type_binding)
                        or field.handle != refs[depth].handle):
                    continue
                arguments = root_names + [p.name for p in selected[:depth]] + ['this.' + field.name]
                lines.append(f'        {index}: {name}_{depth + 1}(' + ', '.join(arguments) +
                             ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);')
            for index, (_, expression, candidate) in enumerate(
                    members, start=len(source_refs) + len(method.ref_native_fields)):
                if (not _same_native_type(candidate, refs[depth].type_binding)
                        or not _same_handle(candidate.handle, refs[depth].handle)
                        or candidate.direction == 'const ref' and refs[depth].direction == 'ref'):
                    continue
                arguments = root_names + [p.name for p in selected[:depth]] + [expression]
                indices = {f'index{i}': f'selectors[{len(refs) + depth * rank + i}]'
                           for i in range(len(candidate.array_bounds))}
                arguments[-1] = expression.format(**indices)
                call = f'{name}_{depth + 1}(' + ', '.join(arguments) + ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);'
                if candidate.array_bounds:
                    checks = ' && '.join(f'{indices[f"index{i}"]} >= 0 && {indices[f"index{i}"]} < {size}'
                                         for i, size in enumerate(candidate.array_bounds))
                    error = json.dumps(f'{callee.canonical_id}.{refs[depth].name}: fixed Ref element index is out of range')
                    lines.extend([f'        {index}: begin', f'          if ({checks}) {call}',
                                  f'          else begin ok = 0; error = {error}; end',
                                  '        end'])
                else:
                    lines.append(f'        {index}: {call}')
            message = json.dumps(f'{callee.canonical_id}.{refs[depth].name}: incompatible retained Ref selector')
            arguments = root_names + [p.name for p in selected[:depth]] + ['local_slot.value']
            suffix = ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'request, ok, response, error);'
            call = f'{name}_{depth + 1}(' + ', '.join(arguments) + suffix
            field_placeholder = []
            if typed_receiver:
                field_actuals = root_names + [p.name for p in selected[:depth]] + ['field_value']
                field_placeholder = [f'          if (fields != null && local_index >= 0 && local_index < local_ids.size() && local_ids[local_index] == -1) begin',
                                     f'            {name}_{depth + 1}(' + ', '.join(field_actuals) + suffix,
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
        lines.extend([f'    end{kind}', ''])
    declarations = _sv_parameters(replace(method, parameters=roots))
    lines.extend([
        f'    {qualifier}{kind} {return_type}{name}({declarations}, input svx_field_operation operation,',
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
           f'          ok = 0; error = {json.dumps(callee.canonical_id + ": field route payload contains no foreign field selectors")}; return;', '        end',
           f'        if (fields.ref_ids.size() != {len(refs)}) begin',
           f'          ok = 0; error = $sformatf({json.dumps(callee.canonical_id + f": field route expected {len(refs)} Ref arguments, got %0d")}, fields.ref_ids.size()); return;', '        end',
           f'        if (fields.method_id != {json.dumps(callee.canonical_id)}) begin',
           f'          ok = 0; error = $sformatf({json.dumps(callee.canonical_id + ": field route method mismatch, got %s")}, fields.method_id); return;', '        end',
           '        bytes = fields.request;', '      end'] if typed_receiver else []),
        '      ok = 1;',
        f'      {name}_0(' + ', '.join(root_names) + ', ' + receiver_argument + 'selectors, local_ids, ' + field_argument + 'bytes, ok, response, error);',
        f'    end{kind}', '',
    ])
    return lines
