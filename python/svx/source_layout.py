"""Source-copy integration backend for the explicit inheritance-gen output mode."""

from __future__ import annotations

import json
from pathlib import Path
import re
from collections.abc import Mapping
from dataclasses import replace
from types import SimpleNamespace

from .errors import SVXInheritanceError
from .generated_names import with_sv_names
from .inheritance import (
    Manifest, _emit_planned_sv_root_sv_projection, _emit_sv_projection_factory,
    _emit_sv_static_gateway, _projection_helper_package, _sv_generated_names,
    _sv_root_artifact_portions, _sv_root_construction_plan, _unbridged_sv_ancestors,
    _all_manifest_classes, _manifest_lineage_contexts,
    _python_root_artifact_portions, _python_root_construction_plan,
    _emit_planned_python_root_sv_projection,
    _emit_sv_external_handle_adapters, _manifest_handle_bindings, _handle_adapter_name,
    projection_plans, emit_sv_mirrors, emit_sv_export_bridge, _export_startup_source,
)
from .sv_scan import _pyslang, _source_class_name, _python_proxy_id
from .sv_source_options import _source_parse_options


def _startup_registrations(package, *, owner=None):
    """Select only generated package-level factory/dispatcher initializers."""
    registrations = []
    for member in package.members:
        if type(member).__name__ != 'DataDeclarationSyntax':
            continue
        for declarator in member.declarators:
            expression = getattr(getattr(declarator, 'initializer', None), 'expr', None)
            if expression is not None and str(expression.kind) == 'SyntaxKind.NewClassExpression':
                registrations.append(f'    {owner or package.header.name.valueText}::{declarator.name.valueText} = {str(expression).strip()};')
    return registrations


def integrated_source_paths(sources, *, compilation_unit=False):
    """Deterministic output names; ordinal prefixes preserve original input order."""
    if compilation_unit or len(sources) == 1:
        return ('source.sv',)
    return tuple(f'units/{index:06d}_{re.sub(r"[^A-Za-z0-9_]", "_", Path(name).stem)}.sv'
                 for index, name in enumerate(sources))


@with_sv_names
def emit_integrated_sources(manifest: Manifest, sources: Mapping[str, str], *,
                            compilation_unit=False, startup_metadata=None, **options) -> dict[str, str]:
    """Preserve independent compilation units instead of forcing a shared unit."""
    if any(source.source_scope is not None for source in _all_manifest_classes(manifest)):
        from .unit_exports import emit_unit_integrated_sources
        return emit_unit_integrated_sources(manifest, sources, compilation_unit=compilation_unit,
                                            startup_metadata=startup_metadata, **options)
    paths = integrated_source_paths(sources, compilation_unit=compilation_unit)
    if compilation_unit or len(sources) <= 1:
        return {'source.sv': emit_integrated_source(manifest, sources, startup_metadata=startup_metadata, **options)}
    if any(plan.steps for plan in projection_plans(manifest)):
        raise SVXInheritanceError(
            'independent-unit integration of alternating cross-language lineage '
            'needs owner-local record/bridge placement; this layout remains unfinished')
    from pyslang import SourceManager
    from pyslang.ast import Compilation
    from .sv_frontend import elaborate_sources
    from .sv_library_search import load_libraries
    from .sv_scan import _check_source_diagnostics, _lookup_sv_symbol

    syntax = _pyslang()
    parse_options = _source_parse_options(**options, discover_proxies=True)
    from .source_selection import borrow_source_copy_syntax
    borrowed = borrow_source_copy_syntax(sources, parse_options, False)
    if borrowed is not None:
        snapshot, buffers = borrowed
        manager, trees = snapshot.source_manager, snapshot.root_trees
        validation_trees = (*[tree for _, tree in trees],
                            *[tree for _, tree in snapshot.trees if tree.isLibraryUnit])
    else:
        manager = SourceManager()
        trees = []
        buffers = {}
        for filename, source in sources.items():
            _join_source_units({filename: source})
            buffer = manager.assignText(filename, source)
            buffers[filename] = buffer.id
            tree = syntax.SyntaxTree.fromBuffers([buffer], manager, options=parse_options)
            _check_source_diagnostics(tree, filename)
            trees.append((Path(filename), tree))
        validation_trees = tuple(tree for _, tree in load_libraries(
            trees, tuple(map(Path, sources)), manager, parse_options, False))
    compilation = Compilation()
    for tree in validation_trees:
        compilation.addSyntaxTree(tree)
    compilation = elaborate_sources(compilation)
    for target in manifest.classes:
        if target.language != 'sv':
            continue
        actual = _lookup_sv_symbol(compilation, target.symbol)
        if actual is None or not getattr(actual, 'canonicalType', None) or not actual.canonicalType.isClass:
            raise SVXInheritanceError(f'source units lack required class declaration {target.symbol}')
    from .vif_local_values import owner_operations
    vif_bridges = owner_operations(manifest)
    if vif_bridges:
        return _emit_independent_vif_sources(manifest, sources, paths, trees, buffers,
                                             vif_bridges, startup_metadata)
    emitted = {}
    anchor = None
    for index, (_, tree) in enumerate(trees):
        roots = [tree.root] if hasattr(tree.root, 'header') else getattr(tree.root, 'members', ())
        if any(str(node.kind) == 'SyntaxKind.PackageDeclaration' for node in roots):
            anchor = index
    for index, (output, (filename, source), (_, tree)) in enumerate(zip(paths, sources.items(), trees)):
        if index == anchor:
            emitted[output] = emit_integrated_source(
                manifest, {filename: source}, validation_sources=validation_trees,
                startup_metadata=startup_metadata, **options)
            continue
        expanded = _inline_active_source_includes(tree, source, root_buffer=buffers[filename])
        emitted[output] = ('// Generated by svx inheritance-gen.\n'
                           + _join_source_units({filename: expanded}))
    if anchor is None:
        # Selected packages can come solely from original -y libraries. Preserve
        # those lookup inputs; the bridge must still precede its top-level users.
        emitted[paths[-1]] = ('// Generated by svx inheritance-gen.\n'
                              + emit_sv_export_bridge(manifest, metadata=startup_metadata) + '\n' + emitted[paths[-1]])
    return emitted


def _emit_independent_vif_sources(manifest, sources, paths, trees, buffers, bridges, metadata):
    from .vif_local_values import source_copy_insertions, restore_source_location, insert_source

    insertions, (index, location) = source_copy_insertions(manifest, bridges, trees)
    tree = trees[index][1]
    bridge = emit_sv_export_bridge(manifest, metadata=metadata, vif_bridges=bridges)
    insert_source(tree, insertions, location, '\n' + bridge + '\n' +
                  restore_source_location(tree.sourceManager, location))
    return {output: '// Generated by svx inheritance-gen.\n' + _join_source_units({
                filename: _inline_active_source_includes(tree, source, root_buffer=buffers[filename],
                                                        insertions=insertions)})
            for output, (filename, source), (_, tree) in zip(paths, sources.items(), trees, strict=True)}


def emit_integrated_source(manifest: Manifest, sources: Mapping[str, str], *, startup_metadata=None, **options) -> str:
    """Own record placement together with source-copy and bridge placement."""
    plans = projection_plans(manifest)
    if not any(plan.steps for plan in plans):
        return _emit_staged_source_unit(
            manifest, _join_source_units(sources), portions=(),
            construction_plan=_sv_root_construction_plan,
            projection_emitter=_emit_planned_sv_root_sv_projection,
            source_units=sources, complete_sv_bridge=True, startup_metadata=startup_metadata, **options)
    transport = replace(manifest, callables=())
    from .owner_records import owner_value_dependencies, with_local_call_records
    from .value_exports import with_value_types
    nominal = (with_value_types(codegen=True)(owner_value_dependencies)(transport)
               if manifest.value_types else ())
    from .inheritance import _method_native_handles
    for callable_ in manifest.callables:
        if any(handle.kind == 'sv_class' and ('::' not in handle.sv_type or handle.sv_type.startswith('$unit::'))
               for handle in _method_native_handles(callable_.method)):
            raise SVXInheritanceError(f'{callable_.method.canonical_id}: alternating package calls currently '
                                      'require class handles to be declared in a package')
    from .inheritance import _manifest_sv_collection_typedefs, _manifest_sv_record_types
    records = ['// Generated by svx inheritance-gen.',
               'package svx_call_records_pkg;', '  import svtypes_pkg::*;']
    from .owner_records import render_call_record
    from .vif_local_values import owner_operations
    vif_bridges = owner_operations(manifest)
    if not nominal:
        records.extend('  ' + declaration for declaration in
                       _manifest_sv_collection_typedefs(transport, skip_vif_methods=vif_bridges))
    from .ref_roots import emit_receiver_interfaces
    records.extend(emit_receiver_interfaces(manifest))
    if not nominal:
        records.extend(render_call_record(record, 1) for record in
                       _manifest_sv_record_types(transport, skip_vif_methods=vif_bridges))
    records.append('endpackage : svx_call_records_pkg')
    emit_sources = _emit_source_units
    if nominal:
        emit_sources = with_value_types(codegen=True)(with_local_call_records(emit_sources))
    return '\n'.join(records) + '\n' + emit_sources(
        manifest, sources, startup_metadata=startup_metadata, nominal_values=nominal, **options)


def _emit_sv_root_source_unit(manifest: Manifest, source: str, *, predefines=None, undefines=(), include_dirs=()) -> str:
    return _emit_staged_source_unit(manifest, source, portions=_sv_root_artifact_portions(manifest),
                                    construction_plan=_sv_root_construction_plan,
                                    projection_emitter=_emit_planned_sv_root_sv_projection,
                                    predefines=predefines, undefines=undefines, include_dirs=include_dirs)


def _emit_python_root_source_unit(manifest: Manifest, source: str, *, predefines=None, undefines=(), include_dirs=()) -> str:
    return _emit_staged_source_unit(manifest, source, portions=_python_root_artifact_portions(manifest),
                                    construction_plan=_python_root_construction_plan,
                                    projection_emitter=_emit_planned_python_root_sv_projection,
                                    predefines=predefines, undefines=undefines, include_dirs=include_dirs)


def _join_source_units(sources: Mapping[str, str]) -> str:
    """Preserve caller order and the shared preprocessor state of one compile unit."""
    if not sources:
        raise SVXInheritanceError('source integration requires at least one source input')
    fragments = []
    for filename, source in sources.items():
        if not isinstance(filename, str) or not filename or any(char in filename for char in '\r\n\0'):
            raise SVXInheritanceError('source input names must be nonempty single-line paths')
        if not isinstance(source, str):
            raise TypeError('source input contents must be text')
        fragments.append(f'`line 1 {json.dumps(filename, ensure_ascii=False)} 0\n{source}\n')
    return ''.join(fragments)


def _emit_sv_root_source_units(manifest: Manifest, sources: Mapping[str, str], *, predefines=None, undefines=(), include_dirs=()) -> str:
    return _emit_staged_source_unit(manifest, _join_source_units(sources),
                                   portions=_sv_root_artifact_portions(manifest),
                                   construction_plan=_sv_root_construction_plan,
                                   projection_emitter=_emit_planned_sv_root_sv_projection,
                                   source_units=sources, preserve_locations=True,
                                   predefines=predefines, undefines=undefines, include_dirs=include_dirs)


def _emit_python_root_source_units(manifest: Manifest, sources: Mapping[str, str], *, predefines=None, undefines=(), include_dirs=()) -> str:
    return _emit_staged_source_unit(manifest, _join_source_units(sources),
                                   portions=_python_root_artifact_portions(manifest),
                                   construction_plan=_python_root_construction_plan,
                                   projection_emitter=_emit_planned_python_root_sv_projection,
                                   source_units=sources, preserve_locations=True,
                                   predefines=predefines, undefines=undefines, include_dirs=include_dirs)


def _emit_source_units(manifest: Manifest, sources: Mapping[str, str], *, predefines=None, undefines=(),
                       include_dirs=(), startup_metadata=None, nominal_values=()) -> str:
    """Integrate both logical root languages in one ordered source unit."""
    sv_portions = _sv_root_artifact_portions(manifest)
    python_portions = _python_root_artifact_portions(manifest)
    sv_ids = {portion.canonical_id for portion in sv_portions}

    def construction_plan(source, *, manifest):
        planner = _sv_root_construction_plan if source.canonical_id in sv_ids else _python_root_construction_plan
        return planner(source, manifest=manifest)

    def projection_emitter(manifest, source, *, generated_name, base_type):
        emitter = (_emit_planned_sv_root_sv_projection if source.canonical_id in sv_ids
                   else _emit_planned_python_root_sv_projection)
        return emitter(manifest, source, generated_name=generated_name, base_type=base_type)

    return _emit_staged_source_unit(
        manifest, _join_source_units(sources), portions=(*sv_portions, *python_portions),
        construction_plan=construction_plan, projection_emitter=projection_emitter,
        source_units=sources, preserve_locations=True, startup_metadata=startup_metadata,
        predefines=predefines, undefines=undefines, include_dirs=include_dirs,
        nominal_values=nominal_values)


def _inline_active_source_includes(tree, source: str, *, root_buffer=None, insertions=None) -> str:
    """Copy parser-selected physical includes without changing their source files."""
    directives = tree.getIncludeDirectives()
    if not directives and not insertions:
        return source
    from pyslang import SourceRange

    manager = tree.sourceManager
    includes = {}
    for directive in directives:
        span = directive.syntax.sourceRange
        end = span.end
        # Locate the invocation end, not the filename macro's definition origin.
        while manager.isMacroLoc(end):
            end = manager.getExpansionRange(end).end
        span = SourceRange(span.start, end)
        if span.start.buffer != span.end.buffer or not manager.isFileLoc(span.start):
            raise SVXInheritanceError('source integration needs direct source anchors for include directives')
        includes.setdefault(span.start.buffer, []).append((span, directive.buffer.id))

    def expand(buffer, active):
        if buffer in active:
            raise SVXInheritanceError('recursive source include expansion')
        raw = manager.getSourceText(buffer).removesuffix('\0').encode('utf-8')
        boundary = len(raw)
        edits = [(offset, offset, text) for offset, text in (insertions or {}).get(buffer, ())]
        for span, child in includes.get(buffer, ()):
            start, end = span.start.offset, span.end.offset
            # Physical include paths must not depend on the generator's cwd.
            filename = str(manager.getFullPath(child))
            parent = str(manager.getFileName(span.end))
            if parent == manager.getRawFileName(buffer):
                physical_parent = manager.getFullPath(buffer)
                if physical_parent.is_absolute():
                    parent = str(physical_parent)
            line = manager.getLineNumber(span.end)
            text = ('\n`line 1 ' + json.dumps(filename, ensure_ascii=False) + ' 0\n' +
                    expand(child, (*active, buffer)) + '\n`line ' + str(line) + ' ' +
                    json.dumps(parent, ensure_ascii=False) + ' 0\n')
            edits.append((start, end, text))
        for start, end, text in sorted(edits, key=lambda item: (item[0], item[1]), reverse=True):
            if start < 0 or start > end or end > boundary:
                raise SVXInheritanceError('overlapping source include or insertion anchors')
            raw = raw[:start] + text.encode('utf-8') + raw[end:]
            boundary = start
        return raw.decode('utf-8')

    return expand(manager.getAllBuffers()[0] if root_buffer is None else root_buffer, ())


def _emit_staged_source_unit(manifest: Manifest, source: str, *, portions, construction_plan, projection_emitter,
                             source_units: Mapping[str, str] | None = None,
                             preserve_locations: bool = True, predefines=None, undefines=(), include_dirs=(),
                             complete_sv_bridge=False, validation_sources=None, startup_metadata=None,
                             nominal_values=(), preplaced_vif_bridges=None) -> str:
    """Insert minimal bridges into a parsed source copy, preserving public aliases.

    Participating SV declarations belong to one compilation unit, optionally
    supplied as ordered source-file texts with explicit macro inputs. Only
    parser-identified proxy names and declaration boundaries are edited;
    user comments, literals and the original file stay untouched.
    """
    from pyslang import DiagnosticEngine, DiagnosticSeverity, SourceManager, SourceRange

    syntax = _pyslang()
    options = _source_parse_options(predefines, undefines, include_dirs, discover_proxies=True)

    def check(parsed):
        engine = DiagnosticEngine(parsed.sourceManager)
        for diagnostic in parsed.diagnostics:
            if engine.getSeverity(diagnostic.code, diagnostic.location) in {
                DiagnosticSeverity.Error, DiagnosticSeverity.Fatal,
            }:
                filename = parsed.sourceManager.getFileName(diagnostic.location)
                line = parsed.sourceManager.getLineNumber(diagnostic.location)
                raise SVXInheritanceError(f'cannot integrate SV source unit {filename}:{line}: {diagnostic.code}')
        return parsed

    def parse(text):
        from .cli import sv_dir
        manager = SourceManager()
        manager.addUserDirectories(str(sv_dir().parent))
        return check(syntax.SyntaxTree.fromText(text, manager, options=options))

    if source_units is None:
        tree = parse(source)
        expanded = _inline_active_source_includes(tree, source)
    else:
        # Physical buffer paths control relative includes; `line only controls
        # logical diagnostics. Parse all buffers together to retain macro state.
        from .source_selection import borrow_source_copy_syntax
        borrowed = borrow_source_copy_syntax(source_units, options, len(source_units) > 1)
        if borrowed is None and len(source_units) == 1:
            borrowed = borrow_source_copy_syntax(source_units, options, True)
        if borrowed is not None:
            snapshot, buffers = borrowed
            manager = snapshot.source_manager
            tree = check(snapshot.root_trees[0][1])
        else:
            manager = SourceManager()
            from .cli import sv_dir
            manager.addUserDirectories(str(sv_dir().parent))
            assigned = {filename: manager.assignText(filename, text)
                        for filename, text in source_units.items()}
            tree = check(syntax.SyntaxTree.fromBuffers(list(assigned.values()), manager, options=options))
            buffers = {filename: buffer.id for filename, buffer in assigned.items()}
        expanded = _join_source_units({
            filename: _inline_active_source_includes(tree, text, root_buffer=buffers[filename])
            for filename, text in source_units.items()})
    if source_units is not None or expanded != source:
        source = expanded
        tree = parse(source)
        preserve_locations = True
    main_buffer = tree.sourceManager.getAllBuffers()[0]

    def restore_location(location):
        if not preserve_locations:
            return ''
        filename = str(tree.sourceManager.getFileName(location))
        line = tree.sourceManager.getLineNumber(location)
        return f'`line {line} {json.dumps(filename, ensure_ascii=False)} 0\n'

    def generated_location(name):
        return '`include "sv/svx_accessors.svh"\n' + (f'`line 1 {json.dumps("svx-generated/" + name + ".sv")} 0\n' if preserve_locations else '')

    def direct_span(span):
        if span.start.buffer != main_buffer or span.end.buffer != main_buffer:
            raise SVXInheritanceError('source integration needs direct source anchors; macro-generated declaration anchors remain unfinished')
        return span.start.offset, span.end.offset

    def expanded_span(location):
        manager = tree.sourceManager
        while manager.isMacroLoc(location):
            span = manager.getExpansionRange(location)
            location = span.start
        return location

    macro_tokens = None

    def base_span(base):
        nonlocal macro_tokens
        span = base.sourceRange
        if span.start.buffer == main_buffer and span.end.buffer == main_buffer:
            return direct_span(span)
        manager = tree.sourceManager
        start = expanded_span(span.start)
        end = span.end
        while manager.isMacroLoc(end):
            end = manager.getExpansionRange(end).end
        if start.buffer != main_buffer or end.buffer != main_buffer:
            return direct_span(span)
        tokens = set()
        base.visit(lambda item: tokens.add((item.location.buffer, item.location.offset))
                   if type(item).__name__ == 'Token' else None)
        if macro_tokens is None:
            macro_tokens = []
            tree.root.visit(lambda item: macro_tokens.append(item)
                            if type(item).__name__ == 'Token' and manager.isMacroLoc(item.location) else None)

        # Replacing an invocation must not discard other syntax emitted by it.
        for item in macro_tokens:
            location = expanded_span(item.location)
            if (location.buffer == main_buffer and start.offset <= location.offset < end.offset
                    and (item.location.buffer, item.location.offset) not in tokens):
                raise SVXInheritanceError('base macro must expand only to the declared proxy type')
        return start.offset, end.offset

    roots = [tree.root] if hasattr(tree.root, 'header') else list(tree.root.members)
    if complete_sv_bridge:
        from pyslang.ast import Compilation
        from pyslang.syntax import SyntaxKind
        from .sv_frontend import elaborate_sources
        from .sv_scan import _lookup_sv_symbol

        original_packages = [node for node in roots if node.kind == SyntaxKind.PackageDeclaration]
        if not original_packages:
            raise SVXInheritanceError('source integration requires a source package anchor')
        compilation = Compilation()
        for original_tree in validation_sources if validation_sources is not None else (tree,):
            compilation.addSyntaxTree(original_tree)
        compilation = elaborate_sources(compilation)
        for target in manifest.classes:
            if target.language != 'sv':
                continue
            actual = _lookup_sv_symbol(compilation, target.symbol)
            if actual is None or not getattr(actual, 'canonicalType', None) or not actual.canonicalType.isClass:
                raise SVXInheritanceError(f'source unit lacks required class declaration {target.symbol}')
        location = max(original_packages, key=lambda node: node.sourceRange.end.offset).sourceRange.end
        _, offset = direct_span(SourceRange(location, location))
        from .vif_local_values import owner_operations, source_edits
        vif_bridges = owner_operations(manifest) if preplaced_vif_bridges is None else preplaced_vif_bridges
        bridge = ('\n' + generated_location('bridges') + emit_sv_export_bridge(
                      manifest, metadata=startup_metadata, vif_bridges=vif_bridges)
                  + '\n' + restore_location(location))
        raw = source.encode('utf-8')
        edits = [(offset, bridge)]
        if vif_bridges and preplaced_vif_bridges is None:
            edits.extend(source_edits(manifest, vif_bridges, roots,
                         lambda anchor: direct_span(SourceRange(anchor, anchor))[0], restore_location))
        for position, text in sorted(edits, key=lambda item: item[0], reverse=True):
            raw = raw[:position] + text.encode('utf-8') + raw[position:]
        return '// Generated by svx inheritance-gen.\n' + raw.decode('utf-8')
    classes = {}
    proxy_markers = {}
    proxy_anchors = {}
    type_declarations = {}
    occupied = {}
    packages = {}
    for node in roots:
        if str(node.kind) != 'SyntaxKind.PackageDeclaration':
            continue
        package = str(node.header.name).strip()
        if package in packages:
            raise SVXInheritanceError(f'duplicate source package {package}')
        packages[package] = node
        direct_span(node.sourceRange)
        names = occupied.setdefault(package, set())
        def reserve(member):
            name = str(getattr(member, 'name', '')).strip()
            if name.isidentifier():
                names.add(name)
        node.visit(reserve)
        for member in node.members:
            proxy_id = _python_proxy_id(member) if type(member).__name__ == 'ClassDeclarationSyntax' else None
            if proxy_id is not None:
                proxy_symbol = package + '::' + str(member.name).strip()
                if proxy_symbol in proxy_markers:
                    raise SVXInheritanceError(f'duplicate source Proxy marker {proxy_symbol}')
                proxy_markers[proxy_symbol] = proxy_id
                start = expanded_span(member.sourceRange.start)
                end = member.sourceRange.end
                while tree.sourceManager.isMacroLoc(end):
                    end = tree.sourceManager.getExpansionRange(end).end
                anchor = SimpleNamespace(sourceRange=SourceRange(start, end))
                direct_span(anchor.sourceRange)
                proxy_anchors[proxy_symbol] = (package, anchor)
                continue
            forward_class = (type(member).__name__ == 'ForwardTypedefDeclarationSyntax'
                             and str(member.typeRestriction).strip() == 'class')
            if type(member).__name__ in {'ClassDeclarationSyntax', 'TypedefDeclarationSyntax'} or forward_class:
                type_symbol = package + '::' + str(member.name).strip()
                type_declarations.setdefault(type_symbol, (package, member))
            if type(member).__name__ == 'ClassDeclarationSyntax':
                symbol = package + '::' + str(member.name).strip()
                direct_span(member.sourceRange)
                if symbol in classes:
                    raise SVXInheritanceError(f'duplicate source class {symbol}')
                classes[symbol] = (package, member)

    portion_ids = {portion.canonical_id for portion in portions}
    independent = tuple(plan.lineage[-1] for plan in projection_plans(manifest)
                        if not plan.steps and plan.target_class_id not in portion_ids)
    if not portions and not independent:
        raise SVXInheritanceError('source integration requires a cross-language target of the selected root language')
    if not packages:
        raise SVXInheritanceError('source integration requires a source package anchor')
    for target in independent:
        if target.language == 'sv' and target.symbol not in classes:
            raise SVXInheritanceError(f'source unit lacks required declaration {target.symbol}')
    final_package = max(packages.values(), key=lambda node: node.sourceRange.end.offset)
    final_location = final_package.sourceRange.end
    callables = replace(manifest, classes=())
    callable_bindings = _manifest_handle_bindings(callables) if manifest.callables else ()
    callable_vifs = {binding.target_type_name for binding in callable_bindings if binding.kind == 'virtual_interface'}
    from .vif_local_values import owner_operations
    from .vif_names import vif_module_parts

    vif_bridges = owner_operations(manifest)
    interfaces = {node.header.name.valueText: node for node in roots
                  if str(node.kind) == 'SyntaxKind.InterfaceDeclaration'}
    for target in callable_vifs:
        node = interfaces.get(vif_module_parts(target)[1])
        if node is not None and node.sourceRange.end.offset > final_location.offset:
            final_location = node.sourceRange.end
    independent_anchors = {}
    for target in independent:
        if target.language != 'python':
            continue
        public = _projection_helper_package(target, 'proxy') + '::' + target.name
        uses = []
        for package, node in packages.items():
            for member in node.members:
                references = []
                def select_reference(candidate):
                    if (type(candidate).__name__ == 'ScopedNameSyntax'
                            and _source_class_name(candidate) == public):
                        references.append(candidate)
                member.visit(select_reference)
                if references:
                    uses.append((package, member))
        if uses:
            package, member = min(uses, key=lambda item: direct_span(item[1].sourceRange)[0])
            requested = '_svx_proxy_' + target.name
            helper = _sv_generated_names(occupied[package], (requested,))[requested]
            occupied[package].add(helper)
            independent_anchors[public] = (package, member, helper)
    declarations = _all_manifest_classes(manifest)
    contexts = _manifest_lineage_contexts(manifest)
    plans = {portion.canonical_id: construction_plan(portion, manifest=manifest) for portion in portions}
    anchors = {}
    names = {}
    for portion in portions:
        plan = plans[portion.canonical_id]
        if portion.language == 'sv':
            symbol = portion.symbol
            position = 'after'
        else:
            candidates = [item for item in declarations if item.language == 'sv'
                          and contexts.get(item.canonical_id)
                          and contexts[item.canonical_id][-1].canonical_id == portion.canonical_id]
            target = min(candidates, key=lambda item: classes[item.symbol][1].sourceRange.start.offset
                         if item.symbol in classes else float('inf'), default=None)
            if target is None:
                raise SVXInheritanceError(f'missing source anchor after Python portion {portion.canonical_id}')
            symbol, position = target.symbol, 'before'
        marker = None
        if portion.language == 'python':
            markers = [symbol for symbol, class_id in proxy_markers.items()
                       if class_id == portion.canonical_id]
            if markers:
                marker = min(markers, key=lambda symbol: direct_span(proxy_anchors[symbol][1].sourceRange)[0])
        if marker is not None:
            package, node = proxy_anchors[marker]
        elif symbol not in classes:
            raise SVXInheritanceError(f'source unit lacks required declaration {symbol}')
        else:
            package, node = classes[symbol]
        requested = '_svx_' + ('mirror_' if portion.language == 'sv' else 'proxy_') + portion.name
        used = occupied[package]
        while True:
            name = _sv_generated_names(used, (requested,))[requested]
            if not any(name + suffix in used for suffix in ('_factory', '_factory_instance')):
                break
            used.add(name)
        used.update((name, name + '_factory', name + '_factory_instance'))
        names[portion.canonical_id] = name
        anchors[portion.canonical_id] = (package, node, position)

    edits = []
    if vif_bridges:
        from .vif_local_values import source_edits

        edits.extend((offset, offset, text) for offset, text in source_edits(
            manifest, vif_bridges, roots,
            lambda location: direct_span(SourceRange(location, location))[0], restore_location))
    record_owner = None
    record_packers = {}
    record_names = ()
    record_groups = {}
    if nominal_values:
        from .owner_records import emit_owner_records, owner_value_dependencies

        record_uses = [(direct_span(node.sourceRange)[1 if position == 'after' else 0], package)
                       for package, node, position in anchors.values()]
        record_uses.extend((direct_span(node.sourceRange)[0], package)
                           for package, node, _ in independent_anchors.values())
        first_use, record_owner = min(record_uses)
        package_node = packages[record_owner]
        anchor = package_node.header.sourceRange.end
        native_values = {}
        for value in nominal_values:
            symbol = value.symbol
            while symbol not in type_declarations and '::' in symbol:
                symbol = symbol.rpartition('::')[0]
            if value.source_scope is not None or value.interface_owner or symbol not in type_declarations:
                raise SVXInheritanceError(f'{value.symbol}: no native declaration anchor for alternating class records')
            owner, declaration = type_declarations[symbol]
            direct_span(declaration.sourceRange)
            native_values[value.key] = owner, declaration
        split_records = False
        for value in nominal_values:
            owner, declaration = native_values[value.key]
            if owner == record_owner:
                if declaration.sourceRange.end.offset > first_use:
                    split_records = True
                if declaration.sourceRange.end.offset > anchor.offset:
                    anchor = declaration.sourceRange.end
            elif packages[owner].sourceRange.end.offset > package_node.sourceRange.start.offset:
                split_records = True

        def render_records(local, values):
            packers = {}
            records = emit_owner_records(local, None,
                native_references={value.symbol: value.native_reference for value in values},
                inline=True, local_enum_packers=packers, native_struct_aliases=True,
                skip_vif_methods=vif_bridges)
            text = '\n'.join(records)
            for original, packer in packers.items():
                text = text.replace(original + '::', packer + '::')
            parsed = parse('package _svx_records;\n' + text + '\nendpackage')
            members = tuple((member.name.valueText, str(member)) for member in parsed.root.members
                            if type(member).__name__ in {'ClassDeclarationSyntax', 'TypedefDeclarationSyntax'})
            return text, members, packers

        if not split_records:
            text, members, record_packers = render_records(replace(manifest, callables=()), nominal_values)
            record_names = tuple(dict.fromkeys(name for name, _ in members))
            edits.append((anchor.offset, anchor.offset,
                          '\n' + generated_location('lineage_records') + text + '\n' + restore_location(anchor)))
            for consumer in sorted({package for _, package in record_uses} - {record_owner}):
                start = packages[consumer].header.sourceRange.end
                imports = '\n'.join(f'  import {record_owner}::{name};' for name in record_names)
                edits.append((start.offset, start.offset,
                              '\n' + generated_location('lineage_imports') + imports + '\n' + restore_location(start)))
        else:
            # Render each consumer's actual transport surface. Import earlier
            # declarations rather than giving a shared record a second SV type.
            definitions = {}
            visible = set()
            jobs = []
            for portion in portions:
                package, node, position = anchors[portion.canonical_id]
                location = node.sourceRange.end if position == 'after' else node.sourceRange.start
                jobs.append((location.offset, package, location,
                             replace(portion, base_lineage=plans[portion.canonical_id].ancestors)))
            for target in independent:
                public = (_projection_helper_package(target, 'proxy') + '::' + target.name
                          if target.language == 'python' else None)
                if public in independent_anchors:
                    package, node, _ = independent_anchors[public]
                    location = node.sourceRange.start
                else:
                    package = final_package.header.name.valueText
                    location = final_package.endmodule.location
                jobs.append((location.offset, package, location, target))
            for _, package, location, target in sorted(jobs, key=lambda item: (item[0], item[3].canonical_id)):
                local = replace(manifest, classes=(target,), callables=())
                values = owner_value_dependencies(local)
                for value in values:
                    owner, declaration = native_values[value.key]
                    ready = (declaration.sourceRange.end.offset if owner == package
                             else packages[owner].sourceRange.end.offset)
                    if ready > location.offset:
                        raise SVXInheritanceError(f'{value.symbol}: native type is not visible before the alternating bridge for {target.symbol}')
                _, members, packers = render_records(local, values)
                lines = []
                providers = {}
                for name, declaration in members:
                    provider = definitions.setdefault(name, package)
                    providers[name] = provider
                    if (package, name) in visible:
                        continue
                    visible.add((package, name))
                    lines.append(declaration if provider == package else f'import {provider}::{name};')
                if lines:
                    edits.append((location.offset, location.offset, '\n' + generated_location('lineage_records') +
                                  '\n'.join(lines) + '\n' + restore_location(location)))
                record_groups[target.canonical_id] = (providers, packers)

    def local_packers(text, target_id=None):
        providers, packers = record_groups.get(target_id, ({}, record_packers))
        for original, packer in packers.items():
            text = text.replace(original + '::', f'{providers.get(packer, record_owner)}::{packer}::')
        return text

    aliases = {}
    alias_offsets = {}
    endpoint_references = {}
    source_endpoint_references = {}
    endpoint_names = {}
    from .native_handles import uses_generic_handle
    bindings = tuple(binding for binding in _manifest_handle_bindings(manifest) if not uses_generic_handle(binding))
    consumers = {}
    for portion in portions:
        context = replace(portion, base_lineage=plans[portion.canonical_id].ancestors)
        local = _manifest_handle_bindings(replace(manifest, classes=(context,), callables=()))
        package, node, position = anchors[portion.canonical_id]
        offset = direct_span(node.sourceRange)[0 if position == 'before' else 1]
        for binding in local:
            consumers.setdefault(_handle_adapter_name(binding), []).append((package, offset))
    for target in independent:
        local = _manifest_handle_bindings(replace(manifest, classes=(target,), callables=()))
        public = (_projection_helper_package(target, 'proxy') + '::' + target.name
                  if target.language == 'python' else None)
        anchor = independent_anchors.get(public)
        consumer = ((anchor[0], direct_span(anchor[1].sourceRange)[0]) if anchor else
                    (str(final_package.header.name).strip(), final_location.offset))
        for binding in local:
            consumers.setdefault(_handle_adapter_name(binding), []).append(consumer)
    class_vif_bindings = tuple(binding for binding in bindings if binding.kind == 'virtual_interface'
                               and _handle_adapter_name(binding) in consumers)
    from .inheritance import _method_native_handles

    early_targets = {binding.target_type_name for binding in class_vif_bindings
                     if binding.target_type_name in callable_vifs or any(
                         operation.method.canonical_id in vif_bridges or
                         any(_method_native_handles(operation.method)) for operation in binding.operations)}
    vif_dependencies = {}
    for binding in class_vif_bindings:
        if binding.collection_binding is None:
            vif_dependencies[binding.target_type_name] = {dep.target_type_name for operation in binding.operations
                for dep in _method_native_handles(operation.method) if dep.kind == 'virtual_interface'}
    pending = list(early_targets)
    while pending:
        new = vif_dependencies.get(pending.pop(), set()) - early_targets
        early_targets.update(new)
        pending.extend(new)
    class_vifs = tuple(binding for binding in class_vif_bindings if binding.target_type_name in early_targets)
    early_names = {_handle_adapter_name(binding) for binding in class_vifs}
    early_package = 'svx_lineage_vif_handles_pkg'
    if class_vifs:
        from .package_exports import emit_handle_scope
        from .value_exports import with_value_types

        dependencies = tuple(dep for binding in class_vifs for operation in binding.operations
                             for dep in _method_native_handles(operation.method))
        needed = early_names | {_handle_adapter_name(dep) for dep in dependencies}
        needed.update(_handle_adapter_name(replace(dep, collection_binding=None)) for dep in dependencies
                      if dep.collection_binding is not None)
        early_bindings = tuple(binding for binding in bindings if _handle_adapter_name(binding) in needed)
        consumer_packages = {owner for name in early_names for owner, _ in consumers[name]}
        anchor = min((packages[name].sourceRange.start for name in consumer_packages), key=lambda loc: loc.offset)
        for binding in early_bindings:
            if binding.kind == 'virtual_interface':
                native = interfaces.get(vif_module_parts(binding.target_type_name)[1])
                if native is None or native.sourceRange.end.offset > anchor.offset:
                    raise SVXInheritanceError(f'{binding.target_type_name}: native interface must precede '
                                              'the first alternating VIF consumer package')
            elif (declaring := packages.get(binding.sv_type.partition('::')[0])) is not None:
                if declaring.sourceRange.end.offset > anchor.offset:
                    raise SVXInheritanceError(f'{binding.target_type_name}: native handle package must precede '
                                              'the first alternating VIF consumer package')
        pos, _ = direct_span(SourceRange(anchor, anchor))
        adapter_source = with_value_types(codegen=True)(emit_handle_scope)(
            manifest, early_package, vif_bridges, early_bindings)
        edits.append((pos, pos, '\n' + generated_location('lineage_vif_handles') +
                      '\n'.join(adapter_source) + '\n' + restore_location(anchor)))
        for binding in class_vifs:
            public = _handle_adapter_name(binding)
            for suffix in ('', *(() if binding.collection_binding is not None else ('Endpoint',))):
                qualified = 'svx_external_handles_pkg::' + public + suffix
                replacement = early_package + '::' + public + suffix
                source_endpoint_references[qualified] = (replacement, None, pos)
                endpoint_references[qualified] = replacement
                aliases.setdefault('svx_external_handles_pkg', []).append(f'  typedef {replacement} {public}{suffix};')
            endpoint_references[public] = early_package + '::' + public
        alias_offsets['svx_external_handles_pkg'] = final_location
    public_endpoint_names = set()
    for binding in bindings:
        if _handle_adapter_name(binding) in early_names:
            continue
        uses = consumers.get(_handle_adapter_name(binding), [])
        if not uses:
            continue
        public = _handle_adapter_name(binding)
        if public in public_endpoint_names:
            raise SVXInheritanceError(f'conflicting public external adapter name {public}')
        public_endpoint_names.add(public)
        if binding.kind == 'sv_class' and binding.sv_type in type_declarations:
            owner, declaration = type_declarations[binding.sv_type]
            direct_span(declaration.sourceRange)
            location = declaration.sourceRange.end
        else:
            owner = min(uses, key=lambda item: item[1])[0]
            location = packages[owner].header.sourceRange.end
        for consumer, offset in uses:
            ready = location.offset if consumer == owner else packages[owner].sourceRange.end.offset
            if ready > offset:
                raise SVXInheritanceError(
                    f'external endpoint {binding.target_type_name} depends on a source type declared after its consumer')
        used = occupied[owner]
        requested = public if public.startswith('_svx__') else '_svx__' + public
        while True:
            private = _sv_generated_names(used, (requested,))[requested]
            if private + 'Endpoint' not in used:
                break
            used.add(private)
        used.update((private, private + 'Endpoint'))
        endpoint_names[binding.target_type_name] = private
        body = _emit_sv_external_handle_adapters(
            manifest, package_name=None, bindings=(binding,), adapter_names=endpoint_names)
        edits.append((location.offset, location.offset,
                      '\n' + generated_location(private) + '\n'.join(body) + '\n' + restore_location(location)))
        endpoint_references[public] = owner + '::' + private
        for suffix in ('', 'Endpoint'):
            source_endpoint_references['svx_external_handles_pkg::' + public + suffix] = (
                owner + '::' + private + suffix, owner, location.offset)
        aliases.setdefault('svx_external_handles_pkg', []).extend([
            f'  typedef {owner}::{private} {public};',
            f'  typedef {owner}::{private}Endpoint {public}Endpoint;'])
        end = packages[owner].sourceRange.end
        previous = alias_offsets.get('svx_external_handles_pkg')
        if previous is None or end.offset > previous.offset:
            alias_offsets['svx_external_handles_pkg'] = end

    def qualify_endpoint_calls(lines):
        if not endpoint_references:
            return lines
        prefix = '`include "sv/svx_accessors.svh"\npackage _svx_endpoint_calls;\n'
        text = prefix + '\n'.join(lines) + '\nendpackage'
        parsed = parse(text)
        substitutions = {}
        def select(node):
            if type(node).__name__ == 'ScopedNameSyntax':
                replacement = endpoint_references.get(_source_class_name(node.left))
                if replacement is not None:
                    span = node.left.sourceRange
                    substitutions[(span.start.offset, span.end.offset)] = replacement
        parsed.root.visit(select)
        raw = text.encode('utf-8')
        for (start, end), replacement in sorted(substitutions.items(), reverse=True):
            raw = raw[:start] + replacement.encode('utf-8') + raw[end:]
        return raw.decode('utf-8').removeprefix(prefix).removesuffix('\nendpackage').splitlines()

    static_owners = set()
    startup_registrations = []
    for portion in sorted(portions, key=lambda item: (len(plans[item.canonical_id].ancestors), item.canonical_id)):
        plan = plans[portion.canonical_id]
        package, node, position = anchors[portion.canonical_id]
        helper = names[portion.canonical_id]
        if portion.language == 'sv':
            base = portion.symbol
        elif portion.canonical_id == plan.root.canonical_id and plan.root.language == 'python':
            base = None
        else:
            parent = next(item for item in reversed(plan.ancestors) if item.language == 'sv')
            parent_package = anchors[parent.canonical_id][0]
            base = ('' if parent_package == package else parent_package + '::') + names[parent.canonical_id]
            parent_anchor = anchors[parent.canonical_id][1]
            ready = (direct_span(parent_anchor.sourceRange)[1] if parent_package == package
                     else packages[parent_package].sourceRange.end.offset)
            if ready > direct_span(node.sourceRange)[0]:
                raise SVXInheritanceError(
                    f'Proxy {portion.canonical_id} precedes its SV base definition {parent.symbol}')
        body = projection_emitter(manifest, portion, generated_name=helper, base_type=base)
        if portion.language == 'sv':
            body.extend(_emit_sv_projection_factory(portion, helper, announce_receiver=True))
            for owner in (*_unbridged_sv_ancestors(plan.ancestors), portion):
                if owner.canonical_id in static_owners or not any(method.is_static for method in owner.methods):
                    continue
                private = _sv_generated_names(occupied[package], (
                    helper + '_static_gateway', helper + '_static_dispatch', helper + '_static_instance'))
                occupied[package].update(private.values())
                body.extend(_emit_sv_static_gateway(owner, gateway_name=private[helper + '_static_gateway'],
                                                   dispatcher_name=private[helper + '_static_dispatch'],
                                                   instance_name=private[helper + '_static_instance']))
                static_owners.add(owner.canonical_id)
        elif any(method.is_static for method in portion.methods):
            private = _sv_generated_names(occupied[package], (
                helper + '_static_gateway', helper + '_static_dispatch', helper + '_static_instance'))
            occupied[package].update(private.values())
            body.extend(_emit_sv_static_gateway(
                portion, source_type=helper, inherit_source=False,
                gateway_name=private[helper + '_static_gateway'],
                dispatcher_name=private[helper + '_static_dispatch'],
                instance_name=private[helper + '_static_instance']))
        body = qualify_endpoint_calls(body)
        generated = parse('`include "sv/svx_accessors.svh"\npackage _svx_startup_probe;\n' + '\n'.join(body) + '\nendpackage')
        generated_package = generated.root if hasattr(generated.root, 'header') else generated.root.members[0]
        startup_registrations.extend(_startup_registrations(generated_package, owner=package))
        start, end = direct_span(node.sourceRange)
        offset = end if position == 'after' else start
        imports = '  import svx_pkg::*;\n  import svtypes_pkg::*;\n  import svx_call_records_pkg::*;\n'
        location = node.sourceRange.end if position == 'after' else node.sourceRange.start
        edits.append((offset, offset, '\n' + generated_location(helper) + imports
                      + local_packers('\n'.join(body), portion.canonical_id) + '\n' + restore_location(location)))
        public_package = _projection_helper_package(portion, 'mirror' if portion.language == 'sv' else 'proxy')
        aliases.setdefault(public_package, []).append(f'  typedef {package}::{helper} {portion.name};')
        package_end = packages[package].sourceRange.end
        previous = alias_offsets.get(public_package)
        if previous is None or package_end.offset > previous.offset:
            alias_offsets[public_package] = package_end

    emitted_marker_aliases = set()
    for declaration in declarations:
        context = contexts.get(declaration.canonical_id, ())
        if declaration.language != 'sv' or not context or context[-1].language != 'python':
            continue
        parent = context[-1]
        if declaration.symbol not in classes:
            raise SVXInheritanceError(f'source unit lacks required declaration {declaration.symbol}')
        package, node = classes[declaration.symbol]
        expected = _projection_helper_package(parent, 'proxy') + '::' + parent.name
        clause = node.extendsClause
        actual_base = _source_class_name(clause.baseName) if clause is not None else None
        marker_symbol = (actual_base if actual_base is not None and '::' in actual_base
                         else package + '::' + str(actual_base))
        marker_id = proxy_markers.get(marker_symbol)
        if actual_base != expected and marker_id != parent.canonical_id:
            raise SVXInheritanceError(f'{declaration.symbol} must derive from its declared Python proxy {expected}')
        parent_package = anchors[parent.canonical_id][0]
        parent_anchor = anchors[parent.canonical_id][1]
        ready = (direct_span(parent_anchor.sourceRange)[0] if parent_package == package
                 else packages[parent_package].sourceRange.end.offset)
        if ready > direct_span(node.sourceRange)[0]:
            raise SVXInheritanceError(f'{declaration.symbol} precedes its Python Proxy definition')
        replacement = ('' if parent_package == package else parent_package + '::') + names[parent.canonical_id]
        edits.append((*base_span(clause.baseName), replacement))
        if marker_id is not None and marker_symbol not in emitted_marker_aliases:
            marker_package, marker_name = marker_symbol.split('::')
            marker_node = proxy_anchors[marker_symbol][1]
            offset = direct_span(marker_node.sourceRange)[0]
            alias_type = ('' if marker_package == parent_package else parent_package + '::') + names[parent.canonical_id]
            alias_ready = (direct_span(parent_anchor.sourceRange)[0] if marker_package == parent_package
                           else packages[parent_package].sourceRange.end.offset)
            if alias_ready > offset:
                raise SVXInheritanceError(f'Proxy marker {marker_symbol} precedes its generated helper')
            edits.append((offset, offset, f'\n  typedef {alias_type} {marker_name};\n'))
            emitted_marker_aliases.add(marker_symbol)

    # Public alias packages follow their source packages. References inside the
    # owning package must use the already inserted local helper instead.
    proxy_references = {}
    proxy_definition_offsets = {}
    for public, (package, anchor, helper) in independent_anchors.items():
        proxy_references.setdefault(package, {})[public] = helper
        proxy_definition_offsets[(package, public)] = direct_span(anchor.sourceRange)[0]
    for portion in portions:
        if portion.language == 'python':
            package, anchor, _position = anchors[portion.canonical_id]
            public = _projection_helper_package(portion, 'proxy') + '::' + portion.name
            proxy_references.setdefault(package, {})[public] = names[portion.canonical_id]
            proxy_definition_offsets[(package, public)] = direct_span(anchor.sourceRange)[0]
    replaced = {(start, end) for start, end, _replacement in edits if start != end}
    for package, replacements in proxy_references.items():
        forward = set()
        def rewrite_reference(node):
            if type(node).__name__ != 'ScopedNameSyntax':
                return
            replacement = replacements.get(_source_class_name(node))
            if replacement is None:
                return
            span = base_span(node)
            if span[0] < proxy_definition_offsets[(package, _source_class_name(node))]:
                forward.add(replacement)
            if span not in replaced:
                edits.append((*span, replacement))
                replaced.add(span)
        packages[package].visit(rewrite_reference)
        if forward:
            location = packages[package].header.sourceRange.end
            text = '\n' + generated_location(package + '_forward')
            text += '\n'.join('  typedef class ' + name + ';' for name in sorted(forward))
            text += '\n' + restore_location(location)
            edits.append((location.offset, location.offset, text))

    qualified_proxies = {public: (package, helper)
                         for package, replacements in proxy_references.items()
                         for public, helper in replacements.items()}
    def rewrite_foreign_package_proxy(node):
        if type(node).__name__ != 'ScopedNameSyntax':
            return
        public = _source_class_name(node)
        target = qualified_proxies.get(public)
        if target is None:
            return
        owner, helper = target
        span = base_span(node)
        if span in replaced:
            return
        alias_ready = (final_location if public in independent_anchors else
                       alias_offsets.get(public.split('::')[0]))
        if alias_ready is not None and span[0] >= alias_ready.offset:
            return
        if span[0] < packages[owner].sourceRange.end.offset:
            raise SVXInheritanceError(
                f'source proxy reference {_source_class_name(node)} precedes its owning package {owner}')
        edits.append((*span, owner + '::' + helper))
        replaced.add(span)
    tree.root.visit(rewrite_foreign_package_proxy)

    def rewrite_public_endpoint_reference(node):
        if type(node).__name__ != 'ScopedNameSyntax':
            return
        endpoint = source_endpoint_references.get(_source_class_name(node))
        if endpoint is None:
            return
        replacement, owner, local_ready = endpoint
        span = base_span(node)
        package_node = packages.get(owner)
        same_package = package_node and package_node.sourceRange.start.offset <= span[0] < package_node.sourceRange.end.offset
        ready = local_ready if same_package or package_node is None else package_node.sourceRange.end.offset
        if span[0] < ready:
            raise SVXInheritanceError('source external adapter reference precedes its concrete owner definition')
        if span not in replaced:
            edits.append((*span, replacement))
            replaced.add(span)
    tree.root.visit(rewrite_public_endpoint_reference)

    if independent:
        # Reuse the public renderer, but own common records/endpoints only once.
        standalone = emit_sv_mirrors(replace(manifest, classes=independent, callables=(),
            value_types=tuple(value for value in manifest.value_types if not value.interface_owner) if record_owner else ()),
            vif_bridges=vif_bridges)
        standalone_tree = parse(standalone)
        standalone_bytes = standalone.encode('utf-8')
        nodes = ([standalone_tree.root] if hasattr(standalone_tree.root, 'header')
                 else standalone_tree.root.members)
        independent_providers = {name: owner for target in independent
                                 for name, owner in record_groups.get(target.canonical_id, ({}, {}))[0].items()}
        independent_ids = {_projection_helper_package(target, 'proxy' if target.language == 'python' else 'mirror')
                           + '::' + target.name: target.canonical_id for target in independent}
        for node in nodes:
            if str(node.kind) != 'SyntaxKind.PackageDeclaration':
                continue
            package = str(node.header.name).strip()
            if package in {'svx_call_records_pkg', 'svx_external_handles_pkg'}:
                continue
            startup_registrations.extend(_startup_registrations(node))
            members = [f'import {record_owner}::{name};' for name in record_names]
            members.extend(f'import {owner}::{name};' for name, owner in independent_providers.items())
            for member in node.members:
                start, end = member.sourceRange.start.offset, member.sourceRange.end.offset
                text = standalone_bytes[start:end].decode('utf-8')
                public = package + '::' + str(getattr(member, 'name', '')).strip()
                target_id = independent_ids.get(public)
                anchor = independent_anchors.get(public)
                if anchor and type(member).__name__ == 'ClassDeclarationSyntax':
                    owner, source_member, helper = anchor
                    substitutions = [(member.name.range, helper)]
                    if member.endBlockName is not None:
                        substitutions.append((member.endBlockName.name.range, helper))
                    raw_member = standalone_bytes[start:end]
                    for span, replacement in sorted(substitutions, key=lambda item: item[0].start.offset, reverse=True):
                        a, b = span.start.offset - start, span.end.offset - start
                        raw_member = raw_member[:a] + replacement.encode('utf-8') + raw_member[b:]
                    body_lines = qualify_endpoint_calls(raw_member.decode('utf-8').splitlines())
                    location = source_member.sourceRange.start
                    imports = '  import svx_pkg::*;\n  import svtypes_pkg::*;\n  import svx_call_records_pkg::*;\n'
                    edits.append((direct_span(source_member.sourceRange)[0],
                                  direct_span(source_member.sourceRange)[0],
                                  '\n' + generated_location(helper) + imports + local_packers('\n'.join(body_lines), target_id)
                                  + '\n' + restore_location(location)))
                    text = f'  typedef {owner}::{helper} {str(member.name).strip()};'
                members.append(local_packers(text, target_id))
            body = '\n'.join(members)
            combined = aliases.setdefault(package, [])
            existing = parse('`include "sv/svx_accessors.svh"\npackage _svx_members;\n' + '\n'.join(combined) + '\nendpackage')
            existing_package = (existing.root if hasattr(existing.root, 'header')
                                else existing.root.members[0])
            existing_names = {str(member.name).strip() for member in existing_package.members
                              if hasattr(member, 'name')}
            for member in node.members:
                name = str(getattr(member, 'name', '')).strip()
                if name and name in existing_names:
                    raise SVXInheritanceError(f'conflicting generated public member {package}::{name}')
            combined.append(body)
            alias_offsets[package] = final_location

    for package, body in sorted(aliases.items()):
        location = alias_offsets[package]
        declarations = ['\n' + generated_location(package),
                        '// Public bridge declarations and type aliases.',
                        f'package {package};', *body, f'endpackage : {package}']
        edits.append((location.offset, location.offset, '\n'.join(declarations) + '\n' + restore_location(location)))
    if manifest.callables:
        from .package_exports import emit_handle_scope, emit_sv_package_callables
        from .value_exports import with_value_types

        handles = ('svx_package_callable_handles_pkg'
                   if callable_vifs or any(binding.collection_binding is not None for binding in callable_bindings)
                   else None)
        shared = tuple(binding for binding in callable_bindings if _handle_adapter_name(binding) in early_names)
        support = (with_value_types(codegen=True)(emit_handle_scope)(
                       callables, handles, vif_bridges, tuple(binding for binding in callable_bindings if binding not in shared),
                       imports=(early_package,) if shared else ())
                   if handles else [])
        calls = with_value_types(codegen=True)(emit_sv_package_callables)(
            manifest, has_records=False, has_handles=False, owner_records=True,
            callable_handles=handles, vif_bridges=vif_bridges,
            shared_handles={_handle_adapter_name(binding): early_package for binding in shared},
            startup_registrations=startup_registrations)
        edits.append((final_location.offset, final_location.offset,
                      '\n' + generated_location('package_calls') + '\n'.join([*support, *calls]) + '\n'
                      + restore_location(final_location)))
    startup = _export_startup_source(startup_registrations, startup_metadata)
    if startup:
        edits.append((final_location.offset, final_location.offset,
                      '\n' + generated_location('startup') + startup + restore_location(final_location)))
    raw = source.encode('utf-8')
    boundary = len(raw) + 1
    ordered = sorted(enumerate(edits), key=lambda item: (item[1][0], item[1][1], item[0]), reverse=True)
    for _index, (start, end, replacement) in ordered:
        if end > boundary:
            raise SVXInheritanceError('overlapping source integration anchors')
        raw = raw[:start] + replacement.encode('utf-8') + raw[end:]
        boundary = start
    return raw.decode('utf-8')
