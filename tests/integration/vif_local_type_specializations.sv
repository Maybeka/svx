// SPDX-License-Identifier: Apache-2.0
package typed_values;
  typedef logic [8:0] WideBits;
  typedef enum bit [2:0] {ZERO = 0, OTHER = 7} OtherBits;
endpackage

interface typed_value_leaf;
  int state = 23;
  modport read_only(input state);
endinterface

interface typed_local_bus #(parameter type T = bit [3:0]);
  typedef enum bit [$bits(T)-1:0] {IDLE = 0, ACTIVE = 1 << ($bits(T)-1)} Mode;
  typedef struct packed {
    T data;
    logic flag;
  } Packet;
  Packet live;
  Mode state = IDLE;
  function automatic Packet echo(input Packet value);
    return value;
  endfunction
  task automatic exchange(inout Packet value);
    Packet previous;
    #1ns;
    previous = live;
    live = value;
    value = previous;
  endtask
  function automatic Mode set_mode(input Mode mode);
    state = mode;
    return state;
  endfunction
  modport access(input live, state, import echo, exchange, set_mode);
endinterface

interface typed_unpacked_bus #(parameter type T = int, parameter int W = 2);
  typedef enum bit {IDLE, READY} State;
  typedef struct {
    T data;
    State state;
  } Header;
  typedef struct {
    Header header;
    string label;
    Header trail[2];
  } Message;
  typedef Message Messages[$];
  typedef Message DynamicMessages[];
  typedef Message KeyedMessages[string];
  Message live;

  function automatic Messages echo_queue(input Messages input_queue);
    return input_queue;
  endfunction
  function automatic DynamicMessages echo_array(input DynamicMessages values);
    return values;
  endfunction
  function automatic KeyedMessages echo_map(input KeyedMessages values);
    return values;
  endfunction
  function automatic virtual typed_value_leaf.read_only echo_handle(
      input Message value, input virtual typed_value_leaf.read_only leaf);
    if (value.label == "value") return leaf;
    return null;
  endfunction
  task automatic exchange(input int index, input T raw, input Message value,
                          output Message previous, inout Message current);
    #1ns;
    previous = current;
    current = value;
    live = value;
    live.header.data = raw;
    live.label = $sformatf("%s:%0d", value.label, index + W);
  endtask
  modport access(ref live, import echo_queue, echo_array, echo_map, echo_handle, exchange);
endinterface

package typed_local_api;
  virtual typed_local_bus.access narrow_view;
  virtual typed_local_bus#(.T(typed_values::WideBits)).access wide_view;
  virtual typed_unpacked_bus.access ints;
  virtual typed_unpacked_bus#(.T(string), .W(5)).access strings;
  virtual typed_value_leaf.read_only leaf;
  function automatic virtual typed_value_leaf.read_only get_leaf();
    return leaf;
  endfunction
  function automatic virtual typed_local_bus.access narrow();
    return narrow_view;
  endfunction
  function automatic virtual typed_local_bus#(.T(typed_values::WideBits)).access wide();
    return wide_view;
  endfunction
  function automatic virtual typed_unpacked_bus.access get_ints();
    return ints;
  endfunction
  function automatic virtual typed_unpacked_bus#(.T(string), .W(5)).access get_strings();
    return strings;
  endfunction
endpackage
