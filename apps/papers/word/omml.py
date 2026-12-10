"""تحويل مجموعة LaTeX التي تولّدها المسائل إلى معادلات Word الأصلية (OMML).

المجموعة محدودة عمدًا بما يستعمله المولّدون: كسور وجذور وقوى وأدلّة ونهايات وأقواس متحجّمة
ودوال مثلثية ورموز وحالات (cases). كل ما خرج عنها يُكتب نصًا مجرّدًا فلا ينكسر الملف.
المصفوفة (array) تعالجها الواجهة جدولًا لأن حدود الجدول لا تُمثَّل في OMML (انظر split_array).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree import ElementTree
from xml.sax.saxutils import escape, quoteattr

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MATH_FONT = "Cambria Math"
# خصائص خط Word لكل تشغيلة؛ كاتب PPTX يبدلها بخصائص DrawingML
WORD_RUN_PROPS = f'<w:rPr><w:rFonts w:ascii="{MATH_FONT}" w:hAnsi="{MATH_FONT}"/></w:rPr>'

SYMBOLS = {
    "infty": "∞",
    "int": "∫",
    "cdot": "⋅",
    "to": "→",
    "rightarrow": "→",
    "le": "≤",
    "leq": "≤",
    "ge": "≥",
    "geq": "≥",
    "pm": "±",
    "mp": "∓",
    "cup": "∪",
    "cap": "∩",
    "pi": "π",
    "circ": "∘",
    "times": "×",
    "div": "÷",
    "ne": "≠",
    "neq": "≠",
    "approx": "≈",
    "langle": "⟨",
    "rangle": "⟩",
    "in": "∈",
    "ldots": "…",
    "dots": "…",
    "cdots": "⋯",
    "theta": "θ",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "Delta": "Δ",
    "lambda": "λ",
    "mu": "μ",
    "sigma": "σ",
    "omega": "ω",
    "epsilon": "ε",
    "varepsilon": "ε",
    "phi": "φ",
    "Rightarrow": "⇒",
    "Leftrightarrow": "⇔",
    "forall": "∀",
    "exists": "∃",
    "emptyset": "∅",
    "prime": "′",
    "angle": "∠",
    "triangle": "△",
    "parallel": "∥",
    "perp": "⊥",
    "sim": "∼",
}
BLACKBOARD = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
FUNCTIONS = {
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "ln",
    "log",
    "exp",
    "arcsin",
    "arccos",
    "arctan",
    "max",
    "min",
}
SPACES = {",", ";", ":", " ", "!", ">", "quad", "qquad"}
SILENT = {"displaystyle", "textstyle", "limits", "nolimits", "right"}
TOKEN = re.compile(r"\\[a-zA-Z]+|\\.|[{}^_&]|\s+|.", re.S)


@dataclass
class Run:
    text: str
    plain: bool = False
    normal: bool = False  # نص عادي داخل المعادلة: لا مسافات عملية حوله


def _run_xml(run: Run) -> str:
    props = '<m:rPr><m:sty m:val="p"/></m:rPr>' if run.plain else ""
    if run.normal:
        props = "<m:rPr><m:nor/></m:rPr>"
    return f'<m:r>{props}{WORD_RUN_PROPS}<m:t xml:space="preserve">{escape(run.text)}</m:t></m:r>'


def _xml(nodes: list) -> str:
    """يدمج الأحرف المتجاورة من النوع نفسه في تشغيلة واحدة ثم يسلسلها."""
    merged: list = []
    for node in nodes:
        if (
            isinstance(node, Run)
            and merged
            and isinstance(merged[-1], Run)
            and (merged[-1].plain, merged[-1].normal) == (node.plain, node.normal)
        ):
            merged[-1] = Run(merged[-1].text + node.text, node.plain, node.normal)
        else:
            merged.append(node)
    return "".join(_run_xml(n) if isinstance(n, Run) else n for n in merged)


class _Parser:
    def __init__(self, source: str) -> None:
        self.tokens = TOKEN.findall(source)
        self.pos = 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> str | None:
        token = self.peek()
        if token is not None:
            self.pos += 1
        return token

    def skip_space(self) -> None:
        while (token := self.peek()) is not None and token.isspace():
            self.pos += 1

    def group(self) -> list:
        """{...} أو ذرة واحدة."""
        self.skip_space()
        if self.peek() == "{":
            self.take()
            nodes = self.sequence(until="}")
            if self.peek() == "}":
                self.take()
            return nodes
        atom = self.atom()
        return [atom] if atom is not None else []

    def sequence(self, until: str | None = None) -> list:
        nodes: list = []
        while (token := self.peek()) is not None:
            if until is not None and token == until:
                break
            if token in ("\\right", "\\end"):
                break
            atom = self.atom()
            if atom is None:
                continue
            nodes.append(self.scripts(atom))
        return nodes

    def scripts(self, base):
        sub = sup = None
        while True:
            self.skip_space()
            token = self.peek()
            if token == "^" and sup is None:
                self.take()
                sup = self.group()
            elif token == "_" and sub is None:
                self.take()
                sub = self.group()
            else:
                break
        if sub is None and sup is None:
            return base
        e = f"<m:e>{_xml([base])}</m:e>"
        if sub is not None and sup is not None:
            return f"<m:sSubSup>{e}<m:sub>{_xml(sub)}</m:sub><m:sup>{_xml(sup)}</m:sup></m:sSubSup>"
        if sup is not None:
            return f"<m:sSup>{e}<m:sup>{_xml(sup)}</m:sup></m:sSup>"
        return f"<m:sSub>{e}<m:sub>{_xml(sub)}</m:sub></m:sSub>"

    def atom(self):
        token = self.take()
        if token is None or token.isspace() or token == "&":
            return None
        if token == "{":
            nodes = self.sequence(until="}")
            if self.peek() == "}":
                self.take()
            return _xml(nodes)
        if token.startswith("\\") and len(token) > 1:
            return self.command(token[1:])
        if token == "-":
            # بعد فاصلة الزوج المرتب إشارة لا طرح: النص العادي يمنع مسافتي العملية «(5, − 1)»
            before = next((t for t in reversed(self.tokens[: self.pos - 1]) if not t.isspace()), "")
            return Run("−", normal=before == ",")
        return Run(token)

    def command(self, name: str):
        if name in ("dfrac", "frac", "tfrac"):
            num, den = self.group(), self.group()
            return f"<m:f><m:num>{_xml(num)}</m:num><m:den>{_xml(den)}</m:den></m:f>"
        if name == "sqrt":
            return self.root()
        if name == "left":
            return self.delimited()
        if name == "lim":
            return self.limit()
        if name in SILENT:
            return None
        if name in ("text", "mbox", "mathrm", "mathbf", "operatorname"):
            return Run("".join(self.text_group()), plain=True)
        if name == "mathbb":
            return Run("".join(BLACKBOARD.get(c, c) for c in self.text_group()))
        if name == "overline":
            return f'<m:bar><m:barPr><m:pos m:val="top"/></m:barPr><m:e>{_xml(self.group())}</m:e></m:bar>'
        if name == "begin":
            return self.environment()
        if name in FUNCTIONS:
            return Run(name, plain=True)
        if name in SYMBOLS:
            return Run(SYMBOLS[name])
        if name in SPACES:
            return Run(" ")
        if name in ("{", "}", "|", "%", "#", "&", "$"):
            return Run(name)
        return Run(name)

    def root(self):
        self.skip_space()
        degree = ""
        if self.peek() == "[":
            self.take()
            parts: list = []
            while self.peek() not in ("]", None):
                atom = self.atom()
                if atom is not None:
                    parts.append(atom)
            self.take()
            degree = f"<m:deg>{_xml(parts)}</m:deg>"
        body = self.group()
        props = "" if degree else '<m:radPr><m:degHide m:val="1"/></m:radPr>'
        return f"<m:rad>{props}{degree or '<m:deg/>'}<m:e>{_xml(body)}</m:e></m:rad>"

    def text_group(self) -> list[str]:
        self.skip_space()
        out: list[str] = []
        if self.peek() == "{":
            self.take()
            while self.peek() not in ("}", None):
                out.append(self.take() or "")
            self.take()
        else:
            out.append(self.take() or "")
        return out

    def limit(self):
        sub: list = []
        while True:
            self.skip_space()
            token = self.peek()
            if token in ("\\limits", "\\nolimits"):
                self.take()
            elif token == "_":
                self.take()
                sub = self.group()
            else:
                break
        if not sub:
            return Run("lim", plain=True)
        word = f"<m:e>{_xml([Run('lim', plain=True)])}</m:e>"
        return f"<m:limLow>{word}<m:lim>{_xml(sub)}</m:lim></m:limLow>"

    def delimited(self):
        opening = self.delimiter()
        body = self.sequence()
        if self.peek() == "\\right":
            self.take()
        closing = self.delimiter()
        return self.delim_xml(opening, closing, _xml(body))

    def delimiter(self) -> str:
        self.skip_space()
        token = self.take() or "."
        if token.startswith("\\"):
            token = {"\\{": "{", "\\}": "}", "\\|": "‖", "\\lvert": "|", "\\rvert": "|"}.get(token, "")
        return "" if token == "." else token

    @staticmethod
    def delim_xml(opening: str, closing: str, body: str) -> str:
        return (
            f"<m:d><m:dPr><m:begChr m:val={quoteattr(opening)}/><m:endChr m:val={quoteattr(closing)}/></m:dPr>"
            f"<m:e>{body}</m:e></m:d>"
        )

    def environment(self):
        name = "".join(self.text_group())
        rows = self.rows()
        if name == "cases":
            cols = max((len(row) for row in rows), default=1)
            lines = ""
            for row in rows:
                cells = "".join(
                    f"<m:e>{_xml(cell if i == 0 else [Run(chr(0x2003))] + cell)}</m:e>"
                    for i, cell in enumerate(row)
                )
                lines += f"<m:mr>{cells}</m:mr>"
            matrix = (
                f'<m:m><m:mPr><m:mcs><m:mc><m:mcPr><m:count m:val="{cols}"/><m:mcJc m:val="left"/></m:mcPr></m:mc></m:mcs>'
                f"</m:mPr>{lines}</m:m>"
            )
            return self.delim_xml("{", "", matrix)
        return _xml([item for row in rows for cell in row for item in cell])

    def rows(self) -> list[list[list]]:
        """يقرأ حتى \\end{...}: صفوف تفصلها \\\\ وخلايا تفصلها &."""
        rows: list[list[list]] = [[[]]]
        while (token := self.peek()) is not None:
            if token == "\\end":
                self.take()
                self.text_group()
                break
            if token == "\\\\":
                self.take()
                rows.append([[]])
            elif token == "&":
                self.take()
                rows[-1].append([])
            elif token == "\\hline":
                self.take()
            else:
                atom = self.atom()
                if atom is not None:
                    rows[-1][-1].append(self.scripts(atom))
        return rows


def _math(body: str) -> str:
    return f'<m:oMath xmlns:m="{M_NS}" xmlns:w="{W_NS}">{body}</m:oMath>'


def to_omml(latex: str, *, room_cm: float | None = None, pt: float | None = None) -> str:
    """معادلة سطرية كاملة: عنصر m:oMath جاهز للإلحاق بفقرة.

    room_cm عرض السطر المتاح لها في حاويها. Word يكسر المعادلة السطرية عند علامات العلاقة والعمليات، فكانت
    «$g(x)=x^2$» تنقسم بين سطرين عند «=». المعادلة التي يتسع لها السطر تُكتب في صندوق لا ينكسر (m:box بـ
    m:noBreak) فتنزل كاملة إلى السطر التالي؛ والأعرض من سطرها تبقى بلا صندوق فتنكسر داخله، لأن الصندوق الأعرض
    من حاويه يخرج عن الهامش ويُقصّ في الخلية (مقيس في Word). نظير `.math:not(.display)` في MathText.vue.
    None: بلا صندوق (كل موضع لا يُعرف عرضه). pt حجم المعادلة حين يخالف متن Word (الشرائح)، والعرض يتناسب معه."""
    body = _xml(_Parser(latex).sequence())
    if room_cm is not None and body and width_cm(_math(body), pt) <= room_cm:
        body = f'<m:box><m:boxPr><m:noBreak m:val="1"/></m:boxPr><m:e>{body}</m:e></m:box>'
    return _math(body)


# ---------- عرض المعادلة التقديري ----------
# تقدير زائد عمدًا (نحو 15% إلى 20% فوق قياس Word): المعادلة التي يُظن أنها أعرض من سطرها وهي تسعه تبقى قابلة
# للكسر كما كانت، والعكس (صندوق أعرض من حاويه) هو الخطأ الذي لا يُقبل.
MATH_PT = 11  # حجم معادلات Word: تشغيلاتها بلا حجم خاص فتأخذ حجم نمط Normal (‎_setup‎ في builder)
CHAR_EM = 0.6  # حرف أو رقم أو قوس
OPERATOR_EM = 1.3  # علامة علاقة أو عملية مع مسافتيها
SCRIPT_SCALE = 0.75  # الأس والدليل وحدّ النهاية
DELIMITER_EM = 0.45  # قوس متحجّم (m:d) من كل جانب
FRACTION_PAD_EM = 0.3
RADICAL_EM = 0.8
COLUMN_GAP_EM = 1.0
OPERATORS = frozenset("=<>≤≥≠≈+−±∓×÷⋅→∈∪∩⇒⇔∼")
_M = f"{{{M_NS}}}"
_PT_CM = 2.54 / 72


def _em(node: ElementTree.Element) -> float:
    tag = node.tag.rsplit("}", 1)[-1]

    def part(name: str) -> float:
        return sum(_em(child) for child in node.findall(f"{_M}{name}"))

    if tag.endswith("Pr"):
        return 0.0
    if tag == "r":
        text = "".join(t.text or "" for t in node.findall(f"{_M}t"))
        return sum(OPERATOR_EM if ch in OPERATORS else CHAR_EM for ch in text)
    if tag == "f":
        return max(part("num"), part("den")) + FRACTION_PAD_EM
    if tag in ("sSup", "sSub", "sSubSup"):
        return part("e") + SCRIPT_SCALE * max(part("sub"), part("sup"))
    if tag == "rad":
        return part("e") + RADICAL_EM + SCRIPT_SCALE * part("deg")
    if tag == "d":
        return part("e") + 2 * DELIMITER_EM
    if tag == "limLow":
        return max(part("e"), SCRIPT_SCALE * part("lim"))
    if tag == "m":
        rows = [[_em(cell) for cell in row.findall(f"{_M}e")] for row in node.findall(f"{_M}mr")]
        columns = max((len(row) for row in rows), default=0)
        widest = [max((row[c] for row in rows if c < len(row)), default=0.0) for c in range(columns)]
        return sum(widest) + COLUMN_GAP_EM * max(columns - 1, 0)
    return sum(_em(child) for child in node)  # oMath وe وnum وbar وbox: عرض ما فيها متتاليًا


def width_cm(omml: str, pt: float | None = None) -> float:
    """عرض معادلة OMML التقديري بالسنتيمتر بحجم pt (افتراضًا متن Word، MATH_PT)."""
    return _em(ElementTree.fromstring(omml)) * (pt or MATH_PT) * _PT_CM  # noqa: S314 — النص من to_omml نفسه لا من الخارج


ARRAY = re.compile(r"^(.*?)\\begin\{array\}\{([^}]*)\}(.*?)\\end\{array\}(.*)$", re.S)


@dataclass
class ArrayTable:
    spec: str
    rows: list[list[str]]
    rules_above: list[bool]  # \hline قبل الصف


def split_array(latex: str) -> tuple[str, ArrayTable, str] | None:
    """مصفوفة LaTeX (جدول قيم) → (ما قبلها، جدولها، ما بعدها)، أو None إن لم تكن مصفوفة."""
    match = ARRAY.match(latex.strip())
    if not match:
        return None
    before, spec, body, after = match.groups()
    rows: list[list[str]] = []
    rules: list[bool] = []
    for raw in re.split(r"\\\\", body):
        text = raw.replace("\\hline", "").strip()
        if not text:
            continue
        rows.append([cell.strip() for cell in text.split("&")])
        rules.append("\\hline" in raw)
    return before, ArrayTable(spec=spec, rows=rows, rules_above=rules), after
