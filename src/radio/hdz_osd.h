// RaceVRX: HDZero's OSD (the flight controller's characters, which the VTX sends beside the picture on its data link:
// kepyur dsp/hdz/datalink.h) drawn onto the decoded pictures, so that it is in every feed: the app, OBS, the cameras,
// Trackside and the recordings. HDZero does not put the OSD in the picture: the goggles draw it from that data.
//
// Ported from fpvDROID by Auburn (github.com/Auburn/fpvDROID, native/dsp/hdz/osd_draw.*, GPL-2.0), which draws it as a
// layer the GPU lays over the picture. RaceVRX has no such layer, so the layer is laid on here, on the CPU:
// - The layer is the goggles' own screen, 1280 x 720, laid out as the HDZero goggles lay it out (hdzero-goggle
//   src/core/osd.c): the 50 x 18 grid at (20, 40), any other grid (53 x 20) centred, in glyphs of 24 x 36 px as the
//   font has them. Only the OSD rows that changed are drawn again.
// - It is stretched over the whole picture (as fpvDROID's GPU does), area-weighted, so that a glyph keeps every stroke
//   in the smaller pictures (720 x 536: 13.5 x 26.8 px a glyph) and is smooth in the larger ones.
// - The font is the goggles' Betaflight font (BTFL_000.bmp from hdzero-goggle, MIT: 16 x 32 glyphs of 24 x 36, the
//   second 256 the font's second page; grey 7f7f7f is transparent). With no font nothing is drawn.
#pragma once
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <vector>

#include "datalink.h"
#include "mode.h"

namespace kp {

// The font, shared by every receiver; any thread
struct HdzOsdFont {
  static constexpr int kGlyphW = 24, kGlyphH = 36, kGlyphsAcross = 16, kGlyphs = 512;
  std::vector<uint32_t> px;  // kGlyphs x kGlyphH x kGlyphW, each 0 (transparent) or 0xff000000 | B << 16 | G << 8 | R
};
// A Windows bitmap file (24 or 32 bits a pixel, not compressed) of at least 16 x 32 glyphs; false: none could be read
bool hdz_osd_load_font(const std::filesystem::path &bmp);
bool hdz_osd_load_font(const uint8_t *file, size_t bytes);
std::shared_ptr<const HdzOsdFont> hdz_osd_font();

// One receiver's OSD over its pictures: the decode thread's.
class HdzOsd {
public:
  static constexpr int kScreenW = 1280, kScreenH = 720;  // the goggles' screen

  // Lines y0 <= y < y1 of a picture of mode m were just decoded into src (the whole picture, RGBX): written to dst
  // (the same size), with the OSD as osd has it now laid over them. Pictures come whole or in strips, top to bottom.
  void draw(const hdz::Osd &osd, const hdz::Mode &m, const uint8_t *src, uint8_t *dst, int y0, int y1);
  void clear() { _w = 0; }  // forget what was drawn (another transmitter)

private:
  void update(const hdz::Osd &osd, int w, int h);
  static int row_top(const hdz::Osd &osd, int r);  // the screen's first line of OSD row r
  void screen_row(const hdz::Osd &osd, int r);
  void scale_lines(int lo, int hi);  // the screen's lines [lo, hi) changed: the picture's lines over them again

  std::shared_ptr<const HdzOsdFont> _font;
  std::vector<uint8_t> _screen;  // kScreenW x kScreenH RGBA, each pixel clear (0) or opaque
  std::vector<int> _sx0, _sx1;   // per screen line: the columns with characters, [sx0, sx1)
  hdz::Osd _drawn;               // the grid and the rows on _screen
  int _w = 0, _h = 0;            // the picture's size the overlay is for (0: none yet)
  std::vector<uint8_t> _over;    // _w x _h: R, G, B premultiplied, then alpha
  std::vector<int> _x0, _x1;     // per picture line: the columns the overlay covers, [x0, x1) (x0 >= x1: none)
  // area weights from screen to picture, per axis: for output i, src [_first[i], _first[i] + _n[i]) and their weights
  struct Taps {
    std::vector<int> first, n;
    std::vector<float> w;  // 4 a output (no output takes more than 3 at these sizes: 1280 / 720 < 2)
  } _tx, _ty;
};

}  // namespace kp
