import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GENERATE_PERMISSION, useAuthStore } from "@/stores/auth";
import { localToday } from "@/stores/consents";

const courses = [
  {
    slug: "g10-s1",
    title: "العاشر، الفصل الأول",
    grade: 10,
    track: "",
    semester: 1,
    academic_year: "2026-2027",
    edition: "",
    language: "ar",
    is_current: true,
    lesson_count: 2,
    has_generators: true,
    has_term_plan: true,
  },
];
const students = [
  {
    enrollment_no: "1001",
    first_name: "سالم",
    last_name: "المري",
    status: "active",
    received_on: "2026-12-01",
    withdrawn_on: null,
  },
  {
    enrollment_no: "1002",
    first_name: "عبد الله",
    last_name: "آل ثاني",
    status: "withdrawn",
    received_on: "2026-11-20",
    withdrawn_on: "2026-12-03",
  },
  {
    enrollment_no: "1003",
    first_name: "محمد",
    last_name: "الكواري",
    status: "none",
    received_on: null,
    withdrawn_on: null,
  },
];

let sections: string[] = [];
let rosterOut: unknown;
const guardianOut = {
  status: "idle",
  detail: "",
  week_start: "2026-11-29",
  week_end: "2026-12-03",
  consented: 1,
  reports: 1,
};
const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      get: (...a: unknown[]) => get(...a),
      post: (...a: unknown[]) => post(...a),
    },
  };
});

const SectionStudentsPage = (await import("./SectionStudentsPage.vue")).default;

async function open(section = "10/3") {
  const wrapper = mount(SectionStudentsPage);
  await flushPromises();
  if (sections.length > 1)
    await wrapper.find('select[name="section"]').setValue(section);
  await flushPromises();
  return wrapper;
}

const rows = (wrapper: Awaited<ReturnType<typeof open>>) =>
  wrapper.findAll("tbody tr");

describe("SectionStudentsPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    sections = ["10/1", "10/3"];
    rosterOut = {
      course: "g10-s1",
      academic_year: "2026-2027",
      section: "10/3",
      consented: 1,
      students,
    };
    post.mockReset();
    get.mockReset().mockImplementation((path: string) => {
      if (path === "/courses") return Promise.resolve(courses);
      if (path === "/results/sections") return Promise.resolve(sections);
      if (path.startsWith("/guardian-reports/")) return Promise.resolve(guardianOut);
      return Promise.resolve(rosterOut);
    });
    useAuthStore().user = {
      id: 1,
      username: "t",
      is_staff: false,
      admin_url: "",
      permissions: [GENERATE_PERMISSION],
    };
  });
  afterEach(() => vi.restoreAllMocks());

  it("يعرض عمود «موافقة ولي الأمر» بحالاته الثلاث وتواريخها", async () => {
    const wrapper = await open();
    expect(get).toHaveBeenCalledWith("/consents/g10-s1?section=10%2F3");
    expect(wrapper.findAll("thead th").map((th) => th.text())).toContain(
      "موافقة ولي الأمر",
    );
    const status = rows(wrapper).map((r) => r.find(".status"));
    expect(status.map((s) => s.attributes("data-status"))).toEqual([
      "active",
      "withdrawn",
      "none",
    ]);
    expect(status[0].text()).toContain("سارية");
    expect(status[0].text()).toContain("2026-12-01");
    expect(status[1].text()).toContain("مسحوبة");
    expect(status[1].text()).toContain("2026-12-03");
    expect(status[2].text()).toBe("لا موافقة");
    expect(wrapper.find('[data-test="summary"]').text()).toContain("1 من 3");
    // زر السحب للسارية وحدها، وخانة اختيارها معطّلة
    expect(rows(wrapper).map((r) => r.find('[data-test="withdraw"]').exists())).toEqual([
      true,
      false,
      false,
    ]);
    expect(
      rows(wrapper)[0].find('input[name="pick"]').attributes("disabled"),
    ).toBeDefined();
    // لا حقل لولي الأمر
    expect(wrapper.text()).not.toMatch(/هاتف|بريد|اسم ولي الأمر/);
  });

  it("التسجيل معطّل بلا اختيار، ويرسل المختارين بتاريخ اليوم ثم يعيد القراءة ويفرغ الاختيار", async () => {
    const wrapper = await open();
    const button = wrapper.find('[data-test="record"]');
    expect(button.attributes("disabled")).toBeDefined();
    const date = wrapper.find('input[name="received_on"]');
    expect((date.element as HTMLInputElement).value).toBe(localToday());
    expect(date.attributes("max")).toBe(localToday());

    await rows(wrapper)[1].find('input[name="pick"]').setValue(true);
    await rows(wrapper)[2].find('input[name="pick"]').setValue(true);
    expect(button.attributes("disabled")).toBeUndefined();
    post.mockResolvedValue({ students: 2 });
    await button.trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith("/consents/g10-s1", {
      section: "10/3",
      received_on: localToday(),
      enrollment_nos: ["1002", "1003"],
    });
    expect(get.mock.calls.filter(([p]) => p.startsWith("/consents/"))).toHaveLength(2);
    expect(wrapper.find('[data-test="record"]').attributes("disabled")).toBeDefined();
    expect(wrapper.text()).toContain("سُجِّلت موافقة 2 من الطلاب.");
  });

  it("اختيار الكل يختار من لا موافقة سارية له وحده", async () => {
    const wrapper = await open();
    await wrapper.find('thead input[type="checkbox"]').setValue(true);
    const checked = rows(wrapper).map(
      (r) => (r.find('input[name="pick"]').element as HTMLInputElement).checked,
    );
    expect(checked).toEqual([false, true, true]);
  });

  it("رسالة الخادم (422) تظهر كما هي بعد إعادة القراءة", async () => {
    const { ApiError } = await import("@/api/client");
    const wrapper = await open();
    await rows(wrapper)[2].find('input[name="pick"]').setValue(true);
    post.mockRejectedValue(new ApiError(422, "تاريخ وصول الموافقة لا يكون بعد اليوم"));
    await wrapper.find('[data-test="record"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[role="alert"]').text()).toBe(
      "تاريخ وصول الموافقة لا يكون بعد اليوم",
    );
    expect(get.mock.calls.filter(([p]) => p.startsWith("/consents/"))).toHaveLength(2);
  });

  it("السحب يطلب تأكيدًا صريحًا: بالموافقة يُرسل، وبالرفض لا", async () => {
    const wrapper = await open();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await rows(wrapper)[0].find('[data-test="withdraw"]').trigger("click");
    await flushPromises();
    expect(confirm).toHaveBeenCalledOnce();
    expect(confirm.mock.calls[0][0]).toContain("سالم المري");
    expect(post).not.toHaveBeenCalled();

    confirm.mockReturnValue(true);
    post.mockResolvedValue({ students: 1 });
    await rows(wrapper)[0].find('[data-test="withdraw"]').trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith("/consents/g10-s1/withdraw", {
      section: "10/3",
      enrollment_no: "1001",
    });
  });

  it("شعبة بلا طلاب تشرح أن الطالب يظهر بعد أول إدخال لنتائجه", async () => {
    rosterOut = { course: "g10-s1", academic_year: "2026-2027", section: "10/3", consented: 0, students: [] };
    const wrapper = await open();
    expect(wrapper.text()).toContain("يظهر الطالب هنا بعد أول إدخال لنتائجه");
    expect(wrapper.find("table").exists()).toBe(false);
  });

  it("معلم بلا شعب يرى الحالة الفارغة لا نموذج الاختيار", async () => {
    sections = [];
    const wrapper = await open();
    expect(wrapper.text()).toContain("لا شعب لك بعد");
    expect(wrapper.find('select[name="course"]').exists()).toBe(false);
  });

  it("مقرر بلا خطة فصلية يبقى قابلًا للاختيار: الموافقة للعام لا للمقرر", async () => {
    const unplanned = { ...courses[0], slug: "g12-sci-s2", title: "الثاني عشر، الفصل الثاني", has_term_plan: false };
    get.mockImplementation((path: string) => {
      if (path === "/courses") return Promise.resolve([unplanned]);
      if (path === "/results/sections") return Promise.resolve(sections);
      if (path.startsWith("/guardian-reports/")) return Promise.resolve(guardianOut);
      return Promise.resolve(rosterOut);
    });
    const wrapper = await open();
    const option = wrapper.find('select[name="course"] option[value="g12-sci-s2"]');
    expect(option.attributes("disabled")).toBeUndefined();
    expect(option.text()).toBe("الثاني عشر، الفصل الثاني");
    expect(get).toHaveBeenCalledWith("/consents/g12-sci-s2?section=10%2F3");
  });

  it("شعبة واحدة تُختار تلقائيًا", async () => {
    sections = ["10/3"];
    await open();
    expect(get).toHaveBeenCalledWith("/consents/g10-s1?section=10%2F3");
  });

  it("لوحة تقرير الأسبوع تحت الجدول للمقرر والشعبة، وتعيد قراءة حالتها بعد تسجيل موافقة", async () => {
    const wrapper = await open();
    const guardian = () => get.mock.calls.filter(([p]) => p.startsWith("/guardian-reports/"));
    expect(wrapper.find("#guardian-title").text()).toBe("تقرير الأسبوع لأولياء الأمور");
    expect(guardian()).toHaveLength(1);
    expect(guardian()[0][0]).toMatch(/^\/guardian-reports\/g10-s1\?section=10%2F3&week=\d{4}-\d{2}-\d{2}$/);
    expect(wrapper.find('[data-test="guardian-without"]').text()).toBe("لا تقرير لـ 2 لغياب الموافقة.");

    await rows(wrapper)[2].find('input[name="pick"]').setValue(true);
    post.mockResolvedValue({ students: 1 });
    await wrapper.find('[data-test="record"]').trigger("click");
    await flushPromises();
    expect(guardian()).toHaveLength(2);
  });

  it("الأسماء لا تدخل تخزين المتصفح وتُفرغ عند مغادرة الصفحة", async () => {
    const wrapper = await open();
    for (const storage of [localStorage, sessionStorage])
      expect(JSON.stringify({ ...storage })).not.toContain("سالم");
    const { useConsentsStore } = await import("@/stores/consents");
    wrapper.unmount();
    expect(useConsentsStore().data).toBeNull();
  });
});
