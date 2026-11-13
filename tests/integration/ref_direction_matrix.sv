package ref_direction_matrix_pkg;
  int actual_value;
  int observed;
  int phase;
  class Driver;
    function void inner_input(input int value);
      value = 9; observed = actual_value;
    endfunction
    function void inner_output(output int value);
      value = 9; observed = actual_value;
    endfunction
    function void inner_inout(inout int value);
      value = 9; observed = actual_value;
    endfunction
    function void inner_ref(ref int value);
      value = 9; observed = actual_value;
    endfunction
    task task_input(input int value);
      value = 9; observed = actual_value; phase = 1;
      #1ns; value++; phase = 2;
    endtask
    task task_output(output int value);
      value = 9; observed = actual_value; phase = 1;
      #1ns; value++; phase = 2;
    endtask
    task task_inout(inout int value);
      value = 9; observed = actual_value; phase = 1;
      #1ns; value++; phase = 2;
    endtask
    task task_ref(ref int value);
      value = 9; observed = actual_value; phase = 1;
      #1ns; value++; phase = 2;
    endtask
    virtual function int outer_input(input int value, input int mode);
      return -1;
    endfunction
    virtual function int outer_output(output int value, input int mode);
      return -1;
    endfunction
    virtual function int outer_inout(inout int value, input int mode);
      return -1;
    endfunction
    virtual function int outer_ref(ref int value, input int mode);
      return -1;
    endfunction
    virtual task outer_task_input(input int value, input int mode); endtask
    virtual task outer_task_output(output int value, input int mode); endtask
    virtual task outer_task_inout(inout int value, input int mode); endtask
    virtual task outer_task_ref(ref int value, input int mode); endtask
  endclass
endpackage
