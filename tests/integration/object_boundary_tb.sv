`include "sv/svx_defs.svh"
module object_boundary_tb;
  import svx_pkg::*;
  import object_boundary_pkg::*;
  initial begin
    Ledger first, another_name, second, reassigned;
    string missing;
    if ($test$plusargs("NATIVE")) begin
      first = new(); another_name = first; second = new();
    end else begin
      svx_init();
      svx_exports_pkg::initialize();
      svx_load("tests.integration.object_boundary_entry");
      svx_start("objects.create");
      `SVX_GET_OBJECT(Ledger, "first", first)
      `SVX_GET_OBJECT(Ledger, "alias", another_name)
      `SVX_GET_OBJECT(Ledger, "second", second)
    end
    if (first != another_name || first == second) $fatal(1, "object identity mismatch");
    if (first.update(3) != 10 || another_name.state.count != 10 || second.state.count != 7)
      $fatal(1, "write did not affect exactly one referent");
    if (first.state.tag != 4 || first.values.size() != 2 || second.values.size() != 2 ||
        first.values[0] != 10 || first.values[1] != 23 ||
        second.values[0] != 10 || second.values[1] != 20)
      $fatal(1, "partial write damaged adjacent data or another object");
    reassigned = second;
    reassigned = first;
    if (!$test$plusargs("NATIVE")) svx_start("objects.close");
    reassigned.state.count = 21;
    if (another_name.native_count() != 21 || second.native_count() != 7)
      $fatal(1, "retiring bridge binding damaged a retained SV handle");
    $display("OBJECT_NATIVE_RETENTION_PASS");
    if ($value$plusargs("MISSING=%s", missing)) begin
      `SVX_GET_OBJECT(Ledger, missing, reassigned)
      $fatal(1, "OBJECT_STALE_NAME_RESOLVED");
    end
    $display("OBJECT_BOUNDARY_PASS");
    $finish;
  end
endmodule
