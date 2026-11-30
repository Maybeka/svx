"""Public SvTypes struct-kind negotiation; never infer packing from encoding."""

from collections.abc import Mapping

from .errors import SVXInheritanceError


CAPABILITY = 'svtypes.struct-kinds.v1'


def validate_struct_metadata(value, *, where):
    """Check nested identities and schemas, including container arguments."""
    found = False
    if isinstance(value, Mapping):
        if value.get('kind') == 'struct':
            struct_base(value.get('packed'), where=where)
            found = True
        for name, child in value.items():
            found = validate_struct_metadata(child, where=f'{where}.{name}') or found
    elif isinstance(value, (tuple, list)):
        for index, child in enumerate(value):
            found = validate_struct_metadata(child, where=f'{where}[{index}]') or found
    return found


def struct_base(packed, *, where):
    import svtypes

    if type(packed) is not bool:
        raise SVXInheritanceError(f'{where}: struct packed must be an explicit boolean')
    if CAPABILITY not in svtypes.runtime_capabilities().provided:
        raise SVXInheritanceError(f'{where}: SvTypes requires capability {CAPABILITY}')
    return svtypes.SvPackedStruct if packed else svtypes.SvStruct


def bind_native_struct_declaration(text, model_name, reference, *, packed, schema=None):
    """Retain public generated packers while using the actual source typedef."""
    marker = '} ' + model_name + '_t;'
    declaration, separator, packer = text.partition(marker)
    prefix = 'typedef struct packed {' if packed else 'typedef struct {'
    if not separator or not declaration.lstrip().startswith(prefix):
        raise SVXInheritanceError('SvTypes struct codegen does not expose its expected typed packer')
    indent = declaration[:len(declaration) - len(declaration.lstrip())]
    # Native aliases may bind several widths of the same generic struct. A
    # value-dependent $bits in a helper type argument can bind the wrong scope;
    # the validated concrete field schema already supplies the exact width.
    for field in (schema or {}).get('fields', ()):
        field_type = field['type']
        width = field_type.get('width')
        if field_type.get('kind') in {'bits', 'logic', 'enum'} and type(width) is int:
            packer = packer.replace(f'$bits(value.{field["name"]})', str(width))
    handles = [field for field in (schema or {}).get('fields', ())
               if _contains_native_reference(field['type'])]
    if handles:
        return _native_handle_struct(declaration + separator + packer, model_name, reference, schema, indent)
    return indent + 'typedef ' + reference + ' ' + model_name + '_t;' + packer


def _native_handle_struct(text, name, reference, schema, indent):
    import re
    import svtypes

    wire = 'SVXStructWire_' + name
    text = re.sub(r'\b' + re.escape(name) + r'_(t|packer)\b',
                  lambda match: wire + '_' + match[1], text)
    encode, decode = [], []
    for field in schema['fields']:
        member = field['name']
        source, target = 'value.' + member, 'wire_value.' + member
        if not _contains_native_reference(field['type']):
            encode.append(f'    {target} = {source};')
            decode.append(f'    {source} = {target};')
            continue
        encode.extend(_convert_native_reference(field['type'], source, target, encode=True,
                                                where=reference + '.' + member))
        decode.extend(_convert_native_reference(field['type'], target, source, encode=False,
                                                where=reference + '.' + member))
    lines = [text, f'typedef {reference} {name}_t;', f'class {name}_packer;',
             f'  static function void pack(input {name}_t value, ref byte unsigned bytes[$]);',
             f'    {wire}_t wire_value;', *encode,
             f'    {wire}_packer::pack(wire_value, bytes);', '  endfunction',
             f'  static function void unpack(ref {name}_t value, ref byte unsigned bytes[$], ref int offset);',
             f'    {wire}_t wire_value;', '    string error;',
             f'    {wire}_packer::unpack(wire_value, bytes, offset);', *decode,
             '  endfunction']
    if 'svtypes.generated-field-operations.v1' in svtypes.runtime_capabilities().provided:
        lines.extend([
            f'  static function string svtypes_format(input {name}_t value);',
            f'    {wire}_t wire_value;', *encode,
            f'    return {wire}_packer::svtypes_format(wire_value);', '  endfunction',
            f'  static function void svtypes_apply_plusargs(ref {name}_t value, input string prefix = "");',
            f'    {wire}_t wire_value;', '    string error;', *encode,
            f'    {wire}_packer::svtypes_apply_plusargs(wire_value, prefix);', *decode,
            '  endfunction'])
    lines.append('endclass')
    return '\n'.join(indent + line if index else line for index, line in enumerate(lines))


def _contains_native_reference(schema):
    kind = schema['kind']
    if kind == 'remote_ref':
        return True
    if kind in {'array', 'dyn_array', 'queue'}:
        return _contains_native_reference(schema['element'])
    if kind == 'assoc_array':
        return _contains_native_reference(schema['value'])
    # Nested named structs have their own native packer and matching typedef.
    return False


def _reference_schema_typedefs(schema, name, *, native):
    """Declare an explicit nested wire or SV handle type without type(expr)."""
    import svtypes
    from .sv_scan import _source_class_selector
    from .value_exports import _schema_annotation

    kind = schema['kind']
    if kind == 'remote_ref':
        target = schema['target_type_name']
        if native and not target.startswith('sv://'):
            raise SVXInheritanceError(f'{name}: native handle target requires source metadata, got {target!r}')
        return [f'typedef {_source_class_selector(target) if native else "svtypes_pkg::remote_ref"} {name};']
    if kind in {'queue', 'dyn_array', 'array', 'assoc_array'}:
        child = schema['value'] if kind == 'assoc_array' else schema['element']
        child_name = name + '_element'
        lines = _reference_schema_typedefs(child, child_name, native=native)
        if kind == 'queue':
            dimension = '[$]'
        elif kind == 'dyn_array':
            dimension = '[]'
        elif kind == 'array':
            dimension = ''.join(f'[{size}]' for size in (schema.get('shape') or [schema['size']]))
        else:
            key = svtypes.materialize_type_spec(_schema_annotation(schema['key'], {}), location=name)
            dimension = f'[{svtypes.sv_type_expression(key)}]'
        lines.append(f'typedef {child_name} {name}{dimension};')
        return lines
    codec = svtypes.materialize_type_spec(_schema_annotation(schema, {}), location=name)
    return [f'typedef {svtypes.sv_type_expression(codec)} {name};']


def _convert_native_reference(schema, source, target, *, encode, where, depth=0, where_expression=None):
    import json
    from .sv_scan import _source_class_selector

    prefix = '    ' + '  ' * depth
    kind = schema['kind']
    if kind == 'remote_ref':
        identity = schema['target_type_name']
        if not identity.startswith('sv://'):
            raise SVXInheritanceError(f'{where}: native handle target requires source metadata')
        adapter = f'svx_pkg::svx_class_reference#({_source_class_selector(identity)}, {json.dumps(identity)})'
        if encode:
            return [f'{prefix}{target} = {adapter}::encode({source});']
        return [f'{prefix}if (!{adapter}::decode({source}, {target}, error))',
                f'{prefix}  svx_pkg::svx_fatal_svx({where_expression if where_expression is not None else json.dumps(where)}, error);']
    index = f'svx_index_{depth}'
    lines = []
    if kind == 'dyn_array':
        lines.append(f'{prefix}{target} = new[{source}.size()];')
    elif kind in {'queue', 'assoc_array'}:
        lines.append(f'{prefix}{target}.delete();')
    lines.append(f'{prefix}foreach ({source}[{index}]) begin')
    element = schema['value'] if kind == 'assoc_array' else schema['element']
    destination = f'{target}[{index}]'
    if kind == 'queue':
        destination = f'svx_element_{depth}'
        from .sv_codegen_mode import use_type_reference
        name = f'svx_element_type_{depth}'
        declarations = ([f'typedef type({target}[0]) {name};'] if use_type_reference() else
                        _reference_schema_typedefs(element, name, native=not encode))
        lines.extend([*(f'{prefix}  {line}' for line in declarations),
                      f'{prefix}  {name} {destination};'])
    lines.extend(_convert_native_reference(element, f'{source}[{index}]', destination,
                                           encode=encode, where=where, depth=depth + 1,
                                           where_expression=where_expression))
    if kind == 'queue':
        lines.append(f'{prefix}  {target}.push_back({destination});')
    lines.append(prefix + 'end')
    return lines
