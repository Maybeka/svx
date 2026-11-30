package native_integer_containers_pkg;
  typedef byte Byte;
  class Probe;
    byte s8_queue[$];
    byte unsigned u8_queue[$];
    shortint s16_queue[$];
    shortint unsigned u16_queue[$];
    int s32_queue[$];
    int unsigned u32_queue[$];
    longint s64_queue[$];
    longint unsigned u64_queue[$];
    integer four_state_queue[$];
    time time_queue[$];
    byte fixed_values[2];
    byte dynamic_values[];
    byte indexed_values[string];
    Byte aliased_values[$];
    function int signed_total();
      return s8_queue.sum() + fixed_values.sum() + dynamic_values.sum() +
             indexed_values.sum() + aliased_values.sum();
    endfunction
  endclass
endpackage
