// Typed temporary actuals for Python-origin Ref calls. Values remain SV lvalues.
virtual class _svx__ref_slot;
  pure virtual function chandle operate(svx_field_operation operation, output bit ok, output string error);
endclass

class _svx__typed_ref_slot #(type T = int) extends _svx__ref_slot;
  T value;
  virtual function chandle operate(svx_field_operation operation, output bit ok, output string error);
    ok = 0;
    error = "typed Ref slot has no generated accessor";
    return null;
  endfunction
endclass

virtual class _svx__ref_slot_factory;
  pure virtual function _svx__ref_slot create(chandle payload, output bit ok, output string error);
endclass

class _svx__typed_ref_factory #(type S = _svx__typed_ref_slot) extends _svx__ref_slot_factory;
  virtual function _svx__ref_slot create(chandle payload, output bit ok, output string error);
    S slot_object;
    _svx__ref_slot result;
    svx_field_operation operation;
    chandle ignored;
    slot_object = new();
    result = slot_object;
    operation = new();
    operation.code = 1;
    operation.has_payload = 1;
    svx_payload_to_byte_queue(payload, operation.payload);
    ignored = result.operate(operation, ok, error);
    if (ignored != null) svx_payload_destroy(ignored);
    return ok ? result : null;
  endfunction
endclass

class _svx__ref_slot_store;
  static _svx__ref_slot_factory factories[string];
  static _svx__ref_slot slots[longint unsigned];
  static longint unsigned next_id = 1;

  static function chandle decode_request(chandle request, output longint identities[$], output bit ok, output string error);
    byte unsigned bytes[$], values[$];
    int offset = 0;
    svx_payload_to_byte_queue(request, bytes);
    // Ref identity framing uses the same SvTypes queue codec as ordinary data.
    svtypes_pkg::queue_packer#(longint, svtypes_pkg::longint_packer)::unpack(identities, bytes, offset);
    ok = offset <= bytes.size();
    error = ok ? "" : "truncated Ref identity request";
    if (!ok) return null;
    for (int i = offset; i < bytes.size(); i++) values.push_back(bytes[i]);
    return svx_payload_from_byte_queue(values, "svx-inheritance", "", "");
  endfunction
endclass

// Single-Ref bindings reuse the method's state and direct native operation.
// Only real SV variables (a retained formal, slot or placeholder) are passed on.
class _svx__ref_single_slots #(type Native = int);
  static function bit prepare(input _svx__ref_native_call invocation, input bit compatible,
      input string argument_name, inout _svx__typed_ref_slot#(Native) slot);
    if (invocation._svx__has_roots()) begin
      invocation.ok = 0; invocation.error = {invocation.method_id, ": original Ref roots require their owning callback holder"}; return 0;
    end
    if (!compatible || invocation.ref_ids.size() != 1) begin
      invocation.ok = 0; invocation.error = {invocation.method_id, ": incompatible receiver or captured Ref argument count"}; return 0;
    end
    if (invocation.ref_ids[0] > 0 && (!_svx__ref_slot_store::slots.exists(invocation.ref_ids[0]) ||
        !$cast(slot, _svx__ref_slot_store::slots[invocation.ref_ids[0]]))) begin
      invocation.ok = 0; invocation.error = {invocation.method_id, ".", argument_name, ": incompatible or retired native Ref slot"}; return 0;
    end
    return 1;
  endfunction
endclass

virtual class _svx__ref_single_function #(type B, type T = int)
    extends B implements _svx__ref_value_call#(T);
  _svx__typed_ref_slot#(T) _svx__slot_0;
  T _svx__placeholder_0;
  virtual task _svx__start();
    T value;
    if (!_svx__without_held_actual()) return;
    _svx__run(value);
  endtask
  virtual function void _svx__start_function();
    T value;
    if (!_svx__without_held_actual() || !_svx__ref_single_slots#(T)::prepare(this, receiver != null, B::_svx__argument_name, _svx__slot_0)) return;
    _svx__bind(value);
  endfunction
  virtual task _svx__run(ref T value);
    if (!_svx__ref_single_slots#(T)::prepare(this, receiver != null, B::_svx__argument_name, _svx__slot_0)) return;
    _svx__bind(value);
  endtask
  function void _svx__bind(ref T value);
    if (ref_ids[0] < 0) _svx__invoke(_svx__placeholder_0);
    else if (ref_ids[0] == 0) _svx__invoke(value);
    else _svx__invoke(_svx__slot_0.value);
  endfunction
endclass

virtual class _svx__ref_single_task #(type B, type T = int)
    extends B implements _svx__ref_value_call#(T);
  _svx__typed_ref_slot#(T) _svx__slot_0;
  T _svx__placeholder_0;
  virtual task _svx__start();
    T value;
    if (!_svx__without_held_actual()) return;
    _svx__run(value);
  endtask
  virtual task _svx__run(ref T value);
    if (!_svx__ref_single_slots#(T)::prepare(this, receiver != null, B::_svx__argument_name, _svx__slot_0)) return;
    _svx__bind(value);
  endtask
  task _svx__bind(ref T value);
    if (ref_ids[0] < 0) _svx__invoke(_svx__placeholder_0);
    else if (ref_ids[0] == 0) _svx__invoke(value);
    else _svx__invoke(_svx__slot_0.value);
  endtask
endclass

virtual class _svx__const_ref_single_function #(type B, type T = int)
    extends B implements _svx__const_ref_value_call#(T);
  _svx__typed_ref_slot#(T) _svx__slot_0;
  T _svx__placeholder_0;
  virtual task _svx__start();
    T value;
    if (!_svx__without_held_actual()) return;
    _svx__run_const(value);
  endtask
  virtual function void _svx__start_function();
    T value;
    if (!_svx__without_held_actual() || !_svx__ref_single_slots#(T)::prepare(this, receiver != null, B::_svx__argument_name, _svx__slot_0)) return;
    _svx__bind(value);
  endfunction
  virtual task _svx__run_const(const ref T value);
    if (!_svx__ref_single_slots#(T)::prepare(this, receiver != null, B::_svx__argument_name, _svx__slot_0)) return;
    _svx__bind(value);
  endtask
  function void _svx__bind(const ref T value);
    if (ref_ids[0] < 0) _svx__invoke(_svx__placeholder_0);
    else if (ref_ids[0] == 0) _svx__invoke(value);
    else _svx__invoke(_svx__slot_0.value);
  endfunction
endclass

virtual class _svx__const_ref_single_task #(type B, type T = int)
    extends B implements _svx__const_ref_value_call#(T);
  _svx__typed_ref_slot#(T) _svx__slot_0;
  T _svx__placeholder_0;
  virtual task _svx__start();
    T value;
    if (!_svx__without_held_actual()) return;
    _svx__run_const(value);
  endtask
  virtual task _svx__run_const(const ref T value);
    if (!_svx__ref_single_slots#(T)::prepare(this, receiver != null, B::_svx__argument_name, _svx__slot_0)) return;
    _svx__bind(value);
  endtask
  task _svx__bind(const ref T value);
    if (ref_ids[0] < 0) _svx__invoke(_svx__placeholder_0);
    else if (ref_ids[0] == 0) _svx__invoke(value);
    else _svx__invoke(_svx__slot_0.value);
  endtask
endclass

class _svx__ref_single_factory #(type Call, int RefCount = 1) extends _svx__ref_native_factory;
  virtual function _svx__ref_native_call create(svx_dispatchable receiver, int held_index);
    Call invocation;
    bit compatible;
    if (RefCount == 1 ? held_index != 0 : held_index < 0 || held_index >= RefCount) return null;
    invocation = new();
    invocation.method_id = Call::_svx__native_method_id;
    invocation.target = receiver;
    compatible = $cast(invocation.receiver, receiver);
    return invocation;
  endfunction
endclass

class _svx__ref_slot_service implements svx_static_dispatchable, svx_static_function_dispatchable, svx_session_resource;
  static _svx__ref_slot_service singleton;

  static function void initialize();
    if (singleton == null) singleton = new();
    svx_inheritance_registry::register_static("svx://ref-slots", singleton);
    svx_external_handle_registry::register_resource(singleton);
  endfunction

  virtual function void clear_session();
    _svx__ref_slot_store::slots.delete();
    _svx__ref_slot_store::factories.delete();
  endfunction

  virtual function void _svx__sv_invoke_static_function(string method_id, input chandle request,
      output bit ok, output chandle response, output string error);
    byte unsigned bytes[$], remaining[$], result_bytes[$];
    longint identity;
    int offset = 0;
    string type_id;
    _svx__ref_slot slot_object;
    svx_field_operation operation;
    _svx__ref_native_call invocation;
    response = null;
    ok = 0;
    error = "";
    if (method_id == "invoke_fields" || (method_id.len() > 14 && method_id.substr(0, 13) == "invoke_fields:")) begin
      operation = new(); operation.code = 9; operation.has_payload = 1;
      svx_payload_to_byte_queue(request, operation.payload);
      _svx__ref_decode_call(operation, invocation, ok, error);
      if (!ok) return;
      invocation._svx__start_function();
      ok = invocation.ok; response = invocation.response; error = invocation.error;
      return;
    end
    if (method_id.len() > 9 && method_id.substr(0, 8) == "allocate:") begin
      type_id = method_id.substr(9, method_id.len()-1);
      if (!_svx__ref_slot_store::factories.exists(type_id)) begin
        error = {"unknown Ref slot type: ", type_id};
        return;
      end
      slot_object = _svx__ref_slot_store::factories[type_id].create(request, ok, error);
      if (!ok) return;
      identity = _svx__ref_slot_store::next_id++;
      if (identity <= 0) begin ok = 0; error = "Ref slot identities exhausted"; return; end
      _svx__ref_slot_store::slots[identity] = slot_object;
      svtypes_pkg::longint_packer::pack(identity, result_bytes);
      response = svx_payload_from_byte_queue(result_bytes, "", "", "");
      return;
    end
    svx_payload_to_byte_queue(request, bytes);
    if (bytes.size() < 8) begin error = "truncated Ref slot identity"; return; end
    svtypes_pkg::longint_packer::unpack(identity, bytes, offset);
    if (identity <= 0 || !_svx__ref_slot_store::slots.exists(identity)) begin
      error = "unknown or retired Ref slot";
      return;
    end
    if (method_id == "release") begin
      if (offset != bytes.size()) begin error = "trailing Ref release bytes"; return; end
      _svx__ref_slot_store::slots.delete(identity);
      ok = 1;
      response = svx_payload_from_byte_queue(result_bytes, "", "", "");
    end else if (method_id == "operate") begin
      for (int i = offset; i < bytes.size(); i++) remaining.push_back(bytes[i]);
      if (!svx_field_operation_unpack(remaining, operation, error)) return;
      response = _svx__ref_slot_store::slots[identity].operate(operation, ok, error);
    end else error = {"unsupported Ref slot operation: ", method_id};
  endfunction

  virtual task _svx__sv_invoke_static(string method_id, input chandle request,
      output bit ok, output chandle response, output string error);
    if (method_id == "invoke_fields" || (method_id.len() > 14 && method_id.substr(0, 13) == "invoke_fields:")) begin
      svx_field_operation operation = new();
      _svx__ref_native_call invocation;
      operation.code = 9; operation.has_payload = 1;
      svx_payload_to_byte_queue(request, operation.payload);
      response = null;
      _svx__ref_decode_call(operation, invocation, ok, error);
      if (!ok) return;
      invocation._svx__start();
      ok = invocation.ok; response = invocation.response; error = invocation.error;
      return;
    end
    _svx__sv_invoke_static_function(method_id, request, ok, response, error);
  endtask
endclass
