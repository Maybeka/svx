// SPDX-License-Identifier: Apache-2.0
module vif_class_handles_tb;
  import svx_pkg::*;
  vif_class_handles bus();
  vif_handle_types::Item original;
  initial begin
    original = new(42);
    bus.current = original;
    vif_handle_api::Owner::set_bus(bus);
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.vif_class_handles_entry");
    svx_start("vif_class_handles.run");
    if (bus.current != original || bus.current.value != 42 || bus.calls != 3 || $time != 2ns)
      $fatal(1, "VIF class handle identity, side effects, or task timing changed");
    svx_shutdown();
    $display("VIF_CLASS_HANDLES_SV_PASS");
    $finish;
  end
  final begin
    if ($test$plusargs("BAD_HANDLE") && bus.current == original && bus.calls == 0)
      $display("VIF_CLASS_HANDLE_REJECTED_BEFORE_NATIVE_CALL");
  end
endmodule
