module checked_sv_directions_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.checked_sv_directions_entry");
    svx_start("checked-sv-directions.run");
    svx_shutdown();
    $display("CHECKED_SV_DIRECTIONS_PASS");
    $finish;
  end
endmodule
