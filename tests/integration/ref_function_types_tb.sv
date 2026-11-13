module ref_function_types_tb;
  timeunit 1ns;
  timeprecision 1ps;
  import svx_pkg::*;
  import ref_function_types_pkg::*;
  ref_function_bus bus();
  ref_function_bus other_bus();
  Driver driver;
  string text;
  real sample;
  shortreal fraction;
  state_t state;
  packed_t packed_value;
  packet_t packet;
  int fixeds[2];
  int dynamic[];
  string words[$];
  int lookup[string];
  Item first, second, original, replacement;
  virtual ref_function_bus port;
  state_t states[$];
  packed_t packed_values[$];
  packet_t packets[$];
  real samples[];
  shortreal fractions[];
  Item items[$];
  virtual ref_function_bus ports[$];
  Item fixed_items[2];
  virtual ref_function_bus fixed_ports[1];

  initial begin
    svx_dispatchable object;
    svx_init();
    svx_load("tests.integration.ref_function_types_entry");
    svx_start("function-types.prepare");
    svx_require_published_object("function-types", object);
    if (!$cast(driver, object)) $fatal(1, "published function driver has wrong type");
    driver.count = 7;
    text = "sv"; sample = 1.25; fraction = 2.0; state = IDLE;
    packed_value = '0; packet.count = 3; packet.text = "packet";
    driver.scalar(driver.count, driver.count, text, sample, fraction, state, packed_value, packet);
    if (driver.count != 9 || text != "sv-python" || sample != 1.75 || fraction != 2.25 ||
        state != ACTIVE || packed_value.data !== 8'ha5 || !packed_value.valid ||
        packet.count != 7 || packet.text != "packet-changed")
      $fatal(1, "function scalar/alias/aggregate Ref mismatch");
    fixeds = '{4, 5}; dynamic = '{1, 2}; words = '{"last"}; lookup["old"] = 10;
    driver.arrays(fixeds, dynamic, words, lookup);
    if (fixeds[0] != 6 || fixeds[1] != 4 || dynamic.size() != 3 || dynamic[2] != 3 ||
        words.size() != 2 || words[0] != "first" || words[1] != "last" ||
        lookup.num() != 2 || lookup["old"] != 10 || lookup["new"] != 20)
      $fatal(1, "function container Ref mismatch");
    original = new(); replacement = new(); first = original; second = replacement;
    port = bus;
    driver.handles(first, second, port, original);
    if (first != replacement || second != null || port != null)
      $fatal(1, "function handle Ref mismatch");
    for (int order = 0; order < 3; order++) begin
      states = '{IDLE, IDLE}; packed_value = '0; packed_values = '{packed_value};
      packet.count = 3; packet.text = "packet"; packets = '{packet};
      samples = '{1.25, 3.0}; fractions = '{2.0, 4.0};
      items = '{original, replacement}; port = bus; ports = '{port};
      driver.mixed_elements(states, packed_values, packets, samples, fractions, items, ports, order);
    if (states[0] != ACTIVE || states[1] != IDLE || packed_values[0].data !== 8'h5a ||
        !packed_values[0].valid || packets[0].count != 7 || packets[0].text != "packet-native" ||
        samples[0] != 1.75 || samples[1] != 3.0 || fractions[0] != 2.25 || fractions[1] != 4.0 ||
        items[0] != replacement || items[1] != null || ports[0] != null || $time != 0 ||
        _svx__ref_slot_store::slots.num() != 0 || _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "mixed enum/struct/real/handle element Ref mismatch");
    end
    $display("REF_FUNCTION_TYPES_MIXED_ELEMENTS_PASS");
    fixed_items = '{original, replacement}; fixed_ports[0] = bus;
    driver.fixed_handles(fixed_items, fixed_ports);
    if (fixed_items[0] != replacement || fixed_items[1] != null || fixed_ports[0] != null)
      $fatal(1, "fixed handle root elements lost identity or native endpoint");
    driver.fixed_items = '{original, replacement}; driver.fixed_ports[0] = bus;
    driver.fixed_fields();
    if (driver.fixed_items[0] != replacement || driver.fixed_items[1] != null || driver.fixed_ports[0] != null ||
        $time != 0 || _svx__ref_slot_store::slots.num() != 0 ||
        _svx__ref_service_endpoint::_svx__active_count() != 0 ||
        _svx__ref_service_context::_svx__active_count() != 0)
      $fatal(1, "fixed handle field elements lost identity or cleanup");
    $display("REF_FUNCTION_TYPES_FIXED_HANDLES_PASS");
    original.number = 7; replacement.number = 9;
    bus.data = 7; other_bus.data = 9;
    driver.output_item = original; driver.inout_item = original; driver.live_item = original;
    driver.output_port = bus; driver.inout_port = bus; driver.live_port = bus;
    port = other_bus;
    driver.handle_directions(replacement, driver.output_item, driver.inout_item, driver.live_item,
        port, driver.output_port, driver.inout_port, driver.live_port);
    if (replacement == null || port == null || driver.output_item != replacement ||
        driver.inout_item != null || driver.live_item != replacement ||
        driver.output_port != port || driver.inout_port != null || driver.live_port != port || $time != 0)
      $fatal(1, "handle Input/Output/Inout/Ref did not preserve value/ref boundaries");
    $display("REF_FUNCTION_TYPES_HANDLE_DIRECTIONS_PASS");
    svx_start("function-types.check");
    $display("REF_FUNCTION_TYPES_PASS");
    svx_shutdown();
    $finish;
  end
endmodule
