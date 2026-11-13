package ref_child_borrow_pkg;
  typedef int Row[$];
  typedef Row Rows[$];
  class Driver;
    virtual task work(ref Rows rows); endtask
  endclass
endpackage
