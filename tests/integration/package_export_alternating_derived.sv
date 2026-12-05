// SPDX-License-Identifier: Apache-2.0
package export_chain_derived_pkg;
  typedef enum bit {LOW, HIGH} Late;
  typedef struct packed {Late state; logic [2:0] flags;} LateSample;
  function automatic LateSample echo_late(input LateSample value);
    return value;
  endfunction
  class RemoteLeaf extends export_chain_pkg::CLeaf;
    Late late_state;
    LateSample late_sample;
    function LateSample put_late(input LateSample value);
      late_sample = value;
      late_state = value.state;
      return late_sample;
    endfunction
    virtual function export_chain_pkg::Mode mark(input export_chain_pkg::Mode next_mode);
      return super.mark(next_mode);
    endfunction
  endclass
endpackage
