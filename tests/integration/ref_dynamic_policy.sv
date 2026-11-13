package ref_dynamic_policy_pkg;
  typedef int Words[$];
  class Driver;
    Words stored;
    int fixed_words[2];
    virtual function void work(ref Words words, ref int dynamic_words[],
                               ref int assoc_words[string], ref int count); endfunction
    virtual task task_work(ref Words words, ref int dynamic_words[],
                           ref int assoc_words[string], ref int count); endtask
  endclass
  class Sink;
    function void increment(ref int value); value += 3; endfunction
    function int input_pair(input int first, input int second); return first + second; endfunction
    function void copyout_pair(output int first, inout int second);
      first = 11; second += 1;
    endfunction
  endclass
endpackage
