module native_class_alias_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.native_class_alias_entry");
    svx_start("native_class_alias.run");
    svx_shutdown();
    $display("NATIVE_CLASS_ALIAS_NATIVE_PASS");
    $finish;
  end
endmodule
