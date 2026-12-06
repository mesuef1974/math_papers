import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GENERATE_PERMISSION, useAuthStore } from "@/stores/auth";

// الصفحات تُحمَّل كسولًا: يكفي هنا اسم المسار الذي ينتهي إليه الموجّه، فلا تُركَّب.
vi.mock("@/pages/CoordinatorPage.vue", () => ({ default: {} }));
vi.mock("@/pages/HomePage.vue", () => ({ default: {} }));
vi.mock("@/pages/LoginPage.vue", () => ({ default: {} }));
vi.mock("@/pages/LandingPage.vue", () => ({ default: {} }));
const { router } = await import("@/router");

function signIn(user: Record<string, unknown> | null) {
  const auth = useAuthStore();
  auth.checked = true;
  auth.user = user
    ? ({ id: 1, username: "t", permissions: [GENERATE_PERMISSION], ...user } as unknown as typeof auth.user)
    : null;
}

describe("حارس لوحة المنسّق", () => {
  beforeEach(async () => {
    setActivePinia(createPinia());
    await router.push("/welcome");
  });

  it("المنسّق يدخلها", async () => {
    signIn({ is_coordinator: true });
    await router.push("/coordinator");
    expect(router.currentRoute.value.name).toBe("coordinator");
  });

  it("المعلم غير المنسّق والمشرف العام بلا علم المنسّق يعودان إلى الرئيسية", async () => {
    for (const user of [{ is_coordinator: false }, { is_superuser: true, is_staff: true }]) {
      signIn(user);
      await router.push("/coordinator");
      expect(router.currentRoute.value.name).toBe("home");
      await router.push("/welcome");
    }
  });

  it("الزائر بلا جلسة يذهب إلى الدخول ويعود إليها بعده", async () => {
    signIn(null);
    await router.push("/coordinator");
    expect(router.currentRoute.value.name).toBe("login");
    expect(router.currentRoute.value.query.next).toBe("/coordinator");
  });
});
