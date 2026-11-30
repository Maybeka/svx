"""Bind captured actuals and callback roots in their shared SV activation."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict, namedtuple
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .ref_generation import _closed_function_signature, _portable_binding_declaration

if TYPE_CHECKING:
    from .ref_static_pool import StaticBinding


class _DispatchRow(namedtuple('_DispatchRow', 'target helper actuals dependencies')):
    __slots__ = ()

    def emit(self):
        return f'        {json.dumps(self.target)}: {self.helper}(' + ', '.join(self.actuals) + ');'


def _parameterized_ref_declaration(declaration, types):
    direction = 'const ref ' if declaration.startswith('const ref ') else 'ref '
    native, name = declaration[len(direction):].rsplit(' ', 1)
    return direction + types(native) + ' ' + name


def _field_provider_leaf(target, selected_actuals):
    from .ref_fields import interface_type, binder_name

    return [f'      {interface_type(target)} provider;',
            '      if (invocation.has_fields) begin',
            '        foreach (invocation.ref_ids[i]) if (invocation.ref_ids[i] == -1) begin',
            '          if (!svx_inheritance_registry::objects.exists(invocation.field_owners[i]) ||',
            '              !$cast(provider, svx_inheritance_registry::objects[invocation.field_owners[i]])) begin',
            '            invocation.ok = 0; invocation.error = {invocation.method_id, ": field owner has no compatible Ref entry"}; return;',
            '          end',
            f'          provider.{binder_name(target)}(invocation, 0, invocation.field_owners[i], {selected_actuals}); return;',
            '        end', '      end']


def _receiver_leaf(target, selected_actuals, *, include_fields=True):
    from .ref_roots import receiver_type, receiver_method_name

    return [f'      {receiver_type(target)} receiver;',
            *(_field_provider_leaf(target, selected_actuals) if include_fields else ()),
            '      if (!$cast(receiver, invocation.target)) begin',
            '        invocation.ok = 0; invocation.error = {invocation.method_id, ": incompatible captured/root receiver"}; return;',
            '      end',
            f'      receiver.{receiver_method_name(target)}(invocation.request, invocation.ok, invocation.response, invocation.error, {selected_actuals});']


def _target_signature(target):
    from .ref_fields import _profile
    from .generated_names import type_declaration_cache

    refs = tuple(p for p in target.parameters if p.direction in {'ref', 'const ref'})
    profile = _profile(target)
    cache = type_declaration_cache()
    if profile is not None and profile[0] in cache['field_binding_named_profiles']:
        # The field profile already certifies every non-name parameter fact and
        # native type; do not rebuild that full signature for each caller.
        return target.timing, profile[0]
    return target.timing, refs


def _uniform_target_group(candidates):
    """Only identical native Ref prototypes may share actual selection."""
    if len(candidates) < 2:
        return ()
    signature = _target_signature(candidates[0])
    for candidate in candidates[1:]:
        if _target_signature(candidate) != signature:
            return ()
    if len({candidate.canonical_id for candidate in candidates}) != len(candidates):
        return ()
    return tuple(candidates)


def _target_groups(candidates):
    """Share selection per exact prototype, even in mixed target inventories."""
    uniform = _uniform_target_group(candidates)
    if uniform:
        return (uniform,)
    if len({target.canonical_id for target in candidates}) != len(candidates):
        return tuple((target,) for target in candidates)
    groups = {}
    for target in candidates:
        key = _target_signature(target)
        try:
            hash(key)
        except TypeError:
            # Custom binding arguments need not be hashable. Keep their route
            # separate rather than approximating their native identity.
            key = id(target)
        groups.setdefault(key, []).append(target)
    return tuple(tuple(group) for group in groups.values())


def _candidate_groups(targets, *, function_only):
    from .ref_generation import route_cache
    from .generated_names import type_declaration_cache

    plans = route_cache('lease_target_groups')
    cache = type_declaration_cache()
    profiles = cache.get('field_binding_profiles') if cache is not None else None
    key = id(targets), function_only, id(profiles)
    if plans is not None and key in plans:
        return plans[key][2]
    candidates = [target for target in targets
                  if target.ref_receiver_id is not None
                  and (not function_only or target.timing == 'function')
                  and any(parameter.direction in {'ref', 'const ref'} for parameter in target.parameters)]
    groups = _target_groups(candidates)
    if plans is not None:
        plans[key] = targets, profiles, groups
    return groups


@dataclass(frozen=True, eq=False, repr=False)
class _RootDispatch:
    name: str
    qualifier: str
    kind: str
    ending: str
    formals: tuple
    rows: tuple

    def emit(self, *, name=None, formals=None, rows=None, fallback=None):
        declarations = ', '.join(declaration for _, declaration in
                                 (self.formals if formals is None else formals))
        return [f'    {self.qualifier}{self.kind} {name or self.name}({declarations});',
                '      case (invocation.method_id)',
                *(row.emit() for row in (self.rows if rows is None else rows)),
                '        default: begin',
                ('          ' + fallback if fallback is not None else
                 '          invocation.ok = 0; invocation.error = {invocation.method_id, ": no compatible captured/root Ref entry"};'),
                '        end', '      endcase', f'    {self.ending}', '']


@dataclass(frozen=True)
class LeaseCall:
    lines: list[str | StaticBinding]
    name: str
    context: str | None
    dispatcher: _RootDispatch | None = None
    root_indices: tuple | None = None

    def invoke(self, held, roots, invocation, *, context=None):
        actuals = ([held, *roots] if self.root_indices is None else
                   [held if index == -1 else roots[index] for index in self.root_indices])
        actuals.append(invocation)
        if self.context is not None:
            actuals.append(self.context if context is None else context)
        return self.name + '(' + ', '.join(actuals) + ')'


class FieldLeaseDefinitions:
    """One static definition scope for a generated class's typed field calls."""

    def __init__(self, owner, *, accessor_timings=('function', 'task')):
        self.owner = owner
        self.accessor_timings = frozenset(accessor_timings)
        self.routes = {}
        self.accessors = {}
        self.lines = []
        self.dispatchers = []
        self.target_scopes = {}
        self.target_types = {}
        self.static_bindings = None

    def portable_targets(self, targets):
        from .ref_roots import receiver_types

        key = id(targets)
        previous = self.target_scopes.get(key)
        if previous is None:
            portable = True
            for target in targets:
                parameters = target.parameters
                signature = self.target_types.get(id(parameters))
                if signature is None:
                    signature = parameters, all(_portable_binding_declaration(value)
                                                for value in receiver_types(target))
                    self.target_types[id(parameters)] = signature
                if not signature[1]:
                    portable = False
                    break
            previous = self.target_scopes[key] = targets, portable
        return previous[1]

    def bind_accessor(self, name, lines, *, scope, label=None):
        from .generated_names import name_for

        prefix = f'    static function chandle {name}('
        if not lines or lines[0] != prefix:
            raise ValueError('shared field access requires a static chandle function')
        key = scope, tuple(lines[1:])
        previous = self.accessors.get(key)
        if previous is None:
            previous = name_for(('field_ref_accessor', self.owner, key),
                                lambda: 'field_access_' + (label or name.removeprefix('_svx__ref_').removeprefix('field_')))
            self.accessors[key] = previous
            self.lines.extend([f'    static function chandle {previous}(', *lines[1:]])
        return self.owner + '::' + previous

    def bind(self, source, held, declaration, name, *, source_context=None, capture_dispatch=True):
        from .ref_generation import ref_route_scope

        if (not source.ref_native_candidates and not source.ref_native_methods
                and not any(parameter.direction in {'ref', 'const ref'} for parameter in source.parameters)):
            return emit_root_lease_call(source, held, declaration, name, source_context=source_context)
        if source.timing == 'task':
            from .generated_names import name_for
            name = name_for(('field_ref_task_entry', source.canonical_id, name, declaration),
                            lambda: 'field_ref_call_' + source.name)
        if self.static_bindings is None:
            from .ref_static_pool import StaticBindingPool
            self.static_bindings = StaticBindingPool(self.owner)
        with ref_route_scope(shared_leases=self.routes, static_bindings=self.static_bindings):
            entry = emit_root_lease_call(source, held, declaration, name, source_context=source_context,
                                         shared_prefix='field_task_' if source.timing == 'task' else 'field_',
                                         capture_dispatch=capture_dispatch)
        if entry.dispatcher is not None:
            self.dispatchers.append((len(self.lines), entry.dispatcher))
        self.lines.extend(entry.lines)
        return LeaseCall([], self.owner + '::' + entry.name, entry.context,
                         root_indices=entry.root_indices)

    def emit(self):
        if not self.lines and not self.dispatchers:
            return []
        pool = self.static_bindings if self.static_bindings is not None and self.static_bindings.nodes else None
        if pool is not None:
            pool.prepare()

        def render(lines):
            result = []
            for line in lines:
                if isinstance(line, str):
                    result.append(pool.resolve(line) if pool is not None else line)
                else:
                    result.extend(pool.emit(line))
            return result

        prefix = []
        if pool is not None:
            prefix = pool.definitions()
        cleanup = ['`undef ' + name for name in pool.templates.values()] if pool is not None else []
        if not self.dispatchers:
            return ['', *prefix, f'  class {self.owner};', *render(self.lines), f'  endclass : {self.owner}', *cleanup, '']
        replacements, shared = self._share_dispatchers()
        anchors = defaultdict(list)
        for position, dispatcher in self.dispatchers:
            anchors[position].append(dispatcher)
        lines, cursor = [], 0
        for position, dispatchers in anchors.items():
            lines.extend(self.lines[cursor:position])
            for dispatcher in dispatchers:
                replacement = replacements.get(id(dispatcher))
                lines.extend(dispatcher.emit() if replacement is None else replacement)
            cursor = position
        lines.extend(self.lines[cursor:])
        return ['', *prefix, f'  class {self.owner};', *render([*lines, *shared]), f'  endclass : {self.owner}', *cleanup, '']

    def _share_dispatchers(self):
        from .generated_names import name_for

        groups = defaultdict(list)
        for _, dispatcher in self.dispatchers:
            targets = tuple(row.target for row in dispatcher.rows)
            if len(targets) <= 2 or len(set(targets)) != len(targets):
                continue
            common = set.intersection(*(set(row.actuals) for row in dispatcher.rows))
            groups[dispatcher.qualifier, dispatcher.kind, targets, tuple(sorted(common))].append(dispatcher)
        replacements, shared = {}, []
        for key, dispatchers in groups.items():
            if (len(dispatchers) < 2 or
                    len(key[2]) * len(dispatchers) <= len(key[2]) + 2 * len(dispatchers)):
                continue
            modal = tuple(Counter(dispatcher.rows[index] for dispatcher in dispatchers).most_common(1)[0][0]
                          for index in range(len(key[2])))
            exceptions = [tuple(row for row, common in zip(dispatcher.rows, modal) if row != common)
                          for dispatcher in dispatchers]
            # Count the common table, exception arms and per-caller fallback.
            # Small tables remain inline rather than adding an unhelpful layer.
            if len(modal) * len(dispatchers) <= len(modal) + sum(map(len, exceptions)) + 2 * len(dispatchers):
                continue
            dependencies = {}
            compatible = True
            for row in modal:
                for name, declaration in row.dependencies:
                    if name in dependencies and dependencies[name] != declaration:
                        compatible = False
                    dependencies[name] = declaration
            if not compatible or any(re.search(r'\btype\b|[{}]', declaration)
                                     for declaration in dependencies.values()):
                continue
            declarations = [dict(dispatcher.formals) for dispatcher in dispatchers]
            if any(any(formals.get(name) != declaration for name, declaration in dependencies.items())
                   for formals in declarations):
                continue
            formals = tuple((name, declaration) for name, declaration in dispatchers[0].formals
                            if name in dependencies)
            name = name_for(('field_ref_dispatch', self.owner, key, modal), 'field_ref_routes')
            shared.extend(dispatchers[0].emit(name=name, formals=formals, rows=modal))
            fallback = name + '(' + ', '.join(name for name, _ in formals) + ');'
            for dispatcher, rows in zip(dispatchers, exceptions):
                replacements[id(dispatcher)] = dispatcher.emit(rows=rows, fallback=fallback)
        return replacements, shared


def emit_root_lease_call(source, held, declaration, name, *, source_context=None, shared_prefix='',
                         capture_dispatch=False) -> LeaseCall:
    """Return the implementation and its direct call binding, without an adapter."""
    from .inheritance import _sv_parameters, _codec_from_spec
    from .ref_roots import _same_native_type, _same_handle, fixed_member_actuals, receiver_types, receiver_type, receiver_method_name, native_path_binding
    from .ref_fields import interface_type, binder_name, _argument_error, _profile
    from .ref_layout import has_moving_elements

    roots = tuple(p for p in source.parameters if p.direction in {'ref', 'const ref'})
    source_roots = tuple(replace(p, name=f'_svx__source_{i}') for i, p in enumerate(roots))
    root_declarations = tuple(_sv_parameters(replace(source, parameters=(parameter,)))
                              for parameter in source_roots)
    qualifier = 'static ' if source.is_static else ''
    kind = 'function void' if source.timing == 'function' else 'task'
    ending = 'endfunction' if source.timing == 'function' else 'endtask'
    task_source = kind == 'task'
    targets = source.ref_native_candidates or (source, *source.ref_native_methods)
    from .ref_generation import route_cache
    external = route_cache('external_leases')
    if (external is not None
            and not any(parameter.ref_layout_json is not None
                        and has_moving_elements(_codec_from_spec(parameter.type_binding.runtime_spec()))
                        for parameter in roots)
            and all(_portable_binding_declaration(value) for value in (declaration, *root_declarations))
            and external.portable_targets(targets)):
        # The existing field scope already owns these explicit-ref operations.
        # Call it directly; holder lifetime and the actual refs stay in the caller.
        return external.bind(replace(source, is_static=True, ref_native_candidates=tuple(targets)),
                             held, declaration, name, source_context=source_context,
                             capture_dispatch=False)
    shared = route_cache('leases')
    context_formal = ', input string ' + source_context if source_context else ''
    diagnostic_context = source_context
    call_context = source_context
    lease_key = None
    if shared is not None:
        lease_key = (roots, source.timing, source.is_static, held, declaration,
               tuple((target.canonical_id, target.ref_receiver_id, target.ref_native_receiver,
                      target.timing, target.is_static) for target in targets))
        try:
            hash(lease_key)
        except TypeError:
            shared = None  # Legacy custom factory arguments need not be hashable.
        if shared is not None:
            previous = shared.get(lease_key)
            call_context = source_context or json.dumps(source.canonical_id)
            if previous is not None:
                return LeaseCall([], previous.name, call_context if previous.context is not None else None,
                                 root_indices=previous.root_indices)
            else:
                from .generated_names import name_for
                name = name_for(('shared_ref_lease', name), lambda: 'ref_roots_' + source.name)
            context_formal = ', input string _svx__root_context'
            diagnostic_context = '_svx__root_context'
    fixed = fixed_member_actuals(source, include_fields=False)
    moving = {index: native_path_binding(source, parameter) for index, parameter in enumerate(roots)
              if parameter.ref_layout_json is not None
              and has_moving_elements(_codec_from_spec(parameter.type_binding.runtime_spec()))}
    pool = route_cache('static_bindings') if source.is_static else None
    pool_source = (pool is not None and
                   all(_portable_binding_declaration(value) and value.startswith(('ref ', 'const ref '))
                       for value in (declaration, *root_declarations)))
    selectors = route_cache('lease_selectors') if not moving else None
    if selectors is not None and any(re.search(r'\btype\b|[{}]', value)
                                     for value in (declaration, *root_declarations)):
        selectors = None
    target_groups = _candidate_groups(targets, function_only=source.timing == 'function')
    uniform_group = target_groups[0] if len(target_groups) == 1 and len(target_groups[0]) > 1 else ()
    # With <=2 targets, even zero exceptions cannot repay the common table
    # and per-source fallback. Keep the original path without planning records.
    capture_dispatch = capture_dispatch and len(target_groups) > 2
    if capture_dispatch:
        formal_declarations = (('_svx__held', declaration),
                               *((f'_svx__source_{index}', value) for index, value in enumerate(root_declarations)),
                               ('invocation', 'input _svx__ref_native_call invocation'),
                               *(((diagnostic_context, 'input string ' + diagnostic_context),) if context_formal else ()))
        formal_map = dict(formal_declarations)
    def actuals(required, uses_context, selected=()):
        values = ['_svx__held' if index == -1 else f'_svx__source_{index}'
                  for index in sorted(required)]
        values.append('invocation')
        if uses_context:
            values.append(diagnostic_context)
        return ', '.join((*values, *selected))

    def fixed_actual_choices(root_index, root, parameter):
        choices = []
        if (_same_native_type(root.type_binding, parameter.type_binding) and root.handle == parameter.handle
                and not (root.direction == 'const ref' and parameter.direction == 'ref')):
            choices.append(((), f'_svx__source_{root_index}', ()))
        for (_, identity, path), expression, candidate in fixed:
            if (identity == root.name and _same_native_type(candidate, parameter.type_binding)
                    and _same_handle(candidate.handle, parameter.handle)
                    and not (candidate.direction == 'const ref' and parameter.direction == 'ref')):
                choices.append((path, expression.replace(f'_svx__root_{root_index}', f'_svx__source_{root_index}'),
                                candidate.array_bounds))
        return tuple(choices)

    lines, entries = [], []
    required_roots, needs_context = set(), False
    closed_source = None
    for index, members in enumerate(target_groups):
        target = members[0]
        target_group = members if len(members) > 1 else ()
        refs = tuple(p for p in target.parameters if p.direction in {'ref', 'const ref'})
        types = receiver_types(target)
        base = f'{name}_{index}'
        leaf = f'{base}_{len(refs)}'
        pool_target = pool_source and all(_portable_binding_declaration(value) for value in types)
        pool_stages = pool_target
        closed_leaf = task_source and target.timing == 'function' and _closed_function_signature(tuple(types))
        leaf_kind = 'function void' if closed_leaf else kind
        leaf_ending = 'endfunction' if closed_leaf else ending
        if closed_leaf and closed_source is None:
            closed_source = _closed_function_signature((declaration, *root_declarations))
        function_chain = closed_leaf and closed_source
        stage_kind = 'function void' if function_chain else kind
        stage_ending = 'endfunction' if function_chain else ending
        emit_leaf = True
        leaf_key = None
        leaf_routes = route_cache('lease_targets')
        if leaf_routes is not None:
            # Once every actual is selected, the source activation is irrelevant.
            key = (target.canonical_id, target.ref_receiver_id, target.ref_native_receiver,
                   target.timing, target.is_static,
                   'function' if closed_leaf else source.timing, source.is_static, refs, types,
                   tuple((item.canonical_id, item.ref_receiver_id, item.ref_native_receiver)
                         for item in target_group))
            try:
                hash(key)
            except TypeError:
                pass
            else:
                leaf_key = key
                emit_leaf = key not in leaf_routes
                if emit_leaf:
                    from .generated_names import name_for
                    naming_key = (('shared_ref_lease_target', shared_prefix, key) if shared_prefix else
                                  ('shared_ref_lease_target', key))
                    leaf_routes[key] = name_for(naming_key,
                                               lambda: shared_prefix + 'ref_lease_target_' + target.name)
                leaf = leaf_routes[key]
        next_name, next_required, next_context = leaf, frozenset(), False
        for depth in range(len(refs), -1, -1):
            if depth == len(refs) and not emit_leaf:
                continue
            arguments = [f'_svx__actual_{i}' for i in range(depth)]
            selected_formals = ', '.join(f'{p.direction} {native} {argument}'
                                         for p, native, argument in zip(refs, types, arguments))
            selector_key = None
            fixed_choices = {}
            if depth < len(refs):
                parameter = refs[depth]
                held_matches = (_same_native_type(held, parameter.type_binding)
                    and _same_handle(held.handle, parameter.handle)
                    and not (held.direction == 'const ref' and parameter.direction == 'ref'))
                if selectors is not None:
                    for root_index, root in enumerate(roots):
                        choices = fixed_actual_choices(root_index, root, parameter)
                        if choices:
                            fixed_choices[root_index] = choices
                    required = next_required | fixed_choices.keys() | ({-1} if held_matches else set())
                    # The complete static binding plan determines the body before
                    # rendering it. Ignore only source formals the body never uses.
                    selector_key = (qualifier, stage_kind, target.canonical_id, depth, len(refs),
                        parameter.name, parameter.direction, types[depth], selected_formals,
                        next_name, next_required, next_context,
                        diagnostic_context if next_context else None, held_matches,
                        tuple((i, declaration if i == -1 else root_declarations[i]) for i in sorted(required)),
                        tuple(fixed_choices.items()))
                    previous = selectors.get(selector_key)
                    if previous is not None:
                        next_name, next_required = previous, frozenset(required)
                        continue
            start = len(lines)
            type_arguments = None
            if pool_stages and depth < len(refs) and next_name in pool.references:
                from .ref_static_pool import TypeArguments
                type_arguments = TypeArguments()
            required, uses_context = set(next_required), next_context
            if depth == len(refs):
                lines.append(f'    {qualifier}{leaf_kind} {leaf}(input _svx__ref_native_call invocation, {selected_formals});')
            else:
                lines.append('')  # The body determines which source formals are needed.
            if depth == len(refs):
                selected_actuals = ', '.join(arguments)
                if target_group:
                    from .ref_fields import complete_provider_group
                    shared_provider = complete_provider_group(target_group)
                    if shared_provider:
                        lines.extend(_field_provider_leaf(target, selected_actuals))
                    lines.append('      case (invocation.method_id)')
                    for member in target_group:
                        lines.extend([f'        {json.dumps(member.canonical_id)}: begin',
                                      *('    ' + line for line in _receiver_leaf(
                                          member, selected_actuals, include_fields=not shared_provider)),
                                      '        end'])
                    lines.extend(['        default: begin',
                                  '          invocation.ok = 0; invocation.error = {invocation.method_id, ": no compatible captured/root Ref entry"};',
                                  '        end', '      endcase'])
                else:
                    lines.extend(_receiver_leaf(target, selected_actuals))
            else:
                parameter = refs[depth]

                def call(expression):
                    return f'{next_name}(' + actuals(next_required, next_context, (*arguments, expression)) + ');'

                native = type_arguments(types[depth]) if type_arguments is not None else types[depth]
                lines.extend([f'      _svx__typed_ref_slot#({native}) slot;',
                              f'      var {native} placeholder;',
                              '      svx_field_operation path;'])
                if depth == 0:
                    lines.extend([f'      if (invocation.ref_ids.size() != {len(refs)}) begin',
                              '        invocation.ok = 0; invocation.error = {invocation.method_id, ": wrong captured/root Ref argument count"}; return;',
                              '      end'])
                lines.extend([f'      if (invocation.ref_ids[{depth}] > 0) begin',
                              f'        if (!_svx__ref_slot_store::slots.exists(invocation.ref_ids[{depth}]) ||',
                              f'            !$cast(slot, _svx__ref_slot_store::slots[invocation.ref_ids[{depth}]])) begin',
                              '          invocation.ok = 0; invocation.error = ' + _argument_error(target, depth, 'incompatible or retired native Ref slot') + '; return;',
                              '        end', f'        {call("slot.value")} return;', '      end',
                              f'      if (invocation.ref_ids[{depth}] == -1) begin {call("placeholder")} return; end'])
                if held_matches:
                    required.add(-1)
                    lines.append(f'      if (invocation.ref_ids[{depth}] == 0) begin {call("_svx__held")} return; end')
                lines.extend([f'      if (invocation.field_paths.size() != {len(refs)}) begin',
                              '        invocation.ok = 0; invocation.error = {invocation.method_id, ": missing original-root Ref paths"}; return;',
                              '      end', f'      path = invocation.field_paths[{depth}];',
                              f'      case (invocation.ref_ids[{depth}])'])
                for root_index, root in enumerate(roots):
                    if root_index in moving:
                        def selected(actual):
                            return [call(actual)]

                        def failed(message):
                            nonlocal uses_context
                            uses_context = uses_context or diagnostic_context is not None
                            suffix = f'.{root.name} -> {target.canonical_id}.{parameter.name}: {message}'
                            literal = json.dumps(suffix if diagnostic_context else source.canonical_id + suffix)
                            if type_arguments is not None:
                                literal = type_arguments(literal)
                            error = ('{' + diagnostic_context + ', ' + literal + '}' if diagnostic_context else literal)
                            if target_group:
                                prefix = (f'.{root.name} -> ' if diagnostic_context else
                                          source.canonical_id + f'.{root.name} -> ')
                                parts = ([diagnostic_context] if diagnostic_context else [])
                                parts += [json.dumps(prefix), 'invocation.method_id',
                                          json.dumps(f'.{parameter.name}: {message}')]
                                from .generated_names import type_declaration_cache
                                profile = _profile(target)
                                if profile is not None and profile[0] in type_declaration_cache()['field_binding_named_profiles']:
                                    parts = parts[:-2] + [_argument_error(target, depth, message)]
                                error = '{' + ', '.join(parts) + '}'
                            return ['invocation.ok = 0;', 'invocation.error = ' + error + ';']

                        binding = moving[root_index](parameter, f'_svx__source_{root_index}', 'path', selected, failed)
                        if binding is not None:
                            required.add(root_index)
                            lines.extend([f'        {-2 - root_index}: begin',
                                          *('          ' + line for line in binding), '        end'])
                            continue
                    choices = (fixed_choices.get(root_index, ()) if selectors is not None else
                               fixed_actual_choices(root_index, root, parameter))
                    if not choices:
                        continue
                    required.add(root_index)
                    lines.append(f'        {-2 - root_index}: begin')
                    for ordinal, (path, expression, bounds) in enumerate(choices):
                        checks = [f'path.path_kind.size() == {len(path)}']
                        indices = {}
                        for position, segment in enumerate(path):
                            if segment == '*':
                                dimension = len(indices)
                                value = f'path.path_index[{position}]'
                                indices[f'index{dimension}'] = value
                                checks.extend([f'path.path_kind[{position}] == 2', f'{value} < {bounds[dimension]}'])
                            else:
                                checks.extend([f'path.path_kind[{position}] == 1',
                                               f'path.path_member[{position}] == {json.dumps(segment)}'])
                        lines.append('          ' + ('if' if ordinal == 0 else 'else if') + ' (' + ' && '.join(checks) +
                                     ') ' + call(expression.format(**indices)))
                    lines.extend(['          else begin',
                                  '            invocation.ok = 0; invocation.error = ' + _argument_error(target, depth, 'incompatible or out-of-range original-root Ref path') + ';',
                                  '          end', '        end'])
                lines.extend(['        default: begin',
                              '          invocation.ok = 0; invocation.error = ' + _argument_error(target, depth, 'incompatible captured/root Ref selector') + ';',
                              '        end', '      endcase'])
                declarations = [declaration if index == -1 else root_declarations[index]
                                for index in sorted(required)]
                if type_arguments is not None:
                    declarations = [_parameterized_ref_declaration(value, type_arguments)
                                    for value in declarations]
                declarations.append('input _svx__ref_native_call invocation')
                if uses_context:
                    declarations.append('input string ' + diagnostic_context)
                if selected_formals:
                    declarations.append(selected_formals if type_arguments is None else
                                        ', '.join(f'{p.direction} {type_arguments(native)} {argument}'
                                                  for p, native, argument in zip(refs, types, arguments)))
                formals = ', '.join(declarations)
                stage = f'{base}_{depth}'
                if type_arguments is not None:
                    from .ref_static_pool import next_call
                    body = tuple(line.replace(next_name + '(', next_call() + '(')
                                 for line in lines[start + 1:])
                    node, created = pool.stage(
                        lambda: f'{shared_prefix}ref_lease_select_{target.name}_{depth}',
                        stage_kind, stage_ending, formals, body, type_arguments, next_name,
                        shared_prefix=shared_prefix)
                    del lines[start:]
                    if created:
                        lines.append(node)
                    if selector_key is not None:
                        selectors[selector_key] = node.marker
                    next_name, next_required, next_context = node.marker, frozenset(required), uses_context
                    continue
                stages = route_cache('lease_stages')
                if stages is not None:
                    # Compare complete emitted signatures and bodies, not approximate type families.
                    key = (qualifier, stage_kind, formals, tuple(lines[start + 1:]))
                    previous = stages.get(key)
                    if previous is not None:
                        del lines[start:]
                        if selector_key is not None:
                            selectors[selector_key] = previous
                        next_name, next_required, next_context = previous, frozenset(required), uses_context
                        continue
                    from .generated_names import name_for
                    naming_key = (('shared_ref_lease_stage', shared_prefix, key) if shared_prefix else
                                  ('shared_ref_lease_stage', key))
                    stage = name_for(naming_key,
                                     lambda: f'{shared_prefix}ref_lease_select_{target.name}_{depth}')
                    stages[key] = stage
                lines[start] = f'    {qualifier}{stage_kind} {stage}({formals});'
                if selector_key is not None:
                    selectors[selector_key] = stage
                next_name, next_required, next_context = stage, frozenset(required), uses_context
            if depth == len(refs) and pool_target:
                node = pool.terminal(leaf, leaf_kind, leaf_ending,
                                     'input _svx__ref_native_call invocation, ' + selected_formals,
                                     lines[start + 1:])
                del lines[start:]
                lines.append(node)
                next_name = node.marker
                if leaf_key is not None:
                    leaf_routes[leaf_key] = node.marker
            else:
                lines.extend([f'    {leaf_ending if depth == len(refs) else stage_ending}', ''])
        required_roots.update(next_required)
        needs_context = needs_context or next_context
        if capture_dispatch:
            arguments = tuple('_svx__held' if index == -1 else f'_svx__source_{index}'
                              for index in sorted(next_required)) + ('invocation',)
            if next_context:
                arguments += (diagnostic_context,)
            for member in members:
                entries.append(_DispatchRow(member.canonical_id, next_name, arguments,
                                             tuple((argument, formal_map[argument]) for argument in arguments)))
        else:
            labels = ', '.join(json.dumps(member.canonical_id) for member in members)
            entries.append(f'        {labels}: {next_name}(' +
                           actuals(next_required, next_context) + ');')
    # Keep fresh nominal/dependent prototypes unchanged. Closed declarations
    # can drop only formals unused by every complete target route.
    closed = not any(re.search(r'\btype\b|[{}]', value) for value in (declaration, *root_declarations))
    root_indices = tuple(sorted(required_roots)) if closed else (-1, *range(len(roots)))
    if closed and not needs_context:
        context_formal = ''
        call_context = None
    selected_formals = tuple((('_svx__held' if index == -1 else f'_svx__source_{index}'),
                              declaration if index == -1 else root_declarations[index]) for index in root_indices)
    selected_formals += (('invocation', 'input _svx__ref_native_call invocation'),)
    if context_formal:
        selected_formals += ((diagnostic_context, 'input string ' + diagnostic_context),)
    bodies = route_cache('dispatch_bodies')
    body_key = (qualifier, kind, selected_formals) if bodies is not None and closed else None
    body = tuple(entries) if body_key is not None else None
    bucket = bodies.get(body_key) if body_key is not None else None
    previous = None
    if bucket is not None:
        if body == bucket[0]:
            previous = bucket[1]
        elif bucket[2] is not None:
            previous = bucket[2].get(body)
    if previous is not None:
        entry = LeaseCall(lines, previous.name, call_context, root_indices=root_indices)
    elif capture_dispatch:
        dispatcher = _RootDispatch(name, qualifier, kind, ending, selected_formals, tuple(entries))
        entry = LeaseCall(lines, name, call_context, dispatcher, root_indices)
    else:
        selected = ', '.join(value for _, value in selected_formals)
        if uniform_group:
            # The successful path dispatches once, in the typed leaf. Only an
            # error needs the former outer table's unknown-method precedence.
            valid = ', '.join(json.dumps(member.canonical_id) for member in uniform_group)
            dispatcher = [f'    {qualifier}{kind} {name}({selected});',
                          f'      {next_name}(' + actuals(next_required, next_context) + ');',
                          '      if (!invocation.ok) begin', '        case (invocation.method_id)',
                          f'          {valid}: begin end', '          default: begin',
                          '            invocation.error = {invocation.method_id, ": no compatible captured/root Ref entry"};',
                          '          end', '        endcase', '      end', f'    {ending}', '']
            entry = LeaseCall([*dispatcher, *lines], name, call_context, root_indices=root_indices)
            if shared is not None:
                shared[lease_key] = LeaseCall([], entry.name, entry.context, root_indices=root_indices)
            return entry
        dispatcher = [f'    {qualifier}{kind} {name}({selected});',
                      '      case (invocation.method_id)', *entries, '        default: begin',
                      '          invocation.ok = 0; invocation.error = {invocation.method_id, ": no compatible captured/root Ref entry"};',
                      '        end', '      endcase', f'    {ending}', '']
        entry = LeaseCall([*dispatcher, *lines], name, call_context, root_indices=root_indices)
    if bodies is not None and previous is None and closed:
        binding = LeaseCall([], entry.name, entry.context, root_indices=root_indices)
        # Unique prototypes and repeated identical bodies need no body hash.
        # Only differing bodies under the same prototype allocate a sub-index.
        if bucket is None:
            bodies[body_key] = [body, binding, None]
        elif bucket[2] is None:
            bucket[2] = {body: binding}
        else:
            bucket[2][body] = binding
    if shared is not None:
        shared[lease_key] = LeaseCall([], entry.name, entry.context, root_indices=root_indices)
    return entry
