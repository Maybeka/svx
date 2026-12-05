// SPDX-License-Identifier: Apache-2.0
`include "sv/svx_defs.svh"
class UnitValueDriver #(int W = 4);
  localparam int WIDTH = W;
  typedef enum bit [W-1:0] {IDLE = 0, ACTIVE = (1 << (W-1))} State;
  typedef struct packed {State state; logic [W-1:0] flags;} Payload;
  Payload payload;
  function Payload replace_payload(input Payload value);
    Payload prior = payload;
    payload = value;
    return prior;
  endfunction
endclass

typedef UnitValueDriver#(4) Narrow;
typedef UnitValueDriver#(8) Wide;

module parameterized_unit_values_tb;
  import svx_pkg::*;
  svx_exports exports();
  Narrow narrow;
  Wide wide;
  initial begin
    svx_init();
    exports.initialize();
    svx_load("tests.integration.parameterized_unit_values_entry");
    svx_start("parameterized_unit_values.run");
    `SVX_GET_OBJECT(Narrow, "unit_values.narrow", narrow)
    `SVX_GET_OBJECT(Wide, "unit_values.wide", wide)
    if (narrow.payload.state != Narrow::ACTIVE || narrow.payload.flags !== 4'b10xz ||
        wide.payload.state != Wide::ACTIVE || wide.payload.flags !== 8'b10xz_0101)
      $fatal(1, "closed unit payloads did not reach the correct native objects");
    svx_shutdown();
    $display("PARAMETERIZED_UNIT_VALUES_SV_PASS");
    $finish;
  end
endmodule
