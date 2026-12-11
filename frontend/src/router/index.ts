import { createRouter, createWebHistory } from "vue-router";
import { useAuthStore } from "@/stores/auth";

// Lazy loading لكل صفحة (قاعدة الواجهة). الصفحات غير العامة تحتاج جلسة.
export const router = createRouter({
  history: createWebHistory("/"),
  routes: [
    { path: "/", name: "home", component: () => import("@/pages/HomePage.vue"), meta: { title: "توليد الأوراق" } },
    { path: "/saved", name: "saved", component: () => import("@/pages/SavedPage.vue"), meta: { title: "أوراقي" } },
    { path: "/decks", name: "decks", component: () => import("@/pages/DecksPage.vue"), meta: { title: "عروض الحصص" } },
    { path: "/preps", name: "preps", component: () => import("@/pages/PrepPage.vue"), meta: { title: "تحضير الحصص" } },
    {
      // وضع الحصة: بملء النافذة بلا هيكل التطبيق (bare)، والحصة والشعبة في الاستعلام (الشعبة فيها شرطة مائلة)
      path: "/run",
      name: "lesson-run",
      component: () => import("@/pages/LessonRunPage.vue"),
      meta: { title: "وضع الحصة", bare: true },
    },
    {
      path: "/misconceptions",
      name: "misconceptions",
      component: () => import("@/pages/MisconceptionsPage.vue"),
      meta: { title: "لوحة سوء الفهم" },
    },
    {
      path: "/readiness",
      name: "readiness",
      component: () => import("@/pages/ReadinessPage.vue"),
      meta: { title: "صفحة الجاهزية" },
    },
    {
      path: "/coordinator",
      name: "coordinator",
      component: () => import("@/pages/CoordinatorPage.vue"),
      meta: { title: "مقارنة شعب المدرسة", coordinator: true },
    },
    {
      path: "/results/entry",
      name: "results-entry",
      component: () => import("@/pages/ResultsEntryPage.vue"),
      meta: { title: "إدخال نتائج الطلاب" },
    },
    {
      path: "/students",
      name: "section-students",
      component: () => import("@/pages/SectionStudentsPage.vue"),
      meta: { title: "طلاب الشعبة" },
    },
    {
      path: "/exercise-links",
      name: "exercise-links",
      component: () => import("@/pages/ExerciseLinksPage.vue"),
      meta: { title: "تمارين الكتاب وأمثلتها" },
    },
    {
      path: "/automation",
      name: "automation",
      component: () => import("@/pages/AutomationPage.vue"),
      meta: { title: "البث الحي للأتمتة" },
    },
    {
      path: "/plan",
      name: "plan",
      component: () => import("@/pages/PlanPage.vue"),
      meta: { title: "خطة المبادرات" },
    },
    {
      path: "/copilot",
      name: "copilot-automation",
      component: () => import("@/pages/CopilotAutomationPage.vue"),
      meta: { title: "أتمتة المعاون" },
    },
    {
      path: "/copilot/flow",
      name: "copilot-flow",
      component: () => import("@/pages/CopilotFlowPage.vue"),
      meta: { title: "مخطط التدفق الحي" },
    },
    {
      path: "/welcome",
      name: "landing",
      component: () => import("@/pages/LandingPage.vue"),
      meta: { public: true, bleed: true, title: "مولّد أوراق الرياضيات" },
    },
    {
      path: "/about",
      name: "about",
      component: () => import("@/pages/AboutPage.vue"),
      meta: { public: true, title: "عن المنصة" },
    },
    {
      // للمتصفح الخادمي فقط: الرمز الموقّع في المسار هو الإذن، فلا جلسة ولا تنقل.
      path: "/print/:token",
      name: "print",
      component: () => import("@/pages/PrintPage.vue"),
      meta: { public: true, title: "طباعة" },
    },
    {
      path: "/login",
      name: "login",
      component: () => import("@/pages/LoginPage.vue"),
      meta: { public: true, title: "تسجيل الدخول" },
    },
    {
      path: "/:pathMatch(.*)*",
      name: "not-found",
      component: () => import("@/pages/NotFoundPage.vue"),
      meta: { public: true, title: "الصفحة غير موجودة" },
    },
  ],
});

// يقبل مسارًا داخليًا فقط، فلا يصبح next وسيلة لإعادة توجيه مفتوحة.
export function safeNext(value: unknown): string {
  return typeof value === "string" && /^\/(?![/\\])/.test(value) ? value : "/";
}

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  if (!auth.checked) await auth.loadMe().catch(() => undefined);
  // من له جلسة لا يرى بطاقة الدخول: يعود إلى وجهته أو الرئيسية.
  if (to.name === "login" && auth.user) return safeNext(to.query.next);
  if (to.meta.public) return true;
  // الزائر الذي يفتح الجذر يرى الصفحة الافتتاحية لا بطاقة الدخول؛ باقي الصفحات المحمية تحوّله إلى الدخول.
  if (!auth.user && to.name === "home") return { name: "landing" };
  if (!auth.user) return { name: "login", query: { next: to.fullPath } };
  // بعد فحص الجلسة لا قبله، فالزائر بلا جلسة يعود إلى الصفحة نفسها بعد الدخول.
  if (to.meta.coordinator && !auth.isCoordinator) return { name: "home" };
  return true;
});

router.afterEach((to) => {
  const site = document.getElementById("app")?.dataset.siteTitle ?? "";
  const title = typeof to.meta.title === "string" ? to.meta.title : "";
  document.title = title && site ? `${title} | ${site}` : title || site;
});
