`timescale 1ns/1ps
`include "sv/svx_defs.svh"
`ifdef DETACH_PROGRAM_CALLER
program automatic detach_tb;
`else
module detach_tb;
`endif
  import svx_pkg::*;
  import detach_pkg::*;
  Gate g;
  int value = 17;
  initial begin
    int at_return;
    if ($test$plusargs("NATIVE")) begin
      g = new();
      if ($test$plusargs("TASK")) begin
        fork child(); join_none
        $display("DETACH_TASK_AT_RETURN %0d", started);
        if (started) $fatal(1,"native task started early");
        if ($test$plusargs("PRE_KILL")) disable fork;
        wait fork;
      end
    end else begin
      svx_init(); svx_exports_pkg::initialize(); svx_load("tests.integration.detached_fork_boundary_entry");
      if ($test$plusargs("TASK")) svx_start("detach.task");
      else begin
        svx_start("detach.prepare");
        `SVX_GET_OBJECT(detach_pkg::Gate, "detach.gate", g)
      end
    end
    if (!$test$plusargs("TASK")) begin
      if ($test$plusargs("EXIT")) begin
        fork begin at_return = g.launch(); end join
      end else if ($test$plusargs("REF")) at_return = g.launch_copy(value);
      else at_return = g.launch();
      $display("DETACH_FUNCTION_AT_RETURN %0d / %0d", at_return, started);
      if (at_return != 0 || (!$test$plusargs("EXIT") && started != 0))
        $fatal(1,"detached work ran before launch returned");
      if ($test$plusargs("AFTER")) begin
        #0;
        if ($test$plusargs("TRACE_TICKET")) begin
          int i;
          $display("DETACH_BEFORE_DISABLE started=%0d process_count=%0d protected_count=%0d",
                   started, svx_proc_man::procs.num(), _svx__execution::active.num());
          if (svx_proc_man::procs.first(i))
            $display("DETACH_BRANCH_ATTACHED %0d", svx_proc_man::procs[i] != null);
        end
      end
      if ($test$plusargs("BEFORE") || $test$plusargs("AFTER")) disable fork;
    end
    #2ns;
    $display("DETACH_FINISHED %0d / %0d", started, finished);
    if ($test$plusargs("PRE_KILL") || $test$plusargs("BEFORE")) begin
      if (started != 0 || finished != 0) $fatal(1,"cancelled before first start");
    end else if ($test$plusargs("AFTER")) begin
      if (started != 1 || finished != 0) $fatal(1,"cancelled after first start");
    end else if (started != 1 || finished != 1) $fatal(1,"detached child did not complete");
    if (!$test$plusargs("NATIVE")) begin
      if (!$test$plusargs("TASK")) svx_start("detach.confirm");
      svx_shutdown();
      if (svx_proc_man::procs.num() || svx_proc_man::completion_events.num() ||
          svx_proc_man::cancel_events.num()) $fatal(1,"child bookkeeping survived");
    end
    if (value != 17) $fatal(1,"expired Ref changed the original SV actual");
    $display("DETACHED_FORK_BOUNDARY_PASS");
    $finish;
  end
  initial begin #20ns; $fatal(1,"detached operation did not settle"); end
`ifdef DETACH_PROGRAM_CALLER
endprogram
`else
endmodule
`endif
