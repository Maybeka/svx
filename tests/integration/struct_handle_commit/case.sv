package review_pkg;
  class Item;
    int n;
  endclass
  typedef struct { int tag; Item child; } Packet;
  typedef struct { Item fixed_items[2]; Item dyn_items[]; Item q[$]; Item by_key[string]; } Collections;
  typedef class Owner;
  Owner watched;
  class Owner;
    Packet packet;
    Collections slots;
    function new();
      packet.tag = 7; packet.child = new(); packet.child.n = 11;
      slots.fixed_items = '{packet.child,packet.child};
      slots.dyn_items = new[2]; slots.dyn_items = slots.fixed_items;
      slots.q = slots.fixed_items;
      slots.by_key["a"] = packet.child; slots.by_key["b"] = packet.child;
      if (watched == null) watched=this;
    endfunction
    function bit intact();
      return slots.fixed_items[0] == packet.child && slots.fixed_items[1] == packet.child &&
        slots.dyn_items.size() == 2 && slots.dyn_items[0] == packet.child && slots.dyn_items[1] == packet.child &&
        slots.q.size() == 2 && slots.q[0] == packet.child && slots.q[1] == packet.child &&
        slots.by_key.num() == 2 && slots.by_key["a"] == packet.child && slots.by_key["b"] == packet.child;
    endfunction
    function Packet copy_packet(); return packet; endfunction
    function void replace(input Packet incoming); packet = incoming; endfunction
    function bit same(input Packet incoming); return packet.child == incoming.child; endfunction
    function int child_n(); return packet.child == null ? -1 : packet.child.n; endfunction
    function int tag(); return packet.tag; endfunction
    function void set_child_n(int n); packet.child.n = n; endfunction
  endclass
endpackage
