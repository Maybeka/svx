module ref_start_disable_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_owner_fields_pkg::Owner owner, other;

  task automatic require_clean();
    // Observe independent SV cleanup after this active-region work completes,
    // without advancing simulation time or entering another SVX public call.
    #0;
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "start disable leaked native services");
  endtask

  task automatic start_in_task();
    svx_start("start-disable.long");
  endtask

  initial begin
    svx_dispatchable object;
    process victim;
    longint unsigned killed_context;
    int ignored_index;
    bit resumed;
    svx_init();
    wait fork;
    disable fork;
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_start_disable_entry");
    svx_start("start-disable.prepare");
    svx_require_published_object("start-disable-owner", object);
    if (!$cast(owner, object)) $fatal(1, "missing start disable owner");
    svx_require_published_object("start-disable-other", object);
    if (!$cast(other, object)) $fatal(1, "missing start disable other");
    fork
      begin : first_scope
        svx_start("start-disable.long");
      end
      begin
        wait (owner.ready);
        #1ns;
        disable first_scope;
      end
    join
    owner.bound_count = 1;
    require_clean();
    svx_start("start-disable.check");
    $display("REF_START_DISABLE_BLOCK_PASS t=%0t", $time);

    owner.ready = 0;
    fork
      begin
        start_in_task();
        resumed = 1;
      end
      begin
        wait (owner.ready);
        #1ns;
        $display("REF_START_DISABLE_TASK_BEGIN t=%0t", $time);
        disable start_in_task;
      end
    join
    if (!resumed) $fatal(1, "task disable stopped its surviving caller");
    owner.bound_count = 2;
    require_clean();
    svx_start("start-disable.check");
    $display("REF_START_DISABLE_TASK_PASS t=%0t", $time);

    owner.ready = 0;
    fork
      begin : concurrent_scope
        svx_start("start-disable.long");
      end
      svx_start("start-disable.other");
      begin
        wait (owner.ready && other.ready);
        #1ns;
        disable concurrent_scope;
        #0;
        if (_svx__ref_service_endpoint::_svx__active_count() == 0)
          $fatal(1, "cleanup retired another live invocation");
      end
    join
    owner.bound_count = 3;
    require_clean();
    svx_start("start-disable.check");
    $display("REF_START_DISABLE_CONCURRENT_PASS t=%0t", $time);

    owner.ready = 0;
    fork
      begin
        victim = process::self();
        killed_context = svx_inheritance_context_id(ignored_index);
        svx_start("start-disable.long");
      end
      begin
        wait (owner.ready);
        #1ns;
        victim.kill();
      end
    join
    owner.bound_count = 4;
    require_clean();
    if (_svx__python_callback_depth(killed_context) != 0)
      $fatal(1, "process.kill left a native callback frame registered");
    svx_start("start-disable.check");
    $display("REF_START_DISABLE_KILL_PASS t=%0t", $time);
    svx_start("start-disable.recover");
    require_clean();
    svx_shutdown();
    $display("REF_START_DISABLE_PASS");
    $finish;
  end
endmodule
