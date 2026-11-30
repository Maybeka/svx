"""Keep a moving Ref actual in a synchronous SV function activation."""

import json
from dataclasses import replace

import svtypes

from .generated_names import sv_name_scope


def pump_name(method):
    from .ref_generation import shared_function_pump
    return shared_function_pump(method) or '_svx__function_pump_' + method.name


@sv_name_scope()
def emit_function_pump(method, *, root_call, field=None, shared_leases=None, lease_owner=None, lease_definitions=None,
                       field_label=None):
    from .inheritance import _collect_sv_ref_native_layout, _sv_parameters, _ref_access_name, _emit_sv_ref_access, _ref_access_context, _emit_sv_ref_typed_access, _has_sv_function_borrow_layout
    from .ref_roots import has_native_self, native_layout_member, root_slots, root_calls
    from .ref_root_leases import LeaseCall, emit_root_lease_call
    from .ref_function_fields import controller_type, route_name, capture_route, emit_controller
    from .ref_layout import has_moving_elements
    from .inheritance import _codec_from_spec
    from .ref_generation import route_cache, shared_function_pump

    common = shared_function_pump(method) if field is None else None
    fixed_state = common is not None and not _has_sv_function_borrow_layout(method)
    state_formal = ('ref _svx__ref_function_state' if fixed_state else 'input _svx__ref_task_state')
    session = '_svx__ref_function' if fixed_state else '_svx__ref_lease'
    # Only definitions are shared; every invocation retains its own real refs and state.
    dynamic_origin = bool(common) or field is not None and method.ref_controller_id is not None
    origin = '_svx__inline._svx__source_method' if dynamic_origin else json.dumps(method.canonical_id)

    def diagnostic(suffix):
        return ('{' + origin + ', ' + json.dumps(suffix) + '}' if dynamic_origin else
                json.dumps(method.canonical_id + suffix))

    if common is not None:
        emitted = route_cache('function_pump_bodies')
        key = common, root_call
        if key in emitted:
            return emit_controller(method, root_call) if method.ref_capture_id is not None else []
        emitted.add(key)

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    roots = tuple(replace(p, name=f'_svx__source_{i}') for i, p in enumerate(refs))
    formals = _sv_parameters(replace(method, parameters=roots))
    arguments = ', '.join(p.name for p in roots)
    formal_prefix = formals + ', ' if formals else ''
    argument_prefix = arguments + ', ' if arguments else ''
    qualifier = 'static ' if method.is_static else ''
    helpers, layouts = [], {}
    if field is not None:
        for parameter in refs:
            if dynamic_origin:
                declaration = _sv_parameters(replace(method, parameters=(replace(parameter, name='value', sv_default=None),)))
                helpers.extend(_emit_sv_ref_typed_access(method, _ref_access_name(method, parameter), declaration,
                    _codec_from_spec(parameter.type_binding.runtime_spec()), method.canonical_id + '.' + parameter.name,
                    readonly=parameter.direction == 'const ref', handle=parameter.handle,
                    native_layout=json.loads(parameter.ref_layout_json) if parameter.ref_layout_json else None,
                    source_context=True))
            else:
                helpers.extend(_emit_sv_ref_access(method, parameter))

    def root_context(parameter):
        context = _ref_access_context(method, parameter)
        if dynamic_origin and (field is not None or context):
            return ', {' + origin + ', ' + json.dumps('.' + parameter.name) + '}'
        return context
    captures = ((field[1],) if field is not None else tuple(
        parameter for parameter in refs
        if has_moving_elements(_codec_from_spec(parameter.type_binding.runtime_spec()))))
    for parameter in captures:
        layout_method = replace(method, canonical_id=field[0] + '@' + method.canonical_id) if field else method
        layout_origin = ('{_svx__field_context, "@", ' + origin + '}' if field is not None else
                         origin if dynamic_origin else None)
        accessors, nodes, select = _collect_sv_ref_native_layout(layout_method, parameter, field_mode=field is not None,
                                                               source_expression=layout_origin,
                                                               accessor_pool=lease_definitions if field else None,
                                                               accessor_scope=field[0] if field else None,
                                                               accessor_label=field_label)
        helpers.extend(accessors)
        layouts[parameter.name] = nodes, select
    controller_formal = (f', input {controller_type(method)} _svx__controller' if field else '')
    controller_actual = ', _svx__controller' if field else ''
    if field is not None:
        controller_formal += ', input string _svx__field_context'
        controller_actual += ', _svx__field_context'
    invocations, invocation_bodies = {}, {}
    for parameter in captures:
        nodes, _ = layouts[parameter.name]
        for node in nodes.values():
            native, codec, holder, _, declare = node[:5]
            held = native_layout_member(parameter, native, codec)
            declaration = declare('_svx__held')
            invoke = holder + '_invoke'
            key = None
            if field is not None and shared_leases is not None and lease_owner is not None:
                targets = method.ref_native_candidates or (method, *method.ref_native_methods)
                candidate = (refs, held, declaration, parameter.type_binding,
                    parameter.ref_layout_json, parameter.handle,
                    tuple((target.canonical_id, target.ref_receiver_id, target.ref_native_receiver,
                           target.timing, target.is_static) for target in targets))
                try:
                    hash(candidate)
                except TypeError:
                    pass
                else:
                    key = candidate
            if field is not None and lease_definitions is not None:
                entry = lease_definitions.bind(method, held, declaration, invoke,
                    source_context='_svx__source_context' if dynamic_origin or key is not None else None)
                invocation_bodies[holder] = entry.lines
                context = origin if dynamic_origin or key is not None else entry.context
                invocations[holder] = entry, context
                continue
            if key is None:
                entry = emit_root_lease_call(method, held, declaration, invoke,
                                            source_context='_svx__source_context' if dynamic_origin else None)
                invocation_bodies[holder] = entry.lines
                invocations[holder] = entry, origin if dynamic_origin else entry.context
            else:
                invocation_bodies[holder] = []
                if key not in shared_leases:
                    entry = emit_root_lease_call(method, held, declaration, invoke,
                                                 source_context='_svx__source_context')
                    invocation_bodies[holder] = entry.lines
                    shared_leases[key] = LeaseCall([], lease_owner + '::' + entry.name, entry.context,
                                                   root_indices=entry.root_indices)
                invocations[holder] = shared_leases[key], origin

    root_cases = None
    normalize_self = bool(common) and root_call and has_native_self(method)
    root_forward = []
    if root_call and field is not None and root_slots(method):
        root_forward = [
            '        if (_svx__inline.slot == "_svx__invoke" ||',
            '            (_svx__inline.slot.len() >= 13 && _svx__inline.slot.substr(0, 12) == "_svx__invoke:")) begin',
            f'          _svx__controller.{route_name(method)}({argument_prefix}_svx__inline.slot, _svx__operation, _svx__inline);',
            '          if (!_svx__inline.ok) return;',
            '          continue;',
            '        end',
        ]

    def loop(name, held=None):
        nonlocal root_cases
        held_formal = held[4]('value') + ', ' if held is not None else ''
        lines = [f'    {qualifier}function void {name}({held_formal}{formal_prefix}{state_formal} _svx__inline{controller_formal});',
                 *(['      byte unsigned _svx__bytes[$];'] if held is not None else []),
                 '      svx_field_operation _svx__operation;',
                 '      _svx__ref_native_call _svx__invocation;']
        if normalize_self:
            lines.append('      string _svx__root_slot;')
        if held is not None:
            lines.extend(['      longint unsigned _svx__identity;',
                          '      if (_svx__inline.next_function_id == 0) begin',
                          '        _svx__inline.ok = 0; _svx__inline.error = "function Ref identities exhausted"; return;',
                          '      end',
                          '      _svx__identity = _svx__inline.next_function_id++;',
                          '      _svx__inline.reply = _svx__inline.leases._svx__token_payload(_svx__identity);'])
        lines.append(f'      while ({session}::next_function(_svx__inline, _svx__operation)) begin')
        if held is not None:
            entry, context_argument = invocations[name]
            lines.extend(['        if (_svx__inline.slot == $sformatf("_svx__lease:%0d", _svx__identity)) begin',
                          '          if (_svx__operation.code == 8) begin',
                          '            _svx__bytes.delete();',
                          '            _svx__inline.reply = svx_payload_from_byte_queue(_svx__bytes, "svx-ref-control", "", "");',
                          '            return;',
                          '          end else if (_svx__operation.code == 9) begin',
                          '            _svx__ref_decode_call(_svx__operation, _svx__invocation, _svx__inline.ok, _svx__inline.error);',
                          '            if (!_svx__inline.ok) return;',
                          '            ' + entry.invoke('value', tuple(p.name for p in roots), '_svx__invocation',
                                                       context=context_argument) + ';',
                          '            _svx__inline.ok = _svx__invocation.ok;',
                          '            _svx__inline.reply = _svx__invocation.response;',
                          '            _svx__inline.error = _svx__invocation.error;',
                          '          end else if (_svx__operation.code == 7) begin',
                          f'            _svx__inline.ok = 0; _svx__inline.error = {diagnostic(": nested function captures are not connected yet")};',
                          '          end else begin',
                          f'            _svx__inline.reply = {held[3]}(value, _svx__operation, _svx__inline.ok, _svx__inline.error{held[8]});',
                          '          end',
                          '          if (!_svx__inline.ok) return;', '          continue;', '        end'])
        lines.extend(root_forward)
        if normalize_self:
            # The own alias depends on this invocation, not the representative source.
            lines.extend(['        if (_svx__inline.slot == "_svx__invoke")',
                          f'          _svx__root_slot = {{"_svx__invoke:", {origin}}};',
                          f'        else if (_svx__inline.slot == {{"_svx__invoke:", {origin}}}) begin',
                          '          _svx__inline.ok = 0;',
                          f'          _svx__inline.error = {{{origin}, ": unknown function Ref slot ", _svx__inline.slot}};',
                          '          return;', '        end else _svx__root_slot = _svx__inline.slot;',
                          '        case (_svx__root_slot)'])
        else:
            lines.append('        case (_svx__inline.slot)')
        if root_call and field is None and root_cases is None:
            root_cases = [f'          {json.dumps(route + ":" + method.canonical_id if normalize_self and route == "_svx__invoke" else route)}: {helper}(' +
                          ', '.join((*actuals, '_svx__operation', '_svx__inline.ok',
                                     '_svx__inline.reply', '_svx__inline.error')) + ');'
                          for route, helper, actuals in root_calls(method, tuple(p.name for p in roots))]
        if root_cases:
            lines.extend(root_cases)
        for index, parameter in enumerate(refs):
            lines.extend([f'          {json.dumps(parameter.name)}: begin',
                          '            if (_svx__operation.code == 7) begin'])
            if held is not None:
                lines.extend(['              _svx__inline.ok = 0;',
                              f'              _svx__inline.error = {diagnostic("." + parameter.name + ": another function capture is still active")};'])
            elif parameter.name not in layouts:
                lines.extend(['              _svx__inline.ok = 0;',
                              f'              _svx__inline.error = {diagnostic("." + parameter.name + ": fixed Ref paths do not require moving captures")};'])
            else:
                _, select = layouts[parameter.name]

                def selected(info, expression):
                    return [f'{info[2]}({expression}, {argument_prefix}_svx__inline{controller_actual});']

                def failed(message):
                    return ['_svx__inline.ok = 0;', '_svx__inline.error = ' +
                            diagnostic(f'.{parameter.name}: {message}') + ';']

                lines.extend('              ' + line for line in select(
                    (), roots[index].name, 0, '_svx__operation', selected, failed))
            lines.extend(['            end else begin',
                          f'              _svx__inline.reply = {_ref_access_name(method, parameter)}({roots[index].name}, '
                          f'_svx__operation, _svx__inline.ok, _svx__inline.error{root_context(parameter)});',
                          '            end', '          end'])
        field_route = capture_route(method, arguments, held is not None,
                                    source_expression=origin if dynamic_origin else None)
        lines.extend(['          default: begin', *field_route, '            _svx__inline.ok = 0;',
                      f'            _svx__inline.error = {{{diagnostic(": unknown function Ref slot ")}, _svx__inline.slot}};',
                      *(['            end'] if field_route else []),
                      '          end', '        endcase', '        if (!_svx__inline.ok) return;',
                      '      end', '    endfunction', ''])
        return lines

    if field is None:
        helpers.extend(loop(pump_name(method)))
        if method.ref_capture_id is not None:
            helpers.extend(emit_controller(method, root_call))
    else:
        _, parameter = field
        _, select = layouts[parameter.name]

        def selected(info, expression):
            return [f'{info[2]}({expression}, {argument_prefix}_svx__inline{controller_actual});']

        def failed(message):
            return ['_svx__inline.ok = 0;', '_svx__inline.error = ' + json.dumps(field[0] + ': ' + message) + ';']

        helpers.extend([f'    static function void {pump_name(method)}({layouts[parameter.name][0][()][4]("value")},',
                        f'      input svx_field_operation operation, {formal_prefix}',
                        f'      input _svx__ref_task_state _svx__inline{controller_formal});',
                        *('      ' + line for line in select((), 'value', 0, 'operation', selected, failed)),
                        '    endfunction', ''])
    for parameter in captures:
        nodes, _ = layouts[parameter.name]
        for node in nodes.values():
            native, codec, holder, _, declare = node[:5]
            helpers.extend(invocation_bodies[holder])
            helpers.extend(loop(holder, node))
    return helpers
