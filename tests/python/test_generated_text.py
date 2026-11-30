from itertools import product

from svx.inheritance import _join_generated_lines


def test_all_small_fragment_combinations_preserve_exact_whitespace_and_input():
    fragments = ['', 'a', 'a ', ' \t', '\n', 'a\n\n', 'a\r\n ',
                 '\u2003', '\u2029', 'b\u2003 ', '\x1c', '\x00', ' x\ny ']
    for count in range(4):
        for values in product(fragments, repeat=count):
            parts = list(values)
            assert _join_generated_lines(parts) == '\n'.join(values).rstrip() + '\n', values
            assert parts == list(values)


def test_large_multiline_final_fragment():
    parts = ['head', ('a\nb\n' * 100000) + '\t \u2003\n', '', '\t']
    assert _join_generated_lines(parts) == '\n'.join(parts).rstrip() + '\n'
