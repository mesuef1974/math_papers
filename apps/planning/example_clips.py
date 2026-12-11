"""تحميل مقصوصات أمثلة الكتاب من مجلد محلي خارج المستودع إلى مدخلات العرض.

المجلد يضعه المعلم محليًا (صفحات الدليل محتوى محميّ لا يدخل المستودع ولا Railway)، وبنيته من أداة القص: `index.json` يربط
كل درس بأمثلته (`n`, `file`, `cont` = ملفات تتمة «تابع المثال n») وبجانبه ملفات PNG. هنا قراءة وتحقق فقط: لا نص من الكتاب
ولا اختيار محتوى. الناقص لا يُخمَّن: مثال بلا ملف يُحذف، وملف مذكور غير موجود أو درس غير مفهرس خطأ.

وفيه قسمة المثال خطواتٍ (قرار المالك 2026-12-11، `CUT_RULE`): كل خطوة تُعرض بعرض منطقتها كله (`fills_width`)، فيُقص المقطع
عند فراغ أبيض بين سطوره؛ والصورة نفسها لا تُعدَّل. مواضع القص تُحسب مرة عند النشر (`find_cuts`، تُخزَّن في `Asset.cuts` مع
قاعدتها `Asset.cut_rule`) ويقصّ العرض عندها.

وفيه ضمّ الأجزاء المتتالية: ما يسعه عرض المنطقة مكدَّسًا يُضمّ في PNG واحدة فيُعرض في شريحة واحدة. وما حُسب بالقاعدة الأولى
(`LEGACY_CUT_RULE`) يُضمّ بها: التتمة التي لا تبلغ وحدها حد S7 القديم تلحق بما قبلها.
"""

from __future__ import annotations

import json
import struct
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

from .domain.deck import CUT_RULE, LEGACY_CUT_RULE, DeckError, ExampleClip
from .png_stack import blank_rows, frame_columns, slice_png, stack_png
from .pptx_checks import MIN_CLIP_SHARE
from .pptx_export import CONTENT_BOX, STEP_MIN_PX, fills_width, fit, step_height

INDEX_NAME = "index.json"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MERGE_GAP_SHARE = 0.015  # الفاصل الأبيض بين الجزأين المضمومين من عرض الصورة
MIN_GAP_SHARE = 0.008  # أضيق فراغ يُقص عنده من عرض الصورة (أوسع من الفراغ بين أجزاء الرمز الواحد)


class Piece(NamedTuple):
    """جزء من مقطع بعد قصّه: أبعاده والقاعدة التي قُصّ بها (منها قرار ضمّه)."""

    width: int
    height: int
    rule: int = CUT_RULE


def png_size(png: bytes) -> tuple[int, int]:
    """أبعاد PNG من ترويسة IHDR بلا مكتبة صور."""
    if not png.startswith(PNG_SIGNATURE) or png[12:16] != b"IHDR" or len(png) < 24:
        raise DeckError("ملف المقصوص ليس PNG صالحًا")
    return struct.unpack(">II", png[16:24])


def _read(root: Path, name: str, n: int, part: int) -> ExampleClip:
    path = root / name
    if path.parent != root:
        raise DeckError(f"اسم ملف مقصوص خارج المجلد: {name}")
    try:
        png = path.read_bytes()
    except OSError as exc:
        raise DeckError(f"ملف المقصوص مفقود: {name}") from exc
    width, height = png_size(png)
    return ExampleClip(n=n, png=png, width_px=width, height_px=height, part=part)


def load_example_clips(root: str | Path, lesson: str) -> tuple[ExampleClip, ...]:
    """مقصوصات الدرس مرتبة بالرقم فتتمته؛ المثال بلا ملف مقصوص يُحذف ولا يُرسم له شيء."""
    base = Path(root)
    try:
        index = json.loads((base / INDEX_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DeckError(f"فهرس المقصوصات غير مقروء في {base}") from exc
    if lesson not in index:
        raise DeckError(f"الدرس {lesson} غير مفهرس في المقصوصات")
    clips: list[ExampleClip] = []
    for entry in index[lesson]:
        if not entry.get("file"):
            continue
        clips.append(_read(base, entry["file"], entry["n"], 1))
        clips.extend(
            _read(base, name, entry["n"], part) for part, name in enumerate(entry.get("cont") or [], start=2)
        )
    return tuple(sorted(clips, key=lambda c: (c.n, c.part)))


# ---- قسمة المثال خطوات ----


def _gaps(blank: Sequence[bool], least: int) -> list[tuple[int, int]]:
    """كل فراغ داخلي ارتفاعه `least` صفًّا فأكثر: (منتصفه، ارتفاعه). هامشا الصورة العلوي والسفلي لا يُقص عندهما."""
    out, start = [], None
    for y, white in enumerate(blank):
        if white:
            start = y if start is None else start
        else:
            if start and y - start >= least:
                out.append(((start + y) // 2, y - start))
            start = None
    return out


def _plan(gaps: Sequence[tuple[int, int]], height: int, tallest: int) -> list[int]:
    """مواضع القص من الفراغات بأقل عدد من الخطوات كل منها حتى `tallest`، ثم عند أوسع الفراغات (أضيق فراغ يُقص عنده أوسع ما
    يمكن، فيُقص بين الفقرات والخطوات قبل ما بين سطري فقرة)، ثم بأكبر مجموع لها. ما بين فراغين متتاليين لا يُقص أبدًا: الكتلة
    الأطول من `tallest` بلا فراغ فيها (رسم أو جدول) خطوة واحدة وحدها.

    برمجة ديناميكية على المواضع (البداية والفراغات والنهاية): لكل موضع أفضل (عدد الخطوات، -أضيق فراغ، -مجموع الفراغات)."""
    edges = [(0, 0), *gaps, (height, 0)]
    last = len(edges) - 1
    unbounded = height + 1  # أضيق فراغ قبل أي قص
    best: list[tuple[int, int, int]] = [(0, -unbounded, 0)] + [(0, 0, 0)] * last
    back = [0] * len(edges)
    for j in range(1, len(edges)):
        y, size = edges[j]
        size = unbounded if j == last else size
        options = []
        for i in range(j - 1, -1, -1):
            if i < j - 1 and y - edges[i][0] > tallest:
                break
            pieces, narrow, total = best[i]
            options.append(((pieces + 1, -min(-narrow, size), total - (0 if j == last else size)), i))
        best[j], back[j] = min(options)
    cuts, j = [], back[last]
    while j:
        cuts.append(edges[j][0])
        j = back[j]
    return cuts[::-1]


def _worst(width: int, height: int, cuts: Sequence[int]) -> int:
    """ارتفاع أطول كتلة لا تُعرض بعرض منطقة الخطوة (0 بلا كتلة)."""
    return max((h for w, h, _ in piece_sizes(width, height, cuts) if not fills_width(w, h)), default=0)


def find_cuts(png: bytes) -> tuple[int, ...]:
    """صفوف قص المقطع خطواتٍ كل منها بعرض منطقة الخطوة (`step_height`): () لا يحتاج قصًّا.

    والكتلة الأطول من ذلك بلا فراغ أبيض فيها (رسم أو جدول) خطوة واحدة تُعرض بارتفاع المنطقة (`blocks`). وحين تبقى كتلة يعيد
    المحاولة متجاهلًا أعمدة الإطار الدائمة (`frame_columns`)، ويأخذها إن قصّرت أطول كتلة."""
    width, height = png_size(png)
    tallest = step_height(width)
    if height <= tallest:
        return ()
    least = max(2, round(MIN_GAP_SHARE * width))
    cuts = _plan(_gaps(blank_rows(png), least), height, tallest)
    worst = _worst(width, height, cuts)
    if worst and (frame := frame_columns(png)):
        framed = _plan(_gaps(blank_rows(png, skip=frame), least), height, tallest)
        if _worst(width, height, framed) < worst:
            cuts = framed
    return tuple(cuts)


def piece_sizes(width: int, height: int, cuts: Sequence[int] | None, rule: int = CUT_RULE) -> list[Piece]:
    """أجزاء المقطع من أبعاده ومواضع قصه وقاعدتها (من الفهرس بلا قراءة صور)."""
    edges = [0, *(cuts or ()), height]
    return [Piece(width, b - a, rule) for a, b in zip(edges, edges[1:], strict=False)]


def blocks(width: int, height: int, cuts: Sequence[int] | None) -> int:
    """أجزاء المقطع التي لا تُعرض بعرض منطقة الخطوة: كتل بلا فراغ أبيض يُقص عنده (يُبلَّغ عنها عند النشر)."""
    return sum(not fills_width(w, h) for w, h, _ in piece_sizes(width, height, cuts))


def _split(clip: ExampleClip) -> list[ExampleClip]:
    if not clip.cuts:
        return [clip]
    return [
        replace(clip, png=png, width_px=width, height_px=height, cuts=())
        for png, width, height in slice_png(clip.png, clip.cuts)
    ]


# ---- ضمّ الأجزاء المتتالية ----


def short_alone(width_px: int, height_px: int) -> bool:
    """القاعدة الأولى: المقطع الذي يحدّه عرض منطقة المحتوى فيقصر وحده عن حد S7 القديم (`MIN_CLIP_SHARE` من ارتفاعها)."""
    _, _, cx, cy = CONTENT_BOX
    return fit(width_px, height_px, cx, cy)[1] < MIN_CLIP_SHARE * cy


def stack_gap(width: int) -> int:
    """الفاصل الأبيض بين جزأين مضمومين، من عرض الصورة المضمومة."""
    return max(1, round(width * MERGE_GAP_SHARE))


def stacked(pieces: Sequence[Piece], width: int = 0) -> tuple[int, int]:
    """أبعاد الأجزاء مضمومة بترتيبها (`stack_png`): أعرضها (أو `width` إن زاد)، ومجموع ارتفاعاتها وفواصلها."""
    width = max(width, *(p.width for p in pieces))
    return width, sum(p.height for p in pieces) + (len(pieces) - 1) * stack_gap(width)


def shown_width(width: int, example_width: int) -> int:
    """عرض شريحة الخطوة بالقاعدة الجديدة: عرض صورتها، إلا الأضيق من `STEP_MIN_PX` (لا تبلغ دقة S7 بعرض منطقتها، كسطر تتمة ضيق)
    فتُوسَّع ببياض إلى أعرض أجزاء مثالها فتُعرض بمقياسه."""
    return width if width >= STEP_MIN_PX else max(width, example_width)


def _joins(group: Sequence[Piece], piece: Piece, example_width: int) -> bool:
    if any(p.rule != piece.rule for p in group):
        return False
    if piece.rule == LEGACY_CUT_RULE:
        return short_alone(piece.width, piece.height)
    members = [*group, piece]
    return fills_width(*stacked(members, shown_width(max(p.width for p in members), example_width)))


def merge_groups(pieces: Sequence[Piece]) -> list[list[int]]:
    """أجزاء المثال بترتيبها مجموعاتٍ كل منها شريحة: الجزء يلحق بما قبله ما دامت المجموعة مضمومةً (بعرضها المعروض
    `shown_width`) تُعرض بعرض منطقة الخطوة، وبالقاعدة الأولى تلحق التتمة القصيرة وحدها. الأول لا يلحق بشيء، ولا تُضمّ أجزاء
    قاعدتين. `pieces` أجزاء المثال كلها، فمنها عرضه.

    مصدر واحد للقرار: منه عدد شرائح المثال في التحضير (من أبعاد فهرس الأصول بلا قراءة صور) والضمّ نفسه."""
    example_width = max((p.width for p in pieces), default=0)
    groups: list[list[int]] = []
    for i, piece in enumerate(pieces):
        if groups and _joins([pieces[j] for j in groups[-1]], piece, example_width):
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def merge_short_continuations(clips: Sequence[ExampleClip]) -> tuple[ExampleClip, ...]:
    """مقاطع العرض من مقاطع المصدر: كل مقطع يُقص عند `cuts`، ثم الأجزاء التي يضمّها `merge_groups` تُكدَّس من المثال نفسه في
    PNG واحدة (بلا إعادة تحجيم، وبينها فاصل أبيض) فتصير شريحة واحدة، والأجزاء تُرقَّم متصلة؛ والخطوة الأضيق من أن تُعرض بعرض
    منطقتها تُوسَّع ببياض إلى عرض مثالها (`shown_width`). ما لا ضمّ فيه ولا توسيع يعود كما هو."""
    out: list[ExampleClip] = []
    for kind, n in sorted({(c.kind, c.n) for c in clips}):
        source = sorted((c for c in clips if c.kind == kind and c.n == n), key=lambda c: c.part)
        mine = [piece for clip in source for piece in _split(clip)]
        sizes = [Piece(c.width_px, c.height_px, c.rule) for c in mine]
        example_width = max(c.width_px for c in mine)
        for part, group in enumerate(merge_groups(sizes), start=1):
            members = [mine[i] for i in group]
            widest = max(c.width_px for c in members)
            target = widest if members[0].rule == LEGACY_CUT_RULE else shown_width(widest, example_width)
            if len(members) == 1 and target == widest:
                out.append(members[0] if members[0].part == part else replace(members[0], part=part))
                continue
            png, width, height = stack_png([c.png for c in members], stack_gap(target), target)
            out.append(
                ExampleClip(
                    n=n, png=png, width_px=width, height_px=height, part=part, kind=kind, rule=members[0].rule
                )
            )
    return tuple(out)
