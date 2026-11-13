module ref_nested_binding_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import ref_nested_binding_pkg::*;
  Rows original = '{'{1,2}, '{10,20,30}};
  Rows foreign = '{'{1,2}, '{10,20,30}};
  Row expected_first = '{1,2};
  Row expected_twenty = '{88,10,21,30};
  Row expected_ten = '{88,11,20,30};
  bit original_ready;
  int original_calls;
  int original_selected;
  Driver driver;
  svx_dispatchable object;

  function automatic int original_index();
    original_calls++;
    original_ready = 1;
    return 1;
  endfunction
  task automatic original_leaf(ref int value);
    original_selected = value;
    if (!(value inside {10, 20})) $fatal(1, "wrong original SV selected element");
    #1ns;
    if (value != original_selected) $fatal(1, "original SV element identity changed");
    value = original_selected + 1;
  endtask
  task automatic original_row(ref Row value);
    original_leaf(value[original_index()]);
  endtask
  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_nested_binding_entry");
    svx_start("nested-binding.prepare");
    svx_require_published_object("nested-binding-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong nested-binding driver");
    fork
      original_row(original[1]);
      begin wait(original_ready); original[1].push_front(88); end
    join
    if (original_calls != 1 ||
        (original_selected == 20 && original[1] != expected_twenty) ||
        (original_selected == 10 && original[1] != expected_ten) ||
        original.size() != 2 || original[0] != expected_first)
      $fatal(1, "nested SV binding baseline failed");
    $display("NESTED_BINDING_BASELINE_PASS");
    fork
      driver.work(foreign);
      begin wait(driver.ready); foreign[1].push_front(88); end
    join
    if (driver.selector_calls != 1 || !(driver.selected inside {10,20}) ||
        (driver.selected == 20 && foreign[1] != expected_twenty) ||
        (driver.selected == 10 && foreign[1] != expected_ten) ||
        foreign.size() != 2 || foreign[0] != expected_first)
      $fatal(1, "nested Python binding wrote the wrong element");
    $display("NESTED_BINDING_SELECTED sv=%0d python=%0d", original_selected, driver.selected);
    svx_shutdown();
    $display("NESTED_BINDING_PASS");
    $finish;
  end
endmodule
