"""معايير عرض الحصة على ملف PPTX الناتج (`docs/lesson_prep_plan.md`، «معايير العرض»): S7 وS8 وS12 وS15 وS16 وS17 وS18، وكلها حاجبة.

تقرأ الملف نفسه لا النموذج، فتشهد على ما سيراه المعلم: هندسة مقطع المثال ورسم البند ودقتهما، وألوان الأشكال والنص وخط العناوين وتباينها،
وسلامة الحزمة (كل جزء يُقرأ وكل علاقة تصل ولكل جزء نوع ولا عنصر نائب فارغ) وحتميتها. python-pptx خارج lockfile، فالفتح
هنا قراءة OPC بـzipfile وElementTree كما يفعل أي قارئ.
"""

from __future__ import annotations

import posixpath
import struct
import zipfile
from io import BytesIO
from xml.etree import ElementTree as ET

from .domain.prep_checks import CheckResult, _result
from .domain.slide_math import segments
from .pptx_export import (
    ANSWER_PREFIX,
    BRAND,
    CLIP_PREFIX,
    CONTENT_BOX,
    EMU_PER_INCH,
    GOLD,
    GRAPH_PREFIX,
    MIN_CLIP_DPI,
    PALETTE,
    STEP_BOX,
    STEP_PREFIX,
    TIMER_PREFIX,
    TITLE_FONT,
    WHITE,
    fills_width,
)

MIN_CLIP_SHARE = (
    0.6  # القاعدة الأولى: ارتفاع المقطع من ارتفاع منطقة المحتوى (خطوات القاعدة الجديدة تُقاس بعرض منطقتها)
)
# رسم البند في نصف الشريحة: خط الأعداد عريض قصير (نحو 10% من الارتفاع)، والرسم خطوط حادة تكفيها دقة الشاشة القياسية
MIN_GRAPH_SHARE = 0.08
MIN_GRAPH_DPI = 96
MIN_CONTRAST = 4.5

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
NS = {"a": A, "p": P, "r": R}


def _xml(data: bytes) -> ET.Element:
    """الملف المفحوص من بناء `build_period_pptx` نفسه لا من مستخدم، وأجزاؤه بلا DTD ولا كيانات."""
    return ET.fromstring(data)  # noqa: S314


def _slide_names(z: zipfile.ZipFile) -> list[str]:
    names = [n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
    return sorted(names, key=lambda n: int(n.removeprefix("ppt/slides/slide").removesuffix(".xml")))


def _rels(z: zipfile.ZipFile, part: str) -> dict[str, str]:
    """علاقات الجزء: المعرّف ← مسار الهدف في الحزمة."""
    folder, name = posixpath.split(part)
    rels_name = posixpath.join(folder, "_rels", f"{name}.rels")
    if rels_name not in z.namelist():
        return {}
    root = _xml(z.read(rels_name))
    out = {}
    for rel in root.findall(f"{{{PKG}}}Relationship"):
        if rel.get("TargetMode") == "External":
            continue
        out[rel.get("Id")] = posixpath.normpath(posixpath.join(folder, rel.get("Target")))
    return out


def png_size(data: bytes) -> tuple[int, int]:
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
        raise ValueError("ليست PNG")
    return struct.unpack(">II", data[16:24])


def _box(element: ET.Element) -> tuple[int, int, int, int] | None:
    off = element.find(".//a:off", NS)
    ext = element.find(".//a:ext", NS)
    if off is None or ext is None:
        return None
    return int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))


def _pictures(data: bytes, prefix: str):
    """صور الأشكال ذات البادئة: (رقم الشريحة، اسم الشكل، عرضه وارتفاعه المعروضان، عرض الصورة وارتفاعها بالبكسل)."""
    with zipfile.ZipFile(BytesIO(data)) as z:
        for k, name in enumerate(_slide_names(z), 1):
            rels = _rels(z, name)
            root = _xml(z.read(name))
            for pic in root.iter(f"{{{P}}}pic"):
                shape = pic.find(".//p:cNvPr", NS).get("name", "")
                if not shape.startswith(prefix):
                    continue
                _, _, cx, cy = _box(pic.find("p:spPr", NS))
                blip = pic.find(".//a:blip", NS).get(f"{{{R}}}embed")
                yield (k, shape, cx, cy, *png_size(z.read(rels[blip])))


def _dpi(k: int, label: str, cx: int, cy: int, width_px: int, height_px: int, min_dpi: int) -> list[str]:
    dpi = min(width_px / (cx / EMU_PER_INCH), height_px / (cy / EMU_PER_INCH))
    return [f"الشريحة {k}: دقة {label} {dpi:.0f} بكسل لكل بوصة"] if dpi < min_dpi else []


def _clarity(data: bytes, prefix: str, label: str, min_share: float, min_dpi: int) -> list[str]:
    """مشكلات صور الأشكال ذات البادئة: ارتفاعها المعروض من منطقة المحتوى ودقتها بملء الشاشة."""
    problems = []
    content_cy = CONTENT_BOX[3]
    for k, _, cx, cy, width_px, height_px in _pictures(data, prefix):
        if cy < min_share * content_cy:
            problems.append(f"الشريحة {k}: {label} {cy / content_cy:.0%} من ارتفاع منطقة المحتوى")
        problems += _dpi(k, label, cx, cy, width_px, height_px, min_dpi)
    return problems


def _step_problems(k: int, cx: int, cy: int, width_px: int, height_px: int) -> list[str]:
    """الخطوة بعرض منطقتها كله، والكتلة التي لا يسعها ذلك (بلا فراغ أبيض يُقص عنده) بارتفاع منطقتها كله."""
    _, _, box_cx, box_cy = STEP_BOX
    if fills_width(width_px, height_px):
        return [f"الشريحة {k}: الخطوة {cx / box_cx:.0%} من عرض منطقتها"] if cx < box_cx - 1 else []
    return [f"الشريحة {k}: الكتلة {cy / box_cy:.0%} من ارتفاع منطقتها"] if cy < box_cy - 1 else []


def s7_clip_clarity(data: bytes) -> CheckResult:
    """وضوح المقطع (قرار المالك 2026-12-11): خطوة المثال تُعرض بعرض منطقتها كله، والكتلة بلا فراغ أبيض بارتفاعها كله؛ وما
    قُصّ بالقاعدة الأولى ارتفاعه المعروض 60% من منطقة المحتوى فأكثر. والدقة 150 بكسل لكل بوصة فأكثر بملء الشاشة."""
    problems = []
    content_cy = CONTENT_BOX[3]
    for k, shape, cx, cy, width_px, height_px in _pictures(data, CLIP_PREFIX):
        if shape.startswith(STEP_PREFIX):
            problems += _step_problems(k, cx, cy, width_px, height_px)
        elif cy < MIN_CLIP_SHARE * content_cy:
            problems.append(f"الشريحة {k}: المقطع {cy / content_cy:.0%} من ارتفاع منطقة المحتوى")
        problems += _dpi(k, "المقطع", cx, cy, width_px, height_px, MIN_CLIP_DPI)
    return _result("S7", problems)


def s16_graph_clarity(data: bytes) -> CheckResult:
    """وضوح رسم البند في الملف: لا يقل عن `MIN_GRAPH_SHARE` من ارتفاع منطقة المحتوى ولا عن `MIN_GRAPH_DPI`."""
    return _result("S16", _clarity(data, GRAPH_PREFIX, "الرسم", MIN_GRAPH_SHARE, MIN_GRAPH_DPI))


def _luminance(hex_color: str) -> float:
    def channel(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(fg: str, bg: str) -> float:
    hi, lo = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _inside(inner: tuple[int, int, int, int], outer: tuple[int, int, int, int]) -> bool:
    x, y, cx, cy = inner
    ox, oy, ocx, ocy = outer
    return ox <= x and oy <= y and x + cx <= ox + ocx and y + cy <= oy + ocy


def s8_identity(data: bytes) -> CheckResult:
    """الهوية: كل لون من ألوان «أوراق»، والذهبي للتزيين لا للنص، والعناوين بخط Cairo، وتباين كل نص وخلفيته 4.5:1 فأكثر
    (الخلفية العنابي إن وقع النص داخل مستطيل عنابي، وإلا الأبيض)."""
    problems = []
    with zipfile.ZipFile(BytesIO(data)) as z:
        for k, name in enumerate(_slide_names(z), 1):
            root = _xml(z.read(name))
            foreign = sorted({c.get("val") for c in root.iter(f"{{{A}}}srgbClr")} - PALETTE)
            if foreign:
                problems.append(f"الشريحة {k}: ألوان من خارج الهوية {foreign}")
            shapes = list(root.iter(f"{{{P}}}sp"))
            brand_boxes = [
                _box(s.find("p:spPr", NS))
                for s in shapes
                if s.find("p:txBody", NS) is None
                and (fill := s.find("p:spPr/a:solidFill/a:srgbClr", NS)) is not None
                and fill.get("val") == BRAND
            ]
            for s in shapes:
                body = s.find("p:txBody", NS)
                if body is None:
                    continue
                box = _box(s.find("p:spPr", NS))
                background = BRAND if box and any(_inside(box, b) for b in brand_boxes if b) else WHITE
                is_title = s.find("p:nvSpPr/p:cNvPr", NS).get("name", "").startswith("عنوان")
                for run in body.iter(f"{{{A}}}r"):
                    color = run.find("a:rPr/a:solidFill/a:srgbClr", NS)
                    if color is None:
                        problems.append(f"الشريحة {k}: نص بلا لون صريح")
                        continue
                    value = color.get("val")
                    if value == GOLD:
                        problems.append(f"الشريحة {k}: الذهبي لون نص")
                    if contrast(value, background) < MIN_CONTRAST:
                        problems.append(f"الشريحة {k}: تباين {value} على {background} دون {MIN_CONTRAST}:1")
                    if is_title and run.find("a:rPr/a:latin", NS).get("typeface") != TITLE_FONT:
                        problems.append(f"الشريحة {k}: العنوان بغير خط {TITLE_FONT}")
    return _result("S8", sorted(set(problems), key=problems.index))


def _content_type(types: ET.Element, part: str) -> str | None:
    for o in types.findall(f"{{{CT}}}Override"):
        if o.get("PartName") == "/" + part:
            return o.get("ContentType")
    ext = part.rsplit(".", 1)[-1]
    for d in types.findall(f"{{{CT}}}Default"):
        if d.get("Extension") == ext:
            return d.get("ContentType")
    return None


def s12_package(data: bytes, rebuilt: bytes) -> CheckResult:
    """الملف يُفتح: كل جزء XML يُقرأ، ولكل جزء نوع، وكل علاقة داخلية تصل إلى جزء موجود، والشرائح المعلنة هي الموجودة، ولا
    عنصر نائب فارغ في شريحة أو صفحة ملاحظات؛ وحتمي: بناؤه ثانيةً من المدخل نفسه يعطي الملف نفسه بايتًا بايت."""
    problems = []
    if data != rebuilt:
        problems.append("الملف غير حتمي: بناؤه ثانيةً أعطى بايتات مختلفة")
    try:
        z = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile:
        return _result("S12", [*problems, "الملف ليس حزمة ZIP"])
    with z:
        names = set(z.namelist())
        if "[Content_Types].xml" not in names:
            return _result("S12", [*problems, "لا [Content_Types].xml"])
        types = _xml(z.read("[Content_Types].xml"))
        for o in types.findall(f"{{{CT}}}Override"):
            if o.get("PartName").lstrip("/") not in names:
                problems.append(f"نوع لجزء غير موجود {o.get('PartName')}")
        for name in sorted(names - {"[Content_Types].xml"}):
            if _content_type(types, name) is None:
                problems.append(f"جزء بلا نوع {name}")
            if name.endswith((".xml", ".rels")):
                try:
                    _xml(z.read(name))
                except ET.ParseError:
                    problems.append(f"جزء لا يُقرأ {name}")
                    continue
            if name.endswith(".rels"):
                folder = posixpath.dirname(posixpath.dirname(name))
                for rel in _xml(z.read(name)).findall(f"{{{PKG}}}Relationship"):
                    if rel.get("TargetMode") == "External":
                        continue
                    target = posixpath.normpath(posixpath.join(folder, rel.get("Target")))
                    if target not in names:
                        problems.append(f"علاقة إلى جزء غير موجود {name} ← {rel.get('Target')}")
        if problems:
            return _result("S12", problems)
        presentation = _xml(z.read("ppt/presentation.xml"))
        listed = [
            _rels(z, "ppt/presentation.xml").get(s.get(f"{{{R}}}id"))
            for s in presentation.iter(f"{{{P}}}sldId")
        ]
        if listed != _slide_names(z):
            problems.append("الشرائح المعلنة في العرض لا تطابق أجزاء الشرائح")
        for name in sorted(
            n for n in names if n.startswith(("ppt/slides/slide", "ppt/notesSlides/notesSlide"))
        ):
            if not name.endswith(".xml"):
                continue
            for sp in _xml(z.read(name)).iter(f"{{{P}}}sp"):
                if sp.find("p:nvSpPr/p:nvPr/p:ph", NS) is None:
                    continue
                if not "".join(t.text or "" for t in sp.iter(f"{{{A}}}t")).strip():
                    problems.append(f"عنصر نائب فارغ في {name}")
    return _result("S12", problems)


def s15_native_math(data: bytes) -> CheckResult:
    """لا صيغة مكتوبة نصًّا على شريحة: كل متغير ورمز وأمر داخل معادلة أصلية (بديل `mc:Fallback` خارج الفحص)."""
    problems = []
    with zipfile.ZipFile(BytesIO(data)) as z:
        for k, name in enumerate(_slide_names(z), 1):
            root = _xml(z.read(name))
            for parent in list(root.iter()):
                for child in parent.findall(f"{{{MC}}}Fallback"):
                    parent.remove(child)
            for t in root.iter(f"{{{A}}}t"):
                text = t.text or ""
                if "$" in text or "\\" in text or any(is_math for is_math, _ in segments(text)):
                    problems.append(f"الشريحة {k}: صيغة نصية لا معادلة: {text}")
    return _result("S15", problems)


def _click_targets(root: ET.Element) -> list[str]:
    """أرقام الأشكال التي يُظهرها مؤثر دخول عند النقر في تسلسل الشريحة الرئيس (تعيين `style.visibility` إلى `visible`)."""
    targets = []
    for ctn in root.iter(f"{{{P}}}cTn"):
        if ctn.get("presetClass") != "entr" or ctn.get("nodeType") != "clickEffect":
            continue
        for behavior in ctn.iter(f"{{{P}}}set"):
            names = [n.text for n in behavior.iter(f"{{{P}}}attrName")]
            value = behavior.find("p:to/p:strVal", NS)
            target = behavior.find("p:cBhvr/p:tgtEl/p:spTgt", NS)
            if (
                names == ["style.visibility"]
                and value is not None
                and value.get("val") == "visible"
                and target is not None
            ):
                targets.append(target.get("spid"))
    return targets


def s17_answer_reveal(data: bytes) -> CheckResult:
    """إطار الإجابة الصحيحة يظهر بالنقر: إطار واحد على الأكثر في الشريحة، يُظهره مؤثر دخول عند النقر، ولا مؤثر لشكل غير
    موجود؛ فلا تظهر إجابة على الشاشة قبل أن ينقر المعلم (في عارض يشغّل الحركات)."""
    problems = []
    with zipfile.ZipFile(BytesIO(data)) as z:
        for k, name in enumerate(_slide_names(z), 1):
            root = _xml(z.read(name))
            shapes = {c.get("id"): c.get("name", "") for c in root.iter(f"{{{P}}}cNvPr")}
            markers = [i for i, shape in shapes.items() if shape.startswith(ANSWER_PREFIX)]
            targets = _click_targets(root)
            if len(markers) > 1:
                problems.append(f"الشريحة {k}: {len(markers)} أطر إجابة")
            problems += [f"الشريحة {k}: إطار الإجابة ظاهر بلا نقر" for i in markers if i not in targets]
            problems += [f"الشريحة {k}: مؤثر لشكل غير موجود {i}" for i in targets if i not in shapes]
    return _result("S17", problems)


def s18_slide_timer(data: bytes) -> CheckResult:
    """مؤقت الشريحة (قرار المالك 2026-12-12): شكل مؤقت واحد على الأكثر يُخرجه مؤثر «مسح» (presetID 22) بمدة موجبة في أول
    مجموعة من التسلسل الرئيس تبدأ مع الشريحة (`onBegin`)، ولا مؤثر مؤقت لغير شكل مؤقت؛ والتسلسل حينها بلا قفز
    (`nextAc="none"`)، وإلا أنهت نقرة كشف الإجابة الشريط قبل وقته (مقيس في عرض حقيقي في PowerPoint)."""
    problems = []
    with zipfile.ZipFile(BytesIO(data)) as z:
        for k, name in enumerate(_slide_names(z), 1):
            root = _xml(z.read(name))
            shapes = {c.get("id"): c.get("name", "") for c in root.iter(f"{{{P}}}cNvPr")}
            markers = [i for i, shape in shapes.items() if shape.startswith(TIMER_PREFIX)]
            effects = [
                ctn
                for ctn in root.iter(f"{{{P}}}cTn")
                if ctn.get("presetClass") == "exit" and ctn.get("presetID") == "22"
            ]
            if len(markers) > 1:
                problems.append(f"الشريحة {k}: {len(markers)} أشكال مؤقت")
            targets = []
            for ctn in effects:
                target = ctn.find(".//p:spTgt", NS)
                spid = None if target is None else target.get("spid")
                targets.append(spid)
                if spid not in markers:
                    problems.append(f"الشريحة {k}: مؤثر مؤقت لغير شكل مؤقت {spid}")
                wipe = ctn.find("p:childTnLst/p:animEffect/p:cBhvr/p:cTn", NS)
                if wipe is None or not (wipe.get("dur") or "").isdigit() or int(wipe.get("dur")) <= 0:
                    problems.append(f"الشريحة {k}: مؤقت بلا مدة موجبة")
            problems += [f"الشريحة {k}: مؤقت بلا مؤثر" for i in markers if i not in targets]
            if not effects:
                continue
            seq = root.find(".//p:seq", NS)
            first = seq.find("p:cTn/p:childTnLst/p:par", NS)
            starts = [] if first is None else first.findall("p:cTn/p:stCondLst/p:cond", NS)
            if not any(c.get("evt") == "onBegin" for c in starts) or effects[0] not in list(first.iter()):
                problems.append(f"الشريحة {k}: المؤقت لا يبدأ مع الشريحة")
            if seq.get("nextAc") != "none":
                problems.append(f"الشريحة {k}: النقرة تقفز المؤقت إلى نهايته (nextAc)")
    return _result("S18", problems)


def check_pptx(data: bytes, rebuilt: bytes) -> tuple[CheckResult, ...]:
    """معايير الملف بترتيب رموزها."""
    return (
        s7_clip_clarity(data),
        s8_identity(data),
        s12_package(data, rebuilt),
        s15_native_math(data),
        s16_graph_clarity(data),
        s17_answer_reveal(data),
        s18_slide_timer(data),
    )
