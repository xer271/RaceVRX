// The saved races of the Replay page: each one's heat, pilots and lap times, as RotorHazard has them (the RaceVRX Sync
// plugin sends them). One file per race, <dir>/<id>.json. They are kept as they came: only the page reads what is in them.
#pragma once
#include <filesystem>
#include <map>
#include <mutex>
#include <string>

namespace arx {

class Races {
public:
  void open(const std::filesystem::path &dir);  // reads what is there
  static bool id_ok(const std::string &id);     // letters, digits, - and _ (it becomes a file name)
  bool put(const std::string &id, const std::string &json);  // false: not an id, or it could not be written
  bool remove(const std::string &id);
  std::map<std::string, std::string> all();  // id -> json

private:
  std::mutex _m;
  std::filesystem::path _dir;
  std::map<std::string, std::string> _races;
};

}  // namespace arx
