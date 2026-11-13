// Regression: capture may race, but a captured child must retain its identity.
package ref_nested_binding_pkg;
  typedef int Row[$];
  typedef Row Rows[$];
  class Driver;
    bit ready;
    int selector_calls;
    int selected;
    function int index_once();
      selector_calls++;
      ready = 1;
      return 1;
    endfunction
    virtual task work(ref Rows rows); endtask
  endclass
endpackage
