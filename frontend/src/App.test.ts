import { readFileSync } from "node:fs";
import { join } from "node:path";
import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { GENERATE_PERMISSION, useAuthStore } from "@/stores/auth";

const route = vi.hoisted(() => ({ meta: {} as Record<string, unknown> }));
vi.mock("vue-router", () => ({
  useRoute: () => route,
  useRouter: () => ({ replace: vi.fn() }),
}));
vi.mock("@/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/client")>();
  return { ...actual, api: { ...actual.api, get: vi.fn().mockResolvedValue({}) } };
});

const App = (await import("./App.vue")).default;
const css = readFileSync(join(process.cwd(), "src", "styles", "layout.css"), "utf-8");

function tabs(user: Record<string, unknown>) {
  setActivePinia(createPinia());
  const auth = useAuthStore();
  auth.checked = true;
  auth.user = { id: 1, username: "t", permissions: [GENERATE_PERMISSION], ...user } as unknown as typeof auth.user;
  const wrapper = mount(App, {
    global: {
      stubs: {
        RouterLink: { props: ["to"], template: '<a :href="to"><slot /></a>' },
        RouterView: true,
        ThemeToggle: true,
      },
    },
  });
  return wrapper.findAll(".tabbar a").map((a) => a.attributes("href"));
}

describe("وضع الحصة بلا هيكل", () => {
  it("meta.bare يعرض الصفحة وحدها بلا شريط ولا تبويب ولا تذييل", () => {
    route.meta = { bare: true };
    try {
      expect(tabs({})).toEqual([]);
      setActivePinia(createPinia());
      const auth = useAuthStore();
      auth.checked = true;
      auth.user = { id: 1, username: "t", permissions: [GENERATE_PERMISSION] } as unknown as typeof auth.user;
      const wrapper = mount(App, { global: { stubs: { RouterLink: true, RouterView: true, ThemeToggle: true } } });
      expect(wrapper.find("main.page-bare").exists()).toBe(true);
      expect(wrapper.find(".sidebar").exists()).toBe(false);
      expect(wrapper.find(".site-footer").exists()).toBe(false);
    } finally {
      route.meta = {};
    }
  });
});

describe("الشريط السفلي", () => {
  it("يعرض كل روابط المعلم", () => {
    expect(tabs({})).toEqual([
      "/",
      "/saved",
      "/preps",
      "/decks",
      "/misconceptions",
      "/readiness",
      "/copilot",
      "/about",
    ]);
  });

  it("لوحة شعب المدرسة لمنسّق المادة وحده، ولا يملكها المشرف العام ضمنًا", () => {
    expect(tabs({ is_coordinator: true })).toContain("/coordinator");
    expect(tabs({ is_coordinator: true }).indexOf("/coordinator")).toBe(tabs({}).indexOf("/readiness") + 1);
    expect(tabs({ is_coordinator: false })).not.toContain("/coordinator");
    expect(tabs({ is_superuser: true, is_staff: true })).not.toContain("/coordinator");
  });

  // jsdom لا يحسب التخطيط: نحرس قواعد النمط التي تمنع القصّ على 375
  it("لا يقصّ تبويبًا: يلتفّ ويتقاسم العرض", () => {
    const rule = (selector: string) => css.match(new RegExp(`\\n  \\${selector} \\{([^}]*)\\}`))?.[1] ?? "";
    expect(rule(".tabbar")).toContain("flex-wrap: wrap");
    expect(rule(".tab")).toContain("flex: 1 1 0");
    const minimum = Number(rule(".tab").match(/min-inline-size: ([\d.]+)rem/)?.[1]) * 16;
    expect(minimum * 7).toBeLessThanOrEqual(375);
  });
});
