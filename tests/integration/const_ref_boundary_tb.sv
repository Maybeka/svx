`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module const_ref_boundary_tb;
  import const_ref_boundary_pkg::*;
  import svx_pkg::*;
  int value = 17;
  initial begin
    Reader reader;
    int observed;
    string entry;
    if ($test$plusargs("NATIVE")) reader = new();
    else begin
      svx_init();
      svx_exports_pkg::initialize();
      if (!$value$plusargs("ENTRY=%s", entry)) entry = "tests.integration.const_ref_boundary_entry";
      svx_load(entry);
      svx_start("const-ref.create");
      `SVX_GET_OBJECT(Reader, "reader", reader)
    end
    if ($test$plusargs("SCOPE")) begin
      if (reader.inspect(value) != 17) $fatal(1, "failed initial observation");
      value = 39;
      if (reader.inspect(value) != 39 || value != 39) $fatal(1, "new binding confused with old formal");
      $display("CONST_REF_SCOPE_PASS");
    end else if ($test$plusargs("TASK")) begin
      fork
        reader.inspect_later(value, observed);
        #500ps value = 23;
      join
      if (observed != 23 || $time != 1ns) $fatal(1, "const ref did not observe live actual");
    end else if (reader.inspect(value) != 17 || $time != 0) $fatal(1, "const ref read failed");
    if ($test$plusargs("TRY_WRITE")) $fatal(1, "CONST_REF_ILLEGAL_RETURN");
    $display("CONST_REF_READ_PASS");
    $finish;
  end
endmodule
