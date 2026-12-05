// SPDX-License-Identifier: Apache-2.0
module vif_operation_handles_tb;
  import svx_pkg::*;
  nested_leaf_if leaf();
  nested_outer_if outer();
  initial begin
    leaf.data = 42;
    outer.current = leaf;
    nested_vif_api::Owner::set_bus(outer);
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.vif_operation_handles_entry");
    svx_start("vif_operation_handles.run");
    if (outer.current != leaf || leaf.data != 44 || $time != 2ns)
      $fatal(1, "VIF handle swap did not preserve identity or timing");
    svx_shutdown();
    $display("VIF_OPERATION_HANDLES_SV_PASS");
    $finish;
  end
endmodule
