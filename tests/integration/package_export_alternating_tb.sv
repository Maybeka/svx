`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module package_export_chain_tb;
  import svx_pkg::*;
  export_chain_pkg::NativeBase native_handle;
  export_chain_pkg::A chain_handle;
  export_chain_pkg::Sample sample_result;
  export_chain_bus bus();
  initial begin
    export_chain_pkg::current_bus = bus;
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.package_export_alternating");
    svx_start("package_chain.run");
    `SVX_GET_OBJECT(export_chain_pkg::NativeBase, "package_chain.native", native_handle)
    `SVX_GET_OBJECT(export_chain_pkg::A, "package_chain.chain", chain_handle)
    if (native_handle.check() != 143) $fatal(1, "ordinary family Python callback");
    if (chain_handle.check() != 142) $fatal(1, "alternating family callback");
    if (chain_handle.mark(export_chain_pkg::IDLE) != export_chain_pkg::ACTIVE ||
        chain_handle.mode != export_chain_pkg::ACTIVE) $fatal(1, "native enum override or field state");
    if (chain_handle.sample.mode != export_chain_pkg::IDLE ||
        chain_handle.sample.flags !== 4'b10xz) $fatal(1, "struct field write affected another member");
    sample_result = chain_handle.update_sample('{export_chain_pkg::ACTIVE, 4'bz1x0});
    if (sample_result !== chain_handle.sample || sample_result.flags !== 4'bz1x0)
      $fatal(1, "native struct override or X/Z state");
    if (export_chain_pkg::native_allocations != 1 ||
        export_chain_pkg::chain_allocations != 2) $fatal(1, "duplicate native construction");
    if ($time != 1ns) $fatal(1, "package task did not execute on the SV time axis");
    if (export_chain_pkg::current_token == null) $fatal(1, "package handle did not reach native storage");
    if (export_chain_pkg::current_bus == null || bus.state != bus.ACTIVE)
      $fatal(1, "package VIF callable lost the native interface or its state");
    svx_shutdown();
    $display("PACKAGE_CHAIN_NATIVE_PASS");
    $finish;
  end
endmodule

module package_export_chain_cross_pkg_tb;
  import svx_pkg::*;
  export_chain_pkg::A leaf;
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.package_export_alternating");
    svx_start("package_chain.cross_package");
    `SVX_GET_OBJECT(export_chain_pkg::A, "package_chain.cross_package", leaf)
    if (leaf.mark(export_chain_pkg::IDLE) != export_chain_pkg::ACTIVE ||
        leaf.mode != export_chain_pkg::ACTIVE) $fatal(1, "cross-package native virtual dispatch");
    if (leaf.sample.mode != export_chain_pkg::IDLE || leaf.sample.flags !== 4'bzx01)
      $fatal(1, "cross-package struct field update");
    if (export_chain_pkg::chain_allocations != 1) $fatal(1, "duplicate native construction");
    svx_shutdown();
    $display("PACKAGE_CHAIN_CROSS_PACKAGE_NATIVE_PASS");
    $finish;
  end
endmodule
