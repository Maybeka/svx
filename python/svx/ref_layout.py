"""Native SV lvalue types for generated Ref holders, not a value protocol."""

from .errors import SVXInheritanceError


def _known_leaf(codec, svtypes):
    # Exact built-ins only: custom subclasses retain descriptor validation.
    return type(codec) in (svtypes.Bit, svtypes.Logic, svtypes.Int, svtypes.LongInt,
                           svtypes.Real, svtypes.ShortReal, svtypes.String, svtypes.RemoteRef)


def has_moving_elements(codec):
    import svtypes

    if isinstance(codec, (svtypes.DynArray, svtypes.AssocArray)):
        return True
    if isinstance(codec, (svtypes.Bit, svtypes.Logic, svtypes.Enum, svtypes.Real,
                          svtypes.ShortReal, svtypes.String, svtypes.RemoteRef)):
        return False
    descriptor = svtypes.FieldDescriptor(codec)
    if isinstance(codec, svtypes.Array):
        return has_moving_elements(descriptor.resolve_path(svtypes.FieldPath().index(0)).codec)
    schema = descriptor.schema_descriptor.schema
    return schema.get('kind') == 'struct' and any(
        has_moving_elements(descriptor.resolve_path(svtypes.FieldPath().member(field['name'])).codec)
        for field in schema['fields'])


def declared_ref_layout(codec, *, where, native_type=None, handle_type=None):
    """Describe a Python-declared formal using public SvTypes SV declarations."""
    import svtypes

    def visit(value):
        if isinstance(value, (svtypes.Array, svtypes.DynArray, svtypes.AssocArray)):
            from pyslang.syntax import SyntaxTree

            # The normalized type expression orders nested collection dimensions
            # differently from an actual declaration. Keep the declarator order.
            tree = SyntaxTree.fromText('typedef ' + svtypes.sv_declaration(value, '_svx_type') + ';')
            if list(tree.diagnostics) or str(tree.root.kind) != 'SyntaxKind.TypedefDeclaration':
                raise SVXInheritanceError(f'{where}: SvTypes produced an invalid native Ref declaration')
            base = handle_type or str(tree.root.type).strip()
            node = {'sv': base + ' ' + ''.join(str(item).strip() for item in tree.root.dimensions)}
            if isinstance(value, svtypes.AssocArray):
                child = value.value_codec
                node['key_sv'] = svtypes.sv_type_expression(value.key_codec)
            else:
                child = svtypes.FieldDescriptor(value).resolve_path(svtypes.FieldPath().index(0)).codec
            node['element'] = visit(child)
        else:
            node = {'sv': handle_type if isinstance(value, svtypes.RemoteRef) and handle_type else
                          svtypes.sv_type_expression(value)}
            if _known_leaf(value, svtypes):
                return node
            descriptor = svtypes.FieldDescriptor(value)
            schema = descriptor.schema_descriptor.schema
            if schema.get('kind') == 'struct':
                node['members'] = {
                    field['name']: visit(descriptor.resolve_path(svtypes.FieldPath().member(field['name'])).codec)
                    for field in schema['fields']}
        return node

    result = visit(codec)
    if native_type is not None and native_type != svtypes.sv_type_expression(codec) and handle_type is None:
        result['sv'] = native_type
    return validate_ref_layout(result, codec, where=where)


def discover_ref_layout(actual, binding, *, where, value_exports=None):
    from .sv_scan import _source_handle_metadata

    def visit(source, location):
        while (source.kind.name == 'TypeAlias' and
               str(getattr(getattr(source, 'syntax', None), 'kind', '')) == 'SyntaxKind.TypeAssignment'):
            source = source.targetType.type
        canonical = source.canonicalType
        handle = _source_handle_metadata(source, where=location, collections=True, value_exports=value_exports)
        # Layout is native type information, not another value export request.
        # Converting each nested alias to a codec would publish unused aliases.
        named = source.kind.name == 'TypeAlias' or canonical.kind.name in {
            'EnumType', 'PackedStructType', 'UnpackedStructType'}
        native = (value_exports.native_reference(source) if value_exports is not None else source.lexicalPath
                  ) if named else str(canonical)
        if handle is not None:
            if canonical.isArray and source.kind.name != 'TypeAlias':
                dimensions = []
                element = canonical
                while element.isArray:
                    kind = element.kind.name
                    dimensions.append('[$]' if kind == 'QueueType' else '[]' if kind == 'DynamicArrayType' else
                                      f'[{element.range.width}]' if kind == 'FixedSizeUnpackedArrayType' else
                                      '[' + visit(element.indexType, location + ' key')['sv'] + ']')
                    element = element.elementType.canonicalType
                native = handle['sv_type'] + ' ' + ''.join(dimensions)
            elif not canonical.isArray:
                native = handle['sv_type']
        node = {'sv': native}
        kind = canonical.kind.name
        if kind in {'QueueType', 'DynamicArrayType', 'FixedSizeUnpackedArrayType', 'AssociativeArrayType'}:
            node['element'] = visit(canonical.elementType, location + '[]')
            if kind == 'AssociativeArrayType':
                node['key_sv'] = visit(canonical.indexType, location + ' key')['sv']
            if handle is None and source.kind.name != 'TypeAlias':
                # Wire codecs may name generated enum/struct helpers. Ref holders
                # must instead keep source types and unpacked declarator order.
                dimensions = []
                element, child = source, node
                while element.kind.name != 'TypeAlias':
                    array = element.canonicalType
                    array_kind = array.kind.name
                    if array_kind not in {'QueueType', 'DynamicArrayType', 'FixedSizeUnpackedArrayType',
                                          'AssociativeArrayType'}:
                        break
                    dimensions.append('[$]' if array_kind == 'QueueType' else
                                      '[]' if array_kind == 'DynamicArrayType' else
                                      f'[{array.range.width}]' if array_kind == 'FixedSizeUnpackedArrayType' else
                                      '[' + child['key_sv'] + ']')
                    element, child = array.elementType, child['element']
                node['sv'] = child['sv'] + ' ' + ''.join(dimensions)
        elif kind in {'PackedStructType', 'UnpackedStructType'}:
            node['members'] = {member.name: visit(member.type, location + '.' + member.name)
                               for member in canonical if member.kind.name == 'Field'}
        return node

    return visit(actual, where)


def validate_ref_layout(raw, codec, *, where):
    import svtypes
    from .inheritance import _check_sv_type, _native_collection_parts

    def visit(node, value, location):
        if not isinstance(node, dict):
            raise SVXInheritanceError(f'{location}: native Ref layout must be an object')
        extra = set(node) - {'sv', 'element', 'members', 'key_sv'}
        if extra:
            raise SVXInheritanceError(f'{location}: unknown native Ref layout keys: {sorted(extra)}')
        native = node.get('sv')
        if not isinstance(native, str) or not native.strip():
            raise SVXInheritanceError(f'{location}.sv: requires a nonempty native SV type')
        virtual_collection = (native.startswith('virtual ') and
                              isinstance(value, (svtypes.Array, svtypes.DynArray, svtypes.AssocArray)))
        if not virtual_collection:
            declaration = None
            if isinstance(value, (svtypes.Array, svtypes.DynArray, svtypes.AssocArray)) and native.rstrip().endswith(']'):
                rank, child = 0, value
                while isinstance(child, (svtypes.Array, svtypes.DynArray, svtypes.AssocArray)):
                    rank += 1
                    child = (child.value_codec if isinstance(child, svtypes.AssocArray) else
                             svtypes.FieldDescriptor(child).resolve_path(svtypes.FieldPath().index(0)).codec)
                try:
                    parts = _native_collection_parts(native, rank)
                except SVXInheritanceError as error:
                    raise SVXInheritanceError(f'{location}.sv: {error}') from error
                if parts is not None:
                    declaration = parts[0] + ' _svx_type' + parts[1]
            _check_sv_type(native, location + '.sv', declaration=declaration)
        result = {'sv': native}
        if isinstance(value, (svtypes.Array, svtypes.DynArray, svtypes.AssocArray)):
            if 'members' in node:
                raise SVXInheritanceError(f'{location}: a container cannot declare struct members')
            if isinstance(value, svtypes.AssocArray):
                key = node.get('key_sv')
                if not isinstance(key, str) or not key.strip():
                    raise SVXInheritanceError(f'{location}.key_sv: requires the native associative key type')
                _check_sv_type(key, location + '.key_sv')
                result['key_sv'] = key
                child = value.value_codec
            else:
                if 'key_sv' in node:
                    raise SVXInheritanceError(f'{location}: only associative arrays declare a key type')
                child = svtypes.FieldDescriptor(value).resolve_path(svtypes.FieldPath().index(0)).codec
            result['element'] = visit(node.get('element'), child, location + '.element')
        else:
            if 'element' in node or 'key_sv' in node:
                raise SVXInheritanceError(f'{location}: a non-container cannot declare an element or key type')
            if _known_leaf(value, svtypes):
                if 'members' in node:
                    raise SVXInheritanceError(f'{location}: only struct values declare native members')
                return result
            descriptor = svtypes.FieldDescriptor(value)
            schema = descriptor.schema_descriptor.schema
            if schema.get('kind') == 'struct':
                members = node.get('members')
                expected = [field['name'] for field in schema['fields']]
                if not isinstance(members, dict) or set(members) != set(expected):
                    raise SVXInheritanceError(f'{location}.members: must match declared struct fields {expected}')
                result['members'] = {
                    name: visit(members[name], descriptor.resolve_path(svtypes.FieldPath().member(name)).codec,
                                location + '.members.' + name) for name in expected}
            elif 'members' in node:
                raise SVXInheritanceError(f'{location}: only struct values declare native members')
        if virtual_collection:
            dimensions = []
            leaf, leaf_codec = result, value
            while 'element' in leaf:
                dimensions.append('[$]' if isinstance(leaf_codec, svtypes.Queue) else
                                  '[]' if isinstance(leaf_codec, svtypes.DynArray) else
                                  '[' + leaf['key_sv'] + ']' if isinstance(leaf_codec, svtypes.AssocArray) else
                                  f'[{svtypes.schema_descriptor(leaf_codec).schema["size"]}]')
                leaf_codec = (leaf_codec.value_codec if isinstance(leaf_codec, svtypes.AssocArray) else
                              svtypes.FieldDescriptor(leaf_codec).resolve_path(svtypes.FieldPath().index(0)).codec)
                leaf = leaf['element']
            expected = leaf['sv'] + ' ' + ''.join(dimensions)
            if native != expected:
                raise SVXInheritanceError(f'{location}.sv: expected native virtual-interface collection {expected!r}')
            _check_sv_type(native, location + '.sv', declaration=leaf['sv'] + ' _svx_type' + ''.join(dimensions))
        return result

    return visit(raw, codec, where)
