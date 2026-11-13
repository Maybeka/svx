package checked_sv_directions_pkg;
  class Driver;
    task exchange(input int seed, output int observed, inout int total);
      observed = seed;
      #2ns;
      total += seed;
    endtask

    virtual task callback(input int seed, output int observed, inout int total);
      exchange(seed, observed, total);
    endtask

    task host_callback(input int seed, output int observed, inout int total);
      callback(seed, observed, total);
    endtask

    static function void static_exchange(input int seed, output int observed, inout int total);
      observed = seed;
      total += seed;
    endfunction

    function void shapes(output int values[], inout int rows[$], output bit [7:0] flags);
      values = '{4, 5, 6};
      rows.push_back(7);
      flags = 8'hc3;
    endfunction
  endclass
endpackage
