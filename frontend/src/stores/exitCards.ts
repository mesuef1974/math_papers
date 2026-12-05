import { prepPath } from "@/stores/preps";
import { defineRosterFileStore, type RosterFormat } from "@/stores/rosterFile";

// بطاقات الخروج بأسماء الشعبة ورموزها (M7.1): الخادم يبني الملف في العامل من قائمة الشعبة، والواجهة تستطلع المهمة
// بمسارات /pdf نفسها ثم تنزّله (`rosterFile.ts`). الطلب الشعبة والصيغة وحدهما.
export type CardsFormat = RosterFormat;

export interface CardsRequest {
  course: string;
  lesson: string;
  k: number;
  section: string;
}

export const useExitCardsStore = defineRosterFileStore<CardsRequest>("exitCards", {
  path: ({ course, lesson, k }) => `${prepPath(course, lesson, k)}/exit-cards`,
  body: ({ section }) => ({ section }),
  queued: "في انتظار دور البطاقات",
  running: "تُبنى بطاقة لكل طالب في الخادم",
  failed: "تعذر بناء البطاقات.",
});
