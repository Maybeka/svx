`timescale 1ns/1ps
module simulator_info_tb;
  import svx_pkg::*;
  import "DPI-C" function int svx_simulator_info_probe();
  initial begin
    svx_init();
    svx_load("tests.integration.simulator_info_entry");
    svx_start("simulator-info.run");
    if (svx_simulator_info_probe() != 1) $fatal(1, "direct C simulator information mismatch");
    svx_shutdown();
    $display("SIMULATOR_INFO_PASS");
    $finish;
  end
endmodule

module simulator_info_dpi_tb;
  import "DPI-C" function int svx_simulator_info_probe();
  initial begin
    if (svx_simulator_info_probe() != 1) $fatal(1, "DPI/VPI simulator information failed");
    $display("SIMULATOR_INFO_DPI_PASS");
    $finish;
  end
endmodule
