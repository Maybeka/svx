// SPDX-License-Identifier: Apache-2.0
module vif_cyclic_handles_tb;
  import svx_pkg::*;
  vif_cycle_left left();
  vif_cycle_right right();
  initial begin
    vif_cycle_api::left_view = left;
    vif_cycle_api::right_view = right;
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.vif_cyclic_handles_entry");
    svx_start("vif_cyclic_handles.run");
    if ($time != 1ns) $fatal(1, "VIF cycle task did not advance simulation");
    svx_shutdown();
    $display("VIF_CYCLE_SV_PASS");
    $finish;
  end
endmodule
