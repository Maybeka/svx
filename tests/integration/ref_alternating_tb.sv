`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_alternating_tb;
  import svx_pkg::*;
  ref_alternating_pkg::A receiver;
  ref_alternating_pkg::C native_receiver;
  initial begin
    automatic int count = 3;
    int result;
    int previous, total;
    int words[$] = '{7};
    ref_alternating_pkg::A peer;
    svx_init();
    // SVX_GENERATED_STARTUP
    svx_load("tests.integration.ref_alternating_entry");
    svx_start("ref-alternating.prepare");
    `SVX_GET_OBJECT(ref_alternating_pkg::A, "ref-alternating", receiver)
    if (!$cast(native_receiver, receiver)) $fatal(1, "alternating receiver has no native C portion");
    result = native_receiver.forward(count, 0);
    if (count != 15 || result != 15) $fatal(1, "Python-introduced Ref method lost original SV actual");
    count = 3;
    result = native_receiver.forward(count, 1);
    if (count != 3 || result != 32 || native_receiver.b_value != 32)
      $fatal(1, "Python-introduced Ref method lost projected member actual");
    native_receiver.b_value = 20;
    $display("REF_ALTERNATING_PYTHON_NEW_FUNCTION_PASS");
    result = receiver.step(count, 2, 0);
    if (count != 1115 || result != 1115) $fatal(1, "alternating function ref chain changed identity/order");
    $display("REF_ALTERNATING_FUNCTION_PASS");
    count = 3;
    result = receiver.step(count, 2, 5);
    if (count != 1005 || result != 1005) $fatal(1, "explicit A method did not select the original SV implementation");
    count = 3;
    result = receiver.step(count, 2, 6);
    if (count != 1015 || result != 1015) $fatal(1, "explicit Python B method lost its qualified A super call");
    $display("REF_ALTERNATING_EXPLICIT_ANCESTOR_FUNCTION_PASS");
    receiver.edit_queue(words);
    if (words.size() != 5 || words[0] != 7 || words[1] != 1 || words[2] != 10 ||
        words[3] != 100 || words[4] != 1000) $fatal(1, "alternating queue ref was copied or reordered");
    peer = receiver;
    receiver.clear(peer);
    if (peer != null) $fatal(1, "alternating class handle ref did not update its original actual");
    count = 3; previous = -7; total = 1;
    result = receiver.mixed(count, 2, previous, total);
    if (count != 1115 || result != 1115 || previous != 1113 || total != 1116)
      $fatal(1, "alternating Ref/Input/Output/Inout contract or copyout mismatch");
    $display("REF_ALTERNATING_TYPES_DIRECTIONS_PASS");
    count = 3; previous = -7; total = 1; receiver.phase = 0;
    fork
      receiver.mixed_task(count, 2, previous, total);
      begin
        wait(receiver.phase == 1);
        if (count != 5 || previous != -7 || total != 1)
          $fatal(1, "mixed task Ref was copied or Output/Inout published before return");
        count = 40;
        previous = 90;
        total = 90;
      end
    join
    if (count != 1151 || previous != 1113 || total != 1152)
      $fatal(1, "mixed task did not preserve live Ref and delayed value copyout");
    $display("REF_ALTERNATING_MIXED_TASK_PASS");
    for (int mode = 1; mode <= 4; mode++) begin
      svx_start("ref-alternating.reset-fields");
      count = 3;
      result = receiver.step(count, 2, mode);
      if (count != 1003) $fatal(1, "forwarded field unexpectedly replaced the original formal");
      case (mode)
        1: if (result != 1132) $fatal(1, "B projected member result mismatch");
        2: if (result != 1142) $fatal(1, "C member result mismatch");
        3: if (result != 1152) $fatal(1, "D Python-local member result mismatch");
        4: if (result != 1122) $fatal(1, "A inherited member result mismatch");
      endcase
      svx_start("ref-alternating.check-fields");
    end
    count = 3; receiver.phase = 0;
    fork
      receiver.advance(count, 2, 0);
      begin
        wait(receiver.phase == 1);
        if (count != 5) $fatal(1, "alternating task passed a copy");
        count = 40;
      end
    join
    if (count != 1151 || receiver.tails != 1) $fatal(1, "alternating task lost ref identity or order");
    $display("REF_ALTERNATING_TASK_PASS");
    for (int mode = 1; mode <= 4; mode++) begin
      svx_start("ref-alternating.reset-fields");
      count = 3; receiver.phase = 0;
      fork
        receiver.advance(count, 2, mode);
        begin
          wait(receiver.phase == 1);
          case (mode)
            1: begin
              if (native_receiver.b_value != 22) $fatal(1, "B field ref was copied");
              native_receiver.b_value = 40;
            end
            2: begin
              if (native_receiver.c_value != 32) $fatal(1, "C field ref was copied");
              native_receiver.c_value = 40;
            end
            3: svx_start("ref-alternating.observe-local");
            4: begin
              if (receiver.a_value != 12) $fatal(1, "A field ref was copied");
              receiver.a_value = 40;
            end
          endcase
        end
      join
      if (count != 1003 || receiver.tails != mode + 1) $fatal(1, "alternating field task order mismatch");
      svx_start("ref-alternating.check-fields");
    end
    count = 3; receiver.phase = 0;
    fork
      receiver.advance(count, 2, 11);
      begin
        wait(receiver.phase == 1);
        if (count != 5) $fatal(1, "qualified ancestor task copied its actual");
        count = 40;
      end
    join
    if (count != 1041 || receiver.tails != 6) $fatal(1, "qualified ancestor task selected B/C implementations");
    $display("REF_ALTERNATING_EXPLICIT_ANCESTOR_TASK_PASS");
    count = 3; receiver.phase = 0;
    svx_start("ref-alternating.reset-fields");
    fork
      begin : local_caller
        receiver.advance(count, 2, 10);
      end
      begin
        wait(receiver.phase == 1);
        svx_start("ref-alternating.observe-local");
        #0;
        disable local_caller;
      end
    join
    #0;
    if (_svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "cancelled local-field slot was not reclaimed before another Python entry");
    svx_start("ref-alternating.check-local-cancel");
    if (count != 3 || receiver.tails != 6 || _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "alternating local-field cancellation leaked a slot or ran a tail");
    count = 3; receiver.phase = 0;
    fork
      begin : ancestor_caller
        receiver.advance(count, 2, 12);
      end
      begin
        wait(receiver.phase == 1);
        #0;
        disable ancestor_caller;
      end
    join
    #0;
    if (count != 5 || receiver.tails != 6) $fatal(1, "cancelled qualified ancestor task executed a tail");
    count = 3; receiver.phase = 0;
    fork
      begin : caller
        receiver.advance(count, 2, 9);
      end
      begin
        wait(receiver.phase == 1);
        #0;
        disable caller;
      end
    join
    #0;
    svx_start("ref-alternating.check");
    if (count != 5 || receiver.tails != 6) $fatal(1, "alternating cancelled native tail ran");
    if (ref_alternating_pkg::allocations != 1) $fatal(1, "alternating object was constructed twice");
    if ($time != 7ns) $fatal(1, "cancellation advanced through an abandoned native delay");
    count = 3; receiver.phase = 0;
    fork
      native_receiver.forward_task(count, 0);
      begin
        wait(receiver.phase == 1);
        if (count != 5) $fatal(1, "Python-introduced task copied its original Ref");
        count = 40;
      end
    join
    if (count != 51 || receiver.tails != 7 || $time != 8ns)
      $fatal(1, "Python-introduced task lost live ancestor forwarding");
    $display("REF_ALTERNATING_PYTHON_NEW_TASK_PASS");
    count = 3; receiver.phase = 0;
    fork
      begin : introduced_caller
        native_receiver.forward_task(count, 9);
      end
      begin
        wait(receiver.phase == 1);
        #0;
        disable introduced_caller;
      end
    join
    #0;
    if (count != 5 || receiver.tails != 7 || $time != 8ns)
      $fatal(1, "cancelled Python-introduced task ran its native or Python tail");
    if (_svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "Python-introduced task leaked native Ref slots");
    svx_start("ref-alternating.check-introduced");
    svx_shutdown();
    $display("REF_ALTERNATING_PASS");
    $finish;
  end
endmodule
