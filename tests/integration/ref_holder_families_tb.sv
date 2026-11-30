module ref_holder_families_tb;
  import svx_pkg::*;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_holder_families_entry");
    svx_start("ref-holder-families.run");
    if ($time != 0 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "shared holder family advanced time or retained native resources");
    $display("REF_HOLDER_FAMILIES_NATIVE_PASS");
    svx_shutdown();
    $finish;
  end
endmodule
