package ctor_escape_pkg;
  typedef class Driver;
  class Observer;
    Driver held;
    int visits;
    function void remember(Driver d);
      held = d;
      visits++;
    endfunction
  endclass
  Observer observer;
  class Driver;
    int count;
    function new(int seed);
      count = seed;
      observer.remember(this);
    endfunction
    function int local_read(); return count; endfunction
    virtual function int identify(); return count; endfunction
  endclass
endpackage
