// أرقام محوري الرسم في GraphPlot.vue: مقاس الخط وبُعد سطر أرقام x تحت المحور وبُعد أرقام y يسار المحور ببكسل CSS،
// كـ TICK_LAYOUT في apps/papers/word/graph_png.py (يحرس تطابقهما GraphPlot.test.ts). المصغّر أصغر وأقرب إلى المحورين
// (قرار المالك 2026-12-05 «أرقام أصغر»): 10px يقابل ارتفاع الرقم 7.2 في صورة Word كما يقابل 12px ارتفاعه 8.6، فلا تقص
// هالة −1 على محور y الرقم −1 على محور x ولا تقطع خط الشبكة عند x = −1. الكبير كما كان.
export interface TickLayout {
  size: number;
  below: number;
  beside: number;
}

export const TICKS: { normal: TickLayout; compact: TickLayout } = {
  normal: { size: 12, below: 15, beside: 6 },
  compact: { size: 10, below: 11.5, beside: 3.5 },
};

// محور الدوران (قرار المالك 2026-12-08): شرطة ونقطة بالحبر في كل المخرجات، بسماكة ونمط (شرطة، فجوة، نقطة، فجوة)
// ببكسل CSS كـ ROTATION_AXIS وROTATION_DASH في apps/papers/word/graph_png.py (يحرس تطابقهما GraphPlot.test.ts).
// يُعطيان خاصيتين على الخط في GraphPlot.vue، فلا قاعدة CSS تغلبهما.
export const ROTATION_AXIS: { width: number; dash: readonly number[] } = {
  width: 1.8,
  dash: [12, 4.5, 1, 4.5],
};
