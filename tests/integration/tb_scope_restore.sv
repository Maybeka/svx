`include "sv/svx_pkg.sv"

module scope_caller;
  import "DPI-C" context task svx_scope_restore_probe(input string caller, input real duration, output int result);
  task automatic probe(string caller, real duration, time expected_return);
    int result;
    svx_scope_restore_probe(caller, duration, result);
    if (result != 1 || $time != expected_return)
      $fatal(2, "wrong scope or return time for %s: result=%0d time=%0t", caller, result, $time);
    $display("SCOPE_RETURN %s %0t", caller, $time);
  endtask
endmodule

module tb;
  import "DPI-C" function int svx_probe_cancelled_scopes();
  scope_caller a(), b(), c();

  initial begin
    fork
      begin : first
        a.probe("tb.a", 3.0, 3ns);
        if ($test$plusargs("CANCEL")) $fatal(2, "SCOPE_DISABLED_CODE_RESUMED");
      end
      begin #1ns; b.probe("tb.b", 4.0, 5ns); end
      begin #2ns; c.probe("tb.c", 2.0, 4ns); end
      begin
        if ($test$plusargs("CANCEL")) begin
          #2500ps;
          disable first;
        end
      end
    join
    if (svx_probe_cancelled_scopes() != int'($test$plusargs("CANCEL")))
      $fatal(2, "scope restoration on disabled return did not match");
    $display("SVX_SCOPE_RESTORE_PASS");
    $finish;
  end
endmodule
