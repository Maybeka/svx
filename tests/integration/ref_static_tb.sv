`timescale 1ns/1ps
class ConcreteRefWorker extends svx_proxy_ref_static_entry::Worker;
  function new(longint unsigned object_id);
    super.new(object_id);
  endfunction
endclass

module ref_static_tb;
  import svx_pkg::*;
  import svx_proxy_ref_static_entry::*;
  int value;
  WorkerFactory#(ConcreteRefWorker) factory;
  initial begin
    svx_init();
    factory = new();
    svx_load("tests.integration.ref_static_entry");
    svx_start("ref-static.prepare");
    value = 20;
    if (Hooks::edit(value, value, 5) != 52 || value != 26)
      $fatal(1, "static callback lost live Ref aliases");
    Hooks::wait_value(value, value, 2);
    if (value != 29 || $time != 2) $fatal(1, "static task callback lost Ref or timing");
    if (Hooks::closed_ref(value, value, 2) != 64 || value != 32)
      $fatal(1, "static/package targets lost original Ref aliases");
    fork
      Hooks::closed_wait(value, value, 2);
      begin
        #1500ps;
        if (value != 34) $fatal(1, "static task did not update original Ref before return");
      end
    join
    if (value != 37 || $time != 4) $fatal(1, "package task lost original Ref or timing");
    svx_start("ref-static.local");
    if ($time != 8 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "static/package Ref retained resources");
    fork : stop_worker
      svx_start("ref-static.cancel");
      begin
        #1500ps;
        disable stop_worker;
      end
    join
    #0;
    if (_svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "cancelled generated-view callback retained resources");
    svx_start("ref-static.check");
    $display("REF_STATIC_PASS");
    svx_shutdown(); $finish;
  end
endmodule
