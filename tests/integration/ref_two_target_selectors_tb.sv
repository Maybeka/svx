module ref_two_target_selectors_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_two_target_selectors_entry");
    svx_start("ref_two_target_selectors.run");
    svx_shutdown();
    $display("REF_TWO_TARGET_SELECTORS_NATIVE_PASS");
    $finish;
  end
endmodule
