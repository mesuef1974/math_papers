"""خطة المبادرات: ملفها سليم، وحالة المعلَم تُقاس من المجسّات والبطاقات لا من ادّعاء."""

import json
import subprocess
from datetime import date

import pytest
import yaml

from scripts import plan_status as ps

TODAY = date(2026, 12, 1)


def plan_with(tmp_path, **milestone) -> dict:
    data = {
        "title": "خطة",
        "metrics_file": "metrics.json",
        "principles": ["مبدأ"],
        "waves": [{"id": "W1", "title": "أولى", "due": "2026-12-24"}],
        "initiatives": [
            {
                "id": "A",
                "title": "أ",
                "wave": "W1",
                "goal": "غاية",
                "depends": [],
                "milestones": [
                    {
                        "id": "A.1",
                        "title": "معلَم",
                        "done_when": "شرط",
                        "probes": [{"path": "a.py", "has": "def test_x"}],
                    }
                    | milestone
                ],
                "kpis": [{"key": "k", "title": "مؤشر", "unit": "%", "baseline": 0, "target": 90}],
            },
            {
                "id": "B",
                "title": "ب",
                "wave": "W1",
                "goal": "غاية",
                "depends": ["A.1"],
                "milestones": [
                    {"id": "B.1", "title": "تالٍ", "done_when": "شرط", "probes": [{"path": "b.py"}]}
                ],
            },
        ],
    }
    path = tmp_path / "plan.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return ps.load_plan(path)


def test_real_plan_is_valid_and_renders_every_milestone():
    plan = ps.load_plan()
    initiatives = ps.evaluate(plan, today=TODAY, card_state=lambda card: "ready")
    doc = ps.render(plan, initiatives, TODAY)
    for ini in initiatives:
        for m in ini.milestones:
            assert f"| {m.id} |" in doc
    assert ps.render(plan, initiatives, TODAY) == doc


def test_probe_needs_the_file_and_its_text(tmp_path):
    plan = plan_with(tmp_path)
    assert ps.evaluate(plan, tmp_path, TODAY)[0].milestones[0].status == ps.TODO
    (tmp_path / "a.py").write_text("def test_y(): ...", encoding="utf-8")
    assert ps.evaluate(plan, tmp_path, TODAY)[0].milestones[0].status == ps.TODO
    (tmp_path / "a.py").write_text("def test_x(): ...", encoding="utf-8")
    assert ps.evaluate(plan, tmp_path, TODAY)[0].milestones[0].status == ps.DONE


@pytest.mark.parametrize(
    ("card", "expected"),
    [
        ("merged", ps.DONE),
        ("deployed", ps.DONE),
        ("pr_opened", ps.ACTIVE),
        ("blocked", ps.BLOCKED),
        ("missing", ps.BLOCKED),
    ],
)
def test_card_must_merge_before_done(tmp_path, card, expected):
    plan = plan_with(tmp_path, cards=["c1"])
    (tmp_path / "a.py").write_text("def test_x(): ...", encoding="utf-8")
    result = ps.evaluate(plan, tmp_path, TODAY, card_state=lambda _: card)
    assert result[0].milestones[0].status == expected


def test_cancelled_card_does_not_count(tmp_path):
    plan = plan_with(tmp_path, cards=["c1"])
    result = ps.evaluate(plan, tmp_path, TODAY, card_state=lambda _: "cancelled")
    assert result[0].milestones[0].status == ps.TODO
    assert [m.id for _, m in ps.next_up(result)] == ["A.1"]


def test_dependency_gates_next_and_opens_when_done(tmp_path):
    plan = plan_with(tmp_path)
    blocked = ps.evaluate(plan, tmp_path, TODAY)
    assert not blocked[1].ready and blocked[1].waiting_on == ["A.1"]
    assert [m.id for _, m in ps.next_up(blocked)] == ["A.1"]
    (tmp_path / "a.py").write_text("def test_x(): ...", encoding="utf-8")
    opened = ps.evaluate(plan, tmp_path, TODAY)
    assert [m.id for _, m in ps.next_up(opened)] == ["B.1"]
    assert "(B.1)" in ps.card_commands(opened)[0]


def test_late_only_after_wave_due_and_not_done(tmp_path):
    plan = plan_with(tmp_path)
    assert not ps.evaluate(plan, tmp_path, date(2026, 12, 24))[0].milestones[0].late
    assert ps.evaluate(plan, tmp_path, date(2026, 12, 25))[0].milestones[0].late


def test_kpi_reads_metrics_file(tmp_path):
    plan = plan_with(tmp_path)
    assert ps.evaluate(plan, tmp_path, TODAY)[0].kpis[0].met is None
    (tmp_path / "metrics.json").write_text('{"k": 92}', encoding="utf-8")
    assert ps.evaluate(plan, tmp_path, TODAY)[0].kpis[0].met is True
    assert ps.kpi_met(70, 60, lower_is_better=True) is False


def test_unknown_dependency_is_rejected(tmp_path):
    path = tmp_path / "plan.yaml"
    plan = plan_with(tmp_path)
    plan["initiatives"][1]["depends"] = ["Z"]
    path.write_text(yaml.safe_dump(plan, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ps.PlanError):
        ps.load_plan(path)


def main_tree_with(tmp_path, plan: dict, **files: str) -> ps.WorkTree:
    """شجرة تقوم مقام origin/main: الخطة في مسارها الحقيقي وملفات المجسّات بجانبها."""
    main = tmp_path / "main"
    (main / "docs").mkdir(parents=True)
    (main / ps.PLAN_PATH).write_text(yaml.safe_dump(plan, allow_unicode=True), encoding="utf-8")
    for name, text in files.items():
        (main / f"{name}.py").write_text(text, encoding="utf-8")
    return ps.WorkTree(main)


def row(doc, milestone: str) -> str:
    return next(
        line for line in doc.read_text(encoding="utf-8").splitlines() if line.startswith(f"| {milestone} |")
    )


def test_merge_changes_milestone_without_intervention(tmp_path):
    """شرط M0.2: حدث merged في الدفتر يقلب المعلَم «منجزًا» في الوثيقة باستدعاء المشغّل وحده."""
    tree = main_tree_with(tmp_path, plan_with(tmp_path, cards=["c1"]), a="def test_x(): ...")
    doc, state = tmp_path / "doc.md", {"c1": "pr_opened"}
    assert ps.refresh(tree, doc, TODAY, lambda c: state[c], local=tmp_path)
    assert f"| {ps.LABEL[ps.ACTIVE]} |" in row(doc, "A.1") and "c1: pr_opened" in row(doc, "A.1")
    state["c1"] = "merged"
    assert ps.refresh(tree, doc, TODAY, lambda c: state[c], local=tmp_path)
    assert f"| {ps.LABEL[ps.DONE]} |" in row(doc, "A.1") and "c1: merged" in row(doc, "A.1")


def test_refresh_writes_only_when_the_state_changes(tmp_path):
    """المشغّل يستدعيه كل خمس دقائق: لا كتابة لحالة لم تتغير ولا لتغيّر التاريخ وحده."""
    tree = main_tree_with(tmp_path, plan_with(tmp_path))
    doc = tmp_path / "doc.md"
    assert ps.refresh(tree, doc, TODAY, local=tmp_path)
    first = doc.read_text(encoding="utf-8")
    assert not ps.refresh(tree, doc, TODAY, local=tmp_path)
    assert not ps.refresh(tree, doc, date(2026, 12, 2), local=tmp_path)
    assert doc.read_text(encoding="utf-8") == first
    assert ps.refresh(tree, doc, date(2026, 12, 25), local=tmp_path), "تأخر المعلَم حالة جديدة"
    assert "، متأخر |" in row(doc, "A.1")


def test_refresh_reads_metrics_from_the_local_copy_not_main(tmp_path):
    """المؤشرات يكتبها plan_metrics على جهاز المالك كالدفتر، فلا تُطلب من main."""
    tree = main_tree_with(tmp_path, plan_with(tmp_path))
    local = tmp_path / "local"
    local.mkdir()
    (local / "metrics.json").write_text(json.dumps({"k": 92}), encoding="utf-8")
    doc = tmp_path / "doc.md"
    ps.refresh(tree, doc, TODAY, local=local)
    assert "92" in doc.read_text(encoding="utf-8")


def test_refresh_rejects_a_main_without_the_plan(tmp_path):
    with pytest.raises(ps.PlanError):
        ps.refresh(ps.WorkTree(tmp_path), tmp_path / "doc.md", TODAY, local=tmp_path)
    assert not (tmp_path / "doc.md").exists()


def test_git_tree_reads_the_ref_not_the_working_copy(tmp_path):
    """الجذر لا يُسحب: المجسّ يُقاس على المرجع المدموج لا على نسخة عمل متأخرة أو معدَّلة."""

    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True, check=True)

    git("init", "-q")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "a.py").write_text("def test_x(): ...", encoding="utf-8")
    git("add", "d/a.py")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "x")
    (tmp_path / "d" / "a.py").write_text("def test_y(): ...", encoding="utf-8")
    tree = ps.main_tree("HEAD", tmp_path)
    assert isinstance(tree, ps.GitTree)
    assert ps.probe_ok({"path": "d/a.py", "has": "def test_x"}, tree)
    assert not ps.probe_ok({"path": "d/b.py"}, tree)
    assert tree.read("d") is None, "المجلد ليس ملفًا"
    assert isinstance(ps.main_tree("refs/heads/no-such", tmp_path), ps.WorkTree)


def test_plan_doc_is_local_and_untracked():
    """الوثيقة تُقاس من دفتر محلي، فالمودَعة كانت تبقى لقطة قديمة وتعطّل git pull حين يكتبها المشغّل."""
    root = ps.ROOT
    doc = ps.DOC.relative_to(root).as_posix()
    assert doc in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    tracked = subprocess.run(["git", "ls-files", doc], cwd=root, capture_output=True, text=True, check=True)
    assert tracked.stdout.strip() == ""


def test_view_is_the_document_measurement(tmp_path):
    """صفحة «الخطة» في المنصة تُبنى من قياس الوثيقة نفسه، فلا تفترق أرقامهما."""
    tree = main_tree_with(tmp_path, plan_with(tmp_path, cards=["c1"]), a="def test_x(): ...")
    doc = tmp_path / "doc.md"
    ps.refresh(tree, doc, TODAY, lambda c: "pr_opened", local=tmp_path)
    view = ps.view(tree, TODAY, lambda c: "pr_opened", local=tmp_path)
    json.dumps(view)
    first = view["initiatives"][0]["milestones"][0]
    assert (first["status"], first["probes_ok"], first["probes_total"]) == (ps.ACTIVE, 1, 1)
    assert first["cards"] == [{"id": "c1", "state": "pr_opened"}]
    assert f"| {ps.LABEL[first['status']]} |" in row(doc, "A.1")
    counts = view["summary"]
    assert f"المعالم المنجزة: {counts['milestones_done']} من {counts['milestones_total']}" in doc.read_text(
        encoding="utf-8"
    )
    assert view["waves"] == [
        {"id": "W1", "title": "أولى", "due": "2026-12-24", "initiatives": ["A", "B"], "done": 0, "total": 2}
    ]
    assert view["initiatives"][1]["waiting_on"] == ["A.1"]
    assert view["next"] == [], "للمعلَم بطاقة حيّة، والتالي ينتظره"
