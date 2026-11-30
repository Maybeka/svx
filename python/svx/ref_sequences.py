"""Connect native primitive sequences to stateless Ref SDK operations."""
import json


def emit_sequence_access(declaration, codec, field_id, *, readonly, native_layout,
                         source_context):
    import svtypes

    sequences = (svtypes.Queue, svtypes.DynArray)
    primitives = (svtypes.Bit, svtypes.Logic, svtypes.Int, svtypes.LongInt,
                  svtypes.Real, svtypes.ShortReal, svtypes.RealTime, svtypes.String)
    if type(codec) not in sequences:
        return None
    nodes = []
    node, layout = codec, native_layout or {}
    while type(node) in sequences:
        nodes.append((node, layout))
        node = svtypes.FieldDescriptor(node).resolve_path(svtypes.FieldPath().index(0)).codec
        layout = layout.get('element', {})
    if type(node) not in primitives:
        return None
    nodes.append((node, layout))
    direction = 'const ref ' if readonly else 'ref '
    if not declaration.startswith(direction) or ' value' not in declaration:
        return None
    before, after = declaration[len(direction):].rsplit(' value', 1)
    if any(token in before + after for token in ('\\', '{', '}', 'type(')):
        return None
    root_declaration = before + ' _svx__sequence_0' + after
    lines = [f'      typedef {root_declaration};']
    with svtypes.sv_codegen_context(codec, prefix='_svx__sequence_wire') as wire_declarations:
        for index, (value, layout) in enumerate(nodes):
            if index:
                native = layout.get('sv')
                if native:
                    from .inheritance import _native_collection_parts
                    parts = (_native_collection_parts(native, len(nodes) - index - 1)
                             if index < len(nodes) - 1 and native.rstrip().endswith(']') else None)
                    text = (f'{parts[0]} _svx__sequence_{index}{parts[1]}' if parts
                            else f'{native} _svx__sequence_{index}')
                else:
                    text = svtypes.sv_declaration(value, f'_svx__sequence_{index}')
                lines.append(f'      typedef {text};')
            lines.append('      typedef ' + svtypes.sv_declaration(value, f'_svx__wire_{index}') + ';')
        for index in range(len(nodes) - 1, -1, -1):
            value, _ = nodes[index]
            native, wire = f'_svx__sequence_{index}', f'_svx__wire_{index}'
            packer = svtypes.sv_packer_expression(value)
            if index == len(nodes) - 1:
                adapter = f'_svx__ref_scalar#({native}, {wire}, {packer})'
            else:
                element = f'_svx__sequence_{index + 1}'
                storage = '_svx__ref_queue_storage' if type(value) is svtypes.Queue else '_svx__ref_array_storage'
                element_packer = svtypes.sv_packer_expression(nodes[index + 1][0])
                adapter = (f'_svx__ref_sequence#({native}, {element}, {wire}, {packer}, '
                           f'{element_packer}, _svx__sequence_ops_{index + 1}, '
                           f'{storage}#({native}, {element}, {wire}))')
            lines.append(f'      typedef {adapter} _svx__sequence_ops_{index};')
    context = '_svx__source_context' if source_context else json.dumps(field_id, ensure_ascii=False)
    operation = 'read' if readonly else 'operate'
    expression = 'value'
    indent = '      '
    for depth in range(len(nodes) - 1):
        stop = f'operation.path_kind.size() == {depth}'
        if not readonly:
            stop += (f' || (operation.path_kind.size() == {depth + 1} && '
                     f'operation.path_kind[{depth}] == 2 && '
                     '(operation.code == 2 || operation.code == 3 || operation.code == 5))')
        arguments = f'{expression}, operation, ok, error' + ('' if readonly else ', ' + context)
        lines.extend([indent + f'if ({stop})',
                      indent + f'  return _svx__sequence_ops_{depth}::{operation}({arguments}, {depth});',
                      indent + f'if (operation.path_kind.size() > {depth} && operation.path_kind[{depth}] == 2 &&',
                      indent + f'    operation.path_index[{depth}] < {expression}.size()) begin'])
        expression += f'[operation.path_index[{depth}]]'
        indent += '  '
    arguments = f'{expression}, operation, ok, error' + ('' if readonly else ', ' + context)
    lines.append(indent + f'return _svx__sequence_ops_{len(nodes) - 1}::{operation}({arguments}, {len(nodes) - 1});')
    for _ in range(len(nodes) - 1):
        indent = indent[:-2]
        lines.append(indent + 'end')
    lines.extend(['      ok = 0; error = "unsupported or out-of-range deep field path";',
                  '      return null;', '    endfunction', ''])
    return [*('      ' + line for line in wire_declarations), *lines]
