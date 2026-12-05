// SPDX-License-Identifier: Apache-2.0
module typed_callback_adapter_tb;
  import svx_pkg::*;
  import typed_callbacks_pkg::*;
  class Provider implements TypedCallbacks_services;
    virtual function int adjust(input int value, output int copied);
      copied = value * 2;
      return value + 4;
    endfunction
  endclass
  initial begin
    TypedCallbacks callbacks;
    Provider provider = new();
    int copied, total, result;
    svx_init();
    svx_load("tests.integration.typed_callback_adapter");
    callbacks = new("py://fixture/Live", provider);
    callbacks.build();
    total = 5;
    result = callbacks.calculate(7, copied, total);
    if (copied != 14 || total != 12 || result != 13)
      $fatal(1, "typed callback did not preserve return and copy-out values");
    callbacks.tick(40, copied);
    if (copied != 41 || $time != 1ns)
      $fatal(1, "typed task did not keep companion state or native timing");
    svx_shutdown();
    $display("TYPED_CALLBACK_ADAPTER_PASS");
    $finish;
  end
endmodule
