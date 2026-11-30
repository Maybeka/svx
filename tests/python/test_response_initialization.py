import pytest

from svx import inheritance
from svx.declarations import manifest_from_declarations
from svx.owner_records import render_call_record
from svx.value_exports import value_modules


@pytest.mark.parametrize('timing', ['function void', 'task'])
@pytest.mark.parametrize('value_type', ['int', 'Values', 'Child'])
def test_only_copy_in_responses_need_request_initializers(tmp_path, timing, value_type):
    end = 'endtask' if timing == 'task' else 'endfunction'
    source = tmp_path / 'response.sv'
    source.write_text(f'''package response_pkg;
      typedef int Values[$];
      class Child; int value; endclass
      class Driver;
        {timing} take(input {value_type} initial_value, output {value_type} result);
          result = initial_value;
        {end}
        {timing} exchange(input {value_type} initial_value, inout {value_type} current,
                          output {value_type} result);
          result = current; current = initial_value;
        {end}
      endclass
    endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('response_pkg',))
    driver = next(item for item in model.classes if item.name == 'Driver')
    with value_modules(model.value_types, codegen=True):
        records = {record.__name__: record for record in inheritance._manifest_sv_record_types(model)}
        for method in driver.methods:
            record = records[inheritance._call_record_class_name(method.canonical_id, 'response')]
            text = render_call_record(record)
            core = '\n'.join(inheritance._emit_sv_core_method(
                method, 'super.', '_svx__core_Driver_' + method.name))
            assert 'req = ' in core and 'response = rsp.encode();' in core
            if method.name == 'take':
                assert ' from_request(input ' not in text
                assert '::from_request(req)' not in core
                assert 'rsp = new();' in core
            else:
                assert ' from_request(input ' in text
                assert '::from_request(req)' in core
                assert 'value.current = request.current;' in text
                assert 'value.result = request.result;' not in text
                assert 'value.initial_value = request.initial_value;' not in text
            if value_type != 'Child':
                actuals = ('req.initial_value, rsp.result' if method.name == 'take' else
                           'req.initial_value, rsp.current, rsp.result')
                assert f'super.{method.name}({actuals});' in core
            else:
                assert '::decode(req.initial_value,' in core
                assert 'rsp.result = ' in core and '::encode(_svx__value_result)' in core
