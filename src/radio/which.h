// Which video system is on the channel, from the samples alone (Slots page: System Auto). A watch that has no picture
// asks every now and then, whichever decoder it runs:
//  - HDZero: every OFDM symbol starts with a copy of its own end (the cyclic prefix), so the samples agree with those
//    one symbol body (37.9 us; narrow band 60.2 us) later at one place in the symbol period, and nowhere else.
//    fpvDROID tells HDZero's two bands apart the same way (kepyur's dsp/hdz/band.h). Against analog that is not enough:
//    a video line is 13/8 (NTSC) or 18/11 (PAL) symbols long, so a still picture agrees with itself at some places
//    too. But analog does so just as well a microsecond earlier or later, and at several places: both come off.
//  - Analog: the demodulated video repeats from line to line (its sync pulses always do), and not from half a line to
//    the next, which a slow wander would.
// Noise, an empty channel or a carrier without video is neither, and changes nothing.
#pragma once
#include <complex>
#include <cstddef>
#include <vector>

namespace arx {

struct Heard {
  double hdz = 0, hdz_narrow = 0;  // 0 (not there) .. 1: HDZero's wide band, and its narrow one (540p60)
  double analog = 0;               // 0 .. 1
  static constexpr double kHdz = 0.35, kAnalog = 0.25;  // there from here on (tools/test_which.cpp)
  bool is_hdz() const { return hdz >= kHdz || hdz_narrow >= kHdz; }
  bool is_analog() const { return analog >= kAnalog; }
};

// One stretch of samples (fs 20 or 40 MS/s, the channel's carrier at shift_hz); kSeconds of them are plenty.
class Which {
public:
  static constexpr double kSeconds = 0.0065;
  Heard look(const std::complex<float> *iq, size_t n, double fs, double shift_hz);

private:
  std::vector<std::complex<float>> _z;  // 20 MS/s, the carrier at 0 Hz, about +-5 MHz of it
  std::vector<float> _d;                // the demodulated video, 2.5 MS/s
};

}  // namespace arx
