import svx
from svx_mirror.parameters_pkg import Driver


@svx.export(name='spaced_handles.run')
def run():
    driver = Driver()
    item = driver.item.value
    assert driver.read(item) == 0x125
    assert driver.read(driver.echo(item)) == 0x125
    assert driver.read_named(driver.named_item.value) == 23
    svx.close_instance(driver)
    svx.display('SPACED_HANDLE_IDENTITIES_PYTHON_PASS')
