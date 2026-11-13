package ref_root_lease_pkg;
  typedef int Words[$];
  typedef struct { int samples[3]; } packet_t;
  virtual class Driver;
    Words stored;
    virtual task work(ref Words words, ref int count, ref packet_t packet, ref string note,
                      ref int count_alias); endtask
    virtual task read_work(const ref Words words, ref int count); endtask
    virtual task field_work(ref Words words, ref int count); endtask
    pure virtual task rebuild_work(ref Words words);
    virtual task self_work(ref int count, ref packet_t packet, ref string note, ref int count_alias); endtask
    virtual task owner_work(ref int count, ref packet_t packet, ref string note, ref int count_alias); endtask
  endclass
  class Owner;
    Words words;
    int count;
    string note;
  endclass
  class Sink;
    int phase, tails;
    function int observe(const ref int held, ref int count);
      count += held;
      return held;
    endfunction
    function void rebuild(ref Words words, ref int held);
      words.push_front(99); held += 2;
      if (words[2] != 22) $fatal(1, "whole-root container lost its held element");
      words.delete(2); words.push_back(55); held += 7;
    endfunction
    task mix(ref int held, ref int count, ref int sample, const ref int alias_count,
             ref string note, ref int scratch);
      held += count; count += 2;
      if (count != alias_count) $fatal(1, "original-root aliases split");
      sample += count; scratch += sample; note = {note, "-begin"}; phase = 1;
      #1ns;
      held += sample; count += scratch; scratch += count;
      note = {note, "-end"}; tails++;
    endtask
  endclass
endpackage
