package native_alias_origin_pkg;
  virtual class FactoryBase;
    pure virtual function string get_type_name();
  endclass
  class Factory #(type T = bit [7:0], parameter LIMIT = 'hffff,
                  parameter string NAME = "default") extends FactoryBase;
    T value;
    int seed;
    string constructor_name;
    function new(int seed = 7);
      super.new();
      this.seed = seed;
      constructor_name = get_type_name();
    endfunction
    virtual function string get_type_name(); return NAME; endfunction
    function longint get_limit(); return LIMIT; endfunction
  endclass
endpackage
package native_alias_pkg;
  typedef native_alias_origin_pkg::Factory#(bit [7:0], 'hffff, "unsigned") UnsignedFactory;
  typedef native_alias_origin_pkg::Factory#(bit [3:0], -16'sd3, "signed") SignedFactory;
endpackage
