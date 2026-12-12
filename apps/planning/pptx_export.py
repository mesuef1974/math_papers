"""تصدير عرض الحصة `PeriodDeck` إلى PPTX من اليمين لليسار: كاتب OOXML بـzipfile بلا تبعية جديدة (python-pptx خارج lockfile).

شريحة 16:9 بهوية «أوراق»: العنابي للشريط والعناوين، والذهبي خطًّا زخرفيًا فقط، والحبر الداكن للنص على الأبيض. الاتجاه RTL
على مستوى العرض (`rtl="1"`) وفي كل فقرة. العناوين بخط Cairo (خط الهوية) والنص بـArial. مقطع المثال يملأ منطقة المحتوى
بنسبته، ونصه البديل رقم المثال وصفحته، وجانب المعلم (الطور والدقائق والعمق والتمايز) في ملاحظات المتحدث لا على الشريحة.
رسم البند صورة `render_graph` نفسها: النص في بداية السطر والصورة في نهايته. البدائل في خانات تحت السؤال (المحور 2، قرار
المالك 2026-12-11): النصية شبكة 2×2 بخط أكبر أو صفوف بتخطيط `check_items.option_layout`، والرسومية شبكة 2×2 بحروفها ورسم
السؤال إن وُجد في نهاية السطر بجانبها، وبجانب الرسم المعطى صفوف. وفي التذكّر والتحقّق سطر «اختر ثم برّر» تحت السؤال وإطار
حول خانة الإجابة الصحيحة يظهر بالنقر (مؤثر «ظهور» في `p:timing`)، وشريحة التقييم الذاتي أهداف الحصة فوق درجات السلّم.
وتحت شريط العنوان مؤقت الشريحة: شريط يتناقص بدقائقها بمؤثر «مسح» يبدأ معها، ولا تقفزه نقرة الكشف (`_timing`).
المخرج حتمي: طوابع الأرشيف ثابتة فيخرج الملف نفسه من العرض نفسه. معايير الملف (S7 وS8 وS12 وS15 وS16 وS17 وS18) في
`pptx_checks.py`.
"""

from __future__ import annotations

import itertools
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from apps.papers.word.builder import COPYRIGHT_NAME
from apps.papers.word.graph_png import render_graph
from apps.papers.word.omml import M_NS, MATH_FONT, W_NS, WORD_RUN_PROPS, to_omml

from .domain.check_items import GRAPH_LINE_CHARS, ITEM_LINE_CHARS, MAX_ITEM_LINES, OPTION_LETTERS, text_lines
from .domain.deck import (
    LEGACY_CUT_RULE,
    PERIOD_TEXT,
    SELF_LEVELS,
    STAGE_SHORT,
    PeriodDeck,
    PeriodSlide,
    minutes_badge,
)
from .domain.graph_alt import graph_alt
from .domain.slide_math import display, segments

WIDTH, HEIGHT = 12192000, 6858000  # 13.333in × 7.5in
EMU_PER_INCH = 914400
MIN_CLIP_DPI = 150  # دقة المقطع الدنيا بملء الشاشة (S7)
EMU_PER_CM = 360000
TEXT_INSET = 91440  # حاشية مربع النص يمينًا ويسارًا
BULLET_MARGIN = 457200  # هامش فقرة النقطة من بدايتها
BRAND, GOLD, INK, WHITE = "8E2433", "DB943C", "1F2430", "FFFFFF"  # BRAND = --color-brand في print.css
PALETTE = frozenset({BRAND, GOLD, INK, WHITE})
SVG_NS = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
FONT = "Arial"
TITLE_FONT = "Cairo"
LOCKUP = Path(__file__).resolve().parents[1] / "papers" / "word" / "assets" / "lockup.png"
LOCKUP_RATIO = 2475 / 1024
LOCKUP_ALT = "أوراق"
# قالب المالك (قرار 2026-11-28): شعار الوزارة والشارة على الغلاف أبيضَين، وفي التذييل بجانب رمز «أوراق»
DECK_ASSETS = Path(__file__).parent / "word" / "assets" / "deck"
MINISTRY_ALT, EMBLEM_ALT = "وزارة التربية والتعليم والتعليم العالي", "شارة دولة قطر"
MARK_CROP = 54578  # رمز «أوراق» وحده من الشعار المقفل (من 100000 يُقص من يساره)
SHARED = "shared_"  # وسيط مشترك بين الشرائح: جزء واحد في الحزمة لا نسخة لكل شريحة
FOOT_PT = 14
MARGIN = 600000
BAR_H = 1000000
FOOT_Y = 6330000
FOOT_H = 420000
TITLE_H = 700000  # ارتفاع العنوان داخل الشريط؛ تحته صف المراحل
STRIP_PT = 14
BADGE_W = 1200000
# شارة الوحدة متعددة الشرائح «12 د • 10 من 12» أعرض (Arial عريض 18: 1.58 بوصة، وصندوق BADGE_W يسع 1.11 بعد حاشيتيه)
UNIT_BADGE_W = 2000000
# منطقة المحتوى بين شريط العنوان والتذييل: فيها النقاط ومقطع المثال (S7 يقيس المقطع بها)
CONTENT_BOX = (MARGIN, BAR_H + 200000, WIDTH - 2 * MARGIN, FOOT_Y - 150000 - (BAR_H + 200000))
CLIP_PREFIX = "مقطع"  # اسم شكل صورة المثال، يميّزه عن الشعار في الفحص
# شريحة خطوة من مثال الكتاب (قرار المالك 2026-12-11): شريط أرق فيه العنوان ودقائق المرحلة في سطر واحد بلا صف المراحل، ومنطقة
# أطول تُعرض فيها الخطوة بعرضها كله. منها وحدها يُحسب القص والضمّ وحد S7 (`fills_width` و`step_height`).
STEP_BAR_H = 600000
STEP_BOX = (MARGIN, STEP_BAR_H + 150000, WIDTH - 2 * MARGIN, FOOT_Y - 150000 - (STEP_BAR_H + 150000))
STEP_PREFIX = CLIP_PREFIX + " خطوة"  # اسم صورة الخطوة: S7 يقيسها بعرض منطقتها لا بارتفاعها
GRAPH_PREFIX = "رسم"  # اسم شكل صورة رسم البند (S16)
GRAPH_GAP = 200000  # الفراغ بين نص البند وصورة رسمه
OPTIONS_STEM_H = 1100000  # سطرا السؤال فوق خانات البدائل
TALL_STEM_H = 1350000  # سطرا سؤال فيهما رمز طويل (`stem_height`؛ قياس PowerPoint لكل شرائح البنود: حتى 102pt)
OPTION_LETTER_W = 700000
PROMPT_H = 420000  # سطر التعليمات تحت السؤال («اختر ثم برّر») أو تحت الأهداف
PROMPT_PT = 24
CELL_GAP = 120000  # الفراغ بين خانات البدائل
OPTION_PREFIX = "بديل"  # اسم مربع البديل في خانته
ANSWER_PREFIX = "إجابة"  # اسم إطار الإجابة الصحيحة: يظهر بالنقر وحده (S17)
FRAME_W = 57150  # سمك الإطار 4.5pt
LEVELS_H = 1500000  # صف درجات التقييم الذاتي أسفل منطقة المحتوى
LEVEL_PT = 44
# مؤقت الشريحة (قرار المالك 2026-12-12): شريط عنابي رفيع تحت شريط العنوان بعرض منطقة المحتوى، يتناقص من اليسار نحو بدايته
# (اليمين) بدقائق الشريحة؛ وفي وحدة الزمن متعددة الشرائح جزؤها من شريط الوحدة (`timer_span`). يقع في الفراغ قبل المحتوى
# (150000 في شريحة الخطوة و200000 في غيرها).
TIMER_PREFIX = "مؤقت"  # الجزء المتناقص: يخرج بمؤثر «مسح» يبدأ مع الشريحة (S18)
TIMER_REST = "باقي الوحدة"  # ما بعد الشريحة من شريط وحدتها: ثابت بلا مؤثر
TIMER_GAP = 30000
TIMER_H = 60000

NS = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    'xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main" '
    f'xmlns:m="{M_NS}"'
)
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_PML = "application/vnd.openxmlformats-officedocument.presentationml."
GROUP = (
    '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>'
    '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
)


# تخطيطات الماستر بأسمائها فيختار المعلم منها حين يضيف شريحة: الزخرفة على الشرائح نفسها لا على التخطيطات (S8 يقيسها)
LAYOUTS = {1: "عنوان", 2: "محتوى", 3: "مقطع من الكتاب"}


def layout_of(slide: PeriodSlide) -> int:
    if slide.kind == "title":
        return 1
    return 3 if slide.clip is not None else 2


def fills_width(width_px: int, height_px: int) -> bool:
    """الصورة تُعرض في منطقة الخطوة بعرضها كله (يحدّها العرض لا الارتفاع)، بحساب صحيح يطابق `fit`."""
    _, _, cx, cy = STEP_BOX
    return height_px * cx <= width_px * cy


# أضيق خطوة تبلغ بعرض منطقتها `MIN_CLIP_DPI`: الأضيق منها تُعرض بمقياس مثالها (`example_clips.shown_width`)
STEP_MIN_PX = -(-STEP_BOX[2] * MIN_CLIP_DPI // EMU_PER_INCH)


def step_height(width_px: int) -> int:
    """أطول خطوة تُعرض بعرض منطقتها كله لمقطع عرضه `width_px`."""
    _, _, cx, cy = STEP_BOX
    return width_px * cy // cx


def is_step(slide: PeriodSlide) -> bool:
    """شريحة مقطع بالقاعدة الجديدة؛ ما حُسب قصّه بالقاعدة الأولى يُعرض بتخطيطه القديم حتى يُعاد قصّه."""
    return slide.clip is not None and slide.clip.rule != LEGACY_CUT_RULE


def fit(width_px: float, height_px: float, box_cx: int, box_cy: int) -> tuple[int, int]:
    """أكبر مقاس داخل الصندوق بنسبة الصورة نفسها (يكبّر أو يصغّر ولا يشوّه)."""
    scale = min(box_cx / width_px, box_cy / height_px)
    return max(1, round(width_px * scale)), max(1, round(height_px * scale))


def _props(tag: str, pt: int, color: str, bold: bool, font: str, lang: str = "ar-SA", extra: str = "") -> str:
    return (
        f'<{tag} lang="{lang}" sz="{pt * 100}" b="{int(bold)}"{extra} dirty="0"><a:solidFill><a:srgbClr val="{color}"/>'
        f'</a:solidFill><a:latin typeface="{font}"/><a:cs typeface="{font}"/></{tag}>'
    )


def _run(text: str, pt: int, color: str, bold: bool = False, font: str = FONT) -> str:
    return f"<a:r>{_props('a:rPr', pt, color, bold, font)}<a:t>{escape(text)}</a:t></a:r>"


def _math(latex: str, pt: int, color: str, bold: bool, room_cm: float | None) -> str:
    """معادلة PowerPoint أصلية (`a14:m`): شجرة OMML نفسها التي في Word بخصائص تشغيلة DrawingML. التي يسعها سطرها
    (`room_cm`) في صندوق لا ينكسر فتنزل كاملة إلى السطر التالي (`to_omml`)، وPowerPoint يحترمه كما يحترمه Word."""
    props = _props("a:rPr", pt, color, bold, MATH_FONT, lang="en-US", extra=' i="0"')
    omml = (
        to_omml(latex, room_cm=room_cm, pt=pt)
        .replace(f' xmlns:m="{M_NS}" xmlns:w="{W_NS}"', "")
        .replace(WORD_RUN_PROPS, props)
    )
    return f"<a14:m>{omml}</a14:m>"


@dataclass(frozen=True)
class _Para:
    """فقرة بصيغتين: `native(cx)` بمعادلاتها الأصلية بعرض سطر مربعها، و`fallback` نصًّا لقارئ لا يعرف `a14`."""

    text: str
    pt: int
    color: str
    bold: bool
    algn: str
    bullet: bool
    font: str

    @property
    def _ppr(self) -> str:
        if self.bullet:
            return (
                f'<a:pPr marL="{BULLET_MARGIN}" indent="-342900" algn="{self.algn}" rtl="1"><a:spcBef><a:spcPts val="900"/>'
                f'</a:spcBef><a:buClr><a:srgbClr val="{BRAND}"/></a:buClr><a:buFont typeface="{FONT}"/><a:buChar char="•"/>'
                "</a:pPr>"
            )
        return f'<a:pPr algn="{self.algn}" rtl="1"><a:buNone/></a:pPr>'

    def native(self, cx: int) -> str:
        """`cx` عرض المربع الذي تُكتب فيه الفقرة: سطرها عرضه بلا حاشيتيه ولا هامش النقطة."""
        room_cm = (cx - 2 * TEXT_INSET - (BULLET_MARGIN if self.bullet else 0)) / EMU_PER_CM
        runs = "".join(
            _math(part, self.pt, self.color, self.bold, room_cm)
            if is_math
            else _run(part, self.pt, self.color, self.bold, self.font)
            for is_math, part in segments(self.text)
        )
        return f"<a:p>{self._ppr}{runs}</a:p>"

    @property
    def fallback(self) -> str:
        return f"<a:p>{self._ppr}{_run(display(self.text), self.pt, self.color, self.bold, self.font)}</a:p>"


def _para(
    text: str,
    pt: int,
    color: str,
    bold: bool = False,
    algn: str = "r",
    bullet: bool = False,
    font: str = FONT,
) -> _Para:
    return _Para(text, pt, color, bold, algn, bullet, font)


@dataclass
class _Canvas:
    """شريحة واحدة قيد البناء: أشكالها بترتيب القراءة ووسائطها (اسم الجزء ← بايتات)."""

    shapes: list[str] = field(default_factory=list)
    media: list[tuple[str, bytes]] = field(default_factory=list)
    next_id: int = 2
    layout: int = 2  # رقم التخطيط في الماستر (LAYOUTS)
    reveals: list[int] = field(default_factory=list)  # أشكال تظهر بالنقر بالترتيب
    timer: tuple[int, int] | None = None  # (رقم شكل المؤقت، مدته بالمللي ثانية)

    def _id(self) -> int:
        self.next_id += 1
        return self.next_id - 1

    def rect(self, x: int, y: int, cx: int, cy: int, fill: str, name: str = "شكل") -> int:
        i = self._id()
        self.shapes.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{name} {i}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>'
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>'
        )
        return i

    def frame(self, box: tuple[int, int, int, int], name: str, descr: str = "") -> int:
        """إطار مستدير بخط العنابي بلا تعبئة (الذهبي زخرفة لا إطار)؛ يعيد رقم الشكل."""
        i = self._id()
        x, y, cx, cy = box
        alt = f' descr="{escape(descr, {chr(34): "&quot;"})}"' if descr else ""
        self.shapes.append(
            f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{name} {i}"{alt}/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>'
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="roundRect"><a:avLst/>'
            f'</a:prstGeom><a:noFill/><a:ln w="{FRAME_W}"><a:solidFill><a:srgbClr val="{BRAND}"/></a:solidFill></a:ln>'
            "</p:spPr></p:sp>"
        )
        return i

    def text(
        self,
        x: int,
        y: int,
        cx: int,
        cy: int,
        paragraphs: list[_Para],
        anchor: str = "t",
        name: str = "نص",
        snug: bool = False,
    ) -> None:
        """مربع نص؛ وإن حمل معادلة غُلِّف في `mc:AlternateContent` ببديل نصي. `snug` بلا حاشية فوق النص وتحته: لخانة يفصلها
        عن جارتها فراغها (`CELL_GAP`)."""
        i = self._id()
        vertical = ' tIns="0" bIns="0"' if snug else ""

        def shape(body: str) -> str:
            return (
                f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{name} {i}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>'
                f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                f'<a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="{TEXT_INSET}" rIns="{TEXT_INSET}"{vertical} rtlCol="1" anchor="{anchor}">'
                f"<a:normAutofit/></a:bodyPr><a:lstStyle/>{body}</p:txBody></p:sp>"
            )

        native = "".join(p.native(cx) for p in paragraphs)
        if "<a14:m>" not in native:
            self.shapes.append(shape(native))
            return
        self.shapes.append(
            f'<mc:AlternateContent><mc:Choice Requires="a14">{shape(native)}</mc:Choice>'
            f"<mc:Fallback>{shape(''.join(p.fallback for p in paragraphs))}</mc:Fallback></mc:AlternateContent>"
        )

    def picture(self, png: bytes, x: int, y: int, cx: int, cy: int, descr: str, name: str = "صورة") -> None:
        part = f"image{len(self.media) + 1}.png"
        self.media.append((part, png))
        self._pic(
            f'<a:blip r:embed="rId{len(self.media) + 1}"/>', (x, y, cx, cy), descr, name
        )  # rId1 للتخطيط

    def asset(
        self, path: Path, box: tuple[int, int, int, int], descr: str, name: str, crop_left: int = 0
    ) -> None:
        """صورة من أصول القالب مشتركة بين الشرائح. SVG بامتداد `asvg` كما يحفظها PowerPoint."""
        part = SHARED + path.name
        if all(existing != part for existing, _ in self.media):
            self.media.append((part, path.read_bytes()))
        rid = next(i for i, (existing, _) in enumerate(self.media) if existing == part) + 2
        if path.suffix == ".svg":
            blip = (
                '<a:blip><a:extLst><a:ext uri="{96DAC541-7B7A-43D3-8B79-37D633B846F1}">'
                f'<asvg:svgBlip xmlns:asvg="{SVG_NS}" r:embed="rId{rid}"/></a:ext></a:extLst></a:blip>'
            )
        else:
            blip = f'<a:blip r:embed="rId{rid}"/>'
        self._pic(blip, box, descr, name, f'<a:srcRect l="{crop_left}"/>' if crop_left else "")

    def _pic(self, blip: str, box: tuple[int, int, int, int], descr: str, name: str, crop: str = "") -> None:
        i = self._id()
        x, y, cx, cy = box
        alt = escape(descr, {'"': "&quot;"})
        self.shapes.append(
            f'<p:pic><p:nvPicPr><p:cNvPr id="{i}" name="{name} {i}" descr="{alt}"/>'
            '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill>'
            f"{blip}{crop}<a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>"
            f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
        )

    def xml(self) -> str:
        timing = _timing(self.reveals, self.timer) if self.reveals or self.timer else ""
        return (
            f"{XML}<p:sld {NS}><p:cSld><p:spTree>{GROUP}{''.join(self.shapes)}</p:spTree></p:cSld>"
            f"<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>{timing}</p:sld>"
        )


def _timing(targets: list[int], timer: tuple[int, int] | None = None) -> str:
    """تسلسل الشريحة الرئيس كما يكتبه PowerPoint. المؤقت أولًا ويبدأ مع الشريحة: مؤثر الخروج «مسح» من اليسار (presetID 22،
    الاتجاه 8) «مع السابق» بمدته، فيتناقص الشريط نحو اليمين. ثم كل شكل في `targets` يظهر بنقرة بالترتيب: مؤثر الدخول «ظهور»
    (presetID 1). ومع المؤقت التسلسل بلا قفز (`nextAc="none"`): بـ "seek" يقفز PowerPoint الحركة الجارية إلى نهايتها عند كل
    نقرة فيفرغ الشريط لحظة كشف الإجابة (مقيس في عرض حقيقي، 2026-12-12)، ومؤثرات الظهور فورية فلا يفوتها شيء."""
    ids = itertools.count(3)
    groups = []
    if timer is not None:
        spid, ms = timer
        a, b, c, d, e = (next(ids) for _ in range(5))
        target = f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>'
        groups.append(
            f'<p:par><p:cTn id="{a}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/>'
            '<p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{b}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{c}" presetID="22" presetClass="exit" presetSubtype="8" fill="hold" grpId="0" '
            'nodeType="withEffect"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:animEffect transition="out" filter="wipe(left)"><p:cBhvr><p:cTn id="{d}" dur="{ms}"/>{target}'
            "</p:cBhvr></p:animEffect>"
            f'<p:set><p:cBhvr><p:cTn id="{e}" dur="1" fill="hold"><p:stCondLst><p:cond delay="{ms - 1}"/></p:stCondLst>'
            f"</p:cTn>{target}<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr>"
            '<p:to><p:strVal val="hidden"/></p:to></p:set>'
            "</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>"
        )
    for spid in targets:
        a, b, c, d = next(ids), next(ids), next(ids), next(ids)
        groups.append(
            f'<p:par><p:cTn id="{a}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{b}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{c}" presetID="1" presetClass="entr" presetSubtype="0" fill="hold" grpId="0" '
            'nodeType="clickEffect"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:set><p:cBhvr><p:cTn id="{d}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>'
            f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName>'
            '</p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>'
            "</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>"
        )
    slide = "<p:tgtEl><p:sldTgt/></p:tgtEl>"
    animated = ([timer[0]] if timer is not None else []) + targets
    builds = "".join(f'<p:bldP spid="{spid}" grpId="0" animBg="1"/>' for spid in animated)
    seek = "none" if timer is not None else "seek"
    return (
        '<p:timing><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
        f'<p:seq concurrent="1" nextAc="{seek}"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
        f"{''.join(groups)}</p:childTnLst></p:cTn>"
        f'<p:prevCondLst><p:cond evt="onPrev" delay="0">{slide}</p:cond></p:prevCondLst>'
        f'<p:nextCondLst><p:cond evt="onNext" delay="0">{slide}</p:cond></p:nextCondLst></p:seq>'
        f"</p:childTnLst></p:cTn></p:par></p:tnLst><p:bldLst>{builds}</p:bldLst></p:timing>"
    )


def _brand_footer(c: _Canvas) -> None:
    """رمز «أوراق» والشارة وشعار الوزارة يمينًا، و«© الاسم» يسارًا."""
    c.asset(LOCKUP, (8497824, FOOT_Y, 461094, FOOT_H), LOCKUP_ALT, "شعار", MARK_CROP)
    c.asset(DECK_ASSETS / "emblem-maroon.svg", (9132563, FOOT_Y, 775942, 416261), EMBLEM_ALT, "شارة")
    c.asset(DECK_ASSETS / "ministry-grey.png", (10082150, 6334689, 2014225, 420234), MINISTRY_ALT, "وزارة")
    c.text(
        MARGIN,
        FOOT_Y,
        5000000,
        FOOT_H,
        [_para(f"© {COPYRIGHT_NAME}", FOOT_PT, INK, algn="l")],
        anchor="ctr",
        name="تذييل",
    )


def _cover_brand(c: _Canvas, school: str) -> None:
    c.asset(DECK_ASSETS / "ministry-white.png", (9454776, 103711, 2641600, 551125), MINISTRY_ALT, "وزارة")
    c.asset(DECK_ASSETS / "emblem-white.svg", (11324058, 947836, 775942, 416261), EMBLEM_ALT, "شارة")
    if school:
        c.text(7300000, 1000000, 4000000, 320000, [_para(school, 12, WHITE, font=TITLE_FONT)], name="مدرسة")


def _footer(c: _Canvas, k: int, n: int) -> None:
    c.rect(MARGIN, FOOT_Y - 30000, WIDTH - 2 * MARGIN, 12000, GOLD)
    _brand_footer(c)
    # رقم الشريحة بكلمات عربية لا «k / n»: الخطوط المائلة بين رقمين تنقلب في فقرة RTL فتُقرأ «n / k»
    c.text(
        WIDTH // 2 - 1500000,
        FOOT_Y,
        3000000,
        FOOT_H,
        [_para(f"شريحة {k} من {n}", FOOT_PT, INK, algn="ctr")],
        anchor="ctr",
        name="رقم الشريحة",
    )


def _stage_strip(c: _Canvas, slide: PeriodSlide, phases: tuple[str, ...]) -> None:
    """صف المراحل أسفل الشريط: المرحلة الحالية بخط ثقيل وخط ذهبي تحتها (الذهبي زخرفة لا نص)، والبقية بالأبيض الخفيف،
    وعلى يسار العنوان شارة دقائق المرحلة. الأسماء أقصر من تسميات المراحل في التحضير فتتسع للصف."""
    x, _, cx, _ = CONTENT_BOX
    seg = cx // len(phases)
    for i, phase in enumerate(phases):  # الأولى عند اليمين: ترتيب القراءة من اليمين
        sx = x + cx - (i + 1) * seg
        current = phase == slide.phase
        c.text(
            sx,
            TITLE_H,
            seg,
            BAR_H - TITLE_H - 40000,
            [_para(STAGE_SHORT[phase], STRIP_PT, WHITE, bold=current, algn="ctr")],
            anchor="ctr",
            name="مرحلة",
        )
        if current:
            c.rect(sx + seg // 6, BAR_H - 40000, seg - seg // 3, 30000, GOLD)
    _minutes_badge(c, slide, TITLE_H)


def badge_width(slide: PeriodSlide) -> int:
    """عرض شارة الدقائق: أعرض لشريحة في وحدة زمن متعددة الشرائح لأن نصها يحمل موضعها (`minutes_badge`)."""
    return UNIT_BADGE_W if slide.steps else BADGE_W


def _minutes_badge(c: _Canvas, slide: PeriodSlide, height: int) -> None:
    """شارة دقائق الشريحة على يسار العنوان بارتفاع سطره: دقائق وحدة زمنها (`time_units`)، وفي الوحدة متعددة الشرائح
    (خطوات المثال الواحد، المصطلحات المتتالية) مجموعها وموضع الشريحة فيها (`minutes_badge`)."""
    c.text(
        CONTENT_BOX[0],
        0,
        badge_width(slide),
        height,
        [
            _para(
                minutes_badge(slide),
                STRIP_PT + 4,
                WHITE,
                bold=True,
                algn="l",
            )
        ],
        anchor="ctr",
        name="دقائق",
    )


def timer_span(slide: PeriodSlide) -> tuple[int, int, int] | None:
    """جزء الشريحة من شريط وحدة زمنها: (عرض ما بعدها من الشريط، عرض جزئها المتناقص، مدته بالمللي ثانية)، أو None بلا دقائق.

    الشريحة المفردة شريطها كله بدقائقها. وفي الوحدة متعددة الشرائح (خطوات المثال، المصطلحات المتتالية) الشريط شريط الوحدة
    بدقائقها كلها كالشارة (`minutes_badge`)، مقسومًا على شرائحها بالتساوي: الشريحة k من n تبدأ بما بقي للوحدة قبلها وتُنقص
    منه جزءها، والحدود بالقسمة الصحيحة فتتصل الأجزاء بلا فجوة ويساوي مجموع المدد دقائق الوحدة."""
    if slide.minutes <= 0:
        return None
    width, total = CONTENT_BOX[2], slide.minutes * 60000
    n, k = (slide.steps, slide.step) if slide.steps else (1, 1)
    start, end = width * (n - k + 1) // n, width * (n - k) // n
    return end, start - end, total * k // n - total * (k - 1) // n


def _timer(c: _Canvas, slide: PeriodSlide, bar: int) -> None:
    """المؤقت تحت شريط العنوان بعرض منطقة المحتوى من بدايتها (اليمين): ما بعد الشريحة من وحدتها ثابت عند اليمين، وجزؤها
    يساره يتناقص نحو اليمين بمؤثر يبدأ مع الشريحة (`_timing`). تقريبي: يبدأ من جديد كلما عُرضت الشريحة."""
    span = timer_span(slide)
    if span is None:
        return
    rest, part, ms = span
    right, y = CONTENT_BOX[0] + CONTENT_BOX[2], bar + TIMER_GAP
    if rest:
        c.rect(right - rest, y, rest, TIMER_H, BRAND, name=TIMER_REST)
    c.timer = (c.rect(right - rest - part, y, part, TIMER_H, BRAND, name=TIMER_PREFIX), ms)


def _graph_picture(c: _Canvas, graph: dict, box: tuple[int, int, int, int], descr: str) -> None:
    """صورة الرسم موسَّطة في صندوقها بنسبتها؛ بادئة اسمها يقيسها S16."""
    x, y, cx, cy = box
    png, width, height = render_graph(graph)
    w, h = fit(width, height, cx, cy)
    c.picture(png, x + (cx - w) // 2, y + (cy - h) // 2, w, h, descr, name=GRAPH_PREFIX)


def option_cells(box: tuple[int, int, int, int], cols: int, count: int = len(OPTION_LETTERS)):
    """خانات البدائل بترتيب حروفها من اليمين: صفوف من `cols` عمود تملأ الصندوق."""
    x, y, cx, cy = box
    rows = -(-count // cols)
    cw, ch = cx // cols, cy // rows
    return [(x + cx - (i % cols + 1) * cw, y + (i // cols) * ch, cw, ch) for i in range(count)]


def _prompt(c: _Canvas, slide: PeriodSlide, y: int) -> int:
    """سطر التعليمات بعرض المحتوى عند `y` بالعنابي حين يكون للشريحة سطر؛ يعيد ما تحته."""
    if not slide.prompt:
        return y
    x, _, cx, _ = CONTENT_BOX
    paragraphs = [_para(slide.prompt, PROMPT_PT, BRAND, bold=True)]
    c.text(x, y, cx, PROMPT_H, paragraphs, anchor="ctr", name="تعليمات")
    return y + PROMPT_H


def stem_height(slide: PeriodSlide) -> int:
    """ارتفاع صندوق سؤال البند: سطران، وأطول حين يزيد السؤال على سطرين بعدّ `text_lines` (سطران فيهما رمز طويل)."""
    return TALL_STEM_H if text_lines(slide.bullets[0], ITEM_LINE_CHARS) > MAX_ITEM_LINES else OPTIONS_STEM_H


def _item_head(c: _Canvas, slide: PeriodSlide) -> int:
    """سؤال البند بعرض الشريحة، وتحته سطر «اختر ثم برّر» حين يكون؛ يعيد أعلى منطقة البدائل."""
    x, y, cx, _ = CONTENT_BOX
    height = stem_height(slide)
    c.text(x, y, cx, height, [_para(slide.bullets[0], slide.body_pt, INK, bullet=True)])
    return _prompt(c, slide, y + height)


def _reveal(c: _Canvas, slide: PeriodSlide, cells: list[tuple[int, int, int, int]]) -> None:
    """إطار حول خانة الإجابة الصحيحة يظهر بالنقر، ونصه البديل حرفها."""
    if slide.answer is None:
        return
    x, y, cx, cy = cells[slide.answer]
    inset = CELL_GAP // 4
    descr = PERIOD_TEXT["answer_note"].format(letter=OPTION_LETTERS[slide.answer])
    c.reveals.append(c.frame((x + inset, y + inset, cx - 2 * inset, cy - 2 * inset), ANSWER_PREFIX, descr))


def _text_options(c: _Canvas, slide: PeriodSlide, box: tuple[int, int, int, int]) -> None:
    """البدائل النصية في خاناتها بخط تخطيطها، كل بديل بحرفه في مربع، ثم إطار الإجابة."""
    cells = option_cells(box, slide.option_cols)
    for option, (x, y, cx, cy) in zip(slide.options, cells, strict=True):
        c.text(
            x + CELL_GAP // 2,
            y + CELL_GAP // 2,
            cx - CELL_GAP,
            cy - CELL_GAP,
            [_para(option, slide.option_pt, INK)],
            anchor="ctr",
            name=OPTION_PREFIX,
            snug=True,
        )
    _reveal(c, slide, cells)


def _option_items(c: _Canvas, slide: PeriodSlide) -> None:
    """البدائل النصية تحت السؤال وسطر التعليمات: شبكة أو صفوف بعرض الشريحة."""
    x, y, cx, cy = CONTENT_BOX
    top = _item_head(c, slide)
    _text_options(c, slide, (x, top, cx, y + cy - top))


def _option_grid(c: _Canvas, slide: PeriodSlide) -> None:
    """السؤال بعرض الشريحة، وتحته الخيارات الرسومية الأربعة شبكة 2×2 من اليمين بحرف كل منها."""
    x, y, cx, cy = CONTENT_BOX
    top = _item_head(c, slide)
    height = y + cy - top
    side = 0 if slide.graph is None else cx // 3
    if slide.graph is not None:
        _graph_picture(c, slide.graph, (x, top, side - GRAPH_GAP, height), slide.alt)
    cells = option_cells((x + side, top, cx - side, height), 2, len(slide.option_graphs))
    for i, (graph, (left, row, cell_cx, cell_cy)) in enumerate(zip(slide.option_graphs, cells, strict=True)):
        letter = f"{OPTION_LETTERS[i]})"
        c.text(
            left + cell_cx - OPTION_LETTER_W,
            row,
            OPTION_LETTER_W,
            cell_cy,
            [_para(letter, slide.body_pt, INK, bold=True)],
            anchor="ctr",
            name="حرف",
        )
        box = (left, row, cell_cx - OPTION_LETTER_W, cell_cy - GRAPH_GAP // 2)
        _graph_picture(c, graph, box, f"{letter} {graph_alt(graph)}")
    _reveal(c, slide, cells)


def _given_graph_item(c: _Canvas, slide: PeriodSlide) -> None:
    """بند برسم معطى: السؤال بعرض الشريحة فوق، وتحته الخيارات صفوفًا في بداية السطر (اليمين) والرسم في نهايته (اليسار)."""
    x, y, cx, cy = CONTENT_BOX
    top = _item_head(c, slide)
    height = y + cy - top
    text_cx = cx * GRAPH_LINE_CHARS // ITEM_LINE_CHARS
    if slide.option_cols:
        _text_options(c, slide, (x + cx - text_cx, top, text_cx, height))
    _graph_picture(c, slide.graph, (x, top, cx - text_cx - GRAPH_GAP, height), slide.alt)


def _selfcheck(c: _Canvas, slide: PeriodSlide) -> None:
    """أهداف الحصة، وتحتها سطر التعليمات، ثم درجات السلّم من اليمين: رقم الأصابع بالعنابي في إطار وتحته معناه."""
    x, y, cx, cy = CONTENT_BOX
    goals_h = cy - PROMPT_H - LEVELS_H
    c.text(x, y, cx, goals_h, [_para(b, slide.body_pt, INK, bullet=True) for b in slide.bullets])
    top = _prompt(c, slide, y + goals_h)
    cells = option_cells((x, top, cx, LEVELS_H), len(slide.levels), len(slide.levels))
    for level, label, (lx, ly, lcx, lcy) in zip(SELF_LEVELS, slide.levels, cells, strict=True):
        box = (lx + CELL_GAP // 2, ly + CELL_GAP // 2, lcx - CELL_GAP, lcy - CELL_GAP)
        c.frame(box, "درجة")
        c.text(
            *box,
            [
                _para(str(level), LEVEL_PT, BRAND, bold=True, algn="ctr"),
                _para(label, PROMPT_PT, INK, algn="ctr"),
            ],
            anchor="ctr",
            name="درجة",
        )


def _render(slide: PeriodSlide, k: int, n: int, phases: tuple[str, ...] = (), school: str = "") -> _Canvas:
    """الترتيب في الشجرة ترتيب القراءة: العنوان أولًا ثم المحتوى ثم التذييل."""
    c = _Canvas(layout=layout_of(slide))
    x, y, cx, cy = CONTENT_BOX
    if slide.kind == "title":
        c.rect(0, 0, WIDTH, 4000000, BRAND)
        c.text(
            MARGIN,
            900000,
            cx,
            2200000,
            [_para(slide.title, slide.title_pt + 12, WHITE, bold=True, algn="ctr", font=TITLE_FONT)],
            anchor="ctr",
            name="عنوان",
        )
        c.rect(WIDTH // 2 - 900000, 4000000, 1800000, 36000, GOLD)
        c.text(
            MARGIN,
            4250000,
            cx,
            1300000,
            [_para(b, slide.body_pt, INK, algn="ctr") for b in slide.bullets],
            anchor="ctr",
        )
        _cover_brand(c, school)
        _brand_footer(c)
        return c
    step = is_step(slide)
    bar = STEP_BAR_H if step else BAR_H
    c.rect(0, 0, WIDTH, bar, BRAND)
    staged = bool(phases) and slide.phase in phases
    strip = staged and not step  # صف المراحل يغيب عن شرائح الخطوات وحدها
    c.text(
        MARGIN + (badge_width(slide) if staged else 0),
        0,
        cx - (badge_width(slide) if staged else 0),
        TITLE_H if strip else bar,
        [_para(slide.title, slide.title_pt, WHITE, bold=True, font=TITLE_FONT)],
        anchor="ctr",
        name="عنوان",
    )
    if strip:
        _stage_strip(c, slide, phases)
    elif staged:
        _minutes_badge(c, slide, bar)
    if staged:
        _timer(c, slide, bar)
    if slide.clip is not None:
        x, y, cx, cy = STEP_BOX if step else CONTENT_BOX
        w, h = fit(slide.clip.width_px, slide.clip.height_px, cx, cy)
        name = STEP_PREFIX if step else CLIP_PREFIX
        c.picture(slide.clip.png, x + (cx - w) // 2, y + (cy - h) // 2, w, h, slide.alt, name=name)
    elif slide.option_graphs:
        _option_grid(c, slide)
    elif slide.given_graph:
        _given_graph_item(c, slide)
    elif slide.option_cols:
        _option_items(c, slide)
    elif slide.levels:
        _selfcheck(c, slide)
    else:
        # مع الرسم يضيق صندوق النص ويبقى في بداية السطر (اليمين)، والصورة في نهايته (اليسار)
        text_cx = cx if slide.graph is None else cx * GRAPH_LINE_CHARS // ITEM_LINE_CHARS
        if slide.bullets:
            paragraphs = [_para(b, slide.body_pt, INK, bullet=True) for b in slide.bullets]
            c.text(x + cx - text_cx, y, text_cx, cy, paragraphs)
        if slide.graph is not None:
            _graph_picture(c, slide.graph, (x, y, cx - text_cx - GRAPH_GAP, cy), slide.alt)
    _footer(c, k, n)
    return c


def _notes(k: int, notes: tuple[str, ...]) -> str:
    body = "".join(_para(n, 12, INK).fallback for n in notes) or "<a:p/>"
    return (
        f'{XML}<p:notes {NS}><p:cSld><p:spTree>{GROUP}<p:sp><p:nvSpPr><p:cNvPr id="2" name="ملاحظات {k}"/>'
        '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
        f"<p:txBody><a:bodyPr/><a:lstStyle/>{body}</p:txBody></p:sp></p:spTree></p:cSld>"
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>"
    )


def _theme() -> str:
    colors = {
        "dk1": INK,
        "lt1": WHITE,
        "dk2": BRAND,
        "lt2": WHITE,
        "accent1": BRAND,
        "accent2": GOLD,
        "accent3": INK,
        "accent4": BRAND,
        "accent5": GOLD,
        "accent6": INK,
        "hlink": BRAND,
        "folHlink": INK,
    }
    scheme = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colors.items())
    fills = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3
    lines = '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>' * 3
    effects = "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
    return (
        f'{XML}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="أوراق"><a:themeElements>'
        f'<a:clrScheme name="أوراق">{scheme}</a:clrScheme><a:fontScheme name="أوراق">'
        f'<a:majorFont><a:latin typeface="{TITLE_FONT}"/><a:ea typeface=""/><a:cs typeface="{TITLE_FONT}"/></a:majorFont>'
        f'<a:minorFont><a:latin typeface="{FONT}"/><a:ea typeface=""/><a:cs typeface="{FONT}"/></a:minorFont></a:fontScheme>'
        f'<a:fmtScheme name="أوراق"><a:fillStyleLst>{fills}</a:fillStyleLst><a:lnStyleLst>{lines}</a:lnStyleLst>'
        f"<a:effectStyleLst>{effects}</a:effectStyleLst><a:bgFillStyleLst>{fills}</a:bgFillStyleLst></a:fmtScheme>"
        "</a:themeElements></a:theme>"
    )


def _rels(items: list[tuple[str, str, str]]) -> str:
    body = "".join(f'<Relationship Id="{i}" Type="{t}" Target="{target}"/>' for i, t, target in items)
    return f'{XML}<Relationships xmlns="{REL_NS}">{body}</Relationships>'


CLR_MAP = (
    '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
    'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
)
BACKGROUND = (
    f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{WHITE}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
)
MASTER = (
    f"{XML}<p:sldMaster {NS}><p:cSld>{BACKGROUND}<p:spTree>{GROUP}</p:spTree></p:cSld>{CLR_MAP}"
    "<p:sldLayoutIdLst>"
    + "".join(f'<p:sldLayoutId id="{2147483648 + i}" r:id="rId{i}"/>' for i in LAYOUTS)
    + "</p:sldLayoutIdLst></p:sldMaster>"
)


def _layout(name: str) -> str:
    return (
        f'{XML}<p:sldLayout {NS} preserve="1" userDrawn="1"><p:cSld name="{name}"><p:spTree>{GROUP}</p:spTree></p:cSld>'
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"
    )


NOTES_MASTER = (
    f"{XML}<p:notesMaster {NS}><p:cSld>{BACKGROUND}<p:spTree>{GROUP}<p:sp><p:nvSpPr>"
    '<p:cNvPr id="2" name="ملاحظات"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/>'
    '</p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="685800" y="4400550"/><a:ext cx="5486400" cy="3600450"/></a:xfrm>'
    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr rtlCol="1"/><a:lstStyle/>'
    f'<a:p><a:pPr algn="r" rtl="1"/><a:endParaRPr lang="ar-SA"/></a:p></p:txBody></p:sp></p:spTree></p:cSld>{CLR_MAP}'
    "</p:notesMaster>"
)


def _media_name(k: int, name: str) -> str:
    return name if name.startswith(SHARED) else f"slide{k}_{name}"


def build_period_pptx(deck: PeriodDeck, school: str = "") -> bytes:
    """ملف PPTX للحصة: شريحة لكل شريحة في النموذج بترتيبه، ولكل شريحة صفحة ملاحظات بجانب المعلم. `school` اسم المدرسة
    على الغلاف من ملف طباعة المعلم، وبلا اسم لا سطر."""
    n = len(deck.slides)
    present = {s.phase for s in deck.slides}
    phases = tuple(p for p in STAGE_SHORT if p in present)  # مراحل هذا العرض بترتيبها
    canvases = [_render(s, k, n, phases, school) for k, s in enumerate(deck.slides, start=1)]
    overrides = [
        ("/ppt/presentation.xml", CT_PML + "presentation.main+xml"),
        ("/ppt/slideMasters/slideMaster1.xml", CT_PML + "slideMaster+xml"),
        *((f"/ppt/slideLayouts/slideLayout{i}.xml", CT_PML + "slideLayout+xml") for i in LAYOUTS),
        ("/ppt/notesMasters/notesMaster1.xml", CT_PML + "notesMaster+xml"),
        ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
        ("/ppt/theme/theme2.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
        *((f"/ppt/slides/slide{k}.xml", CT_PML + "slide+xml") for k in range(1, n + 1)),
        *((f"/ppt/notesSlides/notesSlide{k}.xml", CT_PML + "notesSlide+xml") for k in range(1, n + 1)),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
    ]
    content_types = (
        f'{XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="svg" ContentType="image/svg+xml"/>'
        + "".join(f'<Override PartName="{p}" ContentType="{t}"/>' for p, t in overrides)
        + "</Types>"
    )
    title = f"{deck.lesson} · {deck.k}/{deck.n}"
    core = (
        f'{XML}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{escape(title)}</dc:title><dc:creator>أوراق</dc:creator>"
        '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:created></cp:coreProperties>'
    )
    notes_rid = f"rId{n + 2}"
    presentation = (
        f'{XML}<p:presentation {NS} rtl="1" saveSubsetFonts="1"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
        f'</p:sldMasterIdLst><p:notesMasterIdLst><p:notesMasterId r:id="{notes_rid}"/></p:notesMasterIdLst><p:sldIdLst>'
        + "".join(f'<p:sldId id="{255 + k}" r:id="rId{k + 1}"/>' for k in range(1, n + 1))
        + f'</p:sldIdLst><p:sldSz cx="{WIDTH}" cy="{HEIGHT}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
    )
    parts: dict[str, str | bytes] = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": _rels(
            [
                ("rId1", f"{REL}/officeDocument", "ppt/presentation.xml"),
                (
                    "rId2",
                    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
                    "docProps/core.xml",
                ),
            ]
        ),
        "docProps/core.xml": core,
        "ppt/presentation.xml": presentation,
        "ppt/_rels/presentation.xml.rels": _rels(
            [("rId1", f"{REL}/slideMaster", "slideMasters/slideMaster1.xml")]
            + [(f"rId{k + 1}", f"{REL}/slide", f"slides/slide{k}.xml") for k in range(1, n + 1)]
            + [(notes_rid, f"{REL}/notesMaster", "notesMasters/notesMaster1.xml")]
            + [(f"rId{n + 3}", f"{REL}/theme", "theme/theme1.xml")]
        ),
        "ppt/slideMasters/slideMaster1.xml": MASTER,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _rels(
            [(f"rId{i}", f"{REL}/slideLayout", f"../slideLayouts/slideLayout{i}.xml") for i in LAYOUTS]
            + [(f"rId{len(LAYOUTS) + 1}", f"{REL}/theme", "../theme/theme1.xml")]
        ),
        **{f"ppt/slideLayouts/slideLayout{i}.xml": _layout(name) for i, name in LAYOUTS.items()},
        **{
            f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels": _rels(
                [("rId1", f"{REL}/slideMaster", "../slideMasters/slideMaster1.xml")]
            )
            for i in LAYOUTS
        },
        "ppt/notesMasters/notesMaster1.xml": NOTES_MASTER,
        "ppt/notesMasters/_rels/notesMaster1.xml.rels": _rels(
            [("rId1", f"{REL}/theme", "../theme/theme2.xml")]
        ),
        "ppt/theme/theme1.xml": _theme(),
        "ppt/theme/theme2.xml": _theme(),
    }
    for k, (c, slide) in enumerate(zip(canvases, deck.slides, strict=True), start=1):
        parts[f"ppt/slides/slide{k}.xml"] = c.xml()
        parts[f"ppt/slides/_rels/slide{k}.xml.rels"] = _rels(
            [("rId1", f"{REL}/slideLayout", f"../slideLayouts/slideLayout{c.layout}.xml")]
            + [
                (f"rId{j + 2}", f"{REL}/image", f"../media/{_media_name(k, name)}")
                for j, (name, _) in enumerate(c.media)
            ]
            + [(f"rId{len(c.media) + 2}", f"{REL}/notesSlide", f"../notesSlides/notesSlide{k}.xml")]
        )
        parts[f"ppt/notesSlides/notesSlide{k}.xml"] = _notes(k, slide.notes)
        parts[f"ppt/notesSlides/_rels/notesSlide{k}.xml.rels"] = _rels(
            [
                ("rId1", f"{REL}/notesMaster", "../notesMasters/notesMaster1.xml"),
                ("rId2", f"{REL}/slide", f"../slides/slide{k}.xml"),
            ]
        )
    for k, c in enumerate(canvases, start=1):
        for name, data in c.media:
            parts[f"ppt/media/{_media_name(k, name)}"] = data

    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():  # [Content_Types].xml أولًا كما تشترط OPC عادةً
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data.encode("utf-8") if isinstance(data, str) else data)
    return out.getvalue()
