package ref_mixed_roots_pkg;
  typedef enum int { READY = 0, DONE = 5 } state_t;
  typedef struct { int count; string text; } packet_t;
  function automatic void aggregate(const ref int original, ref packet_t packet,
                                     ref state_t state, ref int fixeds[2], ref real samples[],
                                     ref string words[$], ref int names[string]);
    packet.count = original;
    packet.text = "sv";
    state = DONE;
    fixeds[0] += 1; fixeds[1] = original;
    samples = new[2]; samples[0] = 1.5; samples[1] = 2.5;
    words.push_back("sv"); names["sv"] = original;
  endfunction
  function automatic int mix(ref int original, ref int local_value, ref int local_alias,
                             const ref int original_alias, ref string label,
                             output int observed, inout int total);
    original += 1;
    local_value += 2;
    if (local_alias != local_value || original_alias != original)
      $fatal(1, "mixed Ref aliases were copied");
    label = {label, "+"};
    observed = original_alias;
    total += local_value;
    return original + local_value + local_alias;
  endfunction
  task automatic mix_wait(ref int original, ref int local_value, ref int local_alias,
                           const ref int original_alias, ref string label);
    int observed, total = 0;
    #1ns;
    void'(mix(original, local_value, local_alias, original_alias, label, observed, total));
  endtask
  class Services;
    static function int apply(ref int original, ref int local_value, ref int local_alias,
                              const ref int original_alias, ref string label,
                              output int observed, inout int total);
      return mix(original, local_value, local_alias, original_alias, label, observed, total);
    endfunction
    static task wait_value(ref int original, ref int local_value, ref int local_alias,
                            const ref int original_alias, ref string label);
      mix_wait(original, local_value, local_alias, original_alias, label);
    endtask
  endclass
  class Sink;
    function int apply(ref int original, ref int local_value, ref int local_alias,
                        const ref int original_alias, ref string label,
                        output int observed, inout int total);
      return mix(original, local_value, local_alias, original_alias, label, observed, total);
    endfunction
    task wait_value(ref int original, ref int local_value, ref int local_alias,
                     const ref int original_alias, ref string label);
      mix_wait(original, local_value, local_alias, original_alias, label);
    endtask
  endclass
  class Source;
    virtual function int apply(ref int original, ref int alias_value); return -1; endfunction
    virtual task wait_value(ref int original, ref int alias_value); endtask
    function int exercise();
      int original = 20;
      int result;
      result = apply(original, original);
      if (original != 23) $fatal(1, "mixed Ref replaced original storage");
      return result;
    endfunction
    task exercise_wait(output int result);
      int original = 10;
      fork
        wait_value(original, original);
        begin
          #1500ps;
          if (original != 11) $fatal(1, "mixed Ref not observable before callback returns");
        end
      join
      result = original;
    endtask
  endclass
endpackage
