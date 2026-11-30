package ref_multi_binding_pkg;
  class Driver;
    function void touch(ref int value, const ref int alias_value);
      value++;
      if (alias_value != value) $fatal(1, "touch lost alias");
    endfunction
    function void touch_other(ref int other, const ref int alias_other);
      other += 10;
      if (alias_other != other) $fatal(1, "touch_other lost alias");
    endfunction
  endclass
endpackage
