"""Bind declaration-owned SV fields without copying them into transport slots."""

import json


def binder_name(method):
    return method.ref_receiver_id.replace('_svx__ref_', '_svx__bind_fields_', 1)


def interface_type(method):
    from .ref_roots import receiver_types
    return f'svx_call_records_pkg::{method.ref_receiver_id}_fields#(' + ', '.join(receiver_types(method)) + ')'


def emit_interface(method):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    types = ', '.join(f'type T{i} = int' for i in range(len(refs)))
    formals = ', '.join(f'{p.direction} T{i} _svx__actual_{i}' for i, p in enumerate(refs))
    kind = 'function void' if method.timing == 'function' else 'task'
    return [f'  interface class {method.ref_receiver_id}_fields#({types});',
            f'    pure virtual {kind} {binder_name(method)}(svx_pkg::_svx__ref_native_call invocation, int depth, bit [63:0] owner_id, {formals});',
            '  endclass', '']


def emit_provider(source):
    from .ref_roots import _same_native_type, _same_handle, receiver_types, receiver_type, receiver_method_name, fixed_member_actuals, native_path_binding
    from .inheritance import Method, Parameter, _codec_from_spec
    from .ref_layout import has_moving_elements

    fields = source.ref_native_fields or tuple((source.canonical_id + '.' + field.name, field)
                                               for field in source.fields)
    if not fields or not source.ref_native_targets:
        return (), []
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
    interfaces, lines = [], []
    for method in source.ref_native_targets:
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        candidates = [tuple(actual for actual in field_actuals
                            if _same_native_type(parameter.type_binding, actual[3])
                            and _same_handle(parameter.handle, actual[4])) for parameter in refs]
        for index, parameter in enumerate(refs):
            for identity, (expression, bind) in moving.items():
                if bind(parameter, expression, 'invocation.field_paths[depth]', lambda _: [], lambda _: []) is not None:
                    candidates[index] += ((identity, None, expression, None, None, ()),)
        if not any(candidates):
            continue
        interface = interface_type(method)
        interfaces.append(interface)
        name = binder_name(method)
        aliases = tuple(name + f'_arg_{i}_type' for i in range(len(refs)))
        lines.extend(f'    typedef {native} {alias};' for native, alias in zip(receiver_types(method), aliases))
        arguments = [f'_svx__actual_{i}' for i in range(len(refs))]
        actuals = ', '.join(arguments)
        formals = ', '.join(f'{p.direction} {alias} {argument}'
                            for p, alias, argument in zip(refs, aliases, arguments))
        kind = 'function void' if method.timing == 'function' else 'task'
        ending = 'endfunction' if method.timing == 'function' else 'endtask'
        lines.extend([f'    virtual {kind} {name}(_svx__ref_native_call invocation, int depth, bit [63:0] owner_id, {formals});',
                      f'      {interface} provider;', f'      {receiver_type(method)} target;',
                      f'      if (depth < 0 || depth > {len(refs)} || invocation.ref_ids.size() != {len(refs)} ||',
                      f'          invocation.field_owners.size() != {len(refs)} || invocation.field_ids.size() != {len(refs)} ||',
                      f'          invocation.field_paths.size() != {len(refs)}) begin',
                      '        invocation.ok = 0; invocation.error = {invocation.method_id, ": invalid native field binding context"}; return;',
                      '      end', f'      if (depth == {len(refs)}) begin',
                      '        if (!$cast(target, invocation.target)) begin',
                      '          invocation.ok = 0; invocation.error = {invocation.method_id, ": incompatible native field target"}; return;',
                      '        end',
                      f'        target.{receiver_method_name(method)}(invocation.request, invocation.ok, invocation.response, invocation.error, {actuals});',
                      '        return;', '      end',
                      '      if (invocation.ref_ids[depth] != -1) begin',
                      f'        {name}(invocation, depth + 1, owner_id, {actuals}); return;', '      end',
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
                        return [f'{name}(invocation, depth + 1, owner_id, ' + ', '.join(values) + ');']

                    def failed(message):
                        return ['invocation.ok = 0;', 'invocation.error = ' + json.dumps(
                            f'{method.canonical_id}.{refs[index].name}: {message} ({identity})') + ';']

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
                                 f') {name}(invocation, depth + 1, owner_id, ' + ', '.join(selected) + ');')
                lines.extend(['            else begin',
                              f'              invocation.ok = 0; invocation.error = {{invocation.method_id, ".{refs[index].name}: incompatible or out-of-range fixed field path ", invocation.field_ids[depth]}};',
                              '            end', '          end'])
            lines.extend(['          default: begin',
                          f'            invocation.ok = 0; invocation.error = {{invocation.method_id, ".{refs[index].name}: incompatible field ", invocation.field_ids[depth]}};',
                          '          end', '        endcase'])
        lines.extend(['      endcase', f'    {ending}', ''])
    return tuple(interfaces), lines
