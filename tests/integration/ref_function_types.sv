interface ref_function_bus;
  int data;
endinterface

package ref_function_types_pkg;
  typedef enum bit [2:0] {IDLE = 1, ACTIVE = 5} state_t;
  typedef struct packed { logic [7:0] data; bit valid; } packed_t;
  typedef struct { int count; string text; } packet_t;
  class Item;
    int number;
  endclass
  class Driver;
    int count;
    Item fixed_items[2];
    virtual ref_function_bus fixed_ports[1];
    Item output_item, inout_item, live_item;
    virtual ref_function_bus output_port, inout_port, live_port;
    function int observe(); return count; endfunction
    virtual function void scalar(ref int value, ref int alias_value,
        ref string text, ref real sample, ref shortreal fraction,
        ref state_t state, ref packed_t packed_value, ref packet_t packet);
    endfunction
    virtual function void arrays(ref int fixeds[2], ref int dynamic[],
        ref string words[$], ref int lookup[string]);
    endfunction
    virtual function void handles(ref Item first, ref Item second,
        ref virtual ref_function_bus port, const ref Item readonly_item);
    endfunction
    virtual function void mixed_elements(ref state_t states[$], ref packed_t packed_values[$],
        ref packet_t packets[$], ref real samples[], ref shortreal fractions[],
        ref Item items[$], ref virtual ref_function_bus ports[$], input int order = 0);
    endfunction
    function void change_elements(ref state_t state, const ref state_t alias_state,
        ref packed_t packed_value, ref packet_t packet, ref real sample, ref shortreal fraction,
        ref Item first, ref Item second, ref virtual ref_function_bus port);
      state = ACTIVE;
      if (alias_state != ACTIVE) $fatal(1, "enum element aliases split");
      packed_value.data = 8'h5a; packed_value.valid = 1;
      packet.count += 4; packet.text = {packet.text, "-native"};
      sample += 0.5; fraction += 0.25;
      first = second; second = null; port = null;
    endfunction
    virtual function void fixed_handles(ref Item items[2], ref virtual ref_function_bus ports[1]);
    endfunction
    virtual function void fixed_fields(); endfunction
    virtual function void handle_directions(input Item incoming, output Item produced,
        inout Item changing, ref Item live, input virtual ref_function_bus incoming_port,
        output virtual ref_function_bus produced_port, inout virtual ref_function_bus changing_port,
        ref virtual ref_function_bus live_port);
    endfunction
    function bit observe_handle_directions();
      return output_item != null && inout_item != null && live_item != null &&
          output_item.number == 7 && inout_item.number == 7 && live_item.number == 9 &&
          output_port != null && inout_port != null && live_port != null &&
          output_port.data == 7 && inout_port.data == 7 && live_port.data == 9;
    endfunction
    function void change_handles(ref Item first, ref Item second,
        ref virtual ref_function_bus port, const ref Item alias_item);
      first = second;
      if (alias_item != first) $fatal(1, "fixed handle element aliases split");
      second = null; port = null;
    endfunction
  endclass
endpackage
