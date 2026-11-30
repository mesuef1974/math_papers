from django.contrib import admin
from django.db.models import Count

from .models import (
    ExampleObjective,
    ExerciseTemplate,
    LessonItem,
    LessonProfile,
    PedagogyNote,
    Standard,
    Term,
    UnitProfile,
    UnitProject,
    WorkedExample,
)


class LessonItemInline(admin.TabularInline):
    model = LessonItem
    extra = 0


class ExerciseTemplateInline(admin.TabularInline):
    model = ExerciseTemplate
    extra = 0


@admin.register(LessonProfile)
class LessonProfileAdmin(admin.ModelAdmin):
    list_display = ("lesson", "objective", "example_objective_count")
    list_select_related = ("lesson",)
    inlines = [LessonItemInline, ExerciseTemplateInline]

    def get_queryset(self, request):
        # العدّ في الاستعلام نفسه: لا استعلام لكل صف.
        return super().get_queryset(request).annotate(_example_objectives=Count("lesson__example_objectives"))

    @admin.display(description="أهداف الأمثلة", ordering="_example_objectives")
    def example_objective_count(self, obj) -> int:
        return obj._example_objectives


@admin.register(ExampleObjective)
class ExampleObjectiveAdmin(admin.ModelAdmin):
    """أهداف الأمثلة للقراءة: مصدرها `prep/unit-<n>.json` والمحمِّل يعيد كتابتها، فتعديل اللوحة يُمحى."""

    list_display = ("lesson", "example", "dok", "verb", "behavior", "condition", "criterion")
    list_filter = ("lesson__course", "dok")
    list_select_related = ("lesson",)
    search_fields = ("lesson__code", "behavior")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


admin.site.register([Standard, Term, WorkedExample, UnitProfile, UnitProject, PedagogyNote])
