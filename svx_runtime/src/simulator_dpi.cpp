#include <vpi_user.h>

#include <mutex>
#include <string>
#include <vector>

#include "svx/simulator_vpi.hpp"

extern "C" int _svx__vpi_get_vlog_info(_svx__vlog_info *result) {
  if (result == nullptr) return -1;
  static std::mutex mutex;
  static bool loaded = false;
  static std::string product, version;
  static std::vector<std::string> arguments;
  static std::vector<const char *> pointers;
  try {
    std::lock_guard<std::mutex> lock(mutex);
    if (!loaded) {
      s_vpi_vlog_info info{};
      if (!vpi_get_vlog_info(&info)) return 0;
      if (info.argc < 0 || (info.argc && info.argv == nullptr)) return -1;
      std::vector<std::string> copied;
      copied.reserve(info.argc);
      for (int index = 0; index < info.argc; ++index)
        copied.emplace_back(info.argv[index] ? info.argv[index] : "");
      product = info.product ? info.product : "";
      version = info.version ? info.version : "";
      arguments = std::move(copied);
      pointers.clear();
      pointers.reserve(arguments.size());
      for (const auto &argument : arguments) pointers.push_back(argument.c_str());
      loaded = true;
    }
    *result = {product.c_str(), version.c_str(), static_cast<int>(pointers.size()), pointers.data()};
    return 1;
  } catch (...) {
    return -1;
  }
}
