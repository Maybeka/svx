`timescale 1ns/1ps
package ref_binding_suffix_pkg;
  class Driver;
    bit [7:0] field_first;
    bit [9:0] field_v2;
    bit [22:0] field_v15;
    function void bump(ref bit [7:0] first, const ref bit [7:0] alias_first,
      ref bit [8:0] v1, ref bit [9:0] v2, ref bit [10:0] v3,
      ref bit [11:0] v4, ref bit [12:0] v5, ref bit [13:0] v6,
      ref bit [14:0] v7, ref bit [15:0] v8, ref bit [16:0] v9,
      ref bit [17:0] v10, ref bit [18:0] v11, ref bit [19:0] v12,
      ref bit [20:0] v13, ref bit [21:0] v14, ref bit [22:0] v15);
      first += 1;
      if (alias_first != first) $fatal(1, "const Ref lost its live alias");
      v1 += 2;
      v2 += 3;
      v3 += 4;
      v4 += 5;
      v5 += 6;
      v6 += 7;
      v7 += 8;
      v8 += 9;
      v9 += 10;
      v10 += 11;
      v11 += 12;
      v12 += 13;
      v13 += 14;
      v14 += 15;
      v15 += 16;
    endfunction

    task bump_task(ref bit [7:0] first, const ref bit [7:0] alias_first,
      ref bit [8:0] v1, ref bit [9:0] v2, ref bit [10:0] v3,
      ref bit [11:0] v4, ref bit [12:0] v5, ref bit [13:0] v6,
      ref bit [14:0] v7, ref bit [15:0] v8, ref bit [16:0] v9,
      ref bit [17:0] v10, ref bit [18:0] v11, ref bit [19:0] v12,
      ref bit [20:0] v13, ref bit [21:0] v14, ref bit [22:0] v15);
      first += 4;
      if (alias_first != first) $fatal(1, "task const Ref lost its live alias");
      #2;
      bump(first, alias_first, v1, v2, v3, v4, v5, v6, v7, v8, v9,
           v10, v11, v12, v13, v14, v15);
    endtask
  endclass
endpackage
