from dataclasses import replace

import pytest

from svx.generated_names import sv_name_scope
from svx.ref_root_leases import FieldLeaseDefinitions, _DispatchRow, _RootDispatch


def dispatches(count=8, *, timing='task', root='const ref int root'):
    result = []
    for source in range(count):
        formals = (('held', f'ref bit [{source + 7}:0] held'), ('root', root),
                   ('invocation', 'input _svx__ref_native_call invocation'), ('origin', 'input string origin'))
        rows = []
        for target in range(count):
            actuals = ('held', 'root', 'invocation', 'origin') if source == target else ('root', 'invocation')
            helper = f'special{target}' if source == target else f'select{target}'
            rows.append(_DispatchRow(f'sv://p/Driver#work{target}', helper, actuals,
                                      tuple((name, dict(formals)[name]) for name in actuals)))
        result.append(_RootDispatch(f'route{source}', 'static ', 'task' if timing == 'task' else 'function void',
                                    'endtask' if timing == 'task' else 'endfunction', formals, tuple(rows)))
    return result


def output(items):
    pool = FieldLeaseDefinitions('Calls')
    for index, item in enumerate(items):
        pool.lines.append(f'    // anchor {index}')
        pool.dispatchers.append((len(pool.lines), item))
    with sv_name_scope():
        first = pool.emit()
        assert first == pool.emit()
    return '\n'.join(first)


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_shared_routes_keep_typed_exceptions_and_original_diagnostics(timing):
    items = dispatches(timing=timing)
    text = output(items)
    kind = 'function void' if timing == 'function' else 'task'
    assert text.count(f'static {kind} _svx__field_ref_routes(') == 1
    assert text.count('_svx__field_ref_routes(root, invocation);') == 8
    assert text.count('no compatible captured/root Ref entry') == 1
    for index, item in enumerate(items):
        assert item.emit()[0] in text
        assert text.count(f'select{index}(root, invocation);') == 1
        assert text.count(f'special{index}(held, root, invocation, origin);') == 1
        assert text.index(f'// anchor {index}') < text.index(item.emit()[0])
    assert 'static ' + kind + ' _svx__field_ref_routes(const ref int root, input _svx__ref_native_call invocation);' in text


@pytest.mark.parametrize('count', [1, 2, 4])
def test_small_dispatches_remain_inline(count):
    items = dispatches(count)
    text = output(items)
    assert '_svx__field_ref_routes' not in text
    for item in items:
        assert '\n'.join(item.emit()) in text


@pytest.mark.parametrize('native', ['ref First root', 'ref Second root', 'ref int root[$]',
                                  'ref bit [23:9] root[4]', 'const ref p::Record root'])
def test_closed_native_declarations_are_not_rewritten(native):
    text = output(dispatches(root=native))
    assert f'_svx__field_ref_routes({native}, input _svx__ref_native_call invocation)' in text


@pytest.mark.parametrize('native', ['ref enum { IDLE, BUSY } root', 'ref struct { int member; } root',
                                  'ref type(other) root', 'ref type /* note */ (other) root'])
def test_fresh_or_dependent_native_types_remain_inline(native):
    items = dispatches(root=native)
    text = output(items)
    assert '_svx__field_ref_routes' not in text
    for item in items:
        assert '\n'.join(item.emit()) in text


def test_conflicting_actual_type_is_not_merged():
    items = dispatches()
    formals = tuple((name, 'const ref longint root' if name == 'root' else declaration)
                    for name, declaration in items[-1].formals)
    items[-1] = replace(items[-1], formals=formals)
    assert '_svx__field_ref_routes' not in output(items)


def test_duplicate_target_table_stays_unchanged():
    items = dispatches()
    items = [replace(item, rows=(item.rows[0], *item.rows[:-1])) for item in items]
    assert '_svx__field_ref_routes' not in output(items)


def test_owner_scope_and_timing_do_not_cross():
    pool = FieldLeaseDefinitions('Calls')
    pool.dispatchers = [(0, item) for item in (*dispatches(), *dispatches(timing='function'))]
    with sv_name_scope():
        text = '\n'.join(pool.emit())
    assert 'static task _svx__field_ref_routes(' in text
    assert 'static function void _svx__field_ref_routes_2(' in text


def test_accessor_only_pool_retains_its_original_text():
    pool = FieldLeaseDefinitions('Calls')
    pool.lines = ['    static function int access(); return 1; endfunction']
    assert pool.emit() == ['', '  class Calls;', *pool.lines, '  endclass : Calls', '']


@pytest.mark.parametrize('count', [1, 2, 3])
def test_impossible_gain_skips_counter_planning(monkeypatch, count):
    from svx import ref_root_leases

    def unexpected(*args, **kwargs):
        raise AssertionError('unprofitable upper bound should skip modal planning')

    monkeypatch.setattr(ref_root_leases, 'Counter', unexpected)
    text = output(dispatches(count))
    assert '_svx__field_ref_routes' not in text


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('count', [1, 2])
def test_small_native_target_set_does_not_create_dispatch_records(timing, count):
    import svtypes
    from svx.declarations import _svtypes_binding
    from svx.inheritance import Method, Parameter, _type_binding
    from svx.ref_root_leases import emit_root_lease_call
    from svx.ref_roots import native_layout_member

    binding = _type_binding(_svtypes_binding(svtypes.Int, where='small targets'), 'small targets', allow_void=False)
    held = Parameter('value', binding, 'ref')
    targets = tuple(Method(f'sv://p/Driver#work{i}', f'work{i}', (held,), None, None, timing,
                           False, False, False, ref_receiver_id=f'_svx__ref_work{i}_0') for i in range(count))
    source = replace(targets[0], ref_native_candidates=targets)
    native = native_layout_member(held, {'sv': 'int'}, svtypes.Int())
    with sv_name_scope():
        captured = emit_root_lease_call(source, native, 'ref int _svx__held', 'entry', capture_dispatch=True)
    with sv_name_scope():
        direct = emit_root_lease_call(source, native, 'ref int _svx__held', 'entry')
    assert captured.dispatcher is None
    assert captured == direct
