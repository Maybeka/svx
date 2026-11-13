"""Typed field-capture entries that retain an originating callback's roots."""

from dataclasses import replace


def entry_name(method):
    return method.ref_capture_id.replace('_svx__ref_capture_', '_svx__capture_roots_', 1)


def interface_type(method):
    from .ref_roots import receiver_types
    types = receiver_types(method)
    return ('svx_call_records_pkg::' + method.ref_capture_id
            + ('#(' + ', '.join(types) + ')' if types else ''))


def emit_interfaces(methods):
    lines = []
    for method in sorted(methods, key=lambda item: item.ref_capture_id):
        if method.timing == 'function':
            from .ref_function_fields import emit_interfaces as emit_function_interfaces
            lines.extend(emit_function_interfaces(method))
            continue
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        types = ', '.join(f'type T{i} = int' for i in range(len(refs)))
        formals = ', '.join(f'{p.direction} T{i} _svx__source_{i}' for i, p in enumerate(refs))
        lines.extend([f'  interface class {method.ref_capture_id}#({types});',
                      f'    pure virtual task {entry_name(method)}(',
                      '      input string field_id, input svx_pkg::svx_field_operation operation,',
                      '      input svx_pkg::_svx__ref_service_endpoint endpoint,',
                      '      input svx_pkg::_svx__ref_service_leases leases, ' + formals + ');',
                      '  endclass', ''])
    return lines


def root_formals(method):
    from .inheritance import _sv_parameters
    roots = tuple(replace(p, name=f'_svx__source_{i}') for i, p in enumerate(
        p for p in method.parameters if p.direction in {'ref', 'const ref'}))
    return _sv_parameters(replace(method, parameters=roots)), ', '.join(p.name for p in roots)


def emit_providers(owners, generated_name):
    from .inheritance import _emit_sv_field_ref_helpers

    sources = {source.ref_capture_id: source for owner in owners for source in owner.ref_callback_sources}
    helpers, entries, interfaces = [], [], []
    for source in sorted(sources.values(), key=lambda item: item.ref_capture_id):
        if source.timing == 'function':
            from .ref_function_fields import emit_provider
            body, capture = emit_provider(owners, generated_name, source)
        else:
            body, capture = _emit_sv_field_ref_helpers(owners, generated_name, callback_source=source)
        if capture:
            helpers.extend(body)
            entries.extend(capture)
            interfaces.append(interface_type(source))
    return helpers, entries, tuple(interfaces)
