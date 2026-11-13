module ref_packed_containers_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  bit [12:5] high[$] = '{8'hA5};
  bit [7:0] normal[$] = '{8'h33};
  bit [-2:-5] dynamic_values[];
  bit [2:5] fixed_values[2] = '{1,2};
  bit [5:4][2:5] keyed[string];
  bit [12:5] nested[2][$];
  logic [-1:-8] four_state[$] = '{8'b10xz0011};
  initial begin
    svx_dispatchable object;
    ref_packed_containers_pkg::Driver driver;
    dynamic_values = new[1];
    dynamic_values[0] = 3;
    keyed["keep"] = 0;
    nested[0] = '{8'h10};
    nested[1] = '{8'h20};
    svx_init();
    svx_exports_pkg::initialize();
    svx_load("tests.integration.ref_packed_containers_entry");
    svx_start("ref_packed_containers.prepare");
    svx_require_published_object("packed-container-driver", object);
    if (!$cast(driver, object)) $fatal(1, "published packed driver has wrong native type");
    driver.update(high, normal, dynamic_values, fixed_values, keyed, nested, four_state);
    if (high.size() != 2 || high[0] != 8'h5A || high[1] != 8'h11 || normal[0] != 8'h44)
      $fatal(1, "native packed queue bounds or distinct aliases corrupted");
    if (dynamic_values.size() != 3 || dynamic_values[0] != 9 ||
        dynamic_values[1] != 10 || dynamic_values[2] != 11)
      $fatal(1, "native packed dynamic array failed");
    if (fixed_values[0] != 6 || fixed_values[1] != 7 || keyed["keep"] != 8'hA5)
      $fatal(1, "native ascending/multidimensional packed values failed");
    if (nested[0].size() != 2 || nested[0][0] != 8'h10 || nested[0][1] != 8'h44 || nested[1][0] != 8'h55)
      $fatal(1, "nested unpacked dimension ordering failed: %p", nested);
    if ($time != 1) $fatal(1, "packed Ref callback did not preserve task timing");
    if (four_state[0] !== 8'bzx101001) $fatal(1, "native logic queue lost X/Z bits");
    svx_shutdown();
    $display("REF_PACKED_CONTAINERS_PASS");
    $finish;
  end
endmodule
