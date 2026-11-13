package ref_lease_native_pkg;
  typedef int Words[$];
  typedef struct { int count; int samples[3]; } packet_t;
  class Driver;
    Words stored;
    virtual task work(ref Words words); endtask
    virtual task field_work(); endtask
    virtual task dynamic_work(ref int words[]); endtask
    virtual task assoc_work(ref int words[string]); endtask
    virtual task read_work(const ref Words words); endtask
    virtual task string_work(ref string words[$]); endtask
    virtual task fields_work(ref Words words); endtask
    virtual task subfields_work(ref Words words); endtask
    virtual function int field_function(); return -1; endfunction
    virtual function void field_function_task(); endfunction
    virtual task direct_fields(); endtask
    virtual task nested_fields(); endtask
  endclass
  class Owner;
    int count;
    string label;
    packet_t packet;
    int grid[2][3];
  endclass
  class Sink;
    int phase, tails, edits;
    virtual task notify(); endtask
    task nested(ref int value);
      value++;
      notify();
      value++; tails++;
    endtask
    function void edit(ref int first, ref int second);
      first += 2;
      if (first != second) $fatal(1, "captured native aliases split");
      second += 3;
      edits++;
    endfunction
    function int observe(const ref int value); return value; endfunction
    function void mix(ref int value, ref int local_value, const ref int alias_value, ref string note,
                      output int previous, inout int total);
      previous = value;
      value += local_value;
      local_value++;
      total += local_value;
      note = {note, "-function"};
      if (alias_value != value) $fatal(1, "mixed held/local call lost captured alias");
      edits++;
    endfunction
    function int observe_update(const ref int value, ref int local_value);
      local_value += value;
      return value;
    endfunction
    task advance(ref int value, input int delta);
      value += delta; phase = 1;
      #1ns;
      value += 3; tails++;
    endtask
    task advance_mix(ref int value, ref int local_value, ref string note, input int delta);
      value += delta; local_value += 7; note = {note, "-begin"}; phase = 1;
      #1ns;
      value += 3; local_value += 11; note = {note, "-end"}; tails++;
    endtask
    task field_mix(ref int value, ref int first, ref int second, const ref int first_alias,
                   ref string label, ref int local_value);
      value += first; first += 2;
      if (first_alias != first) $fatal(1, "SV field alias was copied or split");
      second += first; label = {label, "-field"}; local_value += second;
      phase = 1;
      #1ns;
      value += second; first += local_value; label = {label, "-end"};
      local_value += first; tails++;
    endtask
  endclass
endpackage
