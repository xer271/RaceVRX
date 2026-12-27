#include "which.h"

#include <algorithm>
#include <array>
#include <cmath>

#include "tables.h"  // HDZero's symbol: N samples and a prefix of CP, T in all

namespace arx {

namespace {
using cf = std::complex<float>;
constexpr double kFs = 20e6;  // of _z
constexpr int kDec = 8;       // _z to _d
constexpr int kBins = 64;     // places in the symbol period (the prefix covers two)

// How well the samples agree with those `lag` later, by place in the symbol period (0 .. 1 each)
std::array<double, kBins> agree(const std::vector<cf> &z, double lag, double period) {
  std::array<double, kBins> re{}, im{}, pw{}, out{};
  const int whole = static_cast<int>(lag);
  const float u = static_cast<float>(lag - whole);
  // between two samples: a cubic through the four around it
  const float c0 = -u * (u - 1) * (u - 2) / 6, c1 = (u + 1) * (u - 1) * (u - 2) / 2, c2 = -(u + 1) * u * (u - 2) / 2,
              c3 = (u + 1) * u * (u - 1) / 6;
  constexpr int kStep = 3;
  const double step = kStep * kBins / period;
  double place = 0;
  for (size_t i = 0; i + whole + 2 < z.size(); i += kStep) {
    const int b = static_cast<int>(place);
    const cf x = z[i], *p = &z[i + whole];
    const cf y = c0 * p[-1] + c1 * p[0] + c2 * p[1] + c3 * p[2];
    re[b] += x.real() * y.real() + x.imag() * y.imag();
    im[b] += x.real() * y.imag() - x.imag() * y.real();
    pw[b] += std::norm(x) + std::norm(y);
    place += step;
    if (place >= kBins) place -= kBins;
  }
  for (int b = 0; b < kBins; b++) out[b] = pw[b] > 0 ? 2 * std::hypot(re[b], im[b]) / pw[b] : 0;
  return out;
}

double symbols(const std::vector<cf> &z, double rate) {
  const double lag = hdz::N * kFs / rate, period = hdz::T * kFs / rate;
  const auto at = agree(z, lag, period);
  const int best = static_cast<int>(std::max_element(at.begin(), at.end()) - at.begin());
  double other = 0;  // the best place that is not the prefix's
  for (int b = 0; b < kBins; b++) {
    const int d = std::abs(b - best), away = std::min(d, kBins - d);
    if (away > 3) other = std::max(other, at[b]);
  }
  if (at[best] - other < Heard::kHdz) return std::max(0.0, at[best] - other);  // (not there: no need to look on)
  for (const double off : {-22.0, 22.0}) {  // 1.1 us beside it
    const auto near = agree(z, std::floor(lag) + off, period);
    other = std::max(other, *std::max_element(near.begin(), near.end()));
  }
  return std::max(0.0, at[best] - other);
}

double repeats(const std::vector<float> &d, int lag) {
  double xy = 0, xx = 0, yy = 0;
  for (size_t i = 0; i + lag < d.size(); i++) xy += d[i] * d[i + lag], xx += d[i] * d[i], yy += d[i + lag] * d[i + lag];
  return xx > 0 && yy > 0 ? xy / std::sqrt(xx * yy) : 0;
}
}  // namespace

Heard Which::look(const cf *iq, size_t n, double fs, double shift_hz) {
  Heard h;
  const int m = static_cast<int>(std::lround(fs / kFs));  // input samples to one of _z
  if (m < 1 || std::fabs(fs - m * kFs) > 1 || n < static_cast<size_t>(4 * m)) return h;
  cf dc = 0;  // the chip's own
  for (size_t i = 0; i < n; i++) dc += iq[i];
  dc /= static_cast<float>(n);
  // the carrier to 0 Hz, and a running sum over 0.1 us (its null at 10 MHz)
  const std::complex<double> turn = std::polar(1.0, -2 * M_PI * shift_hz / fs);
  std::complex<double> lo = 1;
  _z.assign(n / m, cf(0));
  cf before = 0;
  for (size_t k = 0; k < _z.size(); k++) {
    cf sum = 0;
    for (int j = 0; j < m; j++) {
      sum += (iq[k * m + j] - dc) * cf(lo);
      lo *= turn;
    }
    _z[k] = sum + before;
    before = sum;
    if ((k & 1023) == 0) lo /= std::abs(lo);
  }
  h.hdz = symbols(_z, 27e6);
  h.hdz_narrow = symbols(_z, 17e6);

  // the video: how far the signal turns from sample to sample (its sine will do), the mean over a line taken off
  constexpr int kLine = static_cast<int>(kFs / kDec * 64e-6);  // 160: PAL's; NTSC's is 158.9
  _d.clear();
  for (size_t i = 1; i + kDec <= _z.size(); i += kDec) {
    float s = 0;
    for (int j = 0; j < kDec; j++) {
      const cf a = _z[i + j - 1], b = _z[i + j];
      const float p = std::sqrt(std::norm(a) * std::norm(b));
      if (p > 0) s += (b.imag() * a.real() - b.real() * a.imag()) / p;
    }
    _d.push_back(s);
  }
  if (_d.size() < 10 * static_cast<size_t>(kLine)) return h;
  std::vector<float> flat(_d.size() - kLine);
  double sum = 0;
  for (int i = 0; i < kLine; i++) sum += _d[i];
  for (size_t i = 0; i < flat.size(); i++) {
    flat[i] = _d[i + kLine / 2] - static_cast<float>(sum / kLine);
    sum += _d[i + kLine] - _d[i];
  }
  const double line = std::max(repeats(flat, kLine), repeats(flat, kLine - 1));
  const double half = std::max(repeats(flat, kLine / 2), repeats(flat, kLine / 2 - 1));
  h.analog = std::max(0.0, line - std::max(0.0, half));
  return h;
}

}  // namespace arx
