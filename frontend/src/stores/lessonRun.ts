import { defineStore } from "pinia";
import { api, ApiError } from "@/api/client";
import { accessMessage, type Graph } from "@/stores/papers";
import { prepPath } from "@/stores/preps";
import { sectionQuery } from "@/stores/sections";

// وضع الحصة (قرار المالك 2026-12-11): المعلم يشغّل حصة الدرس لشعبته بمراحل تحضيره. لا حالة على الخادم: المؤقت هنا،
// وكل اقتراح يرسل سجل الحصة كما هو (المغلقة بثوانيها، وثواني الجارية، والدقائق المعتمدة) فيعيد الخادم بناءها بـ
// `lesson_run.replay`. الأزمنة كلها فروق طوابع ساعة الجهاز (`now` يمرّره المستدعي فتُختبر بمحاكاة)، لا عدّ نبضات.
// الانتقال والتخطي لا ينتظران الشبكة، والتقرير يُرسل مرة عند إغلاق آخر مرحلة ببداية الحصة نفسها (idempotent).
// الخطة فيها الإجابات فلا تُحفظ في المتصفح: ما يبقى بعد إعادة التحميل سجل الحصة وحده في sessionStorage.

export type QuestionKind = "recall" | "check" | "exit";

export interface RunQuestion {
  kind: QuestionKind;
  example: number | null;
  stem: string; // بصيغته $...$ تُرسم بـ MathText، وكذلك الخيارات والإجابة
  options: string[];
  answer: string;
  answer_index: number | null;
  graph?: Graph | null;
  option_graphs?: Graph[];
  answer_graph?: Graph | null;
}

export interface RunStage {
  name: string;
  label: string;
  minutes: number;
  bounds: [number, number];
  tasks: string[];
  hand_outs: string[];
  graphs: Graph[];
  questions: RunQuestion[];
  objectives?: string[]; // نص الهدفين في مرحلة الأهداف وحدها
}

export interface RunPlan {
  course: string;
  lesson: string;
  title: string;
  kind: string; // lesson أو نوع حصة غير الدرس
  k: number;
  section: string;
  period_minutes: number;
  stages: RunStage[];
  notes: string[];
  server_time?: string; // ساعة الخادم عند بناء الخطة (ISO): منها فرق ساعة الجهاز
}

export interface ClosedStage {
  phase: string;
  seconds: number;
  skipped: boolean;
}

export interface Replan {
  stage: string | null;
  overrun: boolean;
  minutes: Record<string, number> | null;
  left: number;
  shortfall: number;
  surplus: number;
}

export interface RunReport {
  saved: boolean; // بلا شعبة لا يُحفظ تقرير
  created: boolean;
  finished: boolean;
  planned_minutes: number;
  actual_minutes: number;
  phases: { phase: string; label: string; planned: number; actual: number; skipped: boolean }[];
}

// اقتراح مع ثواني المرحلة الجارية التي طُلب بها: الاعتماد يحسب منها لا من لحظة الضغط (كما يفعل `lesson_run.adopt`).
interface Suggestion extends Replan {
  elapsed: number;
  phase: string;
}

interface Saved {
  startedAt: number;
  phaseStartedAt: number;
  closed: ClosedStage[];
  targets: Record<string, number>;
  offset?: number; // فرق ساعة الخادم عن الجهاز عند البداية: مفتاح التقرير ثابت بعد إعادة التحميل
}

export const QUESTION_KIND_LABELS: Record<QuestionKind, string> = {
  recall: "سؤال التهيئة",
  check: "سؤال التحقّق",
  exit: "بطاقة الخروج",
};

const STORAGE_PREFIX = "lesson-run:";
// حصة محفوظة بدأت قبل هذا لا تُستأنف: الخادم يرفض أي زمن فوق أربع ساعات (`MAX_RUN_SECONDS`).
export const MAX_RUN_MS = 4 * 3600 * 1000;
const EPS = 1e-9;
export const TOO_LONG = "تُركت الحصة مفتوحة أكثر من أربع ساعات فلا يقبلها الخادم: ابدأها من جديد.";

// فرق ساعة الخادم عن ساعة الجهاز (ms) من `server_time` لحظة وصول الخطة؛ صفر بلا ساعة خادم صالحة. الأزمنة فروق طوابع
// الجهاز، وبداية الحصة في التقرير وحدها بزمن الخادم، فلا يرفضها جهاز ساعته متقدمة (منطقة زمنية خاطئة).
export function clockOffset(serverTime: string | undefined, received: number): number {
  const server = serverTime ? Date.parse(serverTime) : NaN;
  return Number.isFinite(server) ? server - received : 0;
}

export function runPath(course: string, lesson: string, k: number): string {
  return `${prepPath(course, lesson, k)}/run`;
}

// خطأ الخادم كما هو (403 و404 و422 برسائلها)، وتحقّق المخطط في Ninja تفصيله قائمة لا نص فله رسالة عامة.
function failure(error: unknown, fallback: string): string {
  const access = accessMessage(error);
  if (access) return access;
  if (error instanceof ApiError && error.detail) return error.detail;
  return fallback;
}

function storage(): Storage | null {
  try {
    return typeof sessionStorage === "undefined" ? null : sessionStorage;
  } catch {
    return null;
  }
}

// رقم آخر فتح: ردّ متأخر لحصة أو شعبة سابقة يُهمل.
let ticket = 0;

export const useLessonRunStore = defineStore("lessonRun", {
  state: () => ({
    course: "",
    lesson: "",
    k: 0,
    section: "",
    plan: null as RunPlan | null,
    startedAt: null as number | null, // طابع بداية الحصة (ms)؛ مفتاح التقرير فلا يُعاد حسابه
    offset: 0, // فرق ساعة الخادم عن الجهاز (ms)، `clockOffset`
    phaseStartedAt: 0,
    closed: [] as ClosedStage[],
    targets: {} as Record<string, number>, // دقائق معتمدة لمراحل باقية (المجموع الكلي للجارية كما يقرؤه `replay`)
    suggestion: null as Suggestion | null,
    suggesting: false,
    suggestError: "",
    report: null as RunReport | null,
    reporting: false,
    reportError: "",
    loading: false,
    error: "",
  }),
  getters: {
    stages: (state): RunStage[] => state.plan?.stages ?? [],
    started: (state) => state.startedAt !== null,
    finished(): boolean {
      return this.plan !== null && this.closed.length >= this.stages.length;
    },
    current(): RunStage | null {
      return this.finished || !this.plan ? null : (this.stages[this.closed.length] ?? null);
    },
    storageKey: (state) =>
      `${STORAGE_PREFIX}${runPath(state.course, state.lesson, state.k)}${sectionQuery(state.section)}`,
  },
  actions: {
    reset() {
      ticket += 1;
      this.$reset();
    },
    async open(course: string, lesson: string, k: number, section: string) {
      this.reset();
      Object.assign(this, { course, lesson, k, section });
      // الشعبة اختيارية (قرار المالك 2026-12-13): بلا شعبة تعمل الحصة بتحضير المعلم ولا يُحفظ تقريرها
      if (!course || !lesson || !k) {
        this.error = "اختر الحصة من صفحة التحضير ثم ابدأ الحصة.";
        return;
      }
      const mine = ticket;
      this.loading = true;
      try {
        const plan = await api.get<RunPlan>(`${runPath(course, lesson, k)}${sectionQuery(section)}`);
        if (mine !== ticket) return;
        this.plan = plan;
        this.offset = clockOffset(plan.server_time, Date.now());
        this.restore();
      } catch (error) {
        if (mine === ticket) this.error = failure(error, "تعذّرت قراءة خطة الحصة.");
      } finally {
        if (mine === ticket) this.loading = false;
      }
    },
    // سجل الحصة المحفوظ يُستأنف إن طابقت مراحله المغلقة ودقائقه المعتمدة خطة الحصة الحالية، وإلا يُهمل.
    restore(now: number = Date.now()) {
      const raw = storage()?.getItem(this.storageKey);
      if (!raw || !this.plan) return;
      try {
        const saved = JSON.parse(raw) as Saved;
        const names = this.stages.map((s) => s.name);
        const ordered = saved.closed.every((c, i) => c.phase === names[i]);
        const remaining = new Set(names.slice(saved.closed.length));
        const targets = Object.keys(saved.targets ?? {}).every((name) => remaining.has(name));
        if (
          typeof saved.startedAt === "number" &&
          typeof saved.phaseStartedAt === "number" &&
          now - saved.startedAt < MAX_RUN_MS &&
          saved.closed.length <= names.length &&
          ordered &&
          targets
        ) {
          this.startedAt = saved.startedAt;
          this.phaseStartedAt = saved.phaseStartedAt;
          this.closed = saved.closed;
          this.targets = saved.targets ?? {};
          if (typeof saved.offset === "number" && Number.isFinite(saved.offset)) this.offset = saved.offset;
          if (this.finished) void this.sendReport();
          return;
        }
      } catch {
        // سجل تالف: يُهمل
      }
      this.forget();
    },
    persist() {
      if (this.startedAt === null) return;
      const saved: Saved = {
        startedAt: this.startedAt,
        phaseStartedAt: this.phaseStartedAt,
        closed: this.closed,
        targets: this.targets,
        offset: this.offset,
      };
      try {
        storage()?.setItem(this.storageKey, JSON.stringify(saved));
      } catch {
        // التخزين ممتلئ أو ممنوع: الحصة تستمر بلا استئناف بعد إعادة التحميل
      }
    },
    forget() {
      try {
        storage()?.removeItem(this.storageKey);
      } catch {
        // لا شيء
      }
    },
    start(now: number) {
      if (!this.plan || this.startedAt !== null) return;
      this.startedAt = now;
      this.phaseStartedAt = now;
      this.persist();
    },
    // ثواني المرحلة الجارية والحصة كلها من طابعي البداية.
    phaseSeconds(now: number): number {
      return this.startedAt === null ? 0 : Math.max(now - this.phaseStartedAt, 0) / 1000;
    },
    periodSeconds(now: number): number {
      return this.startedAt === null ? 0 : Math.max(now - this.startedAt, 0) / 1000;
    },
    // زمن فوق حدّ الخادم (`MAX_RUN_SECONDS`) في مرحلة مغلقة أو في الجارية: لا يُرسل طلب يُرفض دائمًا برسالة عامة.
    tooLong(elapsed = 0): boolean {
      const limit = MAX_RUN_MS / 1000;
      return elapsed > limit || this.closed.some((c) => c.seconds > limit);
    },
    // دقائق المرحلة المعمول بها: المعتمدة بعد إعادة التوزيع، وإلا المخططة.
    target(stage: RunStage): number {
      return this.targets[stage.name] ?? stage.minutes;
    },
    // المؤقت أحمر: المرحلة الجارية تجاوزت دقائقها المعمول بها (كـ `lesson_run.overrun`).
    overrun(now: number): boolean {
      const stage = this.current;
      return !!stage && this.started && this.phaseSeconds(now) / 60 - this.target(stage) > EPS;
    },
    close(now: number, skipped: boolean) {
      const stage = this.current;
      if (!stage || this.startedAt === null) return;
      this.closed = [...this.closed, { phase: stage.name, seconds: this.phaseSeconds(now), skipped }];
      this.phaseStartedAt = now;
      const rest = { ...this.targets };
      delete rest[stage.name];
      this.targets = rest; // الخادم يرفض دقائق معتمدة لمرحلة مغلقة
      this.suggestion = null;
      this.suggestError = "";
      this.persist();
      if (this.finished) void this.sendReport();
    },
    advance(now: number) {
      this.close(now, false);
    },
    skip(now: number) {
      this.close(now, true);
    },
    // اقتراح دقائق الباقي أو العجز والفائض بقدرهما؛ لا يغيّر الحصة. فشله ملاحظة لا يوقف شيئًا.
    async suggest(now: number) {
      const stage = this.current;
      if (!stage || this.startedAt === null || this.suggesting) return;
      const mine = ticket;
      const elapsed = this.phaseSeconds(now);
      if (this.tooLong(elapsed)) {
        this.suggestError = TOO_LONG;
        return;
      }
      this.suggesting = true;
      this.suggestError = "";
      try {
        const out = await api.post<Replan>(`${runPath(this.course, this.lesson, this.k)}/replan`, {
          section: this.section,
          closed: this.closed,
          elapsed,
          targets: this.targets,
        });
        // ردّ لمرحلة أُغلقت أثناء الطلب لا يُعرض
        if (mine === ticket && this.current?.name === stage.name)
          this.suggestion = { ...out, elapsed, phase: stage.name };
      } catch (error) {
        if (mine === ticket) this.suggestError = failure(error, "تعذّر اقتراح دقائق الباقي.");
      } finally {
        if (mine === ticket) this.suggesting = false;
      }
    },
    // يعتمد الاقتراح أهدافًا للمراحل الباقية: الجارية ما مضى منها عند الطلب مع ما بقي لها مقرَّبًا إلى الأعلى (كـ
    // `lesson_run.adopt`)، فلا تعود حمراء فور الاعتماد؛ والباقيات بدقائقها.
    adopt() {
      const suggestion = this.suggestion;
      const stage = this.current;
      if (!suggestion?.minutes || !stage || suggestion.phase !== stage.name) return;
      const targets = { ...suggestion.minutes };
      targets[stage.name] = Math.ceil((suggestion.minutes[stage.name] ?? 0) + suggestion.elapsed / 60 - EPS);
      this.targets = targets;
      this.suggestion = null;
      this.persist();
    },
    dismissSuggestion() {
      this.suggestion = null;
    },
    // التقرير بعد إغلاق آخر مرحلة: يُعاد بالسجل نفسه عند فشله، والسجل يبقى حتى يُحفظ.
    async sendReport() {
      if (this.startedAt === null || !this.finished || this.reporting) return;
      if (this.tooLong()) {
        this.reportError = TOO_LONG;
        return;
      }
      const mine = ticket;
      this.reporting = true;
      this.reportError = "";
      try {
        const out = await api.post<RunReport>(`${runPath(this.course, this.lesson, this.k)}/report`, {
          section: this.section,
          started_at: new Date(this.startedAt + this.offset).toISOString(),
          closed: this.closed,
        });
        if (mine !== ticket) return;
        this.report = out;
        this.forget();
      } catch (error) {
        if (mine === ticket)
          this.reportError = failure(
            error,
            this.section ? "تعذّر حفظ تقرير الحصة: أعد المحاولة." : "تعذّر إعداد ملخص الحصة: أعد المحاولة.",
          );
      } finally {
        if (mine === ticket) this.reporting = false;
      }
    },
    // يلغي الحصة الجارية بلا تقرير (قرار المالك: التقرير عند النهاية وحدها). ردّ اقتراح أو تقرير أُرسل قبل الإلغاء
    // يُهمل (`ticket`) فلا يظهر في حصة بدأت بعده ولا يمحو سجلها.
    abandon() {
      ticket += 1;
      this.suggesting = false;
      this.reporting = false;
      this.forget();
      this.startedAt = null;
      this.phaseStartedAt = 0;
      this.closed = [];
      this.targets = {};
      this.suggestion = null;
      this.suggestError = "";
      this.report = null;
      this.reportError = "";
    },
  },
});
