module ref_field_lease_pool_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_field_lease_pool_entry");
    svx_start("ref-field-lease-pool.run");
    if ($time != 4 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "shared field call definitions lost timing or cleanup");
    $display("REF_FIELD_LEASE_POOL_NATIVE_PASS");
    svx_shutdown();
    $finish;
  end
endmodule
