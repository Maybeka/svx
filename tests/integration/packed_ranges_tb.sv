module packed_ranges_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.packed_ranges_entry");
    svx_start("packed_ranges.run");
    svx_shutdown();
    $display("PACKED_RANGES_NATIVE_PASS");
    $finish;
  end
endmodule
