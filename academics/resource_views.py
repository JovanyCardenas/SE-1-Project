from pathlib import PurePosixPath

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Value
from django.db.models.functions import Replace, Upper
from django.http import FileResponse, Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from core.models import DemoAccount, FeatureToggle

from .forms import StudentResourceForm

from .models import CourseResource, CourseResourceBookmark, CourseResourceFolder


def require_resource_hub():
    if not FeatureToggle.objects.filter(slug=FeatureToggle.RESOURCE_HUB, is_active=True).exists():
        raise Http404("Course resources are unavailable.")


def can_post_resource(request):
    return (
        request.user.is_authenticated
        and not request.session.get("_impersonator_id")
        and not DemoAccount.objects.filter(user=request.user).exists()
        and request.user.courseenrollment_set.exists()
    )


@require_safe
def resource_list(request):
    require_resource_hub()
    search = request.GET.get("q", "").strip()[:100]
    folders = CourseResourceFolder.objects.filter(is_published=True)
    result_page = None
    if search:
        code = "".join(search.split())
        folders = folders.alias(compact_code=Replace("code", Value(" "), Value(""))).filter(
            Q(compact_code__icontains=code) | Q(name__icontains=search),
        )
        items = CourseResource.objects.filter(is_published=True, folder__is_published=True).alias(
            compact_code=Replace("folder__code", Value(" "), Value("")),
        ).filter(
            Q(title__icontains=search) | Q(description__icontains=search)
            | Q(author__username__icontains=search) | Q(compact_code__icontains=code)
            | Q(folder__name__icontains=search),
        ).select_related("folder", "author")
        result_page = Paginator(items, 24).get_page(request.GET.get("page"))
    folders = folders.annotate(resource_count=Count("resources", filter=Q(resources__is_published=True)))
    return render(request, "pages/resources.html", {
        "folders": folders, "search": search, "result_page": result_page,
        "can_post_resource": can_post_resource(request),
    })


@never_cache
@require_safe
def resource_folder(request, pk):
    require_resource_hub()
    folder = get_object_or_404(CourseResourceFolder, pk=pk, is_published=True)
    resources = folder.resources.filter(is_published=True).select_related("author")
    if request.user.is_authenticated:
        resources = resources.annotate(is_bookmarked=Exists(CourseResourceBookmark.objects.filter(
            user=request.user, resource_id=OuterRef("pk"),
        )))
    return render(request, "academics/resource_folder.html", {
        "folder": folder, "resources": resources,
        "can_post_resource": can_post_resource(request),
    })


@login_required
@require_http_methods(["GET", "POST"])
def resource_create(request):
    require_resource_hub()
    if request.session.get("_impersonator_id") or DemoAccount.objects.filter(user=request.user).exists():
        raise PermissionDenied
    form = StudentResourceForm(
        request.POST if request.method == "POST" else None, request.FILES, user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        course = form.cleaned_data["course"]
        compact_code = "".join(course.code.upper().split())
        with transaction.atomic():
            folder = CourseResourceFolder.objects.select_for_update().alias(
                compact_code=Upper(Replace("code", Value(" "), Value(""))),
            ).filter(compact_code=compact_code).order_by("pk").first()
            if folder is None:
                folder, _ = CourseResourceFolder.objects.get_or_create(
                    code=compact_code, defaults={"name": course.name, "is_published": True},
                )
            if folder.is_published:
                item = form.save(commit=False)
                item.folder = folder
                item.author = request.user
                item.is_published = True
                item.save()
                return redirect(f"{reverse('resource_folder', args=[folder.pk])}#resource-{item.pk}")
            form.add_error("course", "Posting is unavailable while this course folder is unpublished.")
    return render(request, "academics/resource_form.html", {
        "form": form, "has_courses": form.fields["course"].queryset.exists(),
    })


@login_required
@never_cache
@require_safe
def resource_bookmarks(request):
    require_resource_hub()
    bookmarks = Paginator(CourseResourceBookmark.visible_for(request.user), 24)
    return render(request, "academics/resource_bookmarks.html", {
        "bookmarks": bookmarks.get_page(request.GET.get("page")),
    })


@login_required
@require_POST
def resource_bookmark(request, folder_pk, pk):
    require_resource_hub()
    resource = get_object_or_404(
        CourseResource, pk=pk, folder_id=folder_pk, is_published=True, folder__is_published=True,
    )
    action = request.POST.get("action")
    if action == "save":
        CourseResourceBookmark.objects.get_or_create(user=request.user, resource=resource)
    elif action == "remove":
        CourseResourceBookmark.objects.filter(user=request.user, resource=resource).delete()
    else:
        return HttpResponseBadRequest("Invalid bookmark action.")
    if request.POST.get("return_to") == "bookmarks":
        return redirect("resource_bookmarks")
    return redirect(f"{reverse('resource_folder', args=[folder_pk])}#resource-{pk}")


@never_cache
@require_safe
def resource_download(request, folder_pk, pk):
    require_resource_hub()
    item = get_object_or_404(
        CourseResource.objects.exclude(file=""),
        pk=pk, folder_id=folder_pk, is_published=True, folder__is_published=True,
    )
    try:
        stream = item.file.open("rb")
    except FileNotFoundError as exc:
        raise Http404("The resource file is unavailable.") from exc
    response = FileResponse(
        stream, as_attachment=True, filename=PurePosixPath(item.file.name).name,
        content_type="application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response
