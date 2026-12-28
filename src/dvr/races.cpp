// The Replay page's races: see races.h.
#include "races.h"

#include <algorithm>
#include <cctype>
#include <fstream>
#include <sstream>

namespace fs = std::filesystem;

namespace arx {

bool Races::id_ok(const std::string &id) {
  return !id.empty() && id.size() <= 64 &&
         std::all_of(id.begin(), id.end(), [](unsigned char c) { return std::isalnum(c) || c == '-' || c == '_'; });
}

void Races::open(const fs::path &dir) {
  std::lock_guard<std::mutex> l(_m);
  _dir = dir;
  _races.clear();
  std::error_code ec;
  for (fs::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
    const fs::path p = it->path();
    const auto stem = p.stem().u8string();  // (.string() throws on a name Windows cannot put in its code page)
    const std::string id(stem.begin(), stem.end());
    if (p.extension() != ".json" || !id_ok(id)) continue;
    std::ifstream f(p, std::ios::binary);
    std::stringstream ss;
    ss << f.rdbuf();
    _races[id] = ss.str();
  }
}

bool Races::put(const std::string &id, const std::string &json) {
  if (!id_ok(id) || json.empty() || json[0] != '{') return false;
  std::lock_guard<std::mutex> l(_m);
  std::error_code ec;
  fs::create_directories(_dir, ec);
  // written beside it first: a power cut leaves the old one or the new one, never half of one
  const fs::path to = _dir / (id + ".json"), part = _dir / (id + ".part");
  {
    std::ofstream f(part, std::ios::binary | std::ios::trunc);
    f << json;
    f.close();
    if (!f) return false;
  }
  fs::rename(part, to, ec);
  if (ec) return false;
  _races[id] = json;
  return true;
}

bool Races::remove(const std::string &id) {
  std::lock_guard<std::mutex> l(_m);
  if (!_races.erase(id)) return false;
  std::error_code ec;
  fs::remove(_dir / (id + ".json"), ec);
  return true;
}

std::map<std::string, std::string> Races::all() {
  std::lock_guard<std::mutex> l(_m);
  return _races;
}

}  // namespace arx
