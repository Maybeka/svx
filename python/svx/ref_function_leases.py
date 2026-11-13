"""Keep a moving Ref actual in a synchronous SV function activation."""

import json
from dataclasses import replace

import svtypes

from .generated_names import sv_name_scope


def pump_name(method):
    return '_svx__function_pump_' + method.name


@sv_name_scope()
def emit_function_pump(method, *, root_call, field=None):
    from .inheritance import _collect_sv_ref_native_layout, _sv_parameters, _ref_access_name, _emit_sv_ref_access
    from .ref_roots import native_layout_member, root_routes
    from .ref_root_leases import emit_root_lease_call
    from .ref_function_fields import controller_type, route_name, capture_route, emit_controller
    from .ref_layout import has_moving_elements
    from .inheritance import _codec_from_spec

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
            helpers.extend(_emit_sv_ref_access(method, parameter))
    captures = ((field[1],) if field is not None else tuple(
        parameter for parameter in refs
        if has_moving_elements(_codec_from_spec(parameter.type_binding.runtime_spec()))))
    for parameter in captures:
        layout_method = replace(method, canonical_id=field[0] + '@' + method.canonical_id) if field else method
        accessors, nodes, select = _collect_sv_ref_native_layout(layout_method, parameter, field_mode=field is not None)
        helpers.extend(accessors)
        layouts[parameter.name] = nodes, select
    controller_formal = (f', input {controller_type(method)} _svx__controller' if field else '')
    controller_actual = ', _svx__controller' if field else ''

    def loop(name, held=None):
        held_formal = held[4]('value') + ', ' if held is not None else ''
        lines = [f'    {qualifier}function void {name}({held_formal}{formal_prefix}input _svx__ref_task_state _svx__inline{controller_formal});',
                 '      byte unsigned _svx__bytes[$];',
                 '      svx_field_operation _svx__operation;',
                 '      _svx__ref_native_call _svx__invocation;']
        if held is not None:
            lines.extend(['      longint unsigned _svx__identity;',
                          '      if (_svx__inline.next_function_id == 0) begin',
                          '        _svx__inline.ok = 0; _svx__inline.error = "function Ref identities exhausted"; return;',
                          '      end',
                          '      _svx__identity = _svx__inline.next_function_id++;',
                          '      _svx__inline.reply = _svx__inline.leases._svx__token_payload(_svx__identity);'])
        lines.extend(['      forever begin',
                      '        _svx__inline.response = svx_ref_step(_svx__inline.frame, _svx__inline.reply,',
                      '          _svx__inline.done, _svx__inline.slot, _svx__inline.ok, _svx__inline.error);',
                      '        _svx__inline.reply = null;',
                      '        if (!_svx__inline.ok || _svx__inline.done) return;',
                      '        svx_payload_to_byte_queue(_svx__inline.response, _svx__bytes);',
                      '        svx_payload_destroy(_svx__inline.response); _svx__inline.response = null;',
                      '        if (!svx_field_operation_unpack(_svx__bytes, _svx__operation, _svx__inline.error)) begin',
                      '          _svx__inline.ok = 0; return;', '        end'])
        if held is not None:
            lines.extend(['        if (_svx__inline.slot == $sformatf("_svx__lease:%0d", _svx__identity)) begin',
                          '          if (_svx__operation.code == 8) begin',
                          '            _svx__bytes.delete();',
                          '            _svx__inline.reply = svx_payload_from_byte_queue(_svx__bytes, "svx-ref-control", "", "");',
                          '            return;',
                          '          end else if (_svx__operation.code == 9) begin',
                          '            _svx__ref_decode_call(_svx__operation, _svx__invocation, _svx__inline.ok, _svx__inline.error);',
                          '            if (!_svx__inline.ok) return;',
                          f'            {name}_invoke(value, {argument_prefix}_svx__invocation);',
                          '            _svx__inline.ok = _svx__invocation.ok;',
                          '            _svx__inline.reply = _svx__invocation.response;',
                          '            _svx__inline.error = _svx__invocation.error;',
                          '          end else if (_svx__operation.code == 7) begin',
                          f'            _svx__inline.ok = 0; _svx__inline.error = {json.dumps(method.canonical_id + ": nested function captures are not connected yet")};',
                          '          end else begin',
                          f'            _svx__inline.reply = {held[3]}(value, _svx__operation, _svx__inline.ok, _svx__inline.error);',
                          '          end',
                          '          if (!_svx__inline.ok) return;', '          continue;', '        end'])
        lines.append('        case (_svx__inline.slot)')
        if root_call:
            for route, helper in root_routes(method):
                call = (f'_svx__controller.{route_name(method)}({argument_prefix}_svx__inline.slot, _svx__operation, _svx__inline);'
                        if field else f'{helper}({argument_prefix}_svx__operation, '
                        '_svx__inline.ok, _svx__inline.reply, _svx__inline.error);')
                lines.append(f'          {json.dumps(route)}: {call}')
        for index, parameter in enumerate(refs):
            lines.extend([f'          {json.dumps(parameter.name)}: begin',
                          '            if (_svx__operation.code == 7) begin'])
            if held is not None:
                lines.extend(['              _svx__inline.ok = 0;',
                              f'              _svx__inline.error = {json.dumps(method.canonical_id + "." + parameter.name + ": another function capture is still active")};'])
            elif parameter.name not in layouts:
                lines.extend(['              _svx__inline.ok = 0;',
                              f'              _svx__inline.error = {json.dumps(method.canonical_id + "." + parameter.name + ": fixed Ref paths do not require moving captures")};'])
            else:
                _, select = layouts[parameter.name]

                def selected(info, expression):
                    return [f'{info[2]}({expression}, {argument_prefix}_svx__inline{controller_actual});']

                def failed(message):
                    return ['_svx__inline.ok = 0;', '_svx__inline.error = ' +
                            json.dumps(f'{method.canonical_id}.{parameter.name}: {message}') + ';']

                lines.extend('              ' + line for line in select(
                    (), roots[index].name, 0, '_svx__operation', selected, failed))
            lines.extend(['            end else begin',
                          f'              _svx__inline.reply = {_ref_access_name(method, parameter)}({roots[index].name}, '
                          '_svx__operation, _svx__inline.ok, _svx__inline.error);',
                          '            end', '          end'])
        field_route = capture_route(method, arguments, held is not None)
        lines.extend(['          default: begin', *field_route, '            _svx__inline.ok = 0;',
                      f'            _svx__inline.error = {{{json.dumps(method.canonical_id + ": unknown function Ref slot ")}, _svx__inline.slot}};',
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
            held = native_layout_member(parameter, native, codec)
            helpers.extend(emit_root_lease_call(method, held, declare('_svx__held'), holder + '_invoke'))
            helpers.extend(loop(holder, node))
    return helpers
