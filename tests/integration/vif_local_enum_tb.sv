// SPDX-License-Identifier: Apache-2.0
module vif_local_enum_tb;
  import svx_pkg::*;
  local_enum_bus bus();
  local_value_leaf leaf();
  initial begin
    bus.link_store.value = leaf;
    local_enum_api::Owner::set_bus(bus, bus, bus);
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.vif_local_enum_entry");
    svx_start("vif_local_enum.run");
    if (bus.state != bus.IDLE || $time != 3ns)
      $fatal(1, "owner-local enum bridge changed native state or timing");
    if (bus.packet_state.data !== 8'b10zx0101 || bus.packet_state.mode != bus.ACTIVE ||
        bus.sample_state.packet !== bus.packet_state || bus.sample_state.count != 32)
      $fatal(1, "owner-local bridge did not preserve native struct signal state");
    if (bus.modes[0] != bus.ACTIVE || bus.modes[1] != bus.IDLE)
      $fatal(1, "owner-local bridge did not preserve native enum array state");
    if (bus.mode_queue.size() != 2 || bus.mode_queue[0] != bus.ACTIVE ||
        bus.message_state.label != "copied")
      $fatal(1, "ref modport variables did not update their original storage");
    if (leaf.sample != 52)
      $fatal(1, "mixed VIF method lost its original native interface");
    svx_shutdown();
    $display("VIF_LOCAL_ENUM_SV_PASS");
    $finish;
  end
endmodule
