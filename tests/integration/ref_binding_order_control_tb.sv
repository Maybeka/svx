module ref_binding_order_control_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_binding_order_control_pkg::Driver baseline, driver;
  svx_dispatchable object;
  int expected[$];

  task automatic mutate_after_binding(ref int selected, ref ref_binding_order_control_pkg::Row row);
    if (selected != 20) $fatal(1, "post-bind control started at wrong element");
    row.push_front(88);
    row.delete(2);
    #2ns;
    if (selected != 21 || row.size() != 3 || row[0] != 88 || row[1] != 10 || row[2] != 30)
      $fatal(1, "post-bind write lost the original detached slot");
  endtask

  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_binding_order_control_entry");
    svx_start("binding-order.prepare");
    svx_require_published_object("binding-order-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong binding-order driver");
    baseline = new();
    for (int kind = 0; kind < 2; kind++) begin
      baseline.owned = '{'{1, 2}, '{10, 20, 30}};
      driver.owned = baseline.owned;
      baseline.mode = kind;
      driver.mode = kind;
      baseline.bound_ready = 0;
      driver.bound_ready = 0;
      baseline.selector_calls = 0;
      driver.selector_calls = 0;
      if (kind == 0) begin
        baseline.work(baseline.owned, kind);
        driver.work(driver.owned, kind);
        expected = '{88, 11, 20, 30};
      end else begin
        fork
          baseline.work(baseline.owned, kind);
          driver.work(driver.owned, kind);
          begin
            wait(baseline.bound_ready);
            mutate_after_binding(baseline.owned[1][1], baseline.owned[1]);
          end
          begin
            wait(driver.bound_ready);
            mutate_after_binding(driver.owned[1][1], driver.owned[1]);
          end
        join
        expected = '{88, 10, 30};
      end
      if (baseline.owned != driver.owned || driver.owned[1] != expected ||
          baseline.initial_value != (kind == 0 ? 10 : 20) ||
          driver.initial_value != baseline.initial_value ||
          baseline.selector_calls != 1 || driver.selector_calls != 1)
        $fatal(1, "controlled binding differs from SV, kind=%0d", kind);
      svx_start("binding-order.check");
      $display("REF_BINDING_ORDER_CASE_PASS kind=%0d", kind);
    end
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "controlled binding services survived callback");
    svx_shutdown();
    $display("REF_BINDING_ORDER_PASS");
    $finish;
  end
endmodule
