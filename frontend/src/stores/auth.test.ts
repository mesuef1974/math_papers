import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it } from "vitest";
import { ApiError } from "@/api/client";
import AccessNotice from "@/components/AccessNotice.vue";
import { GENERATE_PERMISSION, NO_PERMISSION_MESSAGE, useAuthStore, type Me } from "@/stores/auth";
import { accessMessage } from "@/stores/papers";

const NO_SCHOOL = "حسابك غير مسند إلى مدرسة. راجع مشرف المنصة.";

const me = (permissions: string[], school_block?: string | null): Me => ({
  id: 1,
  username: "teacher",
  is_staff: false,
  admin_url: "",
  permissions,
  school: null,
  school_block,
});

describe("أدوات المعلم في متجر الدخول (M10.1 ب)", () => {
  beforeEach(() => setActivePinia(createPinia()));

  it("بلا حساب لا سبب منع", () => {
    const auth = useAuthStore();
    expect(auth.canGenerate).toBe(false);
    expect(auth.accessIssue).toBeNull();
  });

  it("بلا صلاحية رسالة الصلاحية المنصوصة ولو كان الحساب بلا مدرسة", () => {
    const auth = useAuthStore();
    auth.user = me([], NO_SCHOOL);
    expect(auth.canGenerate).toBe(false);
    expect(auth.accessIssue).toBe(NO_PERMISSION_MESSAGE);
    expect(NO_PERMISSION_MESSAGE).toBe(
      "حسابك لا يملك صلاحية توليد الأوراق. اطلب من المشرف إضافتك إلى مجموعة المعلمين.",
    );
  });

  it("بالصلاحية وبلا مدرسة رسالة الخادم كما هي ولا أدوات", () => {
    const auth = useAuthStore();
    auth.user = me([GENERATE_PERMISSION], NO_SCHOOL);
    expect(auth.hasPermission).toBe(true);
    expect(auth.canGenerate).toBe(false);
    expect(auth.accessIssue).toBe(NO_SCHOOL);
  });

  it.each([null, undefined])("بالصلاحية والمدرسة (school_block %s) الأدوات بلا سبب منع", (block) => {
    const auth = useAuthStore();
    auth.user = me([GENERATE_PERMISSION], block);
    expect(auth.canGenerate).toBe(true);
    expect(auth.accessIssue).toBeNull();
  });

  it("رد 403 يُعرض بنصه كما هو، والفارغ برسالة الصلاحية", () => {
    expect(accessMessage(new ApiError(403, NO_SCHOOL))).toBe(NO_SCHOOL);
    expect(accessMessage(new ApiError(403, ""))).toBe(NO_PERMISSION_MESSAGE);
  });
});

describe("AccessNotice", () => {
  beforeEach(() => setActivePinia(createPinia()));

  it("ينبّه بسبب المنع وحده بدور alert، ولا شيء للمسموح", () => {
    const auth = useAuthStore();
    auth.user = me([GENERATE_PERMISSION], NO_SCHOOL);
    const blocked = mount(AccessNotice);
    expect(blocked.get('[role="alert"]').text()).toBe(NO_SCHOOL);

    auth.user = me([GENERATE_PERMISSION], null);
    expect(mount(AccessNotice).find('[role="alert"]').exists()).toBe(false);
  });
});
