`timescale 1ns/1ps
`include "sv/svx_defs.svh"
package ref_alternating_pkg;
  int allocations;
  class A;
    int a_value = 10;
    int phase, tails;
    function new(); allocations++; endfunction
    virtual function int step(ref int count, input int amount, input int mode);
      count += amount;
      return count;
    endfunction
    virtual function void edit_queue(ref int words[$]);
      words.push_back(1);
    endfunction
    virtual function void clear(ref A peer);
      peer = null;
    endfunction
    virtual function int mixed(ref int count, input int amount, output int previous, inout int total);
      previous = count;
      count += amount;
      total += count;
      return count;
    endfunction
    virtual task mixed_task(ref int count, input int amount, output int previous, inout int total);
      previous = count;
      count += amount;
      phase = 1;
      #1ns;
      count += 1;
      total += count;
      phase = 2;
    endtask
    virtual task advance(ref int count, input int amount, input int mode);
      count += amount;
      phase = 1;
      if (mode == 9) #10ns;
      else #1ns;
      count += 1;
      phase = 2;
      tails++;
    endtask
  endclass
  `SVX_PY_PROXY(BProxy, "py://tests/integration/ref_alternating_entry/B", A)
  class C extends BProxy;
    int c_value = 30;
    virtual function int step(ref int count, input int amount, input int mode);
      int result;
      result = super.step(count, amount, mode);
      count += 100;
      return result + 100;
    endfunction
    virtual function void edit_queue(ref int words[$]);
      super.edit_queue(words);
      words.push_back(100);
    endfunction
    virtual function void clear(ref A peer);
      super.clear(peer);
      if (peer != null) $fatal(1, "native C lost cleared handle ref");
    endfunction
    virtual function int mixed(ref int count, input int amount, output int previous, inout int total);
      int result;
      result = super.mixed(count, amount, previous, total);
      count += 100;
      previous += 100;
      total += 100;
      return result + 100;
    endfunction
    virtual task mixed_task(ref int count, input int amount, output int previous, inout int total);
      super.mixed_task(count, amount, previous, total);
      count += 100;
      previous += 100;
      total += 100;
    endtask
    virtual task advance(ref int count, input int amount, input int mode);
      super.advance(count, amount, mode);
      count += 100;
    endtask
  endclass
endpackage
