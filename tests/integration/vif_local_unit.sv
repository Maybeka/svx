// SPDX-License-Identifier: Apache-2.0
interface scoped_local_leaf;
  int count = 56;
`ifdef SCOPED_VIF_CYCLE
  typedef virtual scoped_local_bus.access Peer;
  typedef enum bit {DROP, PASS} CycleMode;
  function automatic Peer bounce(input CycleMode mode, input Peer value);
    return mode == PASS ? value : null;
  endfunction
  modport view(input count, import bounce);
`else
  modport view(input count);
`endif
endinterface

interface scoped_local_bus;
  typedef enum bit [7:0] {IDLE = 3, ACTIVE = 90} Mode;
  Mode state = IDLE;
  int hidden;
  virtual scoped_local_leaf.view leaf;
  function automatic Mode update(input Mode value);
    state = value;
    return state;
  endfunction
  function automatic virtual scoped_local_leaf.view get_leaf(input Mode value);
    if (value == ACTIVE) return leaf;
    return null;
  endfunction
  typedef virtual scoped_local_leaf.view Leaf;
  typedef Leaf Leaves[$];
  function automatic void get_leaves(input Mode value, output Leaves leaves);
    if (value == ACTIVE) begin
      leaves.push_back(leaf);
      leaves.push_back(null);
      leaves.push_back(leaf);
    end
  endfunction
`ifdef SCOPED_VIF_CYCLE
  typedef virtual scoped_local_bus.access Self;
  function automatic Self reflect(input Mode mode, input Self value);
    return mode == ACTIVE ? value : null;
  endfunction
  modport access(input state, import update, get_leaf, get_leaves, reflect);
`else
  modport access(input state, import update, get_leaf, get_leaves);
`endif
endinterface

package scoped_local_api;
  virtual scoped_local_bus.access package_view;
  function automatic virtual scoped_local_bus.access get_bus();
    return package_view;
  endfunction
endpackage

class ScopedOwner;
  local static virtual scoped_local_bus.access bus;
  static function void set_bus(virtual scoped_local_bus.access value);
    bus = value;
  endfunction
  static function virtual scoped_local_bus.access get_bus();
    return bus;
  endfunction
endclass

module vif_local_unit_tb;
  import svx_pkg::*;
  scoped_local_bus bus();
  scoped_local_leaf leaf();
  svx_exports exports();
  class ModuleOwner;
    local static virtual scoped_local_bus.access view;
    static function void set_bus(virtual scoped_local_bus.access value);
      view = value;
    endfunction
    static function virtual scoped_local_bus.access get_bus();
      return view;
    endfunction
  endclass
  initial begin
    ScopedOwner::set_bus(bus);
    bus.leaf = leaf;
    ModuleOwner::set_bus(bus);
    scoped_local_api::package_view = bus;
    svx_init();
    exports.initialize();
    svx_load("tests.integration.vif_local_unit_entry");
    svx_start("vif_local_unit.run");
    if (bus.state != 8'd90) $fatal(1, "unit consumer did not update native enum");
    svx_shutdown();
    $display("VIF_LOCAL_UNIT_SV_PASS");
    $finish;
  end
endmodule
