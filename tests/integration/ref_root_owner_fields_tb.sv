module ref_root_owner_fields_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  ref_root_owner_fields_pkg::Owner owner;
  int count;
  int counts[$];

  task automatic normal();
    count = 7;
    owner.values = '{10, 20, 30};
    owner.ready = 0;
    fork
      owner.host_work(count, 0);
      begin
        wait (owner.ready);
        if (count != 8) $fatal(1, "root Ref write was not immediately visible");
        count = 99;
        owner.values[0] = 77;
      end
    join
    if (count != 102 || owner.values.size() != 3 || owner.values[0] != 77 ||
        owner.values[1] != 22 || owner.values[2] != 30)
      $fatal(1, "root Ref and stable member slot interfered");
  endtask

  initial begin
    svx_dispatchable object;
    svx_init();
    svx_load("tests.integration.ref_root_owner_fields_entry");
    svx_start("root-owner.prepare");
    svx_require_published_object("root-owner", object);
    if (!$cast(owner, object)) $fatal(1, "published owner has wrong type");
    normal();
    owner.values = '{10, 20, 30};
    owner.ready = 0;
    count = 7;
    fork
      begin : cancelled
        owner.host_work(count, 1);
      end
      begin
        wait (owner.ready);
        #1ns;
        disable cancelled;
      end
    join
    #0;
    if (count != 8 || owner.values.size() != 3 || owner.values[0] != 10 ||
        owner.values[1] != 20 || owner.values[2] != 30)
      $fatal(1, "cancel changed root or member slot");
    normal();
    owner.values = '{10, 20, 30};
    owner.ready = 0;
    counts = '{5, 7, 9};
    fork
      owner.host_queue(counts);
      begin
        wait (owner.ready);
        if (counts[1] != 8) $fatal(1, "root element write was not immediately visible");
        counts[1] = 99;
        counts[0] = 66;
        owner.values[0] = 77;
      end
    join
    if (counts.size() != 3 || counts[0] != 66 || counts[1] != 102 || counts[2] != 9 ||
        owner.values.size() != 3 || owner.values[0] != 77 || owner.values[1] != 22 ||
        owner.values[2] != 30)
      $fatal(1, "root/member nested element leases lost stable slot writes");
    #0;
    if (_svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "root/member Ref service was retained");
    svx_start("root-owner.check");
    $display("REF_ROOT_OWNER_FIELDS_PASS");
    svx_shutdown();
    $finish;
  end
endmodule
