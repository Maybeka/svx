#include "svx/context.hpp"
#include "svx/inheritance_call_frame.hpp"
#include "svx/python_runtime.hpp"
#include "svx/sv_dpi.hpp"

#include <unordered_map>

namespace {
std::unordered_map<PyThreadState *, std::shared_ptr<svx::ExecutionContext::State>>
    g_contexts;
}

namespace svx {

struct ExecutionContext::State {
  std::string source;
  PyThreadState *thread_state;
  int process_index;
  bool sv_function;
  std::shared_ptr<State> previous;
  std::unique_ptr<InheritanceCallFrame> call_frame;
};

ExecutionContext::ExecutionContext(std::string source, int process_index, bool sv_function) {
  PyThreadState *thread_state = PyThreadState_Get();
  std::shared_ptr<State> previous;
  auto it = g_contexts.find(thread_state);
  if (it != g_contexts.end()) {
    previous = it->second;
    if (process_index < 0) {
      process_index = previous->process_index;
    }
  }
  std::unique_ptr<InheritanceCallFrame> call_frame;
  if (previous == nullptr && !InheritanceCallFrame::contains_evaluator(thread_state)) {
    int actual_process = process_index;
    const auto context = dpi::inheritance_context_id(&actual_process);
    call_frame = std::make_unique<InheritanceCallFrame>(context, thread_state, source);
  }
  m_state = std::make_shared<State>(State{std::move(source), thread_state,
      process_index, sv_function, std::move(previous), std::move(call_frame)});
  g_contexts[thread_state] = m_state;
}

ExecutionContext::~ExecutionContext() {
  auto it = g_contexts.find(m_state->thread_state);
  if (it != g_contexts.end() && it->second == m_state) {
    if (m_state->previous != nullptr) {
      it->second = m_state->previous;
    } else {
      g_contexts.erase(it);
    }
  }
}

bool ExecutionContext::is_active() {
  PyThreadState *thread_state = PyThreadState_Get();
  return thread_state != nullptr && g_contexts.contains(thread_state);
}

const char *ExecutionContext::active_sv_function() {
  auto it = g_contexts.find(PyThreadState_Get());
  if (it != g_contexts.end())
    for (auto *state = it->second.get(); state; state = state->previous.get())
      if (state->sv_function) return state->source.c_str();
  return nullptr;
}

PyThreadState *ExecutionContext::current_thread_state() {
  PyThreadState *thread_state = PyThreadState_Get();
  if (thread_state == nullptr) {
    return nullptr;
  }
  auto it = g_contexts.find(thread_state);
  return it == g_contexts.end() ? nullptr : it->second->thread_state;
}

int ExecutionContext::current_process_index() {
  PyThreadState *thread_state = PyThreadState_Get();
  if (thread_state == nullptr) {
    return -1;
  }
  auto it = g_contexts.find(thread_state);
  return it == g_contexts.end() ? -1 : it->second->process_index;
}

void ExecutionContext::restore(PyThreadState *thread_state) {
  if (thread_state != nullptr) {
    PyThreadState_Swap(thread_state);
  }
}

void ExecutionContext::restore_parent(PyThreadState *thread_state, std::uint64_t identity) {
  // A child may outlive its parent evaluator, and Python can reuse its address.
  auto *interpreter = PyThreadState_GetInterpreter(PyThreadState_Get());
  for (auto *state = PyInterpreterState_ThreadHead(interpreter); state != nullptr;
       state = PyThreadState_Next(state)) {
    if (state == thread_state && PyThreadState_GetID(state) == identity) {
      PyThreadState_Swap(state);
      return;
    }
  }
  PyThreadState_Swap(runtime_idle_thread_state());
}

void ExecutionContext::retire(PyThreadState *thread_state) {
  auto found = g_contexts.find(thread_state);
  if (found == g_contexts.end()) return;
  for (auto state = found->second; state != nullptr; state = state->previous)
    state->call_frame.reset();
  g_contexts.erase(found);
}

const char *ExecutionContext::source() const { return m_state->source.c_str(); }

PyThreadState *ExecutionContext::thread_state() const { return m_state->thread_state; }

} // namespace svx
