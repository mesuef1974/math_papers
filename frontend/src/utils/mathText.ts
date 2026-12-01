// تقسيم نص يتناوب بين عربي ورياضيات: $...$ سطري، $$...$$ معروض، و\$ علامة دولار حرفية.
// علامة غير مغلقة تبقى نصًا كما هي، فلا يتحول باقي الجملة إلى رياضيات بالخطأ.

export interface Segment {
  math: boolean;
  display: boolean;
  value: string;
}

export function splitMath(text: string): Segment[] {
  const out: Segment[] = [];
  let buffer = "";
  let i = 0;
  const flush = () => {
    if (buffer) out.push({ math: false, display: false, value: buffer });
    buffer = "";
  };
  while (i < text.length) {
    if (text[i] === "\\" && text[i + 1] === "$") {
      buffer += "$";
      i += 2;
      continue;
    }
    if (text[i] === "$") {
      const display = text[i + 1] === "$";
      const fence = display ? "$$" : "$";
      const close = text.indexOf(fence, i + fence.length);
      if (close === -1) {
        buffer += text.slice(i);
        break;
      }
      flush();
      out.push({ math: true, display, value: text.slice(i + fence.length, close) });
      i = close + fence.length;
      continue;
    }
    buffer += text[i];
    i += 1;
  }
  flush();
  return out;
}

// المعادلة السطرية وما يلاصقها وحدة واحدة لا يفصلها سطر: علامة الترقيم والقوس المغلق بعدها، والقوس المفتوح قبلها.
// بين الصندوق السطري والحرف الملاصق له فرصة كسر دائمًا، فكانت «.» أو «،» تنزل وحدها إلى سطر جديد.
export interface Unit extends Segment {
  lead: string;
  tail: string;
}

const TAIL = /^[.,;:!?،؛؟)\]»]+/;
const LEAD = /[([«]+$/;

export function attachPunctuation(segments: Segment[]): Unit[] {
  const units: Unit[] = segments.map((segment) => ({ ...segment, lead: "", tail: "" }));
  units.forEach((unit, index) => {
    if (!unit.math || unit.display) return;
    const next = units[index + 1];
    const tail = next && !next.math ? TAIL.exec(next.value)?.[0] : undefined;
    if (next && tail) {
      unit.tail = tail;
      next.value = next.value.slice(tail.length);
    }
    const previous = units[index - 1];
    const lead = previous && !previous.math ? LEAD.exec(previous.value)?.[0] : undefined;
    if (previous && lead) {
      unit.lead = lead;
      previous.value = previous.value.slice(0, -lead.length);
    }
  });
  return units.filter((unit) => unit.math || unit.value);
}
