#pragma once

struct _svx__vlog_info {
  const char *product;
  const char *version;
  int argc;
  const char *const *argv;
};

// Strings remain owned by libsvx for the lifetime of the simulator process.
extern "C" int _svx__vpi_get_vlog_info(_svx__vlog_info *result);
