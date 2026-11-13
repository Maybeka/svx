`include "sv/svx_pkg.sv"

module protected_execution_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;

  task automatic require_clean();
    #0;
    if (svx_proc_man::procs.num() != 0 || _svx__execution::active.num() != 0 ||
        svx_proc_man::cancel_events.num() != 0 ||
        _svx__execution_ownership::parents.num() != 0 ||
        svx_callback_contexts::inherited.num() != 0 ||
        svx_callback_contexts::process_indices.num() != 0)
      $fatal(1, "protected execution retained state: procs=%0d jobs=%0d cancel=%0d ancestry=%0d contexts=%0d indices=%0d",
             svx_proc_man::procs.num(), _svx__execution::active.num(),
             svx_proc_man::cancel_events.num(), _svx__execution_ownership::parents.num(),
             svx_callback_contexts::inherited.num(), svx_callback_contexts::process_indices.num());
  endtask

  initial begin
    process victim;
    _svx__execution_job queued;
    svx_init();
    svx_load("tests.integration.protected_execution_entry");
    // No scheduler yield between submission and cancellation: the queued job
    // must not enter native code (there is deliberately no callback frame).
    queued = new(null, 0);
    _svx__execution::submit(queued);
    svx_proc_man::request_cancel(queued.index);
    wait (queued.done);
    if (queued.ok || queued.error != "SVX_REF_CANCELLED" || $time != 0)
      $fatal(1, "pending-start cancellation failed");
    $display("PROTECTED_PENDING_CANCEL_PASS");

    fork
      begin
        victim = process::self();
        svx_start("protected-execution.detached");
        $fatal(1, "killed root resumed");
      end
      begin
        #1ns;
        victim.kill();
        require_clean();
      end
    join
    $display("PROTECTED_NESTED_DETACHED_CANCEL_PASS");
    fork
      begin : joined_scope
        svx_start("protected-execution.joined");
      end
      svx_start("protected-execution.survivor");
      begin
        #1ns;
        disable joined_scope;
      end
    join
    if ($time != 4) $fatal(1, "nested cancellation delayed independent survivor");
    require_clean();
    svx_start("protected-execution.check");
    $display("PROTECTED_NESTED_JOIN_CANCEL_PASS");

    svx_start("protected-execution.normal-detach");
    #2ns;
    svx_start("protected-execution.check-normal");
    require_clean();
    svx_shutdown();
    require_clean();
    $display("PROTECTED_EXECUTION_PASS");
    $finish;
  end
endmodule
