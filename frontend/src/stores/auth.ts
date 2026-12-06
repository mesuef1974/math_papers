import { defineStore } from "pinia";
import { api, ApiError } from "@/api/client";

export interface Me {
  id: number;
  username: string;
  is_staff: boolean;
  is_superuser?: boolean;
  admin_url: string;
  permissions: string[];
  school?: string | null; // اسم مدرسة الحساب (M10)، وnull لحساب بلا مدرسة
  is_coordinator?: boolean; // منسّق المادة في مدرسته (M10.2)؛ الخادم يقرؤه في كل طلب فالسحب يسري بـ 403 قبل إعادة القراءة
  school_block?: string | null; // سبب منع الحساب بلا مدرسة (M10.1 ب) كما يرد في 403، وnull للمسموح
}

export const GENERATE_PERMISSION = "curriculum.generate_paper";
export const NO_PERMISSION_MESSAGE = "حسابك لا يملك صلاحية توليد الأوراق. اطلب من المشرف إضافتك إلى مجموعة المعلمين.";

// الحالة في الذاكرة فقط؛ الجلسة نفسها كوكي HttpOnly لا يقرؤه JavaScript.
export const useAuthStore = defineStore("auth", {
  state: () => ({
    user: null as Me | null,
    checked: false,
  }),
  getters: {
    hasPermission: (state) => state.user?.permissions.includes(GENERATE_PERMISSION) ?? false,
    // أدوات المعلم لمن يملك الصلاحية وله مدرسة (M10.1 ب)؛ الخادم يرفض غيره بـ 403 فلا تُطلب صفحاته.
    canGenerate(): boolean {
      return this.hasPermission && !this.user?.school_block;
    },
    // ما يُعرض لمن لا يملك أدوات المعلم (`AccessNotice.vue`): رسالة الخادم للحساب بلا مدرسة كما هي، أو الصلاحية.
    accessIssue(): string | null {
      if (!this.user || this.canGenerate) return null;
      return this.hasPermission ? (this.user.school_block ?? null) : NO_PERMISSION_MESSAGE;
    },
    isCoordinator: (state) => state.user?.is_coordinator === true,
  },
  actions: {
    async loadMe() {
      try {
        this.user = await api.get<Me>("/me");
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 401)) throw error;
        this.user = null;
      } finally {
        this.checked = true;
      }
    },
    async login(username: string, password: string) {
      this.user = await api.post<Me>("/auth/login", { username, password });
      this.checked = true;
    },
    async logout() {
      try {
        await api.post<void>("/auth/logout");
      } finally {
        this.user = null;
      }
    },
    expire() {
      this.user = null;
    },
  },
});
