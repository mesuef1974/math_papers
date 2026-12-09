import { defineStore } from "pinia";
import { api, ApiError } from "@/api/client";
import { NO_PERMISSION_MESSAGE, useAuthStore } from "@/stores/auth";

export interface Lesson {
  code: string;
  title: string;
  unit: number;
  examinable: boolean;
  has_generator: boolean;
  levels: Level[];
  has_error_spotting?: boolean;
  has_contexts?: boolean; // لصيغة من الدرس قالب سياق معتمد (M8.3)
}

export type Level = "K" | "A" | "R";

// أسماء المستويات كما يراها المعلم؛ الرموز للخادم فقط.
export const LEVEL_NAMES: Record<Level, string> = { K: "سهل", A: "متوسط", R: "مهارات عليا" };
// عمود المستوى في مفتاح الحل بعمق المعرفة (قرار المالك 2026-11-18)؛ نظير KEY_LEVELS في word/builder.py
export const KEY_LEVELS: Record<Level, string> = { K: "DOK 1", A: "DOK 2", R: "DOK 3" };

export interface Blueprint {
  slug: string;
  title: string;
  total_marks: number;
  is_forecast: boolean;
  course: string; // معرّف مقرر الجدول
}

export interface Triangle {
  vertices: { name: string; x: number; y: number }[];
  labels: { side: [string, string]; text: string }[];
  right_angles: string[];
  ticks: { side: [string, string]; count: number }[];
  arcs?: { vertex: string; count: number; text: string }[]; // غائبان في المثلث المحفوظ قبلهما
  parallels?: { side: [string, string]; count: number }[];
  part_labels?: { side: [string, string]; text: string }[]; // أجزاء من أضلاع في المتداخلين
}

// قطع بين نقاط مسماة: قطع المثلث الداخلية، أو المتوازيات والقواطع، أو المستطيل ونموذج المساحة
export interface Cuts {
  points: { name: string; x: number; y: number }[];
  segments: { ends: [[number, number], [number, number]]; arrows: number }[];
  labels: { side: [string, string]; text: string }[];
  ticks: { side: [string, string]; count: number }[];
  squares: { vertex: string; arms: [string, string] }[];
  arcs: { vertex: string; arms: [string, string]; count: number }[];
  anchors?: { name: string; x: number; y: number }[]; // نقاط لا يُرسم اسمها
  vertices?: { name: string; x: number; y: number }[]; // رؤوس المستطيل المسماة
  center?: [number, number] | null;
  regions?: [number, number][][]; // المناطق المظللة
  texts?: { x: number; y: number; text: string }[]; // نصوص مثبتة عند نقاطها
}

export interface Graph {
  kind?: "plane" | "number_line" | "triangle"; // الغائب رسم مستوى (الأوراق المحفوظة قبله)
  figure?: { triangles: Triangle[]; cuts?: Cuts }; // محتوى الأشكال؛ فارغ أو غائب في غيرها
  intervals?: [number | null, number | null, boolean, boolean][]; // فترات خط الأعداد، null طرف غير محدود
  window: [number, number, number, number];
  label: string;
  curves: number[][][];
  dots: [number, number, boolean][];
  asymptotes: number[];
  lines: number[][][];
  regions?: number[][][]; // مناطق مظلّلة مضلعات مغلقة؛ غائبة حين لا منطقة
  axes?: [string, number, string][]; // محاور الدوران (x أو y، القيمة، التسمية)؛ غائبة حين لا محور
  axis_names?: [string, string]; // اسما المحورين (أفقي، رأسي) بدل x وy؛ غائب حين لا اسمان
  segments?: [number, number, number, number, boolean, boolean][]; // قطع (x0، y0، x1، y1، سهم عند الطرف الثاني؟، متقطعة؟)؛ غائبة حين لا قطعة
  dot_labels?: [number, number, string][]; // تسميات النقاط (x، y، النص)؛ غائبة حين لا تسمية
  angles?: [number, number, number, number, string, number][]; // أقواس الزوايا (رأس x، رأس y، بداية°، نهاية°، تسمية، نصف القطر)؛ غائبة حين لا قوس
}

export type QuestionKind = "mcq" | "essay";

// قيود الخانة كما وُلِّدت؛ تلزم الاستبدال ونموذج B.
export interface Slot {
  kind: QuestionKind;
  level: Level | "";
  needs_graph: boolean;
}

// بند في توزيع درجة الفرع المقالي: خطوة أو خطوات مدموجة بدرجتها (أنصاف)، أو الجواب النهائي (steps فارغة).
export interface MarkItem {
  steps: string[];
  marks: number;
  final: boolean;
}

export interface BookSource {
  kind: "example" | "practice";
  number: number;
  page: number | null;
  exercises?: number[];
}

// حل «اكتشف الخطأ»: خطواته المعروضة وتشخيصه؛ diagnosis اسم نوع الخطأ يشتقه الخادم.
export interface Spotting {
  steps: string[];
  wrong_step: number;
  error_kind: string;
  correct_step: string;
  diagnosis: string;
}

export interface Part {
  label: string;
  lesson: string;
  lesson_title: string;
  marks: number;
  level: Level;
  stem: string;
  options: string[];
  answer: string;
  answer_index: number; // موضع الخيار الصحيح، -1 للمقالي
  steps: string[];
  marking?: MarkItem[]; // يحسبه الخادم؛ فارغ للموضوعي ولما لا درجة له
  graph: Graph | null;
  option_graphs: Graph[];
  // رسم الإجابة لسؤال «مثّل بيانيًا»: في المفتاح وحده؛ الأوراق المحفوظة قبله بلا هذا الحقل
  answer_graph?: Graph | null;
  variant: string;
  // مصدر فكرة الجزء في كتاب الطالب (أرقام فقط)، ونصه المشتق في الخادم «ص 5، مثال 1»؛ فارغ لصيغة بلا مثال ولما حُفظ قبله.
  source?: BookSource | null;
  source_label?: string;
  // خلايا أعمدة المفتاح «الصفحة» و«المثال» و«التدريب»، مشتقة في الخادم من source؛ فارغة حين لا تُعرف
  source_page?: string;
  source_example?: string;
  source_exercises?: string;
  fingerprint: string;
  slot: Slot;
  spotting?: Spotting | null; // لأجزاء «اكتشف الخطأ» وحدها (أوراق العمل)
  context?: string; // اسم قالب السياق الذي لبسه الجزء (أوراق العمل بسياق)، وفارغ للمجرّد
}

export interface Question {
  number: number;
  kind: QuestionKind;
  marks: number;
  parts: Part[];
}

export type Form = "A" | "B";
export type PaperKind = "exam" | "worksheet" | "quiz";
// غرض ورقة العمل: العلاجية تحصر المسائل في السهل، والإثرائية في مهارات العليا.
export type Purpose = "" | "remedial" | "enrichment";
export const PURPOSE_NAMES: Record<Purpose, string> = { "": "عادية", remedial: "علاجية (سهل)", enrichment: "إثرائية (مهارات عليا)" };
export const PURPOSE_LEVEL: Record<Exclude<Purpose, "">, Level> = { remedial: "K", enrichment: "R" };
export const QUIZ_MAX_LESSONS = 2;

export interface Paper {
  kind: PaperKind;
  form: Form;
  generator_version: string;
  blueprint: string;
  lesson_code: string;
  title: string;
  grade?: string; // صف مقرر الورقة؛ الورقة المحفوظة قبله تأخذ صف ملف الطباعة
  seed: number;
  total_marks: number;
  is_forecast: boolean;
  level_marks: Partial<Record<Level, number>>;
  level_counts: Partial<Record<Level, number>>;
  bundle_title?: string; // لأوراق الحزمة: عنوان غلافها وتذييلها من فصل مقرر جدولها، يختمه الخادم
  questions: Question[];
  level: Level | "";
}

export interface Replacement {
  question: number;
  label: string;
  seed: number;
  fingerprint: string;
}

// كيف وُلّدت الورقة وما استُبدل فيها: تُحفظ مع اللقطة وهي هوية الورقة المحفوظة.
export interface Recipe {
  kind: PaperKind;
  form: Form;
  blueprint: string;
  lesson_code: string; // للاختبار القصير «1.1,1.2»
  count: number;
  level: Level | "";
  purpose: Purpose;
  seed: number;
  replacements: Replacement[];
  course?: string; // فارغ أو غائب في الأوراق المحفوظة قبل المقررات = المقرر الحالي في الخادم
  spotting?: boolean; // أُضيفت مسألة «اكتشف الخطأ»
  contexts?: boolean; // مسائل بسياق من قوالبها المعتمدة
}

export interface BundleEntry {
  lesson: string;
  title: string;
  count: number;
  levels: Partial<Record<Level, number>>;
}

export function query(params: Record<string, string | number | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== "") search.set(key, String(value));
  }
  return search.toString();
}

// انتهاء الجلسة يُسقط المستخدم؛ التنقل إلى الدخول يقرره الحارس في App.vue، لا المخزن.
export function accessMessage(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null;
  if (error.status === 401) {
    useAuthStore().expire();
    return "انتهت الجلسة. سجّل الدخول من جديد.";
  }
  if (error.status === 403) return error.detail || NO_PERMISSION_MESSAGE;
  if (error.status === 409 || error.status === 429) return error.detail;
  return null;
}

// رقم آخر طلب لخيارات المقرر: تبديل المقرر سريعًا لا يترك دروس مقرر سابق وصل ردّه متأخرًا.
let optionsTicket = 0;

export const usePapersStore = defineStore("papers", {
  state: () => ({
    course: "", // المقرر الذي حُمّلت دروسه وجداوله، ويُرسل مع كل توليد
    lessons: [] as Lesson[],
    blueprints: [] as Blueprint[],
    paper: null as Paper | null,
    twin: null as Paper | null, // النموذج ب، يُعاد حتميًا من رقم النموذج
    recipe: null as Recipe | null,
    savedId: null as number | null,
    savedTitle: "",
    replacing: "", // بصمة الجزء الذي يُستبدل الآن
    bundle: null as Paper[] | null,
    bundlePlan: [] as BundleEntry[],
    bundleSeed: 0,
    bundleDone: 0,
    loading: false,
    optionsLoading: false,
    error: "",
  }),
  getters: {
    worksheetLessons: (state) => state.lessons.filter((lesson) => lesson.has_generator),
    // بعد استبدال، رقم النموذج وحده لا يعيد الورقة؛ اللقطة المحفوظة هي المرجع.
    modified: (state) => (state.recipe?.replacements.length ?? 0) > 0,
  },
  actions: {
    // دروس المقرر المختار وجداوله وحدها؛ رمز الدرس «2.6» درس مختلف في كل كتاب.
    async loadOptions(course = "") {
      const ticket = ++optionsTicket;
      this.optionsLoading = true;
      this.error = "";
      try {
        const [lessons, blueprints] = await Promise.all([
          api.get<Lesson[]>(course ? `/lessons?${query({ course })}` : "/lessons"),
          api.get<Blueprint[]>("/blueprints"),
        ]);
        if (ticket !== optionsTicket) return; // ردّ مقرر سابق وصل بعد تبديل أحدث: لا يكتب فوقه
        this.course = course;
        this.lessons = lessons;
        this.blueprints = course ? blueprints.filter((row) => row.course === course) : blueprints;
      } catch (error) {
        this.error = accessMessage(error) ?? "تعذر تحميل الدروس. أعد تحميل الصفحة.";
      } finally {
        if (ticket === optionsTicket) this.optionsLoading = false;
      }
    },
    async fetchPaper(path: string, base: Omit<Recipe, "seed" | "replacements" | "form" | "course">, twin = false) {
      this.loading = true;
      this.error = "";
      try {
        // النموذج ب بالتوازي؛ بلا بذرة يُطلب بعد أ ليأخذ بذرته.
        const first = await api.get<Paper>(path);
        this.paper = first;
        this.twin = twin ? await api.get<Paper>(`${path}&${query({ seed: first.seed, form: "B" })}`) : null;
        this.recipe = { ...base, form: "A", seed: first.seed, replacements: [], ...(this.course ? { course: this.course } : {}) };
        this.savedId = null;
        this.savedTitle = "";
      } catch (error) {
        this.error = accessMessage(error) ?? "تعذر توليد الورقة. تحقق من رقم النموذج وحاول مرة أخرى.";
      } finally {
        this.loading = false;
      }
    },
    generateExam(blueprint: string, seed: number | null, twin = false) {
      return this.fetchPaper(
        `/papers/exam?${query({ blueprint, seed })}`,
        { kind: "exam", blueprint, lesson_code: "", count: 0, level: "", purpose: "" },
        twin,
      );
    },
    generateWorksheet(
      lesson: string,
      count: number,
      seed: number | null,
      level: Level | "" = "",
      twin = false,
      purpose: Purpose = "",
      spotting = false,
      contexts = false,
    ) {
      // الغرض يحدد المستوى في الخادم؛ لا يُرسل مستوى معه حتى لا يتعارضا.
      const effectiveLevel = purpose ? "" : level;
      const flags = { spotting: spotting ? "true" : "", contexts: contexts ? "true" : "" };
      return this.fetchPaper(
        `/papers/worksheet?${query({ lesson, count, seed, level: effectiveLevel, purpose, course: this.course, ...flags })}`,
        {
          kind: "worksheet",
          blueprint: "",
          lesson_code: lesson,
          count,
          level: effectiveLevel,
          purpose,
          ...(spotting ? { spotting } : {}),
          ...(contexts ? { contexts } : {}),
        },
        twin,
      );
    },
    // اختبار قصير من 10 لدرس أو درسين؛ البنية ثابتة والخانات تتناوب على الدروس.
    generateQuiz(lessons: string[], seed: number | null, twin = false) {
      const codes = [...new Set(lessons.filter(Boolean))].slice(0, QUIZ_MAX_LESSONS);
      const lesson_code = codes.join(",");
      return this.fetchPaper(
        `/papers/quiz?${query({ lessons: lesson_code, seed, course: this.course })}`,
        { kind: "quiz", blueprint: "", lesson_code, count: 0, level: "", purpose: "" },
        twin,
      );
    },
    // استبدال جزء واحد بآخر من الخانة نفسها، مع تفادي كل بصمات الورقة وأفكار أجزاء الاختبار الباقية. يُدوَّن في الوصفة.
    async replacePart(questionNumber: number, label: string) {
      const question = this.paper?.questions.find((q) => q.number === questionNumber);
      const index = question?.parts.findIndex((p) => p.label === label) ?? -1;
      if (!this.paper || !question || !this.recipe || index < 0 || this.replacing) return;
      const old = question.parts[index];
      this.replacing = old.fingerprint;
      this.error = "";
      try {
        const parts = this.paper.questions.flatMap((q) => q.parts);
        const exclude = parts.map((p) => p.fingerprint);
        // الاختبار لا يكرر فكرة: صيغ الأجزاء الباقية تُرسل فيتفاداها البديل. ورقة العمل تكرر الصيغة عمدًا فلا ترسلها.
        const present = parts.filter((p) => p !== old).map((p) => ({ lesson: p.lesson, variant: p.variant }));
        const { seed, ...part } = await api.post<Part & { seed: number }>("/papers/replace-part", {
          lesson: old.lesson,
          label: old.label,
          marks: old.marks,
          slot: old.slot,
          exclude,
          ...(this.paper.kind !== "worksheet" ? { present } : {}),
          ...(old.spotting ? { spotting: true } : {}),
          // ورقة العمل بسياق: البديل يلبس سياق قالبه المعتمد كأجزائها
          ...(this.recipe.contexts && !old.spotting ? { contexts: true } : {}),
          // مقرر الورقة نفسها لا المختار الآن: ورقة محفوظة من كتاب آخر تُستبدل من كتابها
          ...(this.recipe.course ? { course: this.recipe.course } : {}),
        });
        question.parts.splice(index, 1, part);
        this.recipe.replacements.push({ question: questionNumber, label, seed, fingerprint: part.fingerprint });
      } catch (error) {
        this.error = accessMessage(error) ?? "تعذر استبدال المسألة. حاول مرة أخرى.";
      } finally {
        this.replacing = "";
      }
    },
    // فتح ورقة محفوظة: اللقطة كما حُفظت، ووصفتها، ورقمها ليُحدَّث الحفظ لا يُكرَّر.
    openSaved(saved: { id: number; title: string; paper: Paper; recipe: Recipe }) {
      this.bundle = null;
      this.twin = null;
      this.paper = saved.paper;
      this.recipe = saved.recipe;
      this.savedId = saved.id;
      this.savedTitle = saved.title;
      this.error = "";
    },
    // الحزمة: خطة من الخادم ثم ورقة لكل درس بالتوازي (كل واحدة بضع عشرات المللي ثانية ومخزنة في الكاش).
    async generateBundle(blueprint: string, seed: number | null) {
      this.loading = true;
      this.error = "";
      this.bundle = null;
      this.bundleDone = 0;
      try {
        this.bundlePlan = await api.get<BundleEntry[]>(`/papers/bundle-plan?${query({ blueprint })}`);
        this.bundleSeed = seed ?? Math.floor(Math.random() * 2_000_000_000);
        const papers = await Promise.all(
          this.bundlePlan.map(async (entry) => {
            const paper = await api.get<Paper>(
              `/papers/bundle-item?${query({ blueprint, lesson: entry.lesson, seed: this.bundleSeed })}`,
            );
            this.bundleDone += 1;
            return paper;
          }),
        );
        this.bundle = papers;
      } catch (error) {
        this.error = accessMessage(error) ?? "تعذر توليد الحزمة. حاول مرة أخرى.";
      } finally {
        this.loading = false;
      }
    },
  },
});
