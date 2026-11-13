package ref_child_borrow_probe_pkg;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import svtypes_pkg::*;
  import ref_child_borrow_pkg::*;
  class Probe implements svx_dispatchable;
    Rows owned_rows;
    `include "ref_child_helpers.svh"
    virtual task _svx__sv_invoke(string method_id, input chandle request,
                               output bit ok, output chandle response, output string error);
      byte unsigned bytes[$];
      response = null;
      error = "";
      ok = 1;
      if (method_id != "probe.run") begin ok = 0; error = "unknown probe method"; return; end
      run(owned_rows);
      response = svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");
    endtask
    task run(ref Rows rows);
      _svx__ref_task_state state = new();
      chandle request;
      byte unsigned bytes[$];
      int inherited_before;
      int indices_before;
      int cancel_owners_before;
      int services_before;
      int contexts_before;
      request = svx_payload_from_byte_queue(bytes, "svx-ref-control", "", "");
      state.frame = svx_ref_begin(903, "sv://ref_child_borrow_pkg/Driver#work", request, 0, state.ok, state.error);
      svx_payload_destroy(request);
      if (!state.ok) $fatal(1, "begin: %s", state.error);
      inherited_before = svx_callback_contexts::inherited.num();
      indices_before = svx_callback_contexts::process_indices.num();
      cancel_owners_before = svx_callback_contexts::ref_cancel_owner.num();
      services_before = _svx__ref_service_endpoint::_svx__active_count();
      contexts_before = _svx__ref_service_context::_svx__active_count();
      _svx__pump_work(rows, state);
      if (!state.ok || !state.done) $fatal(1, "pump: %s", state.error);
      if (state.leases._svx__size() != 0) $fatal(1, "child leases survived callback");
      if (_svx__ref_service_endpoint::_svx__active_count() != services_before ||
          _svx__ref_service_context::_svx__active_count() != contexts_before)
        $fatal(1, "child service registrations survived callback");
      if (svx_callback_contexts::inherited.num() != inherited_before ||
          svx_callback_contexts::process_indices.num() != indices_before ||
          svx_callback_contexts::ref_cancel_owner.num() != cancel_owners_before)
        $fatal(1, "child holder contexts survived callback");
      if (state.response != null) svx_payload_destroy(state.response);
    endtask
  endclass
endpackage

module ref_child_borrow_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import ref_child_borrow_pkg::*;
  import ref_child_borrow_probe_pkg::*;
  Rows rows = '{'{1,2}, '{10,20,30}, '{40,50}};
  Probe probe = new();

  task automatic mutate(ref Row row);
    #1ns;
    row.push_front(88);
    row.delete(2);
    #2ns;
    if (row.size() != 3 || row[0] != 88 || row[1] != 10 || row[2] != 30)
      $fatal(1, "child ref changed the replacement slot in a detached row");
  endtask

  initial begin
    svx_init();
    svx_load("tests.integration.ref_child_borrow_entry");
    svx_start("ref_child_borrow.prepare");
    if ($test$plusargs("ref_child_cancel")) begin
      int inherited_before = svx_callback_contexts::inherited.num();
      int indices_before = svx_callback_contexts::process_indices.num();
      int cancel_owners_before = svx_callback_contexts::ref_cancel_owner.num();
      int services_before = _svx__ref_service_endpoint::_svx__active_count();
      int contexts_before = _svx__ref_service_context::_svx__active_count();
      fork
        begin #10ns; $fatal(1, "child cancellation did not return"); end
      join_none
      probe.owned_rows = rows;
      svx_inheritance_registry::register_object(904, probe);
      svx_start("ref_child_borrow.cancel");
      if (probe.owned_rows[1][1] != 21)
        $fatal(1, "normal child borrowing failed after cancellation");
      if (_svx__ref_service_endpoint::_svx__active_count() != services_before ||
          _svx__ref_service_context::_svx__active_count() != contexts_before)
        $fatal(1, "cancelled child service registrations survived callback");
      if (svx_callback_contexts::inherited.num() != inherited_before ||
          svx_callback_contexts::process_indices.num() != indices_before ||
          svx_callback_contexts::ref_cancel_owner.num() != cancel_owners_before)
        $fatal(1, "cancelled child contexts survived: inherited %0d -> %0d, indices %0d -> %0d, cancellation owners %0d -> %0d",
               inherited_before, svx_callback_contexts::inherited.num(),
               indices_before, svx_callback_contexts::process_indices.num(),
               cancel_owners_before, svx_callback_contexts::ref_cancel_owner.num());
      svx_inheritance_registry::unbind(904);
      svx_shutdown();
      $display("REF_CHILD_BORROW_PASS");
      $finish;
    end
    fork
      probe.run(rows);
      mutate(rows[1]);
      begin
        #1ns;
        rows.push_front('{99});
        rows.delete(2);
      end
    join
    if (rows.size() != 3 || rows[0][0] != 99 || rows[1][0] != 1 || rows[2][0] != 40)
      $fatal(1, "parent ref changed the replacement outer slot");
    svx_start("ref_child_borrow.check");
    svx_shutdown();
    $display("REF_CHILD_BORROW_PASS");
    $finish;
  end
endmodule
