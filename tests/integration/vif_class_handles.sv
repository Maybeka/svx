// SPDX-License-Identifier: Apache-2.0
package vif_handle_types;
  class Item;
    int value;
    function new(input int value);
      this.value = value;
    endfunction
  endclass
endpackage

interface vif_class_handles;
  import vif_handle_types::*;
  typedef Item ItemAlias;
  typedef Item Items[];
  typedef Item ItemQueue[$];
  Item current;
  int calls;

  function automatic ItemAlias exchange(input ItemAlias incoming, output Item previous);
    previous = current;
    current = incoming;
    calls++;
    return incoming;
  endfunction

  task automatic swap(output Item previous, inout Item changed);
    #2ns;
    previous = current;
    current = changed;
    changed = previous;
    calls++;
  endtask

  function automatic Item obtain();
    return current;
  endfunction

  function automatic Item hidden();
    return current;
  endfunction

  function automatic Items echo_items(input Items values);
    return values;
  endfunction

  function automatic ItemQueue echo_queue(input ItemQueue values);
    return values;
  endfunction

  modport access(input calls, import obtain, exchange, swap, echo_items, echo_queue);
endinterface

package vif_handle_api;
  class Owner;
    local static virtual vif_class_handles.access bus;
    static function void set_bus(virtual vif_class_handles.access value);
      bus = value;
    endfunction
    static function virtual vif_class_handles.access get_bus();
      return bus;
    endfunction
  endclass
endpackage
