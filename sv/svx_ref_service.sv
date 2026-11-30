`ifndef SVX_REF_SERVICE__SV
`define SVX_REF_SERVICE__SV

// Channels contain only existing field operations and opaque SvTypes payloads.
// The generated holder task, not this object, owns the actual ref formal.
virtual class _svx__ref_native_call;
  string method_id;
  byte unsigned request[$];
  longint ref_ids[$];
  bit has_fields;
  bit [63:0] field_owners[$];
  string field_ids[$];
  svx_field_operation field_paths[$];
  svx_dispatchable target;
  bit ok = 1;
  chandle response;
  string error;
  function int _svx__next_field(int depth);
    int count = ref_ids.size();
    do depth++; while (depth < count && ref_ids[depth] != -1);
    return depth;
  endfunction
  function bit _svx__has_roots();
    foreach (ref_ids[i]) if (ref_ids[i] < -1) return 1;
    return 0;
  endfunction
  function bit _svx__without_held_actual();
    foreach (ref_ids[i]) if (ref_ids[i] <= 0 && ref_ids[i] != -1) begin
      ok = 0; error = {method_id, ": captured Ref requires its live holder"}; return 0;
    end
    return 1;
  endfunction
  virtual task _svx__start();
    ok = 0; error = {method_id, ": no generated direct Ref entry"};
  endtask
  virtual function void _svx__start_function();
    ok = 0; error = {method_id, ": task Ref entry cannot run in function context"};
  endfunction
endclass

typedef bit [7:0] _svx__ref_path_bytes[$];

interface class _svx__ref_value_call#(type T = int);
  pure virtual task _svx__run(ref T value);
endclass

interface class _svx__const_ref_value_call#(type T = int);
  pure virtual task _svx__run_const(const ref T value);
endclass

virtual class _svx__ref_native_factory;
  pure virtual function _svx__ref_native_call create(svx_dispatchable receiver, int held_index);
endclass

class _svx__ref_native_calls;
  static _svx__ref_native_factory factories[string];
endclass

class _svx__ref_service_request;
  svx_field_operation operation;
  _svx__ref_native_call native_call;
  bit closing;
  local bit answered;
  local bit result_ok;
  local chandle result_payload;
  local string result_error;

  function void _svx__respond(bit ok, chandle payload, string error);
    if (answered) $fatal(2, "SVX Ref service request answered twice");
    result_ok = ok;
    result_payload = payload;
    result_error = error;
    answered = 1;
  endfunction

  task _svx__wait(output bit ok, output chandle payload, output string error);
    // A persistent completion flag also covers a reply published before wait.
    wait (answered);
    ok = result_ok;
    payload = result_payload;
    error = result_error;
  endtask
endclass

// Both the typed holder and the continuation pump run in internal processes.
// They must retain the initiating context rather than creating new call chains.
class _svx__ref_service_context;
  local static _svx__ref_service_context active_scopes[process][$];
  local static mailbox #(process) watched_scopes = new();
  local static bit watched[process];
  local static longint unsigned native_frames[process][$];
  local static bit closing_frames[longint unsigned];
  local static bit supervisor_started = _svx__initialize_supervisor();
  local longint unsigned caller_context;
  local int caller_index;
  local process caller_cancel_owner;
  local process owner;
  local bit context_installed;
  local bit had_context;
  local bit had_index;
  local longint unsigned previous_context;
  local int previous_index;
  local bit had_cancel_owner;
  local process previous_cancel_owner;
  local _svx__process_chain ancestry;
  local _svx__process_chain previous_ancestry;
  local bit had_ancestry;

  function new();
    process caller = process::self();
    ancestry = _svx__execution_ownership::capture();
    caller_context = svx_inheritance_context_id(caller_index);
    caller_cancel_owner = svx_callback_contexts::ref_cancel_owner.exists(caller)
                          ? svx_callback_contexts::ref_cancel_owner[caller] : caller;
  endfunction

  function process _svx__scope_owner();
    return caller_cancel_owner;
  endfunction

  local static function bit _svx__initialize_supervisor();
    fork
      _svx__watch_scopes();
    join_none
    return 1;
  endfunction

  extern local static task _svx__watch_scopes();

  static function void _svx__watch_frame(longint unsigned identity);
    process scope = process::self();
    native_frames[scope].push_back(identity);
    if (!watched.exists(scope)) begin
      watched[scope] = 1;
      if (!watched_scopes.try_put(scope))
        $fatal(2, "SVX Ref supervisor could not register a callback frame");
    end
  endfunction

  static function void _svx__unwatch_frame(longint unsigned identity);
    process scope = process::self();
    closing_frames.delete(identity);
    if (!native_frames.exists(scope)) return;
    for (int i = 0; i < native_frames[scope].size(); i++) begin
      if (native_frames[scope][i] == identity) begin
        native_frames[scope].delete(i);
        break;
      end
    end
    if (native_frames[scope].size() == 0) native_frames.delete(scope);
  endfunction

  static function void _svx__close_frames(process scope);
    longint unsigned frames[$];
    bit closed_ok;
    string closed_error;
    if (!native_frames.exists(scope)) return;
    frames = native_frames[scope];
    // Ref evaluators wait on independent Python stacks. Native close defers
    // only a frame still executing a protected native call on this thread.
    for (int i = frames.size() - 1; i >= 0; i--) begin
      if (closing_frames.exists(frames[i])) continue;
      closing_frames[frames[i]] = 1;
      _svx__ref_retire(frames[i], closed_ok, closed_error);
      if (!closed_ok)
        $fatal(2, "SVX Ref frame %0d retirement failed: %s", frames[i], closed_error);
    end
  endfunction

  static function bit _svx__frame_is_closing(longint unsigned identity);
    return closing_frames.exists(identity);
  endfunction

  function void _svx__enter();
    if (context_installed) $fatal(2, "SVX Ref service context already entered");
    owner = process::self();
    had_ancestry = _svx__execution_ownership::parents.exists(owner);
    if (had_ancestry) previous_ancestry = _svx__execution_ownership::parents[owner];
    _svx__execution_ownership::parents[owner] = ancestry;
    had_context = svx_callback_contexts::inherited.exists(owner);
    had_index = svx_callback_contexts::process_indices.exists(owner);
    had_cancel_owner = svx_callback_contexts::ref_cancel_owner.exists(owner);
    if (had_context) previous_context = svx_callback_contexts::inherited[owner];
    if (had_index) previous_index = svx_callback_contexts::process_indices[owner];
    if (had_cancel_owner) previous_cancel_owner = svx_callback_contexts::ref_cancel_owner[owner];
    svx_callback_contexts::inherited[owner] = caller_context;
    svx_callback_contexts::process_indices[owner] = caller_index;
    svx_callback_contexts::ref_cancel_owner[owner] = caller_cancel_owner;
    context_installed = 1;
    active_scopes[caller_cancel_owner].push_back(this);
    if (supervisor_started && !watched.exists(caller_cancel_owner)) begin
      watched[caller_cancel_owner] = 1;
      if (!watched_scopes.try_put(caller_cancel_owner))
        $fatal(2, "SVX Ref supervisor could not register an invocation");
    end
  endfunction

  function void _svx__leave();
    if (!context_installed) return;
    if (had_ancestry && !(owner.status() inside {process::FINISHED, process::KILLED}))
      _svx__execution_ownership::parents[owner] = previous_ancestry;
    else _svx__execution_ownership::parents.delete(owner);
    if (had_context) svx_callback_contexts::inherited[owner] = previous_context;
    else svx_callback_contexts::inherited.delete(owner);
    if (had_index) svx_callback_contexts::process_indices[owner] = previous_index;
    else svx_callback_contexts::process_indices.delete(owner);
    if (had_cancel_owner) svx_callback_contexts::ref_cancel_owner[owner] = previous_cancel_owner;
    else svx_callback_contexts::ref_cancel_owner.delete(owner);
    context_installed = 0;
    if (active_scopes.exists(caller_cancel_owner)) begin
      for (int i = 0; i < active_scopes[caller_cancel_owner].size(); i++) begin
        if (active_scopes[caller_cancel_owner][i] == this) begin
          active_scopes[caller_cancel_owner].delete(i);
          break;
        end
      end
      if (active_scopes[caller_cancel_owner].size() == 0) active_scopes.delete(caller_cancel_owner);
    end
  endfunction

  static function void _svx__cancel_scope(process scope);
    _svx__ref_service_context pending[$];
    if (!active_scopes.exists(scope)) return;
    pending = active_scopes[scope];
    for (int i = pending.size() - 1; i >= 0; i--) pending[i]._svx__leave();
  endfunction

  static function int _svx__active_count();
    int count = 0;
    foreach (active_scopes[scope]) count += active_scopes[scope].size();
    return count;
  endfunction
endclass

class _svx__ref_service_endpoint;
  local static _svx__ref_service_endpoint active_scopes[process][$];
  local mailbox #(_svx__ref_service_request) requests = new();
  local process owner;
  local bit closing;
  local bit closed;
  local string activation_error = "SVX Ref service closed before activation";
  local _svx__ref_service_request active;
  local _svx__ref_service_context context_guard;
  local _svx__ref_service_context consumer_contexts[$];
  local event state_changed;
  local process scope_owner;

  function new();
    context_guard = new();
  endfunction

  function void _svx__activate();
    if (owner != null || closed) $fatal(2, "SVX Ref service activation reused");
    owner = process::self();
    context_guard._svx__enter();
    scope_owner = context_guard._svx__scope_owner();
    active_scopes[scope_owner].push_back(this);
    ->state_changed;
  endfunction

  // A joined child continues servicing this endpoint while its ancestor keeps
  // the actual ref activation alive. Transfer only an outstanding request.
  function void _svx__transfer_consumer(process previous,
                                       _svx__ref_service_context continuation);
    if (previous == null || owner != previous || previous == process::self() ||
        active == null || closed || closing ||
        previous.status() inside {process::FINISHED, process::KILLED})
      $fatal(2, "SVX Ref service consumer transfer has no live owning request");
    continuation._svx__enter();
    consumer_contexts.push_back(continuation);
    owner = process::self();
  endfunction

  local function void _svx__retire_contexts();
    context_guard._svx__leave();
    foreach (consumer_contexts[i]) consumer_contexts[i]._svx__leave();
    consumer_contexts.delete();
    if (active_scopes.exists(scope_owner)) begin
      for (int i = 0; i < active_scopes[scope_owner].size(); i++) begin
        if (active_scopes[scope_owner][i] == this) begin
          active_scopes[scope_owner].delete(i);
          break;
        end
      end
      if (active_scopes[scope_owner].size() == 0) active_scopes.delete(scope_owner);
    end
  endfunction

  // The invocation supervisor calls this only after killing all joined workers.
  static function void _svx__cancel_scope(process scope);
    _svx__ref_service_endpoint pending[$];
    if (!active_scopes.exists(scope)) return;
    pending = active_scopes[scope];
    foreach (pending[i]) pending[i]._svx__invalidate("SVX Ref invocation cancelled");
  endfunction

  static function int _svx__active_count();
    int count = 0;
    foreach (active_scopes[scope]) count += active_scopes[scope].size();
    return count;
  endfunction

  task _svx__wait_active(output bit ok, output string error);
    while (owner == null && !closed) @state_changed;
    ok = _svx__is_open();
    error = ok ? "" : activation_error;
  endtask

  function bit _svx__is_open();
    return owner != null && !closed && !closing &&
           !(owner.status() inside {process::FINISHED, process::KILLED});
  endfunction

  // Called by cleanup after a holder process was killed. Wake pending callers
  // with an error; never try to resume or access the dead ref activation.
  function void _svx__invalidate(string reason = "SVX Ref service has closed");
    _svx__ref_service_request pending;
    if (owner != null && !(owner.status() inside {process::FINISHED, process::KILLED}))
      $fatal(2, "SVX Ref service invalidation requires an ended holder process");
    closed = 1;
    closing = 1;
    activation_error = reason;
    _svx__retire_contexts();
    ->state_changed;
    if (active != null) begin
      active._svx__respond(0, null, reason);
      active = null;
    end
    while (requests.try_get(pending)) pending._svx__respond(0, null, reason);
  endfunction

  task _svx__call(input svx_field_operation operation,
                  output bit ok, output chandle payload, output string error,
                  input _svx__ref_native_call native_call = null);
    _svx__ref_service_request request;
    ok = 0;
    payload = null;
    error = "SVX Ref service has closed";
    if (!_svx__is_open()) return;
    if (process::self() == owner) begin
      error = "SVX Ref service cannot synchronously call itself";
      return;
    end
    if (operation == null) begin
      error = "SVX Ref service requires a field operation";
      return;
    end
    request = new();
    request.operation = operation;
    request.native_call = native_call;
    requests.put(request);
    request._svx__wait(ok, payload, error);
  endtask

  task _svx__next(output _svx__ref_service_request request, output bit stop);
    if (owner != process::self()) $fatal(2, "SVX Ref service consumed by another process");
    if (active != null) $fatal(2, "SVX Ref service has an unanswered operation");
    request = null;
    stop = 1;
    if (closed) return;
    requests.get(request);
    if (request.closing) begin
      closed = 1;
      _svx__retire_contexts();
      ->state_changed;
      request._svx__respond(1, null, "");
      request = null;
      return;
    end
    active = request;
    stop = 0;
  endtask

  function void _svx__complete(bit ok, chandle payload, string error);
    if (owner != process::self() || active == null)
      $fatal(2, "SVX Ref service completion has no owning operation");
    active._svx__respond(ok, payload, error);
    active = null;
  endfunction

  task _svx__close(output bit ok, output string error);
    _svx__ref_service_request request;
    chandle unused;
    ok = 1;
    error = "";
    if (closed) return;
    if (owner == null || owner.status() inside {process::FINISHED, process::KILLED}) begin
      _svx__invalidate();
      return;
    end
    if (closing || process::self() == owner) begin
      ok = 0;
      error = "SVX Ref service close is already pending or belongs to its holder";
      return;
    end
    closing = 1;
    request = new();
    request.closing = 1;
    requests.put(request);
    request._svx__wait(ok, unused, error);
  endtask
endclass

// Static initialization, not a user's svx_init process, owns this supervisor.
// Install waiters only for invocations that retain a Ref service context.
task _svx__ref_service_context::_svx__watch_scopes();
  forever begin
    process selected;
    watched_scopes.get(selected);
    fork
      automatic process owner = selected;
      begin
        owner.await();
        _svx__ref_service_endpoint::_svx__cancel_scope(owner);
        _svx__ref_service_context::_svx__cancel_scope(owner);
        svx_callback_contexts::inherited.delete(owner);
        _svx__execution_ownership::parents.delete(owner);
        svx_callback_contexts::process_indices.delete(owner);
        svx_callback_contexts::ref_cancel_ready.delete(owner);
        svx_callback_contexts::ref_cancel_owner.delete(owner);
        _svx__close_frames(owner);
        if (native_frames.exists(owner)) begin
          for (int i = 0; i < native_frames[owner].size(); i++) closing_frames.delete(native_frames[owner][i]);
          native_frames.delete(owner);
        end
        watched.delete(owner);
      end
    join_none
  end
endtask

class _svx__ref_service_leases;
  local longint unsigned next_id = 1;
  local _svx__ref_service_endpoint endpoints[longint unsigned];

  function longint unsigned _svx__register(_svx__ref_service_endpoint endpoint);
    longint unsigned identity;
    if (endpoint == null || !endpoint._svx__is_open())
      $fatal(2, "SVX Ref lease registration requires an active holder");
    if (next_id == 0) $fatal(2, "SVX Ref lease identities exhausted");
    identity = next_id++;
    endpoints[identity] = endpoint;
    return identity;
  endfunction

  function bit _svx__resolve(string slot, output longint unsigned identity,
                           output _svx__ref_service_endpoint endpoint, output string error);
    endpoint = null;
    identity = 0;
    error = "unknown or released SVX Ref lease";
    if ($sscanf(slot, "_svx__lease:%d", identity) != 1 || identity == 0 ||
        slot != $sformatf("_svx__lease:%0d", identity) || !endpoints.exists(identity)) return 0;
    endpoint = endpoints[identity];
    error = "";
    return 1;
  endfunction

  function chandle _svx__token_payload(longint unsigned identity);
    byte unsigned bytes[$];
    for (int i = 0; i < 8; i++) bytes.push_back((identity >> (8*i)) & 8'hff);
    return svx_payload_from_byte_queue(bytes, "svx-ref-control", "", "");
  endfunction

  task _svx__release(longint unsigned identity, output bit ok, output string error);
    ok = 0;
    error = "unknown or released SVX Ref lease";
    if (!endpoints.exists(identity)) return;
    endpoints[identity]._svx__close(ok, error);
    if (ok) endpoints.delete(identity);
  endtask

  task _svx__drain(output bit ok, output string error);
    longint unsigned identity;
    bit closed_ok;
    string closed_error;
    ok = 1;
    error = "";
    while (endpoints.first(identity)) begin
      endpoints[identity]._svx__close(closed_ok, closed_error);
      if (!closed_ok && ok) begin
        ok = 0;
        error = closed_error;
      end
      endpoints.delete(identity);
    end
  endtask

  function int _svx__size();
    return endpoints.num();
  endfunction
endclass

typedef struct {
  longint unsigned frame;
  string _svx__source_method;
  bit done;
  bit ok;
  string slot;
  string error;
  chandle reply;
  chandle response;
} _svx__ref_function_state;

class _svx__ref_task_state;
  longint unsigned frame;
  bit park_cancelled_invocation = 1;
  string _svx__source_method;
  bit done;
  bit ok;
  string slot;
  string error;
  chandle reply;
  chandle response;
  _svx__ref_service_leases leases = new();
  longint unsigned next_function_id = 1;
  extern task _svx__next_task(output svx_field_operation operation);
  extern task _svx__service_lease(input svx_field_operation operation, output bit handled);
endclass

// Optional: handwritten dispatchable objects need not implement field borrowing.
interface class _svx__ref_field_owner;
  pure virtual task _svx__capture_field(
    input string field_id, input svx_field_operation operation,
    input _svx__ref_service_endpoint endpoint, input _svx__ref_service_leases leases
  );
endclass

`endif
