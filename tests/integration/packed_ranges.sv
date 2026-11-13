package packed_ranges_pkg;
  typedef struct packed {
    bit [19:16] offset;
    bit [2:5] ascending;
    bit [-2:-5] negative;
    bit [5:4][2:5] matrix;
  } Record;

  class Item;
    bit [19:16] offset;
    bit [2:5] ascending;
    bit [-2:-5] negative;
    bit [5:4][2:5] matrix;
    logic [19:16] four_state;
    bit signed [19:16] signed_value;
    function int edges();
      return (offset[19] << 7) | (offset[16] << 6) |
             (ascending[2] << 5) | (ascending[5] << 4) |
             (negative[-2] << 3) | (negative[-5] << 2) |
             (matrix[5][2] << 1) | matrix[4][5];
    endfunction
    function bit [5:4][2:5] echo(input bit [5:4][2:5] data,
                                inout bit [2:5] update, output bit [19:16] copy);
      update = update ^ 4'ha;
      copy = offset;
      return data;
    endfunction
    function Record echo_record(input Record value); return value; endfunction
  endclass
endpackage

package class_origin_pkg;
  class Base;
    int tag = 9;
    function int get_tag(); return tag; endfunction
  endclass
  class Registry #(type T = int) extends Base;
    T value;
  endclass
endpackage

package class_alias_pkg;
  import class_origin_pkg::*;
  class Base; string unrelated; endclass
  typedef Registry#(bit [7:0]) Alias;
  typedef Alias Again;
  class Child extends Again;
    int extra = 11;
  endclass
endpackage
