package ref_pump_table_pkg;
  class Driver;
    virtual task work0(ref bit [7:0] value, const ref int amount);
      value += amount;
    endtask
    virtual task work0_again(ref bit [7:0] value, const ref int amount);
      value += amount;
    endtask
    virtual task work1(ref bit [8:0] value, const ref int amount);
      if (amount != 3) $fatal(1, "wrong initial live const Ref");
      #1ns;
      if (amount != 9) $fatal(1, "const Ref became a snapshot across shared dispatch");
      value += amount;
    endtask
    virtual task work2(ref bit [9:0] value, const ref int amount); value += amount; endtask
    virtual task work3(ref bit [10:0] value, const ref int amount); value += amount; endtask
    virtual task work4(ref bit [11:0] value, const ref int amount); value += amount; endtask
    virtual task work5(ref bit [12:0] value, const ref int amount); value += amount; endtask
    virtual task work6(ref bit [13:0] value, const ref int amount); value += amount; endtask
    virtual task work7(ref bit [14:0] value, const ref int amount); value += amount; endtask

    task execute(output int result);
      bit [7:0] value = 1;
      int amount = 3;
      fork
        begin #500ps; amount = 9; end
        work0(value, amount);
      join
      if (amount != 9 || value != 10) $fatal(1, "source Ref values were not retained");
      result = value;
    endtask
  endclass
endpackage
