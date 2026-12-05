// SPDX-License-Identifier: Apache-2.0
interface nested_leaf_if;
  int data;
  int hidden;
  modport access(inout data);
endinterface

interface nested_outer_if;
  typedef virtual nested_leaf_if.access Leaf;
  typedef Leaf LeafPair[2];
  typedef Leaf LeafQueue[$];
  Leaf current;

  function automatic Leaf get_leaf();
    return current;
  endfunction

  function automatic Leaf exchange(input Leaf incoming, output Leaf previous);
    previous = current;
    current = incoming;
    return incoming;
  endfunction

  task automatic swap(output Leaf previous, inout Leaf changed);
    #2ns;
    previous = current;
    current = changed;
    changed = previous;
  endtask

  function automatic void echo_pair(input LeafPair values, output LeafPair echoed);
    echoed = values;
  endfunction

  function automatic void echo_queue(input LeafQueue values, output LeafQueue echoed);
    echoed = values;
  endfunction

  modport access(import get_leaf, exchange, swap, echo_pair, echo_queue);
endinterface

package nested_vif_api;
  class Owner;
    local static virtual nested_outer_if.access bus;
    static function void set_bus(virtual nested_outer_if.access value);
      bus = value;
    endfunction
    static function virtual nested_outer_if.access get_bus();
      return bus;
    endfunction
  endclass
endpackage
