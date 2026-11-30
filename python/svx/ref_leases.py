"""Invoke native Ref entries on the actual retained by a moving-slot holder."""

import json


def supports_lease_call(method):
    from .ref_roots import has_typed_target

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    return bool(refs) and has_typed_target(method) and method.ref_receiver_id is not None


def _groups(refs):
    from .ref_roots import _same_native_type
    groups = []
    for index, parameter in enumerate(refs):
        for group in groups:
            first = refs[group[0]]
            if _same_native_type(parameter.type_binding, first.type_binding) and parameter.handle == first.handle:
                group.append(index)
                break
        else:
            groups.append([index])
    return groups


def _binding_profile(method, held_indices, suffix, shared_base=False, prepared=False, local=False):
    return (method.timing, tuple(p.direction for p in method.parameters
                                if p.direction in {'ref', 'const ref'}), tuple(held_indices), suffix, shared_base, prepared, local)


def _local_profile(method, groups):
    return method.timing, _preparation_profile(method, groups)


def _local_binding_plans(methods):
    from collections import Counter

    counts, shapes = Counter(), {}
    for method in methods:
        if not supports_lease_call(method):
            continue
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        groups = _groups(refs)
        if len(groups) < 2:
            continue
        profile = _local_profile(method, groups)
        counts[profile] += 1
        shapes.setdefault(profile, (refs, groups))
    plans = set()
    for profile, (refs, groups) in shapes.items():
        suffix = sorted(group[-1] for group in groups)[1] + 1 if len(groups) > 2 else len(refs)
        # Compare structural source costs, counting the per-method cold chain.
        # The old prefix estimate is conservative when both permission modes exist.
        old = sum(4 * max(suffix, group[-1] + 1) + len(group) for group in groups)
        new = sum(5 * len(group) * len({refs[i].direction for i in group}) + 4 for group in groups)
        extra_tail = 4 * suffix * counts[profile]
        if old > new + extra_tail:
            plans.add(profile)
    return plans


def _preparation_profile(method, groups):
    return (tuple(p.direction for p in method.parameters if p.direction in {'ref', 'const ref'}),
            tuple(tuple(group) for group in groups))


def _preparation_templates(methods, cache):
    from collections import Counter
    from .generated_names import name_for

    counts, examples = Counter(), {}
    for method in methods:
        if not supports_lease_call(method):
            continue
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        if len(refs) < 2:
            continue
        groups = _groups(refs)
        profile = _preparation_profile(method, groups)
        counts[profile] += 1
        examples.setdefault(profile, (method, refs, groups))
    templates, lines = {}, []
    for profile, count in counts.items():
        if count < 2:
            continue
        method, refs, groups = examples[profile]
        name = name_for(('ref_preparation_template', profile), lambda: 'ref_slots_' + method.name)
        templates[profile] = name
        types = tuple(f'T{i}' for i in range(len(refs)))
        lines.extend([f'  virtual class {name}#(' + ', '.join('type ' + t for t in types) + ') extends svx_pkg::_svx__ref_native_call;',
                      *(line[2:] for line in _slot_members(types, sdk='svx_pkg::')),
                      '    int _svx__failed_argument;',
                      '    function bit _svx__prepare_native(input bit compatible, input int _svx__held_group, input bit _svx__readonly);',
                      *(line[2:] for line in _validation_body(method, types, _group_denials(refs, groups),
                                                             compatible='compatible', indexed_errors=True, sdk='svx_pkg::')),
                      '    endfunction', '  endclass', ''])
    cache['ref_preparation_templates'] = templates
    return lines


def _group_denials(refs, groups):
    group_ids = {index: ordinal for ordinal, group in enumerate(groups) for index in group}
    return tuple(f'(_svx__held_group != {group_ids[index]}' +
                 (' || _svx__readonly' if parameter.direction == 'ref' else '') +
                 f') && ref_ids[{index}] == 0' for index, parameter in enumerate(refs))


def emit_binding_templates(methods):
    """Share source with typed mixins; keep state and nonvirtual calls inherited."""
    from collections import Counter
    from .generated_names import name_for, type_declaration_cache

    cache = type_declaration_cache()
    if cache is None:
        return []
    methods = tuple(methods)
    preparation = _preparation_templates(methods, cache)
    cache['ref_local_bindings'] = _local_binding_plans(methods)
    counts, examples = Counter(), {}
    for method in methods:
        if not supports_lease_call(method):
            continue
        refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
        if len(refs) == 1:
            continue  # The SDK owns the complete single-Ref binding shape.
        groups = _groups(refs)
        prepared = _preparation_profile(method, groups) in cache['ref_preparation_templates']
        local = _local_profile(method, groups) in cache['ref_local_bindings']
        suffix = sorted(group[-1] for group in groups)[1] + 1 if len(groups) > 2 else len(refs)
        for group in groups:
            start = len(refs) if local else max(suffix, group[-1] + 1)
            start = start if start < len(refs) else None
            profile = _binding_profile(method, group, start, len(groups) > 1, prepared, local)
            counts[profile] += 1
            examples.setdefault(profile, (method, group, start))
    templates, lines = {}, preparation
    for profile, count in counts.items():
        if count < 2:
            continue
        method, group, suffix = examples[profile]
        name = name_for(('ref_binding_template', profile), lambda: 'ref_bind_' + method.name)
        templates[profile] = name
        types = tuple(f'T{i}' for i in range(len(profile[1])))
        formals = ', '.join(('type B', *(f'type {native}' for native in types)))
        if profile[4]:
            formals += ', int HeldGroup = 0'
        lines.append(f'  virtual class {name}#({formals}) extends B;')
        lines.extend(line[2:] for line in _adapter_entries(
            method, types, group, held_group='HeldGroup' if profile[4] else None, prepared=profile[5]))
        for readonly in (False, True):
            direction = 'const ref' if readonly else 'ref'
            if not any(profile[1][index] == direction for index in group):
                continue
            emitter = _held_binding_stages if profile[6] else _binding_stages
            lines.extend(line[2:] for line in emitter(method, types, group, readonly, suffix=suffix))
        if profile[6]:
            lines.extend(line[2:] for line in _held_binding_ready(method, types, group))
        lines.extend(['  endclass', ''])
    cache['ref_binding_templates'] = templates
    return lines


def emit_lease_calls(method, core_name, native_types):
    from .ref_fields import bound_interface, emit_bound_entry
    capability = bound_interface(method, native_types)
    implements = ' implements ' + capability if capability is not None else ''
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    single = len(refs) == 1
    groups = _groups(refs)
    lines = []
    shared_base = core_name + '_lease_call' if len(groups) > 1 else None
    state_base = shared_base
    from .generated_names import type_declaration_cache
    cache = type_declaration_cache()
    local = cache is not None and _local_profile(method, groups) in cache.get('ref_local_bindings', ())
    preparation = (cache.get('ref_preparation_templates', {}).get(_preparation_profile(method, groups))
                   if cache is not None and not single else None)
    parent = ('svx_call_records_pkg::' + preparation + '#(' + ', '.join(native_types) + ')'
              if preparation is not None else '_svx__ref_native_call')

    def state_members():
        if single or preparation is not None:
            from .ref_roots import receiver_type
            return [f'      {receiver_type(method)} receiver;']
        return _state_members(method, native_types)

    def prepare(name, formals, denials):
        if preparation is None:
            return _emit_prepare(method, name, formals, denials, native_types)
        return ['      function void _svx__binding_error();',
                '        case (_svx__failed_argument)',
                *(f'          {index}: error = {{method_id, {json.dumps("." + p.name + ": ")}, error}};'
                  for index, p in enumerate(refs)),
                '        endcase',
                '      endfunction']
    if state_base is None:
        state_base = core_name + '_lease_state'
        checks = []
        if not single:
            name, formals, denials = _prepare_shape(refs, groups[0])
            checks = prepare(name, formals, denials)
        lines.extend([f'    virtual class {state_base} extends {parent}{implements};',
                      *state_members(),
                      *([f'      localparam string _svx__argument_name = {json.dumps(refs[0].name)};'] if single else []),
                      f'      localparam string _svx__native_method_id = {json.dumps(method.canonical_id)};',
                      *checks,
                      *_emit_native_invoke(method, native_types),
                      *emit_bound_entry(method, native_types), '    endclass'])
    # Do not move a suffix until at least two held-type groups can reuse it.
    suffix = sorted(group[-1] for group in groups)[1] + 1 if len(groups) > 2 else len(refs)
    if shared_base is not None:
        # Each invocation still owns its state. Different held interfaces share
        # only the declarations and the same direct, nonvirtual target call.
        denials = _group_denials(refs, groups)
        lines.extend([f'    virtual class {shared_base} extends {parent}{implements};',
                      *state_members(),
                      *prepare('_svx__prepare', 'input int _svx__held_group, input bit _svx__readonly',
                               denials),
                      *(_emit_local_binding(method, native_types) if local else
                        _emit_binding_suffix(method, native_types, suffix) if suffix < len(refs) else ()),
                      *_emit_native_invoke(method, native_types),
                      *emit_bound_entry(method, native_types),
                      '    endclass'])
    for ordinal, group in enumerate(groups):
        if single:
            prefix = '_svx__const_ref_single_' if refs[0].direction == 'const ref' else '_svx__ref_single_'
            lines.extend([f'    class {core_name}_lease_call_{ordinal} extends '
                          f'{prefix}{method.timing}#({state_base}, {native_types[0]});', '    endclass'])
            continue
        group_suffix = max(suffix, group[-1] + 1)
        lines.extend(_emit_adapter(method, core_name + f'_lease_call_{ordinal}', native_types, group,
                                   shared_base=shared_base, held_group=ordinal,
                                   suffix=group_suffix if not local and group_suffix < len(refs) else None,
                                   state_base=state_base, prepared=preparation is not None, local=local))
    if len(groups) == 1:
        count = '' if single else f', {len(refs)}'
        return [*lines, f'    typedef _svx__ref_single_factory#({core_name}_lease_call_0{count}) {core_name}_lease_factory;']
    lines.extend([f'    class {core_name}_lease_factory extends _svx__ref_native_factory;',
                  '      virtual function _svx__ref_native_call create(svx_dispatchable receiver, int held_index);',
                  f'        {shared_base} invocation;', '        bit compatible;', '        case (held_index)'])
    for ordinal, group in enumerate(groups):
        lines.append('          ' + ', '.join(map(str, group)) + ': begin')
        lines.extend([f'            {core_name}_lease_call_{ordinal} selected = new();',
                      '            invocation = selected;', '          end'])
    lines.extend(['          default: return null;', '        endcase'])
    lines.extend([f'        invocation.method_id = {json.dumps(method.canonical_id)};',
                  '        invocation.target = receiver;',
                  '        compatible = $cast(invocation.receiver, receiver);',
                  '        return invocation;'])
    return [*lines, '      endfunction', '    endclass']


def _emit_adapter(method, call, native_types, held_indices, *, shared_base=None, held_group=None,
                  suffix=None, state_base=None, prepared=False, local=False):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    native_type = native_types[held_indices[0]]
    modes = tuple(readonly for readonly, direction in ((False, 'ref'), (True, 'const ref'))
                  if any(refs[i].direction == direction for i in held_indices))
    interfaces = ['_svx__const_ref_value_call' if readonly else '_svx__ref_value_call' for readonly in modes]
    from .generated_names import type_declaration_cache
    cache = type_declaration_cache()
    template = (cache.get('ref_binding_templates', {}).get(_binding_profile(method, held_indices, suffix, shared_base is not None, prepared, local))
                if cache is not None else None)
    parent = state_base or shared_base or '_svx__ref_native_call'
    if template is not None:
        parent = f'svx_call_records_pkg::{template}#(' + ', '.join((parent, *native_types,
                 *([str(held_group)] if shared_base is not None else []))) + ')'
    from .ref_fields import bound_interface, emit_bound_entry
    capability = bound_interface(method, native_types) if shared_base is None and state_base is None else None
    lines = [f'    class {call} extends {parent} implements ' +
             ', '.join([*(f'{interface}#({native_type})' for interface in interfaces),
                        *([capability] if capability is not None else [])]) + ';']
    if shared_base is None and state_base is None:
        lines.extend(_state_members(method, native_types))
        name, formals, denials = _prepare_shape(refs, held_indices)
        lines.extend(_emit_prepare(method, name, formals, denials, native_types))
    if template is None:
        lines.extend(_adapter_entries(method, native_types, held_indices,
                                     held_group=held_group if shared_base is not None else None, prepared=prepared))
        for readonly in modes:
            emitter = _held_binding_stages if local else _binding_stages
            lines.extend(emitter(method, native_types, held_indices, readonly, suffix=suffix))
        if local:
            lines.extend(_held_binding_ready(method, native_types, held_indices))
    if shared_base is None and state_base is None:
        lines.extend(_emit_native_invoke(method, native_types))
        lines.extend(emit_bound_entry(method, native_types))
    return [*lines, '    endclass']


def _prepare_shape(refs, held_indices):
    modes = tuple(readonly for readonly, direction in ((False, 'ref'), (True, 'const ref'))
                  if any(refs[i].direction == direction for i in held_indices))
    readonly, shared = modes[0], len(modes) > 1
    denials = []
    for index, parameter in enumerate(refs):
        denied = None
        if index not in held_indices or readonly and parameter.direction == 'ref':
            denied = f'ref_ids[{index}] == 0'
        elif shared and parameter.direction == 'ref':
            denied = f'_svx__readonly && ref_ids[{index}] == 0'
        denials.append(denied)
    return ('_svx__prepare_const' if readonly else '_svx__prepare',
            'input bit _svx__readonly' if shared else '', denials)


def _adapter_entries(method, native_types, held_indices, *, held_group=None, prepared=False):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    modes = tuple(readonly for readonly, direction in ((False, 'ref'), (True, 'const ref'))
                  if any(refs[i].direction == direction for i in held_indices))
    native_type = native_types[held_indices[0]]
    first_mode, shared = modes[0], len(modes) > 1
    prepare_name = '_svx__prepare_const' if first_mode else '_svx__prepare'

    def prepare(readonly):
        if prepared:
            return f'_svx__prepare_native(receiver != null, {held_group if held_group is not None else 0}, {int(readonly)})'
        if held_group is not None:
            return f'_svx__prepare({held_group}, {int(readonly)})'
        return prepare_name + (f'({int(readonly)})' if shared else '()')

    first_entry = '_svx__run_const' if first_mode else '_svx__run'
    first_stage = '_svx__bind_const_0' if first_mode else '_svx__bind_0'
    lines = ['      virtual task _svx__start();', f'        {native_type} value;',
             '        if (!_svx__without_held_actual()) return;',
             f'        {first_entry}(value);', '      endtask']
    if method.timing == 'function':
        lines.extend(['      virtual function void _svx__start_function();', f'        {native_type} value;',
                      *(['        if (!_svx__without_held_actual()) return;',
                         f'        if (!{prepare(first_mode)}) begin _svx__binding_error(); return; end'] if prepared else
                        [f'        if (!_svx__without_held_actual() || !{prepare(first_mode)}) return;']),
                      f'        {first_stage}(value);', '      endfunction'])
    for readonly in modes:
        entry = '_svx__run_const' if readonly else '_svx__run'
        direction = 'const ref' if readonly else 'ref'
        stage = '_svx__bind_const_' if readonly else '_svx__bind_'
        lines.extend([f'      virtual task {entry}({direction} {native_type} value);',
                      (f'        if (!{prepare(readonly)}) begin _svx__binding_error(); return; end' if prepared else
                       f'        if (!{prepare(readonly)}) return;'), f'        {stage}0(value);', '      endtask'])
    return lines


def _held_binding_stages(method, native_types, held_indices, readonly, *, suffix=None):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    native = native_types[held_indices[0]]
    direction = 'const ref' if readonly else 'ref'
    stage = '_svx__bind_const_' if readonly else '_svx__bind_'
    kind = 'function void' if method.timing == 'function' else 'task'
    ending = 'endfunction' if method.timing == 'function' else 'endtask'
    lines = []
    for depth, index in enumerate(held_indices):
        selected = held_indices[:depth]
        formals = ', '.join(f'{refs[i].direction} {native_types[i]} _svx__arg_{i}' for i in selected)
        actuals = [f'_svx__arg_{i}' for i in selected]
        next_stage = stage + str(depth + 1) if depth + 1 < len(held_indices) else '_svx__bind_ready'
        if depth + 1 < len(held_indices):
            actuals.insert(0, 'value')
        prefix = ', '.join(actuals) + ', ' if actuals else ''
        lines.extend([f'      {kind} {stage}{depth}({direction} {native} value' + (', ' + formals if formals else '') + ');',
                      f'        if (ref_ids[{index}] < 0) {next_stage}({prefix}_svx__placeholder_{index});'])
        if not readonly or refs[index].direction == 'const ref':
            lines.append(f'        else if (ref_ids[{index}] == 0) {next_stage}({prefix}value);')
        lines.extend([f'        else {next_stage}({prefix}_svx__slot_{index}.value);', f'      {ending}'])
    return lines


def _held_binding_ready(method, native_types, held_indices):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    held = set(held_indices)
    formals = ', '.join(f'{refs[i].direction} {native_types[i]} _svx__arg_{i}' for i in held_indices)
    positive = ' && '.join(f'ref_ids[{i}] > 0' for i in range(len(refs)) if i not in held) or '1'
    fast = ', '.join(f'_svx__arg_{i}' if i in held else f'_svx__slot_{i}.value' for i in range(len(refs)))
    fields = ', '.join(f'_svx__arg_{i}' if i in held else f'_svx__placeholder_{i}' for i in range(len(refs)))
    kind = 'function void' if method.timing == 'function' else 'task'
    ending = 'endfunction' if method.timing == 'function' else 'endtask'
    return [f'      {kind} _svx__bind_ready({formals});',
            f'        if ({positive}) _svx__invoke({fast});',
            f'        else _svx__bind_local_0({fields});', f'      {ending}']


def _emit_local_binding(method, native_types):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    formals = ', '.join(f'{p.direction} {native_types[i]} _svx__arg_{i}' for i, p in enumerate(refs))
    kind = 'function void' if method.timing == 'function' else 'task'
    ending = 'endfunction' if method.timing == 'function' else 'endtask'
    lines = []
    for depth in range(len(refs)):
        actuals = [f'_svx__arg_{i}' for i in range(len(refs))]
        previous = ', '.join(actuals)
        actuals[depth] = f'_svx__slot_{depth}.value'
        selected = ', '.join(actuals)
        next_stage = '_svx__invoke' if depth + 1 == len(refs) else f'_svx__bind_local_{depth + 1}'
        lines.extend([f'      {kind} _svx__bind_local_{depth}({formals});',
                      f'        if (ref_ids[{depth}] > 0) {next_stage}({selected});',
                      f'        else {next_stage}({previous});', f'      {ending}'])
    return lines


def _binding_stages(method, native_types, held_indices, readonly, *, suffix=None):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    native_type = native_types[held_indices[0]]
    shared_prepare = (any(refs[i].direction == 'ref' for i in held_indices) and
                      any(refs[i].direction == 'const ref' for i in held_indices))
    shared_tail = (1 + max(index for index in held_indices if refs[index].direction == 'ref')
                   if shared_prepare else len(refs))
    direction = 'const ref' if readonly else 'ref'
    stage = '_svx__bind_const_' if readonly else '_svx__bind_'
    lines = []
    # Each stage selects one real lvalue, not a snapshot or a Cartesian product.
    stop = len(refs) if readonly else shared_tail
    if suffix is not None:
        stop = min(stop, suffix)
    kind = 'function void' if method.timing == 'function' else 'task'
    ending = 'endfunction' if method.timing == 'function' else 'endtask'
    for depth in range(stop):
        selected = ', '.join(f'{p.direction} {native_types[i]} _svx__arg_{i}' for i, p in enumerate(refs[:depth]))
        arguments = ', '.join(f'_svx__arg_{i}' for i in range(depth))
        lines.append(f'      {kind} {stage}{depth}({direction} {native_type} value' +
                     (', ' + selected if selected else '') + ');')
        next_stage = '_svx__invoke' if depth + 1 == len(refs) else f'{stage}{depth + 1}'
        shared_suffix = suffix is not None and depth + 1 == suffix and suffix < len(refs)
        if shared_suffix:
            next_stage = f'_svx__bind_suffix_{suffix}'
        elif not readonly and shared_prepare and depth + 1 == shared_tail and shared_tail < len(refs):
            # The remaining formals only read the held actual.
            next_stage = f'_svx__bind_const_{shared_tail}'
        previous = arguments + ', ' if arguments else ''
        if depth + 1 < len(refs) and not shared_suffix:
            previous = 'value, ' + previous
        lines.append(f'        if (ref_ids[{depth}] < 0) {next_stage}({previous}_svx__placeholder_{depth});')
        if depth in held_indices and (not readonly or refs[depth].direction == 'const ref'):
            lines.extend([f'        else if (ref_ids[{depth}] == 0) {next_stage}({previous}value);',
                          f'        else {next_stage}({previous}_svx__slot_{depth}.value);'])
        else:
            lines.append(f'        else {next_stage}({previous}_svx__slot_{depth}.value);')
        lines.append(f'      {ending}')
    return lines


def _state_members(method, native_types):
    from .ref_roots import receiver_type

    return [f'      {receiver_type(method)} receiver;', *_slot_members(native_types)]


def _slot_members(native_types, *, sdk=''):
    return [*(f'      {sdk}_svx__typed_ref_slot#({native}) _svx__slot_{i};' for i, native in enumerate(native_types)),
            *(f'      {native} _svx__placeholder_{i};' for i, native in enumerate(native_types))]


def _emit_binding_suffix(method, native_types, start):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    kind = 'function void' if method.timing == 'function' else 'task'
    ending = 'endfunction' if method.timing == 'function' else 'endtask'
    lines = []
    for depth in range(start, len(refs)):
        formals = ', '.join(f'{p.direction} {native_types[i]} _svx__arg_{i}'
                            for i, p in enumerate(refs[:depth]))
        actuals = ', '.join(f'_svx__arg_{i}' for i in range(depth))
        next_stage = '_svx__invoke' if depth + 1 == len(refs) else f'_svx__bind_suffix_{depth + 1}'
        # The owning adapter still holds the real variable. These stages have
        # passed its final use and only bind the remaining slots/placeholders.
        lines.extend([f'      {kind} _svx__bind_suffix_{depth}({formals});',
                      f'        if (ref_ids[{depth}] < 0) {next_stage}({actuals}, _svx__placeholder_{depth});',
                      f'        else {next_stage}({actuals}, _svx__slot_{depth}.value);',
                      f'      {ending}'])
    return lines


def _emit_prepare(method, name, formals, denials, native_types):
    return [f'      function bit {name}({formals});',
            *_validation_body(method, native_types, denials), '      endfunction']


def _validation_body(method, native_types, denials, *, compatible='receiver != null', indexed_errors=False, sdk=''):
    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    mark = '_svx__failed_argument = -1; ' if indexed_errors else ''
    lines = ['        if (_svx__has_roots()) begin',
             f'          ok = 0; {mark}error = {{method_id, ": original Ref roots require their owning callback holder"}}; return 0;',
             '        end',
             f'        if (!({compatible}) || ref_ids.size() != {len(refs)}) begin',
             f'          ok = 0; {mark}error = {{method_id, ": incompatible receiver or captured Ref argument count"}}; return 0;',
             '        end']

    def failure(index, parameter, reason):
        if indexed_errors:
            return f'          ok = 0; _svx__failed_argument = {index}; error = {json.dumps(reason)}; return 0;'
        return f'          ok = 0; error = {{method_id, {json.dumps("." + parameter.name + ": " + reason)}}}; return 0;'

    for index, (parameter, denied) in enumerate(zip(refs, denials)):
        if denied is not None:
            lines.extend([f'        if ({denied}) begin',
                          failure(index, parameter, 'captured Ref type or const permission does not match'), '        end'])
        lines.extend([f'        if (ref_ids[{index}] > 0 &&',
                      f'            (!{sdk}_svx__ref_slot_store::slots.exists(ref_ids[{index}]) ||',
                      f'             !$cast(_svx__slot_{index}, {sdk}_svx__ref_slot_store::slots[ref_ids[{index}]]))) begin',
                      failure(index, parameter, 'incompatible or retired native Ref slot'), '        end'])
    return [*lines, '        return 1;']


def _emit_native_invoke(method, native_types):
    from .ref_roots import receiver_method_name
    from .ref_fields import interface_type, binder_name

    refs = tuple(p for p in method.parameters if p.direction in {'ref', 'const ref'})
    selected = ', '.join(f'{p.direction} {native_types[i]} _svx__arg_{i}' for i, p in enumerate(refs))
    arguments = ', '.join(f'_svx__arg_{i}' for i in range(len(refs)))
    kind = 'function void' if method.timing == 'function' else 'task'
    ending = 'endfunction' if method.timing == 'function' else 'endtask'
    return [f'      {kind} _svx__invoke({selected});',
            f'        {interface_type(method)} provider;',
            '        if (has_fields) begin',
            '          foreach (ref_ids[i]) if (ref_ids[i] < 0) begin',
            '            if (!svx_inheritance_registry::objects.exists(field_owners[i]) ||',
            '                !$cast(provider, svx_inheritance_registry::objects[field_owners[i]])) begin',
            '              ok = 0; error = $sformatf("%s: field owner %0d has no compatible Ref binding entry", method_id, field_owners[i]); return;',
            '            end',
            f'            provider.{binder_name(method)}(this, 0, field_owners[i], {arguments}); return;',
            '          end', '        end',
            f'        receiver.{receiver_method_name(method)}(request, ok, response, error, {arguments});',
            f'      {ending}']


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
