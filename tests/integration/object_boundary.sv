package object_boundary_pkg;
  typedef struct { int count; int tag; } state_t;

  class Ledger;
    state_t state;
    int values[$];

    function new();
      state = '{count:7, tag:4};
      values = '{10, 20};
    endfunction

    virtual function int update(int delta);
      state.count += delta;
      values[1] += delta;
      return state.count;
    endfunction

    function int native_count();
      return state.count;
    endfunction
  endclass
endpackage
