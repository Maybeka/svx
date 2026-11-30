module ref_scalar_ops_tb;
  import svx_pkg::*;
  import svtypes_pkg::*;

  class Check #(type Native = int, type Wire = int, type Packer = int_packer);
    static function void run(input Wire initial_value, input Wire replacement);
      Native value = initial_value;
      svx_field_operation operation = new();
      byte unsigned expected[$], actual[$];
      chandle response;
      bit ok;
      string error;
      Packer::pack(initial_value, expected);
      response = _svx__ref_scalar#(Native, Wire, Packer)::read(value, operation, ok, error);
      svx_payload_to_byte_queue(response, actual);
      svx_payload_destroy(response);
      if (!ok || error != "" || actual != expected) $fatal(1, "scalar read mismatch");

      operation.code = 1;
      operation.has_payload = 1;
      Packer::pack(replacement, operation.payload);
      response = _svx__ref_scalar#(Native, Wire, Packer)::read(value, operation, ok, error);
      if (ok || response != null || error != "unsupported deep field operation or missing payload")
        $fatal(1, "const ref accepted a write");
      actual.delete();
      Packer::pack(value, actual);
      if (actual != expected) $fatal(1, "const ref changed its actual");

      response = _svx__ref_scalar#(Native, Wire, Packer)::operate(value, operation, ok, error, "scalar-test");
      actual.delete();
      svx_payload_to_byte_queue(response, actual);
      svx_payload_destroy(response);
      if (!ok || error != "" || actual.size() != 0) $fatal(1, "scalar write failed");
      actual.delete();
      Packer::pack(value, actual);
      if (actual != operation.payload) $fatal(1, "scalar write did not change original actual");

      operation.code = 0;
      response = _svx__ref_scalar#(Native, Wire, Packer)::operate(value, operation, ok, error, "scalar-test");
      svx_payload_to_byte_queue(response, actual);
      svx_payload_destroy(response);
      if (!ok || error != "" || actual != operation.payload) $fatal(1, "mutable read mismatch");
      operation.path_kind.push_back(2);
      response = _svx__ref_scalar#(Native, Wire, Packer)::operate(value, operation, ok, error, "scalar-test");
      if (ok || response != null || error != "unsupported or out-of-range deep field path")
        $fatal(1, "scalar accepted a nested path");
      operation.path_kind.delete();
      operation.code = 1;
      operation.has_payload = 0;
      response = _svx__ref_scalar#(Native, Wire, Packer)::operate(value, operation, ok, error, "scalar-test");
      if (ok || response != null || error != "unsupported deep field operation or missing payload")
        $fatal(1, "scalar accepted missing payload");
    endfunction
  endclass

  initial begin
    Check#(int, int, int_packer)::run(-7, 21);
    Check#(int unsigned, int, int_packer)::run(-1, -2);
    Check#(longint, longint, longint_packer)::run(-7, 64'h123456789abcdef0);
    Check#(bit [15:8], bit [7:0], bit_packer#(bit [7:0]))::run(8'h82, 8'h41);
    Check#(logic [15:8], logic [7:0], logic_packer#(logic [7:0]))::run(8'b10xz1010, 8'bzx101010);
    Check#(real, real, real_packer)::run(1.25, -2.5);
    Check#(shortreal, shortreal, shortreal_packer)::run(1.25, -2.5);
    Check#(realtime, real, real_packer)::run(2.5, 7.25);
    Check#(string, string, string_packer)::run("before", "after");
    if ($test$plusargs("TRAILING_BYTES")) begin
      svx_field_operation operation = new();
      int value = 9;
      bit ok;
      string error;
      chandle response;
      operation.code = 1;
      operation.has_payload = 1;
      int_packer::pack(12, operation.payload);
      operation.payload.push_back(99);
      response = _svx__ref_scalar#(int, int, int_packer)::operate(value, operation, ok, error, "scalar-test");
      $fatal(1, "trailing payload was accepted");
    end
    $display("REF_SCALAR_OPS_PASS");
    $finish;
  end
endmodule
