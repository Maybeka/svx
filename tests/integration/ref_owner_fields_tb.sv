module ref_owner_fields_tb;
  timeunit 1ns;
  timeprecision 1ps;
  ref_owner_bus bus_a();
  ref_owner_bus bus_b();
  import svx_pkg::*;
  ref_owner_fields_pkg::Owner first, second;
  _svx__ref_field_owner first_capture, second_capture;
  _svx__ref_service_leases leases;
  _svx__ref_service_endpoint first_slot, second_slot;
  longint unsigned first_id;

  class Legacy implements svx_dispatchable;
    virtual task _svx__sv_invoke(string method_id, input chandle request,
        output bit ok, output chandle response, output string error);
      ok = 0; response = null; error = "legacy test";
    endtask
  endclass

  task automatic exchange(input _svx__ref_service_endpoint endpoint, input bit write,
                          input int value, output int observed);
    svx_field_operation operation = new();
    bit ok;
    string error;
    chandle payload;
    byte unsigned bytes[$];
    int offset = 0;
    operation.code = write ? 1 : 0;
    if (write) begin
      operation.has_payload = 1;
      svtypes_pkg::int_packer::pack(value, bytes);
      operation.payload = bytes;
    end
    endpoint._svx__call(operation, ok, payload, error);
    if (!ok) $fatal(1, "native field slot access failed: %s", error);
    if (!write) begin
      svx_payload_to_byte_queue(payload, bytes);
      svtypes_pkg::int_packer::unpack(observed, bytes, offset);
      if (offset != bytes.size()) $fatal(1, "invalid native field slot value");
    end
    if (payload != null) svx_payload_destroy(payload);
  endtask

  task automatic capture_second();
    svx_field_operation selection = new();
    _svx__ref_service_context continuation = new();
    selection.path_kind.push_back(2);
    selection.path_index.push_back(1);
    second_slot = new();
    fork
      begin
        bit ok;
        string error;
        int observed;
        longint unsigned second_id;
        continuation._svx__enter();
        second_slot._svx__wait_active(ok, error);
        if (!ok) $fatal(1, "second capture failed: %s", error);
        second_id = leases._svx__register(second_slot);
        exchange(first_slot, 0, 0, observed);
        if (observed != 20) $fatal(1, "first owner selection changed");
        exchange(second_slot, 0, 0, observed);
        if (observed != 200) $fatal(1, "second owner selection changed");
        first.values.push_front(88);
        first.values.delete(2);
        second.values.push_front(99);
        second.values.delete(2);
        #1ns;
        exchange(first_slot, 1, 21, observed);
        exchange(first_slot, 0, 0, observed);
        if (observed != 21) $fatal(1, "first detached field slot lost identity");
        leases._svx__release(first_id, ok, error);
        if (!ok) $fatal(1, "early field release failed: %s", error);
        #1ns;
        exchange(second_slot, 1, 202, observed);
        exchange(second_slot, 0, 0, observed);
        if (observed != 202) $fatal(1, "second detached field slot lost identity");
        leases._svx__release(second_id, ok, error);
        if (!ok) $fatal(1, "second field release failed: %s", error);
        continuation._svx__leave();
      end
    join_none
    second_capture._svx__capture_field("sv://ref_owner_fields_pkg/Owner.values", selection, second_slot, leases);
    wait fork;
  endtask

  task automatic capture_first();
    svx_field_operation selection = new();
    _svx__ref_service_context continuation = new();
    selection.path_kind.push_back(2);
    selection.path_index.push_back(1);
    first_slot = new();
    fork
      begin
        bit ok;
        string error;
        continuation._svx__enter();
        first_slot._svx__wait_active(ok, error);
        if (!ok) $fatal(1, "first capture failed: %s", error);
        first_id = leases._svx__register(first_slot);
        capture_second();
        continuation._svx__leave();
      end
    join_none
    first_capture._svx__capture_field("sv://ref_owner_fields_pkg/Owner.values", selection, first_slot, leases);
    wait fork;
  endtask

  task automatic protected_capture();
    svx_field_operation selection = new();
    _svx__ref_service_endpoint endpoint = new();
    _svx__ref_service_context continuation = new();
    selection.path_kind.push_back(2);
    selection.path_index.push_back(1);
    first.setup_history();
    fork
      begin
        bit ok;
        string error;
        int observed;
        continuation._svx__enter();
        endpoint._svx__wait_active(ok, error);
        if (!ok) $fatal(1, "protected capture failed: %s", error);
        exchange(endpoint, 1, 81, observed);
        endpoint._svx__close(ok, error);
        if (!ok) $fatal(1, "protected capture close failed: %s", error);
        continuation._svx__leave();
      end
    join_none
    first_capture._svx__capture_field("sv://ref_owner_fields_pkg/Base.history", selection, endpoint, leases);
    wait fork;
    if (first.history_at(1) != 81) $fatal(1, "protected declaring owner was not preserved");
  endtask

  task automatic reject_capture(input string field_id, input string expected);
    svx_field_operation selection = new();
    _svx__ref_service_endpoint endpoint = new();
    bit ok;
    string error;
    selection.path_kind.push_back(2);
    selection.path_index.push_back(999);
    first_capture._svx__capture_field(field_id, selection, endpoint, leases);
    endpoint._svx__wait_active(ok, error);
    if (ok || error != expected) $fatal(1, "field capture rejection lost context: %s", error);
  endtask

  task automatic cancelled_capture();
    _svx__ref_service_endpoint endpoint;
    process owner;
    first.values = '{1, 2};
    fork
      begin
        svx_field_operation selection = new();
        owner = process::self();
        endpoint = new();
        selection.path_kind.push_back(2);
        selection.path_index.push_back(1);
        first_capture._svx__capture_field("sv://ref_owner_fields_pkg/Owner.values", selection, endpoint, leases);
      end
      begin
        bit ok;
        string error;
        longint unsigned identity;
        chandle payload;
        svx_field_operation read = new();
        wait (endpoint != null);
        endpoint._svx__wait_active(ok, error);
        if (!ok) $fatal(1, "cancel capture failed: %s", error);
        identity = leases._svx__register(endpoint);
        #1ns;
        owner.kill();
        _svx__ref_service_endpoint::_svx__cancel_scope(owner);
        _svx__ref_service_context::_svx__cancel_scope(owner);
        leases._svx__drain(ok, error);
        if (!ok || leases._svx__size() != 0) $fatal(1, "cancelled field lease did not drain: %s", error);
        endpoint._svx__call(read, ok, payload, error);
        if (ok || payload != null || error != "SVX Ref service has closed")
          $fatal(1, "cancelled field endpoint still allowed access");
      end
    join
    if (first.values[1] != 2) $fatal(1, "cancel changed an unmodified field");
  endtask

  task automatic nested_owner_capture();
    svx_field_operation selection = new();
    _svx__ref_service_endpoint endpoint = new();
    _svx__ref_service_context continuation = new();
    first.values = '{10, 20, 30};
    fork
      begin
        bit ok;
        string error;
        int observed;
        chandle payload;
        byte unsigned bytes[$];
        longint unsigned parent_id, child_id, resolved;
        _svx__ref_service_endpoint child;
        svx_field_operation borrow_child = new();
        continuation._svx__enter();
        endpoint._svx__wait_active(ok, error);
        if (!ok) $fatal(1, "whole-field capture failed: %s", error);
        parent_id = leases._svx__register(endpoint);
        borrow_child.code = 7;
        borrow_child.path_kind.push_back(2);
        borrow_child.path_index.push_back(1);
        endpoint._svx__call(borrow_child, ok, payload, error);
        if (!ok) $fatal(1, "relative field child failed: %s", error);
        svx_payload_to_byte_queue(payload, bytes);
        svx_payload_destroy(payload);
        if (bytes.size() != 8) $fatal(1, "relative field child returned an invalid token");
        child_id = 0;
        foreach (bytes[i]) child_id |= (longint'(bytes[i]) & 8'hff) << (8*i);
        if (!leases._svx__resolve($sformatf("_svx__lease:%0d", child_id), resolved, child, error))
          $fatal(1, "relative field child token was not registered: %s", error);
        leases._svx__release(parent_id, ok, error);
        if (!ok || endpoint._svx__is_open()) $fatal(1, "whole-field lease did not close first");
        first.values.push_front(77);
        first.values.delete(2);
        exchange(child, 0, 0, observed);
        if (observed != 20) $fatal(1, "relative field child moved after parent release");
        exchange(child, 1, 22, observed);
        exchange(child, 0, 0, observed);
        if (observed != 22 || first.values[1] != 10)
          $fatal(1, "relative field child wrote a replacement slot");
        leases._svx__release(child_id, ok, error);
        if (!ok) $fatal(1, "relative field child release failed: %s", error);
        continuation._svx__leave();
      end
    join_none
    first_capture._svx__capture_field("sv://ref_owner_fields_pkg/Owner.values", selection, endpoint, leases);
    wait fork;
  endtask

  task automatic python_field_capture();
    ref_owner_fields_pkg::Owner target;
    first.peer = second;
    for (int mode = 0; mode < 2; mode++) begin
      target = mode == 0 ? first : second;
      target.values = mode == 0 ? '{10, 20, 30} : '{100, 200, 300};
      target.ready = 0;
      fork
        first.work(mode);
        begin
          wait (target.ready);
          target.values.push_front(55);
          target.values.delete(2);
        end
      join
      if (target.values.size() != 3 || target.values[0] != 55 ||
          target.values[1] != (mode == 0 ? 10 : 100) ||
          target.values[2] != (mode == 0 ? 30 : 300))
        $fatal(1, "Python field borrow changed replacement slots, mode=%0d", mode);
    end
  endtask

  task automatic python_cancel_and_reentry();
    first.values = '{10, 20, 30};
    first.ready = 0;
    svx_start("owner-fields.cancel");
    first.work(0);
    if (first.values[0] != 10 || first.values[1] != 21 || first.values[2] != 30)
      $fatal(1, "field owner was not usable after cancelled callback");
  endtask

  task automatic retained_concurrent_slot(ref int selected);
    first.values.push_front(66);
    first.values.delete(2);
    #4ns;
    if (selected != 22) $fatal(1, "concurrent field frames lost their shared original slot");
  endtask

  task automatic python_concurrent_fields();
    first.values = '{10, 20, 30};
    first.bound_count = 0;
    fork
      first.work(4);
      first.work(5);
      begin
        wait (first.bound_count == 2);
        retained_concurrent_slot(first.values[1]);
      end
    join
    if (first.values.size() != 3 || first.values[0] != 66 ||
        first.values[1] != 10 || first.values[2] != 30)
      $fatal(1, "concurrent field frames modified replacement slots");
  endtask

  task automatic retain_nested_field(ref int selected);
    fork
      first.work(6);
      begin
        wait (first.ready);
        first.packets.delete(0);
        #1ns;
        selected = 81;
        #2ns;
        if (selected != 82) $fatal(1, "nested field Ref lost its detached scalar");
      end
    join
  endtask

  task automatic retain_item_field(ref ref_owner_fields_pkg::Item selected);
    fork
      first.work(7);
      begin
        wait (first.ready);
        first.items.delete(0);
        #2ns;
        if (selected != null) $fatal(1, "class handle field Ref did not clear original slot");
      end
    join
  endtask

  task automatic retain_port_field(ref virtual ref_owner_bus selected);
    fork
      first.work(8);
      begin
        wait (first.ready);
        first.ports.delete(0);
        #2ns;
        if (selected != null) $fatal(1, "VIF field Ref did not clear original slot");
      end
    join
  endtask

  task automatic python_typed_fields();
    ref_owner_fields_pkg::Packet packet;
    ref_owner_fields_pkg::Item item_a = new(), item_b = new();
    packet.state = ref_owner_fields_pkg::ACTIVE;
    packet.rows = '{70, 80};
    first.packets = '{packet, packet};
    first.ready = 0;
    retain_nested_field(first.packets[0].rows[1]);
    if (first.packets.size() != 1 || first.packets[0].rows[1] != 80)
      $fatal(1, "nested field Ref changed replacement struct");
    first.items = '{item_a, item_b};
    first.ready = 0;
    retain_item_field(first.items[0]);
    if (first.items.size() != 1 || first.items[0] != item_b)
      $fatal(1, "class handle field Ref changed replacement slot");
    first.ports = '{bus_a, bus_b};
    first.ready = 0;
    retain_port_field(first.ports[0]);
    if (first.ports.size() != 1 || first.ports[0] != bus_b)
      $fatal(1, "VIF field Ref changed replacement slot");
  endtask

  task automatic python_start_fields();
    first.values = '{10, 20, 30};
    first.ready = 0;
    fork
      svx_start("owner-fields.work");
      begin
        wait (first.ready);
        first.values.push_front(99);
        first.values.delete(2);
      end
    join
    if (first.values.size() != 3 || first.values[0] != 99 ||
        first.values[1] != 10 || first.values[2] != 30)
      $fatal(1, "direct svx_start Ref changed replacement slots");
  endtask

  initial begin
    svx_dispatchable object;
    Legacy legacy = new();
    _svx__ref_field_owner unsupported;
    int expected_first[$] = '{88, 10, 30};
    int expected_second[$] = '{99, 100, 300};
    if ($cast(unsupported, legacy)) $fatal(1, "legacy dispatchables unexpectedly require field capture");
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_owner_fields_entry");
    svx_start("owner-fields.prepare");
    svx_require_published_object("owner-fields-first", object);
    if (!$cast(first, object) || !$cast(first_capture, object)) $fatal(1, "first owner has no capture provider");
    svx_require_published_object("owner-fields-second", object);
    if (!$cast(second, object) || !$cast(second_capture, object)) $fatal(1, "second owner has no capture provider");
    first.values = '{10, 20, 30};
    second.values = '{100, 200, 300};
    leases = new();
    capture_first();
    if (first.values != expected_first || second.values != expected_second)
      $fatal(1, "detached field writes changed replacement container elements");
    protected_capture();
    reject_capture("sv://ref_owner_fields_pkg/Owner.values",
                   "sv://ref_owner_fields_pkg/Owner.values: invalid Ref element index");
    reject_capture("sv://ref_owner_fields_pkg/Owner.missing",
                   "sv://ref_owner_fields_pkg/Owner.missing: native field borrowing is not generated");
    nested_owner_capture();
    cancelled_capture();
    python_field_capture();
    python_cancel_and_reentry();
    python_concurrent_fields();
    python_typed_fields();
    python_start_fields();
    svx_start("owner-fields.check");
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "native field capture services survived completion");
    svx_shutdown();
    $display("REF_OWNER_CAPTURE_PASS");
    $finish;
  end
endmodule
