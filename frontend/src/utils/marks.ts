// جمع «درجة» بالعربية: 1 واحدة، 2 درجتان، 3–10 درجات، 11 وما فوق درجة.
export function marksLabel(marks: number): string {
  if (marks === 1) return "درجة واحدة";
  if (marks === 2) return "درجتان";
  if (marks >= 3 && marks <= 10) return `${marks} درجات`;
  return `${marks} درجة`;
}

// درجات الاختبار الكامل كما تُذكر في رأس صفحة التوليد: من جداول مواصفات المقرر نفسها لا رقمًا ثابتًا
// (ثاني عشر ف1 من 40 وف2 من 60 والعاشر من 50)، مرتبة بلا تكرار، و«أو» بين المختلفة؛ وبلا جدول نص فارغ.
export function examTotals(blueprints: readonly { total_marks: number }[]): string {
  return [...new Set(blueprints.map((row) => row.total_marks))].sort((a, b) => a - b).join(" أو ");
}
