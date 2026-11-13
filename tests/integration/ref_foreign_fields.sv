package ref_foreign_fields_pkg;
  typedef struct { int count; } packet_t;
  function automatic void grow(ref int original, ref int words[$], const ref int alias_value);
    original += 1; words.push_back(original);
    if (original != alias_value) $fatal(1, "foreign whole-container Ref lost original alias");
  endfunction
  function automatic void touch(ref int original, ref int field_value, const ref int alias_value);
    original += 1; field_value += 2;
    if (original != alias_value) $fatal(1, "foreign field only call lost original alias");
  endfunction
  function automatic int apply(ref int original, ref int first, ref int first_alias,
                                ref int second, ref int local_value, ref string label,
                                const ref int original_alias, output int observed, inout int total);
    original += 1; first += 2; second += 3; local_value += 4;
    if (first_alias != first || original_alias != original) $fatal(1, "foreign field aliases were copied");
    label = {label, "-sv"}; observed = first; total += second + local_value;
    return original + first + second + local_value;
  endfunction
  task automatic wait_fields(ref int original, ref int first, ref int first_alias,
                              ref int second, ref int local_value, ref string label,
                              const ref int original_alias, output int observed, inout int total);
    #1ns;
    void'(apply(original, first, first_alias, second, local_value, label, original_alias, observed, total));
    #1ns;
  endtask
  class Owner;
    int fixeds[2];
    int words[$];
    packet_t packet;
    string label;
  endclass
  class Sink;
    function void grow(ref int original, ref int words[$], const ref int alias_value);
      ref_foreign_fields_pkg::grow(original, words, alias_value);
    endfunction
    function void touch(ref int original, ref int field_value, const ref int alias_value);
      ref_foreign_fields_pkg::touch(original, field_value, alias_value);
    endfunction
    function int apply(ref int original, ref int first, ref int first_alias,
                        ref int second, ref int local_value, ref string label,
                        const ref int original_alias, output int observed, inout int total);
      return ref_foreign_fields_pkg::apply(original, first, first_alias, second, local_value, label, original_alias, observed, total);
    endfunction
    task wait_fields(ref int original, ref int first, ref int first_alias,
                       ref int second, ref int local_value, ref string label,
                       const ref int original_alias, output int observed, inout int total);
      ref_foreign_fields_pkg::wait_fields(original, first, first_alias, second, local_value, label, original_alias, observed, total);
    endtask
  endclass
  class Services;
    function new(); $fatal(1, "static Ref target must never construct the source class"); endfunction
    static function void grow(ref int original, ref int words[$], const ref int alias_value);
      ref_foreign_fields_pkg::grow(original, words, alias_value);
    endfunction
    static function void touch(ref int original, ref int field_value, const ref int alias_value);
      ref_foreign_fields_pkg::touch(original, field_value, alias_value);
    endfunction
    static function int apply(ref int original, ref int first, ref int first_alias,
                               ref int second, ref int local_value, ref string label,
                               const ref int original_alias, output int observed, inout int total);
      return ref_foreign_fields_pkg::apply(original, first, first_alias, second, local_value, label, original_alias, observed, total);
    endfunction
    static task wait_fields(ref int original, ref int first, ref int first_alias,
                            ref int second, ref int local_value, ref string label,
                            const ref int original_alias, output int observed, inout int total);
      ref_foreign_fields_pkg::wait_fields(original, first, first_alias, second, local_value, label, original_alias, observed, total);
    endtask
  endclass
  class Source;
    virtual function int apply(ref int original, ref int alias_value); return -1; endfunction
    virtual task wait_fields(ref int original, ref int alias_value, input int mode); endtask
    function int exercise();
      int original = 20;
      int result;
      result = apply(original, original);
      if (original != 21) $fatal(1, "instance callback copied original Ref");
      return result;
    endfunction
    task exercise_wait(output int result);
      int original = 10;
      wait_fields(original, original, 0);
      result = original;
    endtask
  endclass
endpackage
