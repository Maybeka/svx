`ifndef SVX_FORK__SV
`define SVX_FORK__SV

import "DPI-C" context function longint unsigned _svx__process_begin(
  input chandle proc, output bit ok, output string error
);

// Publish an awaitable index now, but start the child in the actual SV
// caller's fork tree only when that caller yields or terminates.
class _svx__detached_start;
  local static mailbox #(_svx__detached_start) pending = new();
  local static bit initialized = initialize();
  local chandle proc;
  local int index, parent_index;
  local _svx__process_chain ancestry;
  local process owner;
  local _svx__ref_task_state state;
  local bit claimed, settled;

  local static function bit initialize();
    fork reap_unstarted(); join_none
    return 1;
  endfunction

  local function void skip();
    claimed = 1;
    _svx__process_cancel_unstarted(proc);
    svx_proc_man::remove(index);
  endfunction

  local static task reap_unstarted();
    forever begin
      _svx__detached_start next_start;
      pending.get(next_start);
      fork
        automatic _svx__detached_start job = next_start;
        begin
          // A native disable fork may remove a child before its first
          // statement. Wait one active queue drain, never in the caller.
          #0;
          if (!job.claimed) job.skip();
          else if (!job.settled && job.owner != null) job.observe();
        end
      join_none
    end
  endtask

  local task observe();
    fork
      begin owner.await(); end
      begin
        if (parent_index >= 0) begin
          svx_proc_man::wait_for_cancel(parent_index);
          svx_proc_man::request_cancel(index);
        end
        wait (0);
      end
    join_any
    disable fork;
    if (settled) return;
    // Native SV can kill the public branch without returning through start().
    // Keep its index until every outstanding native activation has unwound.
    svx_proc_man::request_cancel(index);
    _svx__execution::drain_process(index);
    retire();
  endtask

  local function void retire();
    bit closed_ok;
    string closed_error;
    if (settled) return;
    if (state.frame != 0) svx_ref_close(state.frame, closed_ok, closed_error);
    if (state.reply != null) svx_payload_destroy(state.reply);
    if (state.response != null) svx_payload_destroy(state.response);
    _svx__execution_ownership::parents.delete(owner);
    settled = 1;
    svx_proc_man::remove(index);
  endfunction

  local task start();
    if (claimed) return;
    if (svx_proc_man::cancel_requested(index)) begin skip(); return; end
    claimed = 1;
    owner = process::self();
    svx_proc_man::procs[index] = owner;
    _svx__execution_ownership::parents[owner] = ancestry;
    state = new();
    // This is the fork branch itself, not an invocation returning into a
    // suspended Python caller. It can retire directly after cancellation.
    state.park_cancelled_invocation = 0;
    state.frame = _svx__process_begin(proc, state.ok, state.error);
    if (!state.ok) $fatal(2, "SVX could not start fork branch: %s", state.error);
    _svx__ref_service_context::_svx__watch_frame(state.frame);
    _svx__ref_task_pump::run(state);
    _svx__ref_service_context::_svx__unwatch_frame(state.frame);
    retire();
  endtask

  static function void launch(chandle proc, int parent_index, _svx__process_chain ancestry);
    _svx__detached_start job = new();
    job.proc = proc;
    job.parent_index = parent_index;
    job.ancestry = ancestry;
    job.index = svx_proc_man::add(null);
    svx_process__set_svobj_idx(proc, job.index);
    if (!pending.try_put(job)) $fatal(2, "SVX could not register detached process");
    fork job.start(); join_none
  endfunction
endclass

function automatic void _svx__fork_none_svx(chandle procs[SVX_MAX_FORK_NUM]);
  _svx__process_chain ancestry = _svx__execution_ownership::capture();
  int parent_index;
  void'(svx_inheritance_context_id(parent_index));
  foreach (procs[i])
    if (procs[i] != null) _svx__detached_start::launch(procs[i], parent_index, ancestry);
endfunction
export "DPI-C" function _svx__fork_none_svx;

task automatic fork_svx(chandle group, chandle procs[SVX_MAX_FORK_NUM], e_svx_fork_join_type fork_type);
  automatic event child_done;
  _svx__process_chain ancestry = _svx__execution_ownership::capture();
  int parent_index;
  longint unsigned ignored_context = svx_inheritance_context_id(parent_index);

  if (fork_type == FORK_JOIN_NONE) begin
    _svx__fork_none_svx(procs);
    return;
  end
  fork
    begin
      foreach (procs[i]) begin
        automatic chandle proc = procs[i];
        if (proc == null) continue;
        fork
          begin
            _svx__execution_ownership::parents[process::self()] = ancestry;
            start_process(proc, parent_index);
            _svx__execution_ownership::parents.delete(process::self());
            if (fork_type == FORK_JOIN_ANY) -> child_done;
          end
        join_none
      end

      case (fork_type)
        FORK_JOIN_ANY: @child_done;
        default: wait fork;
      endcase
    end
  join
endtask

export "DPI-C" task fork_svx;

`endif
