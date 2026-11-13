module ref_cli_borrow_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import ref_cli_borrow_pkg::*;
  Rows values = '{'{1,2}, '{10,20,30}, '{40,50}};
  Rows baseline = '{'{1,2}, '{10,20,30}, '{40,50}};
  Rows secondary = '{'{1,2}, '{10,20,30}, '{40,50}};
  bit baseline_ready;
  svx_dispatchable object;
  Driver driver;

  function automatic int baseline_index();
    baseline_ready = 1;
    return 1;
  endfunction

  task automatic baseline_increment(ref int value);
    if (value != 20) $fatal(1, "wrong pure SV baseline binding");
    #2ns;
    value++;
  endtask

  task automatic baseline_row(ref Row row);
    baseline_increment(row[1]);
  endtask

  task automatic baseline_work(ref Rows rows);
    baseline_row(rows[baseline_index()]);
  endtask

  task automatic mutate(ref Row row);
    #1ns;
    row.push_front(88);
    row.delete(2);
    #2ns;
    if (row.size() != 3 || row[0] != 88 || row[1] != 10 || row[2] != 30)
      $fatal(1, "normal CLI child ref changed replacement slot");
  endtask

  task automatic watch_original_element(ref int value);
    #4ns;
    if (value != 21) $fatal(1, "concurrent callback lost its original element");
  endtask

  task automatic mutate_concurrent(ref Rows roots, ref Row row);
    #0.5ns;
    row.push_front(88);
    row.delete(2);
    roots.push_front('{99});
    roots.delete(2);
    #3.5ns;
    if (row.size() != 3 || row[0] != 88 || row[1] != 10 || row[2] != 30)
      $fatal(1, "concurrent callback overwrote a replacement element");
  endtask

  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_cli_borrow_entry");
    svx_start("ref_cli_borrow.prepare");
    svx_require_published_object("ref-cli-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong CLI mirror instance");
    if ($test$plusargs("ref_cli_concurrent")) begin
      fork
        driver.concurrent(values, 3);
        begin #0.1ns; driver.concurrent(secondary, 1); end
        watch_original_element(values[1][1]);
        watch_original_element(secondary[1][1]);
        mutate_concurrent(values, values[1]);
        mutate_concurrent(secondary, secondary[1]);
      join
      if (values != secondary || values.size() != 3 || values[0][0] != 99 ||
          values[1][0] != 1 || values[2][0] != 40)
        $fatal(1, "concurrent callbacks corrupted a root container");
      svx_start("ref_cli_borrow.check_concurrent");
      $display("REF_CLI_CONCURRENT_PASS");
    end else if ($test$plusargs("ref_cli_bind")) begin
      fork
        baseline_work(baseline);
        begin wait (baseline_ready); baseline.push_front('{99}); end
      join
      if (baseline[2][1] != 21) $fatal(1, "pure SV baseline did not retain the selected row");
      $display("REF_CLI_BIND_SV_BASELINE_PASS");
      fork
        driver.work(values);
        begin wait (driver.bind_ready); values.push_front('{99}); end
      join
      if (values != baseline) $fatal(1, "CLI ref binding point differs from pure SV baseline");
      if (driver.mark_calls != 1) $fatal(1, "CLI ref selector was not evaluated exactly once");
      svx_start("ref_cli_borrow.check");
    end else if ($test$plusargs("ref_cli_cancel")) begin
      fork
        begin #10ns; $fatal(1, "normal CLI child cancellation did not return"); end
      join_none
      svx_start("ref_cli_borrow.cancel");
    end else begin
      fork
        driver.work(values);
        mutate(values[1]);
        begin
          #1ns;
          values.push_front('{99});
          values.delete(2);
        end
      join
      if (values.size() != 3 || values[0][0] != 99 || values[1][0] != 1 || values[2][0] != 40)
        $fatal(1, "normal CLI parent ref changed replacement slot");
      svx_start("ref_cli_borrow.check");
    end
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "normal CLI services survived callback");
    svx_shutdown();
    $display("REF_CLI_BORROW_PASS");
    $finish;
  end
endmodule
