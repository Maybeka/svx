module ref_export_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_export_if first_bus(), second_bus();
  initial begin
    automatic int actual = 3;
    automatic int previous = -1, total = 100;
    automatic ref_export_pkg::packet_t packet = '{count: 2, values: '{5, 6}};
    ref_export_pkg::packet_t packets[$];
    automatic int words[$] = '{1, 2, 3};
    automatic int fixed_words[2] = '{5, 6};
    int borrowed_rows[1][$];
    automatic logic [7:0] flags = 8'b10xz0011;
    automatic int keyed[string] = '{"keep": 4, "remove": 8};
    automatic ref_export_pkg::state_t state = ref_export_pkg::STATE_IDLE;
    automatic bit signed [15:0] signed_word = -2;
    automatic ref_export_pkg::packed_t packed_packet = '0;
    automatic string label = "sv";
    automatic real voltage = 1.25;
    svx_dispatchable object;
    ref_export_pkg::Driver driver;
    ref_export_pkg::Driver handle_actual, handle_replacement;
    ref_export_pkg::Driver handle_targets[$];
    ref_export_pkg::Driver handle_fixeds[2], handle_dynamics[], handle_keyed[string];
    virtual ref_export_if first_vif, second_vif;
    virtual ref_export_if vif_targets[$];
    int registered_before;
    string cycle_case;
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_export_entry");
    svx_start("ref_export.prepare");
    svx_require_published_object("ref-driver", object);
    if (!$cast(driver, object)) $fatal(1, "wrong published driver type");
    if ($value$plusargs("REF_CYCLE=%s", cycle_case)) begin
      case (cycle_case)
        "direct": driver.cycle(actual);
        "mixed": driver.mixed_cycle(actual);
        default: $fatal(1, "unknown Ref cycle case");
      endcase
      $fatal(1, "Ref cycle was not rejected");
    end
    total = 10;
    if (driver.directions(actual, previous, total) != 13 ||
        actual != 3 || previous != 3 || total != 13)
      $fatal(1, "typed non-Ref function direction contract failed");
    total = 100;
    borrowed_rows[0] = '{1, 2};
    driver.borrow_queue(borrowed_rows);
    if (driver.const_borrow_queue(borrowed_rows) != 3 ||
        borrowed_rows[0].size() != 3 || borrowed_rows[0][0] != 7 ||
        borrowed_rows[0][1] != 8 || borrowed_rows[0][2] != 2)
      $fatal(1, "borrowed callback aggregate operations or const permissions failed");
    $display("REF_EXPORT_BORROWED_AGGREGATE_PASS");
    driver.update(actual);
    if (actual != 4 || driver.peek(actual) != 5) $fatal(1, "generated ref function failed");
    if (driver.mixed(3, actual, previous, total) != 7 || actual != 7 || previous != 4 || total != 107)
      $fatal(1, "mixed directions failed");
    driver.aggregate(packet, words);
    if (packet.count != 4 || packet.values[0] != 7 || packet.values[1] != 20 ||
        words.size() != 4 || words[0] != 4 || words[1] != 2 || words[2] != 3 ||
        words[3] != 9 || driver.read_packet(packet) != 4)
      $fatal(1, "aggregate Ref failed");
    $display("REF_EXPORT_AGGREGATE_PASS");
    driver.typed_values(flags, keyed);
    if (flags !== 8'bzx101001 || keyed.num() != 2 || keyed["keep"] != 7 ||
        keyed["new"] != 12 || keyed.exists("remove"))
      $fatal(1, "typed Ref value or associative mutation failed");
    $display("REF_EXPORT_TYPED_VALUES_PASS");
    driver.enum_packed(state, signed_word, packed_packet);
    if (state != ref_export_pkg::STATE_BUSY || signed_word != -7 ||
        packed_packet.data !== 4'b1xz0 || packed_packet.valid != 1)
      $fatal(1, "enum/signed/packed Ref changes failed");
    $display("REF_EXPORT_ENUM_PACKED_PASS");
    driver.scalar_values(label, voltage);
    if (label != "sv-python" || voltage != 1.5) $fatal(1, "string/real Ref mutation failed");
    handle_actual = new();
    handle_replacement = new();
    driver.handles(handle_actual, handle_replacement);
    if (handle_actual != handle_replacement) $fatal(1, "Ref handle replacement did not reach SV");
    handle_actual = driver;
    driver.alias_handles(handle_actual, handle_actual, handle_replacement);
    if (handle_actual != handle_replacement) $fatal(1, "Ref handle aliases did not share a slot");
    if (driver.observe_handle(handle_actual) != 1 || handle_actual != handle_replacement ||
        handle_replacement.count != 1) $fatal(1, "const Ref handle froze its referent or changed the slot");
    driver.clear_handle(handle_actual);
    if (handle_actual != null) $fatal(1, "Ref null handle did not reach SV");
    handle_targets = '{driver, driver};
    driver.handle_queue(handle_targets, handle_replacement);
    if (handle_targets.size() != 3 || handle_targets[0] != handle_replacement ||
        handle_targets[1] != null || handle_targets[2] != handle_replacement ||
        driver.read_handles(handle_targets) != 3)
      $fatal(1, "Ref handle queue local mutation or const read failed");
    handle_fixeds = '{driver, driver};
    handle_dynamics = new[1];
    handle_dynamics[0] = driver;
    handle_keyed = '{"keep": driver, "remove": driver};
    driver.handle_shapes(handle_fixeds, handle_dynamics, handle_keyed, handle_replacement);
    if (handle_fixeds[0] != handle_replacement || handle_fixeds[1] != null ||
        handle_dynamics.size() != 2 || handle_dynamics[0] != handle_replacement ||
        handle_dynamics[1] != handle_replacement || handle_keyed.num() != 2 ||
        handle_keyed["keep"] != handle_replacement || handle_keyed["new"] != null ||
        handle_keyed.exists("remove"))
      $fatal(1, "Ref fixed/dynamic/associative handle changes failed");
    $display("REF_EXPORT_HANDLE_PASS");
    first_vif = first_bus;
    second_vif = second_bus;
    driver.swap_vifs(first_vif, second_vif);
    if (first_vif != second_bus || second_vif != first_bus) $fatal(1, "VIF Ref swap failed");
    driver.clear_vif(first_vif);
    if (first_vif != null || second_vif != first_bus) $fatal(1, "VIF Ref clear changed another slot");
    driver.assign_vif(first_vif, second_vif);
    if (first_vif != first_bus) $fatal(1, "VIF Input value did not initialize the Ref target");
    if (driver.observe_vif(first_vif) != 1 || first_bus.ready !== 1'b1)
      $fatal(1, "const Ref VIF froze its referent");
    vif_targets = '{first_bus, second_bus};
    driver.vif_queue(vif_targets, first_vif);
    if (vif_targets.size() != 3 || vif_targets[0] != first_bus ||
        vif_targets[1] != null || vif_targets[2] != second_bus || driver.read_vifs(vif_targets) != 3)
      $fatal(1, "VIF Ref queue mutation or const read failed");
    $display("REF_EXPORT_VIF_PASS");
    registered_before = svx_inheritance_registry::objects.num();
    driver.nested(driver.count);
    if (driver.count != 12) $fatal(1, "nested callbacks lost the shared Ref actual");
    if (svx_inheritance_registry::objects.num() != registered_before + 1)
      $fatal(1, "failed Ref callback construction left a paired SV target registered");
    $display("REF_EXPORT_NESTED_CALLBACK_PASS");
    fork
      driver.timed(actual);
      begin #1; if (actual != 9) $fatal(1, "Ref write not immediate"); actual = 41; end
    join
    if (actual != 42 || $time != 2) $fatal(1, "generated ref task failed");
    total = 10;
    previous = -1;
    fork
      driver.directions_timed(3, previous, total);
      begin
        #1;
        if (previous != -1 || total != 10)
          $fatal(1, "non-Ref formals leaked before copyout");
        total = 1000;
      end
    join
    if (previous != 3 || total != 18)
      $fatal(1, "typed non-Ref task direction contract failed");
    $display("REF_EXPORT_CHECKED_VALUE_DIRECTIONS_PASS");
    fork
      driver.fixed_borrow(fixed_words);
      begin
        #1;
        if (fixed_words[0] != 5) $fatal(1, "fixed borrow changed before SV write");
        fixed_words.reverse();
        fixed_words = '{41, 99};
      end
    join
    if (fixed_words[0] != 42 || fixed_words[1] != 99)
      $fatal(1, "fixed slot borrow did not observe live SV reassignment");
    $display("REF_EXPORT_FIXED_SLOT_BORROW_PASS");
    fixed_words = '{5, 6};
    fork
      begin : cancel_fixed
        driver.fixed_cancelled(fixed_words);
      end
      begin #1; disable cancel_fixed; end
    join
    if (fixed_words[0] != 5 || fixed_words[1] != 6)
      $fatal(1, "disabled fixed element borrow changed its SV array");
    svx_start("ref_export.check_fixed_cancel");
    $display("REF_EXPORT_FIXED_BORROW_DISABLE_PASS");
    driver.rows[0] = '{1, 2};
    fork
      driver.projected_borrow(actual);
      begin
        #1;
        if (driver.samples[0] != 7) $fatal(1, "projected borrow write was not live");
        driver.samples.reverse();
        driver.samples = '{41, 99};
      end
    join
    if (driver.samples[0] != 42 || driver.samples[1] != 99 || actual != 43)
      $fatal(1, "projected fixed field borrow lost its SV slot or callback root");
    if (driver.rows[0].size() != 3 || driver.rows[0][0] != 7 ||
        driver.rows[0][1] != 8 || driver.rows[0][2] != 2)
      $fatal(1, "borrowed queue structural operations or pop response failed");
    svx_start("ref_export.check_field_pop_reply");
    driver.samples = '{5, 6};
    fork
      begin : cancel_projected
        driver.projected_cancelled(actual);
      end
      begin #1; disable cancel_projected; end
    join
    if (driver.samples[0] != 7 || driver.samples[1] != 6)
      $fatal(1, "disabled projected field borrow wrote after cancellation");
    svx_start("ref_export.check_projected_cancel");
    $display("REF_EXPORT_PROJECTED_FIELD_BORROW_PASS");
    fork
      driver.timed(words[1]);
      begin
        #1;
        words.push_front(5);
        if (words[2] != 9) $fatal(1, "selected queue element did not move");
        words[2] = 41;
      end
    join
    if (words.size() != 5 || words[1] != 4 || words[2] != 42)
      $fatal(1, "Ref changed identity after queue insertion");
    fork
      driver.detached(words[2]);
      begin #1; words.delete(2); end
    join
    if (words.size() != 4 || words[2] != 3)
      $fatal(1, "detached Ref modified replacement element");
    $display("REF_EXPORT_ELEMENT_IDENTITY_PASS");
    fork
      begin : cancel_target
        driver.cancelled(actual);
      end
      begin #1; disable cancel_target; end
    join
    if (actual != 9) $fatal(1, "cancelled Ref write lost");
    svx_start("ref_export.check_cancel");
    $display("REF_EXPORT_DISABLE_CLEANUP_PASS");
    svx_start("ref_export.check_kill");
    $display("REF_EXPORT_KILL_CLEANUP_PASS");
    svx_start("ref_export.check_nested_kill");
    $display("REF_EXPORT_NESTED_KILL_PASS");
    packets = '{'{count: 2, values: '{5, 6}}, '{count: 4, values: '{7, 8}}};
    handle_replacement.count = 0;
    handle_targets = '{handle_replacement, handle_replacement, null};
    fork
      driver.iterate_values(packets, handle_targets);
      begin
        #1;
        if (handle_replacement.count != 2)
          $fatal(1, "iterated duplicate handles did not reach the same referent");
        packets[0].count = 12;
        packets[1].values[1] = 80;
        packets.push_front('{count: 99, values: '{0, 0}});
        packets.delete(2);
        handle_targets = '{null, handle_replacement, handle_replacement};
        handle_replacement.count += 10;
      end
    join
    if (handle_replacement.count != 12 || handle_targets[0] != null ||
        handle_targets[1] != handle_replacement || handle_targets[2] != handle_replacement)
      $fatal(1, "readonly iteration replaced a handle slot or lost referent identity");
    $display("REF_EXPORT_CONTAINER_ITERATION_PASS");
    svx_shutdown();
    $display("REF_EXPORT_END_TO_END_PASS");
    $finish;
  end
endmodule
