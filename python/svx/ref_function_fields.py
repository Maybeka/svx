"""Typed function entries for field captures and their originating receiver."""

import json
from dataclasses import replace


def controller_name(method):
    return method.ref_capture_id + '_controller'


def controller_type(method):
    from .ref_roots import receiver_types
    types = receiver_types(method)
    return ('svx_call_records_pkg::' + controller_name(method)
            + ('#(' + ', '.join(types) + ')' if types else ''))


def route_name(method):
    return method.ref_capture_id.replace('_svx__ref_capture_', '_svx__function_route_', 1)


def controller_factory(method):
    return route_name(method) + '_controller'


def emit_interfaces(method):
    from .ref_field_roots import entry_name
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    types = ', '.join(f'type T{i} = int' for i in range(len(refs)))
    actual_types = ', '.join(f'T{i}' for i in range(len(refs)))
    roots = ', '.join(f'{p.direction} T{i} _svx__source_{i}' for i, p in enumerate(refs))
    controller = controller_name(method)
    parameters = f'#({types})' if refs else ''
    actual_parameters = f'#({actual_types})' if refs else ''
    roots = roots + ', ' if roots else ''
    return [f'  interface class {controller}{parameters};',
            f'    pure virtual function void {route_name(method)}({roots}',
            '      input string slot, input svx_pkg::svx_field_operation operation,',
            '      input svx_pkg::_svx__ref_task_state state);', '  endclass', '',
            f'  interface class {method.ref_capture_id}{parameters};',
            f'    pure virtual function void {entry_name(method)}(',
            '      input string field_id, input svx_pkg::svx_field_operation operation,',
            f'      {roots}input svx_pkg::_svx__ref_task_state state,',
            f'      input {controller}{actual_parameters} controller);', '  endclass', '']


def emit_controller(method, root_call):
    from .ref_field_roots import root_formals
    from .ref_roots import root_routes
    formals, arguments = root_formals(method)
    formals = formals + ', ' if formals else ''
    arguments = arguments + ', ' if arguments else ''
    lines = [f'    virtual function void {route_name(method)}({formals}',
             '      input string slot, input svx_field_operation operation, input _svx__ref_task_state state);',
             '      case (slot)']
    if root_call:
        for route, helper in root_routes(method):
            lines.append(f'        {json.dumps(route)}: {helper}({arguments}operation, state.ok, state.reply, state.error);')
    body = [*lines, '        default: begin', '          state.ok = 0;',
            f'          state.error = {{{json.dumps(method.canonical_id + ": unknown original-root route ")}, slot}};',
            '        end', '      endcase', '    endfunction', '']
    if not method.is_static or not any(p.direction in {'ref', 'const ref'} for p in method.parameters):
        return body
    implementation = controller_name(method) + '_implementation'
    return [f'    class {implementation} implements {controller_type(method)};',
            *('  ' + line if line else '' for line in body), '    endclass', '',
            f'    static function {controller_type(method)} {controller_factory(method)}();',
            f'      {implementation} result = new();', '      return result;', '    endfunction', '']


def capture_route(method, arguments, held):
    from .ref_field_roots import interface_type, entry_name
    if method.ref_capture_id is None:
        return []
    lines = ['            if (_svx__inline.slot.len() >= 12 &&',
             '                _svx__inline.slot.substr(0, 11) == "_svx__field:") begin']
    if held:
        return [*lines, '              _svx__inline.ok = 0;',
                f'              _svx__inline.error = {json.dumps(method.canonical_id + ": another function capture is still active")};',
                '            end else begin']
    arguments = arguments + ', ' if arguments else ''
    has_roots = any(p.direction in {'ref', 'const ref'} for p in method.parameters)
    controller_check = ' || !$cast(controller, this)' if has_roots and not method.is_static else ''
    return [*lines, '              _svx__ref_field_owner owner;',
            f'              {interface_type(method)} provider;',
            f'              {controller_type(method)} controller;',
            '              string field_id;',
            '              if (_svx__operation.code != 7) begin',
            '                _svx__inline.ok = 0; _svx__inline.error = "function field capture requires a borrow operation";',
            '              end else if (!_svx__ref_task_pump::_svx__resolve_field(_svx__inline.slot, owner, field_id, _svx__inline.error)) begin',
            '                _svx__inline.ok = 0;',
            f'              end else if (!$cast(provider, owner){controller_check}) begin',
            '                _svx__inline.ok = 0;',
            f'                _svx__inline.error = {{{json.dumps(method.canonical_id + ": field owner lacks a function Ref entry: ")}, field_id}};',
            '              end else begin',
            *([f'                controller = {controller_factory(method)}();'] if has_roots and method.is_static else []),
            f'                provider.{entry_name(method)}(field_id, _svx__operation, {arguments}_svx__inline, controller);',
            '              end', '            end else begin']


def emit_provider(owners, generated_name, source):
    from .inheritance import Parameter, _codec_from_spec
    from .ref_field_roots import root_formals, entry_name
    from .ref_function_leases import emit_function_pump, pump_name
    from .ref_layout import has_moving_elements
    helpers, routes, types, seen = [], [], {}, set()
    formals, arguments = root_formals(source)
    formals = formals + ', ' if formals else ''
    arguments = arguments + ', ' if arguments else ''
    for owner in owners:
        for field in owner.fields:
            identity = owner.canonical_id + '.' + field.name
            if identity in seen or field.ref_layout_json is None:
                continue
            seen.add(identity)
            if not has_moving_elements(_codec_from_spec(field.type_binding.runtime_spec())):
                continue
            key = (field.type_binding, field.ref_layout_json, field.handle)
            if key not in types:
                helper = f'_svx__field_{generated_name}_{field.name}_{source.ref_capture_id}_function_slots'
                parameter = Parameter('value', field.type_binding, 'ref', field.handle,
                                      ref_layout_json=field.ref_layout_json)
                body = emit_function_pump(replace(source, is_static=True), root_call=True,
                                          field=(identity, parameter))
                helpers.extend(['', f'  class {helper};', *body, f'  endclass : {helper}', ''])
                types[key] = helper
            routes.append(f'        {json.dumps(identity)}: {types[key]}::{pump_name(source)}('
                          f'this.{field.name}, operation, {arguments}state, controller);')
    if not routes:
        return [], []
    entries = [f'    virtual function void {entry_name(source)}(',
               '      input string field_id, input svx_field_operation operation,',
               f'      {formals}input _svx__ref_task_state state, input {controller_type(source)} controller);',
               '      case (field_id)', *routes, '        default: begin',
               '          state.ok = 0; state.error = {field_id, ": function field borrowing is not generated"};',
               '        end', '      endcase', '    endfunction', '']
    return helpers, entries
