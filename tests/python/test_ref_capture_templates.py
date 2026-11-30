from svx.generated_names import sv_name_scope
from svx.ref_generation import RefCaptureTemplates


def test_single_used_capture_keeps_original_body_and_ignores_unused_entries():
    pool = RefCaptureTemplates(('VALUE',), lambda value: ['begin', value + ';', 'end'])
    pool.add(('unused',))
    marker, = pool.add(('actual',))
    assert pool.finish(['  ' + marker], 'sv://p/Driver') == ['  begin', '  actual;', '  end']


def test_repeated_captures_use_one_lexical_macro_without_runtime_adapter():
    pool = RefCaptureTemplates(('CALL',), lambda call: ['begin', '  ' + call + ';', 'end'])
    first, = pool.add(('hold(value, endpoint)',))
    second, = pool.add(('other(words, endpoint)',))
    with sv_name_scope():
        text = '\n'.join(pool.finish([first, second], 'sv://p/Driver'))
    assert text.count('`define _svx__ref_capture_lifetime_Driver(CALL)') == 1
    assert '`_svx__ref_capture_lifetime_Driver(hold(value, endpoint))' in text
    assert '`_svx__ref_capture_lifetime_Driver(other(words, endpoint))' in text
    assert text.endswith('`undef _svx__ref_capture_lifetime_Driver\n')


def test_macros_do_not_collide_across_same_named_classes_or_case_variants():
    with sv_name_scope():
        names = []
        for owner in ('sv://p/Driver', 'sv://q/Driver', 'sv://p/driver'):
            pool = RefCaptureTemplates(('VALUE',), lambda value: [value + ';'])
            marker, = pool.add(('value',))
            emitted = pool.finish([marker, marker], owner)
            names.append(emitted[0].split('(')[0])
        assert len(set(names)) == len(names)


def test_shared_captures_render_only_the_template_not_every_concrete_body():
    calls = []

    def render(value):
        calls.append(value)
        return ['begin', value + ';', 'end']

    pool = RefCaptureTemplates(('VALUE',), render)
    first, = pool.add(('first',))
    second, = pool.add(('second',))
    with sv_name_scope():
        pool.finish([first, second], 'sv://p/Driver')
    assert calls == ['VALUE']
