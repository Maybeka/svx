package parameters_pkg;
  class Packet #(int W = 8, type T = bit[W-1:0]);
    T data;
  endclass
  class Named #(string NAME = "default");
    int count;
  endclass
  class Driver;
    Packet#(9, bit[8:0]) item;
    Named#("a b") named_item;
    function new();
      item = new();
      item.data = 9'h125;
      named_item = new();
      named_item.count = 23;
    endfunction
    function Packet#(9, bit[8:0]) echo(input Packet#(9, bit[8:0]) value);
      return value;
    endfunction
    function int read(input Packet#(9, bit[8:0]) value);
      return value.data;
    endfunction
    function int read_named(input Named#("a b") value);
      return value.count;
    endfunction
  endclass
endpackage
