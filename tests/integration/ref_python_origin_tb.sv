class ConcreteRefDriver extends svx_proxy_ref_python_origin::Driver;
  function new(longint unsigned object_id);
    super.new(object_id);
  endfunction
endclass

module ref_python_origin_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  typedef int Row[$];
  typedef Row Rows[$];
  typedef Row RowMap[string];
  Rows values = '{'{1, 2}, '{10, 20, 30}, '{40, 50}};
  RowMap mapped;
  svx_dispatchable object;
  svx_proxy_ref_python_origin::Driver driver;
  svx_proxy_ref_python_origin::DriverFactory#(ConcreteRefDriver) factory;

  task automatic mutate(ref Row row);
    #1ns;
    row.push_front(88);
    row.delete(2);
    #2ns;
    if (row.size() != 3 || row[0] != 88 || row[1] != 10 || row[2] != 30)
      $fatal(1, "Python-origin child Ref changed a replacement slot");
  endtask

  initial begin
    svx_init();
    factory = new();
    svx_load("tests.integration.ref_python_origin");
    svx_start("ref-python-origin.prepare");
    svx_require_published_object("ref-python-origin-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong Python-origin proxy instance");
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
      $fatal(1, "Python-origin parent Ref changed a replacement slot");
    mapped["selected"] = '{10, 20, 30};
    fork
      driver.work_map(mapped);
      begin
        #1ns;
        mapped.delete("selected");
        mapped["selected"] = '{99};
      end
    join
    if (mapped["selected"].size() != 1 || mapped["selected"][0] != 99)
      $fatal(1, "Python-origin associative Ref changed a replacement slot");
    mapped["selected"] = '{10, 20, 30};
    fork
      driver.observe_map(mapped);
      begin
        #1ns;
        mapped["selected"][1] = 21;
      end
    join
    svx_start("ref-python-origin.check");
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "Python-origin Ref service survived callback");
    svx_shutdown();
    $display("REF_PYTHON_ORIGIN_PASS");
    $finish;
  end
endmodule
