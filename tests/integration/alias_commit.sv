package alias_commit_pkg;
  int watched, second;
  class Driver;
    function int peek(); return watched; endfunction
    virtual function void mixed(ref int live, inout int deferred);
      live = 21;
      if (deferred != 10 && deferred != 12) $fatal(1, "copy-in changed");
      deferred = 31;
      if (live != 21) $fatal(1, "inout published early");
    endfunction
    virtual function void outputs(output int first, output int last);
      last = 42;
      first = 41;
    endfunction
  endclass
endpackage
