`timescale 1ns/1ps
`include "sv/svx_defs.svh"
class ConcreteFieldWorker extends svx_proxy_ref_function_field_entry::Worker;
  function new(longint unsigned object_id);
    super.new(object_id);
  endfunction
endclass
module ref_function_field_tb;
  import svx_pkg::*;
  import ref_function_field_pkg::*;
  import svx_proxy_ref_function_field_entry::*;
  Driver driver;
  Owner owner;
  Owner other_owner;
  Sink sink;
  Words words;
  Counts counts;
  Names names;
  Row row;
  WorkerFactory#(ConcreteFieldWorker) factory;
  int count, result, total;
  string note;
  int named_count;
  string named_note;
  initial begin
    svx_init(); factory = new(); svx_load("tests.integration.ref_function_field_entry");
    svx_start("ref-function-field.prepare");
    `SVX_GET_OBJECT(ref_function_field_pkg::Driver, "ref-function-field.driver", driver)
    `SVX_GET_OBJECT(ref_function_field_pkg::Owner, "ref-function-field.owner", owner)
    `SVX_GET_OBJECT(ref_function_field_pkg::Sink, "ref-function-field.sink", sink)
    `SVX_GET_OBJECT(ref_function_field_pkg::Owner, "ref-function-field.other", other_owner)
    count = 7; note = "start";
    result = driver.work(count, note);
    if (result != 27 || count != 8 || note != "start-native" || owner.words.size() != 0 ||
        driver.stored[1] != 77 || owner.names[0] != "replacement")
      $fatal(1, "function field capture lost identity, roots or exception writes");
    named_count = 11; named_note = "named";
    result = driver.work_named(named_count, named_note);
    if (result != 13 || named_count != 13 || named_note != "named-forwarded" ||
        count != 8 || note != "start-native")
      $fatal(1, "parameter-name sharing lost independent original Ref variables");
    $display("REF_FUNCTION_FIELD_PARAMETER_NAMES_PASS");
    owner.words = '{10, 20, 30}; words = '{1, 2, 3}; count = 7; note = "again";
    result = driver.roots(words, count, note);
    if (result != 27 || count != 8 || note != "again-native" || words.size() != 3 ||
        owner.words.size() != 0) $fatal(1, "function field capture lost original moving root");
    owner.counter = 7; owner.fixed_values = '{10, 20}; total = 4;
    if (driver.plain(0, count, total) != 35 || count != 8 || total != 39 ||
        owner.counter != 8 || owner.fixed_values[1] != 27)
      $fatal(1, "ref-free function lost fixed field aliases");
    $display("REF_FUNCTION_FIELD_PLAIN_FIXED_PASS");
    owner.counter = 7; owner.words = '{10, 20, 30}; total = 4;
    if (driver.plain(1, count, total) != 35 || count != 8 || total != 39 ||
        owner.counter != 8 || owner.words[1] != 27)
      $fatal(1, "ref-free function lost stable dynamic field aliases");
    $display("REF_FUNCTION_FIELD_PLAIN_DYNAMIC_PASS");
    owner.counter = 7; owner.fixed_values = '{10, 20};
    if (Hooks::plain(0) != 35 || owner.fixed_values[1] != 27)
      $fatal(1, "static ref-free function lost fixed field aliases");
    owner.counter = 7; owner.words = '{10, 20, 30};
    if (Hooks::plain(1) != 35 || owner.words[1] != 27)
      $fatal(1, "static ref-free function lost stable dynamic field aliases");
    $display("REF_FUNCTION_FIELD_PLAIN_STATIC_PASS");
    owner.counter = 7; owner.words = '{10, 20, 30};
    if (driver.bare() != 35 || owner.words[1] != 27)
      $fatal(1, "zero-argument instance function lost dynamic field aliases");
    owner.counter = 7; owner.words = '{10, 20, 30};
    if (Hooks::bare() != 35 || owner.words[1] != 27)
      $fatal(1, "zero-argument static function lost dynamic field aliases");
    $display("REF_FUNCTION_FIELD_ZERO_ARGUMENT_PASS");
    owner.names = '{"plain"};
    if (driver.rename() != "native-plain" || owner.names[0] != "native-plain")
      $fatal(1, "ref-free instance function lost String element writes");
    owner.names = '{"static"};
    if (Hooks::rename() != "native-static" || owner.names[0] != "native-static")
      $fatal(1, "ref-free static function lost String element writes");
    $display("REF_FUNCTION_FIELD_PLAIN_STRING_PASS");
    owner.words = '{10, 20, 30}; owner.names = '{"plain"}; owner.counter = 7; total = 4;
    if (driver.plain(2, count, total) != 51 || total != 55 || owner.words[0] != 30 ||
        owner.words[1] != 21 || owner.names[0] != "plain-native")
      $fatal(1, "multiple independent fields lost native Ref binding");
    owner.words = '{10, 20, 30}; owner.names = '{"plain"};
    if (Hooks::plain(2) != 51 || owner.words[0] != 30 || owner.words[1] != 21 || owner.names[0] != "plain-native")
      $fatal(1, "static multiple independent fields lost native Ref binding");
    words = '{10, 20, 30}; owner.names = '{"plain"};
    if (driver.multi(words) != 51 || words[0] != 30 || words[1] != 21 || owner.names[0] != "plain-native")
      $fatal(1, "multiple independent root elements lost native Ref binding");
    $display("REF_FUNCTION_FIELD_MULTIPLE_STABLE_PASS");
    owner.words = '{10, 20, 30}; other_owner.words = '{10, 20, 30}; other_owner.names = '{"plain"}; total = 4;
    if (driver.plain(3, count, total) != 51 || owner.words[0] != 30 || other_owner.words[1] != 21 ||
        other_owner.names[0] != "plain-native") $fatal(1, "cross-owner independent fields lost native binding");
    owner.words = '{10, 20, 30}; owner.names = '{"plain"}; total = 4;
    row.grid[0] = 10; row.grid[1] = 20; owner.rows = '{row};
    if (driver.plain(4, count, total) != 51 || owner.words[0] != 30 || owner.rows[0].grid[1] != 21 ||
        owner.rows[0].grid[0] != 10) $fatal(1, "nested stable path lost fixed array element identity");
    $display("REF_FUNCTION_FIELD_MULTIPLE_NESTED_PASS");
    owner.words = '{10, 20, 30}; owner.names = '{"plain"}; total = 4;
    row.grid[0] = 10; row.grid[1] = 20; owner.rows = '{row};
    if (driver.plain(5, count, total) != 41 || owner.words[0] != 11 || owner.rows[0].grid[1] != 30 ||
        owner.rows[0].grid[0] != 10) $fatal(1, "first deep Ref element lost identity or repeated alias");
    $display("REF_FUNCTION_FIELD_FIRST_DEEP_PASS");
    words = '{10, 20, 30}; counts["selected"] = 20; names = '{"key"};
    if (driver.keyed(words, counts, names) != 51 || words[0] != 30 || counts["selected"] != 21 ||
        names[0] != "key-native") $fatal(1, "associative or forwarded independent roots lost native identity");
    words = '{10, 20, 30}; names = '{"first", "second"};
    driver.string_pair(words, names);
    if (names[0] != "10:first" || names[1] != "10:second")
      $fatal(1, "Input capture blocked differently typed independent Ref arguments");
    words = '{10, 20, 30}; owner.names = '{"directions"};
    if (driver.directions(words) != 51 || words[0] != 30 || words[1] != 21 ||
        owner.names[0] != "directions-native") $fatal(1, "independent elements lost parameter directions");
    $display("REF_FUNCTION_FIELD_MULTIPLE_DIRECTIONS_PASS");
    words = '{10, 20, 30}; names = '{"view"};
    if (driver.multi_view(words, names) != 51 || words[0] != 30 || words[1] != 21 ||
        names[0] != "view-native") $fatal(1, "multiple elements lost identity through generated instance views");
    $display("REF_FUNCTION_FIELD_MULTIPLE_VIEWS_PASS");
    owner.words = '{10, 20, 30}; count = 7;
    if (Hooks::rooted(count) != 35 || count != 8 || owner.words[1] != 27)
      $fatal(1, "static Ref function lost external field or original root");
    $display("REF_FUNCTION_FIELD_STATIC_ROOT_PASS");
    owner.words = '{10, 20, 30}; count = 7;
    if (Hooks::rooted_again(count) != 35 || count != 8 || owner.words[1] != 27)
      $fatal(1, "shared static controller lost external field or original root");
    $display("REF_FUNCTION_FIELD_SHARED_STATIC_CONTROLLER_PASS");
    owner.words = '{10, 20, 30}; words = '{1, 2, 3}; count = 7;
    if (Hooks::rooted_words(words, count) != 35 || count != 8 || owner.words[1] != 27 ||
        words.size() != 3 || words[0] != 1 || words[2] != 3)
      $fatal(1, "static function lost multiple typed roots or controller state");
    $display("REF_FUNCTION_FIELD_STATIC_TYPED_ROOTS_PASS");
    if ($time != 0 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "function field capture advanced time or retained resources");
    words = '{10, 20, 30}; owner.names = '{"plain"};
    driver.multi_task(words);
    if ($time != 1 || words[0] != 30 || words[1] != 21 || owner.names[0] != "plain-native" ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "multiple independent task elements lost live values or cleanup");
    $display("REF_FUNCTION_FIELD_MULTIPLE_STABLE_TASK_PASS");
    words = '{10, 20, 30}; owner.names = '{"cancel"};
    fork begin : cancelled
      driver.multi_task(words);
      $fatal(1, "cancelled independent-element call returned");
    end join_none
    wait (sink.entered == 2);
    disable cancelled;
    #0;
    if ($time != 1 || words[0] != 10 || words[1] != 20 || owner.names[0] != "cancel" ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "cancelled independent-element call retained resources or performed tail writes");
    driver.multi_task(words);
    if ($time != 2 || words[0] != 30 || words[1] != 21 || owner.names[0] != "cancel-native")
      $fatal(1, "independent-element call could not recover after disable");
    $display("REF_FUNCTION_FIELD_MULTIPLE_CANCEL_PASS");
    words = '{10, 20, 30}; owner.names = '{"live"};
    fork
      driver.multi_task(words, 1);
      begin #0.5; words[1] = 22; end
    join
    if ($time != 3 || words[0] != 32 || words[1] != 23 || owner.names[0] != "live-native")
      $fatal(1, "independent Ref element was copied across native wait");
    $display("REF_FUNCTION_FIELD_MULTIPLE_LIVE_PASS");
    words = '{10, 20, 30}; names = '{"view"};
    driver.multi_view_task(words, names);
    if ($time != 4 || words[0] != 30 || words[1] != 21 || names[0] != "view-native")
      $fatal(1, "multiple elements lost identity through generated task views");
    words = '{10, 20, 30}; names = '{"cancel"};
    fork begin : cancelled_views
      driver.multi_view_task(words, names);
      $fatal(1, "cancelled generated views returned");
    end join_none
    wait (sink.entered == 6);
    disable cancelled_views;
    #0;
    if ($time != 4 || words[0] != 10 || words[1] != 20 || names[0] != "cancel" ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "cancelled multi-element views retained resources or performed tail writes");
    driver.multi_view_task(words, names);
    if ($time != 5 || words[0] != 30 || words[1] != 21 || names[0] != "cancel-native")
      $fatal(1, "multi-element views could not recover after disable");
    $display("REF_FUNCTION_FIELD_MULTIPLE_VIEW_CANCEL_PASS");
    svx_start("ref-function-field.check");
    $display("REF_FUNCTION_FIELD_PASS");
    svx_shutdown(); $finish;
  end
endmodule
