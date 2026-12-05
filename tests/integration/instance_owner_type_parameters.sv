// SPDX-License-Identifier: Apache-2.0
`ifdef INSTANCE_OWNER_CLOSING_MACRO
  `define INSTANCE_OWNER_END endinterface
`endif
interface typed_owner #(parameter type T = int);
  class Driver;
    local static T last;
    static function T echo(input T value);
      last = value;
      return last;
    endfunction
    static function T saved();
      return last;
    endfunction
  endclass
  function automatic T saved_native();
    return Driver::saved();
  endfunction
  function automatic T echo_native(input T value);
    return Driver::echo(value);
  endfunction
`ifdef INSTANCE_OWNER_CLOSING_MACRO
`INSTANCE_OWNER_END
`undef INSTANCE_OWNER_END
`else
endinterface
`endif

module instance_owner_type_parameters_tb;
  import svx_pkg::*;
  typed_owner a();
  typed_owner#(string) b();
  typed_owner c();
  typed_owner#(real) native_only();
  svx_exports exports();
  initial begin
    svx_init();
    exports.initialize();
    svx_load("tests.integration.instance_owner_type_parameters_entry");
    svx_start("instance_owner_type_parameters.run");
    if (a.saved_native() != 21 || b.saved_native() != "typed" || c.saved_native() != 73)
      $fatal(1, "static bridge crossed native owner boundaries");
    if (native_only.echo_native(0.125) != 0.125)
      $fatal(1, "unexported native specialization changed");
    svx_shutdown();
    $display("INSTANCE_OWNER_TYPES_SV_PASS");
    $finish;
  end
endmodule
