// The change of name from Play RX to RaceVRX: feeds, settings and adapter names copied from the old folder to the new
// one. Only a file the new folder does not have yet, so it happens once and never overwrites; the old folder is left as
// it was (Play RX, or a RaceVRX from before 0.2.3, still finds everything there).
#pragma once
#include <filesystem>
#include <string>
#include <system_error>

namespace arx {
inline void carry_over(const std::filesystem::path &from, const std::filesystem::path &to) {
  for (const char *what : {"feeds", "adapters", "settings"}) {
    std::error_code ec;
    const auto old = from / (std::string("playrx_") + what + ".cfg"), now = to / (std::string("racevrx_") + what + ".cfg");
    if (std::filesystem::exists(now, ec) || !std::filesystem::is_regular_file(old, ec)) continue;
    // beside it first, then the name: cut short, there is no half a file under the new name, and the next start tries again
    auto tmp = now;
    tmp += ".tmp";
    if (std::filesystem::copy_file(old, tmp, std::filesystem::copy_options::overwrite_existing, ec)) std::filesystem::rename(tmp, now, ec);
  }
}
}  // namespace arx
