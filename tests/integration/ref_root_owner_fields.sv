package ref_root_owner_fields_pkg;
  class Owner;
    int values[$];
    bit ready;
    virtual task work(ref int count, input int mode);
    endtask
    task host_work(ref int count, input int mode);
      work(count, mode);
    endtask
    virtual task work_queue(ref int counts[$]);
    endtask
    task host_queue(ref int counts[$]);
      work_queue(counts);
    endtask
  endclass
endpackage
