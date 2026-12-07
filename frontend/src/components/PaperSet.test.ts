import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Paper, Part } from "@/stores/papers";
import type { PaperHeaderData } from "@/stores/print";
import GRID from "@/data/answerGrid.json";
import { qrPath, qrSize } from "@/utils/qrPath";
import AnswerSheet from "./AnswerSheet.vue";
import PaperSet from "./PaperSet.vue";

function part(overrides: Partial<Part> = {}): Part {
  return {
    label: "",
    lesson: "1.2",
    lesson_title: "حساب النهايات",
    marks: 1,
    level: "A",
    stem: "س",
    options: ["$1$", "$2$", "$3$", "$4$"],
    answer: "$2$",
    answer_index: 1,
    steps: [],
    graph: null,
    option_graphs: [],
    variant: "v",
    fingerprint: "f",
    slot: { kind: "mcq", level: "", needs_graph: false },
    ...overrides,
  };
}

function paper(form: "A" | "B"): Paper {
  return {
    kind: "exam",
    form,
    generator_version: "g",
    blueprint: "bp",
    lesson_code: "",
    title: "اختبار",
    seed: 9,
    total_marks: 3,
    is_forecast: false,
    level_marks: {},
    level_counts: {},
    level: "",
    questions: [
      { number: 1, kind: "mcq", marks: 1, parts: [part({ fingerprint: `${form}1` })] },
      { number: 2, kind: "mcq", marks: 1, parts: [part({ fingerprint: `${form}2`, answer_index: 3 })] },
      {
        number: 3,
        kind: "essay",
        marks: 1,
        parts: [part({ fingerprint: `${form}3`, options: [], answer_index: -1, slot: { kind: "essay", level: "", needs_graph: false } })],
      },
    ],
  };
}

const header = (p: Paper): PaperHeaderData => ({
  school: "",
  teacher: "",
  subject: "الرياضيات",
  grade: "",
  title: p.title,
  minutes: 150,
  date: "",
  section: "",
  totalMarks: p.total_marks,
  instructions: "",
  seed: p.seed,
});

describe("AnswerSheet", () => {
  const num = (w: { attributes: (name: string) => string | undefined }, name: string) => Number(w.attributes(name));
  const inBox = (x: number, y: number, box: { x0: number; y0: number; x1: number; y1: number }) =>
    box.x0 <= x && x <= box.x1 && box.y0 <= y && y <= box.y1;
  const CODE = { code: `3/E/21/A/7/a1b2c3d4e5f6/0f1e2d3c4b5a:${"D".repeat(22)}`, qr: ["1101", "0110", "1011", "0101"] };

  it("صف لكل سؤال موضوعي بأربع دوائر، والمفتاح يظلّل الصحيحة فقط", () => {
    const blank = mount(AnswerSheet, { props: { paper: paper("A"), header: header(paper("A")) } });
    expect(blank.findAll(".row")).toHaveLength(2);
    expect(blank.findAll(".bubble")).toHaveLength(8);
    expect(blank.findAll(".filled")).toHaveLength(0);
    expect(blank.text()).toContain("ورقة الإجابة: اختبار");
    const key = mount(AnswerSheet, { props: { paper: paper("A"), header: header(paper("A")), answers: true } });
    expect(key.findAll(".filled").map((b) => b.attributes("data-option"))).toEqual(["B", "D"]);
    expect(key.text()).toContain("مفتاح ورقة الإجابة");
  });

  it("الإطار SVG بالمليمتر من المواصفة: مقاسه وعلاماته الأربع ودوائر كل خانة بإحداثياتها (M7.2 ب)", () => {
    const wrapper = mount(AnswerSheet, { props: { paper: paper("A"), header: header(paper("A")) } });
    const svg = wrapper.get("[data-test='answer-grid']");
    expect(svg.attributes("viewBox")).toBe(`0 0 ${GRID.width} ${GRID.height}`);
    expect(svg.attributes("width")).toBe(`${GRID.width}mm`);
    expect(svg.attributes("height")).toBe(`${GRID.height}mm`);
    // العلامات: مسار لكل علامة بخلاياها («1» داكنة) في صندوقها
    const markers = wrapper.findAll("[data-test='marker']");
    expect(markers.map((m) => num(m, "data-marker"))).toEqual(GRID.markers.map((m) => m.id));
    markers.forEach((m, i) => {
      const spec = GRID.markers[i];
      expect(m.attributes("d")).toBe(qrPath(spec.cells, 0));
      expect(m.attributes("transform")).toBe(`translate(${spec.x} ${spec.y}) scale(${spec.size / spec.cells.length})`);
      expect(m.classes()).toContain("ink");
    });
    // الخانة i للسؤال الموضوعي i برقمه المطبوع، ودوائرها بمراكز المواصفة ونصف قطرها حافةً خارجية
    const rows = wrapper.findAll(".row");
    rows.forEach((row, i) => {
      const slot = GRID.slots[i];
      expect(num(row, "data-slot")).toBe(slot.slot);
      const number = row.get(".num");
      expect(number.text()).toBe(String(paper("A").questions[i].number));
      // رقم السؤال على خط أساسه: أعلى أرقامه بارتفاع المواصفة ومركزها على صفّ الدوائر، كما يرسمه Word
      expect(num(number, "font-size") * GRID.fonts.number.digit_top).toBeCloseTo(GRID.number_height);
      expect(num(number, "y") - GRID.number_height / 2).toBeCloseTo(slot.bubbles[0].cy);
      const circles = row.findAll("circle");
      expect(circles.map((c) => [c.attributes("data-option"), num(c, "cx"), num(c, "cy")])).toEqual(
        slot.bubbles.map((b) => [b.option, b.cx, b.cy]),
      );
      for (const c of circles) expect(num(c, "r") + num(c, "stroke-width") / 2).toBeCloseTo(GRID.bubble_radius);
    });
    // الحروف بنمط المواصفة: داخل كل دائرة فارغة رماديًّا بقيمة Word نفسها، أو فوق كل عمود مستعمل وحده والدوائر فارغة
    const headers = wrapper.findAll("[data-test='answer-grid-header']");
    if (GRID.label_style === "inside") {
      expect(wrapper.findAll(".label").map((l) => l.text())).toEqual(["A", "B", "C", "D", "A", "B", "C", "D"]);
      expect(wrapper.get(".label").attributes("fill")).toBe(`rgb(${GRID.label_gray} ${GRID.label_gray} ${GRID.label_gray})`);
      expect(headers).toHaveLength(0);
    } else {
      expect(wrapper.findAll(".label")).toHaveLength(0);
      const column0 = GRID.headers.filter((h) => h.column === 0);
      expect(headers.map((h) => [h.text(), num(h, "data-column"), num(h, "x"), num(h, "y")])).toEqual(
        column0.map((h) => [h.option, 0, h.cx, (h.box.y0 + h.box.y1) / 2 + GRID.number_height / 2]),
      );
      for (const h of headers) expect(num(h, "font-size") * GRID.fonts.number.letter_top).toBeCloseTo(GRID.number_height);
    }
    expect(wrapper.find("[data-test='answer-grid-code']").exists()).toBe(false);
  });

  it("المفتاح: الدائرة الصحيحة مملوءة بنصف القطر كاملًا بلا حرف، والبقية كورقة الطالب", () => {
    const key = mount(AnswerSheet, { props: { paper: paper("A"), header: header(paper("A")), answers: true, code: CODE } });
    const filled = key.findAll(".filled");
    expect(filled.map((c) => [num(c, "cx"), num(c, "cy"), num(c, "r")])).toEqual([
      [GRID.slots[0].bubbles[1].cx, GRID.slots[0].bubbles[1].cy, GRID.bubble_radius],
      [GRID.slots[1].bubbles[3].cx, GRID.slots[1].bubbles[3].cy, GRID.bubble_radius],
    ]);
    expect(key.findAll(".label")).toHaveLength(GRID.label_style === "inside" ? 6 : 0);
    // المفتاح بلا رمز ولا نصه ولو مُرِّر
    expect(key.find("[data-test='answer-grid-code']").exists()).toBe(false);
  });

  it("رمز النسخة في صندوقه بمنطقته الهادئة ونصه في صندوق نصه", () => {
    const wrapper = mount(AnswerSheet, {
      props: { paper: paper("A"), header: { ...header(paper("A")), student: "سالم" }, code: CODE },
    });
    const code = wrapper.get("[data-test='answer-grid-code']");
    const qr = code.get("path");
    expect(qr.attributes("d")).toBe(qrPath(CODE.qr));
    // الضلع بالوحدات مع المنطقة الهادئة يملأ صندوق الرمز
    const scale = GRID.code.size / qrSize(CODE.qr);
    expect(qr.attributes("transform")).toBe(`translate(${GRID.code.x} ${GRID.code.y}) scale(${scale})`);
    expect(qrSize(CODE.qr) * scale).toBeCloseTo(GRID.code.size);
    const text = code.get("text");
    expect(text.text()).toBe(CODE.code);
    expect(inBox(num(text, "x"), num(text, "y"), GRID.code_text)).toBe(true);
    // بأكبر حجم يسعه صندوقه من مقاييس خط الورقة: عرضه تقدّم حروفه الحقيقي (textLength)، وحبره بين أعلى المحارف
    // وأسفل نازلها متمركز في الصندوق، ويبلغ أحد البعدين حدّه
    const box = GRID.code_text;
    const [bottom, top] = GRID.fonts.code.ink;
    const advances: Record<string, number> = GRID.fonts.code.advances;
    const size = num(text, "font-size");
    const width = [...CODE.code].reduce((sum, ch) => sum + advances[ch], 0) * size;
    expect(num(text, "textLength")).toBeCloseTo(width);
    expect(text.attributes("lengthAdjust")).toBe("spacingAndGlyphs");
    expect(width).toBeLessThanOrEqual(box.x1 - box.x0 + 1e-9);
    expect((top - bottom) * size).toBeLessThanOrEqual(box.y1 - box.y0 + 1e-9);
    expect(Math.max(width / (box.x1 - box.x0), ((top - bottom) * size) / (box.y1 - box.y0))).toBeCloseTo(1);
    expect(num(text, "y") - ((top + bottom) / 2) * size).toBeCloseTo((box.y0 + box.y1) / 2);
    // لا رمز خارج الإطار بعد التذييل كما كان قبل الشبكة
    expect(wrapper.find("[data-test='sheet-code']").exists()).toBe(false);
  });

  it("الخانات ثابتة بالسعة: الزائد عنها رسالة صريحة لا شبكة مقصوصة", () => {
    const mcq = paper("A").questions[0];
    const many: Paper = {
      ...paper("A"),
      questions: Array.from({ length: GRID.capacity + 1 }, (_, i) => ({ ...mcq, number: i + 1 })),
    };
    const full: Paper = { ...many, questions: many.questions.slice(0, GRID.capacity) };
    const fits = mount(AnswerSheet, { props: { paper: full, header: header(full) } });
    expect(fits.findAll(".row")).toHaveLength(GRID.capacity);
    expect(fits.find("[data-test='answer-grid-over']").exists()).toBe(false);
    const wrapper = mount(AnswerSheet, { props: { paper: many, header: header(many) } });
    expect(wrapper.find("[data-test='answer-grid']").exists()).toBe(false);
    expect(wrapper.get("[data-test='answer-grid-over']").text()).toContain(String(GRID.capacity));
  });

  it("لا تُعرض لورقة بلا أسئلة موضوعية", () => {
    const essayOnly: Paper = { ...paper("A"), questions: [paper("A").questions[2]] };
    const wrapper = mount(AnswerSheet, { props: { paper: essayOnly, header: header(essayOnly) } });
    expect(wrapper.find(".answer-sheet").exists()).toBe(false);
  });
});

describe("PaperSet", () => {
  it("نموذج واحد بلا تظليل: ورقة ثم مفتاحها، بلا وسم النموذج", () => {
    const wrapper = mount(PaperSet, { props: { papers: [paper("A")], header, showKey: true } });
    expect(wrapper.findAll(".sheet:not(.answer-key):not(.answer-sheet)")).toHaveLength(1);
    expect(wrapper.findAll(".answer-key")).toHaveLength(1);
    expect(wrapper.findAll(".answer-sheet")).toHaveLength(0);
    expect(wrapper.findAll(".paper-header dt").map((d) => d.text())).not.toContain("النموذج");
  });

  it("نموذجان مع تظليل ومفاتيح: أ، تظليل أ، ب، تظليل ب، ثم مفتاح أ ومفتاحه المظلَّل، ثم ب", () => {
    const wrapper = mount(PaperSet, {
      props: { papers: [paper("A"), paper("B")], header, showKey: true, bubble: true, replaceable: true },
    });
    const order = wrapper
      .findAll("article")
      .map((a) => a.classes().filter((c) => c !== "sheet" && c !== "booklet").join("|") || "sheet");
    expect(order).toEqual([
      "sheet",
      "answer-sheet",
      "sheet",
      "answer-sheet",
      "answer-key",
      "answer-sheet|key",
      "answer-key",
      "answer-sheet|key",
    ]);
    expect(wrapper.findAll(".paper-header dt").map((d) => d.text())).toContain("النموذج");
    expect(wrapper.findAll(".part-tools")).toHaveLength(3); // الاستبدال على أ فقط
    expect(wrapper.findAll(".paper-header").filter((h) => h.text().includes("ب")).length).toBeGreaterThan(0);
  });

  it("حزمة الطلاب: رمز كل طالب على ورقته بترتيبها، لا في مفتاحها (M7.1 ب)", () => {
    const worksheet = (): Paper => ({ ...paper("A"), kind: "worksheet" });
    const codes = [
      { code: "2/R/g10-s1/1.1/7/a1b2c3d4e5f6:AAAAAAAAAAAAAAAAAAAAAA", qr: ["101", "010", "101"] },
      { code: "2/R/g10-s1/1.1/8/a1b2c3d4e5f6:BBBBBBBBBBBBBBBBBBBBBB", qr: ["110", "011", "101"] },
    ];
    const wrapper = mount(PaperSet, {
      props: { papers: [worksheet(), worksheet()], header, showKey: true, students: ["سالم", "مريم"], codes },
    });
    const sheets = wrapper.findAll(".sheet:not(.answer-key):not(.answer-sheet)");
    expect(sheets).toHaveLength(2);
    expect(sheets.map((s) => s.find("[data-test='sheet-code'] figcaption").text())).toEqual(codes.map((c) => c.code));
    expect(wrapper.findAll(".answer-key [data-test='sheet-code']")).toHaveLength(0);
    // بلا رموز لا رمز (النماذج والأوراق القديمة كما كانت)
    const plain = mount(PaperSet, { props: { papers: [paper("A")], header, showKey: true } });
    expect(plain.findAll("[data-test='sheet-code']")).toHaveLength(0);
  });

  it("نسخ الطلاب من ورقة محفوظة: نموذج كل نسخة مع الاسم، ثم مفتاح كل نموذج مرة بلا اسم (M7.1 ب2)", () => {
    const quiz = (form: "A" | "B"): Paper => ({ ...paper(form), kind: "quiz" });
    const NAMES = ["سالم المري", "مريم الكواري", "نورة السادة"];
    const codes = ["A", "B", "A"].map((form, i) => ({
      code: `3/Q/17/${form}/${i + 7}/a1b2c3d4e5f6/0f1e2d3c4b5a:${"C".repeat(22)}`,
      qr: ["101", "010", "101"],
    }));
    const wrapper = mount(PaperSet, {
      props: {
        papers: [quiz("A"), quiz("B"), quiz("A")],
        header,
        showKey: false,
        students: NAMES,
        codes,
        keys: [quiz("A"), quiz("B")],
        copies: true,
      },
    });
    const sheets = wrapper.findAll(".sheet:not(.answer-key):not(.answer-sheet)");
    expect(sheets).toHaveLength(3);
    const formOf = (el: (typeof sheets)[number]) => {
      const pair = el.findAll(".paper-header dt").findIndex((d) => d.text() === "النموذج");
      return pair < 0 ? "" : el.findAll(".paper-header dd")[pair].text();
    };
    expect(sheets.map(formOf)).toEqual(["أ", "ب", "أ"]);
    expect(sheets.map((s, i) => s.text().includes(NAMES[i]))).toEqual([true, true, true]);
    const keys = wrapper.findAll(".answer-key");
    expect(keys).toHaveLength(2); // مفتاح كل نموذج مرة لا مفتاح كل نسخة
    expect(keys.map((k) => NAMES.some((name) => k.text().includes(name)))).toEqual([false, false]);
    expect(wrapper.findAll(".answer-key [data-test='sheet-code']")).toHaveLength(0);
  });

  it("نسخ التجريبي: الاسم على الغلاف وورقة تظليل كل نسخة باسمه ورمزه، ومع مفتاح كل نموذج مفتاح ورقة إجابته (M7.1 ب3)", () => {
    const NAMES = ["سالم المري", "مريم الكواري"];
    const codes = ["A", "B"].map((form, i) => ({
      code: `3/E/21/${form}/${i + 7}/a1b2c3d4e5f6/0f1e2d3c4b5a:${"D".repeat(22)}`,
      qr: ["101", "010", "101"],
    }));
    const wrapper = mount(PaperSet, {
      props: {
        papers: [paper("A"), paper("B")],
        header: (p: Paper) => ({ ...header(p), section: "10/3" }),
        showKey: false,
        bubble: true,
        students: NAMES,
        codes,
        keys: [paper("A"), paper("B")],
        copies: true,
      },
    });
    const covers = wrapper.findAll(".sheet:not(.answer-key):not(.answer-sheet) p.student");
    expect(covers.filter((p) => p.text().startsWith("اسم الطالب")).map((p) => p.text())).toEqual(
      NAMES.map((name) => `اسم الطالب: ${name}`),
    );
    const sheets = wrapper.findAll(".answer-sheet:not(.key)");
    expect(sheets).toHaveLength(2);
    expect(sheets.map((s) => s.find("[data-test='answer-grid-code'] text").text())).toEqual(codes.map((c) => c.code));
    expect(sheets.map((s) => NAMES.findIndex((name) => s.text().includes(name)))).toEqual([0, 1]);
    // بلا خانات فارغة ولا رقم قيد: الشعبة وحدها تحت الترويسة
    expect(sheets.map((s) => s.find("[data-test='answer-sheet-named']").text())).toEqual(["الشعبة: 10/3", "الشعبة: 10/3"]);
    expect(sheets.some((s) => s.text().includes("الرقم:"))).toBe(false);
    const keySheets = wrapper.findAll(".answer-sheet.key");
    expect(keySheets).toHaveLength(2);
    expect(keySheets.some((s) => s.find("[data-test='answer-grid-code']").exists())).toBe(false);
    expect(keySheets.map((s) => NAMES.some((name) => s.text().includes(name)))).toEqual([false, false]);
  });

  it("الوجهان: صفحة فارغة عمدًا بعد النسخة التي يطلبها الخادم وحدها، قبل التالية وقبل المفاتيح", () => {
    const quiz = (form: "A" | "B"): Paper => ({ ...paper(form), kind: "quiz" });
    const NAMES = ["سالم المري", "مريم الكواري", "نورة السادة"];
    const props = {
      papers: [quiz("A"), quiz("B"), quiz("A")],
      header,
      showKey: false,
      students: NAMES,
      keys: [quiz("A"), quiz("B")],
      copies: true,
    };
    const wrapper = mount(PaperSet, { props: { ...props, blankAfter: [true, false, true] } });
    const blocks = wrapper.findAll(".form-block");
    const kinds = blocks.map((b) => (b.find(".blank-page").exists() ? "فراغ" : b.find(".answer-key").exists() ? "مفتاح" : "نسخة"));
    expect(kinds).toEqual(["نسخة", "فراغ", "نسخة", "نسخة", "فراغ", "مفتاح", "مفتاح"]);
    expect(wrapper.find(".blank-page").text()).toBe("هذه الصفحة فارغة عمدًا.");
    // بلا الحقل كما كان: لا صفحة فارغة في أي مخرج آخر
    expect(mount(PaperSet, { props }).findAll(".blank-page")).toHaveLength(0);
    expect(mount(PaperSet, { props: { papers: [paper("A"), paper("B")], header, showKey: true } }).findAll(".blank-page")).toHaveLength(0);
  });

  it("نموذج النسخة في ترويستها من `copies` لا من المفاتيح: النسخة المطبوعة منفردة لعدّ صفحاتها بترويستها نفسها", () => {
    const quiz = (form: "A" | "B"): Paper => ({ ...paper(form), kind: "quiz" });
    const formOf = (copies: boolean) => {
      const wrapper = mount(PaperSet, {
        props: { papers: [quiz("B")], header, showKey: false, students: ["سالم المري"], copies },
      });
      const sheet = wrapper.find(".sheet:not(.answer-key):not(.answer-sheet)");
      const pair = sheet.findAll(".paper-header dt").findIndex((d) => d.text() === "النموذج");
      return pair < 0 ? "" : sheet.findAll(".paper-header dd")[pair].text();
    };
    expect(formOf(true)).toBe("ب");
    expect(formOf(false)).toBe(""); // ورقة طالب في الحزمة العلاجية بلا نموذج
  });
});
