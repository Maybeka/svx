"""Keep member logic local, separating only pure contract data and codec records."""
import ast
import re
import json
from collections import deque
from pathlib import PurePosixPath
from .export_timing import measured, phase


_STATEMENT_CONTAINERS = (ast.stmt, ast.ExceptHandler, ast.match_case)
_PRIVATE_NAME = re.compile(r'_svx__[A-Za-z0-9_]+')


@measured('Python registration and scope scan')
def _python_registrations(tree, contract_literals):
    # Index lexical owners and candidate statements in one traversal; large
    # contract literals do not need parent entries or global node sorting.
    scopes = {}
    expressions = []
    occupied = set()
    statements_only = contract_literals is not None
    scope_symbols = {}
    def symbols(scope):
        if scope not in scope_symbols:
            imports = {alias.asname or alias.name: alias.name
                       for item in scope.body if isinstance(item, ast.ImportFrom)
                       and item.module == 'svx.inheritance'
                       for alias in item.names if alias.name in {'register_contract', 'register_constructor'}}
            blocked = set()
            arguments = getattr(scope, 'args', None)
            if arguments is not None:
                blocked.update(arg.arg for arg in
                    (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs,
                     *((arguments.vararg,) if arguments.vararg else ()),
                     *((arguments.kwarg,) if arguments.kwarg else ())))
            for item in scope.body:
                if isinstance(item, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    blocked.update(child.id for child in ast.walk(item)
                                   if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store))
            scope_symbols[scope] = imports, blocked
        return scope_symbols[scope]
    def registration(call, scope):
        while scope is not None:
            imports, blocked = symbols(scope)
            if call.func.id in imports:
                return imports[call.func.id]
            # Do not move a call through a locally shadowed function.
            if call.func.id in blocked:
                return None
            scope = scopes[scope]
        return None
    pending = deque([(tree, None)])
    scope_types = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    while pending:
        node, scope = pending.popleft()
        if isinstance(node, scope_types):
            scopes[node] = scope
            scope = node
        if isinstance(node, ast.Name):
            occupied.add(node.id)
        elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
              and isinstance(node.value.func, ast.Name)):
            call = node.value
            api = registration(call, scope)
            if api is not None:
                try:
                    values = {id(value): (contract_literals[value.id]
                              if contract_literals is not None and isinstance(value, ast.Name)
                              and value.id in contract_literals else ast.literal_eval(value))
                              for value in (*call.args, *(keyword.value for keyword in call.keywords))}
                except (ValueError, TypeError):
                    pass
                else:
                    expressions.append((node, call, api, values))
                    occupied.add(call.func.id)
                    # literal_eval established there are no lexical names
                    # inside the operands; do not traverse them a second time.
                    continue
        children = ast.iter_child_nodes(node)
        if statements_only:
            children = (child for child in children if isinstance(child, _STATEMENT_CONTAINERS))
        pending.extend((child, scope) for child in children)
    return expressions, occupied


class _PythonAliasNames:
    def __init__(self, tree, source, expressions, occupied, *, statements_only):
        self.tree = tree
        self.occupied = occupied
        self.registrations = {node for node, _, _, _ in expressions} if statements_only else None
        self.possible = set(_PRIVATE_NAME.findall(source)) if statements_only and source.isascii() else None

    def reserve(self, alias):
        while True:
            if self.registrations is not None and (self.possible is None or alias in self.possible):
                # Use the original AST name rules on a possible collision.
                # The text index is only a negative filter, not a name table.
                pending = [self.tree]
                while pending:
                    node = pending.pop()
                    if node in self.registrations:
                        continue
                    if isinstance(node, ast.Name):
                        self.occupied.add(node.id)
                    else:
                        pending.extend(ast.iter_child_nodes(node))
                self.registrations = None
            if alias not in self.occupied:
                self.occupied.add(alias)
                return alias
            alias += '_'



@measured('Python contract layout')
def split_python_support(sources, *, contract_literals=None):
    from .generated_names import readable
    from .python_literals import format_literal, LiteralName
    result = dict(sources)
    for path, source in sources.items():
        if path.suffix != '.py' or not source.startswith('# Generated by svx inheritance-gen.'):
            continue
        with phase('Python generated syntax parse'):
            tree = ast.parse(source)
        expressions, occupied = _python_registrations(tree, contract_literals)
        if not expressions:
            continue
        aliases = _PythonAliasNames(tree, source, expressions, occupied, statements_only=contract_literals is not None)
        edits = []
        constants = []
        support_names = set()
        support_path = PurePosixPath('svx_support') / path
        support_module = '.'.join(support_path.parent.parts if support_path.name == '__init__.py'
                                  else support_path.with_suffix('').parts)
        type_specs = {}
        type_counts = {}
        metadata_specs = {}
        metadata_counts = {}
        metadata_keys = {}
        metadata_labels = {}
        snapshots = []
        type_keys = {}
        def metadata_key(name, value):
            if (name not in {'ref_native_fields', 'ref_native_methods', 'ref_native_paths'}
                    or type(value) is not tuple or not value):
                return None
            identity = id(value)
            if identity not in metadata_keys:
                def immutable(item):
                    return type(item) is str or type(item) is tuple and all(immutable(child) for child in item)
                metadata_keys[identity] = value if immutable(value) else None
            immutable_value = metadata_keys[identity]
            return (name, immutable_value) if immutable_value is not None else None
        def type_key(value):
            if (isinstance(value, dict) and 'unified_type_name' in value
                    and 'encoding_descriptor' in value and ('svtypes' in value or 'python' in value)):
                # Registration values remain live and unmodified for this file.
                # Count/share passes need the same key, not repeated JSON copies.
                identity = id(value)
                if identity not in type_keys:
                    type_keys[identity] = json.dumps(value, sort_keys=True, separators=(',', ':'))
                return type_keys[identity]
            return None
        def count_types(value, context=None):
            key = type_key(value)
            if key is not None:
                type_specs.setdefault(key, value)
                type_counts[key] = type_counts.get(key, 0) + 1
            elif isinstance(value, dict):
                for name, item in value.items():
                    metadata = metadata_key(name, item)
                    if metadata is not None:
                        metadata_specs.setdefault(metadata, item)
                        metadata_counts[metadata] = metadata_counts.get(metadata, 0) + 1
                        if metadata not in metadata_labels:
                            metadata_labels[metadata] = context
                        elif metadata_labels[metadata] != context:
                            metadata_labels[metadata] = None
                    else:
                        owner = (name if isinstance(name, str) and '#' in name
                                 and name.startswith(('sv://', 'py://', 'svpkg://')) else context)
                        count_types(item, owner)
            elif isinstance(value, (tuple, list)):
                for item in value:
                    count_types(item, context)
        def share_types(value):
            key = type_key(value)
            if key in type_names:
                return LiteralName(type_names[key])
            if isinstance(value, dict):
                result = {}
                for name, item in value.items():
                    if name == 'encoding_descriptor' and key is not None:
                        continue
                    metadata = metadata_key(name, item)
                    if metadata in metadata_names:
                        result[name] = LiteralName(metadata_names[metadata])
                    elif metadata is not None:
                        result[name] = item
                    else:
                        result[name] = share_types(item)
                return result
            if isinstance(value, (tuple, list)):
                return type(value)(share_types(item) for item in value)
            return value
        with phase('Python contract data preparation'):
            # AST columns are UTF-8 byte offsets. Index the file once rather than
            # having get_source_segment split the entire file for every literal.
            data = source.encode('utf-8')
            offsets = [0, *(match.end() for match in re.finditer(rb'\r\n|\r|\n', data))]
            offsets.append(len(data))
            def source_segment(node):
                return data[offsets[node.lineno-1]+node.col_offset:
                            offsets[node.end_lineno-1]+node.end_col_offset].decode('utf-8')
            registrations = []
            for node, call, api, values in sorted(expressions, key=lambda item: item[0].lineno):
                start = offsets[node.lineno-1]
                if data[start:start+node.col_offset].strip():
                    continue  # Preserve inline suites and multiple statements.
                if data[offsets[node.end_lineno-1]+node.end_col_offset:offsets[node.end_lineno]].strip():
                    continue
                if any(keyword.arg is None for keyword in call.keywords):
                    continue
                registrations.append((node, call, api, values))
                for value in values.values():
                    count_types(value)
            type_names = {}
            def type_label(identity):
                kind = identity.get('kind')
                if kind == 'collection':
                    args = identity['args']
                    return identity['name'] + '_' + type_label(args[0]) + (
                        '_' + str(args[1]) if len(args) > 1 and not isinstance(args[1], dict) else '')
                if kind == 'specialization':
                    dimensions = identity.get('args', [[]])[0]
                    return identity['base'].get('name', 'value') + '_' + readable(str(dimensions))
                if kind == 'remote_ref':
                    return identity['target'].split('://')[-1].partition('#')[0].replace('/', '_') + '_handle'
                return identity.get('qualname') or identity.get('name') or identity.get('symbol') or 'value'
            for key, value in type_specs.items():
                snapshots.append((value['unified_type_name'], value))
                if type_counts[key] < 2:
                    continue
                identity = value.get('svtypes') or value.get('python')
                base = '_svx__type_' + readable(type_label(identity))[:48]
                symbol = base
                suffix = 2
                while symbol in support_names:
                    symbol = f'{base}_{suffix}'
                    suffix += 1
                support_names.add(symbol)
                type_names[key] = symbol
                constants.extend([f'{symbol} = ' + format_literal(
                    {name: item for name, item in value.items() if name != 'encoding_descriptor'}), ''])
            metadata_names = {}
            for key, value in metadata_specs.items():
                count = metadata_counts[key]
                if count < 2:
                    continue
                category = key[0].removeprefix('ref_native_')
                context = metadata_labels[key]
                if context:
                    owner = context.split('/')[-1].replace('#', '_')
                else:
                    identity = (value[0][1] if category == 'paths' and isinstance(value[0], tuple)
                                and len(value[0]) > 1 else value[0])
                    owner = str(identity).split('/')[-1].partition('#')[0].rsplit('.', 1)[0]
                base = '_svx__ref_' + category + '_' + readable(owner)[:48]
                symbol = base
                suffix = 2
                while symbol in support_names:
                    symbol = f'{base}_{suffix}'
                    suffix += 1
                literal = format_literal(value)
                # Skip tiny tuples when the common name would cost more source text.
                if count * len(literal) <= len(literal) + len(symbol) + 5 + count * len(symbol):
                    continue
                support_names.add(symbol)
                metadata_names[key] = symbol
                constants.extend([f'{symbol} = ' + literal, ''])
        with phase('Python contract output rendering'):
            for node, call, api, values in registrations:
                first = values[id(call.args[0])] if call.args else api
                identity = next(iter(first), api) if isinstance(first, dict) else first
                label = readable('/'.join(str(identity).split('/')[-2:]))[:52]
                imports = []
                def operand(value, name):
                    if isinstance(value, ast.Constant):
                        return source_segment(value)
                    base = label + '_' + name
                    symbol = base
                    suffix = 2
                    while symbol in support_names:
                        symbol = f'{base}_{suffix}'
                        suffix += 1
                    support_names.add(symbol)
                    alias = aliases.reserve('_svx__' + symbol)
                    imports.append(f'{symbol} as {alias}')
                    constants.extend([f'{symbol} = '+format_literal(share_types(values[id(value)])), ''])
                    return alias
                names = ('contract',) if api == 'register_contract' else ('class_id', 'parameters')
                arguments = [operand(value, names[index] if index < len(names) else f'argument_{index+1}')
                             for index, value in enumerate(call.args)]
                arguments.extend(keyword.arg+'='+operand(keyword.value, keyword.arg)
                                 for keyword in call.keywords)
                if not imports:
                    continue
                start = offsets[node.lineno-1]
                indent = data[start:start+node.col_offset].decode('utf-8')
                edits.append((node.lineno-1, node.end_lineno,
                              [f'{indent}from {support_module} import '+', '.join(imports),
                               f'{indent}{call.func.id}('+', '.join(arguments)+')']))
            if not edits:
                continue
            if support_path in result:
                raise ValueError(f'generated support path collides with an existing output: {support_path}')
            source_lines = re.split(r'\r\n|\r|\n', source)
            lines = source_lines[:-1] if source_lines[-1] == '' else source_lines[:]
            for start, end, replacement in reversed(edits):
                lines[start:end] = replacement
            result[path] = '\n'.join(lines)+'\n'
            result[support_path] = '\n'.join([
                '# Generated by svx inheritance-gen.',
                f'# Private execution contracts for {path.as_posix()}.',
                '# Literal data only; registration remains beside the owning declaration.', '', *constants])
            if snapshots:
                audit_path = PurePosixPath('svx_audits') / path
                audit_module = '.'.join(audit_path.parent.parts if audit_path.name == '__init__.py'
                                        else audit_path.with_suffix('').parts)
                result[support_path] += f'\n__svx_audit_module__ = {audit_module!r}\n'
                result[audit_path] = ('# Generated by svx inheritance-gen.\n'
                                      '# Optional encoding snapshots; never imported by bootstrap.\n'
                                      'snapshots = ' + format_literal(snapshots) + '\n')
                for depth in range(1, len(audit_path.parts)):
                    result.setdefault(PurePosixPath(*audit_path.parts[:depth], '__init__.py'),
                                      '# Generated by svx inheritance-gen.\n')
            for depth in range(1, len(support_path.parts)):
                initializer = PurePosixPath(*support_path.parts[:depth], '__init__.py')
                if initializer != support_path:
                    result.setdefault(initializer, '# Generated by svx inheritance-gen.\n')
    return result


def _sv_factory_declaration(node):
    kind = type(node).__name__
    if kind == 'ClassDeclarationSyntax':
        name = node.name.valueText
        if name.startswith('_svx__') and name.endswith('_constructor_request'):
            return True
        clause = node.implementsClause
        if clause is not None:
            for interface in clause.interfaces:
                interface_kind = type(interface).__name__
                if interface_kind == 'IdentifierNameSyntax':
                    if interface.getFirstToken().valueText == 'svx_factory':
                        return True
                elif (interface_kind == 'ScopedNameSyntax'
                      and type(interface.left).__name__ == 'IdentifierNameSyntax'
                      and type(interface.right).__name__ == 'IdentifierNameSyntax'
                      and interface.left.getFirstToken().valueText == 'svx_pkg'
                      and interface.right.getFirstToken().valueText == 'svx_factory'):
                    return True
        return False
    if kind == 'FunctionDeclarationSyntax':
        prototype = node.prototype
        name = prototype.name.getFirstToken().valueText
        return (prototype.returnType is not None and prototype.returnType.getFirstToken().valueText == 'void'
                and name.startswith('register_') and name.endswith('_factory'))
    if kind == 'DataDeclarationSyntax':
        declarations = [item for item in node.declarators if type(item).__name__ == 'DeclaratorSyntax']
        return bool(declarations) and all(item.name.valueText.endswith('_factory_instance') for item in declarations)
    return False


def split_sv_support(sources, *, parse_options=None):
    """Extract record packages without changing their lexical placement.

    The output root must be on the SV include search path. Include fragments
    are not separate compilation units; consumers compile the original roots.
    """
    from .sv_scan import _pyslang, _check_source_diagnostics
    from .cli import sv_dir
    from pyslang import SourceManager
    result = dict(sources)
    include_root = None
    for path, source in sources.items():
        if path.suffix != '.sv':
            continue
        with phase('Generated SV syntax validation'):
            if include_root is None:
                include_root = str(sv_dir().parent)
            manager = SourceManager()
            manager.addUserDirectories(include_root)
            buffer = manager.assignText('source', source)
            tree = _pyslang().SyntaxTree.fromBuffer(buffer, manager,
                **({'options': parse_options} if parse_options is not None else {}))
            _check_source_diagnostics(tree, path)
        _extract_sv_support(path, source, manager, buffer.id, tree.root, result)
    return result


@measured('Generated SV support extraction')
def _extract_sv_support(path, source, manager, buffer_id, root, result):
    def owned_span(node):
        span = node.sourceRange
        start, end = span.start, span.end
        if (start.buffer == buffer_id and end.buffer == buffer_id
                and manager.isFileLoc(start) and manager.isFileLoc(end)):
            return start.offset, end.offset
        return None

    records, packages = [], []
    roots = [root] if hasattr(root, 'header') else getattr(root, 'members', ())
    for node in roots:
        if str(node.kind) != 'SyntaxKind.PackageDeclaration':
            continue
        name = str(node.header.name)
        if name.strip() == 'svx_call_records_pkg':
            records.append(node)
        else:
            packages.append((name, node))
    if len(records) > 1:
        raise ValueError(f'multiple call record packages in {path}')

    view = None
    edits = []

    def original(start, end):
        nonlocal view
        if view is None:
            view = memoryview(source.encode('utf-8'))
        return str(view[start:end], 'utf-8')

    if records and (span := owned_span(records[0])) is not None:
        support = PurePosixPath('support') / path.parent / (path.stem + '_call_records.svh')
        if support in result:
            raise ValueError(f'generated support path collides with an existing output: {support}')
        start, end = span
        result[support] = ('// Generated by svx inheritance-gen.\n'
                           f'// Private call records; included by {path.as_posix()}.\n'
                           + original(start, end) + '\n')
        edits.append((start, end, f'`include "{support.as_posix()}"'.encode()))
    factory_sections = []
    factory_support = PurePosixPath('support') / path.parent / (path.stem + '_factories.svh')
    for name, package in packages:
        if owned_span(package) is None:
            continue
        groups = []
        for index, node in enumerate(package.members):
            if not _sv_factory_declaration(node) or (span := owned_span(node)) is None:
                continue
            if not groups or groups[-1][-1][0] + 1 != index:
                groups.append([])
            groups[-1].append((index, *span))
        if not groups:
            continue
        selector_prefix = '_SVX_FACTORY_' + re.sub(r'\W', '_', str(path) + '_' + name)
        for group_index, group in enumerate(groups):
            selector = selector_prefix + '_' + str(group_index)
            factory_sections.append('`ifdef ' + selector + '\n' + '\n\n'.join(
                original(start, end) for _, start, end in group) + '\n`endif\n')
            for index, (_, start, end) in enumerate(group):
                replacement = (f'`define {selector}\n`include "{factory_support.as_posix()}"\n`undef {selector}'
                               if index == 0 else '')
                edits.append((start, end, replacement.encode()))
    if factory_sections:
        if factory_support in result:
            raise ValueError(f'factory support output collision: {factory_support}')
        result[factory_support] = '// Generated by svx inheritance-gen.\n' + '\n'.join(factory_sections)
    # Keep executable member logic together. Only shared codec records move.
    if edits:
        chunks, cursor = [], 0
        for start, end, replacement in sorted(edits):
            if start < cursor:
                raise ValueError(f'overlapping generated support edits in {path}')
            chunks.extend((view[cursor:start], replacement))
            cursor = end
        chunks.append(view[cursor:])
        result[path] = b''.join(chunks).decode('utf-8')


@measured('SV layout, macros and factory support')
def with_sv_support(sources, *, parse_options=None):
    """Assemble editable SV roots, include support and a relocatable -F list."""
    result = split_sv_support(sources, parse_options=parse_options)
    from .field_kernels import compact_field_bindings, has_field_accessor_templates
    roots = [path for path in sources if path.suffix == '.sv']
    with phase('Generated SV field compaction'):
        native_aliases = {}
        if any(has_field_accessor_templates(result[path]) for path in roots):
            native_aliases = {alias: native for source in sources.values()
                              if 'SVXValue_' in source or 'SVXScopedValue_' in source
                              for native, alias in re.findall(r'\btypedef\s+([\w:]+)\s+(SVX(?:Scoped)?Value_\w+)\s*;', source)}
        for path in roots:
            header = PurePosixPath('support') / path.parent / (path.stem + '_fields.svh')
            result[path], definitions = compact_field_bindings(result[path], header.as_posix(), native_aliases)
            if definitions is not None:
                result[header] = definitions
    if roots:
        path = PurePosixPath('sources.f')
        if path in result:
            raise ValueError('generated SV filelist path collides with an existing output')
        result[path] = '\n'.join(['// Generated by svx inheritance-gen.', '+incdir+.',
                                 *(f'"{root.as_posix()}"' for root in roots), ''])
    return result
