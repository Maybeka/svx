#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <cstdint>
#include <cstdio>
#include <memory>
#include <string>
#include <unordered_map>

#include "svx/context.hpp"
#include "svx/inheritance_call_frame.hpp"
#include "svx/python_runtime.hpp"
#include "svx/sv_dpi.hpp"

extern "C" int svx_python_cancellation_pending();

namespace {
struct RefCallback {
  PyThreadState *state;
  std::uint64_t context;
  int process;
  std::string method;
  PyObject *python_context;
  std::shared_ptr<svx::InheritanceCallFrame> call_frame;
  bool executing_native = false;
  bool close_requested = false;
};

thread_local std::unordered_map<unsigned long long, RefCallback> callbacks;
thread_local std::string last_error;
thread_local std::string last_slot;

class PythonScope {
public:
  PythonScope() {
#if PY_VERSION_HEX >= 0x030D0000
    acquire = PyThreadState_GetUnchecked() == nullptr;
#else
    acquire = _PyThreadState_UncheckedGet() == nullptr;
#endif
    if (acquire) gil = PyGILState_Ensure();
    restore = svx::runtime_idle_thread_state();
    if (restore == nullptr) restore = PyThreadState_Get();
  }
  ~PythonScope() {
    PyThreadState_Swap(restore);
    if (acquire) PyGILState_Release(gil);
  }
private:
  bool acquire = false;
  PyGILState_STATE gil = PyGILState_LOCKED;
  PyThreadState *restore = nullptr;
};

PyObject *entry(const char *name) {
  PyObject *module = PyImport_ImportModule("svx._ref_dispatch");
  if (module == nullptr) return nullptr;
  PyObject *function = PyObject_GetAttrString(module, name);
  Py_DECREF(module);
  return function;
}

PyObject *payload(void *value, bool optional = false) {
  if (value == nullptr && optional) return Py_NewRef(Py_None);
  const auto *data = value == nullptr ? nullptr : svx::dpi::payload_data(value);
  const auto size = value == nullptr ? 0 : svx::dpi::payload_size(value);
  return PyBytes_FromStringAndSize(reinterpret_cast<const char *>(data), size);
}

void destroy_state(PyThreadState *state, PyObject *context = nullptr) {
  if (context != nullptr) {
    PyContext_Exit(context);
    Py_DECREF(context);
  }
  PyThreadState_Clear(state);
  svx::ExecutionContext::retire(state);
  PyThreadState_Swap(svx::runtime_idle_thread_state());
  PyThreadState_Delete(state);
}

void fail(const std::string &method, const char **error) {
  last_error = "SVX ref callback " + method + " failed: " +
      svx::handle_python_exception("SVX ref callback", false);
  *error = last_error.c_str();
}
} // namespace

extern "C" unsigned long long svx_ref_begin(
    unsigned long long object_id, const char *method_id, void *request,
    unsigned char function_context, unsigned char *ok, const char **error) {
  *ok = 0;
  *error = "";
  PythonScope python;
  int process = svx::ExecutionContext::current_process_index();
  const auto context_id = svx::dpi::inheritance_context_id(&process);
  auto call_frame = std::make_shared<svx::InheritanceCallFrame>(context_id, object_id, method_id);
  if (!call_frame->active()) {
    last_error = call_frame->error();
    *error = last_error.c_str();
    return 0;
  }
  PyThreadState *previous = PyThreadState_Get();
  auto *parent = static_cast<PyThreadState *>(call_frame->parent_evaluator());
  if (parent != nullptr) PyThreadState_Swap(parent);
  PyObject *context = parent == nullptr && call_frame->evaluator_belongs_elsewhere(previous)
      ? PyContext_New() : PyContext_CopyCurrent();
  PyObject *exception_type = nullptr, *exception_value = nullptr, *exception_trace = nullptr;
  if (context == nullptr) PyErr_Fetch(&exception_type, &exception_value, &exception_trace);
  PyThreadState_Swap(previous);
  if (context == nullptr) PyErr_Restore(exception_type, exception_value, exception_trace);
  if (context == nullptr) { fail(method_id, error); return 0; }
  PyThreadState *state = PyThreadState_New(previous->interp);
  if (state == nullptr) { Py_DECREF(context); fail(method_id, error); return 0; }
  PyThreadState_Swap(state);
  if (PyContext_Enter(context) < 0) {
    Py_DECREF(context);
    fail(method_id, error);
    destroy_state(state);
    return 0;
  }
  call_frame->evaluator(state);
  // The context is owned by state until final cleanup. Its stack is never reused
  // by another callback, including SV processes suspended in a different order.
  PyObject *result = nullptr;
  {
    svx::ExecutionContext execution("SVX ref begin", process);
    PyObject *function = entry("start");
    PyObject *data = payload(request);
    if (function != nullptr && data != nullptr)
      result = PyObject_CallFunction(function, "KsOii", object_id, method_id, data,
                                     function_context ? 1 : 0, 1);
    Py_XDECREF(data);
    Py_XDECREF(function);
  }
  if (result == nullptr) {
    fail(method_id, error);
    destroy_state(state, context);
    return 0;
  }
  const auto identity = PyLong_AsUnsignedLongLong(result);
  Py_DECREF(result);
  if (PyErr_Occurred()) {
    fail(method_id, error);
    destroy_state(state, context);
    return 0;
  }
  callbacks.emplace(identity, RefCallback{state, context_id, process, method_id, context, call_frame});
  *ok = 1;
  return identity;
}

extern "C" void *svx_ref_step(unsigned long long identity, void *reply,
    unsigned char *done, const char **slot, unsigned char *ok, const char **error) {
  *ok = 0;
  *done = 0;
  *slot = "";
  *error = "";
  PythonScope python;
  PyObject *incoming = payload(reply, true);
  if (reply != nullptr) svx::dpi::payload_destroy(reply);
  auto found = callbacks.find(identity);
  if (found == callbacks.end()) {
    Py_XDECREF(incoming);
    last_error = "unknown or closed SVX ref callback";
    *error = last_error.c_str();
    return nullptr;
  }
  auto &callback = found->second;
  auto call_frame = callback.call_frame;
  int process = svx::ExecutionContext::current_process_index();
  if (svx::dpi::inheritance_context_id(&process) != callback.context) {
    Py_XDECREF(incoming);
    last_error = "SVX ref callback resumed by a different SV process";
    *error = last_error.c_str();
    return nullptr;
  }
  PyThreadState_Swap(callback.state);
  PyObject *result = nullptr;
  {
    svx::ExecutionContext execution("SVX ref step", callback.process);
    PyObject *function = entry("advance");
    if (function != nullptr && incoming != nullptr) {
      result = PyObject_CallFunction(function, "KO", identity, incoming);
    }
    Py_XDECREF(incoming);
    Py_XDECREF(function);
  }
  int finished = 0;
  const char *selected = nullptr;
  const char *data = nullptr;
  Py_ssize_t size = 0;
  if (result == nullptr || !PyArg_ParseTuple(result, "psy#", &finished, &selected, &data, &size)) {
    if (svx_python_cancellation_pending()) {
      PyErr_Clear();
      last_error = "SVX_REF_CANCELLED";
      *error = last_error.c_str();
    } else {
      fail(callback.method, error);
    }
    Py_XDECREF(result);
    auto *state = callback.state;
    auto *context = callback.python_context;
    callbacks.erase(identity);
    destroy_state(state, context);
    return nullptr;
  }
  last_slot = selected;
  *slot = last_slot.c_str();
  void *response = svx::dpi::payload_create("svx-inheritance", callback.method.c_str(),
      "application/x-svx-inheritance", reinterpret_cast<const std::uint8_t *>(data), size);
  Py_DECREF(result);
  *done = finished != 0;
  *ok = 1;
  if (finished) {
    auto *state = callback.state;
    auto *context = callback.python_context;
    callbacks.erase(identity);
    destroy_state(state, context);
  }
  return response;
}

extern "C" void svx_ref_close(unsigned long long identity, unsigned char *ok, const char **error) {
  *ok = 1;
  *error = "";
  PythonScope python;
  auto found = callbacks.find(identity);
  if (found == callbacks.end()) return;
  if (found->second.executing_native) {
    found->second.close_requested = true;
    return;
  }
  auto callback = found->second;
  callbacks.erase(found);
  PyThreadState_Swap(callback.state);
  {
    svx::ExecutionContext execution("SVX ref close", callback.process);
    PyObject *function = entry("close");
    PyObject *result = function == nullptr ? nullptr : PyObject_CallFunction(function, "K", identity);
    Py_XDECREF(function);
    if (result == nullptr) { *ok = 0; fail(callback.method, error); }
    Py_XDECREF(result);
  }
  callback.call_frame->close();
  destroy_state(callback.state, callback.python_context);
}

extern "C" int _svx__ref_execute_native(unsigned long long identity,
    unsigned char *ok, const char **error) {
  PythonScope python;
  *ok = 0;
  *error = "";
  auto found = callbacks.find(identity);
  if (found == callbacks.end()) {
    *error = "SVX_REF_CANCELLED";
    return 0;
  }
  found->second.executing_native = true;
  PyThreadState_Swap(found->second.state);
  int process = found->second.process;
  svx::dpi::inheritance_context_id(&process);
  {
    svx::ExecutionContext execution("SVX protected native operation", process);
    PyObject *function = entry("execute_native");
    PyObject *result = function == nullptr ? nullptr : PyObject_CallFunction(function, "K", identity);
    Py_XDECREF(function);
    if (result == nullptr) fail("native operation", error);
    else { Py_DECREF(result); *ok = 1; }
  }
  // Nested callbacks can rehash the table; never retain an iterator across Python.
  found = callbacks.find(identity);
  found->second.executing_native = false;
  if (found->second.close_requested) svx_ref_close(identity, ok, error);
  return 0;
}

extern "C" int svx_ref_step_task(unsigned long long identity, void *reply,
    unsigned char *done, const char **slot, unsigned char *ok, void **response,
    const char **error) {
  *response = svx_ref_step(identity, reply, done, slot, ok, error);
  if (svx::dpi::disabled_state()) {
    if (*response != nullptr) svx::dpi::payload_destroy(*response);
    *response = nullptr;
    unsigned char cleanup_ok;
    const char *cleanup_error;
    svx_ref_close(identity, &cleanup_ok, &cleanup_error);
    svx::dpi::acknowledge_disabled_state();
    return 1;
  }
  return 0;
}

extern "C" void svx_ref_shutdown() {
  while (!callbacks.empty()) {
    unsigned char ok;
    const char *error;
    svx_ref_close(callbacks.begin()->first, &ok, &error);
    if (!ok) std::fprintf(stderr, "SVX ref shutdown: %s\n", error);
  }
}
