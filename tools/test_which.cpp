// test_which: does src/radio/which.cpp tell HDZero, analog and neither apart? No adapter needed.
//
//   test_which [ANALOG.cs16 ...]     recordings at 40 MS/s, the transmitter at their centre (gen_testsignal's)
//   test_which --write OUT [MHZ]     10 ms of the made-up HDZero as OUT.cs16 and OUT.json, for RaceVRX_sim
//
// HDZero here is made up: symbols of its size with random data on its carriers, not a real transmitter's frames. Every
// signal is looked at as the radio would get it: 40 MS/s (the HDZero watch), and 20 MS/s with the carrier 4 MHz
// off the middle (the analog one), with noise, an echo and the chip's DC. Exit code 1 when a line is not as it should be.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <functional>
#include <random>
#include <string>
#include <vector>

#include "which.h"

namespace {
using cf = std::complex<float>;
using cd = std::complex<double>;
std::mt19937 rng(7);

void fft(std::vector<cd> &x) {  // in place, the inverse without its 1/n
  const size_t n = x.size();
  for (size_t i = 1, j = 0; i < n; i++) {
    size_t b = n >> 1;
    for (; j & b; b >>= 1) j ^= b;
    j ^= b;
    if (i < j) std::swap(x[i], x[j]);
  }
  for (size_t len = 2; len <= n; len <<= 1) {
    const cd w = std::polar(1.0, 2 * M_PI / len);
    for (size_t i = 0; i < n; i += len) {
      cd t = 1;
      for (size_t k = 0; k < len / 2; k++, t *= w) {
        const cd a = x[i + k], b = x[i + k + len / 2] * t;
        x[i + k] = a + b, x[i + k + len / 2] = a - b;
      }
    }
  }
}

// `n` samples at 40 MS/s of OFDM like HDZero's: 1024 + 32 samples a symbol at `rate`, 888 carriers of 16QAM
// (cut from 20 ms of it, made once)
std::vector<cf> make_ofdm(size_t n, double rate);
std::vector<cf> ofdm(size_t n, double rate) {
  static const size_t kLong = 800000;
  static const std::vector<cf> wide = make_ofdm(kLong, 27e6), narrow = make_ofdm(kLong, 17e6);
  const auto &x = rate == 27e6 ? wide : narrow;
  const size_t at = std::uniform_int_distribution<size_t>(0, kLong - n - 1)(rng);
  return {x.begin() + at, x.begin() + at + n};
}
std::vector<cf> make_ofdm(size_t n, double rate) {
  constexpr int kUp = 8, kN = 1024, kCp = 32;
  std::vector<cf> fine;
  std::uniform_int_distribution<int> q(0, 3);
  while (fine.size() * 40e6 < (n + 100) * rate * kUp) {
    std::vector<cd> x(kN * kUp);
    for (int k = -444; k <= 444; k++)
      if (k) x[(k + kN * kUp) % (kN * kUp)] = cd(2 * q(rng) - 3, 2 * q(rng) - 3) / std::sqrt(10.0 * 888);
    fft(x);
    for (int i = -kCp * kUp; i < kN * kUp; i++) fine.push_back(cf(x[(i + kN * kUp) % (kN * kUp)]));
  }
  std::vector<cf> out(n);
  for (size_t i = 0; i < n; i++) {
    const double t = i * rate * kUp / 40e6;
    const size_t a = static_cast<size_t>(t);
    out[i] = fine[a] + static_cast<float>(t - a) * (fine[a + 1] - fine[a]);
  }
  return out;
}

// What the radio makes of the signal x (40 MS/s, its carrier at 0 Hz, power 1): noise in the channel's 18 MHz snr_db under it
std::vector<cf> received(std::vector<cf> x, bool half, double snr_db, double echo) {
  std::normal_distribution<float> nd(0, static_cast<float>(std::sqrt(std::pow(10, -snr_db / 10) * 40 / 18 / 2)));
  std::vector<cf> y(x.size());
  for (size_t i = 0; i < x.size(); i++) {
    y[i] = x[i] + (i >= 9 ? static_cast<float>(echo) * cf(.6f, .8f) * x[i - 9] : cf(0));  // 0.2 us, 70 m
    y[i] += cf(nd(rng), nd(rng));
  }
  if (!half) {
    for (auto &v : y) v += cf(.05f, -.03f);
    return y;
  }
  // 20 MS/s, 4 MHz to one side: a low pass at 10 MHz, every second sample
  constexpr int kT = 31;
  float h[kT];
  for (int k = 0; k < kT; k++) {
    const double t = k - kT / 2, w = .54 + .46 * std::cos(2 * M_PI * t / kT);
    h[k] = static_cast<float>(w * (t == 0 ? .48 : std::sin(M_PI * .48 * t) / (M_PI * t)));
  }
  for (size_t i = 0; i < y.size(); i++) y[i] *= std::polar(1.f, static_cast<float>(2 * M_PI * std::fmod(i * 4e6 / 40e6, 1.0)));
  std::vector<cf> z;
  for (size_t i = 0; i + kT < y.size(); i += 2) {
    cf s = 0;
    for (int k = 0; k < kT; k++) s += h[k] * y[i + k];
    z.push_back(s + cf(.05f, -.03f));
  }
  return z;
}

enum class Want { Neither, Hdz, Narrow, Analog };
bool line(const std::string &what, Want want, const std::function<std::vector<cf>(size_t)> &signal, double snr, double echo, double need = 1) {
  bool ok = true;
  const size_t n = static_cast<size_t>(arx::Which::kSeconds * 40e6);
  for (const bool half : {false, true}) {
    constexpr int kTries = 40;
    int hdz = 0, analog = 0;
    double top_h = 0, top_a = 0, low_h = 1, low_a = 1, ms = 0;
    for (int k = 0; k < kTries; k++) {
      const auto y = received(signal(n), half, snr, echo);
      arx::Which w;
      const auto t0 = std::chrono::steady_clock::now();
      const auto h = w.look(y.data(), y.size(), half ? 20e6 : 40e6, half ? 4e6 : 0);
      ms += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count() / kTries;
      const double best = std::max(h.hdz, h.hdz_narrow);
      hdz += h.is_hdz() && (want != Want::Narrow || h.hdz_narrow > h.hdz) && (want != Want::Hdz || h.hdz > h.hdz_narrow);
      analog += h.is_analog();
      top_h = std::max(top_h, best), low_h = std::min(low_h, best), top_a = std::max(top_a, h.analog), low_a = std::min(low_a, h.analog);
    }
    const bool good = want == Want::Neither ? !hdz && !analog : want == Want::Analog ? analog >= need * kTries && !hdz : hdz >= need * kTries && !analog;
    ok &= good;
    std::printf("%-4s %-34s %3.0f dB%s %s MS/s  HDZero %2d/%d (%.2f..%.2f)  analog %2d/%d (%.2f..%.2f)  %.1f ms\n", good ? "ok" : "BAD", what.c_str(), snr,
                echo ? " echo" : "     ", half ? "20" : "40", hdz, kTries, low_h, top_h, analog, kTries, low_a, top_a, ms);
  }
  return ok;
}
}  // namespace

int main(int argc, char **argv) {
  if (argc > 2 && std::string(argv[1]) == "--write") {
    const std::string out = argv[2];
    const auto x = make_ofdm(10560 * 400 / 10, 27e6);  // (whole symbols are not needed: the seam is one symbol in 285)
    std::FILE *f = std::fopen((out + ".cs16").c_str(), "wb"), *j = std::fopen((out + ".json").c_str(), "w");
    if (!f || !j) return std::fprintf(stderr, "cannot write %s\n", out.c_str()), 2;
    std::vector<int16_t> s;
    for (const cf v : x)
      for (const float c : {v.real(), v.imag()}) s.push_back(static_cast<int16_t>(std::lround(std::fmax(-2047.f, std::fmin(2047.f, c * 500))) * 16));
    std::fwrite(s.data(), 2, s.size(), f);
    std::fprintf(j, "{\"sample_rate\": 40000000, \"centre_hz\": %.0f, \"synthetic\": true}\n", (argc > 3 ? std::atof(argv[3]) : 5769) * 1e6);
    return std::fclose(f), std::fclose(j), 0;
  }
  bool ok = true;
  const auto quiet = [](size_t n) { return std::vector<cf>(n); };
  const auto tone = [](size_t n) { return std::vector<cf>(n, cf(1)); };
  ok &= line("nothing", Want::Neither, quiet, 0, 0);
  ok &= line("a carrier without video", Want::Neither, tone, 25, 0);
  for (const double snr : {30., 10., 5., 3.})
    for (const double echo : {0., .7}) {
      ok &= line("HDZero", Want::Hdz, [](size_t n) { return ofdm(n, 27e6); }, snr, echo);
      ok &= line("HDZero, far too loud", Want::Hdz, [](size_t n) {
        auto x = ofdm(n, 27e6);
        for (auto &v : x) v = cf(std::clamp(v.real(), -.35f, .35f), std::clamp(v.imag(), -.35f, .35f)) * 2.f;
        return x;
      }, snr, echo);
      ok &= line("HDZero narrow", Want::Narrow, [](size_t n) { return ofdm(n, 17e6); }, snr, echo);
    }
  for (int i = 1; i < argc; i++) {
    std::FILE *f = std::fopen(argv[i], "rb");
    if (!f) return std::fprintf(stderr, "cannot open %s\n", argv[i]), 2;
    std::vector<int16_t> s;
    std::vector<int16_t> buf(1 << 20);
    for (size_t got; (got = std::fread(buf.data(), 2, buf.size(), f)) > 0 && s.size() < 80000000;) s.insert(s.end(), buf.begin(), buf.begin() + got);
    std::fclose(f);
    double p = 0;
    for (const auto v : s) p += double(v) * v;
    const float scale = static_cast<float>(1 / std::sqrt(2 * p / s.size()));
    const auto cut = [&](size_t n) {
      std::vector<cf> x(n);
      const size_t at = std::uniform_int_distribution<size_t>(0, s.size() / 2 - n - 1)(rng);
      for (size_t k = 0; k < n; k++) x[k] = cf(s[2 * (at + k)], s[2 * (at + k) + 1]) * scale;
      return x;
    };
    std::string name = argv[i];
    name = name.substr(name.find_last_of("/\\") + 1);
    for (const double snr : {30., 10., 5.})
      for (const double echo : {0., .5}) ok &= line(name, Want::Analog, cut, snr, echo, .9);
  }
  std::puts(ok ? "all as they should be" : "NOT all as they should be");
  return ok ? 0 : 1;
}
