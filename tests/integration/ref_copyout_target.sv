package ref_copyout_target_pkg;
  class Driver;
    virtual task produce(output int item);
      item = 77;
      #2;
    endtask
    virtual task exchange(inout int item);
      item = 77;
      #2;
    endtask
  endclass
endpackage
