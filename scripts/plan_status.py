#!/usr/bin/env python3
"""حالة خطة المبادرات: تُقاس من المستودع ودفتر البطاقات، وتُولَّد منها docs/innovation_plan.md.

المصدر الوحيد docs/innovation_plan.yaml. المعلَم منجز حين تنجح كل مجسّاته وتُدمج كل بطاقاته.
الوثيقة محلية خارج git (قرار المالك 2026-12-04): الدفتر الذي تُقاس منه محلي، فالمودَعة كانت لقطة قديمة دائمًا.
يكتبها المشغّل بعد كل مزامنة للدفتر (`refresh`) من الخطة والمجسّات كما هي في origin/main، فلا يؤخرها جذر لم يُسحب.

    python scripts/plan_status.py            ملخص الحالة (نسخة العمل)
    python scripts/plan_status.py --write    يكتب الوثيقة من origin/main حين تتغير حالتها لا تاريخها وحده
    python scripts/plan_status.py --check    يتحقق من سلامة ملف الخطة وحده
    python scripts/plan_status.py --cards    أوامر بطاقات المعالم الجاهزة للبدء (تُعرض ولا تُنفَّذ)
    python scripts/plan_status.py --json     الحالة JSON
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from automation import ledger  # noqa: E402

PLAN_PATH = "docs/innovation_plan.yaml"
PLAN = ROOT / PLAN_PATH
DOC = ROOT / "docs" / "innovation_plan.md"
MAIN_REF = "origin/main"
DATE_LINE = "الحالة يوم "  # السطر الوحيد الذي يتغير بالتاريخ وحده فلا يُعاد له كتب الوثيقة

DONE, ACTIVE, BLOCKED, TODO = "done", "active", "blocked", "todo"
LABEL = {DONE: "منجز", ACTIVE: "جارٍ", BLOCKED: "متعثر", TODO: "لم يبدأ"}
CARD_DONE = {"merged", "deployed"}
CARD_BLOCKED = {"blocked", "prepush_failed"}


class PlanError(ValueError):
    """ملف الخطة لا يطابق عقده."""


class Tree(Protocol):
    def read(self, path: str) -> str | None:
        """نص الملف، أو None إن لم يكن ملفًا."""


class WorkTree:
    """نسخة العمل: ملخص الجلسة وفحصها لما عدّلته قبل الدمج."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def read(self, path: str) -> str | None:
        target = self.root / path
        return target.read_text(encoding="utf-8", errors="ignore") if path and target.is_file() else None


class GitTree:
    """الملفات كما هي في مرجع git: الوثيقة تصف main المدموج لا جذرًا لم يُسحب."""

    def __init__(self, ref: str, repo: Path = ROOT) -> None:
        self.ref, self.repo = ref, repo
        self._cache: dict[str, str | None] = {}

    def read(self, path: str) -> str | None:
        if path not in self._cache:
            out = git(["cat-file", "blob", f"{self.ref}:{path}"], self.repo) if path else None
            self._cache[path] = (
                out.stdout.decode("utf-8", errors="ignore") if out and out.returncode == 0 else None
            )
        return self._cache[path]


def git(args: list[str], repo: Path) -> subprocess.CompletedProcess:
    # على ويندوز لا تظهر نافذة طرفية لأمر فرعي من المشغّل المجدوَل (قرار المالك)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, creationflags=flags, timeout=60)


def main_tree(ref: str = MAIN_REF, repo: Path = ROOT) -> Tree:
    """main كما جُلب آخر مرة، ونسخة العمل حين لا مرجع (مستودع بلا origin)."""
    known = git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], repo).returncode == 0
    return GitTree(ref, repo) if known else WorkTree(repo)


def as_tree(root: Path | Tree) -> Tree:
    return WorkTree(root) if isinstance(root, Path) else root


@dataclass
class Milestone:
    id: str
    title: str
    done_when: str
    status: str
    probes: list[tuple[str, bool]]
    cards: list[tuple[str, str]]
    late: bool = False


@dataclass
class Kpi:
    key: str
    title: str
    unit: str
    baseline: float | None
    target: float
    value: float | None
    met: bool | None


@dataclass
class Initiative:
    id: str
    title: str
    wave: str
    goal: str
    depends: list[str]
    milestones: list[Milestone]
    kpis: list[Kpi]
    decisions: list[dict]
    risks: list[str]
    ready: bool = False
    waiting_on: list[str] = field(default_factory=list)

    @property
    def done_count(self) -> int:
        return sum(m.status == DONE for m in self.milestones)

    @property
    def status(self) -> str:
        states = {m.status for m in self.milestones}
        if states == {DONE}:
            return DONE
        if BLOCKED in states:
            return BLOCKED
        return TODO if states == {TODO} else ACTIVE


def load_plan(path: Path = PLAN) -> dict:
    return parse_plan(path.read_text(encoding="utf-8"))


def parse_plan(text: str) -> dict:
    """يقرأ نص الخطة ويرفض ما يكسر القياس: معرّف مكرر، اعتماد أو موجة مجهولة، معلَم بلا شرط، مؤشر مكرر."""
    plan = yaml.safe_load(text)
    waves = {w["id"] for w in plan["waves"]}
    ids: set[str] = set()
    kpi_keys: set[str] = set()
    for ini in plan["initiatives"]:
        for item in (ini, *ini["milestones"]):
            if item["id"] in ids:
                raise PlanError(f"معرّف مكرر: {item['id']}")
            ids.add(item["id"])
        if ini["wave"] not in waves:
            raise PlanError(f"{ini['id']}: موجة مجهولة {ini['wave']}")
        if not ini["milestones"]:
            raise PlanError(f"{ini['id']}: بلا معالم")
        for m in ini["milestones"]:
            if not m.get("done_when"):
                raise PlanError(f"{m['id']}: بلا شرط إنجاز")
            if not m.get("probes") and not m.get("cards"):
                raise PlanError(f"{m['id']}: بلا مجسّ ولا بطاقة فلا يُقاس")
            for probe in m.get("probes", []):
                if set(probe) - {"path", "has"} or "path" not in probe:
                    raise PlanError(f"{m['id']}: مجسّ غير معروف {probe}")
        for k in ini.get("kpis", []):
            if k["key"] in kpi_keys:
                raise PlanError(f"مؤشر مكرر: {k['key']}")
            kpi_keys.add(k["key"])
            if k.get("target") is None:
                raise PlanError(f"{k['key']}: بلا هدف")
    for ini in plan["initiatives"]:
        for dep in ini.get("depends", []):
            if dep not in ids:
                raise PlanError(f"{ini['id']}: اعتماد مجهول {dep}")
            if dep == ini["id"] or dep.startswith(ini["id"] + "."):
                raise PlanError(f"{ini['id']}: يعتمد على نفسه")
    return plan


def probe_ok(probe: dict, root: Path | Tree) -> bool:
    text = as_tree(root).read(probe["path"])
    if text is None:
        return False
    return "has" not in probe or probe["has"] in text


def card_state(card: str) -> str:
    last = ledger.state(card)
    return last["event"] if last else "missing"


def milestone_status(probes: list[bool], cards: list[str]) -> str:
    live = [c for c in cards if c != "cancelled"]
    if any(c in CARD_BLOCKED or c == "missing" for c in live):
        return BLOCKED
    if (probes or live) and all(probes) and all(c in CARD_DONE for c in live):
        return DONE
    return ACTIVE if live or any(probes) else TODO


def kpi_met(value: float | None, target: float, lower_is_better: bool) -> bool | None:
    if value is None:
        return None
    return value <= target if lower_is_better else value >= target


def read_metrics(plan: dict, root: Path | Tree) -> dict:
    text = as_tree(root).read(plan.get("metrics_file", ""))
    return json.loads(text) if text is not None else {}


def evaluate(
    plan: dict,
    root: Path | Tree = ROOT,
    today: date | None = None,
    card_state=card_state,
    metrics: dict | None = None,
) -> list[Initiative]:
    today = today or date.today()
    tree = as_tree(root)
    due = {w["id"]: date.fromisoformat(str(w["due"])) for w in plan["waves"]}
    metrics = read_metrics(plan, tree) if metrics is None else metrics
    out: list[Initiative] = []
    for ini in plan["initiatives"]:
        milestones = []
        for m in ini["milestones"]:
            probes = [(p["path"], probe_ok(p, tree)) for p in m.get("probes", [])]
            cards = [(c, card_state(c)) for c in m.get("cards", [])]
            status = milestone_status([ok for _, ok in probes], [s for _, s in cards])
            late = status != DONE and due[ini["wave"]] < today
            milestones.append(Milestone(m["id"], m["title"], m["done_when"], status, probes, cards, late))
        kpis = []
        for k in ini.get("kpis", []):
            value = metrics.get(k["key"])
            met = kpi_met(value, k["target"], k.get("lower_is_better", False))
            kpis.append(Kpi(k["key"], k["title"], k["unit"], k.get("baseline"), k["target"], value, met))
        out.append(
            Initiative(
                ini["id"],
                ini["title"],
                ini["wave"],
                ini["goal"],
                ini.get("depends", []),
                milestones,
                kpis,
                ini.get("decisions", []),
                ini.get("risks", []),
            )
        )
    state = {i.id: i.status for i in out} | {m.id: m.status for i in out for m in i.milestones}
    for ini in out:
        ini.waiting_on = [d for d in ini.depends if state[d] != DONE]
        ini.ready = not ini.waiting_on
    return out


def next_up(initiatives: list[Initiative]) -> list[tuple[Initiative, Milestone]]:
    """أول معلَم غير منجز في كل مبادرة اكتملت اعتمادياتها ولا بطاقة حيّة له: ما يصح أن تُفتح له بطاقة الآن."""
    out = []
    for ini in initiatives:
        if not ini.ready:
            continue
        pending = [m for m in ini.milestones if m.status != DONE]
        if pending and not any(s != "cancelled" for _, s in pending[0].cards):
            out.append((ini, pending[0]))
    return out


def card_commands(initiatives: list[Initiative]) -> list[str]:
    return [
        f'python automation/ledger.py new "{ini.title}: {m.title} ({m.id})" '
        f'--body "{m.title}. المبادرة {ini.id} في docs/innovation_plan.yaml: {ini.goal}" '
        f'--success "{m.done_when}"'
        for ini, m in next_up(initiatives)
    ]


def summary(initiatives: list[Initiative]) -> dict:
    """أرقام الخلاصة: مصدر واحد للوثيقة وصفحة «الخطة» في المنصة."""
    milestones = [m for i in initiatives for m in i.milestones]
    kpis = [k for i in initiatives for k in i.kpis]
    return {
        "milestones_done": sum(m.status == DONE for m in milestones),
        "milestones_total": len(milestones),
        "late": [m.id for m in milestones if m.late],
        "kpis_met": sum(k.met is True for k in kpis),
        "kpis_unmeasured": sum(k.met is None for k in kpis),
        "kpis_total": len(kpis),
        "open_decisions": sum(d.get("status") == "open" for i in initiatives for d in i.decisions),
    }


def wave_rows(plan: dict, initiatives: list[Initiative]) -> list[dict]:
    rows = []
    for w in plan["waves"]:
        inside = [i for i in initiatives if i.wave == w["id"]]
        rows.append(
            {
                "id": w["id"],
                "title": w["title"],
                "due": str(w["due"]),
                "initiatives": [i.id for i in inside],
                "done": sum(i.done_count for i in inside),
                "total": sum(len(i.milestones) for i in inside),
            }
        )
    return rows


def as_view(plan: dict, initiatives: list[Initiative], today: date) -> dict:
    """حالة الخطة كاملة كما في وثيقتها، لصفحة «الخطة» في المنصة (يرسلها المشغّل مع لقطة اللوحة)."""
    return {
        "title": plan["title"],
        "date": today.isoformat(),
        "summary": summary(initiatives),
        "principles": list(plan["principles"]),
        "waves": wave_rows(plan, initiatives),
        "next": [m.id for _, m in next_up(initiatives)],
        "initiatives": [
            {
                "id": i.id,
                "title": i.title,
                "wave": i.wave,
                "goal": i.goal,
                "status": i.status,
                "ready": i.ready,
                "waiting_on": i.waiting_on,
                "milestones": [
                    {
                        "id": m.id,
                        "title": m.title,
                        "done_when": m.done_when,
                        "status": m.status,
                        "late": m.late,
                        "probes_ok": sum(ok for _, ok in m.probes),
                        "probes_total": len(m.probes),
                        "cards": [{"id": c, "state": s} for c, s in m.cards],
                    }
                    for m in i.milestones
                ],
                "kpis": [
                    {
                        "key": k.key,
                        "title": k.title,
                        "unit": k.unit,
                        "baseline": k.baseline,
                        "target": k.target,
                        "value": k.value,
                        "met": k.met,
                    }
                    for k in i.kpis
                ],
                "decisions": [{"text": d["text"], "status": d.get("status", "open")} for d in i.decisions],
                "risks": list(i.risks),
            }
            for i in initiatives
        ],
    }


def as_json(plan: dict, initiatives: list[Initiative], today: date) -> dict:
    counts = summary(initiatives)
    return {
        "date": today.isoformat(),
        "milestones_done": counts["milestones_done"],
        "milestones_total": counts["milestones_total"],
        "late": counts["late"],
        "next": [m.id for _, m in next_up(initiatives)],
        "initiatives": [
            {
                "id": i.id,
                "status": i.status,
                "ready": i.ready,
                "milestones": {m.id: m.status for m in i.milestones},
                "kpis": {k.key: {"value": k.value, "target": k.target, "met": k.met} for k in i.kpis},
            }
            for i in initiatives
        ],
    }


def num(value: float | None) -> str:
    if value is None:
        return "لم يُقَس"
    return str(int(value)) if float(value).is_integer() else str(value)


def render(plan: dict, initiatives: list[Initiative], today: date) -> str:
    waves = {w["id"]: w for w in plan["waves"]}
    counts = summary(initiatives)
    total, done, late = counts["milestones_total"], counts["milestones_done"], counts["late"]
    open_decisions = [(i, d) for i in initiatives for d in i.decisions if d.get("status") == "open"]
    lines = [
        f"# {plan['title']}",
        "",
        "وثيقة محلية خارج git، مولَّدة من `docs/innovation_plan.yaml` في main ودفتر البطاقات، فلا تُعدَّل يدويًا.",
        f"{DATE_LINE}{today.isoformat()}، مقيسة من main ودفتر البطاقات.",
        "",
        "## الخلاصة",
        "",
        f"- المعالم المنجزة: {done} من {total} ({round(100 * done / total)}%).",
        f"- المعالم المتأخرة عن موعد موجتها: {len(late)}" + (f" ({'، '.join(late)})." if late else "."),
        f"- مؤشرات الأثر المحققة: {counts['kpis_met']} من {counts['kpis_total']}،"
        f" وغير المقيسة {counts['kpis_unmeasured']}.",
        f"- قرارات تنتظر المالك: {counts['open_decisions']}.",
        "",
        "## المبادئ",
        "",
        *[f"- {p}" for p in plan["principles"]],
        "",
        "## الموجات",
        "",
        "| الموجة | العنوان | الموعد | المبادرات | المعالم المنجزة |",
        "| :-: | :-: | :-: | :-: | :-: |",
    ]
    for w in wave_rows(plan, initiatives):
        lines.append(
            f"| {w['id']} | {w['title']} | {w['due']} | {'، '.join(w['initiatives'])} | {w['done']} من {w['total']} |"
        )
    lines += ["", "## ما يُفتح له بطاقة الآن", ""]
    upcoming = next_up(initiatives)
    lines += [f"- {m.id} ({ini.title}): {m.title}. ينتهي حين: {m.done_when}" for ini, m in upcoming] or [
        "- لا شيء."
    ]
    lines += ["", "## قرارات تنتظر المالك", ""]
    lines += [f"- {i.id} ({i.title}): {d['text']}." for i, d in open_decisions] or ["- لا شيء."]
    lines += [
        "",
        "## مؤشرات الأثر",
        "",
        f"تُقرأ من `{plan['metrics_file']}` الذي يكتبه أمر `plan_metrics` (المعلَم M0.1)؛ قبل وجوده كلها «لم يُقَس».",
        "",
        "| المبادرة | المؤشر | خط الأساس | الهدف | الحالي | الحكم |",
        "| :-: | :-: | :-: | :-: | :-: | :-: |",
    ]
    for ini in initiatives:
        for k in ini.kpis:
            verdict = {True: "محقق", False: "دون الهدف", None: "لم يُقَس"}[k.met]
            lines.append(
                f"| {ini.id} | {k.title} | {num(k.baseline)} | {num(k.target)} {k.unit} | {num(k.value)} | {verdict} |"
            )
    lines += ["", "## المبادرات"]
    for ini in initiatives:
        wave = waves[ini.wave]
        gate = "جاهزة للبدء" if ini.ready else "تنتظر " + "، ".join(ini.waiting_on)
        lines += [
            "",
            f"### {ini.id}: {ini.title}",
            "",
            f"{ini.goal}",
            "",
            f"الموجة {ini.wave} (موعدها {wave['due']})، الحالة: {LABEL[ini.status]}،"
            f" المعالم {ini.done_count} من {len(ini.milestones)}، {gate}.",
            "",
            "| المعلَم | العمل | ينتهي حين | الحالة | القياس |",
            "| :-: | :-- | :-- | :-: | :-: |",
        ]
        for m in ini.milestones:
            measured = [f"مجسّات {sum(ok for _, ok in m.probes)}/{len(m.probes)}"] if m.probes else []
            measured += [f"{c}: {s}" for c, s in m.cards]
            status = LABEL[m.status] + ("، متأخر" if m.late else "")
            lines.append(f"| {m.id} | {m.title} | {m.done_when} | {status} | {'؛ '.join(measured)} |")
        if ini.risks:
            lines += ["", "المخاطر:", *[f"- {r}" for r in ini.risks]]
    lines += [
        "",
        "## كيف تُحدَّث",
        "",
        "- تعديل الخطة (معلَم، موعد، هدف، قرار): في `docs/innovation_plan.yaml` وحده، ويظهر هنا بعد دمجه.",
        "- ربط بطاقة بمعلَم: معرّفها في `cards` للمعلَم؛ حالتها تُقرأ من `automation/ledger/`.",
        "- المشغّل يكتب هذه الوثيقة بعد كل مزامنة للدفتر حين تتغير حالتها؛ ويدويًا `python scripts/plan_status.py --write`.",
        "- بطاقات المعالم الجاهزة: `python scripts/plan_status.py --cards` يطبع أوامرها ولا ينفّذها.",
        "- سلامة الملف يحرسها `tests/test_plan_status.py`.",
        "",
    ]
    return "\n".join(lines)


def stable(text: str) -> str:
    """الوثيقة بلا سطر تاريخها: تغيّر التاريخ وحده ليس تغيّرًا في الحالة."""
    return "\n".join(line for line in text.splitlines() if not line.startswith(DATE_LINE))


def measure(
    tree: Tree | None = None,
    today: date | None = None,
    card_state=card_state,
    local: Path = ROOT,
) -> tuple[dict, list[Initiative], date]:
    """الخطة والمجسّات كما في main، والمؤشرات من `local`: قياس واحد للوثيقة وصفحة المنصة.

    المؤشرات قياس محلي كالدفتر (يكتبها plan_metrics على جهاز المالك)، فتُقرأ من `local` لا من main.
    """
    tree = tree or main_tree()
    text = tree.read(PLAN_PATH)
    if text is None:
        raise PlanError(f"{PLAN_PATH} غائب")
    plan = parse_plan(text)
    today = today or date.today()
    return plan, evaluate(plan, tree, today, card_state, read_metrics(plan, local)), today


def view(
    tree: Tree | None = None, today: date | None = None, card_state=card_state, local: Path = ROOT
) -> dict:
    """حالة الخطة لصفحة «الخطة» في المنصة، من قياس الوثيقة نفسه (`automation/publish.py` يرسلها)."""
    return as_view(*measure(tree, today, card_state, local))


def refresh(
    tree: Tree | None = None,
    doc: Path = DOC,
    today: date | None = None,
    card_state=card_state,
    local: Path = ROOT,
) -> bool:
    """يكتب الوثيقة من الخطة والمجسّات في main حين تتغير حالتها، ويعيد هل كتب.

    المشغّل يستدعيه بعد كل مزامنة للدفتر كل خمس دقائق، فلا يكتب لتغيّر التاريخ وحده (idempotent).
    """
    new = render(*measure(tree, today, card_state, local))
    if doc.is_file() and stable(doc.read_text(encoding="utf-8")) == stable(new):
        return False
    doc.write_text(new, encoding="utf-8", newline="\n")
    return True


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group()
    for flag in ("--write", "--check", "--cards", "--json"):
        mode.add_argument(flag, action="store_true")
    args = ap.parse_args(argv)
    try:
        plan = load_plan()
    except (PlanError, KeyError, yaml.YAMLError) as exc:
        print(f"ملف الخطة غير سليم: {exc}", file=sys.stderr)
        return 1
    if args.check:
        print("ملف الخطة سليم")
        return 0
    today = date.today()
    initiatives = evaluate(plan, today=today)
    if args.cards:
        print("\n".join(card_commands(initiatives)))
    elif args.json:
        print(json.dumps(as_json(plan, initiatives, today), ensure_ascii=False, indent=2))
    elif args.write:
        try:
            written = refresh(today=today)
        except (PlanError, KeyError, yaml.YAMLError) as exc:
            print(f"ملف الخطة في {MAIN_REF} غير سليم: {exc}", file=sys.stderr)
            return 1
        print(f"{'كُتبت' if written else 'لم تتغير'} {DOC.relative_to(ROOT).as_posix()} (من {MAIN_REF})")
    else:
        for ini in initiatives:
            gate = "" if ini.ready else f" (تنتظر {'، '.join(ini.waiting_on)})"
            print(
                f"{ini.id:<4} {LABEL[ini.status]:<8} {ini.done_count}/{len(ini.milestones)}  {ini.title}{gate}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
