`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_function_lease_tb;
  import svx_pkg::*;
  import ref_function_lease_pkg::*;
  Driver driver;
  Words words;
  int dynamic_words[];
  int assoc_words[string];
  int count, result;
  string note, string_words[$], expected_string_parent, variable_assignment_parent;
  function automatic void replace_string_queue(ref string queue[$]);
    string wire_value[$] = '{"replacement"};
    queue = wire_value;
  endfunction
  function automatic string string_baseline(ref string value, ref string queue[$]);
    replace_string_queue(queue);
    value = "held";
    value = {"native-", value};
    $display("STRING_FUNCTION_BASELINE held=%s parent=%s", value, queue[0]);
    return queue[0];
  endfunction
  function automatic string string_concat_baseline(ref string value, ref string queue[$]);
    string wire_value[$] = '{"replacement"};
    queue = {wire_value};
    value = "native-held";
    $display("STRING_CONCAT_BASELINE held=%s parent=%s", value, queue[0]);
    return queue[0];
  endfunction
  initial begin
    string_words = '{"original", "second"};
    expected_string_parent = string_concat_baseline(string_words[0], string_words);
    string_words = '{"original", "second"};
    variable_assignment_parent = string_baseline(string_words[0], string_words);
    if (expected_string_parent != "replacement") $fatal(1, "unpacked queue replacement did not detach old ref");
    svx_init(); svx_load("tests.integration.ref_function_lease_entry");
    svx_start("ref-function-lease.prepare");
    `SVX_GET_OBJECT(ref_function_lease_pkg::Driver, "ref-function-lease.driver", driver)
    if ($test$plusargs("MULTIPLE_FUNCTION_CAPTURES")) begin
      words = '{10, 20, 30};
      if (driver.pair_work(words) != 30 || words[0] != 10 || words[1] != 20 || $time != 0 ||
          _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
          _svx__ref_service_context::_svx__active_count() != 0)
        $fatal(1, "independent stable Ref helper lost values or cleanup");
      $display("REF_FUNCTION_LEASE_MULTIPLE_STABLE_PASS");
      svx_shutdown(); $finish;
    end
    words = '{10, 20, 30}; count = 7; note = "start";
    result = driver.queue_work(words, count, note);
    if (result != 32 || count != 8 || note != "start-native" || words.size() != 3 ||
        words[0] != 99 || words[1] != 10 || words[2] != 30) $fatal(1, "queue function lost detached identity");
    dynamic_words = '{10, 20, 30}; count = 7; note = "start";
    result = driver.dynamic_work(dynamic_words, count, note);
    if (result != 32 || count != 8 || note != "start-native" || dynamic_words.size() != 0)
      $fatal(1, "dynamic function lost detached identity");
    assoc_words["target"] = 20; count = 7; note = "start";
    result = driver.assoc_work(assoc_words, count, note);
    if (result != 32 || count != 8 || note != "start-native" || assoc_words["target"] != 999)
      $fatal(1, "associative function rebound a replaced key");
    words = '{10, 20, 30}; count = 5;
    if (driver.read_work(words, count) != 20 || count != 25 || words[1] != 20)
      $fatal(1, "const function capture lost original root");
    string_words = '{"original", "second"};
    driver.string_work(string_words, expected_string_parent);
    if (string_words.size() != 1 || string_words[0] != expected_string_parent)
      $fatal(1, "string function capture differs from pure SV reference behavior");
    driver.guard_work(words);
    result = driver.recover_work(words);
    if (result != 10 || words[1] != 77) $fatal(1, "function exception lost writes or later capture");
    if ($time != 0 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "function capture advanced time or retained task resources");
    svx_start("ref-function-lease.check");
    $display("REF_FUNCTION_LEASE_PASS");
    svx_shutdown(); $finish;
  end
endmodule
