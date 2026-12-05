"""Discover concrete SV values and describe them through public SvTypes APIs."""

from contextvars import ContextVar
from contextlib import contextmanager
from functools import wraps
from fnmatch import fnmatchcase
import re
from types import new_class

import svtypes

from .errors import SVXInheritanceError
from .export_diagnostics import attempt
from .export_timing import measured, phase
from .value_exports import parse_constant_exports, parse_value_exports, value_modules, _schema_annotation, value_key, native_value_reference


_value_discovery = ContextVar('svx_value_discovery', default=None)


def resolve_interface_value_alias(actual, owner):
    """Peel forwarding aliases in this interface, keeping the defining typedef."""
    while (actual.kind.name == 'TypeAlias' and actual.parentScope is not None
           and actual.parentScope == owner and actual.targetType.type.kind.name == 'TypeAlias'):
        actual = actual.targetType.type
    return actual


def interface_nominal_type(actual, owner):
    if actual.canonicalType.kind.name not in {'EnumType', 'PackedStructType', 'UnpackedStructType'}:
        return None
    actual = resolve_interface_value_alias(actual, owner)
    parent = actual.parentScope
    return actual if parent is not None and parent == owner else None


def with_value_discovery(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with value_modules() as modules:
            token = _value_discovery.set(modules)
            try:
                return function(*args, **kwargs)
            finally:
                _value_discovery.reset(token)
    return wrapped


class SourceValues:
    def __init__(self, value_annotations, exclude=(), exclude_constants=(), exclude_callables=()):
        self.modules = _value_discovery.get()
        self.value_annotations = value_annotations
        self.declarations = {}
        self.exclude = tuple(exclude)
        self.constants = {}
        self.exclude_constants = tuple(exclude_constants)
        self.callables = {}
        self.exclude_callables = tuple(exclude_callables)
        self.unit_symbols = {}
        self.unit_indices = {}
        self.instance_symbols = {}
        self.current_instance = None
        self.class_value_symbols = {}
        self.class_value_members = {}
        self.pending_class_values = {}
        self.named_value_origins = {}
        self.default_class_owners = set()
        self.class_lookup = None
        self.class_value_entries = {}
        self.generic_value_owners = {}
        self.lexical_paths = {}

    def _lexical_path(self, actual):
        if actual in self.lexical_paths:
            return self.lexical_paths[actual][1]
        compilation = getattr(getattr(actual, 'parentScope', None), 'compilation', None)
        if compilation is None:
            return actual.lexicalPath
        path = actual.lexicalPath
        self.lexical_paths[actual] = (compilation, path)
        return path

    def _default_owners(self, symbol):
        return sorted(owner for owner in self.default_class_owners if symbol.startswith(owner + '::'))

    def native_reference(self, actual):
        symbol, _ = self.source_symbol(actual)
        return native_value_reference(symbol, self._default_owners(symbol))

    @staticmethod
    def _generic_value_owner(actual):
        node = getattr(actual, 'syntax', None)
        while node is not None:
            if type(node).__name__ == 'ClassDeclarationSyntax' and node.parameters is not None:
                return True
            node = node.parent
        return False

    def _flush_class_values(self):
        pending = tuple(self.pending_class_values)
        self.pending_class_values.clear()
        for native, prefix in pending:
            self.register_class_values(native, prefix)

    def _class_value_entries(self, native):
        """Resolve each native class once, retaining every public alias path."""
        if native not in self.class_value_entries:
            with phase('Class value member inventory'):
                entries = []
                for entry in native:
                    forwarded = entry.kind.name == 'TransparentMember'
                    member = native.lookupName(entry.name) if forwarded else entry
                    if member is None or getattr(getattr(member, 'visibility', None), 'name', '') in {'Local', 'Protected'}:
                        continue
                    kind = member.kind.name
                    if kind not in {'ClassType', 'TypeAlias', 'Parameter', 'TypeParameter'}:
                        continue
                    alias = member.typeAlias if kind == 'TypeParameter' else member
                    canonical = alias.canonicalType if kind in {'TypeAlias', 'TypeParameter'} else None
                    child = (member if kind == 'ClassType' else canonical
                             if canonical is not None and canonical.isClass else None)
                    entries.append((entry.name, member, kind, forwarded, alias, canonical, child))
                self.class_value_entries[native] = tuple(entries)
        return self.class_value_entries[native]

    def _is_generic_value(self, actual):
        if actual not in self.generic_value_owners:
            self.generic_value_owners[actual] = self._generic_value_owner(actual)
        return self.generic_value_owners[actual]

    def _is_generic_unit_value(self, actual):
        if not self._is_generic_value(actual):
            return False
        node = actual.syntax
        while node is not None:
            if str(node.kind).removeprefix('SyntaxKind.') in {
                'PackageDeclaration', 'ModuleDeclaration', 'InterfaceDeclaration', 'ProgramDeclaration',
            }:
                return False
            node = node.parent
        return True

    @measured('SV class value registration')
    def register_class_values(self, native, prefix, *, defer=False):
        """Anchor template-owned values to a concrete, usable native class name."""
        from .sv_scan import _unit_scope

        key = (native, prefix)
        if defer and self.modules is not None and not self.modules.annotations:
            if key not in self.class_value_members:
                self.pending_class_values.setdefault(key, None)
            return
        self._flush_class_values()
        if key in self.class_value_members:
            return
        members = []
        self.class_value_members[key] = members
        unit = _unit_scope(prefix)
        scope = None if unit is None else {'kind': 'compilation_unit', 'index': unit[0]}
        if unit is not None:
            prefix = '$unit::' + unit[1]
        generic = native.genericClass
        if generic is not None and prefix.rsplit('::', 1)[-1] == generic.name:
            default = native.parentScope.lookupName(generic.name)
            if default is None or not getattr(default, 'isClass', False) or not native.isMatching(default.canonicalType):
                return
            self.default_class_owners.add(prefix)
        seen = set()
        def collect(owner, path):
            if owner in seen:
                return
            seen.add(owner)
            for name, member, kind, _, alias, canonical, child in self._class_value_entries(owner):
                symbol = path + '::' + name
                if kind == 'ClassType':
                    collect(child, symbol)
                    continue
                if kind == 'TypeAlias' and child is not None:
                    collect(child, symbol)
                    continue
                if kind not in {'TypeAlias', 'Parameter', 'TypeParameter'}:
                    continue
                generic = self._is_generic_value(member)
                if kind == 'TypeParameter':
                    member = alias
                    kind = member.kind.name
                if kind not in {'TypeAlias', 'Parameter'} or not (generic or self._is_generic_value(member)):
                    continue
                if kind == 'TypeAlias' and member.canonicalType.isClass:
                    continue
                self.class_value_symbols.setdefault(member, (symbol, scope))
                if kind == 'TypeAlias':
                    members.append((member, symbol))
                if kind == 'TypeAlias' and member.canonicalType.lexicalPath == member.lexicalPath:
                    self.class_value_symbols.setdefault(member.canonicalType, (symbol, scope))
        collect(native, prefix)

    @measured('SV class value publication')
    def publish_class_values(self, native, prefix):
        """Expose each selected class's alias of an already materialized value."""
        if ((native, prefix) in self.pending_class_values
                and self.modules is not None and not self.modules.annotations):
            return
        self.register_class_values(native, prefix)
        from .sv_scan import _unit_scope

        unit = _unit_scope(prefix)
        owner_scope = None if unit is None else {'kind': 'compilation_unit', 'index': unit[0]}
        for member, symbol in self.class_value_members[(native, prefix)]:
            if value_key(symbol, owner_scope) in self.declarations:
                continue
            origin, scope = self.named_value_origins.get(member.canonicalType) or self.source_symbol(member.canonicalType)
            annotation = self.modules.annotations.get(value_key(origin, scope))
            if annotation is not None:
                self._add(symbol, annotation, owner_scope)

    @contextmanager
    def instance_context(self, scope):
        previous = self.current_instance
        self.current_instance = scope
        try:
            yield
        finally:
            self.current_instance = previous

    def register_instance(self, native, scope):
        symbols, types, constants = {}, {}, {}
        self.instance_symbols[scope['path']] = symbols
        def collect(owner, prefix=''):
            for item in owner:
                if getattr(getattr(item, 'visibility', None), 'name', '') in {'Local', 'Protected'}:
                    continue
                if item.kind.name == 'ClassType':
                    symbols[item] = prefix + item.name
                    collect(item, prefix + item.name + '::')
                elif item.kind.name == 'TypeAlias' and item.canonicalType.isClass:
                    symbols[item] = prefix + item.name
                elif item.kind.name == 'TypeAlias' and not item.canonicalType.isClass:
                    symbol = prefix + item.name
                    symbols[item] = symbol
                    if item.canonicalType.lexicalPath == item.lexicalPath:
                        symbols[item.canonicalType] = symbol
                    types[value_key(symbol, scope)] = item
                elif not prefix and item.kind.name == 'Parameter':
                    symbols[item] = item.name
                    constants[value_key(item.name, scope)] = item
        collect(native)
        return types, constants

    def source_symbol(self, actual):
        # Preserve original view/alias precedence when a named value is first
        # required; unused factory/class alias graphs never need expansion.
        self._flush_class_values()
        if self.current_instance is not None:
            symbols = self.instance_symbols.get(self.current_instance['path'], {})
            if actual in symbols:
                return symbols[actual], self.current_instance
        known = self.class_value_symbols.get(actual)
        canonical = getattr(actual, 'canonicalType', None)
        path = self._lexical_path(actual)
        canonical_path = self._lexical_path(canonical) if canonical is not None else None
        if canonical_path == path:
            known = self.class_value_symbols.get(canonical, known)
        if known is None and canonical is not None and self.class_lookup is not None and self._is_generic_value(actual):
            owner_name, separator, member_name = path.rpartition('::')
            owner = self.class_lookup(owner_name) if separator else None
            if owner is not None and getattr(owner, 'isClass', False):
                owner = owner.canonicalType
                member = owner.lookupName(member_name)
                if member is not None and getattr(member, 'canonicalType', None) is not None and member.canonicalType.isMatching(canonical):
                    self.register_class_values(owner, owner_name)
                    known = self.class_value_symbols.get(actual)
                    if canonical_path == path:
                        known = self.class_value_symbols.get(canonical, known)
        if known is not None:
            return known
        index = self.unit_symbols.get(actual)
        if index is None:
            node = getattr(actual, 'syntax', None)
            generic = False
            while node is not None:
                kind = str(node.kind).removeprefix('SyntaxKind.')
                if kind == 'PackageDeclaration':
                    return path, None
                if kind in {'ModuleDeclaration', 'InterfaceDeclaration', 'ProgramDeclaration', 'GenerateBlock'}:
                    raise SVXInheritanceError('instance-owned method/field values need an active owner-bound discovery context; this layout remains unfinished')
                if kind == 'ClassDeclaration' and node.parameters is not None:
                    generic = True
                node = node.parent
            if generic:
                raise SVXInheritanceError('named values from parameterized $unit classes need specialization-aware ownership; this layout remains unfinished')
            parent = getattr(actual, 'parentScope', None)
            if parent is not None and parent.compilationUnit not in self.unit_indices:
                self.unit_indices.update((unit, index) for index, unit in
                                         enumerate(parent.compilation.getRoot().compilationUnits))
            index = self.unit_indices.get(parent.compilationUnit) if parent is not None else None
        if index is not None:
            return '$unit::' + path, {'kind': 'compilation_unit', 'index': index}
        return path, None

    def callable(self, actual):
        from .declarations import _source_semantic_type_declaration
        from .sv_scan import _source_handle_metadata

        symbol, scope = self.source_symbol(actual)
        owner = 'svpkg://' + symbol.split('::')[0]

        def value_type(native, where):
            result = {'type': _source_semantic_type_declaration(native, where=where,
                value_annotations=self.value_annotations, value_exports=self)}
            handle = _source_handle_metadata(native, where=where, collections=True)
            if handle is not None:
                result['handle'] = handle
            return result

        def parameter(argument):
            direction = {'In': 'input', 'Out': 'output', 'InOut': 'inout', 'Ref': 'ref'}[argument.direction.name]
            if direction == 'ref':
                from pyslang.ast import VariableFlags
                if argument.flags & VariableFlags.Const:
                    direction = 'const ref'
            native = argument.type.canonicalType
            output_buffer = False
            while native is not None:
                if direction == 'output' and native.kind.name == 'DPIOpenArrayType':
                    output_buffer = True
                native = getattr(native, 'elementType', None)
                if native is not None:
                    native = native.canonicalType
            return {'name': argument.name, 'direction': direction,
                    **({'dpi_output_buffer': True} if output_buffer else {}),
                    **value_type(argument.type, f'SV callable {symbol}.{argument.name}')}

        parameters = [binding for argument in actual.arguments
                      if (binding := attempt(parameter, argument)) is not None]
        timing = actual.subroutineKind.name.lower()
        result = ({'type': 'void'} if timing == 'task' or str(actual.returnType) == 'void'
                  else attempt(value_type, actual.returnType, f'SV callable {symbol} return'))
        if result is None:
            return
        method = {'canonical_id': owner + '#' + actual.name, 'name': actual.name,
                  'parameters': parameters, 'return_type': result['type'], 'timing': timing,
                  'static': True, 'virtual': False, 'pure_virtual': False}
        if 'handle' in result:
            method['return_handle'] = result['handle']
        self.callables[symbol] = {'symbol': symbol, 'method': method}

    def constant(self, actual, *, symbol=None):
        from .declarations import _source_semantic_type_declaration

        native_symbol, scope = self.source_symbol(actual)
        symbol = symbol or native_symbol
        where = f'SV constant {symbol}'
        binding = _source_semantic_type_declaration(actual.type, where=where,
            value_annotations=self.value_annotations, value_exports=self)
        codec = svtypes.materialize_type_spec(svtypes.type_spec_from_identity(
            binding['svtypes'], location=where), location=where)
        schema = svtypes.schema_descriptor(codec).to_dict()['schema']
        if not actual.value:
            raise SVXInheritanceError(f'{where} has no valid compile-time value')
        try:
            value = self._constant_value(actual.type, actual.value.value, schema)
            data = codec.pack(value)
            declaration, = parse_constant_exports([{'symbol': symbol, 'svtypes': binding['svtypes'],
                'schema': schema, 'encoding_descriptor': svtypes.encoding_descriptor(codec).to_dict(),
                **({'default_class_owners': self._default_owners(symbol)} if self._default_owners(symbol) else {}),
                'data': data.hex(), **({'source_scope': scope} if scope is not None else {})}])
        except (TypeError, ValueError, KeyError, AttributeError, OverflowError) as error:
            raise SVXInheritanceError(f'{where} cannot be represented by its public SvTypes type: {error}') from error
        self.constants[declaration.key] = declaration

    def _constant_value(self, actual, value, schema):
        actual = actual.canonicalType
        kind = schema['kind']
        if kind in {'bits', 'enum'}:
            if schema['state_domain'] == '4state':
                if not value.hasUnknown:
                    return svtypes.LogicValue(schema['width'], int(value) & ((1 << schema['width']) - 1))
                from pyslang import LiteralBase
                digits = value.toString(LiteralBase.Binary, False)
                return svtypes.LogicValue.from_string(digits.rjust(schema['width'], '0'))
            if value.hasUnknown:
                raise ValueError('X/Z bits cannot be encoded by this two-state SvTypes declaration')
            result = int(value)
            if schema['signed'] and result >= 1 << (schema['width'] - 1):
                result -= 1 << schema['width']
            return result
        if kind in {'string', 'real'}:
            return value
        if kind == 'struct':
            result = svtypes.materialize_type_spec(_schema_annotation(schema, self.modules.named),
                                                   location=actual.lexicalPath)
            native_fields = {field.name: field for field in actual if field.kind.name == 'Field'}
            for index, field in enumerate(schema['fields']):
                native = native_fields[field['name']]
                if schema['packed']:
                    selected = value.slice(native.bitOffset + native.type.bitWidth - 1, native.bitOffset)
                else:
                    selected = value[index].value
                getattr(result, field['name']).value = self._constant_value(native.type, selected, field['type'])
            return result
        if kind in {'array', 'dyn_array', 'queue'}:
            return [self._constant_value(actual.elementType, item.value, schema['element']) for item in value]
        raise ValueError(f'compile-time values of schema kind {kind!r} are not supported')

    def _add(self, symbol, annotation, scope=None, *, interface_owner=None):
        codec = svtypes.materialize_type_spec(annotation, location=symbol)
        schema = svtypes.schema_descriptor(codec).to_dict()['schema']
        if schema['kind'] not in {'enum', 'struct'}:
            # SvTypes normalizes single-dimensional packed shapes to widths.
            # Emit the same public spelling that its source schema describes.
            annotation = _schema_annotation(schema, self.modules.named)
        declaration, = parse_value_exports([{'symbol': symbol,
            'svtypes': svtypes.type_spec_identity(annotation),
            **({'default_class_owners': self._default_owners(symbol)} if self._default_owners(symbol) else {}),
            'schema': schema, **({'source_scope': scope} if scope is not None else {}),
            **({'interface_owner': interface_owner} if interface_owner else {})}])
        annotation = self.modules.add(declaration,
            annotation=annotation if not self.modules.codegen else None)
        self.declarations[declaration.key] = declaration
        return annotation

    def interface_annotation(self, actual, owner, path, *, where):
        containers = []
        while actual.canonicalType.kind.name in {
            'FixedSizeUnpackedArrayType', 'DynamicArrayType', 'QueueType', 'AssociativeArrayType',
        }:
            array = actual.canonicalType
            containers.append(array)
            actual = array.elementType
        named = interface_nominal_type(actual, owner)
        if named is None:
            return None
        if not named.name or owner.lookupName(named.name) is None:
            raise SVXInheritanceError(f'{where}: interface-local value requires a named type in the source interface')
        annotation = self.annotation(named, where=where, interface_path=path)
        dimensions = []
        for array in reversed(containers):
            kind = array.kind.name
            if kind == 'FixedSizeUnpackedArrayType':
                dimension = array.range
                if dimension.left != 0 or dimension.right != dimension.width - 1:
                    raise SVXInheritanceError(
                        f'{where}: interface-local unpacked range {dimension} must be zero-based and ascending')
                annotation = svtypes.Array[annotation, dimension.width]
                dimensions.append(f'[{dimension.width}]')
            elif kind == 'DynamicArrayType':
                annotation = svtypes.DynArray[annotation]
                dimensions.append('[]')
            elif kind == 'QueueType':
                if array.maxBound:
                    raise SVXInheritanceError(f'{where}: interface-local bounded queue is not supported')
                annotation = svtypes.Queue[annotation]
                dimensions.append('[$]')
            else:
                index = array.indexType
                if index is None or index.canonicalType.kind.name != 'StringType':
                    raise SVXInheritanceError(f'{where}: interface-local associative arrays currently require string keys')
                annotation = svtypes.AssocArray[svtypes.String, annotation]
                dimensions.append('[string]')
        symbol = '::'.join((*path, named.name))
        return annotation, symbol + (' ' + ''.join(reversed(dimensions)) if dimensions else '')

    def annotation(self, actual, *, where, public_symbol=None, interface_path=()):
        from .declarations import _source_semantic_type_declaration, _validate_source_value_schema
        from .sv_selection import matches_sv_selector

        interface_owner = interface_path[0] if interface_path else None
        if interface_owner is None:
            symbol, scope = self.source_symbol(actual)
        else:
            symbol, scope = '::'.join((*interface_path, actual.name)), None
        native_symbol = symbol
        symbol = public_symbol or symbol
        if any(matches_sv_selector(value_key(symbol, scope), pattern) for pattern in self.exclude):
            raise SVXInheritanceError(f'{where} requires excluded SV value type {symbol}')
        key = value_key(symbol, scope)
        if key in self.modules.annotations:
            return self.modules.annotations[key]
        canonical = actual.canonicalType
        if canonical.kind.name in {'EnumType', 'PackedStructType', 'UnpackedStructType'}:
            visibility = getattr(actual, 'visibility', None)
            if visibility is not None and visibility.name in {'Local', 'Protected'}:
                raise SVXInheritanceError(
                    f'{where}: named value type {symbol} is {visibility.name.lower()}; '
                    'the generated external value bridge requires an accessible public type')
            known_origin = self.named_value_origins.get(canonical) or self.class_value_symbols.get(canonical)
            anchored_here = known_origin == (native_symbol, scope)
            if (interface_owner is None and not anchored_here and actual.kind.name == 'TypeAlias'
                    and actual.targetType.type.kind.name == 'TypeAlias'):
                return self._add(symbol, self.annotation(actual.targetType.type, where=where), scope)
            origin = (native_symbol if interface_owner else
                      known_origin[0] if known_origin is not None and known_origin[1] == scope
                      else self.source_symbol(canonical)[0] if canonical.name else native_symbol)
            if symbol != origin:
                annotation = self.modules.annotations.get(value_key(origin, scope))
                if annotation is None:
                    source = actual if not canonical.name and native_symbol == origin else canonical
                    annotation = self.annotation(source, where=where)
                return self._add(symbol, annotation, scope)
            from .scoped_exports import scoped_public_module
            from .source_scopes import source_class_parts
            parts = source_class_parts(symbol, scope)
            if not parts:
                raise SVXInheritanceError(f'{where}: automatic value export currently requires a package type: {symbol}')
            module, name = scoped_public_module(symbol, scope), parts[-1]
            qualname = '.'.join(parts)
            if canonical.kind.name == 'EnumType':
                if canonical.isFourState:
                    raise SVXInheritanceError(f'{where}: SvTypes Enum cannot preserve this four-state enum')
                members = {}
                for member in canonical:
                    if member.kind.name != 'EnumValue':
                        continue
                    if member.value.hasUnknown():
                        raise SVXInheritanceError(f'{where}: enum literal {member.name} has X/Z bits unsupported by SvTypes Enum')
                    members[member.name] = int(member.value.value)
                base = svtypes.Enum[svtypes.Bit[canonical.bitWidth,
                       svtypes.Signed if canonical.isSigned else svtypes.Unsigned]]
                annotation = new_class(name, (base,), {},
                    lambda namespace: namespace.update({'__module__': module, '__qualname__': qualname, **members}))
            else:
                fields = {}
                owner = actual.parentScope if interface_owner else None
                for field in canonical:
                    if field.kind.name != 'Field':
                        continue
                    location = f'{where}.{field.name}'
                    local = (self.interface_annotation(field.type, owner, interface_path, where=location)
                             if owner is not None else None)
                    if local is not None:
                        fields[field.name] = svtypes.materialize_type_spec(local[0], location=location)
                        continue
                    field_type = resolve_interface_value_alias(field.type, owner) if owner is not None else field.type
                    binding = _source_semantic_type_declaration(field_type,
                        where=location, value_annotations=self.value_annotations, value_exports=self)
                    annotation = svtypes.type_spec_from_identity(binding['svtypes'], location=where)
                    fields[field.name] = svtypes.materialize_type_spec(annotation, location=where)
                from .struct_contract import struct_base
                base = struct_base(canonical.kind.name == 'PackedStructType', where=where)
                annotation = type(name, (base,), {'__module__': module, '__qualname__': qualname, **fields})
            _validate_source_value_schema(canonical,
                svtypes.schema_descriptor(annotation).schema, where=where)
            self.named_value_origins.setdefault(canonical, (symbol, scope))
            if scope is None and self._generic_value_owner(canonical):
                self.class_value_symbols.setdefault(canonical, (symbol, scope))
            return self._add(symbol, annotation, scope, interface_owner=interface_owner)
        binding = _source_semantic_type_declaration(actual, where=where,
            value_annotations=self.value_annotations, value_exports=self)
        annotation = svtypes.type_spec_from_identity(binding['svtypes'], location=where)
        return self._add(symbol, annotation, scope)

    def select(self, paths, *, types=(), constants=(), callables=(), packages=(), recursive=False, parse_options=None, compilation_unit=False):
        from pyslang.ast import Compilation
        from pyslang.syntax import SyntaxKind
        from .sv_scan import _parse_sources, _pyslang, _lookup_sv_symbol, _token_text, _source_display_name
        from .sv_selection import source_packages, select_package_names, matches_sv_selector as matches

        package_imports = source_packages(paths, parse_options=parse_options, compilation_unit=compilation_unit)
        owned = select_package_names(package_imports, packages, recursive)
        # Exact package-level selectors cannot select class descendants. Their
        # actual type dependencies still resolve through annotation/class_lookup.
        exact_values = (frozenset((*types, *constants))
                        if not owned and not callables and (types or constants)
                        and all(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*::[A-Za-z_][A-Za-z0-9_$]*', pattern)
                                and pattern.split('::', 1)[0] in package_imports
                                for pattern in (*types, *constants)) else None)
        candidate_packages = set(owned)
        for pattern in (*types, *constants, *callables):
            candidate_packages.update(package for package in package_imports
                if '::' not in pattern or fnmatchcase(package, pattern.split('::')[0]))
        compilation = Compilation()
        names = []

        def typedefs(scope, members):
            for member in members:
                if member.kind == SyntaxKind.ClassDeclaration:
                    if exact_values is None:
                        typedefs(scope + '::' + _token_text(member.name), member.items)
                elif member.kind == SyntaxKind.TypedefDeclaration:
                    name = scope + '::' + _token_text(member.name)
                    if exact_values is None or name in exact_values:
                        names.append(name)
                elif member.kind == SyntaxKind.ClassPropertyDeclaration:
                    if any(_token_text(qualifier) in {'local', 'protected'} for qualifier in member.qualifiers):
                        continue
                    declaration = member.declaration
                    if declaration.kind == SyntaxKind.TypedefDeclaration:
                        names.append(scope + '::' + _token_text(declaration.name))

        for _, tree in _parse_sources(_pyslang(), paths, parse_options=parse_options, compilation_unit=compilation_unit):
            compilation.addSyntaxTree(tree)
            roots = (tree.root,) if tree.root.kind == SyntaxKind.PackageDeclaration else getattr(tree.root, 'members', ())
            for root in roots:
                if root.kind == SyntaxKind.PackageDeclaration:
                    package = root.header.name.valueText
                    if package in candidate_packages:
                        typedefs(package, root.members)
        from .sv_frontend import compile_source_trees
        compilation = compile_source_trees(compilation.getSyntaxTrees())
        self.class_lookup = lambda name: _lookup_sv_symbol(compilation, name)
        candidates = {}
        for name in names:
            actual = _lookup_sv_symbol(compilation, name)
            if actual is not None and not actual.canonicalType.isClass:
                candidates[name] = actual
        class_constants, class_contexts, inherited_constants, inherited_types = {}, {}, set(), set()
        callable_class_roots = []
        def class_members(native, prefix, owner=None, inherited=False, visiting=()):
            if native in visiting:
                return
            owner = owner or (native, prefix)
            for entry_name, member, kind, forwarded, alias, canonical, child in self._class_value_entries(native):
                name = prefix + '::' + entry_name
                if kind == 'TypeParameter':
                    member = alias
                    kind = 'TypeAlias'
                if kind == 'Parameter':
                    class_constants[name] = member
                    class_contexts[name] = owner
                    if inherited or forwarded:
                        inherited_constants.add(name)
                elif kind == 'TypeAlias' and child is None:
                    candidates[name] = member
                    class_contexts[name] = owner
                    if inherited or forwarded:
                        inherited_types.add(name)
                elif child is not None:
                    class_members(child, name, owner, inherited or forwarded, (*visiting, native))
        for package in sorted(candidate_packages) if exact_values is None else ():
            native_package = compilation.getPackage(package)
            if native_package is not None:
                for item in native_package:
                    if item.kind.name == 'GenericClassDef' and (types or constants or owned):
                        resolved = native_package.lookupName(item.name)
                        if resolved is None or not getattr(resolved, 'isClass', False):
                            continue
                        native = resolved.canonicalType
                        if any(member.kind.name == 'TypeParameter' and member.targetType.type.isError
                               or member.kind.name == 'Parameter' and not member.isLocalParam and not member.value
                               for member in native):
                            continue
                        callable_class_roots.append((native, item.lexicalPath))
                        class_members(native, item.lexicalPath)
                    elif item.kind.name == 'ClassType':
                        callable_class_roots.append((item, item.lexicalPath))
                        if types or constants or owned:
                            class_members(item, item.lexicalPath)
                    elif item.kind.name == 'TypeAlias' and item.canonicalType.isClass:
                        callable_class_roots.append((item.canonicalType, item.lexicalPath))
                        if types or constants or owned:
                            class_members(item.canonicalType, item.lexicalPath)
        unit_constants = {}
        instance_contexts = {}
        instance_patterns = [pattern for pattern in (*types, *constants)
            if '.' in pattern or not pattern.startswith('$unit') and pattern.split('::', 1)[0] not in package_imports]
        if instance_patterns:
            from .sv_frontend import source_elaboration_mode
            from .sv_inventory import declaration_inventory
            from .source_scopes import selected_native_scopes
            requested = any('.' in pattern for pattern in instance_patterns)
            if not requested:
                inventory = declaration_inventory(paths, parse_options=parse_options,
                    compilation_unit=compilation_unit, kinds=('type', 'constant'))
                requested = any(any(owner['kind'] in {'module', 'interface', 'program', 'generate'}
                                    for owner in item['scope'])
                    and any(fnmatchcase(item['name'], pattern.split('::')[-1]) for pattern in instance_patterns)
                    for item in inventory['declarations'])
            if requested:
                if source_elaboration_mode() == 'packages':
                    raise SVXInheritanceError('instance-owned values require design hierarchy elaboration; use --sv-elaboration all')
                for native, scope in selected_native_scopes(compilation, instance_patterns):
                    local_types, local_constants = self.register_instance(native, scope)
                    candidates.update(local_types)
                    unit_constants.update(local_constants)
                    instance_contexts.update((key, scope) for key in (*local_types, *local_constants))
        want_units = any('::' not in pattern or pattern.split('::', 1)[0] not in package_imports
                         for pattern in (*types, *constants))
        for index, unit in enumerate(compilation.getRoot().compilationUnits if want_units else ()):
            self.unit_indices[unit] = index
            def unit_types(scope):
                for item in scope:
                    if item.kind.name == 'TypeAlias':
                        self.unit_symbols[item] = index
                        if item.canonicalType.lexicalPath == item.lexicalPath:
                            self.unit_symbols[item.canonicalType] = index
                        if item.canonicalType.isClass and item.canonicalType.genericClass is not None:
                            class_members(item.canonicalType, f'$unit[{index}]::{item.lexicalPath}')
                        if (not item.canonicalType.isClass
                                and getattr(getattr(item, 'visibility', None), 'name', '') not in {'Local', 'Protected'}):
                            candidates[f'$unit[{index}]::{item.lexicalPath}'] = item
                            if self._is_generic_unit_value(item.canonicalType) and item.canonicalType.kind.name in {
                                'EnumType', 'PackedStructType', 'UnpackedStructType',
                            }:
                                self.class_value_symbols.setdefault(item.canonicalType, (
                                    '$unit::' + item.lexicalPath, {'kind': 'compilation_unit', 'index': index}))
                    elif item.kind.name == 'GenericClassDef':
                        resolved = scope.lookupName(item.name)
                        if resolved is not None and getattr(resolved, 'isClass', False):
                            native = resolved.canonicalType
                            if not any(member.kind.name == 'TypeParameter' and member.targetType.type.isError
                                       or member.kind.name == 'Parameter' and not member.isLocalParam and not member.value
                                       for member in native):
                                class_members(native, f'$unit[{index}]::{item.lexicalPath}')
                    elif item.kind.name == 'ClassType':
                        unit_types(item)
                    elif item.kind.name == 'Parameter':
                        self.unit_symbols[item] = index
                        unit_constants[f'$unit[{index}]::{item.lexicalPath}'] = item
            # Packages have their own scope; do not reinterpret their types as $unit.
            unit_types(unit)

        selected = {name for name in candidates if name.split('::')[0] in owned and name not in inherited_types}
        for pattern in types:
            found = {name for name in candidates if matches(name, pattern)}
            if not found:
                raise SVXInheritanceError(f'SV type selector {pattern!r} matched no package value typedef, $unit value typedef or instance value typedef')
            exact = not any(char in re.sub(r'\[-?[0-9]+\]', '', re.sub(r'^\$unit\[\d+\]', '$unit', pattern)) for char in '*?[')
            if exact and len(found) > 1:
                raise SVXInheritanceError(f'ambiguous SV type {pattern!r}: ' + ', '.join(sorted(map(_source_display_name, found))))
            selected.update(found)
        selected = {name for name in selected if not any(matches(name, pattern) for pattern in self.exclude)}
        if types and not selected:
            raise SVXInheritanceError('SV value export selection is empty after exclusions')
        for name in sorted(selected):
            if name in class_contexts:
                self.register_class_values(*class_contexts[name])
            with self.instance_context(instance_contexts.get(name)):
                attempt(self.annotation, candidates[name], where=f'SV value type {name}',
                    public_symbol=name if not name.startswith(('$unit[', '$instance[')) else None)
        if not (constants or callables or owned):
            return
        constant_candidates, callable_candidates = {**unit_constants, **class_constants}, {}
        for package in sorted(candidate_packages):
            native_package = compilation.getPackage(package)
            if native_package is not None:
                for item in native_package:
                    if item.kind.name == 'Parameter':
                        constant_candidates[item.lexicalPath] = item
                    elif item.kind.name == 'Subroutine':
                        callable_candidates[item.lexicalPath] = item
        selected_constants = {name for name in constant_candidates
                              if name.split('::')[0] in owned and name not in inherited_constants}
        for pattern in constants:
            found = {name for name in constant_candidates if matches(name, pattern)}
            if not found:
                raise SVXInheritanceError(f'SV constant selector {pattern!r} matched no package parameter/localparam or $unit parameter/localparam or instance parameter/localparam (including ordinary class-owned declarations)')
            exact = not any(char in re.sub(r'\[-?[0-9]+\]', '', re.sub(r'^\$unit\[\d+\]', '$unit', pattern)) for char in '*?[')
            if exact and len(found) > 1:
                raise SVXInheritanceError(f'ambiguous SV constant {pattern!r}: ' + ', '.join(sorted(map(_source_display_name, found))))
            selected_constants.update(found)
        selected_constants = {name for name in selected_constants if not any(
            matches(name, pattern)
            for pattern in self.exclude_constants)}
        if constants and not selected_constants:
            raise SVXInheritanceError('SV constant export selection is empty after exclusions')
        for name in sorted(selected_constants):
            if name in class_contexts:
                self.register_class_values(*class_contexts[name])
            with self.instance_context(instance_contexts.get(name)):
                attempt(self.constant, constant_candidates[name], symbol=name if not name.startswith(('$unit[', '$instance[')) else None)
        selected_callables = {name for name in callable_candidates if name.split('::')[0] in owned}
        for pattern in callables:
            matches = {name for name in callable_candidates if fnmatchcase(
                name if '::' in pattern else name.split('::')[-1], pattern)}
            if not matches:
                raise SVXInheritanceError(f'SV callable selector {pattern!r} matched no package function/task')
            if '::' not in pattern and not any(char in pattern for char in '*?[') and len(matches) > 1:
                raise SVXInheritanceError(f'ambiguous SV callable {pattern!r}: ' + ', '.join(sorted(matches)))
            selected_callables.update(matches)
        selected_callables = {name for name in selected_callables if not any(
            fnmatchcase(name, pattern) or fnmatchcase(name.split('::')[-1], pattern)
            for pattern in self.exclude_callables)}
        if callables and not selected_callables:
            raise SVXInheritanceError('SV callable export selection is empty after exclusions')
        if selected_callables:
            for native, prefix in sorted(callable_class_roots,
                    key=lambda item: (item[0].genericClass is None, item[1])):
                self.register_class_values(native, prefix)
        for name in sorted(selected_callables):
            attempt(self.callable, callable_candidates[name])
