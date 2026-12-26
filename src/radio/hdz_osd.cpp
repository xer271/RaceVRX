#include "hdz_osd.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <mutex>

namespace kp {

namespace {

std::mutex g_font_m;
std::shared_ptr<const HdzOsdFont> g_font;

// A Windows bitmap file of 24 or 32 bits a pixel, not compressed, as 0xAARRGGBB (all opaque), line 0 at the top
// (fpvDROID desktop/shell/osd_font.cpp read_bmp)
bool read_bmp(const uint8_t *file, size_t bytes, int &w_out, int &h_out, std::vector<uint32_t> &argb) {
  const auto u32 = [file](size_t at) {
    return uint32_t(file[at]) | uint32_t(file[at + 1]) << 8 | uint32_t(file[at + 2]) << 16 | uint32_t(file[at + 3]) << 24;
  };
  constexpr size_t kHeaders = 14 + 40;  // BITMAPFILEHEADER, BITMAPINFOHEADER
  if (!file || bytes < kHeaders || file[0] != 'B' || file[1] != 'M' || u32(14) < 40) return false;
  const uint32_t from = u32(10), bits = u32(28) & 0xffff, compression = u32(30);
  const int32_t w = static_cast<int32_t>(u32(18)), h = static_cast<int32_t>(u32(22));  // h < 0: line 0 comes first
  constexpr int32_t kMost = 1 << 14;
  if (w <= 0 || w > kMost || h == 0 || h > kMost || h < -kMost || (bits != 24 && bits != 32) || compression != 0)
    return false;
  const size_t each = bits / 8, line = (size_t(w) * each + 3) / 4 * 4, lines = size_t(std::abs(h));
  if (from > bytes || (bytes - from) / line < lines) return false;
  argb.assign(size_t(w) * lines, 0);
  for (size_t y = 0; y < lines; y++) {
    const uint8_t *p = file + from + line * (h > 0 ? lines - 1 - y : y);
    for (size_t x = 0; x < size_t(w); x++, p += each)
      argb[y * size_t(w) + x] = 0xff000000u | uint32_t(p[2]) << 16 | uint32_t(p[1]) << 8 | p[0];
  }
  w_out = w, h_out = static_cast<int>(lines);
  return true;
}

// Area weights from n_src samples to n_dst over the same span: dst i covers src [i * s, (i + 1) * s), s = src / dst
void make_taps(std::vector<int> &first, std::vector<int> &n, std::vector<float> &wt, int n_src, int n_dst) {
  first.assign(n_dst, 0), n.assign(n_dst, 0), wt.assign(size_t(n_dst) * 4, 0.f);
  const double s = double(n_src) / n_dst;
  for (int i = 0; i < n_dst; i++) {
    const double a = i * s, b = (i + 1) * s;
    const int j0 = std::clamp(static_cast<int>(std::floor(a)), 0, n_src - 1);
    const int j1 = std::clamp(static_cast<int>(std::ceil(b)), j0 + 1, n_src);
    first[i] = j0;
    int k = 0;
    for (int j = j0; j < j1 && k < 4; j++) {
      const double o = std::min<double>(j + 1, b) - std::max<double>(j, a);
      if (o > 1e-9) wt[size_t(i) * 4 + k++] = static_cast<float>(o / s);
      else if (k == 0) first[i] = j + 1;  // (a sliver at the start: skipped)
    }
    n[i] = k;
  }
}

}  // namespace

bool hdz_osd_load_font(const uint8_t *file, size_t bytes) {
  int w = 0, h = 0;
  std::vector<uint32_t> argb;
  using F = HdzOsdFont;
  if (!read_bmp(file, bytes, w, h, argb) || w < F::kGlyphsAcross * F::kGlyphW || h < (F::kGlyphs / F::kGlyphsAcross) * F::kGlyphH)
    return false;
  auto f = std::make_shared<HdzOsdFont>();
  f->px.resize(size_t(F::kGlyphs) * F::kGlyphH * F::kGlyphW);
  for (int g = 0; g < F::kGlyphs; g++)
    for (int y = 0; y < F::kGlyphH; y++)
      for (int x = 0; x < F::kGlyphW; x++) {
        const uint32_t p = argb[size_t(g / F::kGlyphsAcross * F::kGlyphH + y) * w + g % F::kGlyphsAcross * F::kGlyphW + x];
        const uint32_t rgb = p & 0xffffff;
        f->px[(size_t(g) * F::kGlyphH + y) * F::kGlyphW + x] =
            rgb == 0x7f7f7f || (p >> 24) == 0 ? 0 : 0xff000000u | (rgb & 0xff) << 16 | (rgb & 0xff00) | rgb >> 16;
      }
  std::lock_guard<std::mutex> l(g_font_m);
  g_font = std::move(f);
  return true;
}

bool hdz_osd_load_font(const std::filesystem::path &bmp) {
  std::ifstream in(bmp, std::ios::binary);
  if (!in) return false;
  const std::vector<uint8_t> file((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  return hdz_osd_load_font(file.data(), file.size());
}

std::shared_ptr<const HdzOsdFont> hdz_osd_font() {
  std::lock_guard<std::mutex> l(g_font_m);
  return g_font;
}

void HdzOsd::draw(const hdz::Osd &osd, const hdz::Mode &m, const uint8_t *src, uint8_t *dst, int y0, int y1) {
  const int w = m.w, h = m.h;
  y0 = std::clamp(y0, 0, h), y1 = std::clamp(y1, y0, h);
  const size_t line = size_t(w) * 4;
  if (src != dst) std::memcpy(dst + y0 * line, src + y0 * line, (y1 - y0) * line);
  // brought up to the data link once a picture (at its first lines), so that all of a picture has the same OSD
  if (y0 == 0 || w != _w || h != _h) update(osd, w, h);
  if (!_font || _drawn.cols <= 0) return;
  for (int y = y0; y < y1; y++) {
    const int x0 = _x0[y], x1 = _x1[y];
    if (x0 >= x1) continue;
    const uint8_t *o = _over.data() + (size_t(y) * w + x0) * 4;
    uint8_t *p = dst + (size_t(y) * w + x0) * 4;
    for (int x = x0; x < x1; x++, o += 4, p += 4) {
      const unsigned a = o[3];
      if (!a) continue;
      if (a == 255) {
        p[0] = o[0], p[1] = o[1], p[2] = o[2];
      } else {
        const unsigned keep = 255 - a;
        for (int c = 0; c < 3; c++) p[c] = static_cast<uint8_t>(std::min(255u, o[c] + (p[c] * keep + 127) / 255));
      }
    }
  }
}

void HdzOsd::update(const hdz::Osd &osd, int w, int h) {
  const std::shared_ptr<const HdzOsdFont> font = hdz_osd_font();
  bool all = false;
  if (w != _w || h != _h) {
    _w = w, _h = h;
    _over.assign(size_t(w) * h * 4, 0);
    _x0.assign(h, w), _x1.assign(h, 0);
    make_taps(_tx.first, _tx.n, _tx.w, kScreenW, w);
    make_taps(_ty.first, _ty.n, _ty.w, kScreenH, h);
    _drawn = {};  // (and the screen too, below)
    _font = nullptr;
  }
  if (font != _font || osd.cols != _drawn.cols || osd.rows != _drawn.rows) {
    // another font or grid: the screen anew, every row that is not empty still to draw
    _font = font;
    _screen.assign(size_t(kScreenW) * kScreenH * 4, 0);
    _sx0.assign(kScreenH, kScreenW), _sx1.assign(kScreenH, 0);
    _drawn = {};
    _drawn.cols = osd.cols, _drawn.rows = osd.rows;
    all = true;
  }
  if (!_font || osd.cols <= 0 || osd.rows <= 0 || osd.cols > hdz::Osd::COLS || osd.rows > hdz::Osd::ROWS) {
    if (all) scale_lines(0, kScreenH);  // (clears the overlay)
    return;
  }
  int lo = kScreenH, hi = 0;  // the screen's lines drawn again
  for (int r = 0; r < osd.rows; r++) {
    if (!std::memcmp(osd.cell[r], _drawn.cell[r], sizeof osd.cell[r])) continue;
    screen_row(osd, r);
    std::memcpy(_drawn.cell[r], osd.cell[r], sizeof osd.cell[r]);
    const int top = row_top(osd, r);
    lo = std::min(lo, top), hi = std::max(hi, top + HdzOsdFont::kGlyphH);
  }
  if (all) lo = 0, hi = kScreenH;
  if (lo < hi) scale_lines(lo, hi);
}

int HdzOsd::row_top(const hdz::Osd &osd, int r) {
  return (osd.rows == 18 ? 40 : kScreenH / 2 - osd.rows * HdzOsdFont::kGlyphH / 2) + r * HdzOsdFont::kGlyphH;
}

void HdzOsd::screen_row(const hdz::Osd &osd, int r) {
  using F = HdzOsdFont;
  static_assert(hdz::Osd::ROWS * F::kGlyphH <= kScreenH && hdz::Osd::COLS * F::kGlyphW <= kScreenW);
  constexpr size_t kLine = size_t(kScreenW) * 4;
  const int top = row_top(osd, r), left = osd.cols == 50 ? 20 : kScreenW / 2 - osd.cols * F::kGlyphW / 2;
  uint8_t *at = _screen.data() + top * kLine;
  std::memset(at, 0, F::kGlyphH * kLine);
  int c0 = osd.cols, c1 = 0;  // the row's characters: [c0, c1)
  for (int c = 0; c < osd.cols; c++) {
    const int v = osd.cell[r][c] & (F::kGlyphs - 1);
    if (v == 0) continue;
    c0 = std::min(c0, c), c1 = c + 1;
    const uint32_t *glyph = &_font->px[size_t(v) * F::kGlyphH * F::kGlyphW];
    uint8_t *g = at + size_t(left + c * F::kGlyphW) * 4;
    for (int y = 0; y < F::kGlyphH; y++) std::memcpy(g + y * kLine, glyph + y * F::kGlyphW, F::kGlyphW * 4);
  }
  for (int y = top; y < top + F::kGlyphH; y++) {
    _sx0[y] = c0 < c1 ? left + c0 * F::kGlyphW : kScreenW;
    _sx1[y] = c0 < c1 ? left + c1 * F::kGlyphW : 0;
  }
}

void HdzOsd::scale_lines(int lo, int hi) {
  const int w = _w, h = _h;
  if (w <= 0 || h <= 0) return;
  // the picture's lines that take any of the screen's lines [lo, hi)
  const int oy0 = std::clamp(static_cast<int>(std::floor(double(lo) * h / kScreenH)) - 1, 0, h);
  const int oy1 = std::clamp(static_cast<int>(std::ceil(double(hi) * h / kScreenH)) + 1, oy0, h);
  const bool have = !_screen.empty();
  for (int oy = oy0; oy < oy1; oy++) {
    uint8_t *o = _over.data() + size_t(oy) * w * 4;
    if (_x0[oy] < _x1[oy]) std::memset(o + size_t(_x0[oy]) * 4, 0, size_t(_x1[oy] - _x0[oy]) * 4);
    _x0[oy] = w, _x1[oy] = 0;
    if (!have) continue;
    const int ny = _ty.n[oy], fy = _ty.first[oy];
    int sx0 = kScreenW, sx1 = 0;
    for (int k = 0; k < ny; k++) sx0 = std::min(sx0, _sx0[fy + k]), sx1 = std::max(sx1, _sx1[fy + k]);
    if (sx0 >= sx1) continue;
    const int ox0 = std::clamp(static_cast<int>(std::floor(double(sx0) * w / kScreenW)) - 1, 0, w);
    const int ox1 = std::clamp(static_cast<int>(std::ceil(double(sx1) * w / kScreenW)) + 1, ox0, w);
    int x0 = w, x1 = 0;
    for (int ox = ox0; ox < ox1; ox++) {
      const int nx = _tx.n[ox], fx = _tx.first[ox];
      float acc[4] = {0, 0, 0, 0};
      for (int ky = 0; ky < ny; ky++) {
        const float wy = _ty.w[size_t(oy) * 4 + ky];
        const uint8_t *s = _screen.data() + (size_t(fy + ky) * kScreenW + fx) * 4;
        for (int kx = 0; kx < nx; kx++, s += 4) {
          if (!s[3]) continue;  // clear: adds nothing (opaque pixels: premultiplied is themselves)
          const float ww = wy * _tx.w[size_t(ox) * 4 + kx];
          acc[0] += ww * s[0], acc[1] += ww * s[1], acc[2] += ww * s[2], acc[3] += ww * 255.f;
        }
      }
      if (acc[3] < 0.5f) continue;
      uint8_t *d = o + size_t(ox) * 4;
      for (int c = 0; c < 4; c++) d[c] = static_cast<uint8_t>(std::min(255.f, acc[c] + 0.5f));
      x0 = std::min(x0, ox), x1 = ox + 1;
    }
    _x0[oy] = x0, _x1[oy] = x1;
  }
}

}  // namespace kp
