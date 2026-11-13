#include "svx/inheritance_call_frame.hpp"

#include <cassert>
#include <cstdio>
#include <thread>

int main() {
  using svx::InheritanceCallFrame;
  InheritanceCallFrame outer(1, 7, "first");
  assert(InheritanceCallFrame::callback_depth(1) == 0);
  int outer_state = 1, inner_state = 2;
  outer.evaluator(&outer_state);
  assert(InheritanceCallFrame::callback_depth(1) == 1);
  InheritanceCallFrame inner(1, 7, "second");
  assert(inner.parent_evaluator() == &outer_state);
  inner.evaluator(&inner_state);
  assert(InheritanceCallFrame::callback_depth(1) == 2);
  assert(InheritanceCallFrame::callback_depth(99) == 0);
  assert(outer.active() && inner.active());
  {
    InheritanceCallFrame repeated(1, 7, "first");
    assert(!repeated.active());
    assert(repeated.error() == "SVX inheritance blocking cycle rejected: 7:first -> 7:second -> 7:first");
  }
  // An unrelated SV context or another receiver must not be rejected.
  InheritanceCallFrame independent(2, 7, "first");
  assert(independent.parent_evaluator() == nullptr);
  assert(independent.evaluator_belongs_elsewhere(&outer_state));
  assert(independent.evaluator_belongs_elsewhere(&inner_state));
  assert(!independent.evaluator_belongs_elsewhere(nullptr));
  InheritanceCallFrame another_object(1, 8, "first");
  assert(independent.active() && another_object.active());
  assert(!another_object.evaluator_belongs_elsewhere(&inner_state));
  outer.close();
  assert(InheritanceCallFrame::callback_depth(1) == 1);
  outer.close();
  assert(inner.parent_evaluator() == nullptr);
  InheritanceCallFrame after_outer_release(1, 7, "first");
  assert(after_outer_release.active());
  assert(after_outer_release.parent_evaluator() == &inner_state);
  InheritanceCallFrame still_inner(1, 7, "second");
  assert(!still_inner.active());
  bool other_thread_valid = false;
  std::thread worker([&] {
    InheritanceCallFrame separate_thread(1, 7, "second");
    other_thread_valid = separate_thread.active();
  });
  worker.join();
  assert(other_thread_valid);
  int business_state = 3;
  {
    InheritanceCallFrame business(3, &business_state, std::string("business entry"));
    InheritanceCallFrame nested_business(3, &business_state, std::string("business entry"));
    assert(business.active() && nested_business.active());
    assert(InheritanceCallFrame::callback_depth(3) == 0);
    assert(InheritanceCallFrame::contains_evaluator(&business_state));
    business.close();
    InheritanceCallFrame callback(3, 9, "read");
    assert(callback.parent_evaluator() == &business_state);
    InheritanceCallFrame other_context(4, 9, "read");
    assert(other_context.evaluator_belongs_elsewhere(&business_state));
    nested_business.close();
    assert(!InheritanceCallFrame::contains_evaluator(&business_state));
    assert(callback.parent_evaluator() == nullptr);
  }
  std::puts("INHERITANCE_CALL_FRAME_PASS");
}
