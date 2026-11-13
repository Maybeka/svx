package ref_handle_borrow_probe_pkg;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import svtypes_pkg::*;
  import svx_external_handles_pkg::*;
  import ref_handle_borrow_pkg::*;

  class Probe;
    `include "ref_handle_helpers.svh"
    task run(ref Item items[$]);
      _svx__ref_task_state state = new();
      chandle request;
      byte unsigned bytes[$];
      request = svx_payload_from_byte_queue(bytes, "svx-ref-control", "", "");
      state.frame = svx_ref_begin(902, "sv://ref_handle_borrow_pkg/Driver#work", request, 0, state.ok, state.error);
      svx_payload_destroy(request);
      if (!state.ok) $fatal(1, "begin: %s", state.error);
      _svx__pump_work(items, state);
      if (!state.ok || !state.done) $fatal(1, "pump: %s", state.error);
      if (state.leases._svx__size() != 0) $fatal(1, "handle leases survived callback");
      if (state.response != null) svx_payload_destroy(state.response);
    endtask
  endclass
endpackage

module ref_handle_borrow_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import ref_handle_borrow_pkg::*;
  import ref_handle_borrow_probe_pkg::*;
  ref_handle_bus bus10();
  ref_handle_bus bus20();
  ref_handle_bus bus30();
  ref_handle_bus bus99();
  Item items[$];
  Item added;
  Probe probe = new();
  initial begin
`ifdef SVX_REF_VIF_BORROW
    bus10.value = 10; bus20.value = 20; bus30.value = 30; bus99.value = 99;
    items = '{bus10, bus20, bus30};
    added = bus99;
`else
    Item first = new(10);
    Item second = new(20);
    Item third = new(30);
    items = '{first, second, third};
    added = new(99);
`endif
    svx_init();
    svx_load("tests.integration.ref_handle_borrow_entry");
    svx_start("ref_handle_borrow.prepare");
    fork
      probe.run(items);
      begin
        #1ns;
        items.push_front(added);
        items.delete(2);
      end
    join
    if (items.size() != 3 || items[0].value != 99 || items[1].value != 10 || items[2].value != 20)
      $fatal(1, "detached handle slot assignment corrupted live queue");
    svx_start("ref_handle_borrow.check");
    svx_shutdown();
    $display("REF_HANDLE_BORROW_PASS");
    $finish;
  end
endmodule
