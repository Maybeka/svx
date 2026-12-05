// SPDX-License-Identifier: Apache-2.0
interface specialized_bus #(parameter int W = 4);
  typedef enum bit [W-1:0] {LOW = 1, HIGH = 1 << (W - 1)} Mode;
  typedef struct packed {
    Mode mode;
    logic [W-1:0] bits;
  } Packet;
  Mode state = LOW;
  int hidden;
  function automatic Packet echo(input Packet value);
    return value;
  endfunction
  task automatic update(inout Mode mode);
    Mode previous;
    #1ns;
    previous = state;
    state = mode;
    mode = previous;
  endtask
  modport access(input state, import echo, update);
endinterface

package specialized_api;
  virtual specialized_bus.access narrow_view;
  virtual specialized_bus#(.W(9)).access wide_view;
  function automatic virtual specialized_bus.access narrow();
    return narrow_view;
  endfunction
  function automatic virtual specialized_bus#(.W(9)).access wide();
    return wide_view;
  endfunction
endpackage
