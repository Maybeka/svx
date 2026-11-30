from pathlib import Path
import io
import pytest

from svx.export_cache import _framework_files


def test_framework_walk_matches_glob_and_observes_changes(tmp_path):
    for name in ('a.py', 'nested/b.so', 'nested/__pycache__/c.py', 'ignored.txt'):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('first')
    (tmp_path / 'file_link.py').symlink_to(tmp_path / 'a.py')
    (tmp_path / 'directory_link').symlink_to(tmp_path / 'nested', target_is_directory=True)
    def previous():
        return sorted(p for p in tmp_path.rglob('*')
                      if p.suffix in {'.py', '.so', '.pyd', '.dll', '.dylib'} and p.is_file())
    assert _framework_files(tmp_path) == previous()
    (tmp_path / 'new.py').write_text('new')
    (tmp_path / 'a.py').unlink()
    assert _framework_files(tmp_path) == previous()


def test_audited_export_reuses_its_discovered_model(tmp_path, monkeypatch):
    import svx.cli as cli
    source = tmp_path / 'input.sv'
    source.write_text('package p; class Driver; int value; endclass endpackage')
    def forbidden(*args, **kwargs):
        raise AssertionError('export must not reload or enrich its own discovered model')
    monkeypatch.setattr(cli, 'load_manifest', forbidden)
    monkeypatch.setattr(cli, 'enrich_virtual_interface_manifest', forbidden)
    args = ['export', '--sv-source', str(source), '--package', 'p',
            '--out', str(tmp_path / 'out'), '--audit']
    assert cli.main(args, out=io.StringIO()) == 0
    assert cli.main([*args, '--check'], out=io.StringIO()) == 0


@pytest.mark.parametrize('filename', ['inheritance.json', 'inheritance.json.svx-discovery.json'])
def test_export_handoff_still_checks_disk_inputs(tmp_path, monkeypatch, filename):
    import svx.cli as cli
    original = cli._cmd_inheritance_manifest
    output = tmp_path / 'out'
    def discover(args, stream):
        result = original(args, stream)
        (output / filename).write_text('{}')
        return result
    monkeypatch.setattr(cli, '_cmd_inheritance_manifest', discover)
    source = tmp_path / 'input.sv'
    source.write_text('package p; class Driver; int value; endclass endpackage')
    with pytest.raises(cli.SVXInheritanceError):
        cli.main(['export', '--sv-source', str(source), '--package', 'p',
                  '--out', str(output), '--audit'], out=io.StringIO())
    assert not (output / 'mirrors.sv').exists()


@pytest.mark.parametrize('flags', [(), ('--integrated',), ('--audit',), ('--incremental',)])
def test_export_does_not_reparse_internal_generation_arguments(tmp_path, monkeypatch, flags):
    import svx.cli as cli

    source = tmp_path / 'input.sv'
    source.write_text('package p; class Driver; int value; endclass endpackage')
    output = tmp_path / 'out'
    args = cli.build_parser().parse_args([
        'export', '--sv-source', str(source), '--package', 'p', '--out', str(output),
        '--use-type-reference', '--protect-generated', *flags,
    ])
    original = cli._generate_inheritance

    def generate(options, *args, **kwargs):
        assert options.use_type_reference and options.protect_generated
        assert bool(options.sv_integrated_dir) == ('--integrated' in flags)
        assert bool(options.artifact_manifest) == bool({'--audit', '--incremental'}.intersection(flags))
        return original(options, *args, **kwargs)

    def forbidden():
        pytest.fail('export must reuse its already parsed options')

    monkeypatch.setattr(cli, 'build_parser', forbidden)
    monkeypatch.setattr(cli, '_generate_inheritance', generate)
    assert cli._cmd_export(args, io.StringIO()) == 0
    assert (output / 'inheritance.json').is_file()


def test_cli_preflights_each_group_once(tmp_path, monkeypatch):
    from svx import inheritance, cli
    original = inheritance.validate_generated_sources
    calls = []
    def validate(*args, **kwargs):
        calls.append(args[2])
        return original(*args, **kwargs)
    monkeypatch.setattr(inheritance, 'validate_generated_sources', validate)
    monkeypatch.setattr(cli, 'validate_generated_sources', validate)
    source = tmp_path / 'input.sv'
    source.write_text('package p; class Driver; int value; endclass endpackage')
    assert cli.main(['export', '--sv-source', str(source), '--package', 'p',
                     '--out', str(tmp_path / 'out')], out=io.StringIO()) == 0
    assert calls == ['.svx-generated-python.json', '.svx-generated-sv.json']


def test_output_preflight_validates_shared_parents_once(tmp_path, monkeypatch):
    from svx.errors import SVXInheritanceError
    from svx.inheritance import validate_generated_sources

    output = tmp_path / 'out'
    output.mkdir()
    parent = output / 'shared'
    parent.mkdir()
    original = Path.exists
    parents_checked = []

    def exists(path, *args, **kwargs):
        if path == parent:
            parents_checked.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'exists', exists)
    validate_generated_sources({'shared/one.py': '', 'shared/two.py': ''}, output)
    assert parents_checked == [parent]

    outside = tmp_path / 'outside.py'
    (parent / 'link.py').symlink_to(outside)
    with pytest.raises(SVXInheritanceError, match='generated target escapes output directory'):
        validate_generated_sources({'shared/one.py': '', 'shared/link.py': ''}, output)
    with pytest.raises(SVXInheritanceError, match='generated target is not a file'):
        validate_generated_sources({'shared/one.py': '', 'shared': ''}, output)
    (parent / 'file').touch()
    with pytest.raises(SVXInheritanceError, match='generated target parent is not a directory'):
        validate_generated_sources({'shared/one.py': '', 'shared/file/two.py': ''}, output)
