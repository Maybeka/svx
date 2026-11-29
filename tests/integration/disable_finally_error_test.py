import svx


@svx.export(name="disable-finally-error.run")
def run():
    if svx.plusargs.REPORT_FINALLY is not None:
        svx.set_exception_policy(svx.REPORT)
    try:
        svx.delay(100, "ns")
    finally:
        raise RuntimeError("EXPECTED_DISABLED_FINALLY_ERROR")
