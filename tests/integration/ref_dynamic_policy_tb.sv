`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_dynamic_policy_tb;
  import svx_pkg::*;
  import ref_dynamic_policy_pkg::*;
  Driver driver;
  Words words;
  int dynamic_words[], assoc_words[string], count;
  task automatic exercise(input bit task_mode, input bit enabled);
    words = '{10}; dynamic_words = '{20}; assoc_words["key"] = 30; count = 1;
    if (task_mode) driver.task_work(words, dynamic_words, assoc_words, count);
    else driver.work(words, dynamic_words, assoc_words, count);
    if (count != 4 || words.size() != 2 || words[1] != 40)
      $fatal(1, "ordinary Ref or whole container blocked by policy");
    if (words[0] != (enabled ? 14 : 11) || dynamic_words[0] != 80 ||
        assoc_words["key"] != (enabled ? 35 : 32))
      $fatal(1, "dynamic element consent was not enforced");
  endtask
  initial begin
    svx_init(); svx_load("tests.integration.ref_dynamic_policy_entry");
    svx_start("ref-dynamic-policy.prepare");
    `SVX_GET_OBJECT(ref_dynamic_policy_pkg::Driver, "ref-dynamic-policy.driver", driver)
    exercise(0, 0); exercise(1, 0);
    if (driver.stored[0] != 52 || driver.fixed_words[0] != 66)
      $fatal(1, "default field/fixed policy mismatch");
    svx_start("ref-dynamic-policy.enable");
    exercise(0, 1); exercise(1, 1);
    if (driver.stored[0] != 60 || driver.fixed_words[0] != 72 || $time != 0 ||
        _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "consented Ref cleanup or timing mismatch");
    svx_start("ref-dynamic-policy.check");
    $display("REF_DYNAMIC_POLICY_PASS");
    svx_shutdown(); $finish;
  end
endmodule
