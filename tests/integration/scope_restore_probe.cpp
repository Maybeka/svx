#include <svdpi.h>

#include "svx/sv_dpi.hpp"

namespace {
int cancelled_scopes_ok = 0;
}

extern "C" int svx_probe_cancelled_scopes() { return cancelled_scopes_ok; }

extern "C" int svx_scope_restore_probe(const char *caller, double duration, int *result) {
  const svScope expected = svGetScopeFromName(caller);
  *result = expected != nullptr && svGetScope() == expected;
  if (svx::dpi::delay_svx(duration, 3, -1)) {
    if (*result && svGetScope() == expected) ++cancelled_scopes_ok;
    svx::dpi::acknowledge_disabled_state();
    return 1;
  }
  *result &= svGetScope() == expected;
  (void)svx::dpi::delay_svx(0.0, 3, -1);
  *result &= svGetScope() == expected;
  return 0;
}
