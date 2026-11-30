package ref_uniform_selectors_pkg;
  typedef int Words[$];
  class FunctionDriver;
    Words values = '{10};
    virtual function void work0(ref Words words, const ref int amount); endfunction
    virtual function void work1(ref Words words, const ref int amount);
      words.push_back(amount);
    endfunction
    virtual function void work2(ref Words words, const ref int amount);
      words.push_back(amount + 1);
    endfunction
    function int execute();
      Words words = '{1};
      int amount = 3;
      work0(words, amount);
      return words.sum() + values.sum();
    endfunction
  endclass
  class TaskDriver;
    Words values = '{10};
    virtual task work0(ref Words words, const ref int amount); endtask
    virtual task work1(ref Words words, const ref int amount);
      #1;
      words.push_back(amount);
    endtask
    virtual task work2(ref Words words, const ref int amount);
      #1;
      words.push_back(amount + 1);
    endtask
    task execute(output int result);
      Words words = '{1};
      int amount = 3;
      work0(words, amount);
      result = words.sum() + values.sum();
    endtask
  endclass
endpackage
