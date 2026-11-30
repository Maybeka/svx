package ref_two_target_selectors_pkg;
  class Driver;
    int stored = 10;
    virtual task first(ref int value, const ref int amount); endtask
    virtual task second(ref int value, const ref int amount);
      #1;
      value += amount;
      value += amount;
    endtask
    task execute(output int result);
      int value = 2;
      int amount = 3;
      first(value, amount);
      if (amount != 3) $fatal(1, "original const root changed");
      result = value + stored;
    endtask
  endclass
endpackage
