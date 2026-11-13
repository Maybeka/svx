module ref_nonintegral_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_nonintegral_pkg::Driver driver;
  svx_dispatchable object;

  task automatic mutate(ref string selected_word, ref real selected_sample);
    selected_word = "updated";
    selected_sample = 2.5;
    driver.words[0] = "changed";
    driver.samples[0] = 99.0;
    #2ns;
    if (selected_word != "updated!" || selected_sample != 4.5)
      $fatal(1, "nonintegral Ref lost live stable-slot writes");
  endtask

  initial begin
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_nonintegral_entry");
    svx_start("nonintegral.prepare");
    svx_require_published_object("nonintegral-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong nonintegral driver");
    driver.words = '{"a", "hello", "c"};
    driver.samples = new[2];
    driver.samples[0] = 1.0;
    driver.samples[1] = 1.5;
    driver.fixeds = '{2.25, -3.5};
    driver.ready = 0;
    fork
      driver.work(driver.words, driver.samples, driver.fixeds);
      begin
        wait(driver.ready);
        mutate(driver.words[1], driver.samples[1]);
      end
    join
    if (driver.words.size() != 3 || driver.words[0] != "changed" ||
        driver.words[1] != "updated!" || driver.words[2] != "c" ||
        driver.samples.size() != 2 || driver.samples[0] != 99.0 || driver.samples[1] != 4.5 ||
        driver.fixeds[0] != 4.5 || driver.fixeds[1] != -3.5)
      $fatal(1, "nonintegral Ref changed replacement or unselected slots");
    svx_start("nonintegral.check");
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0 ||
        svx_callback_contexts::ref_cancel_owner.num() != 0)
      $fatal(1, "nonintegral Ref services survived callback");
    svx_shutdown();
    $display("REF_NONINTEGRAL_PASS");
    $finish;
  end
endmodule
