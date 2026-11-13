interface ref_owner_bus;
  int status;
endinterface

package ref_owner_fields_pkg;
  typedef enum bit [2:0] {IDLE, ACTIVE} state_t;
  typedef struct { state_t state; int rows[$]; } Packet;
  class Item;
    int count;
  endclass
  class Base;
    protected int history[$];
    function void setup_history(); history = '{70, 80, 90}; endfunction
    function int history_at(input int index); return history[index]; endfunction
  endclass

  class Owner extends Base;
    int values[$];
    int aliases[$];
    Packet packets[$];
    Item items[$];
    virtual ref_owner_bus ports[$];
    bit ready;
    int bound_count;
    Owner peer;
    function void mark_bound(); bound_count++; endfunction
    virtual task work(input int mode);
    endtask
    task host_work(input int mode);
      work(mode);
    endtask
  endclass
endpackage
