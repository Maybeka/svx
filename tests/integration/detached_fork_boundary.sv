`timescale 1ns/1ps
package detach_pkg;
  int started, finished;
  function automatic void mark(bit done);
    if (done) finished++; else started++;
  endfunction
  task automatic child();
    mark(0); #1ns; mark(1);
  endtask
  class Gate;
    virtual function int sample(int value);
      return value + 2;
    endfunction
    task exchange(int seed, output int observed, inout int current);
      observed = sample(seed);
      #1ns;
      current += observed;
    endtask
    virtual function int launch();
      fork child(); join_none
      return started;
    endfunction
    virtual function int launch_copy(ref int value);
      int copy = value;
      fork
        begin
          if (copy != 17) $fatal(1,"lost captured value");
          child();
        end
      join_none
      return started;
    endfunction
  endclass
endpackage
