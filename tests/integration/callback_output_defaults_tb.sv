`timescale 1ns/1ps
`include "sv/svx_defs.svh"
module output_default_tb;
  import output_default_pkg::*;
  import svx_pkg::*;
  initial begin
    Port receiver;
    bit [7:0] bits, result;
    logic [7:0] states;
    Packet packet;
    string mode;
    if (!$value$plusargs("CASE=%s", mode)) $fatal;
    if ($test$plusargs("NATIVE")) receiver = new();
    else begin
      svx_init();
      svx_exports_pkg::initialize();
      svx_load("tests.integration.callback_output_defaults_entry");
      svx_start("output.create");
      `SVX_GET_OBJECT(Port, "output.port", receiver)
    end
    bits = '1; result = 0; states = '1;
    packet.tag = '1; packet.flags = '1;
    case (mode)
      "typed_read": result = receiver.typed_read(bits);
      "plain_read": result = receiver.plain_read(bits);
      "untouched": receiver.untouched(bits);
      "logic_untouched": receiver.logic_untouched(states);
      "partial_packet": begin
        fork
          receiver.partial_packet(8'h42, packet);
          begin
            #500ps;
            if (packet.tag !== '1 || packet.flags !== '1)
              $fatal(1, "output visible before task return");
          end
        join
      end
      default: $fatal;
    endcase
    if (mode == "partial_packet") begin
      if (packet.tag !== 8'h42 || packet.flags !== 4'hx)
        $fatal(1, "bad partial copy-out: %h/%h", packet.tag, packet.flags);
    end else if (mode == "logic_untouched") begin
      if (states !== 8'hxx) $fatal(1, "bad copy-out %h", states);
    end else if (result != 0 || bits != 0) $fatal(1, "bad result %0d / copy-out %0d", result, bits);
    $display("OUTPUT_DEFAULT_PASS %s", mode);
    $finish;
  end
endmodule
