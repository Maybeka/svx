package ref_field_lease_pool_pkg;
  class Driver;
    int values[$] = '{10, 20};
    virtual function int work8(ref bit [7:0] value, const ref int increment); return -1; endfunction
    virtual function int work9(ref bit [8:0] value, const ref int increment); return -1; endfunction
    virtual function int work13(ref bit [12:0] value, const ref int increment); return -1; endfunction
    virtual function int work65(ref bit [64:0] value, const ref int increment); return -1; endfunction
    virtual task work8_task(ref bit [7:0] value, const ref int increment); endtask
    virtual task work65_task(ref bit [64:0] value, const ref int increment); endtask

    function int bump8(ref bit [7:0] value, ref int held, const ref int increment);
      value += increment; held += int'(value); return held;
    endfunction
    function int bump9(ref bit [8:0] value, ref int held, const ref int increment);
      value += increment; held += int'(value); return held;
    endfunction
    function int bump13(ref bit [12:0] value, ref int held, const ref int increment);
      value += increment; held += int'(value); return held;
    endfunction
    function int bump65(ref bit [64:0] value, ref int held, const ref int increment);
      value += increment; held += int'(value); return held;
    endfunction
    function void bump(ref int value); value += 100; endfunction
    task bump8_task(ref bit [7:0] value, ref int held, const ref int increment);
      #1; value += increment; held += int'(value);
    endtask
    task bump65_task(ref bit [64:0] value, ref int held, const ref int increment);
      #1; value += increment; held += int'(value);
    endtask

    function int exercise8();
      bit [7:0] value = 5; int increment = 3;
      int result = work8(value, increment);
      if (value != 11 || increment != 3) $fatal(1, "8-bit root or const identity lost");
      return result;
    endfunction
    function int exercise9();
      bit [8:0] value = 5; int increment = 3;
      int result = work9(value, increment);
      if (value != 11 || increment != 3) $fatal(1, "9-bit root or const identity lost");
      return result;
    endfunction
    function int exercise13();
      bit [12:0] value = 5; int increment = 3;
      int result = work13(value, increment);
      if (value != 11 || increment != 3) $fatal(1, "13-bit root or const identity lost");
      return result;
    endfunction
    function int exercise65();
      bit [64:0] value = 65'h1_0000_0000_0000_0005; int increment = 3;
      int result = work65(value, increment);
      if (value != 65'h1_0000_0000_0000_000b || increment != 3) $fatal(1, "65-bit root or const identity lost");
      return result;
    endfunction
    task exercise8_task(output int result);
      bit [7:0] value = 5; int increment = 3;
      work8_task(value, increment);
      if (value != 11 || increment != 3) $fatal(1, "8-bit task root or const identity lost");
      result = values[0];
    endtask
    task exercise65_task(output int result);
      bit [64:0] value = 65'h1_0000_0000_0000_0005; int increment = 3;
      work65_task(value, increment);
      if (value != 65'h1_0000_0000_0000_000b || increment != 3) $fatal(1, "65-bit task root or const identity lost");
      result = values[0];
    endtask
  endclass
endpackage
