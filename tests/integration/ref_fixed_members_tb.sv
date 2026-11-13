`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_fixed_members_tb;
  import svx_pkg::*;
  import ref_fixed_members_pkg::*;
  Driver driver;
  DerivedDriver target;
  Sink sink;
  packet_t packet;
  int words[4];
  initial begin
    svx_init();
    svx_load("tests.integration.ref_fixed_members_entry");
    svx_start("ref-fixed-members.prepare");
    `SVX_GET_OBJECT(Driver, "ref-fixed-members", driver)
    `SVX_GET_OBJECT(DerivedDriver, "ref-fixed-members.target", target)
    `SVX_GET_OBJECT(Sink, "ref-fixed-members.sink", sink)
    sink.bias = 7;
    packet.count = 3; packet.nested.count = 10;
    driver.stored.count = 20; driver.stored.nested.count = 30;
    packet.samples = '{1, 2, 3}; packet.records[1].count = 20;
    driver.stored.samples = '{11, 12, 13};
    driver.grid = '{'{10, 20, 30}, '{40, 50, 60}};
    driver.apply(packet);
    if (packet.count != 8 || packet.nested.count != 26 ||
        driver.stored.count != 25 || driver.stored.nested.count != 46)
      $fatal(1, "fixed member function forwarded a copy or wrong member");
    if (packet.samples[2] != 8 || packet.records[1].count != 25 ||
        driver.stored.samples[1] != 17 || driver.grid[1][2] != 65 ||
        packet.samples[0] != 101 || driver.grid[0][0] != 110)
      $fatal(1, "fixed array/struct path selected a copy or wrong index");
    words = '{1, 2, 3, 4};
    driver.apply_array(words);
    if (words[0] != 6 || words[1] != 2 || words[2] != 3 || words[3] != 9)
      $fatal(1, "fixed root array elements lost aliases or checked helper forwarding");
    $display("REF_FIXED_MEMBERS_FUNCTION_PASS");
    driver.phase = 0;
    fork
      driver.apply_task(packet);
      begin
        wait(driver.phase == 1);
        if (packet.nested.count != 28) $fatal(1, "fixed member task did not alias the original struct");
        packet.nested.count = 40;
      end
    join
    if (packet.nested.count != 43 || driver.stored.nested.count != 51 || driver.tails != 1)
      $fatal(1, "fixed member task lost external writes or field forwarding");
    $display("REF_FIXED_MEMBERS_TASK_PASS");
    driver.phase = 0;
    fork
      begin : caller
        driver.apply_task(packet);
      end
      begin
        wait(driver.phase == 1);
        #0;
        disable caller;
      end
    join
    #0;
    if (packet.nested.count != 45 || driver.tails != 1 || $time != 1ns ||
        _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "fixed member cancellation copied back, leaked, or ran a tail");
    driver.phase = 0;
    fork
      driver.array_task(words);
      begin
        wait(driver.phase == 1);
        if (words[3] != 11) $fatal(1, "fixed root array task did not alias the original element");
        words[3] = 40;
      end
    join
    if (words[3] != 43 || driver.grid[0][1] != 25 || driver.tails != 2)
      $fatal(1, "fixed array task lost live write or projected multidimensional path");
    driver.phase = 0;
    fork
      begin : array_caller
        driver.array_task(words);
      end
      begin
        wait(driver.phase == 1);
        #0;
        disable array_caller;
      end
    join
    #0;
    if (words[3] != 45 || driver.tails != 2 || $time != 2ns || _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "fixed array cancellation ran a tail or leaked a slot");
    $display("REF_FIXED_ARRAYS_PASS");
    target.stored.count = 70; target.stored.nested.count = 80;
    target.grid[0][2] = 100;
    driver.apply_remote(packet);
    if (packet.count != 23 || sink.calls != 1 || packet.nested.count != 56 || driver.stored.count != 30 ||
        target.stored.count != 70 || target.stored.nested.count != 80)
      $fatal(1, "remote function copied Ref, selected hidden derived method, or used target field instead of source field");
    target.phase = 0;
    fork
      driver.remote_task(packet);
      begin
        wait(target.phase == 1);
        if (packet.nested.count != 58) $fatal(1, "remote task did not alias source member");
        packet.nested.count = 60;
      end
    join
    if (packet.nested.count != 63 || driver.grid[0][2] != 35 || target.grid[0][2] != 100 ||
        target.tails != 1 || driver.tails != 2)
      $fatal(1, "remote task lost original actual or receiver identity");
    target.phase = 0;
    fork
      begin : remote_caller
        driver.remote_task(packet);
      end
      begin
        wait(target.phase == 1);
        #0;
        disable remote_caller;
      end
    join
    #0;
    if (packet.nested.count != 65 || target.tails != 1 || $time != 3ns ||
        _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "remote cancellation ran a native tail or leaked Ref storage");
    $display("REF_OTHER_RECEIVER_PASS");
    sink.phase = 0;
    fork
      driver.foreign_task(packet);
      begin
        wait(sink.phase == 1);
        if (packet.nested.count != 72) $fatal(1, "unrelated receiver did not use original Ref or its own state");
        packet.nested.count = 80;
      end
    join
    if (packet.nested.count != 83 || driver.stored.count != 40 || sink.tails != 1 || sink.calls != 2)
      $fatal(1, "unrelated receiver task lost live writes or source field");
    sink.phase = 0;
    fork
      begin : foreign_caller
        driver.foreign_task(packet);
      end
      begin
        wait(sink.phase == 1);
        #0;
        disable foreign_caller;
      end
    join
    #0;
    if (packet.nested.count != 90 || sink.tails != 1 || $time != 4ns ||
        _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "unrelated receiver cancellation ran a tail or leaked Ref storage");
    $display("REF_UNRELATED_RECEIVER_PASS");
    svx_start("ref-fixed-members.check");
    svx_shutdown();
    $display("REF_FIXED_MEMBERS_PASS");
    $finish;
  end
endmodule
