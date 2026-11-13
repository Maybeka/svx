package ref_nonintegral_pkg;
  class Driver;
    string words[$];
    real samples[];
    shortreal fixeds[2];
    bit ready;

    virtual task work(ref string words[$], ref real samples[], ref shortreal fixeds[2]);
    endtask
  endclass
endpackage
