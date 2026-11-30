from io import StringIO

import pytest

from svx.sv_instance_scan import needs_instance_analysis


def test_exact_package_does_not_build_an_empty_instance_key(tmp_path, monkeypatch):
    from svx.cli import main

    source = tmp_path / 'counter.sv'
    source.write_text('package p; class Counter; int value; endclass endpackage', encoding='utf-8')
    output = tmp_path / 'out'

    def unexpected(*args, **kwargs):
        pytest.fail('no instance inventory has been created')

    monkeypatch.setattr('svx.sv_instance_scan._key', unexpected)
    assert main(['export', '--sv-source', str(source), '--class', 'p::Counter',
                 '--sv-elaboration', 'packages', '--out', str(output)], out=StringIO()) == 0
    assert (output / 'mirrors.sv').is_file()


@pytest.mark.parametrize('patterns', [('p::Driver',), ('p::A', 'q::B'), ('$unit::Driver',)])
def test_exact_qualified_classes_do_not_scan_instance_inventory(monkeypatch, patterns):
    def forbidden(*args, **kwargs):
        pytest.fail('exact qualified class targets do not require instance inventory')
    monkeypatch.setattr('svx.sv_inventory.declaration_inventory', forbidden)
    assert not needs_instance_analysis([], patterns)


@pytest.mark.parametrize('pattern', ['Driver', '*Driver', '[a::b]'])
def test_short_names_and_patterns_keep_instance_discovery(monkeypatch, pattern):
    calls = []
    def inventory(*args, **kwargs):
        calls.append(True)
        return {'declarations': [{'scope': [{'kind': 'module'}], 'name': 'Driver'}]}
    monkeypatch.setattr('svx.sv_inventory.declaration_inventory', inventory)
    needs_instance_analysis([], [pattern])
    assert calls == [True]


@pytest.mark.parametrize('pattern', ['tb.u.Driver', 'sv://instance/tb.u/Driver'])
def test_explicit_instance_targets_still_require_elaboration(pattern):
    assert needs_instance_analysis([], [pattern])
