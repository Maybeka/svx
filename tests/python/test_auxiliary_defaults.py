import io
import importlib
from pathlib import PurePosixPath

import pytest
import svtypes

from svx import inheritance, trace_inheritance_calls, validate_generated_contracts
from svx.declarations import _type_declaration
from svx.errors import SVXInheritanceError


def test_default_successful_boundary_does_not_collect_a_trace(monkeypatch):
    from svx import _inheritance_diagnostics as diagnostics

    class Forbidden:
        def get(self):
            pytest.fail('default call must not read diagnostic call paths')
        def set(self, value):
            pytest.fail('default call must not allocate a diagnostic call path')

    monkeypatch.setattr(diagnostics, '_call_path', Forbidden())

    @diagnostics.inheritance_boundary('test')
    def invoke(object_id, method_id):
        return 7

    assert invoke(3, 'check') == 7


def test_default_error_keeps_context_without_detailed_trace():
    from svx._inheritance_diagnostics import inheritance_boundary, _call_path

    @inheritance_boundary('test')
    def invoke(object_id, method_id):
        raise ValueError('original reason')

    with pytest.raises(ValueError, match='original reason') as caught:
        invoke(3, 'check')
    assert caught.value.__notes__ == ['SVX boundary: test object=3 method_id=check']
    assert _call_path.get() == ()
    with trace_inheritance_calls(), pytest.raises(ValueError) as traced:
        invoke(3, 'check')
    assert traced.value.__notes__ == ['SVX call path: test object=3 method_id=check']
    with pytest.raises(ValueError) as untraced:
        invoke(3, 'check')
    assert untraced.value.__notes__ == caught.value.__notes__


@pytest.mark.parametrize('annotation', [svtypes.Int, svtypes.Bit[8], svtypes.Array[svtypes.Int, 3],
                                       svtypes.DynArray[svtypes.Int], svtypes.Queue[svtypes.Int]])
def test_transport_records_never_instantiate_auto_coverage(annotation, monkeypatch):
    spec = _type_declaration(annotation, where='transport test')
    source = svtypes.materialize_type_spec(annotation, location='transport test')
    user_flags = source.field_options
    prepared = inheritance._call_record_schema('sv://aux/Driver#check', 'request', (('item', spec),))
    def forbidden(*args, **kwargs):
        pytest.fail('internal transport record must not instantiate automatic coverage')
    monkeypatch.setattr('svtypes.coverage.declaration.BoundCoverGroup.instantiate', forbidden)
    assert 'svtypes_auto_cov' not in vars(prepared.value_type())
    assert 'svtypes_auto_cov' not in vars(prepared.value_type.codec_template())
    descriptor = prepared.value_type.item
    assert not descriptor.cov and not descriptor.rand and not descriptor.dump and not descriptor.plusarg
    assert source.field_options == user_flags


def test_user_authored_coverage_is_not_disabled():
    class UserTransaction(svtypes.SvObject):
        opcode = svtypes.Bit[4](cov=True)

    value = UserTransaction()
    assert value.svtypes_auto_cov.instantiated


def test_transport_policy_preserves_custom_factory_signature_and_defaults(monkeypatch):
    from types import SimpleNamespace

    original = svtypes.Int(17, cov=True)
    calls = []
    def factory(seed, *, label):
        calls.append((seed, label))
        return original

    monkeypatch.setitem(__import__('sys').modules, 'custom_codec_factory', SimpleNamespace(factory=factory))
    spec = {'python': {'module': 'custom_codec_factory', 'symbol': 'factory',
                       'args': [17], 'kwargs': {'label': 'original'}}}
    codec = inheritance._codec_from_spec(spec, rand=False, cov=False, plusarg=False, dump=False)
    assert calls == [(17, 'original')]
    assert codec is not original and codec.value == 17
    assert not codec.cov and not codec.rand and not codec.plusarg and not codec.dump
    assert original.cov and original.value == 17
    assert svtypes.encoding_descriptor(codec) == svtypes.encoding_descriptor(original)


def test_object_factory_policy_preserves_target_and_isolates_declarations(monkeypatch):
    from tests.integration import field_projection_types as types

    class Target(svtypes.SvObject):
        pass
    registry = svtypes.ObjectRegistry()
    svtypes.svobj(registry=registry)(Target)
    original = svtypes.Object[Target](registry=registry)
    original.rand = True
    monkeypatch.setattr(types, 'deep_record', lambda: original)
    spec = {'python': {'module': types.__name__, 'symbol': 'deep_record'}}
    projected = inheritance._codec_from_spec(spec, cov=False)
    transport = inheritance._codec_from_spec(spec, rand=False, cov=False, plusarg=False, dump=False)
    assert projected is not original and projected.rand and original.rand
    assert not transport.rand and transport.registry is original.registry
    assert projected.registry.get(projected.cls_name) is Target
    with pytest.raises(inheritance.SVXInheritanceError, match='cov'):
        inheritance._codec_from_spec(spec, cov=True)


def test_custom_factory_typeerror_is_not_retried_or_hidden(monkeypatch):
    from types import SimpleNamespace

    calls = []
    def factory():
        calls.append(True)
        raise TypeError('factory body failed')

    monkeypatch.setitem(__import__('sys').modules, 'custom_codec_factory', SimpleNamespace(factory=factory))
    spec = {'python': {'module': 'custom_codec_factory', 'symbol': 'factory', 'args': [], 'kwargs': {}}}
    with pytest.raises(TypeError, match='factory body failed'):
        inheritance._codec_from_spec(spec, cov=False)
    assert calls == [True]


def test_sv_transport_materializes_each_codec_only_once(monkeypatch):
    spec = _type_declaration(svtypes.Int, where='single codec test')
    binding = inheritance._type_binding(spec, 'single codec test', allow_void=False)
    original = svtypes.type_spec_from_identity
    calls = []
    def materialize(*args, **kwargs):
        calls.append(args[0])
        return original(*args, **kwargs)
    monkeypatch.setattr(svtypes, 'type_spec_from_identity', materialize)
    with inheritance.call_record_generation():
        inheritance._sv_record_type('sv://aux/Driver#once', 'request', (('item', binding),))
    assert calls == [spec['svtypes']]


def test_default_writer_does_not_read_or_write_hash_baselines(tmp_path, monkeypatch):
    from svx import generated_ownership
    path = PurePosixPath('mirror.py')
    sources = {path: '# Generated by svx inheritance-gen.\nVALUE = 7\n'}
    baseline = tmp_path / '.inventory.sha256.json'
    baseline.write_text('malformed optional snapshot')
    def forbidden(*args, **kwargs):
        pytest.fail('default writer must not run snapshot checks or hashing')
    monkeypatch.setattr(generated_ownership, 'baseline_text', forbidden)
    monkeypatch.setattr(generated_ownership, 'protect_baseline', forbidden)
    inheritance.write_generated_sources(sources, tmp_path, '.inventory')
    assert baseline.read_text() == 'malformed optional snapshot'


def test_explicit_overwrite_recovers_a_malformed_optional_baseline(tmp_path):
    baseline = tmp_path / '.inventory.sha256.json'
    baseline.write_text('malformed optional snapshot')
    sources = {PurePosixPath('mirror.py'): '# Generated by svx inheritance-gen.\nVALUE = 7\n'}
    with pytest.raises(SVXInheritanceError, match='invalid generated baseline'):
        inheritance.write_generated_sources(sources, tmp_path, '.inventory', protect=True)
    inheritance.write_generated_sources(sources, tmp_path, '.inventory', protect=True, overwrite=True)
    assert 'svx-generated-baseline/v1' in baseline.read_text()


def test_generated_fields_and_contracts_separate_optional_audits(tmp_path, monkeypatch, generated_artifacts):
    from svx.cli import main
    from svx.runtime import _load_generated_modules
    source = tmp_path / 'source.sv'
    source.write_text('''package auxiliary_defaults;
      localparam int COUNT=3;
      class Driver;
        int data;
        virtual function int status(input int channel); return data+channel; endfunction
      endclass
    endpackage''')
    output = tmp_path / 'output'
    assert main(['export', '--sv-source', str(source), '--package', 'auxiliary_defaults',
                 '--out', str(output)], out=io.StringIO()) == 0
    sources = {PurePosixPath(path.relative_to(output / 'python')): path.read_text()
               for path in (output / 'python').rglob('*.py')}
    root = generated_artifacts(sources)
    main_source = sources[PurePosixPath('svx_mirror/auxiliary_defaults.py')]
    assert 'encoding_descriptor' not in main_source and 'encoding_fingerprint' not in main_source
    assert "data = _codec_from_spec({'svtypes': {'kind': 'scalar', 'name': 'Int'}}, cov=False)" in main_source
    bootstrap = sources[PurePosixPath('svx_bootstrap.py')]
    assert 'svx_audits' not in bootstrap
    original = svtypes.encoding_descriptor
    def forbidden(*args, **kwargs):
        pytest.fail('default imports must not calculate an encoding snapshot')
    monkeypatch.setattr(svtypes, 'encoding_descriptor', forbidden)
    _load_generated_modules(['svx_mirror.auxiliary_defaults'], import_root=root)
    module = importlib.import_module('svx_mirror.auxiliary_defaults')
    assert module.COUNT == 3 and not module.Driver.data.cov
    import sys
    assert not any(name.startswith('svx_audits.') for name in sys.modules)
    monkeypatch.setattr(svtypes, 'encoding_descriptor', original)
    validate_generated_contracts()
    assert any(name.startswith('svx_audits.') for name in sys.modules)


@pytest.mark.parametrize('snapshot_first', [False, True])
def test_optional_snapshots_do_not_conflict_with_execution_contracts(snapshot_first, monkeypatch):
    spec = _type_declaration(svtypes.Int, where='registration test')
    compact = {key: value for key, value in spec.items() if key != 'encoding_descriptor'}
    monkeypatch.setattr(inheritance, '_method_contracts', {})
    monkeypatch.setattr(inheritance, '_constructor_contracts', {})
    method = 'sv://aux/Driver#check'
    for value in ((spec, compact) if snapshot_first else (compact, spec)):
        inheritance.register_contract({method: {'parameters': (('item', 'input', value),),
            'request': (('item', value),), 'response': (), 'timing': 'function'}})
        inheritance.register_constructor('sv://aux/Driver', (('item', value),))
    with pytest.raises(SVXInheritanceError, match='conflicting'):
        inheritance.register_contract({method: {'parameters': (('other', 'input', compact),),
            'request': (('other', compact),), 'response': (), 'timing': 'function'}})
