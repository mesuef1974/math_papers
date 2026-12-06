import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a) } };
});

const { default: PrintSettings } = await import("./PrintSettings.vue");

const profile = {
  school: "مدرسة الوكرة الثانوية",
  teacher_name: "",
  subject: "الرياضيات",
  grade: "",
  exam_minutes: 150,
  exam_instructions: "",
  worksheet_instructions: "",
};

async function mounted(school_locked: boolean) {
  get.mockResolvedValue({ ...profile, school_locked });
  const wrapper = mount(PrintSettings);
  await flushPromises();
  return wrapper;
}

describe("حقل المدرسة في ملف الطباعة (M10)", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    get.mockReset();
  });

  it("لعضو مدرسة: الاسم من سجلها للقراءة وحدها بملاحظة «من سجل المدرسة»", async () => {
    const wrapper = await mounted(true);
    const input = wrapper.get<HTMLInputElement>('input[autocomplete="organization"]');
    expect(input.element.value).toBe(profile.school);
    expect(input.attributes("readonly")).toBeDefined();
    expect(wrapper.get("#school-locked-hint").text()).toBe("من سجل المدرسة");
    expect(input.attributes("aria-describedby")).toBe("school-locked-hint");
  });

  it("لحساب بلا مدرسة: الحقل يُكتب كما كان ولا ملاحظة", async () => {
    const wrapper = await mounted(false);
    const input = wrapper.get<HTMLInputElement>('input[autocomplete="organization"]');
    expect(input.attributes("readonly")).toBeUndefined();
    expect(wrapper.find("#school-locked-hint").exists()).toBe(false);
  });
});
