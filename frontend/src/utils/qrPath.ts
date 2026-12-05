// مسار SVG لمصفوفة QR من الخادم (segno، M7.1): صف لكل سطر وحدات و«1» للداكنة. كل سلسلة داكنة متجاورة في صف مستطيل
// واحد، والمنطقة الهادئة إزاحة حول المصفوفة. رسم بلا صورة ولا HTML خام، فلا يمر من الخادم إلا أرقام.
export const QR_QUIET = 4; // المنطقة الهادئة بالوحدات (معيار QR)، كـ QR_QUIET في apps/papers/sheet_code.py

export function qrPath(rows: readonly string[], quiet = QR_QUIET): string {
  const parts: string[] = [];
  rows.forEach((row, y) => {
    for (const match of row.matchAll(/1+/g)) {
      const x = (match.index ?? 0) + quiet;
      const n = match[0].length;
      parts.push(`M${x} ${y + quiet}h${n}v1h-${n}z`);
    }
  });
  return parts.join("");
}

/** ضلع الرمز بالوحدات مع المنطقة الهادئة. */
export function qrSize(rows: readonly string[], quiet = QR_QUIET): number {
  return rows.length + 2 * quiet;
}
