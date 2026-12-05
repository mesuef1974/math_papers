// حمولة طباعة باقة الحصة (`PackagePrintOut` في papers/api.py).
import type { Graph } from "@/stores/papers";

export interface PackageEntry {
  source: "book" | "generated" | "item";
  example: number | null;
  number: number | null;
  page: number | null;
  dok: number | null;
  stem: string;
  graph: Graph | null;
  answer_graph: Graph | null;
  options: string[];
  option_graphs?: Graph[];
  answer: string;
  answer_index: number;
  steps: string[];
}

// رمز ورقة طالب الموقَّع ومصفوفة QR من الخادم (M7.1): على بطاقة الخروج وورقة الحزمة العلاجية.
export interface SheetCodeData {
  code: string;
  qr: string[];
}

// بطاقة طالب باسمه ورمز ورقته (بطاقات الخروج بأسماء الشعبة، M7.1).
export interface SheetCard extends SheetCodeData {
  student: string;
}

export interface PackageSheet {
  kind: string;
  title: string;
  per_page: number;
  objectives: [number, string][];
  example_pages?: Record<number, number>;
  entries: PackageEntry[];
  cards?: SheetCard[]; // بطاقة لكل طالب؛ الغائبة نسخ بلا أسماء بعدد per_page
}

export interface LessonPackage {
  lesson: string;
  lesson_title: string;
  grade: string;
  k: number;
  sheets: PackageSheet[];
  part?: "all" | "sheets" | "key";
}
