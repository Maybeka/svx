`include "svtypes_pkg.sv"
`include "sv/svx_pkg.sv"
`include ".tmp/channel_type_matrix/types.sv"

module tb_channel_session;
  import svx_pkg::*;

  task automatic echo_values();
    MatrixValue value;
    for (int index = 1; index <= 1000; index++) begin
      svx_get_MatrixValue("session.matrix.req", value);
      if (value.first == null || value.first != value.shared_node ||
          value.first.link != value.first || value.first.number != index)
        $fatal(1, "channel session graph identity mismatch at %0d", index);
      svx_put_MatrixValue("session.matrix.rsp", value);
      // This example sends complete graphs; no later message references these IDs.
      svtypes_pkg::unregister_object(value.first.__svtypes_object_number);
      svtypes_pkg::unregister_object(value.__svtypes_object_number);
    end
  endtask

  initial begin
    svx_init();
    svx_load("tests.integration.channel_session_entry");
    fork
      svx_start("channel_session.run");
      echo_values();
    join
    svx_shutdown();
    $finish;
  end
endmodule
