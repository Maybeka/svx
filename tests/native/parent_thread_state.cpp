#include <Python.h>
#include <cstdint>
#include <cstdio>

#include "svx/context.hpp"

namespace {
PyThreadState *idle;
}

namespace svx {
PyThreadState *runtime_idle_thread_state() { return idle; }
namespace dpi {
std::uint64_t inheritance_context_id(int *) { return 1; }
}
}

int main() {
  Py_Initialize();
  idle = PyThreadState_Get();
  auto *interpreter = PyThreadState_GetInterpreter(idle);
  auto *parent = PyThreadState_New(interpreter);
  const auto identity = PyThreadState_GetID(parent);

  svx::ExecutionContext::restore_parent(parent, identity);
  if (PyThreadState_Get() != parent) return 1;
  PyThreadState_Swap(idle);
  // A matching address alone must never authorize restoration.
  svx::ExecutionContext::restore_parent(parent, identity + 1);
  if (PyThreadState_Get() != idle) return 2;
  PyThreadState_Clear(parent);
  PyThreadState_Delete(parent);

  auto *replacement = PyThreadState_New(interpreter);
  const auto replacement_identity = PyThreadState_GetID(replacement);
  svx::ExecutionContext::restore_parent(parent, identity);
  if (PyThreadState_Get() != idle) return 3;
  svx::ExecutionContext::restore_parent(replacement, replacement_identity);
  if (PyThreadState_Get() != replacement) return 4;
  PyThreadState_Swap(idle);
  PyThreadState_Clear(replacement);
  PyThreadState_Delete(replacement);

  svx::ExecutionContext::restore_parent(nullptr, 0);
  if (PyThreadState_Get() != idle) return 5;
  Py_Finalize();
  std::puts("PARENT_THREAD_STATE_IDENTITY_PASS");
}
