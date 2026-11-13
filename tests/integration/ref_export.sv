interface ref_export_if;
  logic ready;
  function void set_ready(input bit value);
    ready = value;
  endfunction
  function bit get_ready();
    return ready;
  endfunction
endinterface

package ref_export_pkg;
  typedef enum bit [3:0] {STATE_IDLE = 1, STATE_BUSY = 6} state_t;
  typedef struct packed {logic [3:0] data; bit valid;} packed_t;
  typedef struct {
    int count;
    int values[2];
  } packet_t;

  class Driver;
    int count;
    int normal_count;
    int unwanted_count;
    int samples[2] = '{5, 6};
    int rows[1][$];
    virtual function void update(ref int count);
      count += 100;
    endfunction
    virtual function int peek(const ref int count);
      return count;
    endfunction
    virtual function int mixed(input int step, ref int count, output int previous, inout int total);
      previous = count;
      count += step;
      total += count;
      return count;
    endfunction
    virtual function int directions(input int seed, output int observed, inout int total);
      observed = seed;
      total += seed;
      return total;
    endfunction
    virtual task directions_timed(input int seed, output int observed, inout int total);
      observed = seed;
      #2;
      total += seed;
    endtask
    virtual task fixed_borrow(ref int words[2]);
      words[0]++;
    endtask
    virtual task fixed_cancelled(ref int words[2]);
      #2;
      words[0] = 1000;
    endtask
    virtual task projected_borrow(ref int actual);
      actual++;
    endtask
    virtual task projected_cancelled(ref int actual);
      #2;
      actual = 1000;
    endtask
    virtual function void borrow_queue(ref int rows[1][$]);
      rows[0].push_back(100);
    endfunction
    virtual function int const_borrow_queue(const ref int rows[1][$]);
      return rows[0].size();
    endfunction
    virtual task timed(ref int count);
      #1;
      count += 100;
    endtask
    virtual function void aggregate(ref packet_t packet, ref int words[$]);
      packet.count += 100;
    endfunction
    virtual function int read_packet(const ref packet_t packet);
      return packet.count;
    endfunction
    virtual function void typed_values(ref logic [7:0] flags, ref int keyed[string]);
      flags = '0;
      keyed.delete();
    endfunction
    virtual function void enum_packed(ref state_t state, ref bit signed [15:0] word,
                                     ref packed_t packet);
      state = STATE_BUSY;
    endfunction
    virtual function void scalar_values(ref string label, ref real voltage);
      label = "original";
    endfunction
    virtual function void handles(ref Driver target, input Driver replacement);
      target = replacement;
    endfunction
    virtual function void clear_handle(ref Driver target);
      target = null;
    endfunction
    function void modify_handle(input Driver target);
      target.count++;
    endfunction
    function int handle_count(input Driver target);
      return target.count;
    endfunction
    virtual function int observe_handle(const ref Driver target);
      return target.count;
    endfunction
    virtual function void handle_queue(ref Driver targets[$], input Driver replacement);
      targets.push_back(replacement);
    endfunction
    virtual function int read_handles(const ref Driver targets[$]);
      return targets.size();
    endfunction
    virtual task iterate_values(const ref packet_t packets[$], const ref Driver targets[$]);
    endtask
    virtual function void handle_shapes(ref Driver fixeds[2], ref Driver dynamics[],
                                       ref Driver keyed[string], input Driver replacement);
      fixeds[0] = replacement;
    endfunction
    virtual function void alias_handles(ref Driver first, ref Driver second, input Driver replacement);
      first = replacement;
    endfunction
    virtual function void swap_vifs(ref virtual ref_export_if first, ref virtual ref_export_if second);
      virtual ref_export_if saved = first;
      first = second;
      second = saved;
    endfunction
    virtual function void clear_vif(ref virtual ref_export_if target);
      target = null;
    endfunction
    virtual function void assign_vif(ref virtual ref_export_if target, input virtual ref_export_if replacement);
      target = replacement;
    endfunction
    virtual function void vif_queue(ref virtual ref_export_if targets[$], input virtual ref_export_if replacement);
      targets.push_back(replacement);
    endfunction
    virtual function int read_vifs(const ref virtual ref_export_if targets[$]);
      return targets.size();
    endfunction
    function void touch_vif(input virtual ref_export_if target);
      target.ready = 1;
    endfunction
    function int vif_ready(input virtual ref_export_if target);
      return target.ready;
    endfunction
    virtual function int observe_vif(const ref virtual ref_export_if target);
      return target.ready;
    endfunction
    task host_update();
      update(count);
    endtask
    virtual task cycle(ref int actual);
      actual++;
    endtask
    task host_cycle();
      cycle(count);
    endtask
    virtual task mixed_cycle(ref int actual);
      actual++;
    endtask
    task host_mixed_cycle();
      mixed_cycle(count);
    endtask
    virtual task ordinary_cycle();
      mixed_cycle(count);
    endtask
    task host_ordinary_cycle();
      ordinary_cycle();
    endtask
    virtual task ordinary_context();
      count++;
    endtask
    task host_ordinary_context();
      ordinary_context();
    endtask
    virtual task ref_context(ref int actual);
      actual++;
    endtask
    task host_ref_context();
      int actual = 7;
      ref_context(actual);
      if (actual != 99) $fatal(1, "nested Ref context callback lost its actual");
    endtask
    virtual task nested(ref int actual);
      actual += 100;
    endtask
    task host_nested_cancelled();
      fork
        begin #5; unwanted_count++; end
      join_none
      cancelled(count);
      count = 2000;
    endtask
    virtual task nested_cancelled(ref int actual);
      actual += 100;
    endtask
    task host_outer_cancelled();
      nested_cancelled(count);
      count = 3000;
    endtask
    virtual task detached(ref int count);
      #2;
      count += 100;
    endtask
    virtual task cancelled(ref int count);
      #10;
      count += 100;
    endtask
    task host_cancelled();
      fork
        begin #5; unwanted_count++; end
      join_none
      cancelled(count);
      count = 1000;
    endtask
    task host_survivor();
      #3;
      normal_count++;
    endtask
    task launch_background();
      fork
        begin #1; normal_count += 10; end
      join_none
    endtask
  endclass
endpackage
