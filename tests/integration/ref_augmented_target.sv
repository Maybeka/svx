package ref_augmented_target_pkg;
  typedef int Row[$];
  class Driver;
    Row stored = '{10, 20, 30};
    int rhs_calls, index_calls;

    function int index_once();
      index_calls++;
      return 1;
    endfunction

    function int insert_rhs();
      rhs_calls++;
      stored.push_front(88);
      return 1;
    endfunction

    local task retained(ref int selected);
      selected += insert_rhs();
    endtask

    virtual task update(ref Row words, input int target_kind);
      if (target_kind == 0) retained(words[index_once()]);
      else words[index_once()] += insert_rhs();
    endtask
  endclass
endpackage
