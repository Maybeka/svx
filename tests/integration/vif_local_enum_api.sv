// SPDX-License-Identifier: Apache-2.0
package local_enum_api;
  class Owner;
    local static virtual local_enum_bus.view bus;
    local static virtual local_enum_bus.read_only reader;
    local static virtual local_enum_bus.write_only writer;
    static function void set_bus(virtual local_enum_bus.view value,
                                 virtual local_enum_bus.read_only read_view,
                                 virtual local_enum_bus.write_only write_view);
      bus = value;
      reader = read_view;
      writer = write_view;
    endfunction
    static function virtual local_enum_bus.view get_bus();
      return bus;
    endfunction
    static function virtual local_enum_bus.read_only get_reader();
      return reader;
    endfunction
    static function virtual local_enum_bus.write_only get_writer();
      return writer;
    endfunction
  endclass
endpackage
