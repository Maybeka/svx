`timescale 1ns/1ps
module ref_foreign_fields_tb;
  import svx_pkg::*;
  import svx_proxy_ref_foreign_fields_entry::*;
  ref_foreign_fields_pkg::Owner first, second;
  svx_dispatchable object;
  int value;
  longint slot_before;
  initial begin
    svx_init(); svx_load("tests.integration.ref_foreign_fields_entry");
    svx_start("ref-foreign-fields.prepare");
    svx_require_published_object("ref-foreign-first", object);
    if (!$cast(first, object)) $fatal(1, "first owner type mismatch");
    svx_require_published_object("ref-foreign-second", object);
    if (!$cast(second, object)) $fatal(1, "second owner type mismatch");
    for (int target_kind = 0; target_kind < 3; target_kind++) begin
    if (target_kind == 1) svx_start("ref-foreign-fields.static");
    if (target_kind == 2) svx_start("ref-foreign-fields.package");
    value = 5; slot_before = _svx__ref_slot_store::next_id;
    if (Hooks::fields_only(value, value) != 7 || value != 7 || first.fixeds[0] != 22 ||
        first.words.size() != 3 || first.words[2] != 7 ||
        _svx__ref_slot_store::next_id != slot_before)
      $fatal(1, "field-only Ref call allocated copied native slots");
    value = 20;
    if (Hooks::apply(value, value) != 110 || value != 21) $fatal(1, "foreign field function mismatch");
    fork
      Hooks::wait_fields(value, value, 1);
      begin
        #500ps; value = 50; first.fixeds[1] = 100; second.packet.count = 200; second.label = "external";
        #1ns;
        if (value != 51 || first.fixeds[1] != 102 || second.packet.count != 203 || second.label != "external-sv")
          $fatal(1, "foreign fields are not live before native task return");
      end
    join
    svx_start("ref-foreign-fields.run");
    value = 40;
    fork
      begin : cancelled_call
        Hooks::wait_fields(value, value, 0);
        $fatal(1, "cancelled foreign field callback continued");
      end
      begin
        #1500ps; disable cancelled_call;
      end
    join
    #0;
    if (value != 41) $fatal(1, "foreign field cancellation lost completed write");
    end
    svx_start("ref-foreign-fields.check");
    if ($realtime != 22.5 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "foreign field callback retained resources");
    $display("REF_FOREIGN_FIELDS_PASS");
    svx_shutdown(); $finish;
  end
endmodule
