module tb;
  import alias_commit_pkg::*;
  import svx_pkg::*;
  Driver target;
  svx_dispatchable published;
  string mode;
  final $display("ALIAS_FINAL %0d %0d",watched,second);
  initial begin
    if (!$value$plusargs("MODE=%s",mode)) $fatal;
    watched=10; second=12;
    if (mode == "oracle") target = new();
    else begin
      svx_init();
      svx_exports_pkg::initialize();
      svx_load("alias_commit_entry");
      svx_start("alias.prepare");
      svx_require_published_object("alias.driver",published);
      if (!$cast(target,published)) $fatal;
    end
    if (mode == "error" || mode == "wire") target.mixed(watched,watched);
    else if (mode == "error_split" || mode == "wire_split") target.mixed(watched,second);
    else if (mode == "error_outputs" || mode == "wire_outputs") target.outputs(watched,watched);
    else if (mode == "error_outputs_split" || mode == "wire_outputs_split") target.outputs(watched,second);
    else begin
      target.mixed(watched,watched);
      if (watched != 31) $fatal(1,"shared mixed %0d",watched);
      watched=10;
      target.mixed(watched,second);
      if (watched != 21 || second != 31) $fatal(1,"split mixed");
      watched=10;
      target.outputs(watched,watched);
      $display("OUTPUT_ALIAS %0d",watched);
      if (watched != 42) $fatal(1,"shared outputs");
      watched=10; second=12;
      target.outputs(watched,second);
      if (watched != 41 || second != 42) $fatal(1,"split outputs");
      if (mode != "oracle") begin
        svx_start("alias.outbound");
        svx_shutdown();
      end
      $display("ALIAS_PASS");
      $finish;
    end
    if (mode != "normal" && mode != "oracle")
      $fatal(1,"exception unexpectedly returned");
  end
endmodule
