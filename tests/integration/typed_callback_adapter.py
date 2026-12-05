"""One factory-owned companion with lifecycle and typed method callbacks."""

import sys

import svx
from svtypes import Int
from svx.callbacks import Callback, CallbackAdapter


class Companion:
    def build(self):
        self.called = 0
        copied = svx.Output()
        assert CallbackAdapter.call_service(self, "adjust", value=5, copied=copied) == 9
        assert copied.value == 10

    @svx.inheritance_method
    def calculate(self, value: Int, copied: svx.Output[Int], total: svx.Inout[Int]) -> svx.Function[Int]:
        self.called += 1
        copied.value = value.value * 2
        total.value += value.value
        return total.value + self.called

    @svx.inheritance_method
    def tick(self, amount: Int, copied: svx.Output[Int]) -> svx.Task:
        svx.delay(1, "ns")
        copied.value = amount.value + self.called


class NativeOperations:
    @svx.inheritance_method
    def adjust(self, value: Int, copied: svx.Output[Int]) -> svx.Function[Int]: ...


CALLBACKS = (Callback("build", "function"), Callback.from_method(Companion.calculate),
             Callback.from_method(Companion.tick))
SERVICES = (Callback.from_method(NativeOperations.adjust),)
CallbackAdapter("py://fixture/Live", CALLBACKS, typed_services=SERVICES).register_type(Companion)

if __name__ == "__main__":
    adapter = CallbackAdapter("py://fixture/Compile", CALLBACKS, typed_services=SERVICES)
    sys.stdout.write("package typed_callbacks_pkg;\n  import svx_pkg::*;\n  import svtypes_pkg::*;\n")
    sys.stdout.write(adapter.render_sv("TypedCallbacks"))
    sys.stdout.write("endpackage\n")
