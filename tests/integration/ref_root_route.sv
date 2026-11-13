package root_route_pkg;
  typedef int Count;
  typedef int Index;
  virtual class Driver;
    int phase, tails;
    int saved_first, saved_second;
    pure virtual function int relay(ref int value);
    pure virtual task relay_task(ref int value);
    virtual function void inherited_fields(ref int value); endfunction
    virtual task inherited_fields_task(ref int value); endtask
    virtual function void probe(ref int value);
      value += 1;
    endfunction
    virtual function void probe_call(ref int value);
      value += 2;
    endfunction
    virtual function void probe_0(ref int value);
      value += 3;
    endfunction
    virtual function int root_cycle(ref int value);
      return root_cycle(value);
    endfunction
    virtual function void aliases(ref Count first, ref Index second);
      first += 1;
      second += 2;
    endfunction
    virtual function void watch(ref int value);
      value += 10;
    endfunction
    virtual task settle(ref int count, input int delta);
      count += delta;
      phase = 1;
      #1ns;
      count += 1;
      phase = 2;
      tails++;
    endtask
    virtual function int typed(ref int first, ref string label, ref int second, ref real voltage,
                               output int previous, inout int total);
      previous = first;
      first += 1;
      second += 2;
      label = {label, "-sv"};
      voltage += 0.5;
      total += first + second;
      return first * 100 + second;
    endfunction
    virtual function int edit_queue(ref int words[$], ref int count);
      words.push_front(count);
      count = words.pop_back();
      return words.size();
    endfunction
    virtual function void clear(ref Driver peer);
      peer = null;
    endfunction
    virtual function int apply(ref int first, ref int second, input int step, input int mode,
                               output int previous, inout int total);
      previous = first;
      first += step;
      second += 2;
      total += first + second;
      return first * 100 + second;
    endfunction
    virtual task timed(ref int first, ref int second, input int step, input int mode,
                       output int previous, inout int total);
      previous = first;
      first += step;
      phase = 1;
      if (mode == 3) #10ns;
      else #1ns;
      watch(first);
      second += 2;
      total += first + second;
      phase = 2;
      tails++;
    endtask
  endclass
  virtual class ProbeMiddle extends Driver;
    virtual function void probe(ref int value);
      value += 50;
    endfunction
  endclass
  virtual class InheritedDriver extends ProbeMiddle;
    int child_value = 20;
    int child_words[2];
    virtual function void probe(ref int value);
      value += 100;
    endfunction
    virtual function int route(ref int child, input int mode, output int previous, inout int total);
      return -1;
    endfunction
    virtual task route_task(ref int child, input int mode);
      phase = -100;
    endtask
  endclass
endpackage
