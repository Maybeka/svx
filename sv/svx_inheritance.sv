`ifndef SVX_INHERITANCE__SV
`define SVX_INHERITANCE__SV

interface class svx_dispatchable;
  pure virtual task _svx__sv_invoke(
    string method_id,
    input chandle request,
    output bit ok,
    output chandle response,
    output string error
  );
endclass

// Simulator processes can interleave on one host thread while DPI tasks wait.
// Cycle detection must identify the SV process, not the host thread.
class svx_callback_contexts;
  static process procs[longint unsigned];
  static longint unsigned next_id = 1;
  static longint unsigned inherited[process];
  static int process_indices[process];
  static bit ref_cancel_ready[process];
  static process ref_cancel_owner[process];
  static event ref_cancel_changed;

  static function longint unsigned current();
    process caller = process::self();
    if (inherited.exists(caller)) return inherited[caller];
    foreach (procs[index]) begin
      if (procs[index] == caller) return index;
    end
    foreach (procs[index]) begin
      if (procs[index].status() inside {process::FINISHED, process::KILLED})
        procs.delete(index);
    end
    procs[next_id] = caller;
    return next_id++;
  endfunction
endclass

function automatic longint unsigned svx_inheritance_context_id(output int process_index);
  process caller = process::self();
  process_index = -1;
  if (svx_callback_contexts::process_indices.exists(caller)) begin
    process_index = svx_callback_contexts::process_indices[caller];
    return svx_callback_contexts::current();
  end
  foreach (svx_proc_man::procs[index]) begin
    if (svx_proc_man::procs[index] == caller) begin
      process_index = index;
      break;
    end
  end
  return svx_callback_contexts::current();
endfunction
export "DPI-C" function svx_inheritance_context_id;

function automatic void _svx__execution_enter(longint unsigned context_id, int index);
  process worker = process::self();
  svx_callback_contexts::inherited[worker] = context_id;
  svx_callback_contexts::process_indices[worker] = index;
endfunction

function automatic void _svx__execution_leave();
  process worker = process::self();
  svx_callback_contexts::inherited.delete(worker);
  svx_callback_contexts::process_indices.delete(worker);
endfunction

interface class svx_function_dispatchable;
  pure virtual function void _svx__sv_invoke_function(
    string method_id, input chandle request, output bit ok,
    output chandle response, output string error
  );
endclass

interface class svx_static_function_dispatchable;
  pure virtual function void _svx__sv_invoke_static_function(
    string method_id, input chandle request, output bit ok,
    output chandle response, output string error
  );
endclass

class svx_object_id_allocator;
  static longint unsigned next_object_id = 1;

  static function longint unsigned allocate();
    longint unsigned object_id = next_object_id;
    next_object_id++;
    if (object_id == 0) begin
      object_id = next_object_id;
      next_object_id++;
    end
    return object_id;
  endfunction
endclass

// A foreign handle is retained only through one generated, statically typed
// wrapper. The generic registry never sees the underlying class or virtual
// interface type, so it cannot accidentally cast a handle to an unrelated
// SV type.
interface class svx_external_handle;
  pure virtual function string _svx__external_target_type();
endclass

interface class svx_session_resource;
  pure virtual function void clear_session();
endclass

class svx_external_handle_registry;
  static svx_external_handle objects[longint unsigned];
  static svx_session_resource resources[$];

  static function void register_resource(svx_session_resource resource);
    foreach (resources[index]) begin
      if (resources[index] == resource) return;
    end
    resources.push_back(resource);
  endfunction

  static function longint unsigned allocate_object_id();
    return svx_object_id_allocator::allocate();
  endfunction

  static function void register_object(
    longint unsigned object_id,
    svx_external_handle object
  );
    if (object_id == 0) begin
      $fatal(2, "SVX external handle object id 0 is reserved");
    end
    if (object == null) begin
      $fatal(2, "SVX cannot register a null external handle endpoint");
    end
    if (objects.exists(object_id)) begin
      $fatal(2, "SVX external handle object id %0d is already bound", object_id);
    end
    objects[object_id] = object;
  endfunction

  static function bit resolve(
    longint unsigned object_id,
    string target_type_name,
    output svx_external_handle object,
    output string error
  );
    object = null;
    error = "";
    if (object_id == 0) return 1;
    if (!objects.exists(object_id)) begin
      error = $sformatf("unknown external handle id %0d", object_id);
      return 0;
    end
    object = objects[object_id];
    if (object._svx__external_target_type() != target_type_name) begin
      error = $sformatf("external handle %0d has target %s, expected %s",
                        object_id, object._svx__external_target_type(), target_type_name);
      object = null;
      return 0;
    end
    return 1;
  endfunction

  static function void clear();
    foreach (resources[index]) resources[index].clear_session();
    resources.delete();
    objects.delete();
  endfunction
endclass

interface class svx_factory;
  pure virtual function void _svx__create(
    longint unsigned object_id,
    input chandle request,
    output bit ok,
    output string error
  );
endclass

class svx_construction_frame;
  longint unsigned object_id;
  svx_dispatchable receiver;
  function new(longint unsigned id, svx_dispatchable value);
    object_id = id;
    receiver = value;
  endfunction
endclass

class svx_constructor_ids;
  typedef longint unsigned id_queue_t[$];
  static id_queue_t pending[string];
  static function void prepare(string class_id, longint unsigned object_id);
    pending[class_id].push_back(object_id);
  endfunction
  static function longint unsigned take(string class_id);
    longint unsigned object_id;
    if (!pending.exists(class_id) || pending[class_id].size() == 0) return 0;
    object_id = pending[class_id].pop_back();
    if (pending[class_id].size() == 0) pending.delete(class_id);
    return object_id;
  endfunction
endclass

class svx_construction_context;
  static svx_construction_frame frames[$];

  static function bit enter(longint unsigned object_id, svx_dispatchable receiver);
    svx_construction_frame frame;
    if (receiver == null) $fatal(2, "SVX construction receiver is null");
    if (frames.size() != 0 && frames[$].receiver == receiver) begin
      if (object_id != 0 && frames[$].object_id != object_id)
        $fatal(2, "SVX inherited constructor changed the paired object ID");
      return 0;
    end
    frame = new(object_id, receiver);
    frames.push_back(frame);
    return 1;
  endfunction

  static function longint unsigned current_id(svx_dispatchable receiver);
    if (frames.size() == 0 || frames[$].receiver != receiver)
      $fatal(2, "SVX construction receiver is outside its context");
    return frames[$].object_id;
  endfunction

  static function void bind_id(svx_dispatchable receiver, longint unsigned object_id);
    if (frames.size() == 0 || frames[$].receiver != receiver || object_id == 0)
      $fatal(2, "SVX early construction receiver is outside its context");
    if (frames[$].object_id != 0 && frames[$].object_id != object_id)
      $fatal(2, "SVX early construction changed the paired object ID");
    frames[$].object_id = object_id;
  endfunction

  static function void leave(svx_dispatchable receiver, bit owned);
    svx_construction_frame frame;
    if (!owned) return;
    if (frames.size() == 0 || frames[$].receiver != receiver)
      $fatal(2, "SVX construction contexts returned out of order");
    frame = frames.pop_back();
  endfunction

  static function void retire_id(longint unsigned object_id);
    for (int index = frames.size() - 1; index >= 0; index--)
      if (frames[index].object_id == object_id) frames.delete(index);
  endfunction

  static function void clear();
    frames.delete();
  endfunction
endclass

virtual class svx_constructor_cache;
  pure virtual function void retire_receiver(longint unsigned receiver_id);
endclass

class svx_constructor_cache_registry;
  static svx_constructor_cache caches[$];

  static function void register_cache(svx_constructor_cache cache);
    foreach (caches[index]) if (caches[index] == cache) return;
    caches.push_back(cache);
  endfunction

  static function void retire_id(longint unsigned receiver_id);
    foreach (caches[index]) caches[index].retire_receiver(receiver_id);
  endfunction
endclass

interface class svx_owner_initializer;
  pure virtual function void _svx__initialize_owner();
endclass

interface class svx_static_dispatchable;
  pure virtual task _svx__sv_invoke_static(
    string method_id,
    input chandle request,
    output bit ok,
    output chandle response,
    output string error
  );
endclass

// Internal framing for SVX's generated projected-field endpoints. The path
// and operation originate in SvTypes' public ExternalFieldStorage protocol;
// this class only carries them across the existing byte dispatcher.
class svx_field_operation;
  byte unsigned code;
  byte unsigned path_kind[$];
  string path_member[$];
  longint unsigned path_index[$];
  byte unsigned path_key[$][$];
  bit has_payload;
  byte unsigned payload[$];
endclass

function automatic bit svx_field_take_u32(
  ref byte unsigned bytes[$], ref int offset, output int unsigned value, input string what,
  output string error
);
  value = 0;
  if (offset < 0 || offset + 4 > bytes.size()) begin
    error = {"truncated ", what};
    return 0;
  end
  for (int i = 0; i < 4; i++) begin
    value |= int'(bytes[offset + i]) << (8 * i);
  end
  offset += 4;
  return 1;
endfunction

function automatic bit svx_field_take_bytes(
  ref byte unsigned bytes[$], ref int offset, input int unsigned count,
  ref byte unsigned value[$], input string what, output string error
);
  value.delete();
  if (count > bytes.size() || offset < 0 || offset + count > bytes.size()) begin
    error = {"truncated ", what};
    return 0;
  end
  for (int unsigned i = 0; i < count; i++) begin
    value.push_back(bytes[offset + i]);
  end
  offset += count;
  return 1;
endfunction

function automatic bit svx_field_operation_unpack(
  ref byte unsigned bytes[$], output svx_field_operation operation, output string error
);
  int offset;
  int unsigned path_count;
  int unsigned count;
  byte unsigned item[$];
  operation = new();
  error = "";
  offset = 0;
  if (bytes.size() < 10 || bytes[0] != "S" || bytes[1] != "V" ||
      bytes[2] != "X" || bytes[3] != "F" || bytes[4] != 1) begin
    error = "invalid SVX projected-field operation envelope";
    return 0;
  end
  operation.code = bytes[5];
  offset = 6;
  if (!svx_field_take_u32(bytes, offset, path_count, "field path length", error)) return 0;
  for (int unsigned segment = 0; segment < path_count; segment++) begin
    if (offset >= bytes.size()) begin
      error = "truncated field path segment kind";
      return 0;
    end
    operation.path_kind.push_back(bytes[offset]);
    offset++;
    if (!svx_field_take_u32(bytes, offset, count, "field path segment", error)) return 0;
    if (!svx_field_take_bytes(bytes, offset, count, item, "field path segment", error)) return 0;
    case (operation.path_kind[segment])
      1: begin
        string member;
        member = "";
        foreach (item[i]) member = {member, item[i]};
        operation.path_member.push_back(member);
        operation.path_index.push_back(0);
        operation.path_key.push_back({});
      end
      2: begin
        longint unsigned index;
        if (item.size() != 8) begin
          error = "field index segment must have eight bytes";
          return 0;
        end
        index = 0;
        foreach (item[i]) index |= longint'(item[i]) << (8 * i);
        operation.path_member.push_back("");
        operation.path_index.push_back(index);
        operation.path_key.push_back({});
      end
      3: begin
        operation.path_member.push_back("");
        operation.path_index.push_back(0);
        operation.path_key.push_back(item);
      end
      default: begin
        error = "unknown SVX projected-field path segment kind";
        return 0;
      end
    endcase
  end
  if (offset >= bytes.size()) begin
    error = "truncated field payload marker";
    return 0;
  end
  operation.has_payload = bytes[offset] != 0;
  offset++;
  if (operation.has_payload) begin
    if (!svx_field_take_u32(bytes, offset, count, "field payload length", error)) return 0;
    if (!svx_field_take_bytes(bytes, offset, count, operation.payload, "field payload", error)) return 0;
  end
  if (offset != bytes.size()) begin
    error = "trailing bytes in SVX projected-field operation envelope";
    return 0;
  end
  return 1;
endfunction

`include "sv/svx_ref_service.sv"

class svx_inheritance_registry;
  static svx_dispatchable objects[longint unsigned];
  static svx_static_dispatchable static_objects[string];
  static svx_factory factories[string];
  static longint unsigned published_object_ids[string];
  static svx_owner_initializer owner_initializers[string];
  static event owner_initializers_changed;

  static function void register_owner_initializer(string key, svx_owner_initializer initializer);
    if (key == "" || initializer == null) $fatal(2, "SVX invalid native owner initializer");
    if (owner_initializers.exists(key) && owner_initializers[key] != initializer)
      $fatal(2, "SVX duplicate native owner initializer: %s", key);
    owner_initializers[key] = initializer;
    ->owner_initializers_changed;
  endfunction

  static function void initialize_owner(string key);
    if (!owner_initializers.exists(key)) $fatal(2, "SVX native owner is not ready: %s", key);
    owner_initializers[key]._svx__initialize_owner();
  endfunction

  static task wait_initialize_owner(string key);
    while (!owner_initializers.exists(key)) @(owner_initializers_changed);
    initialize_owner(key);
  endtask

  static function longint unsigned allocate_object_id();
    return svx_object_id_allocator::allocate();
  endfunction

  static function void register_object(longint unsigned object_id, svx_dispatchable object);
    if (object_id == 0) begin
      $fatal(2, "SVX inheritance object id 0 is reserved");
    end
    if (object == null) begin
      $fatal(2, "SVX inheritance cannot bind a null dispatchable object");
    end
    if (objects.exists(object_id)) begin
      $fatal(2, "SVX inheritance object id %0d is already bound", object_id);
    end
    objects[object_id] = object;
  endfunction

  static function void unbind(longint unsigned object_id);
    objects.delete(object_id);
    foreach (published_object_ids[name]) begin
      if (published_object_ids[name] == object_id) published_object_ids.delete(name);
    end
  endfunction

  static function void publish_object(string name, longint unsigned object_id);
    if (name.len() == 0) begin
      $fatal(2, "SVX published object name cannot be empty");
    end
    if (!objects.exists(object_id)) begin
      $fatal(2, "SVX cannot publish unknown inheritance object id %0d", object_id);
    end
    published_object_ids[name] = object_id;
  endfunction

  static function void require_published_object(
    string name,
    output svx_dispatchable object
  );
    longint unsigned object_id;
    object = null;
    if (!published_object_ids.exists(name)) begin
      $fatal(2, "SVX published object %s does not exist", name);
    end
    object_id = published_object_ids[name];
    if (!objects.exists(object_id)) begin
      published_object_ids.delete(name);
      $fatal(2, "SVX published object %s is no longer live", name);
    end
    object = objects[object_id];
  endfunction

  static function void clear();
    objects.delete();
    static_objects.delete();
    factories.delete();
    published_object_ids.delete();
    owner_initializers.delete();
    svx_construction_context::clear();
    svx_constructor_ids::pending.delete();
  endfunction

  static function void register_factory(string class_id, svx_factory factory);
    if (factory == null) begin
      $fatal(2, "SVX cannot register a null factory for %s", class_id);
    end
    factories[class_id] = factory;
  endfunction

  static function void register_static(string class_id, svx_static_dispatchable object);
    if (object == null) begin
      $fatal(2, "SVX cannot register a null static dispatcher for %s", class_id);
    end
    static_objects[class_id] = object;
  endfunction
endclass

task automatic svx_publish_object(string name, longint unsigned object_id);
  svx_inheritance_registry::publish_object(name, object_id);
endtask

task automatic svx_require_published_object(
  string name,
  output svx_dispatchable object
);
  svx_inheritance_registry::require_published_object(name, object);
endtask

task automatic svx_create_object(
  string class_id,
  input chandle request,
  output bit ok,
  output longint unsigned object_id,
  output string error
);
  object_id = 0;
  if (!svx_inheritance_registry::factories.exists(class_id)) begin
    ok = 0;
    error = {"no SVX factory registered for ", class_id};
    return;
  end
  object_id = svx_inheritance_registry::allocate_object_id();
  svx_inheritance_registry::factories[class_id]._svx__create(object_id, request, ok, error);
  if (!ok) begin
    svx_inheritance_registry::unbind(object_id);
    object_id = 0;
  end
endtask

import "DPI-C" context function int unsigned _svx__python_callback_depth(longint unsigned context_id);

class _svx__invocation;
  svx_dispatchable receiver;
  svx_static_dispatchable static_receiver;
  string method_id;
  chandle request;
  bit ok;
  chandle response;
  string error;

  virtual task execute();
    if (receiver != null)
      receiver._svx__sv_invoke(method_id, request, ok, response, error);
    else
      static_receiver._svx__sv_invoke_static(method_id, request, ok, response, error);
  endtask

  task run();
    process worker, monitor, cancellation;
    bit finished, cancelled;
    int index;
    int unsigned callback_depth;
    longint unsigned context_id;
    _svx__process_chain ancestry;
    ancestry = _svx__execution_ownership::capture();
    context_id = svx_inheritance_context_id(index);
    callback_depth = _svx__python_callback_depth(context_id);
    // Only the internal SV execution is supervised. The calling Python stack
    // remains outside this fork and receives an ordinary cancellation result.
    fork
      begin
        fork
          begin
            worker = process::self();
            _svx__execution_ownership::parents[worker] = ancestry;
            svx_callback_contexts::inherited[worker] = context_id;
            svx_callback_contexts::process_indices[worker] = index;
            execute();
            finished = 1;
          end
          begin
            monitor = process::self();
            wait (worker != null);
            worker.await();
            if (!finished) cancelled = 1;
          end
          begin
            cancellation = process::self();
            wait (worker != null);
            if (index >= 0) svx_proc_man::wait_for_cancel(index);
            else wait (0);
            cancelled = 1;
            // Independent Ref evaluators can unwind before their native SV
            // activation is killed. Legacy DPI Python stacks still wait below.
            _svx__ref_service_context::_svx__close_frames(worker);
            // Only an inner Python callback needs time to unwind its evaluator.
            // A pure SV wait has no Python stack inside the supervised worker.
            while (_svx__python_callback_depth(context_id) > callback_depth &&
                   !svx_callback_contexts::ref_cancel_ready.exists(worker))
              @(svx_callback_contexts::ref_cancel_changed);
          end
        join_any
        if (cancelled) disable fork;
        else begin
          if (monitor != null) monitor.kill();
          if (cancellation != null) cancellation.kill();
        end
      end
    join
    if (cancelled) begin
      _svx__ref_service_endpoint::_svx__cancel_scope(worker);
      _svx__ref_service_context::_svx__cancel_scope(worker);
    end
    svx_callback_contexts::inherited.delete(worker);
    _svx__execution_ownership::parents.delete(worker);
    svx_callback_contexts::process_indices.delete(worker);
    svx_callback_contexts::ref_cancel_ready.delete(worker);
    if (cancelled) begin
      if (response != null) svx_payload_destroy(response);
      response = null;
      ok = 0;
      error = "SVX1|cancelled|0||SV execution cancelled";
    end
  endtask
endclass

task automatic svx_invoke_object(
  longint unsigned object_id,
  string method_id,
  input chandle request,
  output bit ok,
  output chandle response,
  output string error
);
  _svx__invocation call_scope;
  response = null;
  if (!svx_inheritance_registry::objects.exists(object_id)) begin
    ok = 0;
    error = $sformatf("SVX1|unknown_object|%0d|%s|unknown SVX inheritance object id %0d",
                      object_id, method_id, object_id);
    return;
  end
  call_scope = new();
  call_scope.receiver = svx_inheritance_registry::objects[object_id];
  call_scope.method_id = method_id;
  call_scope.request = request;
  call_scope.run();
  ok = call_scope.ok; response = call_scope.response; error = call_scope.error;
  if (!ok && error.substr(0, 4) != "SVX1|") begin
    error = $sformatf("SVX1|dispatch_failed|%0d|%s|%s",
                      object_id, method_id, error);
  end
endtask

function automatic longint unsigned svx_create_object_function(
  string class_id, input chandle request, output bit ok, output string error
);
  longint unsigned object_id;
  ok = 0;
  if (!svx_inheritance_registry::factories.exists(class_id)) begin
    error = {"no SVX factory registered for ", class_id};
    return 0;
  end
  object_id = svx_inheritance_registry::allocate_object_id();
  svx_inheritance_registry::factories[class_id]._svx__create(object_id, request, ok, error);
  if (!ok) begin
    svx_inheritance_registry::unbind(object_id);
    return 0;
  end
  return object_id;
endfunction

export "DPI-C" function svx_create_object_function;

task automatic svx_invoke_static(
  string class_id,
  string method_id,
  input chandle request,
  output bit ok,
  output chandle response,
  output string error
);
  _svx__invocation call_scope;
  response = null;
  if (!svx_inheritance_registry::static_objects.exists(class_id)) begin
    ok = 0;
    error = {"SVX1|unknown_static_class|0|", method_id,
             "|no SVX static dispatcher registered for ", class_id};
    return;
  end
  call_scope = new();
  call_scope.static_receiver = svx_inheritance_registry::static_objects[class_id];
  call_scope.method_id = method_id;
  call_scope.request = request;
  call_scope.run();
  ok = call_scope.ok; response = call_scope.response; error = call_scope.error;
  if (!ok && error.substr(0, 4) != "SVX1|") begin
    error = $sformatf("SVX1|dispatch_failed|0|%s|%s", method_id, error);
  end
endtask

function automatic chandle svx_invoke_object_function(
  longint unsigned object_id, string method_id, input chandle request,
  output bit ok, output string error
);
  svx_function_dispatchable object;
  chandle response;
  ok = 0;
  response = null;
  if (!svx_inheritance_registry::objects.exists(object_id)) begin
    error = $sformatf("SVX1|unknown_object|%0d|%s|unknown SVX inheritance object", object_id, method_id);
    return null;
  end
  if (!$cast(object, svx_inheritance_registry::objects[object_id])) begin
    error = $sformatf("SVX1|function_unavailable|%0d|%s|object has no function dispatcher", object_id, method_id);
    return null;
  end
  object._svx__sv_invoke_function(method_id, request, ok, response, error);
  if (!ok && error.substr(0, 4) != "SVX1|")
    error = $sformatf("SVX1|dispatch_failed|%0d|%s|%s", object_id, method_id, error);
  return response;
endfunction

function automatic chandle svx_invoke_static_function(
  string class_id, string method_id, input chandle request,
  output bit ok, output string error
);
  svx_static_function_dispatchable object;
  chandle response;
  ok = 0;
  response = null;
  if (!svx_inheritance_registry::static_objects.exists(class_id)) begin
    error = {"SVX1|unknown_static_class|0|", method_id, "|unknown SVX static class"};
    return null;
  end
  if (!$cast(object, svx_inheritance_registry::static_objects[class_id])) begin
    error = {"SVX1|function_unavailable|0|", method_id, "|class has no function dispatcher"};
    return null;
  end
  object._svx__sv_invoke_static_function(method_id, request, ok, response, error);
  if (!ok && error.substr(0, 4) != "SVX1|")
    error = $sformatf("SVX1|dispatch_failed|0|%s|%s", method_id, error);
  return response;
endfunction

export "DPI-C" function svx_invoke_object_function;
export "DPI-C" function svx_invoke_static_function;

import "DPI-C" context task svx_inheritance_call_python(
  longint unsigned object_id,
  string method_id,
  input chandle request,
  output bit ok,
  output chandle response,
  output string error
);

import "DPI-C" context function chandle svx_inheritance_call_python_function(
  longint unsigned object_id,
  string method_id,
  input chandle request,
  output bit ok,
  output string error
);

import "DPI-C" context task svx_inheritance_shutdown();

import "DPI-C" context function longint unsigned svx_ref_begin(
  input longint unsigned object_id, input string method_id,
  input chandle request, input bit function_context,
  output bit ok, output string error
);


import "DPI-C" context function chandle svx_ref_step(
  input longint unsigned identity, input chandle reply,
  output bit done, output string slot, output bit ok, output string error
);

import "DPI-C" context function void svx_ref_close(
  input longint unsigned identity, output bit ok, output string error
);
import "DPI-C" context function void _svx__ref_retire(
  input longint unsigned identity, output bit ok, output string error
);

// Only control data lives here; actual refs stay in typed activations.
class _svx__ref_session #(type State = _svx__ref_function_state);
  static function void begin_call(ref State state, input longint unsigned object_id,
      input string callback_id, input string source_method, inout chandle request,
      input bit function_context);
    state.done = 0;
    state.slot = "";
    state.reply = null;
    state.response = null;
    state._svx__source_method = source_method;
    state.frame = svx_ref_begin(object_id, callback_id, request, function_context, state.ok, state.error);
    svx_payload_destroy(request);
    request = null;
    if (state.ok && !function_context) _svx__ref_service_context::_svx__watch_frame(state.frame);
  endfunction

  static function bit next_function(ref State state, output svx_field_operation operation);
    byte unsigned bytes[$];
    operation = null;
    if (!state.ok || state.done) return 0;
    state.response = svx_ref_step(state.frame, state.reply, state.done, state.slot, state.ok, state.error);
    state.reply = null;
    if (!state.ok || state.done) return 0;
    svx_payload_to_byte_queue(state.response, bytes);
    svx_payload_destroy(state.response);
    state.response = null;
    state.ok = svx_field_operation_unpack(bytes, operation, state.error);
    return state.ok;
  endfunction

  static function void finish_call(ref State state, input bit function_context);
    bit cleanup_ok;
    string cleanup_error;
    if (!state.ok) begin
      svx_ref_close(state.frame, cleanup_ok, cleanup_error);
      if (state.reply != null) svx_payload_destroy(state.reply);
      state.reply = null;
    end
    if (!function_context) _svx__ref_service_context::_svx__unwatch_frame(state.frame);
  endfunction
endclass

typedef _svx__ref_session#(_svx__ref_function_state) _svx__ref_function;
typedef _svx__ref_session#(_svx__ref_task_state) _svx__ref_lease;

// Stateless scalar operations: refs are borrowed only for this function call.
class _svx__ref_scalar #(type Native = int, type Wire = int,
                        type Packer = svtypes_pkg::int_packer);
  static function chandle read(const ref Native value, input svx_field_operation operation,
      output bit ok, output string error, input int depth = 0);
    byte unsigned bytes[$];
    ok = 0;
    error = "";
    if (operation.path_kind.size() != depth)
      error = "unsupported or out-of-range deep field path";
    else if (operation.code != 0)
      error = "unsupported deep field operation or missing payload";
    else begin
      Packer::pack(value, bytes);
      ok = 1;
      return svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");
    end
    return null;
  endfunction

  static function chandle operate(ref Native value, input svx_field_operation operation,
      output bit ok, output string error, input string source_context, input int depth = 0);
    byte unsigned bytes[$];
    Wire wire_value;
    int offset = 0;
    ok = 0;
    error = "";
    if (operation.path_kind.size() != depth)
      error = "unsupported or out-of-range deep field path";
    else if (operation.code == 0) begin
      Packer::pack(value, bytes);
      ok = 1;
    end else if (operation.code == 1 && operation.has_payload) begin
      Packer::unpack(wire_value, operation.payload, offset);
      svx_require_unpacked_all(source_context, "field write", "field leaf", offset, operation.payload.size());
      value = wire_value;
      ok = 1;
    end else error = "unsupported deep field operation or missing payload";
    if (!ok) return null;
    return svx_payload_from_byte_queue(bytes, "svx-inheritance", "", "application/x-svx-inheritance");
  endfunction

  static function void decode_into(ref Native value, ref byte unsigned payload[$], input string source_context,
      input string stage, input string item);
    Wire wire_value;
    int offset = 0;
    Packer::unpack(wire_value, payload, offset);
    svx_require_unpacked_all(source_context, stage, item, offset, payload.size());
    value = wire_value;
  endfunction
endclass

`include "sv/svx_ref_sequences.sv"

import "DPI-C" context svx_ref_step_task = task _svx__ref_step_native(
  input longint unsigned identity, input chandle reply,
  output bit done, output string slot, output bit ok, output chandle response,
  output string error
);

import "DPI-C" function void _svx__projected_target(input longint unsigned frame,
  output longint unsigned object_id, output string class_id, output string method_id);
import "DPI-C" function void _svx__delay_arguments(input longint unsigned frame,
  output real duration, output int unit_code);
import "DPI-C" function void _svx__task_failure(input longint unsigned frame, input string error);
import "DPI-C" function void _svx__mailbox_arguments(input longint unsigned frame,
  output string operation, output string name, output chandle message);
import "DPI-C" function void _svx__mailbox_commit(input longint unsigned frame, input chandle message);
import "DPI-C" function int _svx__group_arguments(input longint unsigned frame,
  output int indices[SVX_MAX_FORK_NUM], output bit any_child);

task automatic _svx__wait_members(input int indices[SVX_MAX_FORK_NUM], input int count, input bit any_child);
  bit first_done;
  if (!any_child) begin
    for (int i = 0; i < count; i++) svx_proc_man::await(indices[i]);
    return;
  end
  // Cancel the other waiters, never the children they observe.
  fork
    begin
      for (int i = 0; i < count; i++) begin
        automatic int index = indices[i];
        fork
          begin svx_proc_man::await(index); first_done = 1; end
        join_none
      end
      wait (first_done);
      disable fork;
    end
  join
endtask

task automatic _svx__mailbox_call(longint unsigned frame, string operation, string name, chandle message);
  svx_channel channel = svx_channel_registry::get(name);
  case (operation)
    "put": channel.put(name, message);
    "get": channel.get(message);
    "peek": channel.peek(message);
    default: $fatal(1, "SVX unknown mailbox operation: %s", operation);
  endcase
  _svx__mailbox_commit(frame, message);
endtask

task automatic svx_ref_step_task(
  input longint unsigned identity, input chandle reply,
  output bit done, output string slot, output bit ok, output chandle response,
  output string error
);
  _svx__execution_job request;
  forever begin
    if (_svx__ref_service_context::_svx__frame_is_closing(identity)) begin
      if (reply != null) svx_payload_destroy(reply);
      done = 0; slot = ""; ok = 0; response = null;
      error = "SVX_REF_CANCELLED";
      return;
    end
    _svx__ref_step_native(identity, reply, done, slot, ok, response, error);
    reply = null;
    if (ok && !done && slot == "_svx__projected_task") begin
      longint unsigned object_id;
      string class_id, method_id;
      // The frame owns the request even if this SV process is disabled. No
      // native/Python activation is left on the simulator's timed task stack.
      chandle task_request = response;
      response = null;
      _svx__projected_target(identity, object_id, class_id, method_id);
      if (class_id == "") svx_invoke_object(object_id, method_id, task_request, ok, reply, error);
      else svx_invoke_static(class_id, method_id, task_request, ok, reply, error);
      if (!ok) _svx__task_failure(identity, error);
      continue;
    end
    if (ok && !done && slot == "_svx__delay") begin
      real duration;
      int unit_code, index;
      bit cancelled;
      void'(svx_inheritance_context_id(index));
      _svx__delay_arguments(identity, duration, unit_code);
      delay_svx(duration, unit_code, index, cancelled);
      if (cancelled) _svx__task_failure(identity, "SVX1|cancelled|0|delay|SVX execution cancelled");
      continue;
    end
    if (ok && !done && slot == "_svx__group_wait") begin
      int indices[SVX_MAX_FORK_NUM];
      int count, caller;
      bit any_child, returned;
      count = _svx__group_arguments(identity, indices, any_child);
      void'(svx_inheritance_context_id(caller));
      if (count < 0) _svx__task_failure(identity, "SVX process group belongs to a stopped session");
      else if (caller < 0) _svx__wait_members(indices, count, any_child);
      else begin
        fork
          begin
            fork
              begin _svx__wait_members(indices, count, any_child); returned = 1; end
              svx_proc_man::wait_for_cancel(caller);
            join_any
            disable fork;
          end
        join
        if (!returned) _svx__task_failure(identity, "SVX1|cancelled|0|group_wait|SVX execution cancelled");
      end
      continue;
    end
    if (ok && !done && slot == "_svx__mailbox") begin
      string operation, name;
      chandle message;
      int index;
      bit committed;
      void'(svx_inheritance_context_id(index));
      _svx__mailbox_arguments(identity, operation, name, message);
      if (index < 0) _svx__mailbox_call(identity, operation, name, message);
      else begin
        fork
          begin
            fork
              begin _svx__mailbox_call(identity, operation, name, message); committed = 1; end
              svx_proc_man::wait_for_cancel(index);
            join_any
            disable fork;
          end
        join
        if (!committed) _svx__task_failure(identity, "SVX1|cancelled|0|mailbox|SVX execution cancelled");
      end
      continue;
    end
    if (!ok || done || slot != "_svx__native") return;
    if (response != null) svx_payload_destroy(response);
    response = null;
    request = new(null, identity);
    _svx__execution::submit(request);
    wait (request.done);
    if (!request.ok) begin
      ok = 0;
      error = request.error;
      return;
    end
  end
endtask

// Python has unwound. Park this internal SV invocation until its supervisor
// stops the scope; leave the calling Python stack outside that scope intact.
task automatic _svx__ref_cancel_call();
  process caller = process::self();
  process owner;
  if (!svx_callback_contexts::inherited.exists(caller))
    $fatal(2, "SVX Ref cancellation requires an active SV invocation scope");
  owner = svx_callback_contexts::ref_cancel_owner.exists(caller)
          ? svx_callback_contexts::ref_cancel_owner[caller] : caller;
  svx_callback_contexts::ref_cancel_ready[owner] = 1;
  -> svx_callback_contexts::ref_cancel_changed;
  wait (0);
endtask

// Ref-free continuation shared by ordinary synchronous task callbacks. Typed
// field providers retain each lvalue while a joined continuation services Python.
class _svx__ref_task_pump;
  static task run(input _svx__ref_task_state state);
    bit closed_ok;
    string closed_error;
    _svx__loop(state);
    state.leases._svx__drain(closed_ok, closed_error);
    if (!closed_ok && state.ok) begin
      state.ok = 0;
      state.error = closed_error;
    end
  endtask

  static function bit _svx__resolve_field(input string slot,
      output _svx__ref_field_owner provider, output string field_id, output string error);
    longint unsigned object_id;
    svx_dispatchable receiver;
    if ($sscanf(slot, "_svx__field:%d:%s", object_id, field_id) != 2 || object_id == 0 ||
        slot != $sformatf("_svx__field:%0d:%s", object_id, field_id)) begin
      error = {"invalid native field borrow identity: ", slot};
      return 0;
    end
    if (!svx_inheritance_registry::objects.exists(object_id)) begin
      error = $sformatf("SVX field %s on object %0d: object is not registered", field_id, object_id);
      return 0;
    end
    receiver = svx_inheritance_registry::objects[object_id];
    if (!$cast(provider, receiver)) begin
      error = $sformatf("SVX field %s on object %0d: native capture provider is unavailable; regenerate the bridge", field_id, object_id);
      return 0;
    end
    return 1;
  endfunction

  local static task _svx__capture_field(input _svx__ref_task_state state,
                                       input svx_field_operation operation);
    string field_id;
    _svx__ref_field_owner provider;
    _svx__ref_service_endpoint endpoint;
    _svx__ref_service_context continuation;
    state.ok = _svx__resolve_field(state.slot, provider, field_id, state.error);
    if (!state.ok) return;
    endpoint = new();
    continuation = new();
    fork
      begin
        longint unsigned identity;
        continuation._svx__enter();
        endpoint._svx__wait_active(state.ok, state.error);
        if (state.ok) begin
          identity = state.leases._svx__register(endpoint);
          state.reply = state.leases._svx__token_payload(identity);
          run(state);
        end else begin
          state.error = $sformatf("SVX field %s: %s", state.slot, state.error);
        end
        continuation._svx__leave();
      end
    join_none
    provider._svx__capture_field(field_id, operation, endpoint, state.leases);
    wait fork;
  endtask

  local static task _svx__loop(input _svx__ref_task_state state);
    svx_field_operation operation;
    bit handled;
    forever begin
      state._svx__next_task(operation);
      if (!state.ok || state.done) return;
      state._svx__service_lease(operation, handled);
      if (!handled) begin
        if (state.slot.len() >= 12 && state.slot.substr(0, 11) == "_svx__field:") begin
          if (operation.code != 7) begin
            state.ok = 0;
            state.error = "native field capture requires a borrow operation";
          end else begin
            _svx__capture_field(state, operation);
          end
          return;
        end else begin
          state.ok = 0;
          state.error = {"unknown or released Ref field/lease: ", state.slot};
        end
      end
      if (!state.ok) return;
    end
  endtask
endclass

// Reuse ordinary invocation supervision and the ref-free field pump for
// svx_start exports; the native runtime retains its readiness/error policy.
class _svx__export_invocation extends _svx__invocation;
  _svx__ref_task_state state = new();

  virtual task execute();
    state.frame = svx_ref_begin(0, {"_svx__export:", method_id}, null, 0,
                                state.ok, state.error);
    if (state.ok) begin
      _svx__ref_service_context::_svx__watch_frame(state.frame);
      _svx__ref_task_pump::run(state);
      _svx__ref_service_context::_svx__unwatch_frame(state.frame);
    end
    ok = state.ok;
    error = state.error;
  endtask
endclass

task automatic _svx__run_export(input string export_name, output bit ok,
                                output string error);
  _svx__export_invocation call_scope = new();
  bit cleanup_ok;
  string cleanup_error;
  _svx__execution::reap_orphans();
  call_scope.method_id = export_name;
  call_scope.run();
  ok = call_scope.ok;
  error = call_scope.error;
  // The supervisor may have stopped execute() before its normal return.
  // This outer scope still owns every frame and payload in that case.
  if (call_scope.state.frame != 0) begin
    svx_ref_close(call_scope.state.frame, cleanup_ok, cleanup_error);
    if (!cleanup_ok && ok) begin ok = 0; error = cleanup_error; end
  end
  call_scope.state.leases._svx__drain(cleanup_ok, cleanup_error);
  if (!cleanup_ok && ok) begin ok = 0; error = cleanup_error; end
  if (call_scope.state.reply != null) svx_payload_destroy(call_scope.state.reply);
  if (call_scope.state.response != null) svx_payload_destroy(call_scope.state.response);
endtask

import "DPI-C" context task svx_inheritance_release_python(
  longint unsigned object_id,
  output bit ok,
  output string error
);

import "DPI-C" context function bit svx_inheritance_release_python_function(
  longint unsigned object_id,
  output string error
);

import "DPI-C" context task svx_inheritance_create_python(
  string class_id,
  longint unsigned object_id,
  input chandle request,
  output bit ok,
  output string error
);

// Some SV-owned object models construct instances from a function context.
// The Python constructor bridge itself never advances simulation time, so a
// synchronous entry point is safe there.  The task entry above remains the
// general construction path for generated classes that are allowed to run in
// a task context.
import "DPI-C" context function bit svx_inheritance_create_python_function(
  string class_id,
  longint unsigned object_id,
  input chandle request,
  output string error
);

task automatic svx_release_object(longint unsigned object_id);
  bit ok;
  string error;
  // Retire Python-owned field bindings while the paired SV object is still
  // registered. A failed retirement must not leave stale field access alive.
  svx_inheritance_release_python(object_id, ok, error);
  if (!ok) begin
    $fatal(2, "SVX inheritance release %0d failed: %s", object_id, error);
  end
  svx_inheritance_registry::unbind(object_id);
endtask

function automatic void svx_release_object_function(longint unsigned object_id);
  bit ok;
  string error;
  ok = svx_inheritance_release_python_function(object_id, error);
  // Retire the SV registry even if a user cleanup hook failed.
  svx_inheritance_registry::unbind(object_id);
  svx_constructor_cache_registry::retire_id(object_id);
  svx_construction_context::retire_id(object_id);
  if (!ok) $fatal(2, "SVX inheritance release %0d failed: %s", object_id, error);
endfunction

task automatic svx_shutdown();
  svx_proc_man::shutdown();
  _svx__execution::shutdown();
  svx_inheritance_registry::clear();
  svx_external_handle_registry::clear();
  svx_callback_contexts::procs.delete();
  svx_inheritance_shutdown();
  svx_channel_registry::clear();
  svx_runtime_shutdown();
endtask

interface class _svx__handle_codec #(type T=int, type W=svtypes_pkg::remote_ref);
  pure virtual function W _svx__encode(input T value);
  pure virtual function bit _svx__decode(input W reference, output T value, output string error);
endclass

class _svx__handle_codec_adapter #(type T=int, type Adapter=int, type W=svtypes_pkg::remote_ref)
    implements _svx__handle_codec#(T, W);
  static _svx__handle_codec_adapter#(T, Adapter, W) _svx__instance = new();
  virtual function W _svx__encode(input T value);
    return Adapter::encode(value);
  endfunction
  virtual function bit _svx__decode(input W reference, output T value, output string error);
    return Adapter::decode(reference, value, error);
  endfunction
endclass

class svx_class_reference_endpoint #(type T=svx_external_handle, parameter string TARGET="")
    implements svx_external_handle;
  T value;
  longint unsigned object_id;
  function new(T value); this.value=value; endfunction
  virtual function string _svx__external_target_type(); return TARGET; endfunction
endclass

class svx_class_reference #(type T=svx_external_handle, parameter string TARGET="")
    implements svx_session_resource;
  typedef svx_class_reference_endpoint#(T, TARGET) endpoint_type;
  static endpoint_type endpoints[$];
  static svx_class_reference#(T, TARGET) session_resource=new();
  virtual function void clear_session(); endpoints.delete(); endfunction

  static function svtypes_pkg::remote_ref encode(T value);
    endpoint_type endpoint;
    svx_dispatchable paired;
    svtypes_pkg::remote_ref reference;
    longint unsigned object_id;
    svx_external_handle_registry::register_resource(session_resource);
    if (value == null) begin reference=new(TARGET, 0); return reference; end
    if ($cast(paired, value)) begin
      foreach (svx_inheritance_registry::objects[id]) begin
        if (svx_inheritance_registry::objects[id] == paired) begin
          reference=new(TARGET, id);
          return reference;
        end
      end
    end
    foreach (endpoints[index]) begin
      if (endpoints[index].value == value) begin
        reference=new(TARGET, endpoints[index].object_id);
        return reference;
      end
    end
    endpoint=new(value);
    object_id=svx_external_handle_registry::allocate_object_id();
    endpoint.object_id=object_id;
    endpoints.push_back(endpoint);
    svx_external_handle_registry::register_object(object_id, endpoint);
    reference=new(TARGET, object_id);
    return reference;
  endfunction

  static function bit decode(svtypes_pkg::remote_ref reference, output T value, output string error);
    svx_external_handle raw;
    endpoint_type endpoint;
    value=null;
    error="";
    if (reference != null && reference.target_type_name != "" && reference.target_type_name != TARGET) begin
      error="external handle target mismatch";
      return 0;
    end
    if (reference == null || reference.object_number == 0) return 1;
    if (svx_inheritance_registry::objects.exists(reference.object_number)) begin
      if ($cast(value, svx_inheritance_registry::objects[reference.object_number])) return 1;
      error="inheritance handle has an incompatible SV class type";
      return 0;
    end
    if (!svx_external_handle_registry::resolve(reference.object_number, TARGET, raw, error)) return 0;
    if (!$cast(endpoint, raw)) begin
      error="external handle registry returned an incompatible typed endpoint";
      return 0;
    end
    value=endpoint.value;
    return 1;
  endfunction
endclass

export "DPI-C" task svx_invoke_object;
export "DPI-C" task svx_invoke_static;
export "DPI-C" task svx_release_object;
export "DPI-C" function svx_release_object_function;
export "DPI-C" task svx_create_object;
export "DPI-C" task svx_publish_object;

function automatic svx_dispatchable _svx__ref_lookup_receiver(
  input string method_id, input bit [63:0] receiver_id, output string error
);
  svx_dispatchable target;
  string owner_id;
  int delimiter = -1;
  error = "";
  if (receiver_id != 0) begin
    if (!svx_inheritance_registry::objects.exists(receiver_id)) begin
      error = $sformatf("%s: unknown native Ref receiver %0d", method_id, receiver_id); return null;
    end
    return svx_inheritance_registry::objects[receiver_id];
  end
  for (int i = method_id.len() - 1; i >= 0; i--) if (method_id.getc(i) == 8'h23) begin
    delimiter = i; break;
  end
  if (delimiter < 1) begin
    error = {method_id, ": static Ref method has no owner separator"}; return null;
  end
  owner_id = method_id.substr(0, delimiter - 1);
  if (!svx_inheritance_registry::static_objects.exists(owner_id)) begin
    error = {method_id, ": no registered static Ref dispatcher for ", owner_id}; return null;
  end
  if (!$cast(target, svx_inheritance_registry::static_objects[owner_id])) begin
    error = {method_id, ": static dispatcher has no native Ref entry"}; return null;
  end
  return target;
endfunction

function automatic void _svx__ref_decode_call(
  input svx_field_operation operation, output _svx__ref_native_call invocation,
  output bit ok, output string error
);
  string method_id;
  bit [63:0] receiver_id;
  int offset = 0;
  int held_index = -1;
  longint ref_ids[$];
  bit has_fields;
  bit has_roots;
  bit [63:0] field_owners[$];
  string field_ids[$];
  _svx__ref_path_bytes field_path_bytes[$];
  svx_dispatchable target;
  ok = 0; invocation = null; error = "native Ref invocation requires a payload";
  if (!operation.has_payload) return;
  svtypes_pkg::string_packer::unpack(method_id, operation.payload, offset);
  svtypes_pkg::bit_packer#(bit [63:0])::unpack(receiver_id, operation.payload, offset);
  if (offset > operation.payload.size()) begin
    error = {method_id, ": truncated native Ref lease request"}; return;
  end
  if (!_svx__ref_native_calls::factories.exists(method_id)) begin
    error = {method_id, ": no generated captured-slot Ref entry"}; return;
  end
  target = _svx__ref_lookup_receiver(method_id, receiver_id, error);
  if (target == null) return;
  svtypes_pkg::queue_packer#(longint, svtypes_pkg::longint_packer)::unpack(ref_ids, operation.payload, offset);
  if (offset > operation.payload.size()) begin
    error = {method_id, ": truncated captured/local Ref selectors"}; return;
  end
  foreach (ref_ids[i]) begin
    if (ref_ids[i] == -1) has_fields = 1;
    else if (ref_ids[i] < -1) has_roots = 1;
  end
  if (has_fields || has_roots) begin
    svtypes_pkg::queue_packer#(bit [63:0], svtypes_pkg::bit_packer#(bit [63:0]))::unpack(field_owners, operation.payload, offset);
    svtypes_pkg::queue_packer#(string, svtypes_pkg::string_packer)::unpack(field_ids, operation.payload, offset);
    svtypes_pkg::queue_packer#(_svx__ref_path_bytes, svtypes_pkg::queue_packer#(bit [7:0], svtypes_pkg::bit_packer#(bit [7:0])))::unpack(field_path_bytes, operation.payload, offset);
    if (offset > operation.payload.size() || field_owners.size() != ref_ids.size() || field_ids.size() != ref_ids.size() || field_path_bytes.size() != ref_ids.size()) begin
      error = {method_id, ": invalid native field Ref selectors"}; return;
    end
  end
  foreach (ref_ids[i]) if (ref_ids[i] == 0) begin held_index = i; break; end
  if (held_index < 0) held_index = 0;
  invocation = _svx__ref_native_calls::factories[method_id].create(target, held_index);
  if (invocation == null) begin
    error = {method_id, ": invalid captured Ref argument position"}; return;
  end
  invocation.ref_ids = ref_ids;
  invocation.has_fields = has_fields;
  invocation.field_owners = field_owners;
  invocation.field_ids = field_ids;
  if (has_fields || has_roots) foreach (ref_ids[i]) begin
    svx_field_operation path;
    byte unsigned bytes[$];
    if (ref_ids[i] < 0) begin
      for (int j = 0; j < field_path_bytes[i].size(); j++) bytes.push_back(field_path_bytes[i][j]);
      if (!svx_field_operation_unpack(bytes, path, error)) begin
        error = {method_id, ": invalid native field Ref path: ", error}; return;
      end
      if (path.code != 0 || path.has_payload) begin
        error = {method_id, ": native field Ref path must not contain a value operation"}; return;
      end
    end else path = new();
    invocation.field_paths.push_back(path);
  end
  for (int i = offset; i < operation.payload.size(); i++) invocation.request.push_back(operation.payload[i]);
  ok = 1; error = "";
endfunction

`include "sv/svx_ref_slots.sv"

task automatic _svx__ref_invoke_lease(
  input _svx__ref_service_endpoint endpoint, input svx_field_operation operation,
  output bit ok, output chandle response, output string error
);
  _svx__ref_native_call invocation;
  response = null;
  _svx__ref_decode_call(operation, invocation, ok, error);
  if (!ok) return;
  endpoint._svx__call(operation, ok, response, error, invocation);
endtask

task _svx__ref_task_state::_svx__next_task(output svx_field_operation operation);
  byte unsigned bytes[$];
  chandle outgoing = reply;
  // The activation takes ownership before it can suspend or be disabled.
  reply = null;
  svx_ref_step_task(frame, outgoing, done, slot, ok, response, error);
  if (!ok && error == "SVX_REF_CANCELLED" && park_cancelled_invocation) _svx__ref_cancel_call();
  if (!ok || done) return;
  svx_payload_to_byte_queue(response, bytes);
  svx_payload_destroy(response);
  response = null;
  if (!svx_field_operation_unpack(bytes, operation, error)) ok = 0;
endtask

task _svx__ref_task_state::_svx__service_lease(
    input svx_field_operation operation, output bit handled);
  byte unsigned bytes[$];
  longint unsigned identity;
  _svx__ref_service_endpoint endpoint;
  string lease_error;
  handled = leases._svx__resolve(slot, identity, endpoint, lease_error);
  if (!handled) return;
  if (operation.code == 8) begin
    leases._svx__release(identity, ok, error);
    reply = svx_payload_from_byte_queue(bytes, "svx-ref-control", "", "");
  end else if (operation.code == 9) begin
    _svx__ref_invoke_lease(endpoint, operation, ok, reply, error);
  end else begin
    endpoint._svx__call(operation, ok, reply, error);
  end
endtask

`endif
