#include "svx/process.hpp"

#include <algorithm>
#include <stdexcept>
#include <string>
#include <unordered_set>

#include "svx/context.hpp"
#include "svx/python_runtime.hpp"
#include "svx/sv_dpi.hpp"

extern "C" int svx_python_cancellation_pending();

namespace svx {
namespace {
std::unordered_set<ProcessGroup *> g_process_groups;

void reap_released_groups() {
  std::vector<ProcessGroup *> finished;
  for (ProcessGroup *group : g_process_groups) {
    if (group->reclaimable()) finished.push_back(group);
  }
  for (ProcessGroup *group : finished) delete group;
}
}

PythonProcess::PythonProcess(PyObject *callable)
    : m_callable(callable),
      m_thread_state(PyThreadState_New(PyThreadState_Get()->interp)) {
  Py_INCREF(m_callable);
}

PythonProcess::~PythonProcess() {
  PyThreadState *prev = PyThreadState_Swap(m_thread_state);
  Py_DECREF(m_callable);
  PyThreadState_Clear(m_thread_state);
  PyThreadState_Swap(prev);
  PyThreadState_Delete(m_thread_state);
}

int PythonProcess::exec() {
  struct Completion {
    bool &value;
    ~Completion() { value = true; }
  } completion{m_completed};
  PyThreadState *prev = PyThreadState_Swap(m_thread_state);
  const auto parent_identity = prev == nullptr ? 0 : PyThreadState_GetID(prev);
  ExecutionContext ctx("svx_process", m_sv_index);
  PyObject *result = PyObject_CallNoArgs(m_callable);
  if (result == nullptr) {
    if (dpi::disabled_state()) {
      if (svx_python_cancellation_pending()) PyErr_Clear();
      else {
        m_failed = true;
        handle_python_exception(ctx.source());
      }
      m_cancelled = true;
      ExecutionContext::restore_parent(prev, parent_identity);
      return 1;
    }
    if (svx_python_cancellation_pending() != 0) {
      PyErr_Clear();
      m_cancelled = true;
      ExecutionContext::restore_parent(prev, parent_identity);
      return 0;
    }
    m_failed = true;
    handle_python_exception(ctx.source());
    ExecutionContext::restore_parent(prev, parent_identity);
    return 1;
  }
  Py_DECREF(result);
  ExecutionContext::restore_parent(prev, parent_identity);
  return 0;
}

void PythonProcess::set_sv_index(int index) { m_sv_index = index; }

void PythonProcess::cancel_unstarted() {
  m_cancelled = true;
  m_completed = true;
}

int PythonProcess::sv_index() const { return m_sv_index; }

bool PythonProcess::failed() const { return m_failed; }

bool PythonProcess::cancelled() const { return m_cancelled; }

bool PythonProcess::completed() const { return m_completed; }

ProcessGroup::ProcessGroup(std::vector<PythonProcess *> children)
    : m_children(std::move(children)) {
  g_process_groups.insert(this);
}

ProcessGroup::~ProcessGroup() {
  g_process_groups.erase(this);
  for (PythonProcess *child : m_children) {
    delete child;
  }
}

const std::vector<PythonProcess *> &ProcessGroup::children() const {
  return m_children;
}

const char *ProcessGroup::status() const {
  if (m_stale) throw std::runtime_error("SVX process group belongs to a stopped session");
  bool any_running = false;
  bool any_killed = false;
  bool all_finished = true;

  for (const PythonProcess *child : m_children) {
    if (child->cancelled()) {
      any_killed = true;
      all_finished = false;
      continue;
    }
    int index = child->sv_index();
    if (index < 0) {
      any_running = true;
      all_finished = false;
      continue;
    }
    e_proc_state state = dpi::proc_status_svx(index);
    if (state == RUNNING || state == WAITING || state == SUSPENDED ||
        state == NOT_CREATED) {
      any_running = true;
      all_finished = false;
    } else if (state == KILLED) {
      any_killed = true;
      all_finished = false;
    } else if (state != FINISHED && state != REMOVED) {
      all_finished = false;
    }
  }

  if (m_killed) {
    return "killed";
  }
  if (any_running) {
    return "running";
  }
  if (all_finished) {
    return "finished";
  }
  if (any_killed) {
    return "killed";
  }
  return "unknown";
}

void ProcessGroup::await_all() const {
  if (m_stale) throw std::runtime_error("SVX process group belongs to a stopped session");
  for (const PythonProcess *child : m_children) {
    if (child->sv_index() >= 0) {
      dpi::await_proc_svx(child->sv_index());
    }
  }
  throw_if_failed();
}

void ProcessGroup::throw_if_failed() const {
  const auto count = std::count_if(
      m_children.begin(), m_children.end(),
      [](const PythonProcess *child) { return child->failed(); });
  if (count != 0) {
    throw std::runtime_error("SVX process group completed with " +
                             std::to_string(count) + " failed child process(es)");
  }
}

void ProcessGroup::kill_all() {
  if (m_stale) throw std::runtime_error("SVX process group belongs to a stopped session");
  if (m_killed) return;
  const int caller = ExecutionContext::current_process_index();
  for (PythonProcess *child : m_children) {
    if (caller >= 0 && child->sv_index() == caller)
      throw std::runtime_error("SVX process cannot wait for its own group to stop");
  }
  for (const PythonProcess *child : m_children) {
    if (child->sv_index() >= 0) {
      dpi::request_cancel_proc_svx(child->sv_index());
    }
  }
  await_all();
  m_killed = true;
}

void ProcessGroup::invalidate() {
  if (m_stale) return;
  for (PythonProcess *child : m_children) {
    if (child->sv_index() >= 0) dpi::request_cancel_proc_svx(child->sv_index());
  }
  m_stale = true;
}

bool ProcessGroup::stale() const { return m_stale; }

bool ProcessGroup::reclaimable() const {
  return m_handle_released && std::all_of(
      m_children.begin(), m_children.end(),
      [](const PythonProcess *child) { return child->completed(); });
}

void ProcessGroup::release_handle() {
  m_handle_released = true;
  // A suspended SV callback still owns the child thread states.
  if (reclaimable()) delete this;
}

ProcessGroup *create_process_group(PyObject *callables) {
  reap_released_groups();
  if (!PyTuple_Check(callables)) {
    throw std::runtime_error("fork callables must be passed as a tuple");
  }
  Py_ssize_t size = PyTuple_Size(callables);
  if (size <= 0) {
    throw std::runtime_error("fork requires at least one callable");
  }
  if (size > SVX_MAX_FORK_NUM) {
    throw std::runtime_error("fork exceeds SVX_MAX_FORK_NUM");
  }

  std::vector<PythonProcess *> children;
  children.reserve(static_cast<size_t>(size));
  for (Py_ssize_t i = 0; i < size; ++i) {
    PyObject *callable = PyTuple_GetItem(callables, i);
    if (!PyCallable_Check(callable)) {
      for (PythonProcess *child : children) {
        delete child;
      }
      throw std::runtime_error("fork item is not callable");
    }
    children.push_back(new PythonProcess(callable));
  }

  return new ProcessGroup(std::move(children));
}

void start_process_group(ProcessGroup *group, e_svx_fork_join_type fork_type) {
  void *procs[SVX_MAX_FORK_NUM] = {};
  const auto &children = group->children();
  for (size_t i = 0; i < children.size(); ++i) {
    procs[i] = children[i];
  }
  dpi::fork_svx(group, procs, fork_type);
}

void shutdown_process_groups() {
  for (ProcessGroup *group : g_process_groups) {
    group->invalidate();
  }
  reap_released_groups();
}

} // namespace svx

extern "C" {

int svx_process__exec(void *proc) {
  if (proc == nullptr) {
    return 0;
  }
  const int result = static_cast<svx::PythonProcess *>(proc)->exec();
  if (result != 0) {
    svx::dpi::acknowledge_disabled_state();
  }
  return result;
}

void svx_process__set_svobj_idx(void *proc, int index) {
  if (proc == nullptr) {
    return;
  }
  static_cast<svx::PythonProcess *>(proc)->set_sv_index(index);
}

void _svx__process_cancel_unstarted(void *proc) {
  if (proc != nullptr) static_cast<svx::PythonProcess *>(proc)->cancel_unstarted();
}

}
