interface ref_handle_bus;
  int value;
endinterface

package ref_handle_borrow_pkg;
`ifdef SVX_REF_VIF_BORROW
  typedef virtual ref_handle_bus Item;
`else
  class Item;
    int value;
    function new(int initial_value = 0);
      value = initial_value;
    endfunction
  endclass
`endif
  class Driver;
    virtual task work(ref Item items[$]); endtask
  endclass
endpackage
