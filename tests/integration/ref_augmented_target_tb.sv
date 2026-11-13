module ref_augmented_target_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_augmented_target_pkg::Driver baseline, driver;
  svx_dispatchable object;
  int expected[$];

  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_augmented_target_entry");
    svx_start("ref-augmented-target.prepare");
    svx_require_published_object("ref-augmented-target-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong augmented target driver");
    baseline = new();
    for (int kind = 0; kind < 2; kind++) begin
      baseline.stored = '{10, 20, 30};
      driver.stored = baseline.stored;
      baseline.index_calls = 0;
      driver.index_calls = 0;
      baseline.rhs_calls = 0;
      driver.rhs_calls = 0;
      baseline.update(baseline.stored, kind);
      driver.update(driver.stored, kind);
      expected = kind == 0 ? '{88, 10, 21, 30} : '{88, 21, 20, 30};
      if (baseline.stored != expected || driver.stored != baseline.stored ||
          baseline.index_calls != 1 || driver.index_calls != 1 ||
          baseline.rhs_calls != 1 || driver.rhs_calls != 1)
        $fatal(1, "augmented target mismatch kind=%0d baseline=%p python=%p", kind,
               baseline.stored, driver.stored);
      $display("REF_AUGMENTED_TARGET_CASE_PASS kind=%0d", kind);
    end
    svx_start("ref-augmented-target.check");
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "augmented target services survived callback");
    svx_shutdown();
    $display("REF_AUGMENTED_TARGET_PASS");
    $finish;
  end
endmodule
