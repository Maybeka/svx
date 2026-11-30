module ref_pump_table_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_pump_table_entry");
    svx_start("ref_pump_table.run");
    svx_shutdown();
    $display("REF_PUMP_TABLE_NATIVE_PASS");
    $finish;
  end
endmodule
