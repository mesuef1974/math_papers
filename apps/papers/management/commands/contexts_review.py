"""ملف مراجعة صياغة قوالب السياق (M8.2): يكتب Word لدروس مختارة ويطبع اسم كل قالب وبصمته وحالته.

البصمة المطبوعة هي ما يُكتب في `context_approvals.APPROVALS` بعد اعتماد المالك صياغة القالب كما رآها في الملف.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.papers.domain.contexts import CONTEXTS, is_approved, wording_digest
from apps.papers.word.contexts_review import review_document


class Command(BaseCommand):
    help = "ملف مراجعة Word لقوالب السياق في الدروس المذكورة (أو كلها)، وطباعة بصمة كل قالب"

    def add_arguments(self, parser):
        parser.add_argument("--out", required=True, help="مسار ملف Word")
        parser.add_argument("--lessons", nargs="*", default=[], help="رموز الدروس؛ بلا رمز كل القوالب")
        parser.add_argument("--batch", default="كل القوالب", help="اسم الدفعة في عنوان الملف")

    def handle(self, *args, **options):
        lessons = set(options["lessons"])
        unknown = lessons - {context.lesson for context in CONTEXTS.values()}
        if unknown:
            raise CommandError(f"لا قالب في الدروس: {' '.join(sorted(unknown))}")
        chosen = [
            context
            for context in sorted(
                CONTEXTS.values(), key=lambda c: ([int(p) for p in c.lesson.split(".")], c.name)
            )
            if not lessons or context.lesson in lessons
        ]
        out = Path(options["out"])
        out.write_bytes(review_document(chosen, options["batch"]))
        for context in chosen:
            status = "معتمد" if is_approved(context) else "مسودة"
            self.stdout.write(f"{context.lesson}\t{context.name}\t{wording_digest(context)}\t{status}")
        self.stdout.write(f"{len(chosen)} قالبًا في {out}")
