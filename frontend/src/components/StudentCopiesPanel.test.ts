import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
const post = vi.fn();
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: (...a: unknown[]) => get(...a), post: (...a: unknown[]) => post(...a) } };
});

const { default: StudentCopiesPanel } = await import("./StudentCopiesPanel.vue");

describe("StudentCopiesPanel: نسخ الطلاب في «أوراقي» (M7.1 ب2)", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    get.mockReset();
    post.mockReset();
  });

  it("الأزرار معطّلة حتى تُختار الشعبة، والطلب بالنموذج المختار", async () => {
    get.mockResolvedValue(["12/2", "12/4"]);
    post.mockResolvedValue({ id: "c1", status: "error", error: "تعذّر", filename: "" });
    const wrapper = mount(StudentCopiesPanel, { props: { pk: 17 } });
    await flushPromises();
    const pdfButton = wrapper.get("[data-test='copies-pdf']");
    expect(pdfButton.attributes("disabled")).toBeDefined();
    await wrapper.get("select[name='section']").setValue("12/4");
    await wrapper.get("input[value='alternate']").setValue(true);
    expect(pdfButton.attributes("disabled")).toBeUndefined();
    await wrapper.get("[data-test='copies-docx']").trigger("click");
    await flushPromises();
    expect(post).toHaveBeenCalledWith("/saved/17/copies", { section: "12/4", form: "alternate", format: "docx" });
    expect(wrapper.get("[role='alert']").text()).toBe("تعذّر");
  });

  it("بلا شعب للمعلم: سطر يشرح متى تظهر الشعبة، ولا أزرار", async () => {
    get.mockResolvedValue([]);
    const wrapper = mount(StudentCopiesPanel, { props: { pk: 17 } });
    await flushPromises();
    expect(wrapper.text()).toContain("لا شعب لك بعد");
    expect(wrapper.find("[data-test='copies-pdf']").exists()).toBe(false);
  });

  it("التجريبي: سطر يذكر ورقة التظليل باسم الطالب ورمزه، والقصير بلا هذا السطر (M7.1 ب3)", async () => {
    get.mockResolvedValue(["12/2"]);
    const exam = mount(StudentCopiesPanel, { props: { pk: 21, exam: true } });
    const quiz = mount(StudentCopiesPanel, { props: { pk: 17 } });
    await flushPromises();
    expect(exam.get("[data-test='copies-bubble']").text()).toContain("ورقة تظليل");
    expect(quiz.find("[data-test='copies-bubble']").exists()).toBe(false);
  });
});
