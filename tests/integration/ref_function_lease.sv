package ref_function_lease_pkg;
  typedef int Words[$];
  class Driver;
    virtual function int queue_work(ref Words words, ref int count, ref string note); return -1; endfunction
    virtual function int dynamic_work(ref int words[], ref int count, ref string note); return -1; endfunction
    virtual function int assoc_work(ref int words[string], ref int count, ref string note); return -1; endfunction
    virtual function int read_work(const ref Words words, ref int count); return -1; endfunction
    virtual function void string_work(ref string words[$], input string expected_parent); endfunction
    virtual function void guard_work(ref Words words); endfunction
    virtual function int recover_work(ref Words words); return -1; endfunction
    virtual function int pair_work(ref Words words); return -1; endfunction
  endclass
  class Sink;
    function int observe(const ref int value); return value; endfunction
    function int observe_update(const ref int value, ref int count); count += value; return value; endfunction
    function int mix(ref int value, ref int count, ref int scratch, const ref int alias_value, ref string note);
      value += count; count++; scratch += value; note = {note, "-native"};
      if (alias_value != value) $fatal(1, "function held aliases split");
      return value + count;
    endfunction
    function void prefix(ref string value); value = {"native-", value}; endfunction
  endclass
endpackage
