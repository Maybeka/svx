module root_route_tb;
  timeunit 1ns; timeprecision 1ps;
  import svx_pkg::*;
  class FieldOwner;
    int first = 3;
    int second = 10;
  endclass
  initial begin
    automatic int first = 3, second = 10, previous = -1, total = 1;
    int result;
    int words[$] = '{1, 2, 3};
    string label = "tag";
    real voltage = 1.0;
    svx_dispatchable published;
    root_route_pkg::Driver driver, peer;
    root_route_pkg::InheritedDriver inherited_driver;
    FieldOwner owner, retained;
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_root_route_entry");
    svx_start("root-route.prepare");
    svx_require_published_object("root-route-driver", published);
    if (!$cast(driver, published)) $fatal(1, "wrong root-route receiver");
    svx_require_published_object("root-route-inherited", published);
    if (!$cast(inherited_driver, published)) $fatal(1, "wrong inherited receiver");
    if ($test$plusargs("PURE_BASE")) begin
      first = -1;
      result = driver.relay(first);
      $fatal(1, "pure virtual base call was not rejected");
    end
    if ($test$plusargs("ROOT_CYCLE")) begin
      result = driver.root_cycle(first);
      $fatal(1, "recursive root callback was not rejected");
    end
    first = 0;
    driver.probe(first);
    driver.probe_call(first);
    driver.probe_0(first);
    if (first != 66) $fatal(1, "suffix-like method names collided or routed incorrectly");
    first = 3;
    result = driver.relay(first);
    if (result != 13 || first != 13) $fatal(1, "pure source function could not forward its original ref");
    $display("ROOT_ROUTE_PURE_FUNCTION_AND_NAMES_PASS");
    first = 3; second = 10;
    driver.aliases(first, second);
    if (first != 5 || second != 11) $fatal(1, "equivalent native typedef roots could not be reordered");
    first = 3; second = 10;
    result = driver.apply(first, second, 5, 0, previous, total);
    if (result != 812 || first != 9 || second != 12 || previous != 3 || total != 21)
      $fatal(1, "ordinary root forwarding failed: %0d %0d %0d %0d %0d", result, first, second, previous, total);
    first = 3; second = 10; total = 1;
    result = driver.apply(first, second, 5, 1, previous, total);
    if (result != 1505 || first != 6 || second != 15 || previous != 10 || total != 21)
      $fatal(1, "reordered roots failed");
    first = 3; second = 70; total = 1;
    result = driver.apply(first, second, 5, 2, previous, total);
    if (result != 1010 || first != 11 || second != 70 || previous != 3 || total != 21)
      $fatal(1, "repeated root alias failed");
    first = 3; total = 1;
    result = driver.apply(first, first, 5, 0, previous, total);
    if (result != 1010 || first != 11 || previous != 3 || total != 21)
      $fatal(1, "original root aliases failed");
    $display("ROOT_ROUTE_FUNCTION_PASS");
    first = 3; second = 10; total = 1; driver.saved_first = 30;
    result = driver.apply(first, second, 5, 4, previous, total);
    if (result != 3512 || first != 4 || second != 12 || previous != 30 ||
        total != 48 || driver.saved_first != 35)
      $fatal(1, "Python member and original root mixed ref forwarding failed");
    second = 10; total = 1; driver.saved_first = 30;
    result = driver.apply(driver.saved_first, second, 5, 4, previous, total);
    if (result != 3512 || second != 12 || previous != 30 || total != 48 ||
        driver.saved_first != 36)
      $fatal(1, "root/member paths to the same actual lost their alias identity");
    first = 3; second = 10; total = 1; driver.saved_first = 30;
    result = driver.apply(first, second, 5, 5, previous, total);
    if (result != 3737 || first != 4 || second != 10 || previous != 30 ||
        total != 75 || driver.saved_first != 37)
      $fatal(1, "Python repeated member actual did not retain native alias identity");
    $display("ROOT_ROUTE_PYTHON_MEMBER_FUNCTION_PASS");
    first = 3; second = 10; total = 1;
    result = driver.apply(first, second, 5, 7, previous, total);
    if (result != 511 || first != 6 || second != 11 || previous != 3 || total != 1)
      $fatal(1, "cross-method ref forwarding with different parameter names failed");
    first = 3; second = 10; total = 1;
    result = driver.apply(first, second, 5, 8, previous, total);
    if (result != 320 || first != 4 || second != 20 || previous != 3 || total != 1)
      $fatal(1, "cross-method ref forwarding with fewer target refs failed");
    $display("ROOT_ROUTE_CROSS_METHOD_FUNCTION_PASS");
    first = 3; second = 10; total = 1;
    result = driver.typed(first, label, second, voltage, previous, total);
    if (result != 1105 || first != 5 || second != 11 || label != "tag-sv" ||
        voltage != 1.5 || previous != 10 || total != 17)
      $fatal(1, "mixed native root types or their permutation failed");
    first = 5;
    result = driver.edit_queue(words, first);
    if (result != 3 || words.size() != 4 || words[0] != 5 || words[1] != 1 ||
        words[2] != 2 || words[3] != 3 || first != 3)
      $fatal(1, "native queue root was copied or not editable after super");
    peer = driver;
    driver.clear(peer);
    if (peer != null) $fatal(1, "native handle root was not cleared by super");
    $display("ROOT_ROUTE_TYPES_PASS");
    first = 3; second = 10; total = 1;
    driver.phase = 0;
    fork
      driver.timed(first, second, 5, 0, previous, total);
      begin
        wait(driver.phase == 1);
        if (first != 8) $fatal(1, "native task modified a copy instead of original root");
        first = 40;
      end
    join
    if (first != 42 || second != 12 || previous != 3 || total != 54 || driver.tails != 1)
      $fatal(1, "timed original root/reentry failed: %0d %0d %0d %0d", first, second, previous, total);
    $display("ROOT_ROUTE_TASK_PASS");
    owner = new();
    retained = owner;
    total = 1; driver.phase = 0;
    fork
      driver.timed(owner.first, owner.second, 5, 0, previous, total);
      begin
        wait(driver.phase == 1);
        if (owner.first != 8) $fatal(1, "member actual did not update original object");
        owner = new();
        retained.first = 40;
      end
    join
    if (retained.first != 42 || retained.second != 12 || owner.first != 3 ||
        owner.second != 10 || previous != 3 || total != 54 || driver.tails != 2)
      $fatal(1, "member ref followed a replaced object handle instead of its original slot");
    owner = retained;
    retained = null;
    total = 1; driver.phase = 0;
    fork
      driver.timed(owner.first, owner.second, 5, 0, previous, total);
      begin
        wait(driver.phase == 1);
        owner = null;
      end
    join
    if (previous != 42 || total != 63 || driver.tails != 3)
      $fatal(1, "member ref lost its owner while the original handle was released");
    $display("ROOT_ROUTE_MEMBER_ACTUAL_PASS");
    first = 3; second = 10; total = 1;
    driver.saved_first = 30; driver.saved_second = 40; driver.phase = 0;
    fork
      driver.timed(first, second, 5, 4, previous, total);
      begin
        wait(driver.phase == 1);
        if (driver.saved_first != 35) $fatal(1, "Python field ref was copied");
        driver.saved_first = 40;
      end
    join
    if (first != 4 || second != 10 || previous != 30 || total != 84 ||
        driver.saved_first != 41 || driver.saved_second != 42 || driver.tails != 4)
      $fatal(1, "Python field refs did not stay live across native task delay");
    $display("ROOT_ROUTE_PYTHON_MEMBER_TASK_PASS");
    first = 3; second = 10; total = 1;
    driver.saved_first = 30; driver.saved_second = 40; driver.phase = 0;
    fork
      begin : field_caller
        driver.timed(first, second, 5, 6, previous, total);
      end
      begin
        wait(driver.phase == 1);
        #1ns;
        disable field_caller;
      end
    join
    #0;
    svx_start("root-route.check");
    if (first != 3 || second != 10 || total != 1 || driver.saved_first != 35 ||
        driver.saved_second != 40 || driver.tails != 4)
      $fatal(1, "cancelled Python member ref copied out or executed a native tail");
    $display("ROOT_ROUTE_PYTHON_MEMBER_CANCEL_PASS");
    words = '{3, 10, 70};
    total = 1; driver.phase = 0;
    fork
      driver.timed(words[0], words[1], 5, 0, previous, total);
      begin
        wait(driver.phase == 1);
        if (words[0] != 8) $fatal(1, "queue element root was not live");
        words.push_front(99);
        words.delete(1);
      end
    join
    if (words.size() != 3 || words[0] != 99 || words[1] != 12 || words[2] != 70 ||
        previous != 3 || total != 22 || driver.tails != 5)
      $fatal(1, "deleted original ref roots were rebound to queue indices");
    $display("ROOT_ROUTE_DELETED_ACTUAL_PASS");
    first = 3; second = 10; total = 1; driver.phase = 0;
    fork
      driver.timed(first, second, 5, 7, previous, total);
      begin
        wait(driver.phase == 1);
        if (second != 15) $fatal(1, "cross-method task copied the original ref");
        second = 40;
      end
    join
    if (first != 4 || second != 41 || previous != 3 || total != 1 || driver.tails != 6)
      $fatal(1, "cross-method task lost the native ref across delay");
    first = 3; second = 10; total = 1;
    driver.timed(first, second, 5, 8, previous, total);
    if (first != 6 || second != 15 || previous != 10 || total != 21 || driver.tails != 6)
      $fatal(1, "task callback could not forward refs into a native function");
    $display("ROOT_ROUTE_CROSS_METHOD_TASK_PASS");
    first = 3; second = 10; previous = -1; total = 1; driver.phase = 0;
    fork
      begin : cross_method_caller
        driver.timed(first, second, 5, 9, previous, total);
      end
      begin
        wait(driver.phase == 1);
        #0;
        disable cross_method_caller;
      end
    join
    #0;
    svx_start("root-route.check");
    if (first != 3 || second != 15 || previous != -1 || total != 1 || driver.tails != 6)
      $fatal(1, "cross-method cancellation copied out or executed a native tail");
    $display("ROOT_ROUTE_CROSS_METHOD_CANCEL_PASS");
    first = 3;
    driver.relay_task(first);
    if (first != 7 || driver.tails != 7)
      $fatal(1, "pure source task could not forward its original ref");
    $display("ROOT_ROUTE_PURE_TASK_PASS");
    first = -1; driver.phase = 0;
    fork
      begin : pure_caller
        driver.relay_task(first);
      end
      begin
        wait(driver.phase == 1);
        #0;
        disable pure_caller;
      end
    join
    #0;
    svx_start("root-route.check");
    if (first != 1 || driver.tails != 7)
      $fatal(1, "pure source task cancellation lost writes or ran a native tail");
    $display("ROOT_ROUTE_PURE_CANCEL_PASS");
    first = 5; previous = -1; total = 1;
    result = inherited_driver.route(first, 0, previous, total);
    if (first != 10 || result != 909 || previous != 5 || total != 19)
      $fatal(1, "derived callback could not forward roots into inherited function");
    first = 5; previous = -1; total = 1; inherited_driver.saved_first = 30;
    result = inherited_driver.route(first, 1, previous, total);
    if (first != 6 || result != 40 || previous != 5 || total != 1 || inherited_driver.saved_first != 40)
      $fatal(1, "inherited member could not bind to inherited method ref");
    first = 5; previous = -1; total = 1; inherited_driver.child_value = 20;
    result = inherited_driver.route(first, 2, previous, total);
    if (first != 6 || result != 30 || previous != 5 || total != 1 || inherited_driver.child_value != 30)
      $fatal(1, "derived-only member could not bind to inherited method ref");
    first = 5; previous = -1; total = 1;
    result = inherited_driver.route(first, 3, previous, total);
    if (first != 106 || result != 105 || previous != 5 || total != 1)
      $fatal(1, "method lookup did not retain the derived implementation");
    first = 5; previous = -1; total = 1;
    result = inherited_driver.route(first, 4, previous, total);
    if (first != 7 || result != 6 || previous != 5 || total != 1)
      $fatal(1, "explicit root implementation was replaced by a visible override");
    first = 5; previous = -1; total = 1;
    result = inherited_driver.route(first, 5, previous, total);
    if (first != 56 || result != 55 || previous != 5 || total != 1)
      $fatal(1, "same-named middle ancestor implementation was not selected");
    $display("ROOT_ROUTE_QUALIFIED_ANCESTORS_PASS");
    inherited_driver.child_value = 20;
    inherited_driver.child_words = '{40, 50};
    inherited_driver.inherited_fields(first);
    if (first != 30 || inherited_driver.child_value != 30 ||
        inherited_driver.child_words[0] != 40 || inherited_driver.child_words[1] != 60)
      $fatal(1, "inherited callback cannot forward a derived-only field");
    $display("ROOT_ROUTE_INHERITED_CALLBACK_FIELDS_PASS");
    inherited_driver.phase = 0;
    inherited_driver.tails = 0;
    fork
      inherited_driver.inherited_fields_task(first);
      begin
        wait(inherited_driver.phase == 1);
        if (inherited_driver.child_words[1] != 62)
          $fatal(1, "inherited task callback modified a copied field");
        inherited_driver.child_words[1] = 70;
      end
    join
    if (first != 71 || inherited_driver.child_words[1] != 71 || inherited_driver.tails != 1)
      $fatal(1, "inherited task callback lost external field writes");
    inherited_driver.phase = 0;
    fork
      begin : inherited_field_caller
        inherited_driver.inherited_fields_task(first);
      end
      begin
        wait(inherited_driver.phase == 1);
        #0;
        disable inherited_field_caller;
      end
    join
    #0;
    if (first != 71 || inherited_driver.child_words[1] != 73 || inherited_driver.tails != 1 ||
        _svx__ref_slot_store::slots.num() != 0)
      $fatal(1, "cancelled inherited field callback copied back, ran a tail, or leaked a slot");
    svx_start("root-route.check-inherited-fields");
    inherited_driver.tails = 0;
    $display("ROOT_ROUTE_INHERITED_CALLBACK_TASK_FIELDS_PASS");
    $display("ROOT_ROUTE_LINEAGE_FUNCTION_PASS");
    for (int mode = 0; mode < 3; mode++) begin
      first = 5; inherited_driver.child_value = 20;
      inherited_driver.saved_first = 30; inherited_driver.phase = 0;
      fork
        inherited_driver.route_task(first, mode);
        begin
          wait(inherited_driver.phase == 1);
          case (mode)
            0: begin
              if (first != 7) $fatal(1, "inherited task root was copied");
              first = 40;
            end
            1: begin
              if (inherited_driver.child_value != 22) $fatal(1, "derived-only member was copied");
              inherited_driver.child_value = 40;
            end
            2: begin
              if (inherited_driver.saved_first != 32) $fatal(1, "inherited member was copied");
              inherited_driver.saved_first = 40;
            end
          endcase
        end
      join
      if (inherited_driver.tails != mode + 1 || first != (mode == 0 ? 42 : 6) ||
          inherited_driver.child_value != (mode == 1 ? 41 : 20) ||
          inherited_driver.saved_first != (mode == 2 ? 41 : 30))
        $fatal(1, "lineage task did not retain the original field/root actual");
    end
    $display("ROOT_ROUTE_LINEAGE_TASK_PASS");
    first = 5; inherited_driver.child_value = 20; inherited_driver.phase = 0;
    fork
      begin : inherited_caller
        inherited_driver.route_task(first, 3);
      end
      begin
        wait(inherited_driver.phase == 1);
        #0;
        disable inherited_caller;
      end
    join
    #0;
    svx_start("root-route.check-inherited");
    if (first != 5 || inherited_driver.child_value != 22 || inherited_driver.tails != 3)
      $fatal(1, "lineage cancellation lost prior writes or executed a tail");
    driver.phase = 0;
    first = 3; second = 10; total = 1;
    fork
      begin : caller
        driver.timed(first, second, 5, 3, previous, total);
      end
      begin
        wait(driver.phase == 1);
        #1ns;
        disable caller;
      end
    join
    #0;
    svx_start("root-route.check");
    if (first != 8 || second != 10 || total != 1 || driver.tails != 7)
      $fatal(1, "root cancellation copied out or ran native tail");
    svx_shutdown();
    $display("ROOT_ROUTE_PASS");
    $finish;
  end
endmodule
