"""Bind captured actuals and callback roots in their shared SV activation."""

import json
from dataclasses import replace


def emit_root_lease_call(source, held, declaration, name):
    from .inheritance import _sv_parameters, _codec_from_spec
    from .ref_roots import _same_native_type, _same_handle, fixed_member_actuals, receiver_types, receiver_type, receiver_method_name, native_path_binding
    from .ref_fields import interface_type, binder_name
    from .ref_layout import has_moving_elements

    roots = tuple(p for p in source.parameters if p.direction in {'ref', 'const ref'})
    source_roots = tuple(replace(p, name=f'_svx__source_{i}') for i, p in enumerate(roots))
    root_formals = _sv_parameters(replace(source, parameters=source_roots))
    root_arguments = ', '.join(p.name for p in source_roots)
    fixed = tuple(item for item in fixed_member_actuals(source) if item[0][0] == 'root')
    moving = {index: native_path_binding(source, parameter) for index, parameter in enumerate(roots)
              if parameter.ref_layout_json is not None
              and has_moving_elements(_codec_from_spec(parameter.type_binding.runtime_spec()))}
    targets = source.ref_native_candidates or (source, *source.ref_native_methods)
    candidates = []
    for target in targets:
        if target.ref_receiver_id is None or source.timing == 'function' and target.timing != 'function':
            continue
        if any(p.direction in {'ref', 'const ref'} for p in target.parameters):
            candidates.append(target)
    qualifier = 'static ' if source.is_static else ''
    kind = 'function void' if source.timing == 'function' else 'task'
    ending = 'endfunction' if source.timing == 'function' else 'endtask'
    common = ', '.join(filter(None, (declaration, root_formals)))
    prefix = ', '.join(filter(None, ('_svx__held', root_arguments, 'invocation')))
    lines = [f'    {qualifier}{kind} {name}({common}, input _svx__ref_native_call invocation);',
             '      case (invocation.method_id)']
    for index, target in enumerate(candidates):
        lines.append(f'        {json.dumps(target.canonical_id)}: {name}_{index}_0({prefix});')
    lines.extend(['        default: begin',
                  '          invocation.ok = 0; invocation.error = {invocation.method_id, ": no compatible captured/root Ref entry"};',
                  '        end', '      endcase', f'    {ending}', ''])
    for index, target in enumerate(candidates):
        refs = tuple(p for p in target.parameters if p.direction in {'ref', 'const ref'})
        types = receiver_types(target)
        base = f'{name}_{index}'
        for depth in range(len(refs), -1, -1):
            arguments = [f'_svx__actual_{i}' for i in range(depth)]
            selected = ', '.join(f'{p.direction} {native} {argument}'
                                 for p, native, argument in zip(refs, types, arguments))
            lines.append(f'    {qualifier}{kind} {base}_{depth}({common}, input _svx__ref_native_call invocation' +
                         (', ' + selected if selected else '') + ');')
            if depth == len(refs):
                actuals = ', '.join(arguments)
                lines.extend([f'      {receiver_type(target)} receiver;',
                              f'      {interface_type(target)} provider;',
                              '      if (invocation.has_fields) begin',
                              '        foreach (invocation.ref_ids[i]) if (invocation.ref_ids[i] == -1) begin',
                              '          if (!svx_inheritance_registry::objects.exists(invocation.field_owners[i]) ||',
                              '              !$cast(provider, svx_inheritance_registry::objects[invocation.field_owners[i]])) begin',
                              '            invocation.ok = 0; invocation.error = {invocation.method_id, ": field owner has no compatible Ref entry"}; return;',
                              '          end',
                              f'          provider.{binder_name(target)}(invocation, 0, invocation.field_owners[i], {actuals}); return;',
                              '        end', '      end',
                              '      if (!$cast(receiver, invocation.target)) begin',
                              '        invocation.ok = 0; invocation.error = {invocation.method_id, ": incompatible captured/root receiver"}; return;',
                              '      end',
                              f'      receiver.{receiver_method_name(target)}(invocation.request, invocation.ok, invocation.response, invocation.error, {actuals});'])
            else:
                parameter = refs[depth]
                call_prefix = prefix + (', ' + ', '.join(arguments) if arguments else '') + ', '

                def call(expression):
                    return f'{base}_{depth + 1}({call_prefix}{expression});'

                lines.extend([f'      _svx__typed_ref_slot#({types[depth]}) slot;',
                              f'      var {types[depth]} placeholder;',
                              '      svx_field_operation path;',
                              f'      if (invocation.ref_ids.size() != {len(refs)}) begin',
                              '        invocation.ok = 0; invocation.error = {invocation.method_id, ": wrong captured/root Ref argument count"}; return;',
                              '      end',
                              f'      if (invocation.ref_ids[{depth}] > 0) begin',
                              f'        if (!_svx__ref_slot_store::slots.exists(invocation.ref_ids[{depth}]) ||',
                              f'            !$cast(slot, _svx__ref_slot_store::slots[invocation.ref_ids[{depth}]])) begin',
                              f'          invocation.ok = 0; invocation.error = {{invocation.method_id, ".{parameter.name}: incompatible or retired native Ref slot"}}; return;',
                              '        end', f'        {call("slot.value")} return;', '      end',
                              f'      if (invocation.ref_ids[{depth}] == -1) begin {call("placeholder")} return; end'])
                if (_same_native_type(held, parameter.type_binding) and _same_handle(held.handle, parameter.handle)
                        and not (held.direction == 'const ref' and parameter.direction == 'ref')):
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
                            return ['invocation.ok = 0;', 'invocation.error = ' + json.dumps(
                                f'{source.canonical_id}.{root.name} -> {target.canonical_id}.{parameter.name}: {message}') + ';']

                        binding = moving[root_index](parameter, f'_svx__source_{root_index}', 'path', selected, failed)
                        if binding is not None:
                            lines.extend([f'        {-2 - root_index}: begin',
                                          *('          ' + line for line in binding), '        end'])
                            continue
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
                    if not choices:
                        continue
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
                                  f'            invocation.ok = 0; invocation.error = {{invocation.method_id, ".{parameter.name}: incompatible or out-of-range original-root Ref path"}};',
                                  '          end', '        end'])
                lines.extend(['        default: begin',
                              f'          invocation.ok = 0; invocation.error = {{invocation.method_id, ".{parameter.name}: incompatible captured/root Ref selector"}};',
                              '        end', '      endcase'])
            lines.extend([f'    {ending}', ''])
    return lines
