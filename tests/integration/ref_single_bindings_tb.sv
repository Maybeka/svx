module ref_single_bindings_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_single_bindings_pkg::Driver driver;
  svx_dispatchable object;
  int values[$] = '{3, 9};
  class Probe extends _svx__ref_native_call; endclass
  function automatic void check_prepare();
    Probe invocation = new();
    _svx__typed_ref_slot#(int) slot, expected = new();
    _svx__typed_ref_slot#(string) wrong = new();
    longint identity = 1234567;
    invocation.method_id = "sv://single/Probe#work";
    if (_svx__ref_single_slots#(int)::prepare(invocation, 1, "value", slot) ||
        invocation.error != {invocation.method_id, ": incompatible receiver or captured Ref argument count"})
      $fatal(1, "single binding accepted wrong argument count");
    invocation.ref_ids = '{-2};
    if (_svx__ref_single_slots#(int)::prepare(invocation, 0, "value", slot) ||
        invocation.error != {invocation.method_id, ": original Ref roots require their owning callback holder"})
      $fatal(1, "single binding changed root error precedence");
    invocation.ref_ids = '{identity};
    foreach (invocation.ref_ids[i]) begin
      if (_svx__ref_single_slots#(int)::prepare(invocation, 1, "value", slot) ||
          invocation.error != {invocation.method_id, ".value: incompatible or retired native Ref slot"})
        $fatal(1, "single binding accepted retired slot");
    end
    _svx__ref_slot_store::slots[identity] = wrong;
    if (_svx__ref_single_slots#(int)::prepare(invocation, 1, "value", slot))
      $fatal(1, "single binding accepted wrong native type");
    _svx__ref_slot_store::slots[identity] = expected;
    invocation.ok = 1; invocation.error = "";
    if (!_svx__ref_single_slots#(int)::prepare(invocation, 1, "value", slot) || slot != expected ||
        !invocation.ok || invocation.error != "") $fatal(1, "single binding split slot identity");
    _svx__ref_slot_store::slots.delete(identity);
  endfunction
  initial begin
    check_prepare();
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_single_bindings_entry");
    svx_start("ref_single_bindings.prepare");
    svx_require_published_object("single-bindings", object);
    if (!$cast(driver, object)) $fatal(1, "wrong single-Ref driver");
    driver.function_work(values);
    if (values[0] != 4 || driver.count != 21) $fatal(1, "function binding lost actual");
    driver.task_work(values);
    if (values[0] != 7 || driver.count != 23 || driver.seen != 23)
      $fatal(1, "task binding lost actual");
    svx_start("ref_single_bindings.check");
    $display("REF_SINGLE_BINDINGS_PASS");
    $finish;
  end
endmodule
