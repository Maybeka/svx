#pragma once

#include <algorithm>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

namespace svx {

class InheritanceCallFrame {
public:
  InheritanceCallFrame(std::uint64_t context, std::uint64_t object, const char *method)
      : context_(context), key_(std::to_string(object) + ":" + (method ? method : "")) {
    auto &chain = frames_[context_];
    auto repeated = std::find_if(chain.begin(), chain.end(),
        [&](const Entry &entry) { return entry.guarded && entry.key == key_; });
    if (repeated != chain.end()) {
      error_ = "SVX inheritance blocking cycle rejected: ";
      for (auto it = repeated; it != chain.end(); ++it) {
        if (it != repeated) error_ += " -> ";
        error_ += it->key;
      }
      error_ += " -> " + key_;
      return;
    }
    chain.push_back({this, key_, nullptr, true});
    active_ = true;
  }

  // Business entries seed causal state without adding a recursion restriction.
  InheritanceCallFrame(std::uint64_t context, void *state, const std::string &source)
      : context_(context), key_(source) {
    frames_[context_].push_back({this, key_, state, false});
    active_ = true;
  }

  InheritanceCallFrame(const InheritanceCallFrame &) = delete;
  InheritanceCallFrame &operator=(const InheritanceCallFrame &) = delete;
  ~InheritanceCallFrame() { close(); }

  bool active() const { return active_; }
  const std::string &error() const { return error_; }

  void evaluator(void *state) {
    auto found = frames_.find(context_);
    if (!active_ || found == frames_.end()) return;
    auto item = find(found->second);
    if (item != found->second.end()) item->evaluator = state;
  }

  void *parent_evaluator() const {
    auto found = frames_.find(context_);
    if (!active_ || found == frames_.end()) return nullptr;
    auto &chain = found->second;
    auto item = find(chain);
    while (item != chain.begin() && item != chain.end()) {
      --item;
      if (item->evaluator != nullptr) return item->evaluator;
    }
    return nullptr;
  }

  bool evaluator_belongs_elsewhere(void *state) const {
    if (state == nullptr) return false;
    for (const auto &[context, chain] : frames_) {
      if (context == context_) continue;
      for (const auto &entry : chain)
        if (entry.evaluator == state) return true;
    }
    return false;
  }

  void close() {
    if (!active_) return;
    active_ = false;
    auto found = frames_.find(context_);
    if (found == frames_.end()) return;
    auto &chain = found->second;
    auto item = find(chain);
    if (item != chain.end()) chain.erase(item);
    if (chain.empty()) frames_.erase(found);
  }

  static void clear_all() { frames_.clear(); }

  static bool contains_evaluator(void *state) {
    if (state == nullptr) return false;
    for (const auto &[context, chain] : frames_)
      for (const auto &entry : chain)
        if (entry.evaluator == state) return true;
    return false;
  }

  static std::size_t callback_depth(std::uint64_t context) {
    auto found = frames_.find(context);
    if (found == frames_.end()) return 0;
    return static_cast<std::size_t>(std::count_if(found->second.begin(), found->second.end(),
        [](const Entry &entry) { return entry.guarded && entry.evaluator != nullptr; }));
  }

private:
  struct Entry {
    const InheritanceCallFrame *owner;
    std::string key;
    void *evaluator;
    bool guarded;
  };
  using Chain = std::vector<Entry>;

  Chain::iterator find(Chain &chain) const {
    return std::find_if(chain.begin(), chain.end(),
                        [&](const Entry &entry) { return entry.owner == this; });
  }

  inline static thread_local std::unordered_map<std::uint64_t, Chain> frames_;
  std::uint64_t context_;
  std::string key_;
  std::string error_;
  bool active_ = false;
};

} // namespace svx
