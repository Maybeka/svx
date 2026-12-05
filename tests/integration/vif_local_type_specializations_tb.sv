// SPDX-License-Identifier: Apache-2.0
module vif_local_type_specializations_tb;
  import svx_pkg::*;
  typed_local_bus narrow_bus();
  typed_local_bus#(.T(typed_values::WideBits)) wide_bus();
  typed_local_bus#(.T(typed_values::OtherBits)) unexported_bus();
  typed_unpacked_bus int_bus();
  typed_unpacked_bus#(.T(string), .W(5)) string_bus();
  typed_unpacked_bus#(.T(real), .W(13)) native_only();
  typed_value_leaf leaf();
  initial begin
    narrow_bus.live = '{4'd2, 1'b0};
    wide_bus.live = '{9'b010010100, 1'b1};
    unexported_bus.live = '{typed_values::OTHER, 1'b0};
    int_bus.live = '{'{11, int_bus.IDLE}, "start", '{'{11, int_bus.IDLE}, '{11, int_bus.IDLE}}};
    string_bus.live = '{'{"initial", string_bus.IDLE}, "start",
                        '{'{"initial", string_bus.IDLE}, '{"initial", string_bus.IDLE}}};
    native_only.live = '{'{1.25, native_only.IDLE}, "untouched",
                         '{'{1.25, native_only.IDLE}, '{1.25, native_only.IDLE}}};
    typed_local_api::narrow_view = narrow_bus;
    typed_local_api::wide_view = wide_bus;
    typed_local_api::ints = int_bus;
    typed_local_api::strings = string_bus;
    typed_local_api::leaf = leaf;
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.vif_local_type_specializations_entry");
    svx_start("vif_local_type_specializations.run");
    if (narrow_bus.live !== {4'd13, 1'bx} || wide_bus.live !== {9'b1xz000001, 1'bz} ||
        unexported_bus.live.data != typed_values::OTHER || narrow_bus.state != 4'd8 ||
        wide_bus.state != 9'd256 || unexported_bus.state != 3'd0 || $time != 4ns)
      $fatal(1, "typed interface struct specialization or native state changed");
    if (int_bus.live.header.data != 42 || int_bus.live.label != "value:12" ||
        string_bus.live.header.data != "svx" || string_bus.live.label != "value:15" ||
        native_only.live.header.data != 1.25 || native_only.live.label != "untouched")
      $fatal(1, "unpacked native type crossed specialization or failed copy-out");
    svx_shutdown();
    $display("VIF_LOCAL_TYPE_SPECIALIZATIONS_SV_PASS");
    $finish;
  end
endmodule
