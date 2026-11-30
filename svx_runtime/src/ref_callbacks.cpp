#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <unordered_map>
#include <utility>

#include "svx/context.hpp"
#include "svx/inheritance_call_frame.hpp"
#include "svx/process.hpp"
#include "svx/python_runtime.hpp"
#include "svx/sv_dpi.hpp"

extern "C" int svx_python_cancellation_pending();

namespace {
struct ProjectedTask {
  unsigned long long object_id = 0;
  std::string class_id;
  std::string method;
  std::string error;
  void *request = nullptr;
  PyObject *context = nullptr;
};

struct RefCallback {
  PyThreadState *state;
  std::uint64_t context;
  int process;
  std::string method;
  PyObject *python_context;
  std::shared_ptr<svx::InheritanceCallFrame> call_frame;
  bool executing_native = false;
  bool close_requested = false;
  bool function_context = false;
  svx::PythonProcess *child = nullptr;
  ProjectedTask projected;
  double delay_duration = 0;
  int delay_unit = 0;
  std::string mailbox_name;
  std::string mailbox_op;
  PyObject *mailbox_result = nullptr;
  PyObject *group_capsule = nullptr;
  svx::ProcessGroup *waiting_group = nullptr;
  bool wait_any = false;
  std::chrono::steady_clock::time_point started;
  bool retirement_requested = false;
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
    previous = PyThreadState_Get();
    restore = svx::runtime_idle_thread_state();
    if (restore == nullptr) restore = previous;
  }
  void preserve_synchronous_caller(const svx::InheritanceCallFrame &frame,
                                   bool synchronous, PyThreadState *owned = nullptr) {
    if (synchronous && previous != owned && !frame.evaluator_belongs_elsewhere(previous))
      restore = previous;
  }
  ~PythonScope() {
    PyThreadState_Swap(restore);
    if (acquire) PyGILState_Release(gil);
  }
private:
  bool acquire = false;
  PyGILState_STATE gil = PyGILState_LOCKED;
  PyThreadState *restore = nullptr;
  PyThreadState *previous = nullptr;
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

// A yielded SV task borrows the request until return or retirement. While it
// runs, any nested callback must see the initiating worker's Python context.
void release_projected(ProjectedTask &task) {
  if (task.context != nullptr) {
    PyContext_Exit(task.context);
    Py_DECREF(task.context);
    task.context = nullptr;
  }
  if (task.request != nullptr) {
    svx::dpi::payload_destroy(task.request);
    task.request = nullptr;
  }
}
} // namespace

static unsigned long long begin_frame(
    unsigned long long object_id, const char *method_id, void *request,
    unsigned char function_context, unsigned char *ok, const char **error,
    svx::PythonProcess *child) {
  const auto started = std::chrono::steady_clock::now();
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
  python.preserve_synchronous_caller(*call_frame, function_context != 0);
  PyThreadState *previous = PyThreadState_Get();
  auto *parent = static_cast<PyThreadState *>(call_frame->parent_evaluator());
  if (parent != nullptr) PyThreadState_Swap(parent);
  PyObject *context = child != nullptr || (parent == nullptr && call_frame->evaluator_belongs_elsewhere(previous))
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
    svx::ExecutionContext execution("SVX ref begin", process, function_context != 0);
    PyObject *function = entry(child ? "start_child" : "start");
    if (child != nullptr) {
      if (function != nullptr) result = PyObject_CallOneArg(function, child->callable());
    } else {
      PyObject *data = payload(request);
      if (function != nullptr && data != nullptr)
        result = PyObject_CallFunction(function, "KsOii", object_id, method_id, data,
                                       function_context ? 1 : 0, 1);
      Py_XDECREF(data);
    }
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
  callbacks.emplace(identity, RefCallback{state, context_id, process, method_id, context, call_frame,
                                        false, false, function_context != 0, child});
  callbacks.at(identity).started = started;
  *ok = 1;
  return identity;
}

extern "C" unsigned long long svx_ref_begin(
    unsigned long long object_id, const char *method_id, void *request,
    unsigned char function_context, unsigned char *ok, const char **error) {
  return begin_frame(object_id, method_id, request, function_context, ok, error, nullptr);
}

extern "C" unsigned long long _svx__process_begin(void *proc, unsigned char *ok,
                                                   const char **error) {
  auto *child = static_cast<svx::PythonProcess *>(proc);
  const auto id = begin_frame(0, "_svx__detached", nullptr, false, ok, error, child);
  if (!*ok) child->finish_frame(false, true);
  return id;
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
  python.preserve_synchronous_caller(*call_frame, callback.function_context, callback.state);
  int process = svx::ExecutionContext::current_process_index();
  if (svx::dpi::inheritance_context_id(&process) != callback.context) {
    Py_XDECREF(incoming);
    last_error = "SVX ref callback resumed by a different SV process";
    *error = last_error.c_str();
    return nullptr;
  }
  PyThreadState_Swap(callback.state);
  auto task_error = std::exchange(callback.projected.error, {});
  if (callback.group_capsule != nullptr) {
    if (task_error.empty() && !callback.wait_any) {
      try { callback.waiting_group->throw_if_failed(); } catch (const std::exception &e) { task_error = e.what(); }
    }
    callback.waiting_group = nullptr;
    Py_CLEAR(callback.group_capsule);
  }
  if (callback.mailbox_result != nullptr)
    Py_XSETREF(incoming, std::exchange(callback.mailbox_result, nullptr));
  release_projected(callback.projected);
  PyObject *result = nullptr;
  {
    svx::ExecutionContext execution("SVX ref step", callback.process, callback.function_context);
    PyObject *function = entry("advance");
    if (function != nullptr && incoming != nullptr) {
      result = task_error.empty() ? PyObject_CallFunction(function, "KO", identity, incoming)
          : PyObject_CallFunction(function, "KOs", identity, incoming, task_error.c_str());
    }
    Py_XDECREF(incoming);
    Py_XDECREF(function);
  }
  int finished = 0;
  const char *selected = nullptr;
  const char *data = nullptr;
  Py_ssize_t size = 0;
  PyObject *action = nullptr, *receiver = nullptr, *worker_context = nullptr;
  const char *task_method = nullptr;
  bool valid = result != nullptr && PyArg_ParseTuple(result, "psy#|O", &finished, &selected,
      &data, &size, &action);
  if (valid && action != nullptr) {
    if (std::strcmp(selected, "_svx__delay") == 0)
      valid = PyArg_ParseTuple(action, "di", &callback.delay_duration, &callback.delay_unit);
    else if (std::strcmp(selected, "_svx__group_wait") == 0) {
      PyObject *capsule;
      int any;
      valid = PyArg_ParseTuple(action, "Op", &capsule, &any);
      auto *group = valid ? static_cast<svx::ProcessGroup *>(PyCapsule_GetPointer(capsule, "svx.ProcessGroup")) : nullptr;
      valid = group != nullptr;
      if (valid) {
        callback.group_capsule = Py_NewRef(capsule);
        callback.waiting_group = group;
        callback.wait_any = any;
      }
    }
    else if (std::strcmp(selected, "_svx__mailbox") == 0) {
      const char *op, *name;
      if (PyTuple_Size(action) == 2) {
        valid = PyArg_ParseTuple(action, "ss", &op, &name);
      } else {
        const char *kind, *type, *content, *unified, *fingerprint, *bytes;
        unsigned int version;
        Py_ssize_t length;
        valid = PyArg_ParseTuple(action, "sssssssIy#", &op, &name, &kind, &type, &content,
                                 &unified, &fingerprint, &version, &bytes, &length);
        if (valid) {
          callback.projected.request = svx::dpi::payload_create(kind, type, content,
              reinterpret_cast<const std::uint8_t *>(bytes), length);
          svx::dpi::payload_set_encoding_descriptor(callback.projected.request, unified, fingerprint, version);
        }
      }
      if (valid) { callback.mailbox_name = name; callback.mailbox_op = op; }
    }
    else
      valid = PyArg_ParseTuple(action, "OsO", &receiver, &task_method, &worker_context);
  }
  if (valid && receiver != nullptr) {
    auto &task = callback.projected;
    task.class_id.clear();
    task.object_id = 0;
    if (PyUnicode_Check(receiver)) {
      const char *name = PyUnicode_AsUTF8(receiver);
      if (name != nullptr) task.class_id = name;
    } else {
      task.object_id = PyLong_AsUnsignedLongLong(receiver);
    }
    valid = !PyErr_Occurred() && task_method != nullptr && worker_context != nullptr &&
            PyContext_Enter(worker_context) == 0;
    if (valid) {
      task.method = task_method;
      task.context = Py_NewRef(worker_context);
    }
  }
  if (!valid) {
    if (svx_python_cancellation_pending()) {
      PyErr_Clear();
      if (callback.child) callback.child->finish_frame(true, false);
      last_error = "SVX_REF_CANCELLED";
      *error = last_error.c_str();
    } else if (callback.child) {
      callback.child->finish_frame(false, true);
      last_error = svx::handle_python_exception("svx_process");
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
  const bool control = action != nullptr && receiver == nullptr;
  void *response = control ? nullptr : svx::dpi::payload_create(
      "svx-inheritance", receiver ? task_method : callback.method.c_str(), "application/x-svx-inheritance",
      reinterpret_cast<const std::uint8_t *>(data), size);
  if (receiver != nullptr) callback.projected.request = response;
  Py_DECREF(result);
  *done = finished != 0;
  *ok = 1;
  if (finished) {
    if (!callback.child && !callback.method.starts_with("_svx__export:")) {
      svx::record_inheritance_callback(static_cast<std::uint64_t>(
          std::chrono::duration_cast<std::chrono::nanoseconds>(
              std::chrono::steady_clock::now() - callback.started).count()));
    }
    if (callback.child) callback.child->finish_frame(false, false);
    auto *state = callback.state;
    auto *context = callback.python_context;
    callbacks.erase(identity);
    destroy_state(state, context);
  }
  return response;
}

extern "C" void _svx__projected_target(unsigned long long frame, unsigned long long *object_id,
                                       const char **class_id, const char **method) {
  const auto &task = callbacks.at(frame).projected;
  *object_id = task.object_id;
  *class_id = task.class_id.c_str();
  *method = task.method.c_str();
}

extern "C" void _svx__delay_arguments(unsigned long long frame, double *duration, int *unit) {
  const auto &callback = callbacks.at(frame);
  *duration = callback.delay_duration;
  *unit = callback.delay_unit;
}

extern "C" void _svx__task_failure(unsigned long long frame, const char *error) {
  auto found = callbacks.find(frame);
  if (found != callbacks.end()) found->second.projected.error = error;
}

extern "C" void _svx__mailbox_arguments(unsigned long long frame, const char **operation,
                                        const char **name, void **message) {
  auto &callback = callbacks.at(frame);
  *operation = callback.mailbox_op.c_str();
  *name = callback.mailbox_name.c_str();
  *message = callback.projected.request;
}

extern "C" int _svx__group_arguments(unsigned long long frame, int *indices, unsigned char *any) {
  // The frame holds the capsule while SV waits, independently of Python GC.
  const auto &callback = callbacks.at(frame);
  auto *group = callback.waiting_group;
  int count = 0;
  *any = callback.wait_any;
  if (group->stale()) return -1;
  for (const auto *child : group->children()) indices[count++] = child->sv_index();
  return count;
}

// Complete ownership transfer in the actual mailbox branch, before another
// process can retire its caller or consume a peeked message.
extern "C" void _svx__mailbox_commit(unsigned long long frame, void *message) {
  auto &callback = callbacks.at(frame);
  if (callback.mailbox_op == "put") {
    callback.projected.request = nullptr;  // the queue owns it now
    return;
  }
  auto gil = PyGILState_Ensure();
  callback.mailbox_result = svx::python_channel_payload(message);
  if (callback.mailbox_result == nullptr)
    callback.projected.error = svx::handle_python_exception("reading SVX channel payload", false);
  if (callback.mailbox_op == "get") svx::dpi::payload_destroy(message);
  PyGILState_Release(gil);
}

static void close_frame(unsigned long long identity, unsigned char *ok, const char **error,
                        bool retired) {
  *ok = 1;
  *error = "";
  PythonScope python;
  auto found = callbacks.find(identity);
  if (found == callbacks.end()) return;
  if (found->second.executing_native) {
    found->second.close_requested = true;
    found->second.retirement_requested |= retired;
    return;
  }
  auto callback = found->second;
  python.preserve_synchronous_caller(*callback.call_frame, callback.function_context, callback.state);
  callbacks.erase(found);
  PyThreadState_Swap(callback.state);
  Py_XDECREF(callback.mailbox_result);
  Py_XDECREF(callback.group_capsule);
  release_projected(callback.projected);
  {
    svx::ExecutionContext execution("SVX ref close", callback.process, callback.function_context);
    PyObject *function = entry("close");
    PyObject *result = function == nullptr ? nullptr : PyObject_CallFunction(function, "K", identity);
    Py_XDECREF(function);
    if (result == nullptr) {
      if (retired || callback.child || callback.method.starts_with("_svx__export:")) {
        // Its SV waiter may already be gone. Apply the entry's policy here
        // instead of returning a cleanup error to a process that cannot see it.
        svx::handle_python_exception("disabled Python callback");
      } else {
        *ok = 0;
        fail(callback.method, error);
      }
    }
    if (callback.child) callback.child->finish_frame(true, result == nullptr);
    Py_XDECREF(result);
  }
  callback.call_frame->close();
  destroy_state(callback.state, callback.python_context);
}

extern "C" void svx_ref_close(unsigned long long identity, unsigned char *ok, const char **error) {
  close_frame(identity, ok, error, false);
}

extern "C" void _svx__ref_retire(unsigned long long identity, unsigned char *ok, const char **error) {
  close_frame(identity, ok, error, true);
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
  if (found->second.close_requested) close_frame(identity, ok, error, found->second.retirement_requested);
  return 0;
}

extern "C" int svx_ref_step_task(unsigned long long identity, void *reply,
    unsigned char *done, const char **slot, unsigned char *ok, void **response,
    const char **error) {
  *response = svx_ref_step(identity, reply, done, slot, ok, error);
  if (svx::dpi::disabled_state()) {
    // A projected request is only lent to SV; closing its frame frees it.
    const auto frame = callbacks.find(identity);
    if (*response != nullptr &&
        (frame == callbacks.end() || frame->second.projected.request != *response))
      svx::dpi::payload_destroy(*response);
    *response = nullptr;
    unsigned char cleanup_ok;
    const char *cleanup_error;
    _svx__ref_retire(identity, &cleanup_ok, &cleanup_error);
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
