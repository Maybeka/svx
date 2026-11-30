module ref_route_sharing_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_route_sharing_entry");
    svx_start("ref_route_sharing.run");
    svx_shutdown();
    $display("REF_ROUTE_SHARING_NATIVE_PASS");
    $finish;
  end
endmodule
