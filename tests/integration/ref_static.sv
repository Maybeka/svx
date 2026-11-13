package ref_static_pkg;
  function automatic int package_edit(ref int value, const ref int alias_value, input int delta,
                                      output int observed, inout int total);
    value += delta;
    observed = alias_value;
    total += value;
    return value + alias_value;
  endfunction
  task automatic package_wait(ref int value, input int delta);
    #1ns; value += delta;
  endtask
  function automatic void package_grow(ref int words[$]); words.push_back(99); endfunction
  class Services;
    static function int edit(ref int value, const ref int alias_value, input int delta,
                             output int observed, inout int total);
      return package_edit(value, alias_value, delta, observed, total);
    endfunction
    static task wait_value(ref int value, input int delta); package_wait(value, delta); endtask
  endclass
  class Sink;
    function int edit(ref int value, const ref int alias_value, input int delta);
      value += delta;
      return value + alias_value;
    endfunction
    task wait_value(ref int value, input int delta); #1ns; value += delta; endtask
  endclass
  class Source;
    virtual function int closed_ref(ref int value, ref int alias_value, input int delta);
      return -1;
    endfunction
    virtual task closed_wait(ref int value, ref int alias_value, input int delta); endtask
    function int exercise();
      int value = 20;
      int result;
      result = closed_ref(value, value, 2);
      return result + value;
    endfunction
    task exercise_wait(output int result);
      int value = 10;
      fork
        closed_wait(value, value, 2);
        begin
          #1500ps;
          if (value != 12) $fatal(1, "instance callback target did not update original Ref live");
        end
      join
      result = value;
    endtask
  endclass
endpackage
