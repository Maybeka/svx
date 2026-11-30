import svtypes
import svx
from svx_mirror.ref_binding_suffix_pkg import Driver


@svx.export(name='ref_binding_suffix.run')
def run():
    driver = Driver()
    v0 = svtypes.Bit[8](0)
    v1 = svtypes.Bit[9](1)
    v2 = svtypes.Bit[10](2)
    v3 = svtypes.Bit[11](3)
    v4 = svtypes.Bit[12](4)
    v5 = svtypes.Bit[13](5)
    v6 = svtypes.Bit[14](6)
    v7 = svtypes.Bit[15](7)
    v8 = svtypes.Bit[16](8)
    v9 = svtypes.Bit[17](9)
    v10 = svtypes.Bit[18](10)
    v11 = svtypes.Bit[19](11)
    v12 = svtypes.Bit[20](12)
    v13 = svtypes.Bit[21](13)
    v14 = svtypes.Bit[22](14)
    v15 = svtypes.Bit[23](15)
    try:
        driver.bump(v0, v0, v1, v2, v3, v4, v5, v6, v7, v8, v9, v10, v11, v12, v13, v14, v15)
        assert (v0.value, v1.value, v2.value, v3.value, v4.value, v5.value, v6.value, v7.value,
                v8.value, v9.value, v10.value, v11.value, v12.value, v13.value, v14.value, v15.value) == tuple(
                    2 * index + 1 for index in range(16))
        svx.display('REF_BINDING_SUFFIX_FUNCTION_PASS')
        driver.bump_task(v0, v0, v1, v2, v3, v4, v5, v6, v7, v8, v9, v10, v11, v12, v13, v14, v15)
        assert (v0.value, v1.value, v2.value, v3.value, v4.value, v5.value, v6.value, v7.value,
                v8.value, v9.value, v10.value, v11.value, v12.value, v13.value, v14.value, v15.value) == (
                    6, *(3 * index + 2 for index in range(1, 16)))
        svx.display('REF_BINDING_SUFFIX_TASK_PASS')
        driver.field_first.value = 7
        driver.field_v2.value = 9
        driver.field_v15.value = 11
        driver.bump(driver.field_first, driver.field_first, v1, driver.field_v2,
                    v3, v4, v5, v6, v7, v8, v9, v10, v11, v12, v13, v14, driver.field_v15)
        assert (driver.field_first.value, driver.field_v2.value, driver.field_v15.value) == (8, 12, 27)
        driver.bump_task(driver.field_first, driver.field_first, v1, driver.field_v2,
                         v3, v4, v5, v6, v7, v8, v9, v10, v11, v12, v13, v14, driver.field_v15)
        assert (driver.field_first.value, driver.field_v2.value, driver.field_v15.value) == (13, 15, 43)
        svx.display('REF_BINDING_SUFFIX_FIELD_PASS')
    finally:
        svx.close_instance(driver)
    from tests.integration.ref_assertions import assert_no_other_ref_frames
    assert_no_other_ref_frames()
