package ref_single_bindings_pkg;
  timeunit 1ns;
  timeprecision 1ps;
  class Driver;
    int count = 20;
    int seen;
    function void bump(ref int value); value++; endfunction
    function int observe(const ref int value); return value; endfunction
    task grow(ref int value); #1ns; value += 2; endtask
    task inspect(const ref int value); #1ns; seen = value; endtask
    virtual function void function_work(ref int values[$]); endfunction
    virtual task task_work(ref int values[$]); endtask
  endclass
endpackage
