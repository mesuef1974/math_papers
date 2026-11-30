"""بُعد نصوص الشكل عن مرتكزاتها، بقياس مستقل عن خوارزمية التخطيط: يقرأ الإحداثيات من الشكل والمخطط وحدهما."""

import itertools
import math

# أول فراغ للتسمية 8، ثم انزلاق 10 على الأكثر، وما يضيفه ميل الصندوق العريض
TEXT_REACH = 25


def pixel_map(figure, layout):
    """تحويل إحداثيات الشكل إلى بكسلات المخطط، من أبعد نقطتين مرسومتين."""
    pairs = [
        ((v["x"], v["y"]), corner)
        for shape, out in zip(figure["triangles"], layout["shapes"], strict=True)
        for v, corner in zip(shape["vertices"], out["corners"], strict=True)
    ]
    pairs += [
        (tuple(end), spot)
        for segment, line in zip(figure["cuts"]["segments"], layout["cuts"]["lines"], strict=True)
        for end, spot in zip(segment["ends"], line, strict=True)
    ]
    (a, pa), (b, pb) = max(itertools.combinations(pairs, 2), key=lambda two: math.dist(two[0][0], two[1][0]))
    scale = math.dist(pa, pb) / math.dist(a, b)
    return lambda x, y: (pa[0] + (x - a[0]) * scale, pa[1] - (y - a[1]) * scale)


def gap(box, anchor) -> float:
    """المسافة من النقطة إلى أقرب موضع في الصندوق."""
    x0, y0, x1, y1 = box
    return math.hypot(max(x0 - anchor[0], 0, anchor[0] - x1), max(y0 - anchor[1], 0, anchor[1] - y1))


def text_gaps(figure, layout) -> dict[str, float]:
    """بُعد صندوق كل اسم عن نقطته، وكل تسمية عن منتصف قطعتها (مفتاحها طرفاها)."""
    to_pixel = pixel_map(figure, layout)
    named = [v for shape in figure["triangles"] for v in shape["vertices"]] + figure["cuts"]["points"]
    spots = {v["name"]: to_pixel(v["x"], v["y"]) for v in named}
    groups = [(figure["cuts"]["labels"], layout["cuts"])]
    groups += [
        (shape["labels"] + shape["part_labels"], out)
        for shape, out in zip(figure["triangles"], layout["shapes"], strict=True)
    ]
    found = {}
    for labels, out in groups:
        found |= {name: gap(box, spots[name]) for name, _, box in out["names"]}
        for item, (_, _, box) in zip(labels, out["labels"], strict=True):
            (ax, ay), (bx, by) = (spots[end] for end in item["side"])
            found["".join(item["side"])] = gap(box, ((ax + bx) / 2, (ay + by) / 2))
    return found
