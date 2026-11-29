# Simulator Process Scheduling

Public fork/join, cancellation and handle semantics belong to the
[API Reference](../SVX_API_REFERENCE.md). Runnable timing and cleanup examples
are indexed in [Examples](../../examples/README.md).

## Dispatch Path

```text
join/any/none -> reserve indices; launch SV branches in the caller's fork tree
              -> each child runs a synchronous Python worker
              -> projected SV tasks, delays and mailbox operations run in the calling SV branch
join_none returns the group; join waits for all children; join_any waits for the first.
An explicit group await waits for all members without changing their lifetime.
```

The simulator owns runnable order and time. Each callable has a distinct
CPython evaluator state, as described in [State Isolation](gil_management.md).
Siblings have no guaranteed execution order. Blocking a Python callable in an
SV primitive yields to the simulator, not to a Python scheduler.

## Startup And Completion

Returning a join-none group does not yield, including at zero simulation time.
Its reserved indices can already be awaited or cancelled. A child that has
started runs until it needs to suspend. For example, a projected SV task that
writes a field before its first delay performs that write in the caller's
scheduling region. The Python worker is parked during the task; disabling the
SV branch does not tear a running Python stack out of the simulator.
A separate supervisor retires reservations killed before their first statement.
Group completion uses SV events, not the lifetime of a Python handle.

## Cooperative Stop

SVX stop requests wake cancellation-aware primitives. Their Python frames unwind
through `finally`, while the SV supervision scope handles descendant cleanup.
This is not arbitrary Python stack destruction or a way to interrupt every
foreign task. A non-cooperative user SV task must return before join completes.
Externally disabling a DPI task follows the separate disable acknowledgement
path described by the API. Do not infer cancellation merely from a lost handle.
