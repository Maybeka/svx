"""Invoke native Ref entries on the actual retained by a moving-slot holder."""

import json


def supports_lease_call(method):
    from .ref_roots import has_typed_target

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    return bool(refs) and has_typed_target(method) and method.ref_receiver_id is not None


def emit_lease_calls(method, core_name, native_types):
    from .ref_roots import _same_native_type

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    groups = []
    for index, parameter in enumerate(refs):
        for group in groups:
            first = refs[group[0]]
            if _same_native_type(parameter.type_binding, first.type_binding) and parameter.handle == first.handle:
                group.append(index)
                break
        else:
            groups.append([index])
    lines = []
    for ordinal, group in enumerate(groups):
        lines.extend(_emit_adapter(method, core_name + f'_lease_call_{ordinal}', native_types, group))
    lines.extend([f'    class {core_name}_lease_factory extends _svx__ref_native_factory;',
                  '      virtual function _svx__ref_native_call create(svx_dispatchable receiver, int held_index);',
                  '        case (held_index)'])
    for ordinal, group in enumerate(groups):
        lines.extend(['          ' + ', '.join(map(str, group)) + ': begin',
                      f'            {core_name}_lease_call_{ordinal} invocation = new();',
                      '            bit compatible;',
                      f'            invocation.method_id = {json.dumps(method.canonical_id)};',
                      '            invocation.target = receiver;',
                      '            compatible = $cast(invocation.receiver, receiver);',
                      '            return invocation;', '          end'])
    return [*lines, '          default: return null;', '        endcase', '      endfunction', '    endclass']


def _emit_adapter(method, call, native_types, held_indices):
    from .ref_roots import receiver_type, receiver_method_name
    from .ref_fields import interface_type, binder_name

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    native_type = native_types[held_indices[0]]
    modes = tuple(readonly for readonly, direction in ((False, 'ref'), (True, 'const ref'))
                  if any(refs[i].direction == direction for i in held_indices))
    interfaces = ['_svx__const_ref_value_call' if readonly else '_svx__ref_value_call' for readonly in modes]
    lines = [f'    class {call} extends _svx__ref_native_call implements ' +
             ', '.join(f'{interface}#({native_type})' for interface in interfaces) + ';',
             f'      {receiver_type(method)} receiver;']
    lines.extend(f'      _svx__typed_ref_slot#({native_types[i]}) _svx__slot_{i};' for i in range(len(refs)))
    lines.extend(f'      {native_types[i]} _svx__placeholder_{i};' for i in range(len(refs)))
    first_mode = modes[0]
    first_entry = '_svx__run_const' if first_mode else '_svx__run'
    first_stage = '_svx__bind_const_0' if first_mode else '_svx__bind_0'
    lines.extend(['      virtual task _svx__start();', f'        {native_type} value;',
                  '        if (!_svx__without_held_actual()) return;',
                  f'        {first_entry}(value);', '      endtask'])
    if method.timing == 'function':
        first_prepare = '_svx__prepare_const' if first_mode else '_svx__prepare'
        lines.extend(['      virtual function void _svx__start_function();', f'        {native_type} value;',
                      f'        if (!_svx__without_held_actual() || !{first_prepare}()) return;',
                      f'        {first_stage}(value);', '      endfunction'])
    for readonly in modes:
        entry = '_svx__run_const' if readonly else '_svx__run'
        direction = 'const ref' if readonly else 'ref'
        stage = '_svx__bind_const_' if readonly else '_svx__bind_'
        prepare = '_svx__prepare_const' if readonly else '_svx__prepare'
        lines.extend([f'      virtual task {entry}({direction} {native_type} value);',
                      f'        if (!{prepare}()) return;', f'        {stage}0(value);', '      endtask',
                      f'      function bit {prepare}();',
                      '        if (_svx__has_roots()) begin',
                      '          ok = 0; error = {method_id, ": original Ref roots require their owning callback holder"}; return 0;',
                      '        end',
                      f'        if (receiver == null || ref_ids.size() != {len(refs)}) begin',
                      '          ok = 0; error = {method_id, ": incompatible receiver or captured Ref argument count"}; return 0;',
                      '        end'])
        for index, parameter in enumerate(refs):
            if index not in held_indices or readonly and parameter.direction == 'ref':
                lines.extend([f'        if (ref_ids[{index}] == 0) begin',
                              f'          ok = 0; error = {{method_id, ".{parameter.name}: captured Ref type or const permission does not match"}}; return 0;',
                              '        end'])
            lines.extend([f'        if (ref_ids[{index}] > 0 &&',
                          f'            (!_svx__ref_slot_store::slots.exists(ref_ids[{index}]) ||',
                          f'             !$cast(_svx__slot_{index}, _svx__ref_slot_store::slots[ref_ids[{index}]]))) begin',
                          f'          ok = 0; error = {{method_id, ".{parameter.name}: incompatible or retired native Ref slot"}}; return 0;',
                          '        end'])
        lines.extend(['        return 1;', '      endfunction'])
        # Each stage selects one real lvalue, not a value snapshot or a product
        # of all held/local argument combinations.
        for depth in range(len(refs) + 1):
            selected = ', '.join(f'{p.direction} {native_types[i]} _svx__arg_{i}' for i, p in enumerate(refs[:depth]))
            arguments = ', '.join(f'_svx__arg_{i}' for i in range(depth))
            kind = 'function void' if method.timing == 'function' else 'task'
            ending = 'endfunction' if method.timing == 'function' else 'endtask'
            lines.append(f'      {kind} {stage}{depth}({direction} {native_type} value' +
                         (', ' + selected if selected else '') + ');')
            if depth == len(refs):
                lines.extend([f'        {interface_type(method)} provider;',
                              '        if (has_fields) begin',
                              '          foreach (ref_ids[i]) if (ref_ids[i] < 0) begin',
                              '            if (!svx_inheritance_registry::objects.exists(field_owners[i]) ||',
                              '                !$cast(provider, svx_inheritance_registry::objects[field_owners[i]])) begin',
                              '              ok = 0; error = $sformatf("%s: field owner %0d has no compatible Ref binding entry", method_id, field_owners[i]); return;',
                              '            end',
                              f'            provider.{binder_name(method)}(this, 0, field_owners[i], {arguments}); return;',
                              '          end', '        end',
                              f'        receiver.{receiver_method_name(method)}(request, ok, response, error, {arguments});'])
            else:
                previous = 'value, ' + (arguments + ', ' if arguments else '')
                lines.append(f'        if (ref_ids[{depth}] < 0) {stage}{depth + 1}({previous}_svx__placeholder_{depth});')
                if depth in held_indices and (not readonly or refs[depth].direction == 'const ref'):
                    lines.extend([f'        else if (ref_ids[{depth}] == 0) {stage}{depth + 1}({previous}value);',
                                  f'        else {stage}{depth + 1}({previous}_svx__slot_{depth}.value);'])
                else:
                    lines.append(f'        else {stage}{depth + 1}({previous}_svx__slot_{depth}.value);')
            lines.append(f'      {ending}')
    return [*lines, '    endclass']


def holder_declarations(declaration):
    native = declaration.removeprefix('const ref ').removeprefix('ref ')
    return [f'      typedef {native};',
            '      _svx__ref_value_call#(_svx__held_type) _svx__writer;',
            '      _svx__const_ref_value_call#(_svx__held_type) _svx__reader;']


def holder_call(readonly, *, root_call=None):
    lines = ['        if (request.native_call != null) begin']
    if root_call:
        lines.extend(['          if (request.native_call._svx__has_roots())',
                      f'            {root_call};', '          else'])
    if not readonly:
        lines.extend(['          if ($cast(_svx__writer, request.native_call))',
                      '            _svx__writer._svx__run(value);',
                      '          else if ($cast(_svx__reader, request.native_call))',
                      '            _svx__reader._svx__run_const(value);'])
    else:
        lines.extend(['          if ($cast(_svx__reader, request.native_call))',
                      '            _svx__reader._svx__run_const(value);'])
    return [*lines, '          else begin',
            '            request.native_call.ok = 0;',
            '            request.native_call.error = {request.native_call.method_id, ": incompatible or read-only captured Ref slot"};',
            '          end',
            '          _svx__endpoint._svx__complete(request.native_call.ok, request.native_call.response, request.native_call.error);',
            '        end else']
