module ref_service_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;

  bit ready;
  bit busy;
  longint unsigned expected_context;
  int expected_index;
  process holder_process;
  int values[$] = '{10,20,30};
  _svx__ref_service_endpoint endpoint;
  _svx__ref_service_leases leases = new();

  task automatic check_completion();
    _svx__ref_service_request request;
    bit ok;
    chandle response;
    string error;
    byte unsigned sent[$] = '{8'h00, 8'h80, 8'hff};
    byte unsigned received[$];
    chandle expected;
    repeat (1000) begin
      request = new();
      request._svx__respond(0, null, "already completed");
      request._svx__wait(ok, response, error);
      if (ok || response != null || error != "already completed")
        $fatal(1, "Ref completion published before wait was lost");
    end
    expected = svx_payload_from_byte_queue(sent, "", "", "");
    request = new();
    request._svx__respond(1, expected, "");
    request._svx__wait(ok, response, error);
    if (!ok || response != expected || error != "") $fatal(1, "Ref completion lost payload ownership");
    svx_payload_to_byte_queue(response, received);
    if (received != sent) $fatal(1, "Ref completion changed payload bytes");
    svx_payload_destroy(response);
    request = new();
    fork
      request._svx__wait(ok, response, error);
      begin
        #1ps;
        request._svx__respond(1, null, "completed after wait");
      end
    join
    if (!ok || response != null || error != "completed after wait")
      $fatal(1, "Ref completion failed to wake its waiter");
    if ($test$plusargs("DOUBLE_REPLY"))
      request._svx__respond(1, null, "duplicate");
    $display("REF_SERVICE_COMPLETION_PASS");
  endtask

  task automatic hold(ref int value, input _svx__ref_service_endpoint service);
    _svx__ref_service_request request;
    bit stop;
    int process_index;
    longint unsigned context_id;
    service._svx__activate();
    holder_process = process::self();
    context_id = svx_inheritance_context_id(process_index);
    if (context_id != expected_context || process_index != expected_index)
      $fatal(1, "service worker did not inherit caller context");
    ready = 1;
    forever begin
      service._svx__next(request, stop);
      if (stop) return;
      case (request.operation.code)
        0: begin
          value++;
          service._svx__complete(1, null, "");
        end
        99: begin
          busy = 1;
          #10ns;
          value = 1000;
          service._svx__complete(1, null, "");
        end
        default: service._svx__complete(0, null, "test operation rejected");
      endcase
    end
  endtask

  initial begin
    check_completion();
    svx_callback_contexts::process_indices[process::self()] = 73;
    expected_context = svx_inheritance_context_id(expected_index);
    endpoint = new();
    fork
      hold(values[1], endpoint);
      begin
        svx_field_operation operation = new();
        bit ok;
        chandle response;
        string error;
        longint unsigned identity;
        longint unsigned resolved_id;
        _svx__ref_service_endpoint resolved;
        string bad_slots[4] = '{"_svx__lease:0", "_svx__lease:-1", "_svx__lease:1junk", "words"};
        wait (ready);
        identity = leases._svx__register(endpoint);
        if (!leases._svx__resolve($sformatf("_svx__lease:%0d", identity), resolved_id, resolved, error) ||
            resolved_id != identity || resolved != endpoint) $fatal(1, "lease resolve failed");
        foreach (bad_slots[i]) begin
          if (leases._svx__resolve(bad_slots[i], resolved_id, resolved, error))
            $fatal(1, "malformed lease selector accepted: %s", bad_slots[i]);
        end
        leases._svx__release(0, ok, error);
        if (ok || leases._svx__size() != 1) $fatal(1, "unknown release damaged registry");
        values.push_front(99);
        endpoint._svx__call(operation, ok, response, error);
        if (!ok || values[2] != 21) $fatal(1, "service missed selected slot: %s", error);
        values.delete(2);
        endpoint._svx__call(operation, ok, response, error);
        if (!ok || values[2] != 30) $fatal(1, "service lost detached slot: %s", error);
        operation.code = 255;
        endpoint._svx__call(operation, ok, response, error);
        if (ok || error != "test operation rejected") $fatal(1, "service lost error reply");
        leases._svx__release(identity, ok, error);
        if (!ok || endpoint._svx__is_open()) $fatal(1, "service failed to close");
        if (leases._svx__size() != 0 ||
            leases._svx__resolve($sformatf("_svx__lease:%0d", identity), resolved_id, resolved, error))
          $fatal(1, "released lease remained addressable");
        leases._svx__release(identity, ok, error);
        if (ok) $fatal(1, "duplicate lease release accepted");
        endpoint._svx__call(operation, ok, response, error);
        if (ok || error != "SVX Ref service has closed") $fatal(1, "closed service accepted operation");
        endpoint._svx__close(ok, error);
        if (!ok) $fatal(1, "close not idempotent");
      end
    join
    if (svx_callback_contexts::inherited.exists(holder_process) ||
        svx_callback_contexts::process_indices.exists(holder_process))
      $fatal(1, "normal close leaked worker context");

    ready = 0;
    endpoint = new();
    fork
      begin : holding
        hold(values[1], endpoint);
      end
      begin
        svx_field_operation operation = new();
        bit ok;
        chandle response;
        string error;
        operation.code = 99;
        wait (ready);
        endpoint._svx__call(operation, ok, response, error);
        if (ok || error != "test holder cancelled") $fatal(1, "active caller did not wake after cancellation");
      end
      begin
        svx_field_operation operation = new();
        bit ok;
        chandle response;
        string error;
        wait (busy);
        endpoint._svx__call(operation, ok, response, error);
        if (ok || error != "test holder cancelled") $fatal(1, "queued caller did not wake after cancellation");
      end
      begin
        wait (busy);
        #1ns;
        disable holding;
        endpoint._svx__invalidate("test holder cancelled");
      end
    join
    if (svx_callback_contexts::inherited.exists(holder_process) ||
        svx_callback_contexts::process_indices.exists(holder_process))
      $fatal(1, "cancellation leaked worker context");
    if (values[1] != 10 || endpoint._svx__is_open()) $fatal(1, "cancelled service survived");
    ready = 0;
    endpoint = new();
    fork
      begin
        process caller;
        caller = process::self();
        svx_callback_contexts::inherited[caller] = 999;
        svx_callback_contexts::process_indices[caller] = 88;
        hold(values[1], endpoint);
        if (svx_callback_contexts::inherited[caller] != 999 ||
            svx_callback_contexts::process_indices[caller] != 88)
          $fatal(1, "service failed to restore an existing worker context");
        svx_callback_contexts::inherited.delete(caller);
        svx_callback_contexts::process_indices.delete(caller);
      end
      begin
        bit ok;
        string error;
        longint unsigned identity;
        wait (ready);
        identity = leases._svx__register(endpoint);
        if (identity <= 1) $fatal(1, "released lease identity was reused");
        leases._svx__drain(ok, error);
        if (!ok) $fatal(1, "service close failed during context restoration");
        if (leases._svx__size() != 0) $fatal(1, "lease drain left endpoints alive");
      end
    join
    $display("REF_SERVICE_CHANNEL_PASS");
    $finish;
  end
  initial begin
    #20ns;
    $fatal(1, "service watchdog");
  end
endmodule
