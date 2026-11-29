package const_ref_boundary_pkg;
  class Reader;
    function int read_const(const ref int slot);
      return slot;
    endfunction
    function int read_writable(ref int slot);
      $display("CONST_REF_WRITABLE_CALLEE_ENTERED");
      return slot;
    endfunction
    function int change_writable(ref int slot);
      $display("CONST_REF_WRITABLE_CALLEE_ENTERED");
      return ++slot;
    endfunction
    virtual function int inspect(const ref int count);
      return count;
    endfunction
    virtual task inspect_later(const ref int count, output int observed);
      #1ns;
      observed = count;
    endtask
  endclass
endpackage
