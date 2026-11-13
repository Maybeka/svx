import os

import svx


at_import = None
if os.environ.get('SVX_TEST_INFO_AT_IMPORT') == '1':
    at_import = svx.simulator_info()
    assert svx.plusargs.COUNT == '0008'
    assert svx.plusargs.MISSING is None


@svx.export(name='simulator-info.run')
def run():
    info = svx.simulator_info()
    assert isinstance(info, svx.SimulatorInfo)
    assert info.product and info.version
    assert info.argc == len(info.argv) and info.argc > 0
    assert svx.simulator_info() is info
    assert at_import is None or at_import is info
    assert '+COUNT=0008' in info.argv
    assert svx.plusargs.COUNT == '0008'
    assert type(svx.plusargs.COUNT) is str
    assert int(svx.plusargs.COUNT) == 8
    assert svx.plusargs.FLAG == svx.plusargs.EMPTY == ''
    assert svx.plusargs.MISSING is None
    assert svx.plusargs['MISSING'] is None
    assert svx.plusargs.count is None
    assert svx.plusargs.TEXT == 'hello world'
    assert svx.plusargs.EXPRESSION == 'a=b+c'
    assert svx.plusargs['dotted.name'] == 'retained'
    assert 'FLAG' in svx.plusargs and 'MISSING' not in svx.plusargs
    assert float(svx.plusargs.RATE) == 1.25
    svx.delay(1, 'ns')
    assert svx.simulator_info() is info
    assert svx.plusargs.COUNT == '0008'
    print('SIMULATOR_INFO_RESULT', repr(info), flush=True)
    for name in ('COUNT', 'FLAG', 'EMPTY', 'TEXT', 'EXPRESSION', 'dotted.name', 'RATE', 'MISSING'):
        value = svx.plusargs[name]
        print(f'PLUSARG {name}: {value!r} ({type(value).__name__})', flush=True)
    print('SIMULATOR_INFO_PYTHON_PASS', info.product, info.version, flush=True)
