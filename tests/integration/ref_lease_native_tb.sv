`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_lease_native_tb;
  import svx_pkg::*;
  import ref_lease_native_pkg::*;
  Driver driver;
  Sink sink;
  Owner first_owner, second_owner;
  Sink nested_sink, other_sink;
  Words words;
  int dynamic_words[];
  int assoc_words[string];
  string string_words[$];

  task automatic scenario(ref int original, input bit cancel, input int kind);
    int previous_tails = sink.tails;
    int previous_edits = sink.edits;
    sink.phase = 0;
    fork
      begin : caller
        case (kind)
          0: driver.work(words);
          1: driver.field_work();
          2: driver.dynamic_work(dynamic_words);
          3: driver.assoc_work(assoc_words);
        endcase
      end
      begin
        wait(sink.phase == 1);
        if (original != 27) $fatal(1, "native call did not update original held element");
        if (_svx__ref_slot_store::slots.num() != 2)
          $fatal(1, "mixed Int-held call must retain only Int/String local slots");
        if (kind == 1) begin
          driver.stored.push_front(99);
          driver.stored.delete(2);
        end else if (kind == 0) begin
          words.push_front(99);
          words.delete(2);
        end else if (kind == 2) begin
          dynamic_words = new[0];
        end else begin
          assoc_words.delete("target");
          assoc_words["target"] = 99;
        end
        original = 40;
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (original != (cancel ? 40 : 48) || sink.tails != previous_tails + !cancel ||
        sink.edits != previous_edits + (cancel ? 1 : 2))
      $fatal(1, "captured native call copied value, lost live write, or ran cancelled tail");
    if (_svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "captured native call allocated or leaked migration slots");
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "captured native call retained holder endpoints or contexts");
    if (kind == 1) begin
      if (driver.stored.size() != 3 || driver.stored[0] != 99 || driver.stored[1] != 10 || driver.stored[2] != 30)
        $fatal(1, "field lease rebound to changed queue index");
    end else if (kind == 0 && (words.size() != 3 || words[0] != 99 || words[1] != 10 || words[2] != 30))
      $fatal(1, "root lease rebound to changed queue index");
    else if (kind == 2 && dynamic_words.size() != 0)
      $fatal(1, "dynamic element lease resized its old container");
    else if (kind == 3 && assoc_words["target"] != 99)
      $fatal(1, "associative element lease rebound to replacement key");
  endtask

  task automatic nested_scenario(input bit cancel);
    int previous_outer = nested_sink.tails;
    int previous_inner = other_sink.tails;
    first_owner.count = 20; second_owner.label = "start"; other_sink.phase = 0;
    fork
      begin : caller
        driver.nested_fields();
      end
      begin
        wait(other_sink.phase == 1);
        if (first_owner.count != 23 || _svx__ref_slot_store::slots.num() != 1)
          $fatal(1, "nested field-only call lost its original field or local slot");
        first_owner.count = 40; second_owner.label = "external";
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (first_owner.count != (cancel ? 40 : 44) || nested_sink.tails != previous_outer + !cancel ||
        other_sink.tails != previous_inner + !cancel || second_owner.label != (cancel ? "external" : "external-end") ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "nested field-only callback copied fields, ran cancelled tail, or leaked");
  endtask

  task automatic direct_scenario(input bit cancel);
    int previous_tails = sink.tails;
    sink.phase = 0;
    first_owner.packet.count = 20; first_owner.packet.samples[2] = 5;
    second_owner.grid[1][2] = 7; second_owner.label = "start";
    fork
      begin : caller
        driver.direct_fields();
      end
      begin
        wait(sink.phase == 1);
        if (first_owner.packet.count != 25 || first_owner.packet.samples[2] != 7 ||
            second_owner.grid[1][2] != 14 || _svx__ref_slot_store::slots.num() != 1)
          $fatal(1, "direct field-only invocation copied or migrated SV fields");
        first_owner.packet.count = 30; first_owner.packet.samples[2] = 50;
        second_owner.grid[1][2] = 40; second_owner.label = "external";
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (first_owner.packet.count != (cancel ? 30 : 70) || first_owner.packet.samples[2] != (cancel ? 50 : 69) ||
        second_owner.grid[1][2] != 40 || second_owner.label != (cancel ? "external" : "external-end") ||
        sink.tails != previous_tails + !cancel || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 || _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "direct field-only invocation lost live writes or cancel cleanup");
  endtask

  task automatic subfield_scenario(ref int original, input bit cancel);
    int previous_tails = sink.tails;
    sink.phase = 0;
    first_owner.packet.count = 0;
    first_owner.packet.samples = '{111, 222, 5};
    second_owner.grid = '{'{0, 0, 300}, '{0, 200, 7}};
    second_owner.label = "start";
    fork
      begin : caller
        driver.subfields_work(words);
      end
      begin
        wait(sink.phase == 1);
        if (original != 25 || first_owner.packet.count != 20 || first_owner.packet.samples[2] != 7 ||
            second_owner.grid[1][2] != 14 || _svx__ref_slot_store::slots.num() != 1)
          $fatal(1, "fixed field subpaths selected copies or wrong indices");
        words.delete(1);
        original = 30; first_owner.packet.samples[2] = 50; second_owner.grid[1][2] = 40;
        second_owner.label = "external";
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (original != (cancel ? 30 : 70) || first_owner.packet.samples[2] != (cancel ? 50 : 69) ||
        first_owner.packet.samples[0] != 111 || first_owner.packet.samples[1] != 222 ||
        second_owner.grid[1][2] != 40 || second_owner.grid[1][1] != 200 || second_owner.grid[0][2] != 300 ||
        second_owner.label != (cancel ? "external" : "external-end") || sink.tails != previous_tails + !cancel ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "fixed field subpaths lost aliases, external writes or cancel cleanup");
  endtask

  task automatic field_scenario(ref int original, input bit cancel);
    int previous_tails = sink.tails;
    sink.phase = 0;
    first_owner.count = 5; second_owner.count = 7; second_owner.label = "start";
    fork
      begin : caller
        driver.fields_work(words);
      end
      begin
        wait(sink.phase == 1);
        if (original != 25 || first_owner.count != 7 || second_owner.count != 14 ||
            second_owner.label != "start-field" || _svx__ref_slot_store::slots.num() != 1)
          $fatal(1, "extra SV fields did not bind original storage or migrated unnecessarily");
        words.delete(1);
        original = 30; first_owner.count = 50; second_owner.count = 40; second_owner.label = "external";
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (original != (cancel ? 30 : 70) || first_owner.count != (cancel ? 50 : 69) ||
        second_owner.count != 40 || second_owner.label != (cancel ? "external" : "external-end") ||
        words.size() != 2 || words[1] != 30 || sink.tails != previous_tails + !cancel ||
        _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "multi-owner field Ref lost live writes, aliases or cancellation cleanup");
  endtask

  task automatic string_scenario(ref string original, input bit cancel);
    int previous_tails = sink.tails;
    sink.phase = 0;
    fork
      begin : caller
        driver.string_work(string_words);
      end
      begin
        wait(sink.phase == 1);
        if (original != "initial-function-begin")
          $fatal(1, "non-first String Ref position selected the wrong native adapter");
        if (_svx__ref_slot_store::slots.num() != 1)
          $fatal(1, "aliased Int locals must share one slot and must not migrate held String");
        string_words.delete(1);
        original = "external";
        if (cancel) begin #0; disable caller; end
      end
    join
    #0;
    if (original != (cancel ? "external" : "external-end") || sink.tails != previous_tails + !cancel ||
        string_words.size() != 2 || string_words[1] != "last" ||
        _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "mixed String-held/Int-local call lost identity, aliases or cleanup");
  endtask

  initial begin
    svx_init();
    svx_load("tests.integration.ref_lease_native_entry");
    svx_start("ref-lease-native.prepare");
    `SVX_GET_OBJECT(Driver, "ref-lease-native.driver", driver)
    `SVX_GET_OBJECT(Sink, "ref-lease-native.sink", sink)
    `SVX_GET_OBJECT(Owner, "ref-lease-native.first", first_owner)
    `SVX_GET_OBJECT(Owner, "ref-lease-native.second", second_owner)
    `SVX_GET_OBJECT(Sink, "ref-lease-native.nested", nested_sink)
    `SVX_GET_OBJECT(Sink, "ref-lease-native.other", other_sink)
    if ($test$plusargs("FIELD_ONLY_CYCLE")) begin
      first_owner.count = -100;
      driver.nested_fields();
      $fatal(1, "field-only recursive call was not rejected");
    end
    if ($test$plusargs("FIELD_ONLY_TASK_IN_FUNCTION")) begin
      driver.field_function_task();
      $fatal(1, "field-only task escaped SV function callback guard");
    end
    first_owner.packet.samples[2] = 5; second_owner.grid[1][2] = 7;
    if (driver.field_function() != 5 || second_owner.grid[1][2] != 12 || $time != 0)
      $fatal(1, "field-only native function copied fields or advanced time");
    $display("REF_FIELDS_FUNCTION_PASS");
    for (int mode = 0; mode < 2; mode++) begin
      words = '{10, 20, 30};
      scenario(words[1], mode != 0, 0);
      driver.stored = '{10, 20, 30};
      scenario(driver.stored[1], mode != 0, 1);
      dynamic_words = '{10, 20, 30};
      scenario(dynamic_words[1], mode != 0, 2);
      assoc_words["target"] = 20;
      scenario(assoc_words["target"], mode != 0, 3);
    end
    words = '{10, 20, 30};
    driver.read_work(words);
    for (int mode = 0; mode < 2; mode++) begin
      string_words = '{"first", "initial", "last"};
      string_scenario(string_words[1], mode != 0);
    end
    for (int mode = 0; mode < 2; mode++) begin
      words = '{10, 20, 30};
      field_scenario(words[1], mode != 0);
    end
    for (int mode = 0; mode < 2; mode++) begin
      words = '{10, 20, 30};
      subfield_scenario(words[1], mode != 0);
    end
    for (int mode = 0; mode < 2; mode++) direct_scenario(mode != 0);
    $display("REF_FIELDS_DIRECT_PASS");
    for (int mode = 0; mode < 2; mode++) nested_scenario(mode != 0);
    $display("REF_FIELDS_NESTED_PASS");
    svx_start("ref-lease-native.check");
    svx_shutdown();
    $display("REF_LEASE_NATIVE_PASS");
    $finish;
  end
endmodule
