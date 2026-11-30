module native_integer_containers_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.native_integer_containers_entry");
    svx_start("native_integer_containers.run");
    svx_shutdown();
    $display("NATIVE_INTEGER_CONTAINERS_NATIVE_PASS");
    $finish;
  end
endmodule
