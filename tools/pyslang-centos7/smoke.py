import platform
import sys
import sysconfig
from importlib.metadata import version

import nanobind_backend._nb_backend_v1
import pyslang
from pyslang.ast import Compilation
from pyslang.syntax import SyntaxTree

assert platform.machine() == "x86_64"
assert sys.version_info[:2] == (3, 12)
assert version("pyslang") == pyslang.__version__ == "12.2.0"
assert version("nanobind-backend") == "1.0.0"
tree = SyntaxTree.fromText("""
module counter #(parameter int WIDTH = 4)
    (input logic clk, output logic [WIDTH-1:0] count);
    always_ff @(posedge clk) count <= count + 1'b1;
endmodule
module top(input logic clk, output logic [7:0] count);
    counter #(.WIDTH(8)) u_counter (.*);
endmodule
""")
assert len(tree.diagnostics) == 0
comp = Compilation()
comp.addSyntaxTree(tree)
assert [instance.name for instance in comp.getRoot().topInstances] == ["top"]
assert len(comp.getAllDiagnostics()) == 0
bad_tree = SyntaxTree.fromText("module broken; logic a;\n")
# The parser must diagnose the missing endmodule.
assert len(bad_tree.diagnostics) > 0
print(f"CPython {platform.python_version()}, SOABI={sysconfig.get_config_var('SOABI')}")
print(f"pyslang {pyslang.__version__}, nanobind-backend {version('nanobind-backend')}")
print("Parsed counter + top; elaborated top; syntax/compilation diagnostics = 0/0")
print(f"Malformed module: {len(bad_tree.diagnostics)} syntax diagnostic(s)")
