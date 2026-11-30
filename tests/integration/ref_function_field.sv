package ref_function_field_pkg;
  typedef int Words[$];
  typedef int Counts[string];
  typedef string Names[$];
  typedef struct { int grid[2]; } Row;
  class Driver;
    Words stored;
    virtual function int work(ref int count, ref string note); return -1; endfunction
    virtual function int work_named(ref int tally, ref string message); return -1; endfunction
    virtual function int roots(ref Words words, ref int count, ref string note); return -1; endfunction
    function int root_value(const ref int count); return count; endfunction
    virtual function int plain(input int mode, output int observed, inout int total); return -1; endfunction
    virtual function int bare(); return -1; endfunction
    virtual function string rename(); return ""; endfunction
    virtual function int multi(ref Words words); return -1; endfunction
    virtual task multi_task(ref Words words, input bit external_write = 0); endtask
    virtual function int keyed(ref Words words, ref Counts counts, ref Names names); return -1; endfunction
    virtual function void string_pair(ref Words words, ref Names names); endfunction
    virtual function int directions(ref Words words); return -1; endfunction
    virtual function int multi_view(ref Words words, ref Names names); return -1; endfunction
    virtual task multi_view_task(ref Words words, ref Names names); endtask
  endclass
  class Owner;
    Words words;
    string names[$];
    int counter;
    int fixed_values[2];
    Row rows[$];
  endclass
  class Sink;
    int entered;
    function int mix(ref int value, ref int count, ref int scratch, const ref int alias_value, ref string note);
      value += count; count++; scratch += value; note = {note, "-native"};
      if (alias_value != value) $fatal(1, "function field aliases split");
      return value + count;
    endfunction
    function int inspect(const ref Words words, const ref int count); return words.size() + count; endfunction
    function int root_count(const ref int count); return count; endfunction
    function void prefix(ref string value); value = {"native-", value}; endfunction
    task wait_mix(ref int value, ref int count, ref int scratch, const ref int alias_value, ref string note);
      int result;
      entered++;
      #1;
      result = mix(value, count, scratch, alias_value, note);
    endtask
    function void prefix_pair(input int seed, ref string first, ref string second);
      first = $sformatf("%0d:%s", seed, first);
      second = $sformatf("%0d:%s", seed, second);
    endfunction
    function int directions(input int seed, output int observed, inout int total,
                            ref int first, ref int second, const ref int alias_value, ref string note);
      int scratch = 5;
      int result = mix(first, second, scratch, alias_value, note);
      observed = result;
      total += seed;
      return result;
    endfunction
  endclass
endpackage
