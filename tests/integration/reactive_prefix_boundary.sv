`timescale 1ns/1ps
program automatic reactive_prefix;
  import svx_pkg::*;
  import detach_pkg::*;
  initial begin
    bit get_one = $test$plusargs("MAIL_GET");
    bit peek_one = $test$plusargs("MAIL_PEEK");
    bit put_one = $test$plusargs("MAIL_PUT");
    bit empty = $test$plusargs("EMPTY");
    byte unsigned bytes[$] = '{8'h25};
    byte unsigned sentinel[$] = '{8'hfe};
    chandle item;
    svx_channel channel;
    svx_init(); svx_exports_pkg::initialize(); svx_load("tests.integration.reactive_prefix_entry");
    channel = svx_channel_registry::get("probe");
    channel.fifo = new(1);
    if (empty) bytes.delete();
    if ((get_one || peek_one) && !$test$plusargs("LATE"))
      svx_channel_put_byte_queue("probe", bytes, "bytes", "audit", "application/octet-stream", "audit", "demo", 7);
    if (put_one && $test$plusargs("LATE"))
      svx_channel_put_byte_queue("probe", sentinel, "bytes", "audit", "application/octet-stream", "audit", "demo", 7);
    fork
      begin
        if ($test$plusargs("NATIVE") && (get_one || peek_one)) begin
          chandle payload;
          if (get_one) svx_channel_get_payload("probe", payload);
          else svx_channel_peek_payload("probe", payload);
          if (svx_payload_size(payload) != bytes.size() ||
              (!empty && svx_payload_get_byte(payload, 0) != 8'h25)) $fatal(1,"wrong message");
          if (get_one) svx_payload_destroy(payload);
          child();
        end else if ($test$plusargs("NATIVE") && put_one) begin
          svx_channel_put_byte_queue("probe", bytes, "bytes", "audit", "application/octet-stream", "audit", "demo", 7);
          child();
        end else if ($test$plusargs("NATIVE") && $test$plusargs("ZERO")) begin mark(0); #0; mark(1); end
        else if ($test$plusargs("NATIVE")) child();
        else svx_start("probe.child");
      end
    join_none
    if (started != 0) $fatal(1,"started before parent yielded");
    #0;
    if ((get_one || peek_one) && $test$plusargs("LATE")) begin
      if (started != 0) $fatal(1,"read returned before send");
      svx_channel_put_byte_queue("probe", bytes, "bytes", "audit", "application/octet-stream", "audit", "demo", 7);
      #0;
    end
    if (put_one && $test$plusargs("LATE")) begin
      if (started != 0) $fatal(1,"put returned while queue full");
      item = svx_channel_try_get_payload("probe");
      if (item == null || svx_payload_get_byte(item, 0) != 8'hfe) $fatal(1,"lost first message");
      svx_payload_destroy(item);
      #0;
    end
    if (put_one) begin
      item = svx_channel_try_get_payload("probe");
      if (started != 1 || item == null) $fatal(1,"put missing at caller boundary");
      if (svx_payload_size(item) != bytes.size() || (!empty && svx_payload_get_byte(item, 0) != 8'h25) ||
          svx_payload_encoding_fingerprint(item) != "demo" || svx_payload_binary_format_version(item) != 7)
        $fatal(1,"put lost payload metadata or data");
      svx_payload_destroy(item);
    end
    if ((get_one || peek_one) && (started != 1 || svx_channel_registry::get("probe").fifo.num() != peek_one))
      $fatal(1,"mailbox effect did not occur in caller region started=%d depth=%d", started, svx_channel_registry::get("probe").fifo.num());
    // No assumption about two competing branches in the same queue: after
    // two turns the child's single zero delay must already have completed.
    if ($test$plusargs("ZERO")) begin
      #0;
      $display("PREFIX_AFTER_TWO_DELTAS %0d/%0d", started, finished);
      if (finished != 1) $fatal(1,"zero delay missed both program-region turns");
    end
    $display("PREFIX_BEFORE_DISABLE %0d/%0d", started, finished);
    if ($test$plusargs("KILL")) disable fork;
    #2ns;
    $display("PREFIX_DONE %0d/%0d", started, finished);
    if (started != 1 || finished != (!$test$plusargs("KILL") || $test$plusargs("ZERO"))) $fatal(1,"prefix or completion mismatch");
    svx_shutdown();
    $finish;
  end
endprogram
