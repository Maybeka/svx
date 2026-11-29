"""SV callbacks use declared SvTypes formals even without a Ref parameter."""

import json

import pytest
import svtypes

from svx import _native, inheritance, runtime
from svx.declarations import _svtypes_binding


INT = _svtypes_binding(svtypes.Int, where='direction callback test')


def install(monkeypatch, target, parameters, request_fields, response_fields, **options):
    method = 'sv://checked_directions/Driver#exchange'
    contract = inheritance._CallContract(parameters, request_fields, response_fields, **options)
    monkeypatch.setattr(inheritance, '_method_contracts', {method: contract})
    monkeypatch.setattr(_native, 'inheritance_get', lambda identity: target)
    monkeypatch.setattr(runtime, 'codec_session', lambda: None)
    return method, contract


def encode(contract, method, values):
    schema = inheritance._contract_schema(contract, method, 'request')
    return inheritance._pack_call_record(
        schema, inheritance._record_value(schema, contract.request_fields, values))


def decode(contract, method, payload):
    schema = inheritance._contract_schema(contract, method, 'response')
    record = inheritance._unpack_call_record(schema, payload)
    return {name: inheritance._record_field(record, name)
            for name, _ in contract.response_fields}


def test_typed_input_output_inout_callback_preserves_prototype_and_value_directions(monkeypatch):
    class Driver:
        def exchange(self, seed: svtypes.Int, observed: svtypes.Output[svtypes.Int],
                     total: svtypes.Inout[svtypes.Int]):
            observed.value = seed.value
            seed.value = 100
            total.value += observed.value
            return total.value

    method, contract = install(monkeypatch, Driver(),
        (('seed', 'input', INT), ('observed', 'output', INT), ('total', 'inout', INT)),
        (('seed', INT), ('total', INT)),
        (('observed', INT), ('total', INT), ('result', INT)))
    response = inheritance.dispatch_python_call(1, method,
        encode(contract, method, {'seed': 3, 'total': 10}))
    assert decode(contract, method, response) == {'observed': 3, 'total': 13, 'result': 13}


def test_typed_callback_alias_names_its_input_copy(monkeypatch):
    class Driver:
        def exchange(self, seed: svtypes.Int):
            saved = seed
            saved.value += 2
            return saved.value

    method, contract = install(monkeypatch, Driver(), (('seed', 'input', INT),),
                               (('seed', INT),), (('result', INT),))
    payload = inheritance.dispatch_python_call(1, method, encode(contract, method, {'seed': 3}))
    assert decode(contract, method, payload) == {'result': 5}


def test_legacy_request_without_sv_output_defaults_requires_assignment(monkeypatch):
    class Driver:
        def exchange(self, observed: svtypes.Output[svtypes.Int]):
            pass

    method, contract = install(monkeypatch, Driver(), (('observed', 'output', INT),),
                               (), (('observed', INT),))
    with pytest.raises(svtypes.CopyoutError, match='observed: copyout preparation failed'):
        inheritance.dispatch_python_call(1, method, b'')


def _read_uninitialized_local(observed: svtypes.Output[svtypes.Int]):
    return observed.value


def test_sv_output_defaults_apply_to_boundary_formal_not_nested_python(monkeypatch):
    class Driver:
        def exchange(self, observed: svtypes.Output[svtypes.Int]):
            try:
                _read_uninitialized_local(observed)
            except svtypes.CheckedAccessError:
                observed.value += 1
            else:
                raise AssertionError('SV formal initialization leaked into a Python call')

    method, contract = install(monkeypatch, Driver(), (('observed', 'output', INT),),
                               (), (('observed', INT),), callback_output_defaults=True)
    schema = inheritance._contract_schema(contract, method, contract.callback_kind)
    request = inheritance._pack_call_record(schema, inheritance._record_value(
        schema, contract.callback_fields, {'observed': 16}))
    assert decode(contract, method, inheritance.dispatch_python_call(1, method, request)) == {'observed': 17}
    with pytest.raises(svtypes.CheckedAccessError, match='observed'):
        svtypes.run_checked(_read_uninitialized_local, svtypes.Int())


def test_typed_callback_cannot_silently_change_an_inout_formal_to_input(monkeypatch):
    class Driver:
        def exchange(self, total: svtypes.Int):
            total.value = 99

    method, contract = install(monkeypatch, Driver(), (('total', 'inout', INT),),
                               (('total', INT),), (('total', INT),))
    with pytest.raises(inheritance.SVXInheritanceError,
                       match=r'Driver#exchange.total: Python parameter direction is input; SV requires inout'):
        inheritance.dispatch_python_call(1, method, encode(contract, method, {'total': 3}))


def test_typed_original_python_method_is_not_redirected_back_to_sv(monkeypatch):
    class Original:
        def exchange(self, seed: svtypes.Int):
            return seed.value + 2

    class GeneratedView(Original):
        __svx_foreign_python_class__ = Original

        def exchange(self, seed):
            pytest.fail('generated SV forwarder must not run')

        def __svx_dispatch_foreign__(self, name, *arguments):
            pytest.fail('typed original method must receive checked formals')

    method, contract = install(monkeypatch, GeneratedView(), (('seed', 'input', INT),),
                               (('seed', INT),), (('result', INT),))
    response = inheritance.dispatch_python_call(1, method,
        encode(contract, method, {'seed': 3}))
    assert decode(contract, method, response) == {'result': 5}


@pytest.mark.parametrize('route, expected', [('base', 5), ('portion', 8), ('static', 10)])
def test_typed_non_ref_callbacks_preserve_base_boundary_and_static_routes(monkeypatch, route, expected):
    class_id = 'py://checked_directions/Base'
    method = class_id + '#exchange'
    boundary = 'sv://checked_directions/Boundary'

    class Base:
        def exchange(self, seed: svtypes.Int):
            return seed.value + 2

    class Portion(Base):
        def exchange(self, seed: svtypes.Int):
            return seed.value + 5

    class Final(Portion):
        __svx_python_base_classes__ = {class_id: Base, 'portion': Portion}
        __svx_python_callback_portions__ = {boundary: 'portion'}

        def exchange(self, seed):
            pytest.fail('callback route must select its declared Python portion')

    def static_exchange(seed: svtypes.Int):
        return seed.value + 7

    _, contract = install(monkeypatch, Final(), (('seed', 'input', INT),),
                          (('seed', INT),), (('result', INT),))
    monkeypatch.setattr(inheritance, '_method_contracts', {method: contract})
    if route == 'base':
        route_id = inheritance._PYTHON_BASE_METHOD_PREFIX + method
    elif route == 'portion':
        route_id = inheritance._PYTHON_CALLBACK_METHOD_PREFIX + json.dumps(
            {'boundary': boundary, 'method': method})
    else:
        route_id = inheritance._PYTHON_STATIC_METHOD_PREFIX + method
        monkeypatch.setattr(inheritance, '_python_static_methods', {method: (None, static_exchange)})
        monkeypatch.setattr(_native, 'inheritance_get', lambda identity: pytest.fail('static receiver lookup'))
    response = inheritance.dispatch_python_call(0 if route == 'static' else 1, route_id,
        encode(contract, method, {'seed': 3}))
    assert decode(contract, method, response) == {'result': expected}


def test_typed_non_ref_vif_input_is_a_svtypes_value(monkeypatch):
    target = 'sv-vif://checked_directions_if/full'
    reference = svtypes.RemoteRef[target]
    spec = _svtypes_binding(reference, where='direction callback VIF')

    class Driver:
        def exchange(self, replacement: reference):
            return replacement.value.object_number

    method, contract = install(monkeypatch, Driver(), (('replacement', 'input', spec),),
                               (('replacement', spec),), (('result', INT),))
    monkeypatch.setattr(inheritance, '_external_handle_targets', {target})
    monkeypatch.setattr(inheritance, '_decode_vif_view',
                        lambda value: pytest.fail('checked callback must not receive a legacy VIF view'))
    response = inheritance.dispatch_python_call(1, method,
        encode(contract, method, {'replacement': svtypes.RemoteRefValue(target, 7)}))
    assert decode(contract, method, response) == {'result': 7}
