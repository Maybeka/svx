import pytest
import svtypes

from svx import inheritance
from svx.declarations import _svtypes_binding
from svx.owner_records import render_call_record, record_api_name


def record(kind, names):
    binding = inheritance._type_binding(_svtypes_binding(svtypes.Int, where='record direction'),
                                         'record direction', allow_void=False)
    fields = tuple((name, binding) for name in names)
    return inheritance._sv_record_type('sv://direction/Driver#work', kind, fields), fields


@pytest.mark.parametrize('kind', ['request', 'response'])
@pytest.mark.parametrize('names', [('count',), ('encode', 'decode', 'encode_arguments')])
def test_only_used_directional_payload_helpers_are_generated(kind, names):
    value, _ = record(kind, names)
    descriptor = svtypes.schema_descriptor(value).to_dict()
    encoding = svtypes.encoding_descriptor(value).to_dict()
    text = render_call_record(value)
    decode = record_api_name(names, 'decode')
    encode = record_api_name(names, 'encode')
    assert (f' {decode}(input chandle payload);' in text) == (kind == 'request')
    assert (f'function chandle {encode}();' in text) == (kind == 'response')
    # The ordinary SvTypes object/codec API is not pared down.
    prefix, separator, suffix = value.to_sv_obj().rpartition('endclass')
    assert separator
    assert text.startswith(prefix.rstrip())
    assert text.rstrip().endswith((separator + suffix).rstrip())
    assert ('this.pack(bytes);' if kind == 'response' else 'value.unpack(bytes, offset);') in text
    assert svtypes.schema_descriptor(value).to_dict() == descriptor
    assert svtypes.encoding_descriptor(value).to_dict() == encoding


@pytest.mark.parametrize('names', [('seed',), ('encode', 'decode', 'encode_arguments')])
def test_constructor_argument_factory_keeps_request_encoding(names):
    value, fields = record('request', names)
    value.__svx_constructor_fields__ = fields
    text = render_call_record(value)
    assert f' {record_api_name(names, "decode")}(input chandle payload);' in text
    assert f'function chandle {record_api_name(names, "encode")}();' in text
    assert f'function chandle {record_api_name(names, "encode_arguments")}(' in text
    assert f'return _svx__record.{record_api_name(names, "encode")}();' in text


def test_unknown_custom_records_retain_both_payload_conveniences():
    value = svtypes.RecordSchema('direction:custom', (('count', svtypes.Int()),),
                                 class_name='CustomRecord').build()
    text = render_call_record(value)
    assert ' decode(input chandle payload);' in text
    assert 'function chandle encode();' in text


def test_custom_subclass_does_not_inherit_a_private_rendering_role():
    base, _ = record('request', ('count',))
    derived = type('CustomDerivedRecord', (base,), {'extra': svtypes.Int()})
    text = render_call_record(derived)
    assert ' decode(input chandle payload);' in text
    assert 'function chandle encode();' in text


@pytest.mark.parametrize('timing', ['function int', 'task'])
def test_native_core_and_callback_keep_their_required_record_operations(tmp_path, timing):
    from svx.declarations import manifest_from_declarations

    ending = 'endfunction' if timing.startswith('function') else 'endtask'
    source = tmp_path / 'direction.sv'
    source.write_text(f'''package direction_pkg; class Driver;
      function new(int seed = 0); endfunction
      virtual {timing} exchange(input int decode, inout int encode, output int result);
      {ending}
    endclass endpackage''')
    model = manifest_from_declarations(sv_source_files=(source,), sv_package_targets=('direction_pkg',))
    method = model.classes[0].methods[0]
    core = '\n'.join(inheritance._emit_sv_core_method(method, 'super.', '_svx__core_exchange'))
    assert '::_svx__decode(request)' in core
    assert 'response = rsp._svx__encode();' in core
    callback = '\n'.join(inheritance._emit_sv_outbound_method(method))
    assert '.pack(bytes);' in callback
    assert '.unpack(bytes, offset);' in callback
    records = inheritance._manifest_sv_record_types(model)
    constructor = next(item for item in records if getattr(item, '__svx_constructor_fields__', ()))
    assert 'function chandle encode();' in render_call_record(constructor)


def test_cached_record_keeps_its_direction_without_rebuilding_schema():
    with inheritance.call_record_generation():
        first, _ = record('request', ('count',))
        second, _ = record('request', ('count',))
        response, _ = record('response', ('count',))
        assert first is second
        assert first.__svx_call_record_kind__ == 'request'
        assert response.__svx_call_record_kind__ == 'response'
        assert 'function chandle encode();' not in render_call_record(second)
        assert ' decode(input chandle payload);' not in render_call_record(response)
