"""Bind declaration-owned SV fields without copying them into transport slots."""

import json
from dataclasses import replace


def prepare_interfaces(methods, *, target_inventories=(), owners=()):
    from .generated_names import type_declaration_cache, name_for
    cache = type_declaration_cache()
    if cache is None:
        return
    methods = sorted(methods, key=lambda item: item.ref_receiver_id)
    cache['field_binding_profiles'] = {}
    cache['field_bound_methods'] = set()
    cache['field_binding_named_profiles'] = set()
    if not methods:
        return
    from .ref_roots import receiver_types
    from .ref_generation import _portable_binding_declaration
    owners = tuple(owners)
    cache['field_binding_owner_plans'] = {}
    inventories = {}
    for targets in (*target_inventories, *(owner.ref_native_targets for owner in owners)):
        if id(targets) not in inventories:
            inventories[id(targets)] = targets, frozenset(method.ref_receiver_id for method in targets)
    groups = {}
    for method in methods:
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        types = tuple(receiver_types(method))
        if not all(_portable_binding_declaration('ref ' + native + ' _svx__held') for native in types):
            continue
        key = method.timing, tuple(replace(parameter, name='') for parameter in refs), types
        try:
            hash(key)
        except TypeError:
            continue
        groups.setdefault(key, []).append(method)
    profiles = {}
    for key, members in groups.items():
        if len(members) < 2:
            continue
        identities = frozenset(method.ref_receiver_id for method in members)
        if any(identities & inventory and not identities <= inventory
               for _, inventory in inventories.values()):
            continue
        name = name_for(('field_binding_profile', key), lambda: 'bind_fields_' + members[0].name)
        profile = name, tuple(members)
        for method in members:
            profiles[method.ref_receiver_id] = profile
    cache['field_binding_profiles'] = profiles
    cache['field_binding_named_profiles'] = {
        profile[0] for profile in {p[0]: p for p in profiles.values()}.values()
        if len({tuple(p.name for p in member.parameters if p.direction in {'ref', 'const ref'})
                for member in profile[1]}) > 1}
    from .ref_leases import supports_lease_call
    bound = set()
    for _, members in {profile[0]: profile for profile in profiles.values()}.values():
        if not all(supports_lease_call(method) for method in members):
            continue
        refs = tuple(p for p in members[0].parameters if p.direction in {'ref', 'const ref'})
        if any(any(_candidates(refs, *_field_plan(owner))) for owner in owners):
            bound.update(method.ref_receiver_id for method in members)
    cache['field_bound_methods'] = bound


def _profile(method):
    from .generated_names import type_declaration_cache
    cache = type_declaration_cache()
    return cache.get('field_binding_profiles', {}).get(method.ref_receiver_id) if cache is not None else None


def complete_provider_group(methods):
    """A shared provider must not widen a root caller's target whitelist."""
    if not methods:
        return False
    profile = _profile(methods[0])
    return (profile is not None and len(profile[1]) == len(methods)
            and all(_profile(method) is profile for method in methods)
            and {method.canonical_id for method in profile[1]}
                == {method.canonical_id for method in methods})


def bound_interface(method, native_types):
    from .generated_names import type_declaration_cache
    cache = type_declaration_cache()
    if cache is None or method.ref_receiver_id not in cache.get('field_bound_methods', ()):
        return None
    return ('svx_call_records_pkg::' + _profile(method)[0] + '_call#('
            + ', '.join(native_types) + ')')


def emit_bound_entry(method, native_types):
    if bound_interface(method, native_types) is None:
        return []
    from .ref_roots import receiver_method_name
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    formals = ', '.join(f'{p.direction} {native} _svx__actual_{i}'
                        for i, (p, native) in enumerate(zip(refs, native_types)))
    actuals = ', '.join(f'_svx__actual_{i}' for i in range(len(refs)))
    kind, ending = ('task', 'endtask') if method.timing == 'task' else ('function void', 'endfunction')
    return [f'      virtual {kind} _svx__invoke_bound({formals});',
            f'        if (method_id != {json.dumps(method.canonical_id)} || receiver == null) begin',
            '          ok = 0; error = {method_id, ": incompatible native field target"}; return;',
            '        end',
            f'        receiver.{receiver_method_name(method)}(request, ok, response, error, {actuals});',
            f'      {ending}']


def binder_name(method):
    profile = _profile(method)
    if profile is not None:
        return profile[0]
    return method.ref_receiver_id.replace('_svx__ref_', '_svx__bind_fields_', 1)


def interface_identity(method):
    profile = _profile(method)
    return profile[0] + '_fields' if profile is not None else method.ref_receiver_id + '_fields'


def interface_type(method):
    from .ref_roots import receiver_types
    return f'svx_call_records_pkg::{interface_identity(method)}#(' + ', '.join(receiver_types(method)) + ')'


def emit_interface(method):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    types = ', '.join(f'type T{i} = int' for i in range(len(refs)))
    formals = ', '.join(f'{p.direction} T{i} _svx__actual_{i}' for i, p in enumerate(refs))
    kind = 'function void' if method.timing == 'function' else 'task'
    lines = [f'  interface class {interface_identity(method)}#({types});',
            f'    pure virtual {kind} {binder_name(method)}(svx_pkg::_svx__ref_native_call invocation, int depth, bit [63:0] owner_id, {formals});',
            '  endclass', '']
    if bound_interface(method, tuple(f'T{i}' for i in range(len(refs)))) is not None:
        lines.extend([f'  interface class {_profile(method)[0]}_call#({types});',
                      f'    pure virtual {kind} _svx__invoke_bound({formals});',
                      '  endclass', ''])
    profile = _profile(method)
    if profile is not None:
        labels = tuple(tuple(p.name for p in member.parameters
                             if p.direction in {'ref', 'const ref'}) for member in profile[1])
        if len(set(labels)) > 1:
            lines.extend([f'  function automatic string {profile[0]}_argument_name(string method_id, int index);',
                          '    case (index)'])
            for index in range(len(refs)):
                names = {}
                for member, parameters in zip(profile[1], labels):
                    names.setdefault(parameters[index], []).append(member.canonical_id)
                if len(names) == 1:
                    lines.append(f'      {index}: return {json.dumps(next(iter(names)))};')
                else:
                    lines.append(f'      {index}: case (method_id)')
                    for name, ids in names.items():
                        lines.append('        ' + ', '.join(map(json.dumps, ids)) + f': return {json.dumps(name)};')
                    lines.extend(['        default: return "";', '      endcase'])
            lines.extend(['      default: return "";', '    endcase', '  endfunction', ''])
    return lines


def _argument_error(method, index, message, *extra):
    from .generated_names import type_declaration_cache
    profile = _profile(method)
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    cache = type_declaration_cache()
    if profile is not None and profile[0] in cache['field_binding_named_profiles']:
        label = ('".", svx_call_records_pkg::' + profile[0]
                 + f'_argument_name(invocation.method_id, {index}), ' + json.dumps(': ' + message))
    else:
        label = json.dumps('.' + refs[index].name + ': ' + message)
    return '{invocation.method_id, ' + ', '.join((label, *extra)) + '}'


def _field_plan(source):
    from .generated_names import type_declaration_cache
    cache = type_declaration_cache()
    plans = cache.get('field_binding_owner_plans') if cache is not None else None
    if plans is not None and id(source) in plans:
        return plans[id(source)][1]
    from .ref_roots import fixed_member_actuals, native_path_binding
    from .inheritance import Method, Parameter, _codec_from_spec
    from .ref_layout import has_moving_elements

    fields = source.ref_native_fields or tuple((source.canonical_id + '.' + field.name, field)
                                               for field in source.fields)
    if not fields or not source.ref_native_targets:
        result = [], {}
        if plans is not None:
            plans[id(source)] = source, result
        return result
    field_actuals = [(identity, (), 'this.' + field.name, field.type_binding, field.handle, ())
                     for identity, field in fields]
    layout = Method(source.canonical_id + '#_svx__fields', '_svx__fields', (), None, None,
                    'task', False, False, False, ref_native_fields=fields)
    field_actuals.extend((identity, path, expression, member, member.handle, member.array_bounds)
                        for (_, identity, path), expression, member in fixed_member_actuals(layout))
    moving = {}
    for identity, field in fields:
        if field.ref_layout_json is not None and has_moving_elements(_codec_from_spec(field.type_binding.runtime_spec())):
            moving[identity] = ('this.' + field.name, native_path_binding(layout, Parameter(
                field.name, field.type_binding, 'ref', field.handle, ref_layout_json=field.ref_layout_json)))
    result = field_actuals, moving
    if plans is not None:
        plans[id(source)] = source, result
    return result


def _candidates(refs, field_actuals, moving):
    from .ref_roots import _same_native_type, _same_handle
    candidates = [tuple(actual for actual in field_actuals
                        if _same_native_type(parameter.type_binding, actual[3])
                        and _same_handle(parameter.handle, actual[4])) for parameter in refs]
    for index, parameter in enumerate(refs):
        for identity, (expression, bind) in moving.items():
            if bind(parameter, expression, 'invocation.field_paths[depth]', lambda _: [], lambda _: []) is not None:
                candidates[index] += ((identity, None, expression, None, None, ()),)
    return candidates


def emit_provider(source):
    from .ref_roots import receiver_types, receiver_type, receiver_method_name

    field_actuals, moving = _field_plan(source)
    if not field_actuals:
        return (), []
    interfaces, lines = [], []
    emitted = set()
    for method in source.ref_native_targets:
        name = binder_name(method)
        if name in emitted:
            continue
        emitted.add(name)
        profile = _profile(method)
        members = profile[1] if profile is not None else (method,)
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        candidates = _candidates(refs, field_actuals, moving)
        if not any(candidates):
            continue
        interface = interface_type(method)
        interfaces.append(interface)
        aliases, declared = [], {}
        for index, native in enumerate(receiver_types(method)):
            key = native if not any(c in native for c in '{}') else index
            alias = declared.get(key)
            if alias is None:
                alias = declared[key] = name + f'_arg_{index}_type'
                lines.append(f'    typedef {native} {alias};')
            aliases.append(alias)
        arguments = [f'_svx__actual_{i}' for i in range(len(refs))]
        actuals = ', '.join(arguments)
        formals = ', '.join(f'{p.direction} {alias} {argument}'
                            for p, alias, argument in zip(refs, aliases, arguments))
        kind = 'function void' if method.timing == 'function' else 'task'
        ending = 'endfunction' if method.timing == 'function' else 'endtask'
        bound = bound_interface(method, aliases)

        def finish(values):
            return ('begin if (_svx__bound == null) begin invocation.ok = 0; '
                    'invocation.error = {invocation.method_id, ": incompatible native field target"}; '
                    'end else _svx__bound._svx__invoke_bound(' + ', '.join(values) + '); end')

        def proceed(index, values):
            if bound is not None and index == len(refs) - 1:
                return finish(values)
            return f'{name}(invocation, depth + 1, owner_id, ' + ', '.join(values) + ');'

        lines.extend([f'    virtual {kind} {name}(_svx__ref_native_call invocation, int depth, bit [63:0] owner_id, {formals});',
                      f'      {interface} provider;',
                      *([f'      {bound} _svx__bound;'] if bound is not None else []),
                      *([f'      {receiver_type(method)} target;'] if len(members) == 1 else []),
                      f'      if (depth < 0 || depth > {len(refs)} || invocation.ref_ids.size() != {len(refs)} ||',
                      f'          invocation.field_owners.size() != {len(refs)} || invocation.field_ids.size() != {len(refs)} ||',
                      f'          invocation.field_paths.size() != {len(refs)}) begin',
                      '        invocation.ok = 0; invocation.error = {invocation.method_id, ": invalid native field binding context"}; return;',
                      '      end',
                      *([f"      if (depth >= {len(refs) - 1}) void'($cast(_svx__bound, invocation));"]
                        if bound is not None else []),
                      f'      if (depth == {len(refs)}) begin'])
        if bound is not None:
            lines.append('        ' + finish(arguments))
        elif len(members) > 1:
            lines.append('        case (invocation.method_id)')
        for member in (() if bound is not None else members):
            prefix = '          ' if len(members) > 1 else '        '
            if len(members) > 1:
                lines.append(f'          {json.dumps(member.canonical_id)}: begin')
                prefix += '  '
            if len(members) > 1:
                lines.append(prefix + f'{receiver_type(member)} target;')
            lines.extend([prefix + 'if (!$cast(target, invocation.target)) begin',
                          prefix + '  invocation.ok = 0; invocation.error = {invocation.method_id, ": incompatible native field target"}; return;',
                          prefix + 'end',
                          prefix + f'target.{receiver_method_name(member)}(invocation.request, invocation.ok, invocation.response, invocation.error, {actuals});'])
            if len(members) > 1:
                lines.append('          end')
        if bound is None and len(members) > 1:
            lines.extend(['          default: begin',
                          '            invocation.ok = 0; invocation.error = {invocation.method_id, ": incompatible native field target"};',
                          '          end', '        endcase'])
        lines.extend(['        return;', '      end',
                      '      if (invocation.ref_ids[depth] != -1) begin',
                      *([f'        if (depth + 1 == {len(refs)}) {finish(arguments)}',
                         f'        else {name}(invocation, invocation._svx__next_field(depth), owner_id, {actuals});',
                         '        return;'] if bound is not None else
                        [f'        {name}(invocation, invocation._svx__next_field(depth), owner_id, {actuals}); return;']),
                      '      end',
                      '      if (invocation.field_owners[depth] != owner_id) begin',
                      '        if (!svx_inheritance_registry::objects.exists(invocation.field_owners[depth]) ||',
                      '            !$cast(provider, svx_inheritance_registry::objects[invocation.field_owners[depth]])) begin',
                      '          invocation.ok = 0; invocation.error = $sformatf("%s: field owner %0d has no compatible Ref binding entry", invocation.method_id, invocation.field_owners[depth]); return;',
                      '        end',
                      f'        provider.{name}(invocation, depth, invocation.field_owners[depth], {actuals}); return;', '      end',
                      '      case (depth)'])
        for index, matching in enumerate(candidates):
            lines.extend([f'        {index}: case (invocation.field_ids[depth])'])
            grouped = {}
            for actual in matching:
                grouped.setdefault(actual[0], []).append(actual)
            for identity, choices in grouped.items():
                lines.append(f'          {json.dumps(identity)}: begin')
                if identity in moving:
                    expression, bind = moving[identity]

                    def selected(actual):
                        values = list(arguments)
                        values[index] = actual
                        return [proceed(index, values)]

                    def failed(message):
                        suffix = f'.{refs[index].name}: {message} ({identity})'
                        error = (_argument_error(method, index, message + f' ({identity})') if profile is not None
                                 else json.dumps(method.canonical_id + suffix))
                        return ['invocation.ok = 0;', 'invocation.error = ' + error + ';']

                    lines.extend('            ' + line for line in bind(
                        refs[index], expression, 'invocation.field_paths[depth]', selected, failed))
                    lines.append('          end')
                    continue
                for ordinal, (_, path, expression, _, _, bounds) in enumerate(choices):
                    native_path = 'invocation.field_paths[depth]'
                    checks = [f'{native_path}.path_kind.size() == {len(path)}']
                    indices = {}
                    for position, segment in enumerate(path):
                        if segment == '*':
                            dimension = len(indices)
                            value = f'{native_path}.path_index[{position}]'
                            indices[f'index{dimension}'] = value
                            checks.extend([f'{native_path}.path_kind[{position}] == 2', f'{value} < {bounds[dimension]}'])
                        else:
                            checks.extend([f'{native_path}.path_kind[{position}] == 1',
                                           f'{native_path}.path_member[{position}] == {json.dumps(segment)}'])
                    selected = list(arguments)
                    selected[index] = expression.format(**indices)
                    lines.append('            ' + ('if' if ordinal == 0 else 'else if') + ' (' + ' && '.join(checks) +
                                 ') ' + proceed(index, selected))
                lines.extend(['            else begin',
                              '              invocation.ok = 0; invocation.error = ' + _argument_error(method, index, 'incompatible or out-of-range fixed field path ', 'invocation.field_ids[depth]') + ';',
                              '            end', '          end'])
            lines.extend(['          default: begin',
                          '            invocation.ok = 0; invocation.error = ' + _argument_error(method, index, 'incompatible field ', 'invocation.field_ids[depth]') + ';',
                          '          end', '        endcase'])
        lines.extend(['      endcase', f'    {ending}', ''])
    return tuple(interfaces), lines
