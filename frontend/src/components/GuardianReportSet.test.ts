import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Paper, Part } from "@/stores/papers";
import type { PaperHeaderData, PrintProfile } from "@/stores/print";
import type { GuardianReport, GuardianReports } from "@/types/guardianReport";
import GuardianReportSet from "./GuardianReportSet.vue";
import PaperHeader from "./PaperHeader.vue";
import PaperSheet from "./PaperSheet.vue";

const part: Part = {
  label: "",
  lesson: "1.2",
  lesson_title: "حساب النهايات",
  marks: 1,
  level: "A",
  stem: "س",
  options: [],
  answer: "$2$",
  answer_index: -1,
  steps: [],
  graph: null,
  option_graphs: [],
  variant: "v",
  fingerprint: "f",
  slot: { kind: "essay", level: "", needs_graph: false },
};

const paper: Paper = {
  kind: "worksheet",
  form: "A",
  generator_version: "g",
  blueprint: "",
  lesson_code: "",
  title: "تدريب الأسبوع",
  seed: 5,
  total_marks: 5,
  is_forecast: false,
  level_marks: {},
  level_counts: {},
  level: "",
  grade: "الصف 12",
  questions: [{ number: 1, kind: "essay", marks: 1, parts: [part] }],
};

const profile: PrintProfile = {
  school: "مدرسة",
  teacher_name: "معلم",
  subject: "الرياضيات",
  grade: "صف الملف",
  exam_minutes: 150,
  exam_instructions: "",
  worksheet_instructions: "",
};

const header = (p: Paper): PaperHeaderData => ({
  school: profile.school,
  teacher: profile.teacher_name,
  subject: profile.subject,
  grade: p.grade ?? "",
  title: p.title,
  minutes: null,
  date: "",
  section: "",
  totalMarks: p.total_marks,
  instructions: "",
  seed: p.seed,
});

function report(student: string, enrollment: string, withPaper: boolean): GuardianReport {
  return {
    student,
    enrollment_no: enrollment,
    lessons: [
      { code: "1.2", title: "حساب النهايات", level: "not_yet", label: "يحتاج تدريبًا", error: "خطأ في التعويض" },
      { code: "1.10", title: "درس عاشر", level: "mastered", label: "أتقنه", error: "" },
      { code: "1.11", title: "درس جديد", level: "unmeasured", label: "لم يكتمل القياس (إجابتان)", error: "" },
    ],
    paper: withPaper ? paper : null,
  };
}

function render(reports: GuardianReport[]) {
  const data: GuardianReports = { grade: "الصف 12", week_start: "2026-11-29", week_end: "2026-12-03", section: "12/3", reports };
  return mount(GuardianReportSet, {
    props: { reports: data, profile, date: "05/12/2026", header },
    global: { stubs: { MathText: true, GraphPlot: true } },
  });
}

describe("GuardianReportSet", () => {
  it("صفحات كل طالب متتالية: التقرير ثم ورقته ثم مفتاحها، وكل صفحة كتلة تبدأ صفحة جديدة", () => {
    const wrapper = render([report("طالب أول", "1001", true), report("طالب ثان", "1002", true)]);
    const blocks = wrapper.findAll(".form-block");
    expect(blocks).toHaveLength(6);
    const kinds = blocks.map((block) =>
      block.find(".guardian-report").exists() ? "report" : block.find(".answer-key").exists() ? "key" : "paper",
    );
    expect(kinds).toEqual(["report", "paper", "key", "report", "paper", "key"]);
    expect(blocks[0].text()).toContain("طالب أول (1001)");
    expect(blocks[1].text()).toContain("طالب أول (1001)");
    expect(blocks[2].text()).toContain("طالب أول (1001)");
    expect(blocks[3].text()).toContain("طالب ثان (1002)");
    const headers = wrapper.findAllComponents(PaperHeader).map((h) => h.props("header") as PaperHeaderData);
    expect(headers.map((h) => [h.student, h.section])).toEqual([
      ...Array(3).fill(["طالب أول (1001)", "12/3"]),
      ...Array(3).fill(["طالب ثان (1002)", "12/3"]),
    ]);
  });

  it("سطر لكل درس بمستواه وخطئه الأشيع بلا أعداد، والدرس بلا خطأ شرطة", () => {
    const wrapper = render([report("طالب أول", "1001", true)]);
    const rows = wrapper.findAll(".levels tbody tr").map((row) => row.findAll("th, td").map((cell) => cell.text()));
    expect(rows).toEqual([
      ["1.2 حساب النهايات", "يحتاج تدريبًا", "خطأ في التعويض"],
      ["1.10 درس عاشر", "أتقنه", "—"],
      ["1.11 درس جديد", "لم يكتمل القياس (إجابتان)", "—"],
    ]);
    expect(wrapper.find(".guardian-report").text()).not.toMatch(/\d+\s*\/\s*\d+\s*(صحيح|إجابة)/);
    expect(wrapper.text()).toContain("أسبوع الدراسة من 29/11/2026 إلى 03/12/2026");
  });

  it("طالب بلا ورقة: صفحة تقريره وحدها بعبارة لا تدريب", () => {
    const wrapper = render([report("طالب أول", "1001", false)]);
    expect(wrapper.findAll(".form-block")).toHaveLength(1);
    expect(wrapper.text()).toContain("لا تدريب إضافي هذا الأسبوع.");
    expect(wrapper.find(".answer-key").exists()).toBe(false);
  });

  it("تذييل الملف الجاري واحد لكل صفحاته، وأوراق التدريب لا تضبطه", () => {
    const wrapper = render([report("طالب أول", "1001", true)]);
    expect(document.documentElement.style.getPropertyValue("--print-footer")).toBe(JSON.stringify("تقارير الأسبوع لأولياء الأمور"));
    expect(wrapper.findAllComponents(PaperSheet).map((sheet) => sheet.props("runningFooter"))).toEqual([false, false]);
  });

  it("صفحة فارغة عمدًا بعد الطالب الذي يطلبها الخادم وحده، داخل كتلته", () => {
    const wrapper = render([{ ...report("طالب أول", "1001", true), blank_after: true }, report("طالب ثان", "1002", true)]);
    const students = wrapper.findAll(".student-block");
    expect(students.map((block) => block.findAll(".blank-page").length)).toEqual([1, 0]);
    expect(students[0].findAll(".form-block")).toHaveLength(4);
    expect(students[0].find(".blank-page").text()).toBe("هذه الصفحة فارغة عمدًا.");
  });

  it("صف المقرر في ترويسة التقرير لا صف ملف الطباعة", () => {
    const wrapper = render([report("طالب أول", "1001", false)]);
    expect((wrapper.getComponent(PaperHeader).props("header") as PaperHeaderData).grade).toBe("الصف 12");
  });
});
