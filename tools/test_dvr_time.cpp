// Does a recording's own time agree with the clock? Replay finds a lap in a recording by start_ms + the video's time, so
// a pause in the feed must not shift what comes after it. Records four feeds for 25 s into DIR, each picture carrying the
// moment it was made (44 blocks, black or white: the bits of the epoch time in ms):
//   slot 1 steady 60 a second; slot 2 nothing from 8 to 11 s (within the hold: the same file goes on);
//   slot 3 nothing from 8 to 16 s (longer than the hold: a second file); slot 4 uneven, about 38 a second.
// tools/check_dvr_time.py reads the pictures back and compares.   test_dvr_time DIR
#include <chrono>
#include <cstdio>
#include <thread>
#include <vector>

#include "dvr.h"

int main(int argc, char **argv) {
  if (argc < 2) return std::puts("test_dvr_time DIR"), 1;
  using namespace std::chrono;
  constexpr int W = 720, H = 480;
  arx::Dvr dvr;
  dvr.set_hold(4);
  for (int s = 1; s <= 4; s++) dvr.set_pilot(s, "Test " + std::to_string(s), "R" + std::to_string(s), 0);
  dvr.configure(argv[1], 100, true);
  const auto t0 = steady_clock::now();
  std::vector<std::thread> th;
  for (int slot = 1; slot <= 4; slot++)
    th.emplace_back([&, slot] {
      std::vector<uint8_t> px(W * H * 4);
      auto next = t0;
      for (unsigned n = 0;; n++) {
        next += microseconds(slot == 4 ? (n % 3 ? 16683 : 45000) : 16683);
        std::this_thread::sleep_until(next);
        const double t = duration<double>(steady_clock::now() - t0).count();
        if (t > 25) break;
        if ((slot == 2 && t > 8 && t < 11) || (slot == 3 && t > 8 && t < 16)) continue;
        const uint64_t ms = duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
        for (int y = 0; y < H; y++)
          for (int x = 0; x < W; x++) {
            const int bit = y / 120 * 11 + x * 11 / W;
            const uint8_t v = ms >> bit & 1 ? 235 : 16;
            uint8_t *p = &px[(static_cast<size_t>(y) * W + x) * 4];
            p[0] = p[1] = p[2] = v;
          }
        dvr.frame(slot, px.data(), W, H);
      }
    });
  for (auto &t : th) t.join();
  dvr.stop();
}
