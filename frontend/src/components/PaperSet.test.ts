import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Paper, Part } from "@/stores/papers";
import type { PaperHeaderData } from "@/stores/print";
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
  it("صف لكل سؤال موضوعي بأربع دوائر، والمفتاح يظلّل الصحيحة فقط", () => {
    const blank = mount(AnswerSheet, { props: { paper: paper("A"), header: header(paper("A")) } });
    expect(blank.findAll(".row")).toHaveLength(2);
    expect(blank.findAll(".bubble")).toHaveLength(8);
    expect(blank.findAll(".filled")).toHaveLength(0);
    expect(blank.text()).toContain("ورقة الإجابة: اختبار");
    const key = mount(AnswerSheet, { props: { paper: paper("A"), header: header(paper("A")), answers: true } });
    expect(key.findAll(".filled").map((b) => b.text())).toEqual(["B", "D"]);
    expect(key.text()).toContain("مفتاح ورقة الإجابة");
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
    expect(sheets.map((s) => s.find("[data-test='sheet-code'] figcaption").text())).toEqual(codes.map((c) => c.code));
    expect(sheets.map((s) => NAMES.findIndex((name) => s.text().includes(name)))).toEqual([0, 1]);
    // بلا خانات فارغة ولا رقم قيد: الشعبة وحدها تحت الترويسة
    expect(sheets.map((s) => s.find("[data-test='answer-sheet-named']").text())).toEqual(["الشعبة: 10/3", "الشعبة: 10/3"]);
    expect(sheets.some((s) => s.text().includes("الرقم:"))).toBe(false);
    const keySheets = wrapper.findAll(".answer-sheet.key");
    expect(keySheets).toHaveLength(2);
    expect(keySheets.some((s) => s.find("[data-test='sheet-code']").exists())).toBe(false);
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
