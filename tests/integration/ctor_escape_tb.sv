module tb;
  import svx_pkg::*;
  import ctor_escape_pkg::*;
  Driver saved, healthy;
  svx_dispatchable published;
  int before_count;
  initial begin
    observer = new();
    if ($test$plusargs("ORACLE")) begin
      saved = new(70);
      saved.count++;
      if (observer.held != saved || observer.visits != 1) $fatal;
      healthy = new(81);
      if (observer.held != healthy || saved.local_read() != 71 || observer.visits != 2) $fatal;
      $display("ESCAPE_ORACLE_PASS");
      $finish;
    end
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ctor_escape_entry");
    before_count = svx_inheritance_registry::objects.num();
    svx_start("ctor.fail");
    if (svx_inheritance_registry::objects.num() != before_count ||
        svx_inheritance_registry::published_object_ids.exists("ctor.failed")) $fatal(1,"registry leak");
    saved = observer.held;
    if (saved == null || saved.local_read() != 71 || observer.visits != 1) $fatal(1,"lost user state");
    svx_start("ctor.retry");
    svx_require_published_object("ctor.healthy",published);
    if (!$cast(healthy,published) || healthy == saved || observer.held != healthy ||
        healthy.identify() != 902 || saved.local_read() != 71 || observer.visits != 2)
      $fatal(1,"receiver confusion");
    $display("ESCAPE_NATIVE_AND_RETRY_PASS");
    if ($test$plusargs("STALE")) begin
      $display("ESCAPE_STALE_CALL");
      $display("ESCAPE_STALE_RETURNED %0d",saved.identify());
      $fatal(1,"retired virtual gateway returned");
    end
    svx_shutdown();
    $display("ESCAPE_PASS");
    $finish;
  end
endmodule
