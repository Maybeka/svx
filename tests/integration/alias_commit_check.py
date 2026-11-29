"""Verify independent alias testbench runs named MODE.log, including fatal cases."""
from pathlib import Path
import sys


def verify(directory):
    for mode in ('normal', 'oracle', 'error', 'error_split', 'error_outputs',
                 'error_outputs_split', 'wire', 'wire_split', 'wire_outputs',
                 'wire_outputs_split'):
        lines = (directory / (mode + '.log')).read_text().splitlines()
        if mode in ('oracle', 'normal'):
            expected = ['OUTPUT_ALIAS 42', 'ALIAS_PASS', 'ALIAS_FINAL 41 42']
            if mode == 'normal':
                expected.append('OUTBOUND_PASS')
            valid = not any('Fatal:' in line or 'Traceback' in line for line in lines)
        else:
            expected = ['ALIAS_FINAL 10 12' if 'outputs' in mode else 'ALIAS_FINAL 21 12']
            reason = 'alias failure after writes' if mode.startswith('error') else 'consumed'
            valid = ('ALIAS_PASS' not in lines and
                     any(reason in line and (mode.startswith('error') or 'inheritance response' in line)
                         for line in lines))
        if not valid or not all(line in lines for line in expected):
            raise AssertionError(f'{mode}: expected {expected}; see {directory}/{mode}.log')
        print(mode, 'OK')


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
