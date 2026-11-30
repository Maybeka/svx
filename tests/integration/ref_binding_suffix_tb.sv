`timescale 1ns/1ps
module ref_binding_suffix_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_load("tests.integration.ref_binding_suffix_entry");
    svx_start("ref_binding_suffix.run");
    if ($time != 4 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0)
      $fatal(1, "many-type Ref call lost timing or cleanup");
    $display("REF_BINDING_SUFFIX_SV_PASS");
    svx_shutdown();
    $finish;
  end
endmodule
