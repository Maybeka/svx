`timescale 1ns/1ps
`include "sv/svx_defs.svh"
package export_chain_handles;
  class Token;
  endclass
endpackage

interface export_chain_bus;
  typedef enum bit [2:0] {IDLE=1, ACTIVE=6} State;
  State state = IDLE;
  function automatic State set_state(input State next_state);
    state = next_state;
    return state;
  endfunction
  modport control(input state, import set_state);
endinterface

package export_chain_pkg;
  int chain_allocations;
  int native_allocations;
  typedef enum bit [3:0] {IDLE = 2, ACTIVE = 14} Mode;
  typedef struct packed {
    Mode mode;
    logic [3:0] flags;
  } Sample;
  function automatic Mode echo_mode(input Mode mode);
    return mode;
  endfunction
  function automatic Sample echo_sample(input Sample sample);
    return sample;
  endfunction
  function automatic int scale(input int value);
    return 2 * value;
  endfunction
  task automatic advance(input int amount, inout int value);
    #1ns;
    value += amount;
  endtask
  export_chain_handles::Token current_token = new();
  function automatic export_chain_handles::Token exchange_token(input export_chain_handles::Token incoming);
    export_chain_handles::Token previous;
    previous = current_token;
    current_token = incoming;
    return previous;
  endfunction
  virtual export_chain_bus.control current_bus;
  function automatic virtual export_chain_bus.control get_bus();
    return current_bus;
  endfunction
  function automatic void exchange_bus(input virtual export_chain_bus.control incoming,
                                       output virtual export_chain_bus.control previous);
    previous = current_bus;
    current_bus = incoming;
  endfunction
  typedef virtual export_chain_bus.control Control;
  typedef Control Controls[$];
  function automatic void echo_buses(input virtual export_chain_bus.control incoming[],
                                     output Controls outgoing);
    foreach (incoming[i]) outgoing.push_back(incoming[i]);
  endfunction
  class A;
    int seed = 11;
    Mode mode = IDLE;
    Sample sample;
    function new(); chain_allocations++; endfunction
    virtual function int check(); return seed; endfunction
    function virtual export_chain_bus.control echo_bus(input virtual export_chain_bus.control value);
      return value;
    endfunction
    function void select_buses(input Control value, output Controls result);
      result.push_back(value);
      result.push_back(null);
    endfunction
    virtual function Mode mark(input Mode next_mode);
      mode = next_mode;
      return mode;
    endfunction
    virtual function Sample update_sample(input Sample next_sample);
      sample = next_sample;
      return sample;
    endfunction
  endclass
  `SVX_PY_PROXY(BProxy, "py://tests/integration/package_export_alternating/B", A)
  class C extends BProxy;
    int extra = 100;
    function new(); super.new(); endfunction
    virtual function int check(); return super.check() + extra; endfunction
  endclass
  class CLeaf extends C;
    int leaf = 7;
    function new(); super.new(); endfunction
    virtual function int check(); return super.check() + leaf; endfunction
  endclass
  class NativeBase;
    int value = 41;
    function new(); native_allocations++; endfunction
    virtual function int check(); return value; endfunction
  endclass
  class NativeDriver extends NativeBase;
    function new(); super.new(); endfunction
    virtual function int check(); return super.check() + 1; endfunction
  endclass
endpackage
