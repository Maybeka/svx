`timescale 1ns/1ps
module ref_mixed_roots_tb;
  import svx_pkg::*;
  import svx_proxy_ref_mixed_roots_entry::*;
  int value;
  int input_value, output_value, inout_value;
  initial begin
    svx_init(); svx_load("tests.integration.ref_mixed_roots_entry");
    svx_start("ref-mixed-roots.prepare");
    _svx__ref_slot_store::next_id = (64'd1 << 40) + 7;
    value = 5; input_value = 10; output_value = -1; inout_value = 4;
    if (Hooks::value_directions(value, input_value, output_value, inout_value) != 38 ||
        value != 8 || input_value != 10 || output_value != 12 || inout_value != 6)
      $fatal(1, "mixed Ref violated value-formal copy boundaries");
    value = 20;
    if (Hooks::apply(value, value) != 55 || value != 23)
      $fatal(1, "mixed Ref static callback mismatch");
    fork
      Hooks::wait_value(value, value);
      begin
        #1500ps;
        if (value != 24) $fatal(1, "mixed Ref static callback copied original");
      end
    join
    if (value != 26) $fatal(1, "mixed Ref task mismatch");
    svx_start("ref-mixed-roots.run");
    value = 40;
    fork
      begin : cancelled_call
        Hooks::wait_value(value, value);
        $fatal(1, "cancelled mixed Ref callback continued");
      end
      begin
        #1500ps; disable cancelled_call;
      end
    join
    #0;
    if (value != 41) $fatal(1, "cancelled mixed Ref lost completed native write");
    svx_start("ref-mixed-roots.check");
    if ($realtime != 7.5 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "mixed Ref retained resources");
    $display("REF_MIXED_ROOTS_PASS");
    svx_shutdown(); $finish;
  end
endmodule
