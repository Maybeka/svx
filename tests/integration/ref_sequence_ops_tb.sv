module ref_sequence_ops_tb;
  import svx_pkg::*;
  import svtypes_pkg::*;
  import "DPI-C" function void ref_phase(input string name);
  typedef int Ints[$];
  typedef int DynamicInts[];
  typedef Ints Rows[$];
  typedef Ints DynamicRows[];
  typedef logic [15:8] Words[$];
  typedef string Texts[];
  `include "sequence_adapters.svh"

  class Check #(type Native, type Wire, type Element, type Packer,
                type ElementPacker, type Old, type New);
    Native before_value, after_value;

    function void compare(input svx_field_operation operation, input bit readonly = 0);
      bit before_ok, after_ok;
      string before_error, after_error;
      chandle before_response, after_response;
      byte unsigned before_bytes[$], after_bytes[$];
      if (readonly) begin
        before_response = Old::observe(before_value, operation, before_ok, before_error);
        after_response = New::observe(after_value, operation, after_ok, after_error);
      end else begin
        before_response = Old::operate(before_value, operation, before_ok, before_error);
        after_response = New::operate(after_value, operation, after_ok, after_error);
      end
      if (before_ok != after_ok || before_error != after_error ||
          (before_response == null) != (after_response == null))
        $fatal(1, "sequence status mismatch code=%0d path=%p: old=%0d/%s new=%0d/%s",
               operation.code, operation.path_index, before_ok, before_error, after_ok, after_error);
      if (before_response != null) begin
        svx_payload_to_byte_queue(before_response, before_bytes);
        svx_payload_to_byte_queue(after_response, after_bytes);
        svx_payload_destroy(before_response);
        svx_payload_destroy(after_response);
        if (before_bytes != after_bytes) $fatal(1, "sequence response mismatch");
      end
      before_bytes.delete(); after_bytes.delete();
      Packer::pack(before_value, before_bytes);
      Packer::pack(after_value, after_bytes);
      if (before_bytes != after_bytes) $fatal(1, "sequence native actual mismatch");
    endfunction

    function void run(input Wire initial_value, input Element item, input bit nested = 0);
      svx_field_operation operation = new();
      before_value = initial_value; after_value = initial_value;
      compare(operation); compare(operation, 1);
      operation.code = 1;
      compare(operation); compare(operation, 1);
      operation.has_payload = 1;
      Packer::pack(initial_value, operation.payload);
      compare(operation); compare(operation, 1);
      operation.payload.delete();
      ElementPacker::pack(item, operation.payload);
      operation.code = 4;
      compare(operation); compare(operation, 1);
      operation.code = 2;
      operation.path_kind = '{2}; operation.path_index = '{1};
      compare(operation); compare(operation, 1);
      operation.code = 0;
      compare(operation); compare(operation, 1);
      operation.code = 1;
      compare(operation); compare(operation, 1);
      operation.code = 5;
      compare(operation); compare(operation, 1);
      operation.code = 3;
      compare(operation); compare(operation, 1);
      operation.path_index = '{64'h100000000};
      compare(operation); compare(operation, 1);
      operation.code = 2;
      compare(operation);
      operation.path_kind = '{1}; operation.path_index = '{0}; operation.path_member = '{"bad"};
      compare(operation); compare(operation, 1);
      operation.path_kind.delete(); operation.path_index.delete();
      operation.code = 6; operation.payload.delete();
      int_packer::pack(-1, operation.payload);
      compare(operation); compare(operation, 1);
      operation.payload.delete(); int_packer::pack(0, operation.payload);
      compare(operation);
      operation.payload.delete(); int_packer::pack(3, operation.payload);
      compare(operation);
      if (nested) begin
        operation.code = 4; operation.payload.delete();
        operation.path_kind = '{2}; operation.path_index = '{0};
        int_packer::pack(91, operation.payload);
        compare(operation); compare(operation, 1);
        operation.code = 1; operation.path_kind = '{2, 2}; operation.path_index = '{0, 0};
        compare(operation); compare(operation, 1);
        operation.code = 0;
        compare(operation); compare(operation, 1);
        operation.path_kind.push_back(2); operation.path_index.push_back(0);
        compare(operation); compare(operation, 1);
      end
      operation.path_kind.delete(); operation.code = 0;
      compare(operation); compare(operation, 1);
    endfunction
  endclass

  initial begin
    Check#(Ints, Ints, int, queue_packer#(int, int_packer), int_packer,
           OldInts, NewInts) ints = new();
    Check#(DynamicInts, DynamicInts, int, dyn_array_packer#(int, int_packer), int_packer,
           OldDynamicInts, NewDynamicInts) dynamic_ints = new();
    Check#(Rows, Rows, Ints, queue_packer#(Ints, queue_packer#(int, int_packer)),
           queue_packer#(int, int_packer), OldRows, NewRows) rows = new();
    Check#(DynamicRows, DynamicRows, Ints, dyn_array_packer#(Ints, queue_packer#(int, int_packer)),
           queue_packer#(int, int_packer), OldDynamicRows, NewDynamicRows) dynamic_rows = new();
    Check#(Words, Words, logic [15:8], queue_packer#(logic [15:8], logic_packer#(logic [7:0])),
           logic_packer#(logic [7:0]), OldWords, NewWords) words = new();
    Check#(Texts, Texts, string, dyn_array_packer#(string, string_packer), string_packer,
           OldTexts, NewTexts) texts = new();
    ints.run('{1, 2}, 7);
    dynamic_ints.run('{1, 2}, 7);
    rows.run('{'{1, 2}, '{3}}, '{7, 8}, 1);
    dynamic_rows.run('{'{1, 2}, '{3}}, '{7, 8}, 1);
    words.run('{8'b10xz1010, 8'bzx101010}, 8'b10xz0001);
    texts.run('{"before", "after"}, "new");
    if ($test$plusargs("TRAILING_BYTES")) begin
      svx_field_operation operation = new();
      bit ok;
      string error;
      chandle response;
      Ints value = '{1};
      operation.code = 4; operation.has_payload = 1;
      int_packer::pack(9, operation.payload); operation.payload.push_back(99);
      response = NewInts::operate(value, operation, ok, error);
      $fatal(1, "trailing payload accepted");
    end
    $display("REF_SEQUENCE_COMPARISON_PASS");
    if ($test$plusargs("BENCHMARK")) begin
      Rows values = '{'{91}};
      svx_field_operation operation = new();
      bit ok;
      string error;
      chandle response;
      operation.code = 1; operation.has_payload = 1;
      operation.path_kind = '{2, 2}; operation.path_index = '{0, 0};
      int_packer::pack(91, operation.payload);
      if ($test$plusargs("READ")) operation.code = 0;
      if ($test$plusargs("WHOLE")) begin
        operation.path_kind.delete(); operation.path_index.delete(); operation.payload.delete();
        queue_packer#(Ints, queue_packer#(int, int_packer))::pack(values, operation.payload);
      end
      if ($test$plusargs("APPEND")) begin
        operation.code = 4; operation.path_kind = '{2}; operation.path_index = '{0};
      end
      ref_phase("before_loop");
      if ($test$plusargs("CURRENT")) begin
        repeat (200000) begin
          response = NewRows::operate(values, operation, ok, error);
          if (!ok) $fatal(1, "%s", error);
          svx_payload_destroy(response);
        end
      end else begin
        repeat (200000) begin
          response = OldRows::operate(values, operation, ok, error);
          if (!ok) $fatal(1, "%s", error);
          svx_payload_destroy(response);
        end
      end
      ref_phase("after_loop");
      if (values[0][0] != 91 || $time != 0) $fatal(1, "benchmark changed actual/time");
      $display("REF_SEQUENCE_TIMING_PASS value=%0d", values[0][0]);
    end
    $finish;
  end
endmodule
