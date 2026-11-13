package ref_fixed_members_pkg;
  typedef struct { int count; } meta_t;
  typedef struct { int count; meta_t nested; int samples[3]; meta_t records[2]; } packet_t;
  class Driver;
    packet_t stored;
    int grid[2][3];
    int phase, tails;
    virtual function void update(ref int first, ref int second);
      first += 2;
      if (first != second) $fatal(1, "fixed member alias lost native identity");
      second += 3;
    endfunction
    function void update_meta(ref meta_t value);
      value.count += 11;
    endfunction
    function void update_row(ref int value[3]);
      value[0] += 100;
    endfunction
    task wait_update(ref int value);
      value += 2; phase = 1;
      #1ns;
      value += 3; phase = 2; tails++;
    endtask
    virtual function void apply(ref packet_t packet); endfunction
    virtual task apply_task(ref packet_t packet); endtask
    virtual function void apply_array(ref int words[4]); endfunction
    virtual task array_task(ref int words[4]); endtask
    virtual function void apply_remote(ref packet_t packet); endfunction
    virtual task remote_task(ref packet_t packet); endtask
    virtual task foreign_task(ref packet_t packet); endtask
  endclass
  class DerivedDriver extends Driver;
    virtual function void update(ref int first, ref int second);
      first += 1000;
    endfunction
  endclass
  class Sink;
    int bias, phase, tails, calls;
    function void update(ref int first, ref int second);
      first += bias;
      if (first != second) $fatal(1, "unrelated receiver lost original alias");
      second += 3; calls++;
    endfunction
    task advance(ref int value);
      value += bias; phase = 1;
      #1ns;
      value += 3; tails++; phase = 2;
    endtask
  endclass
endpackage
