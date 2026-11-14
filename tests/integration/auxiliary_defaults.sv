package auxiliary_defaults_pkg;
  localparam int COUNT = 3;
  class Driver;
    int data;
    function new(int seed = 3);
      data = seed;
    endfunction
    virtual function int status(input int channel);
      return data + channel;
    endfunction
    virtual task transform(input int value, output int result);
      result = value + 1;
    endtask
    task dispatch(input int value, output int result);
      transform(value, result);
    endtask
    task update(input int delta, inout int current, output int updated);
      #1ns;
      current += delta;
      data = current;
      updated = data;
    endtask
  endclass
endpackage
