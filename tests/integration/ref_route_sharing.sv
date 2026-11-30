package ref_route_sharing_pkg;
  typedef int Words[$];
  typedef bit [7:0] ByteWords[$];
  typedef bit [15:0] HalfWords[$];
  typedef struct { int count; } Record;
  class Parent;
    Words values;
    virtual function void a(ref int value);
      value += 1;
    endfunction
    virtual function void b(ref int value);
      value += 10;
    endfunction
    function int execute_scope();
      int value = 1;
      a(value);
      b(value);
      return value;
    endfunction
  endclass
  class Derived extends Parent;
    virtual function void a(ref int value);
      value += 100;
    endfunction
  endclass
  class Driver;
    Words values;
    int receiver_tag;
    Record records[2] = '{default: '{count: 0}};
    virtual function void bump_record(ref Record value);
      value.count++;
    endfunction
    virtual function int receiver(ref int value);
      value += receiver_tag;
      return receiver_tag;
    endfunction
    virtual function int receiver_other(ref int value);
      value += 2 * receiver_tag;
      return 2 * receiver_tag;
    endfunction
    function int execute_receiver();
      int value = 1;
      int result = receiver(value);
      return result + value;
    endfunction
    function int execute_receiver_other();
      int value = 2;
      int result = receiver_other(value);
      return result + value;
    endfunction
    virtual task first(ref Words words, const ref int amount);
      words.push_back(amount);
    endtask
    virtual task second(ref Words words, const ref int amount);
      words.push_back(amount + 1);
    endtask
    virtual task third(ref Words words, const ref int amount);
      words.push_back(amount + 2);
    endtask
    virtual function void first_sync(ref Words words, const ref int amount);
      words.push_back(amount);
    endfunction
    virtual function void second_sync(ref Words words, const ref int amount);
      words.push_back(amount + 1);
    endfunction
    virtual function void third_sync(ref Words words, const ref int amount);
      words.push_back(amount + 2);
    endfunction
    function int execute_sync();
      Words words;
      int amount = 3;
      first_sync(words, amount);
      second_sync(words, amount);
      third_sync(words, amount);
      return words.sum() + values.sum();
    endfunction
    virtual task visit_bytes(ref ByteWords items, const ref int amount);
      items.push_back(8'(amount));
    endtask
    virtual task visit_halves(ref HalfWords items, const ref int amount);
      items.push_back(16'(amount + 10));
    endtask
    virtual function void visit_bytes_sync(ref ByteWords items, const ref int amount);
      items.push_back(8'(amount));
    endfunction
    virtual function void visit_halves_sync(ref HalfWords items, const ref int amount);
      items.push_back(16'(amount + 10));
    endfunction
    virtual task child_task(ref ByteWords items);
    endtask
    virtual function void child_sync(ref ByteWords items);
    endfunction
    task execute_child(output int total);
      ByteWords bytes;
      records[0].count = 5;
      child_task(bytes);
      total = bytes.sum();
    endtask
    function int execute_child_sync();
      ByteWords bytes;
      records[1].count = 7;
      child_sync(bytes);
      return bytes.sum();
    endfunction
    task execute_heterogeneous(output int total);
      ByteWords bytes;
      HalfWords halves;
      int amount = 5;
      visit_bytes(bytes, amount);
      amount = 7;
      visit_halves(halves, amount);
      total = bytes.sum() + halves.sum();
    endtask
    function int execute_heterogeneous_sync();
      ByteWords bytes;
      HalfWords halves;
      int amount = 11;
      visit_bytes_sync(bytes, amount);
      amount = 13;
      visit_halves_sync(halves, amount);
      return bytes.sum() + halves.sum();
    endfunction
    task execute(output int total);
      Words words;
      int amount = 3;
      first(words, amount);
      second(words, amount);
      third(words, amount);
      total = words.sum() + values.sum();
    endtask
  endclass
endpackage
