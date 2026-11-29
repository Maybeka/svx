package output_default_pkg;
  typedef struct { bit [7:0] tag; logic [3:0] flags; } Packet;
  class Port;
    virtual function bit [7:0] typed_read(output bit [7:0] data);
      return data;
    endfunction
    virtual function bit [7:0] plain_read(output bit [7:0] data);
      return data;
    endfunction
    virtual function void untouched(output bit [7:0] data);
    endfunction
    virtual function void logic_untouched(output logic [7:0] data);
    endfunction
    virtual task partial_packet(input bit [7:0] seed, output Packet packet);
      #1ns;
      packet.tag = seed;
    endtask
  endclass
endpackage
