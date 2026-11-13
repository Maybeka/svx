#include <cstring>

#include "svx/simulator_vpi.hpp"

extern "C" int svx_simulator_info_probe() {
  _svx__vlog_info first{}, second{};
  if (_svx__vpi_get_vlog_info(&first) != 1 ||
      _svx__vpi_get_vlog_info(&second) != 1) return -1;
  if (!first.product || !first.product[0] || !first.version || !first.version[0]) return -2;
  if (first.argc < 1 || !first.argv || !first.argv[0]) return -3;
  if (first.product != second.product || first.version != second.version ||
      first.argv != second.argv || first.argc != second.argc) return -4;
  bool found = false;
  for (int index = 0; index < first.argc; ++index)
    found = found || std::strcmp(first.argv[index], "+COUNT=0008") == 0;
  return found ? 1 : -5;
}
