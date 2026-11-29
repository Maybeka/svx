`timescale 1ns/1ps
program automatic join_region;
  import svx_pkg::*;
  import detach_pkg::*;
  initial begin
    int mode = $test$plusargs("ANY") ? 1 : ($test$plusargs("AWAIT") ? 2 : 0);
    int last_id;
    svx_init(); svx_exports_pkg::initialize(); svx_load("tests.integration.join_region_entry");
    fork
      begin
        if ($test$plusargs("BRIDGE")) svx_start("audit.join");
        else begin
          case (mode)
            0: fork child(); begin mark(0); #2ns; mark(1); end join
            1: fork child(); begin mark(0); #2ns; mark(1); end join_any
            2: begin
              fork child(); begin mark(0); #2ns; mark(1); end join_none
              wait fork;
            end
          endcase
          mark(1);
        end
      end
    join_none
    if (started != 0) $fatal(1,"ran before parent yielded");
    #0;
    $display("JOIN_PREFIX %0d/%0d", started, finished);
    if (started != 2 || finished != 0) $fatal(1,"join children missed caller domain");
    last_id = svx_proc_man::curr_id;
    if ($test$plusargs("KILL")) disable fork;
    #1500ps;
    $display("JOIN_MID %0d/%0d", started, finished);
    if (finished != ($test$plusargs("KILL") ? 0 : 1 + (mode == 1))) $fatal(1,"early return or leaked descendant");
    #1ns;
    if (finished != ($test$plusargs("KILL") ? 0 : 3)) $fatal(1,"wrong final state");
    if ($test$plusargs("CLEANUP_FORK") && svx_proc_man::curr_id != last_id)
      $fatal(1,"closing join allocated a new child");
    svx_shutdown(); $display("JOIN_REGION_PASS"); $finish;
  end
endprogram
