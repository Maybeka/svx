"""Source-copy placement for VIF operations that use interface-local types."""

from collections import defaultdict
from dataclasses import replace
import json
import re
from urllib.parse import unquote

from .errors import SVXInheritanceError
from .generated_names import with_sv_names
from .value_exports import with_value_types


def _signal_accessor(bridge):
    return bridge.replace('_svx__vif_call_', '_svx__vif_access_', 1)


def _type_parameters(interface):
    header = interface.header.parameters
    declarations = list(header.declarations) if header is not None else []
    declarations.extend(parameter for member in interface.members
                        if (parameter := getattr(member, 'parameter', None)) is not None
                        and str(parameter.keyword).strip() == 'parameter')
    return {declarator.name.valueText for parameter in declarations
            if type(parameter).__name__ == 'TypeParameterDeclarationSyntax'
            for declarator in parameter.declarators if hasattr(declarator, 'name')}


def _specialization_guard(target, type_parameters):
    from pyslang.syntax import SyntaxTree

    native = unquote(target.removeprefix('sv-vif://').rpartition('/')[0])
    tree = SyntaxTree.fromText(f'typedef virtual {native} _svx__probe;')
    parameters = getattr(getattr(tree.root, 'type', None), 'parameters', None)
    if tree.diagnostics or parameters is None:
        raise SVXInheritanceError(f'{target}: cannot identify the closed native VIF specialization')
    terms = []
    for parameter in parameters.parameters:
        if not hasattr(parameter, 'name'):
            continue
        name = parameter.name.valueText
        expression = str(parameter.expr).strip()
        if name in type_parameters:
            terms.append(f'(type({name}) == type({expression}))')
        else:
            # Integral values may contain X/Z. Real and string values use ==.
            operator = '==' if parameter.expr.getLastToken().kind.name in {'StringLiteral', 'RealLiteral'} else '==='
            terms.append(f'({name} {operator} {expression})')
    if not terms:
        raise SVXInheritanceError(f'{target}: missing closed native VIF specialization parameters')
    return ' && '.join(terms)


def _bridge_signature(timing, name, parameters):
    kind = 'task automatic' if timing == 'task' else 'function automatic void'
    suffix = ''.join(', ' + parameter for parameter in parameters)
    return (f'    {kind} {name}(input chandle request, inout bit ok, output chandle response, '
            f'inout string error{suffix});')


def _handle_key(handle):
    return handle.sv_type, handle.target_type_name, handle.collection_binding


def forwarded_handles(method):
    from .inheritance import _method_native_handles

    return tuple({_handle_key(handle): handle for handle in _method_native_handles(method)
                  if handle.kind == 'virtual_interface' or handle.collection_binding is not None}.values())


def forwarded_expression(handle, adapter, *, instance=True):
    params = (f'{handle.sv_type}, {adapter}' if handle.collection_binding is None else
              f'{adapter}::native_type, {adapter}, {adapter}::wire_type')
    return f'svx_pkg::_svx__handle_codec_adapter#({params})' + ('::_svx__instance' if instance else '')


def _collection_types(handle, prefix, lines):
    from .inheritance import (_handle_collection_shape, _sv_native_handle_collection_typedefs,
                             _sv_wire_handle_collection_typedefs)

    native, native_name = _sv_native_handle_collection_typedefs(handle, prefix + '_native')
    nodes, root = _handle_collection_shape(handle)
    wire, wire_name = _sv_wire_handle_collection_typedefs(nodes, root, prefix + '_wire',
                                                         'svtypes_pkg::remote_ref')
    lines.extend('    ' + declaration for _, declaration in native)
    lines.extend('    ' + declaration for declaration in wire)
    return native_name, wire_name


def _accessor_type(binding, accessor, lines):
    from .inheritance import _sv_value_type
    from .owner_records import with_local_call_records

    value_type = with_local_call_records(_sv_value_type)(binding)
    if '[' in value_type:
        base, _, dimensions = value_type.partition(' ')
        value_type = accessor + '_t'
        lines.append(f'    typedef {base} {value_type}{dimensions};')
    return value_type


def owner_operations(manifest):
    """Associate each private forwarding entry with its native interface."""
    from .inheritance import _manifest_handle_bindings
    from .vif_names import vif_module_parts

    values = {value.symbol: tuple(value.symbol.split('::')[:-1]) for value in manifest.value_types
              if value.interface_owner}
    if not values:
        return {}
    result = {}
    specializations = {}
    for handle in _manifest_handle_bindings(manifest):
        for operation in handle.operations:
            method = operation.method
            types = (*[p.type_binding for p in method.parameters], method.return_type)
            symbols = {value.sv.partition(' ')[0] for value in types if value is not None}
            used = {values[symbol] for symbol in symbols if symbol in values}
            if not used:
                continue
            _, interface, *parameters, modport = vif_module_parts(handle.target_type_name)
            path = (interface, *parameters)
            if used != {path}:
                raise SVXInheritanceError(f'{method.canonical_id}: interface-local values belong to the native VIF operation owner')
            suffix = f'{specializations.setdefault(path, len(specializations))}_' if parameters else ''
            name = f'_svx__vif_call_{suffix}{len(modport)}_{modport}_{method.name}'
            result[method.canonical_id] = (interface, modport, name, operation)
    return result


@with_sv_names
@with_value_types(codegen=True)
def render_owner_bridges(manifest, interface, operations, *, guard=None, namespace=()):
    import svtypes
    from .inheritance import ForeignClass, _codec_from_spec, _emit_sv_core_method, _method_native_handles
    from .owner_records import bind_owner_types, emit_owner_records, with_local_call_records

    local_values = tuple(value for value in manifest.value_types if value.interface_owner == interface
                         and (not namespace or tuple(value.symbol.split('::')[:-1]) == namespace))
    values = (*local_values, *(value for value in manifest.value_types if not value.interface_owner))
    references = {value.symbol: value.name for value in local_values}
    methods = []
    spellings = dict(references)
    adapters = {}
    for _, _, _, operation in operations:
        method = operation.method
        bindings = [p.type_binding for p in method.parameters if p.handle is None]
        if method.return_type is not None and method.return_handle is None:
            bindings.append(method.return_type)
        for binding in bindings:
            symbol, delimiter, dimensions = binding.sv.partition(' ')
            if symbol in references:
                spellings[binding.sv] = references[symbol] + delimiter + dimensions
            elif not guard:
                _require_scalar(binding, method, svtypes, _codec_from_spec)
        for handle in _method_native_handles(method):
            if handle.kind == 'sv_class' and handle.collection_binding is None:
                adapters.setdefault(_handle_key(handle), f'_svx__vif_class_ref_{len(adapters)}')
        methods.append(method)
    owner = ForeignClass(f'svx-internal://vif-local/{interface}', 'sv', interface, tuple(methods), None)
    owner = bind_owner_types(owner, spellings)
    local = replace(manifest, classes=(owner,), value_types=values, callables=())
    packers = {}
    native_references = {value.symbol: references.get(value.symbol, value.native_reference) for value in values}
    lines = with_local_call_records(emit_owner_records)(local, None, native_references=native_references,
                                                        inline=True, local_enum_packers=packers,
                                                        native_struct_aliases=True)
    for (native, target, _), name in adapters.items():
        lines.append(f'    typedef svx_pkg::svx_class_reference#({native}, {json.dumps(target)}) {name};')
    collection_types = {}
    outer_types = []
    wrappers = []
    inactive = []
    block = operations[0][2] + '_body'
    for (_, _, name, operation), bound in zip(operations, owner.methods, strict=True):
        method = replace(bound, name=operation.sv_member_name)
        if operation.operation in {'signal_read', 'signal_write'}:
            accessor = _signal_accessor(name)
            member = operation.sv_member_name
            if operation.operation == 'signal_read':
                value_type = _accessor_type(method.return_type, accessor, lines)
                lines.extend([f'    function automatic {value_type} {accessor}();',
                              f'      return {member};',
                              '    endfunction'])
            else:
                value_type = _accessor_type(method.parameters[0].type_binding, accessor, lines)
                lines.extend([f'    function automatic void {accessor}(input {value_type} _svx__value);',
                              f'      {member} = _svx__value;',
                              '    endfunction'])
            method = replace(method, name=accessor)
        forwarded = {_handle_key(handle): f'_svx__codec_{index}'
                     for index, handle in enumerate(forwarded_handles(method))}
        parameters = []
        for handle in forwarded_handles(method):
            key = _handle_key(handle)
            formal = forwarded[key]
            if handle.collection_binding is None:
                params = handle.sv_type
            else:
                if key not in collection_types:
                    prefix = block if guard else '_svx__vif_shape'
                    collection_types[key] = _collection_types(handle, f'{prefix}_{len(collection_types)}',
                                                              outer_types if guard else lines)
                params = ', '.join(collection_types[key])
            parameters.append(f'input svx_pkg::_svx__handle_codec#({params}) {formal}')

        def codec_method(handle, operation_name):
            key = _handle_key(handle)
            if key in forwarded:
                return f'{forwarded[key]}._svx__{operation_name}'
            return f'{adapters[key]}::{operation_name}'

        body = with_local_call_records(_emit_sv_core_method)(
            method, '', name, handle_codec_method=codec_method, extra_parameters=parameters,
            native_handle_type=lambda handle: collection_types[_handle_key(handle)][0]
            if handle.collection_binding is not None else handle.sv_type)
        timing = method.timing
        lines.extend(line.replace(f'    {timing} ', f'    {timing} automatic ', 1)
                     if line.startswith(f'    {timing} ') else line for line in body)
        if guard:
            signature = _bridge_signature(timing, name, parameters)
            arguments = ''.join(', ' + formal for formal in forwarded.values())
            wrappers.extend([signature, f'      {block}.{name}(request, ok, response, error{arguments});',
                             f'    end{timing}'])
            inactive.extend([signature, '      ok = 0; response = null;',
                             '      error = "VIF codec specialization mismatch";', f'    end{timing}'])
    text = '\n'.join(lines)
    for original, local_packer in packers.items():
        text = text.replace(original + '::', local_packer + '::')
    text = re.sub(r'(?<![:\w])(svx_require_unpacked_all|svx_payload_from_byte_queue|svx_payload_size)\(', r'svx_pkg::\1(', text)
    if guard:
        # Only the matching specialization may elaborate records using its native typedefs.
        return '\n'.join([*outer_types, f'  if ({guard}) begin : {block}', text,
                          f'  end else begin : {block}', *inactive, '  end', *wrappers])
    return text


def _require_scalar(binding, method, svtypes, materialize):
    schema = svtypes.schema_descriptor(materialize(binding.runtime_spec())).schema
    if schema['kind'] not in {'bits', 'real', 'string'}:
        raise SVXInheritanceError(f'{method.canonical_id}: interface-local value calls currently require scalar or named owner-local value signatures')


def source_edits(manifest, operations, roots, offset, restore_location):
    """Insert the typed bridge and import it only into the original modport."""
    from pyslang.syntax import SyntaxKind

    by_interface = {}
    for operation in operations.values():
        by_interface.setdefault(operation[0], []).append(operation)
    edits = []
    for node in roots:
        if node.kind != SyntaxKind.InterfaceDeclaration:
            continue
        interface = node.header.name.valueText
        selected = by_interface.pop(interface, None)
        if selected is None:
            continue
        modports = {}
        for declaration in node.members:
            if declaration.kind == SyntaxKind.ModportDeclaration:
                for item in declaration.items:
                    if hasattr(item, 'ports'):
                        modports[item.name.valueText] = item
        names = {}
        for _, modport, name, operation in selected:
            names.setdefault(modport, []).append(name)
            accessor = _signal_accessor(name)
            reserved = (name, accessor, accessor + '_t') if operation.operation.startswith('signal_') else (name,)
            for identifier in reserved:
                if re.search(r'\b' + re.escape(identifier) + r'\b', str(node)):
                    raise SVXInheritanceError(f'{interface} already declares or uses reserved VIF bridge name {identifier}')
        for modport, wrappers in names.items():
            if modport == 'full' and modport not in modports:
                continue
            if modport not in modports:
                raise SVXInheritanceError(f'{interface}: no source modport anchor for {modport}')
            location = modports[modport].ports.closeParen.location
            separator = ', ' if modports[modport].ports.ports else ''
            edits.append((offset(location), separator + 'import ' + ', '.join(wrappers)))
        location = node.endmodule.location
        type_parameters = _type_parameters(node)
        if type_parameters:
            from .vif_names import vif_module_parts

            groups = defaultdict(list)
            for operation in selected:
                target = operation[-1].method.canonical_id.rsplit('#', 1)[0]
                groups[target.rsplit('/', 1)[0]].append(operation)
            bodies = []
            for group in groups.values():
                target = group[0][-1].method.canonical_id.rsplit('#', 1)[0]
                bodies.append(render_owner_bridges(manifest, interface, group,
                    guard=_specialization_guard(target, type_parameters), namespace=vif_module_parts(target)[1:-1]))
            body = '\n'.join(bodies)
        else:
            body = render_owner_bridges(manifest, interface, selected)
        edits.append((offset(location), '\n' + body + '\n' + restore_location(location)))
    if by_interface:
        raise SVXInheritanceError('interface-local values require the original interface in the integrated source copy: '
                                  + ', '.join(sorted(by_interface)))
    return edits


def restore_source_location(manager, location):
    name = json.dumps(str(manager.getFileName(location)), ensure_ascii=False)
    return f'`line {manager.getLineNumber(location)} {name} 0\n'


def insert_source(tree, insertions, location, text):
    if not tree.sourceManager.isFileLoc(location):
        raise SVXInheritanceError('integrating a VIF bridge requires a direct source anchor')
    insertions.setdefault(location.buffer, []).append((location.offset, text))


def source_copy_insertions(manifest, bridges, trees):
    from pyslang.syntax import SyntaxKind

    remaining = {bridge[0] for bridge in bridges.values()}
    insertions = {}
    anchor = None
    for index, (_, tree) in enumerate(trees):
        roots = [tree.root] if hasattr(tree.root, 'header') else list(tree.root.members)
        required = {node.header.name.valueText for node in roots
                    if node.kind == SyntaxKind.InterfaceDeclaration and
                    node.header.name.valueText in remaining}
        remaining.difference_update(required)
        for location, text in source_edits(
                manifest, {key: bridge for key, bridge in bridges.items() if bridge[0] in required},
                roots, lambda location: location,
                lambda location: restore_source_location(tree.sourceManager, location)):
            insert_source(tree, insertions, location, text)
        for node in roots:
            if (node.kind == SyntaxKind.PackageDeclaration or
                    node.kind == SyntaxKind.InterfaceDeclaration and node.header.name.valueText in required):
                anchor = (index, node.sourceRange.end)
    if remaining:
        raise SVXInheritanceError('interface-local values require the original interface in the integrated source copy: '
                                  + ', '.join(sorted(remaining)))
    return insertions, anchor
