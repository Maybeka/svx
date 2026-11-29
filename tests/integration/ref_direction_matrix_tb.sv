`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module ref_direction_matrix_tb;
  import svx_pkg::*;
  import ref_direction_matrix_pkg::*;
  Driver receiver;
  initial begin
    int result, expected, illegal_mode;
    svx_init();
    svx_load("tests.integration.ref_direction_matrix_entry");
    svx_start("ref-direction-matrix.prepare");
    `SVX_GET_OBJECT(Driver, "ref-direction-matrix", receiver)
    if ($value$plusargs("REF_ILLEGAL_WAIT=%d", illegal_mode)) begin
      result = receiver.outer_ref(actual_value, illegal_mode);
      $fatal(1, "REF_ILLEGAL_WAIT_RETURNED %0d", result);
    end
    for (int outer = 0; outer < 4; outer++) begin
      for (int inner = 0; inner < 4; inner++) begin
        actual_value = 3; observed = -1;
        case (outer)
          0: result = receiver.outer_input(actual_value, inner);
          1: result = receiver.outer_output(actual_value, inner);
          2: result = receiver.outer_inout(actual_value, inner);
          3: result = receiver.outer_ref(actual_value, inner);
        endcase
        expected = inner == 0 ? (outer == 1 ? 4 : 3) : 9;
        if (result != expected || actual_value != (outer == 0 ? 3 : expected) ||
            observed != (outer == 3 && inner == 3 ? 9 : 3))
          $fatal(1, "direction pair %0d/%0d: result=%0d actual=%0d observed=%0d",
                 outer, inner, result, actual_value, observed);
        $display("REF_DIRECTION_MATRIX_PAIR_PASS %0d %0d", outer, inner);
      end
    end
    for (int outer = 0; outer < 4; outer++) begin
      for (int inner = 0; inner < 4; inner++) begin
        actual_value = 3; observed = -1; phase = 0;
        fork
          begin
            case (outer)
              0: receiver.outer_task_input(actual_value, inner);
              1: receiver.outer_task_output(actual_value, inner);
              2: receiver.outer_task_inout(actual_value, inner);
              3: receiver.outer_task_ref(actual_value, inner);
            endcase
          end
          begin
            wait(phase == 1);
            if (actual_value != (outer == 3 && inner == 3 ? 9 : 3))
              $fatal(1, "task direction pair %0d/%0d published a value formal before copyout", outer, inner);
          end
        join
        expected = inner == 0 ? (outer == 1 ? 4 : 3) : 10;
        if (actual_value != (outer == 0 ? 3 : expected) ||
            observed != (outer == 3 && inner == 3 ? 9 : 3))
          $fatal(1, "task direction pair %0d/%0d: actual=%0d observed=%0d", outer, inner, actual_value, observed);
        if (_svx__ref_slot_store::slots.num() != 0)
          $fatal(1, "task direction pair leaked a temporary Ref slot");
        $display("REF_DIRECTION_MATRIX_TASK_PAIR_PASS %0d %0d", outer, inner);
      end
    end
    actual_value = 3; phase = 0;
    fork
      begin : cancelled_input
        receiver.outer_task_input(actual_value, 3);
      end
      begin
        wait(phase == 1);
        #0;
        disable cancelled_input;
      end
    join
    #0;
    if (actual_value != 3 || phase != 1 || $time != 16ns || _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "cancelled value-formal Ref leaked its temporary slot or changed the original actual");
    svx_start("ref-direction-matrix.check");
    svx_shutdown();
    $display("REF_DIRECTION_MATRIX_PASS");
    $finish;
  end
endmodule
