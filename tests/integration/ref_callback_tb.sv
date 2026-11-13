module ref_callback_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import ref_callback_pkg::*;

  initial begin
    automatic int actual = 3;
    automatic int x = 1, y = 1;
    automatic DriverBridge bridge = new();
    svx_init();
    svx_load("tests.integration.ref_callback_entry");
    svx_start("ref_callback.prepare");
    repeat (20) begin
      actual = 3;
      bridge.update(actual, actual);
      if (actual != 10) $fatal(1, "ref alias not immediate: %0d", actual);
    end
    bridge.const_read(actual, actual);
    if (actual != 11) $fatal(1, "const Ref read failed");
    bridge.function_delay(actual, actual);
    if (actual != 77 || $time != 0) $fatal(1, "function delay not guarded");
    fork
      bridge.timed(x, x);
      begin #1; bridge.timed(y, y); end
      begin #1; if (x != 9) $fatal(1, "x not live"); x = 41; end
      begin #2; if (y != 9) $fatal(1, "y not live"); y = 41; end
    join
    if (x != 42 || y != 42 || $time != 3) $fatal(1, "timed frames failed");
    $display("REF_CALLBACK_TIMED_CONCURRENT_PASS");
    x = 1;
    fork
      svx_start("ref_callback.context_owner");
      begin #1; bridge.timed(x, x); end
      begin #2; if (x != 9) $fatal(1, "entry isolation Ref write not live"); x = 41; end
    join
    if (x != 42 || $time != 7) $fatal(1, "ordinary entry/Ref context isolation failed");
    $display("REF_CALLBACK_ENTRY_CONTEXT_ISOLATION_PASS");
    svx_shutdown();
    $display("REF_CALLBACK_NATIVE_PASS");
    $finish;
  end
endmodule
