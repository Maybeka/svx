module constructor_virtual_context_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.constructor_virtual_context_entry");
    svx_start("constructor_virtual_context.run");
    svx_shutdown();
    $display("CONSTRUCTOR_VIRTUAL_CONTEXT_NATIVE_PASS");
    $finish;
  end
endmodule
