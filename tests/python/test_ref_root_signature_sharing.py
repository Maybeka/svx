from dataclasses import replace
import re

import pytest
import svtypes

from svx.declarations import manifest_from_declarations
from svx.inheritance import emit_sv_mirrors
from svx.ref_generation import prepare_ref_accessors, ref_route_scope
from svx.ref_roots import _root_signature_group, root_call_name, root_calls
from tests.python.test_ref_access_sharing import method


@pytest.mark.parametrize('timing', ['function', 'task'])
@pytest.mark.parametrize('different_names', [False, True])
def test_root_calls_share_signature_but_keep_the_actual_target(timing, different_names):
    first = replace(method(), timing=timing, ref_receiver_id='_svx__ref_first_0')
    second = replace(method(name='second', parameter='other' if different_names else 'count'),
                     timing=timing, ref_receiver_id='_svx__ref_second_1')
    source = replace(first, ref_native_methods=(second,))
    with ref_route_scope():
        prepare_ref_accessors((source,), targets=(first, second))
        assert root_call_name(source) == root_call_name(source, second)
        calls = root_calls(source, ('actual',))
        assert calls[0][2] == ('actual', '0')
        assert calls[1][2] == ('actual', '1')
        assert calls[0][1] == calls[1][1]
    assert _root_signature_group(first) is None


@pytest.mark.parametrize('difference', ['timing', 'direction', 'native', 'static', 'layout'])
def test_signature_sharing_does_not_approximate_native_contracts(difference):
    first = replace(method(), ref_receiver_id='_svx__ref_first_0')
    other = replace(method(name='second'), ref_receiver_id='_svx__ref_second_1')
    if difference == 'timing':
        other = replace(other, timing='task')
    elif difference == 'direction':
        other = replace(other, parameters=(replace(other.parameters[0], direction='const ref'),))
    elif difference == 'native':
        other = replace(method(svtypes.LongInt, name='second'), ref_receiver_id='_svx__ref_second_1')
    elif difference == 'static':
        other = replace(other, is_static=True)
    else:
        other = replace(other, parameters=(replace(other.parameters[0], ref_layout_json='{"sv":"integer"}'),))
    with ref_route_scope():
        prepare_ref_accessors((first,), targets=(first, other))
        assert _root_signature_group(first) is None
        assert _root_signature_group(other) is None


@pytest.mark.parametrize('timing', ['function', 'task'])
def test_distinct_parameter_names_and_requests_keep_one_chain(tmp_path, timing):
    kind, ending = ('function void', 'endfunction') if timing == 'function' else ('task', 'endtask')
    source = tmp_path / 'source.sv'
    source.write_text(f'''package signatures;
      class Driver;
        int stored;
        virtual {kind} first(ref int value, input int step); value += step; {ending}
        virtual {kind} second(ref int other, input string note); other += note.len(); {ending}
      endclass
    endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('signatures',))
    text = emit_sv_mirrors(model)
    entries = re.findall(r'^    (?:function void|task) _svx__root_(?:invoke|route)_\w+\([^\n]*input svx_field_operation operation,', text, re.M)
    assert len(entries) == 1
    assert 'case (_svx__target_index)' in text
    assert '0: begin // sv://signatures/Driver#first' in text
    assert '1: begin // sv://signatures/Driver#second' in text
    assert 'fields.method_id != _svx__root_signature_first[_svx__target_index]' in text
    assert '_svx__root_signature_first_arg0[2] = \'{"value", "other"}' in text
    assert '"other"' in text
    assert 'super.first(_svx__argument_0, req.step)' in text
    assert 'super.second(_svx__argument_0, req.note)' in text
