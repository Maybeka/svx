module ref_multi_binding_tb;
  import svx_pkg::*;
  typedef svx_mirror_sv_ref_multi_binding_pkg_Driver::Driver::_svx__core_Driver_touch_lease_call_0 Call;
  typedef svx_mirror_sv_ref_multi_binding_pkg_Driver::Driver::_svx__core_Driver_touch_other_lease_call_0 OtherCall;
  typedef svx_mirror_sv_ref_multi_binding_pkg_Driver::Driver::_svx__core_Driver_touch_lease_factory CallFactory;
  typedef svx_mirror_sv_ref_multi_binding_pkg_Driver::Driver::_svx__core_Driver_touch_other_lease_factory OtherFactory;
  class Probe extends _svx__ref_native_call;
    localparam string _svx__native_method_id = "sv://multi/Probe#work";
    static int allocations;
    svx_dispatchable receiver;
    function new(); allocations++; endfunction
  endclass
  class Receiver implements svx_dispatchable,
      svx_call_records_pkg::_svx__ref_touch_0#(int, int),
      svx_call_records_pkg::_svx__ref_touch_other_1#(int, int);
    virtual task _svx__sv_invoke(string method_id, input chandle request,
        output bit ok, output chandle response, output string error);
      ok = 0; response = null; error = "unused";
    endtask
    virtual function void _svx__ref_call_touch_0(ref byte unsigned request[$],
        inout bit ok, output chandle response, inout string error,
        ref int _svx__argument_0, const ref int _svx__argument_1);
      _svx__argument_0++;
      if (_svx__argument_1 != _svx__argument_0) $fatal(1, "touch lost live alias");
      ok = 1; response = null;
    endfunction
    virtual function void _svx__ref_call_touch_other_1(ref byte unsigned request[$],
        inout bit ok, output chandle response, inout string error,
        ref int _svx__argument_0, const ref int _svx__argument_1);
      _svx__argument_0 += 10;
      if (_svx__argument_1 != _svx__argument_0) $fatal(1, "other lost live alias");
      ok = 1; response = null;
    endfunction
  endclass
  initial begin
    Probe selected;
    Receiver receiver = new();
    _svx__ref_single_factory#(Probe, 3) factory = new();
    _svx__ref_single_factory#(Probe) single_factory = new();
    _svx__ref_native_call created;
    Call invocation;
    OtherCall other;
    CallFactory call_factory = new();
    OtherFactory other_factory = new();
    _svx__typed_ref_slot#(int) slot = new();
    _svx__typed_ref_slot#(string) wrong = new();
    int allocations;
    int value;
    allocations = Probe::allocations;
    if (factory.create(receiver, -1) != null || factory.create(receiver, 3) != null ||
        single_factory.create(receiver, 1) != null || Probe::allocations != allocations)
      $fatal(1, "invalid factory index allocated an invocation");
    for (int i = 0; i < 3; i++) begin
      created = factory.create(receiver, i);
      if (!$cast(selected, created) || selected.receiver != receiver || selected.target != receiver ||
          selected.method_id != Probe::_svx__native_method_id)
        $fatal(1, "multi-Ref factory binding mismatch");
    end
    if (Probe::allocations != allocations + 3) $fatal(1, "factory added invocation objects");
    selected.ref_ids = '{0, 99, -1, -2, -1};
    if (selected._svx__next_field(0) != 2 || selected._svx__next_field(2) != 4 ||
        selected._svx__next_field(4) != 5 || selected.ref_ids.size() != 5 || selected.ref_ids[3] != -2)
      $fatal(1, "field scan changed selectors or lost terminal position");
    created = call_factory.create(receiver, 0);
    if (!$cast(invocation, created)) $fatal(1, "wrong first factory type");
    created = other_factory.create(receiver, 1);
    if (!$cast(other, created) || other.method_id != "sv://ref_multi_binding_pkg/Driver#touch_other")
      $fatal(1, "wrong second factory type/identity");
    invocation.ref_ids = '{0, 0}; other.ref_ids = '{0, 0};
    invocation._svx__run(value); other._svx__run(value);
    if (value != 11 || !invocation.ok || !other.ok) $fatal(1, "shared entry used wrong method");
    invocation.ref_ids = '{-2};
    invocation._svx__run(value);
    if (invocation.ok || invocation.error != {invocation.method_id, ": original Ref roots require their owning callback holder"})
      $fatal(1, "root error precedence changed");
    invocation.ref_ids.delete(); invocation._svx__run(value);
    if (invocation.ok || invocation.error != {invocation.method_id, ": incompatible receiver or captured Ref argument count"})
      $fatal(1, "count error changed");
    invocation.ref_ids = '{0, 4711}; other.ref_ids = '{0, 4711};
    invocation._svx__run_const(value);
    if (invocation.ok || invocation.error != {invocation.method_id, ".value: captured Ref type or const permission does not match"})
      $fatal(1, "const error context changed");
    invocation._svx__run(value); other._svx__run(value);
    if (invocation.ok || invocation.error != {invocation.method_id, ".alias_value: incompatible or retired native Ref slot"} ||
        other.ok || other.error != {other.method_id, ".alias_other: incompatible or retired native Ref slot"})
      $fatal(1, "shared error context used wrong argument");
    _svx__ref_slot_store::slots[4711] = wrong;
    invocation._svx__run(value);
    if (invocation.ok) $fatal(1, "wrong native slot accepted");
    _svx__ref_slot_store::slots[4711] = slot;
    invocation.ref_ids = '{4711, 4711}; slot.value = 5;
    invocation._svx__run(value);
    if (!invocation.ok || slot.value != 6 || value != 11) $fatal(1, "local slot lost identity/alias");
    _svx__ref_slot_store::slots.delete(4711);
    invocation._svx__run(value);
    if (invocation.ok) $fatal(1, "retired slot reused cached binding");
    $display("REF_MULTI_BINDING_PASS");
    $finish;
  end
endmodule
