module spaced_handle_identities_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.spaced_handle_identities_entry");
    svx_start("spaced_handles.run");
    svx_shutdown();
    $display("SPACED_HANDLE_IDENTITIES_NATIVE_PASS");
    $finish;
  end
endmodule
