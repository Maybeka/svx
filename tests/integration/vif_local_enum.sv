// SPDX-License-Identifier: Apache-2.0
interface local_value_leaf;
  int sample = 51;
  int hidden;
  modport access(inout sample);
endinterface

package local_value_items;
  class Item;
  endclass
  class LinkStore;
    virtual local_value_leaf.access value;
  endclass
endpackage

interface local_enum_bus;
  typedef virtual local_value_leaf.access Link;
  typedef Link LinkPair[2];
  typedef local_value_items::Item ItemList[];
  typedef enum bit signed [7:0] {IDLE = -1, ACTIVE = 12} Mode;
  typedef struct packed {
    logic [7:0] data;
    Mode mode;
  } Packet;
  typedef struct {
    Packet packet;
    string label;
  } Message;
  typedef struct {
    Packet packet;
    int count;
  } Sample;
  typedef Packet PacketPair[2];
  typedef Mode ModeQueue[$];
  typedef Packet PacketList[];
  typedef Sample SampleMap[string];
  Mode state = IDLE;
  Packet packet_state;
  Sample sample_state;
  Mode modes[2];
  ModeQueue mode_queue;
  Message message_state;
  local_value_items::Item current_item = new();
  local_value_items::LinkStore link_store = new();

  function automatic Mode update(input Mode incoming, output Mode previous);
    previous = state;
    state = incoming;
    return state;
  endfunction

  task automatic delayed(inout Mode changed);
    Mode old;
    #2ns;
    old = state;
    state = changed;
    changed = old;
  endtask

  function automatic Mode hidden();
    return state;
  endfunction

  function automatic Packet echo_packet(input Packet value);
    return value;
  endfunction

  function automatic void copy_message(input Message value, output Message copied);
    copied = value;
    copied.label = "copied";
  endfunction

  function automatic PacketPair echo_pair(input PacketPair value);
    return value;
  endfunction

  function automatic ModeQueue echo_queue(input ModeQueue value);
    return value;
  endfunction

  task automatic exchange_list(input PacketList incoming, output PacketList previous, inout PacketList current);
    #1ns;
    previous = current;
    current = incoming;
  endtask

  function automatic SampleMap echo_map(input SampleMap value);
    return value;
  endfunction

  function automatic local_value_items::Item get_item();
    return current_item;
  endfunction

  function automatic local_value_items::Item update_item(
      input Mode mode, input local_value_items::Item next_item,
      output local_value_items::Item previous);
    state = mode;
    previous = current_item;
    current_item = next_item;
    return current_item;
  endfunction

  function automatic Link get_link();
    return link_store.value;
  endfunction

  function automatic Link update_link(input Mode mode, input Link next_link, output Link previous);
    state = mode;
    previous = link_store.value;
    link_store.value = next_link;
    return link_store.value;
  endfunction

  function automatic Mode copy_links(input LinkPair links, output LinkPair copied);
    copied = links;
    return state;
  endfunction

  function automatic ItemList copy_items(input Mode mode, input ItemList items);
    state = mode;
    return items;
  endfunction

  modport view(inout state, packet_state, sample_state, modes, ref mode_queue, message_state,
               import update, delayed, echo_packet, copy_message, echo_pair, echo_queue, exchange_list, echo_map,
                      get_item, update_item, get_link, update_link, copy_links, copy_items);
  modport read_only(input state, packet_state, sample_state);
  modport write_only(output state, packet_state, sample_state);
endinterface
