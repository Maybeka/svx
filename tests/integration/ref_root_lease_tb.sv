`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_root_lease_tb;
  import svx_pkg::*;
  import ref_root_lease_pkg::*;
  Driver driver;
  Sink sink;
  Owner owner;
  Words words;
  int count;
  packet_t packet;
  string note;

  task automatic scenario(ref int original, input bit cancel, input int kind);
    int previous_tails = sink.tails;
    bit fields = kind == 1;
    sink.phase = 0; count = 5; packet.samples = '{111, 7, 333}; note = "start";
    owner.count = 7; owner.note = "start";
    fork
      begin : caller
        case (kind)
          0: driver.work(words, count, packet, note, count);
          1: driver.field_work(words, count);
          2: driver.self_work(count, packet, note, count);
          3: driver.owner_work(count, packet, note, count);
        endcase
      end
      begin
        wait(sink.phase == 1);
        if (original != 25 || count != 7 || (fields ? owner.count : packet.samples[1]) != 14 ||
            (fields ? owner.note : note) != "start-begin" ||
            _svx__ref_slot_store::slots.num() != 1)
          $fatal(1, "captured/root mixed native call copied actuals or allocated root slots");
        if (kind == 2) driver.stored.delete(1);
        else if (kind == 3) owner.words.delete(1);
        else words.delete(1);
        original = 30; count = 50; packet.samples[1] = 40; note = "external";
        owner.count = 40; owner.note = "external";
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (original != (cancel ? 30 : 70) || count != (cancel ? 50 : 69) || packet.samples[1] != 40 ||
        packet.samples[0] != 111 || packet.samples[2] != 333 ||
        (fields ? owner.note : note) != (cancel ? "external" : "external-end") ||
        owner.count != 40 || sink.tails != previous_tails + !cancel)
      $fatal(1, "captured/root mixed native call lost live writes or ran cancelled tail");
    if ((kind == 2 && (driver.stored.size() != 2 || driver.stored[0] != 10 || driver.stored[1] != 30)) ||
        (kind == 3 && (owner.words.size() != 2 || owner.words[0] != 10 || owner.words[1] != 30)) ||
        (kind < 2 && (words.size() != 2 || words[0] != 10 || words[1] != 30)) ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "captured/root mixed call lost detached identity or leaked native state");
  endtask

  initial begin
    svx_init();
    svx_load("tests.integration.ref_root_lease_entry");
    svx_start("ref-root-lease.prepare");
    `SVX_GET_OBJECT(ref_root_lease_pkg::Driver, "ref-root-lease.driver", driver)
    `SVX_GET_OBJECT(ref_root_lease_pkg::Sink, "ref-root-lease.sink", sink)
    `SVX_GET_OBJECT(ref_root_lease_pkg::Owner, "ref-root-lease.owner", owner)
    words = '{10, 20, 30}; scenario(words[1], 0, 0);
    words = '{10, 20, 30}; scenario(words[1], 1, 0);
    words = '{10, 20, 30}; scenario(words[1], 0, 1);
    words = '{10, 20, 30}; scenario(words[1], 1, 1);
    driver.stored = '{10, 20, 30}; scenario(driver.stored[1], 0, 2);
    driver.stored = '{10, 20, 30}; scenario(driver.stored[1], 1, 2);
    owner.words = '{10, 20, 30}; scenario(owner.words[1], 0, 3);
    owner.words = '{10, 20, 30}; scenario(owner.words[1], 1, 3);
    words = '{10, 20, 30}; count = 5;
    driver.read_work(words, count);
    if (count != 25 || words[1] != 20) $fatal(1, "const-held/writable-root call failed");
    words = '{10, 20, 30};
    driver.rebuild_work(words);
    if (words.size() != 4 || words[0] != 99 || words[1] != 10 || words[2] != 30 || words[3] != 55)
      $fatal(1, "whole-root queue mutation was not preserved");
    svx_start("ref-root-lease.check");
    $display("REF_ROOT_LEASE_PASS");
    svx_shutdown(); $finish;
  end
endmodule
