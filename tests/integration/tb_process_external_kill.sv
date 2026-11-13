`include "sv/svx_pkg.sv"

module tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  initial begin
    svx_init();
    wait fork;
    disable fork;
    svx_load("tests.integration.process_external_kill");
    fork
      svx_start("process-external-kill.run");
      begin
        int index;
        wait (svx_proc_man::procs.num() == 1);
        if (!svx_proc_man::procs.first(index)) $fatal(1, "child is not registered");
        #1ns;
        if ($test$plusargs("MANAGER_KILL")) kill_proc_svx(index);
        else svx_proc_man::procs[index].kill();
        #0;
        if (svx_proc_man::procs.exists(index) ||
            svx_proc_man::completion_events.exists(index) ||
            svx_proc_man::cancel_events.exists(index))
          $fatal(1, "external kill retained process bookkeeping");
      end
    join
    svx_shutdown();
    if ($time != 2 || svx_proc_man::procs.num() != 0)
      $fatal(1, "external kill blocked await or shutdown");
    $display("PROCESS_EXTERNAL_KILL_SHUTDOWN_PASS");
    $finish;
  end
endmodule
