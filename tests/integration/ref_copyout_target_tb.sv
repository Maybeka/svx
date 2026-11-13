module ref_copyout_target_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  int original[$], foreign[$];
  int expected[$], expected_dynamic[];
  int original_dynamic[], foreign_dynamic[];
  int original_selected, foreign_selected;
  int original_calls, foreign_calls;
  int original_entry_calls;
  ref_copyout_target_pkg::Driver baseline, driver;
  svx_dispatchable object;

  function automatic int original_index();
    original_calls++;
    return original_selected;
  endfunction

  function automatic int foreign_index();
    foreign_calls++;
    return foreign_selected;
  endfunction

  task automatic original_call(input int mode);
    if (mode == 6) baseline.exchange(original[original_index()]);
    else if (mode == 4) baseline.produce(original_dynamic[original_index()]);
    else baseline.produce(original[original_index()]);
  endtask

  task automatic foreign_call(input int mode);
    if (mode == 6) driver.exchange(foreign[foreign_index()]);
    else if (mode == 4) driver.produce(foreign_dynamic[foreign_index()]);
    else driver.produce(foreign[foreign_index()]);
  endtask

  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_copyout_target_entry");
    svx_start("ref-copyout-target.prepare");
    svx_require_published_object("ref-copyout-target-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong copyout driver type");
    baseline = new();
    for (int mode = 1; mode <= 8; mode++) begin
      original = '{10, 20, 30};
      foreign = original;
      original_dynamic = '{10, 20, 30};
      foreign_dynamic = original_dynamic;
      original_selected = 1;
      foreign_selected = 1;
      original_calls = 0;
      foreign_calls = 0;
      fork
        begin : original_invocation
          original_call(mode);
        end
        begin : foreign_invocation
          foreign_call(mode);
        end
        begin
          #1ns;
          $display("REF_COPYOUT_ENTRY mode=%0d baseline_calls=%0d python_calls=%0d",
                   mode, original_calls, foreign_calls);
          original_entry_calls = original_calls;
          if (foreign_calls != original_calls)
            $fatal(1, "copyout index differs at entry, mode=%0d baseline=%0d python=%0d",
                   mode, original_calls, foreign_calls);
          if (original[1] != 20 || foreign[1] != 20 || original_dynamic[1] != 20 ||
              foreign_dynamic[1] != 20)
            $fatal(1, "copyout value escaped before return, mode=%0d", mode);
          case (mode)
            1: begin original.push_front(5); foreign.push_front(5); end
            2: begin original.delete(1); foreign.delete(1); end
            3: begin original = '{101, 102, 103}; foreign = original; end
            4: begin
              original_dynamic = new[5](original_dynamic);
              foreign_dynamic = new[5](foreign_dynamic);
            end
            5, 6: begin original_selected = 0; foreign_selected = 0; end
            7: begin
              disable original_invocation;
              disable foreign_invocation;
            end
          endcase
        end
      join
      $display("REF_COPYOUT_EXIT mode=%0d baseline_calls=%0d python_calls=%0d original=%p foreign=%p",
               mode, original_calls, foreign_calls, original, foreign);
      if (original != foreign || original_dynamic != foreign_dynamic ||
          !(original_calls inside {[0:2]}) || foreign_calls != original_calls)
        $fatal(1, "cross-language copyout differs from SV baseline, mode=%0d", mode);
      expected = '{10, 20, 30};
      expected_dynamic = '{10, 20, 30};
      case (mode)
        1: expected = '{5, 77, 20, 30};
        2: expected = '{10, 77};
        3: expected = '{101, 77, 103};
        4: expected_dynamic = '{10, 77, 30, 0, 0};
        // Compare against the same SV virtual-call form, not a plain task:
        // tools can bind an output index at entry or evaluate it at copyout.
        5: expected = original_entry_calls == 0 ? '{77, 20, 30} : '{10, 77, 30};
        6: expected = original_calls > original_entry_calls ? '{77, 20, 30} : '{10, 77, 30};
        8: expected = '{10, 77, 30};
      endcase
      if (foreign != expected || foreign_dynamic != expected_dynamic)
        $fatal(1, "wrong final copyout target, mode=%0d", mode);
      $display("REF_COPYOUT_TARGET_CASE_PASS mode=%0d", mode);
    end
    svx_start("ref-copyout-target.check");
    svx_shutdown();
    $display("REF_COPYOUT_TARGET_PASS");
    $finish;
  end
endmodule
