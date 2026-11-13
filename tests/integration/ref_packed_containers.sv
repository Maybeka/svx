package ref_packed_containers_pkg;
  class Driver;
    virtual task update(ref bit [12:5] high[$], ref bit [7:0] normal[$],
                        ref bit [-2:-5] dynamic_values[], ref bit [2:5] fixed_values[2],
                        ref bit [5:4][2:5] keyed[string], ref bit [12:5] nested[2][$],
                        ref logic [-1:-8] four_state[$]);
    endtask
  endclass
endpackage
