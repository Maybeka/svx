package ref_cli_borrow_pkg;
  typedef int Row[$];
  typedef Row Rows[$];
  typedef struct { int values[$]; } Packet;
  class Driver;
    bit bind_ready;
    int mark_calls;
    Rows stored = '{'{1,2}, '{10,20,30}, '{40,50}};
    function int mark(); mark_calls++; bind_ready = 1; return 1; endfunction
    virtual task work(ref Rows values); endtask
    virtual task concurrent(ref Rows values, input int duration); endtask
    task host(); work(stored); endtask
    // Compile both accessors: packet.values must not collide with packet_values.
    virtual task compare(ref Packet packet, ref int packet_values[$]); endtask
  endclass
endpackage
