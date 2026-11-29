package constructor_virtual_context_pkg;
  class Driver;
    int seed;
    bit [7:0] data[$];
    function new(int seed = 7);
      this.seed = seed;
      observe();
    endfunction
    virtual function int observe();
      return seed;
    endfunction
  endclass
endpackage
