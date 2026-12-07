"""حدود حروف خط TrueType من جداوله (`cmap` و`glyf` و`loca` و`hmtx`) بلا اعتمادية: بها يرسم OpenCV نص صورة Word بخط
الورقة المضمَّن نفسه، لا بخط Hershey (مراجعة #341، قرار المالك 2026-12-07).

يقرأ الحروف البسيطة وحدها (منحنيات تربيعية مسطّحة إلى مضلعات)، والحرف المركّب أو الغائب خطأ صريح؛ ومحارف ورقة
التظليل (الأرقام والحروف اللاتينية ومحارف رمز الورقة) بسيطة في Noto Naskh Arabic، يحرسها `test_outline_font.py`
بمطابقة Pillow. نقية بلا Django.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parents[1] / "word" / "assets" / "fonts"  # الخط الذي يضمّنه Word
BOLD = FONTS_DIR / "NotoNaskhArabic-Bold.ttf"
REGULAR = FONTS_DIR / "NotoNaskhArabic-Regular.ttf"
CURVE_STEPS = 8  # قطع مستقيمة لكل منحنى تربيعي


class GlyphError(ValueError):
    """محرف بلا حرف في الخط، أو حرف مركّب لا يقرؤه هذا القارئ."""


@dataclass(frozen=True)
class Glyph:
    advance: int  # بوحدات الخط
    contours: tuple[tuple[tuple[float, float], ...], ...]  # مضلعات بوحدات الخط، y للأعلى من خط الأساس
    box: tuple[int, int, int, int]  # xMin وyMin وxMax وyMax


def _flatten(points: list[tuple[int, int, bool]]) -> tuple[tuple[float, float], ...]:
    """كفاف تربيعي (نقاط على المنحنى وخارجه) إلى مضلع: بين نقطتين خارجه نقطة ضمنية في منتصفهما."""
    start = next((i for i, p in enumerate(points) if p[2]), None)
    if start is None:  # كل النقاط خارج المنحنى: البداية منتصف أول نقطتين
        (x0, y0, _), (x1, y1, _) = points[0], points[1]
        points = [((x0 + x1) / 2, (y0 + y1) / 2, True), *points]
        start = 0
    ordered = points[start:] + points[:start]
    out: list[tuple[float, float]] = [(float(ordered[0][0]), float(ordered[0][1]))]
    on = out[0]
    control: tuple[float, float] | None = None
    for x, y, on_curve in [*ordered[1:], ordered[0]]:
        if on_curve:
            if control is None:
                out.append((float(x), float(y)))
            else:
                out.extend(_quad(on, control, (x, y)))
                control = None
            on = (float(x), float(y))
        elif control is None:
            control = (float(x), float(y))
        else:
            mid = ((control[0] + x) / 2, (control[1] + y) / 2)
            out.extend(_quad(on, control, mid))
            on, control = mid, (float(x), float(y))
    return tuple(out[:-1]) if len(out) > 1 and out[-1] == out[0] else tuple(out)


def _quad(p0, p1, p2) -> list[tuple[float, float]]:
    pts = []
    for k in range(1, CURVE_STEPS + 1):
        t = k / CURVE_STEPS
        a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
        pts.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))
    return pts


class OutlineFont:
    def __init__(self, data: bytes) -> None:
        self.data = data
        count = struct.unpack(">H", data[4:6])[0]
        self.tables = {}
        for i in range(count):
            tag, _, offset, length = struct.unpack(">4sIII", data[12 + 16 * i : 28 + 16 * i])
            self.tables[tag.decode("latin-1")] = (offset, length)
        if "glyf" not in self.tables:
            raise GlyphError("الخط بلا جدول glyf (CFF غير مدعوم)")
        head = self.tables["head"][0]
        self.units_per_em = struct.unpack(">H", data[head + 18 : head + 20])[0]
        self._long_loca = struct.unpack(">h", data[head + 50 : head + 52])[0] == 1
        hhea = self.tables["hhea"][0]
        self._metrics = struct.unpack(">H", data[hhea + 34 : hhea + 36])[0]

    @classmethod
    def load(cls, path: Path) -> OutlineFont:
        return _load(str(path))

    @cached_property
    def _cmap(self) -> tuple:
        """جدول المحارف بالتنسيق 4 (يونيكود BMP) مقسَّمًا: النهايات والبدايات والفروق ومواضع الإزاحة."""
        cmap = self.tables["cmap"][0]
        d = self.data
        for i in range(struct.unpack(">H", d[cmap + 2 : cmap + 4])[0]):
            platform, encoding, offset = struct.unpack(">HHI", d[cmap + 4 + 8 * i : cmap + 12 + 8 * i])
            sub = cmap + offset
            if (platform, encoding) in ((3, 1), (0, 3)) and struct.unpack(">H", d[sub : sub + 2])[0] == 4:
                seg2 = struct.unpack(">H", d[sub + 6 : sub + 8])[0]
                seg = seg2 // 2
                ends = struct.unpack(f">{seg}H", d[sub + 14 : sub + 14 + seg2])
                starts = struct.unpack(f">{seg}H", d[sub + 16 + seg2 : sub + 16 + 2 * seg2])
                deltas = struct.unpack(f">{seg}h", d[sub + 16 + 2 * seg2 : sub + 16 + 3 * seg2])
                at = sub + 16 + 3 * seg2
                ranges = struct.unpack(f">{seg}H", d[at : at + seg2])
                return ends, starts, deltas, ranges, at
        raise GlyphError("الخط بلا جدول محارف بالتنسيق 4")

    def glyph_id(self, char: str) -> int:
        ends, starts, deltas, ranges, at = self._cmap
        code = ord(char)
        for k, end in enumerate(ends):
            if starts[k] <= code <= end:
                if ranges[k] == 0:
                    gid = (code + deltas[k]) & 0xFFFF
                else:
                    pos = at + 2 * k + ranges[k] + 2 * (code - starts[k])
                    raw = struct.unpack(">H", self.data[pos : pos + 2])[0]
                    gid = (raw + deltas[k]) & 0xFFFF if raw else 0
                if gid:
                    return gid
                break
        raise GlyphError(f"لا حرف في الخط للمحرف {char!r}")

    def _advance(self, gid: int) -> int:
        hmtx = self.tables["hmtx"][0]
        index = min(gid, self._metrics - 1)
        return struct.unpack(">H", self.data[hmtx + 4 * index : hmtx + 4 * index + 2])[0]

    def glyph(self, char: str) -> Glyph:
        return self._glyph(char)

    @lru_cache(maxsize=256)  # noqa: B019 — الخط محمّل مرة لكل ملف (`_load`)، فالتخزين بقدر محارفه
    def _glyph(self, char: str) -> Glyph:
        gid = self.glyph_id(char)
        loca, glyf, d = self.tables["loca"][0], self.tables["glyf"][0], self.data
        if self._long_loca:
            start, end = struct.unpack(">II", d[loca + 4 * gid : loca + 4 * gid + 8])
        else:
            a, b = struct.unpack(">HH", d[loca + 2 * gid : loca + 2 * gid + 4])
            start, end = 2 * a, 2 * b
        if end <= start:  # حرف بلا رسم (المسافة)
            return Glyph(self._advance(gid), (), (0, 0, 0, 0))
        p = glyf + start
        contours_count, x_min, y_min, x_max, y_max = struct.unpack(">hhhhh", d[p : p + 10])
        if contours_count < 0:
            raise GlyphError(f"حرف مركّب للمحرف {char!r}")
        p += 10
        ends = struct.unpack(f">{contours_count}H", d[p : p + 2 * contours_count])
        p += 2 * contours_count
        p += 2 + struct.unpack(">H", d[p : p + 2])[0]  # تعليمات التلميح
        total = ends[-1] + 1 if ends else 0
        flags: list[int] = []
        while len(flags) < total:
            flag = d[p]
            p += 1
            flags.append(flag)
            if flag & 0x08:
                flags.extend([flag] * d[p])
                p += 1
        xs, p = _coords(d, p, flags, short=0x02, same=0x10)
        ys, p = _coords(d, p, flags, short=0x04, same=0x20)
        contours, first = [], 0
        for last in ends:
            points = [(xs[i], ys[i], bool(flags[i] & 0x01)) for i in range(first, last + 1)]
            if len(points) >= 2:
                contours.append(_flatten(points))
            first = last + 1
        return Glyph(self._advance(gid), tuple(contours), (x_min, y_min, x_max, y_max))

    def advance(self, text: str) -> int:
        return sum(self.glyph(ch).advance for ch in text)

    def ink(self, text: str) -> tuple[float, float, float, float]:
        """صندوق حبر النص مصفوفًا من خط الأساس بتقدّم حروفه، بوحدات الخط (y للأعلى)."""
        x, boxes = 0, []
        for ch in text:
            glyph = self.glyph(ch)
            if glyph.contours:
                x0, y0, x1, y1 = glyph.box
                boxes.append((x + x0, y0, x + x1, y1))
            x += glyph.advance
        if not boxes:
            return (0.0, 0.0, 0.0, 0.0)
        return (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        )


def _coords(d: bytes, p: int, flags: list[int], *, short: int, same: int) -> tuple[list[int], int]:
    values, value = [], 0
    for flag in flags:
        if flag & short:
            delta = d[p]
            p += 1
            value += delta if flag & same else -delta
        elif not flag & same:
            value += struct.unpack(">h", d[p : p + 2])[0]
            p += 2
        values.append(value)
    return values, p


@lru_cache(maxsize=4)
def _load(path: str) -> OutlineFont:
    return OutlineFont(Path(path).read_bytes())
