module tb_auxiliary_defaults;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.auxiliary_defaults_entry");
    svx_start("auxiliary-defaults.run");
    svx_shutdown();
    $finish;
  end
endmodule
