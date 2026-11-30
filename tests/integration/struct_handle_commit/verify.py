"""Check SV-observed handle, field, and container state across simulator runs."""
import argparse
from pathlib import Path


def verify(directory, baseline=False):
    markers = dict(field="NULL_REBIND_PASS", argument="ARGUMENT_PASS", typed="ARGUMENT_PASS",
                   **{"return": "RETURN_PASS"})
    collections = () if baseline else tuple("collection_" + suffix for suffix in ("fixed", "dynamic", "queue", "map", "index", "key"))
    for mode in (*markers, "invalid", "invalid_whole", *collections):
        output = (directory / f"sim-{mode}.log").read_text()
        lines = output.splitlines()
        if baseline and mode in ("argument", "typed", "return"):
            assert "AttributeError: 'dict' object has no attribute 'tag'" in lines, mode
            assert markers[mode] not in lines and "ARCH_SIM_END" not in lines, mode
        elif mode in markers:
            assert markers[mode] in lines and "ARCH_SIM_END" in lines, mode
            assert "Traceback" not in output and "Fatal:" not in output, mode
        else:
            assert any(line.startswith("SVX FATAL ") and
                       "unknown external handle id 9223372036854775807" in line
                       for line in lines), mode
            assert "ARCH_SIM_END" not in lines and "BAD_HANDLE_RETURNED" not in lines and "BAD_WHOLE_RETURNED" not in lines, mode
            child = -1 if baseline and mode == "invalid" else 11
            assert f"FINAL_FIRST_CHILD_N={child} TAG=7" in lines, mode
            if mode in collections:
                assert "FINAL_COLLECTIONS_INTACT=1" in lines, mode
        print(mode, "OK")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("directory", type=Path)
    cli.add_argument("--baseline", action="store_true")
    args = cli.parse_args()
    verify(args.directory, args.baseline)
