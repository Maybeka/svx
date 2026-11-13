package ref_binding_order_control_pkg;
  typedef int Row[$];
  typedef Row Rows[$];
  class Driver;
    Rows owned = '{'{1, 2}, '{10, 20, 30}};
    int mode;
    int selector_calls;
    int initial_value;
    bit bound_ready;

    function int index_once();
      selector_calls++;
      if (mode == 0) owned[1].push_front(88);
      return 1;
    endfunction

    function void mark_bound(input int observed);
      initial_value = observed;
      bound_ready = 1;
    endfunction

    local task leaf(ref int value, input int kind);
      int expected = kind == 0 ? 10 : 20;
      if (value != expected) $fatal(1, "wrong controlled SV initial binding");
      mark_bound(value);
      #1ns;
      if (value != expected) $fatal(1, "controlled SV reference changed identity");
      value++;
    endtask

    local task row(ref Row value, input int kind);
      leaf(value[index_once()], kind);
    endtask

    virtual task work(ref Rows rows, input int kind);
      row(rows[1], kind);
    endtask
  endclass
endpackage
