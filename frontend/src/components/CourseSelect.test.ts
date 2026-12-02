import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it } from "vitest";
import CourseSelect from "@/components/CourseSelect.vue";
import { pickReady, useCoursesStore, type Course } from "@/stores/courses";

function course(slug: string, overrides: Partial<Course> = {}): Course {
  return {
    slug,
    title: `مقرر ${slug}`,
    grade: 10,
    track: "",
    semester: 1,
    academic_year: "2026-2027",
    edition: "",
    language: "ar",
    is_current: false,
    lesson_count: 3,
    has_generators: true,
    has_term_plan: true,
    ...overrides,
  };
}

// مقرر ثالث بلا خطة فصلية ولا مولّدات، كما يرسله الخادم قبل أن تكتمل بياناته
const ROWS = [course("g10-s1"), course("g12-sci-s2", { has_generators: false, has_term_plan: false })];

describe("CourseSelect: شرط الجاهزية", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    useCoursesStore().courses = ROWS;
  });

  it("المقرر بلا خطة فصلية معطّل بنصه ولا يُختار في صفحتي النتائج وسوء الفهم", async () => {
    const wrapper = mount(CourseSelect, { props: { modelValue: "g10-s1", requires: "has_term_plan" } });
    const options = wrapper.findAll("option");
    const bare = options.find((o) => o.element.value === "g12-sci-s2")!;
    expect(bare.attributes("disabled")).toBeDefined();
    expect(bare.text()).toContain("(لا خطة فصلية بعد)");
    expect(options.find((o) => o.element.value === "g10-s1")!.attributes("disabled")).toBeUndefined();
    await wrapper.find("select").setValue("g10-s1");
    expect(wrapper.emitted("update:modelValue")).toEqual([["g10-s1"]]);
  });

  it("الشرط الافتراضي المولّدات كما كان، ولا يمسّ اختيار المتجر", () => {
    const store = useCoursesStore();
    store.courses = [course("a"), course("b", { has_generators: false })];
    const wrapper = mount(CourseSelect);
    const b = wrapper.findAll("option").find((o) => o.element.value === "b")!;
    expect(b.attributes("disabled")).toBeDefined();
    expect(b.text()).toContain("(لا مولّدات بعد)");
  });

  it("المقرر الجاهز للمولّدات وحدها يبقى معطّلًا حين يُطلب شرط الخطة", () => {
    const store = useCoursesStore();
    store.courses = [course("a", { has_term_plan: false }), course("b")];
    const wrapper = mount(CourseSelect, { props: { modelValue: "", requires: "has_term_plan" } });
    expect(wrapper.findAll("option").find((o) => o.element.value === "a")!.attributes("disabled")).toBeDefined();
  });
});

describe("pickReady", () => {
  it("يفضّل أول مفضَّل جاهز ثم أول جاهز ولا يعيد مقررًا بلا خطة", () => {
    expect(pickReady(ROWS, "has_term_plan", "g12-sci-s2", "g10-s1")).toBe("g10-s1");
    expect(pickReady(ROWS, "has_term_plan", undefined, "")).toBe("g10-s1");
    expect(pickReady([ROWS[1]], "has_term_plan", "g12-sci-s2")).toBe("");
    expect(pickReady(ROWS, "has_generators", "g12-sci-s2")).toBe("g10-s1");
  });
});
