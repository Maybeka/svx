`ifndef SVX_PROCESS__SV
`define SVX_PROCESS__SV

class svx_process_manager#(string CATEGORY = "default");
  static process procs[int];
  static event completion_events[int];
  static event cancel_events[int];
  static bit cancel_requested_by_index[int];
  static int curr_id = -1;

  static function int add(process proc);
    automatic event completed;
    automatic event cancelled;
    curr_id++;
    procs[curr_id] = proc;
    completion_events[curr_id] = completed;
    cancel_events[curr_id] = cancelled;
    return curr_id;
  endfunction

  static function void remove(int index);
    if (completion_events.exists(index)) begin
      -> completion_events[index];
      completion_events.delete(index);
    end
    procs.delete(index);
    cancel_events.delete(index);
    cancel_requested_by_index.delete(index);
  endfunction

  static function e_proc_state status(int index);
    if (procs.exists(index)) begin
      if (procs[index] == null) return NOT_CREATED;
      return e_proc_state'(procs[index].status());
    end
    return index inside {[0:curr_id]} ? REMOVED : NOT_CREATED;
  endfunction

  static function void kill(int index);
    if (procs.exists(index)) begin
      request_cancel(index);
      if (procs[index] != null) procs[index].kill();
      // The executor removes this entry after the native stack has returned.
    end
  endfunction

  static function void request_cancel(int index);
    if (cancel_events.exists(index)) begin
      cancel_requested_by_index[index] = 1;
      -> cancel_events[index];
    end
  endfunction

  static function int reserve_cancel();
    automatic event cancelled;
    curr_id++;
    cancel_events[curr_id] = cancelled;
    return curr_id;
  endfunction

  static function bit cancel_requested(int index);
    return cancel_requested_by_index.exists(index) &&
           cancel_requested_by_index[index];
  endfunction

  static task wait_for_cancel(int index);
    if (cancel_requested(index)) begin
      return;
    end
    @(cancel_events[index]);
  endtask

  static task await(int index);
    event completed;
    // Retain the event so removal can wake every outstanding waiter.
    if (completion_events.exists(index)) begin
      completed = completion_events[index];
      while (procs.exists(index)) @(completed);
    end
  endtask

  static task shutdown();
    int indices[$];
    // Cancel the whole wave before waiting; cleanup can create another wave.
    while (procs.num() != 0) begin
      indices.delete();
      foreach (procs[index]) begin
        indices.push_back(index);
        request_cancel(index);
      end
      foreach (indices[i]) await(indices[i]);
    end
  endtask
endclass

typedef svx_process_manager#("default") svx_proc_man;

import "DPI-C" context task svx_process__exec(chandle proc);
import "DPI-C" context function void svx_process__set_svobj_idx(chandle proc, int index);
import "DPI-C" context function void _svx__process_cancel_unstarted(chandle proc);
import "DPI-C" context task _svx__ref_execute_native(
  input longint unsigned identity, output bit ok, output string error
);

typedef process _svx__process_chain[$];

class _svx__execution_ownership;
  static _svx__process_chain parents[process];

  static function _svx__process_chain capture();
    process caller = process::self();
    _svx__process_chain chain;
    if (parents.exists(caller)) chain = parents[caller];
    chain.push_back(caller);
    return chain;
  endfunction

  static function bit cancelled(_svx__process_chain chain);
    foreach (chain[index])
      if (chain[index].status() == process::KILLED) return 1;
    return 0;
  endfunction
endclass

// Only the public waiter belongs to the user's fork tree. The shared executor
// lets native/Python stacks unwind before cancelling their SV descendants.
class _svx__execution_job;
  chandle python_process;
  longint unsigned frame;
  longint unsigned context_id;
  process caller;
  _svx__process_chain ancestors;
  int index;
  int parent_index;
  int identity;
  bit private_index;
  bit done;
  bit ok;
  string error;

  function new(chandle proc, longint unsigned identity, int process_index = -1);
    int inherited_index;
    python_process = proc;
    frame = identity;
    caller = process::self();
    ancestors = _svx__execution_ownership::capture();
    context_id = svx_inheritance_context_id(inherited_index);
    parent_index = inherited_index;
    index = proc != null ? process_index : inherited_index;
    if (index < 0) begin
      index = svx_proc_man::reserve_cancel();
      private_index = 1;
    end
  endfunction
endclass

class _svx__execution;
  local static mailbox #(_svx__execution_job) pending = new();
  local static bit initialized = initialize();
  local static int next_id;
  static _svx__execution_job active[int];
  local static event changed;
  local static bit stopping;

  local static function bit initialize();
    fork dispatch(); join_none
    return 1;
  endfunction

  static function void submit(_svx__execution_job request);
    request.identity = next_id++;
    active[request.identity] = request;
    if (!initialized || !pending.try_put(request))
      $fatal(2, "SVX could not queue protected execution");
  endfunction

  local static task dispatch();
    forever begin
      _svx__execution_job selected;
      pending.get(selected);
      if (stopping) svx_proc_man::request_cancel(selected.index);
      fork
        automatic _svx__execution_job request = selected;
        execute(request, request.identity);
      join_none
    end
  endtask

  local static task execute(_svx__execution_job request, int identity);
    fork
      begin
        if (request.caller.status() inside {process::KILLED, process::FINISHED} ||
            _svx__execution_ownership::cancelled(request.ancestors) ||
            (request.parent_index >= 0 && svx_proc_man::cancel_requested(request.parent_index)) ||
            svx_proc_man::cancel_requested(request.index)) begin
          svx_proc_man::request_cancel(request.index);
          if (request.python_process != null)
            _svx__process_cancel_unstarted(request.python_process);
          request.error = "SVX_REF_CANCELLED";
        end else begin
          _svx__execution_enter(request.context_id, request.index);
          _svx__execution_ownership::parents[process::self()] = request.ancestors;
          if (request.python_process != null) begin
            svx_process__exec(request.python_process);
            request.ok = 1;
          end else begin
            _svx__ref_execute_native(request.frame, request.ok, request.error);
          end
          if (svx_proc_man::cancel_requested(request.index)) disable fork;
        end
        if (request.python_process == null && request.caller.status() inside
            {process::KILLED, process::FINISHED}) begin
          bit closed_ok;
          string closed_error;
          svx_ref_close(request.frame, closed_ok, closed_error);
          if (!closed_ok) begin request.ok = 0; request.error = closed_error; end
        end
        _svx__execution_leave();
        _svx__execution_ownership::parents.delete(process::self());
        if (request.private_index || request.python_process != null)
          svx_proc_man::remove(request.index);
        request.done = 1;
      end
      begin
        fork
          begin
            if (request.parent_index >= 0 && request.parent_index != request.index) begin
              svx_proc_man::wait_for_cancel(request.parent_index);
              if (!request.done) svx_proc_man::request_cancel(request.index);
            end
          end
        join_none
        foreach (request.ancestors[index]) begin
          fork
            automatic process ancestor = request.ancestors[index];
            begin
              ancestor.await();
              if (!request.done && ancestor.status() == process::KILLED)
                svx_proc_man::request_cancel(request.index);
            end
          join_none
        end
        fork
          request.caller.await();
          wait (request.done);
        join_any
        disable fork;
        if (!request.done) svx_proc_man::request_cancel(request.index);
      end
    join
    if (request.python_process != null)
      _svx__execution_ownership::parents.delete(request.caller);
    active.delete(identity);
    -> changed;
  endtask

  static task shutdown();
    stopping = 1;
    while (active.num() != 0 || pending.num() != 0) begin
      foreach (active[index]) svx_proc_man::request_cancel(active[index].index);
      @(changed);
    end
    stopping = 0;
  endtask

  static task drain_process(int index);
    forever begin
      bit outstanding = 0;
      foreach (active[id]) if (active[id].index == index) outstanding = 1;
      if (!outstanding) return;
      @(changed);
    end
  endtask

  static task reap_orphans();
    _svx__execution_job abandoned[$];
    foreach (active[index]) begin
      if (!active[index].done && (active[index].caller.status() inside
          {process::KILLED, process::FINISHED} ||
          _svx__execution_ownership::cancelled(active[index].ancestors))) begin
        svx_proc_man::request_cancel(active[index].index);
        abandoned.push_back(active[index]);
      end
    end
    foreach (abandoned[index]) wait (abandoned[index].done);
  endtask
endclass

function automatic int set_proc_index(chandle proc);
  process sv_proc = process::self();
  int index = svx_proc_man::add(sv_proc);
  svx_process__set_svobj_idx(proc, index);
  return index;
endfunction

task automatic start_process(chandle proc, int parent_index = -1, int reserved_index = -1);
  int index;
  _svx__execution_job request;
  if (reserved_index < 0) index = set_proc_index(proc);
  else begin
    index = reserved_index;
    svx_proc_man::procs[index] = process::self();
  end
  request = new(proc, 0, index);
  request.parent_index = parent_index;
  _svx__execution::submit(request);
  wait (request.done);
endtask

function e_proc_state proc_status_svx(int index);
  return svx_proc_man::status(index);
endfunction

function void kill_proc_svx(int index);
  svx_proc_man::kill(index);
endfunction

function void request_cancel_proc_svx(int index);
  svx_proc_man::request_cancel(index);
endfunction

task await_proc_svx(int index);
  svx_proc_man::await(index);
endtask

export "DPI-C" function proc_status_svx;
export "DPI-C" function kill_proc_svx;
export "DPI-C" function request_cancel_proc_svx;
export "DPI-C" task await_proc_svx;

`endif
