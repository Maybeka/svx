"""Check independent ORACLE, normal, and STALE constructor escape runs."""
from pathlib import Path
import re
import sys


def verify(directory):
    def read(name):
        return (directory / name).read_text()

    oracle, normal, stale = (read(name) for name in ("oracle.log", "normal.log", "stale.log"))
    for output, marker in ((oracle, "ESCAPE_ORACLE_PASS"), (normal, "ESCAPE_PASS")):
        if marker not in output.splitlines() or "Fatal:" in output or "Traceback" in output:
            raise ValueError(f"expected normal completion: {marker}")
    for output in (normal, stale):
        for marker in ("ESCAPE_PY_RETIRED", "ESCAPE_NATIVE_AND_RETRY_PASS"):
            if marker not in output.splitlines():
                raise ValueError(f"missing {marker}")
    if ("ESCAPE_STALE_CALL" not in stale.splitlines() or "ESCAPE_STALE_RETURNED" in stale or
            "ESCAPE_PASS" in stale.splitlines() or "SVX FATAL" not in stale or
            not re.search(r"unknown Python inheritance object id [1-9][0-9]*", stale) or
            "method_id=sv://ctor_escape_pkg/Driver#identify" not in stale):
        raise ValueError("expected a rejected callback to the retired Driver receiver")
    print("constructor escape: 3/3")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
