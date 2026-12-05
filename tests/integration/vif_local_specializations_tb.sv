// SPDX-License-Identifier: Apache-2.0
module vif_local_specializations_tb;
  import svx_pkg::*;
  specialized_bus first();
  specialized_bus#(.W(9)) second();
  initial begin
    specialized_api::narrow_view = first;
    specialized_api::wide_view = second;
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.vif_local_specializations_entry");
    svx_start("vif_local_specializations.run");
    if (first.state != 4'd8 || second.state != 9'd256 || $time != 2ns)
      $fatal(1, "struct/enum specialization width, native state, or timing changed");
    svx_shutdown();
    $display("VIF_LOCAL_SPECIALIZATIONS_SV_PASS");
    $finish;
  end
endmodule
