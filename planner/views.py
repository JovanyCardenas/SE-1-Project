from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from .forms import PersonalTaskForm
from .models import PersonalTask


@login_required
def task_list(request):
    return render(request, "planner/personal_list.html", {"tasks": PersonalTask.objects.filter(owner=request.user).select_related("course")})


@login_required
def task_detail(request, pk):
    task = get_object_or_404(PersonalTask.objects.select_related("course"), pk=pk, owner=request.user)
    return render(request, "planner/assignment_detail.html", {
        "item": task,
        "personal": True,
        "resources": task.resource_links.splitlines(),
    })


@login_required
@require_http_methods(["GET", "POST"])
def task_edit(request, pk=None):
    task = get_object_or_404(PersonalTask, pk=pk, owner=request.user) if pk else PersonalTask(owner=request.user)
    form = PersonalTaskForm(request.POST if request.method == "POST" else None, instance=task, user=request.user)
    if request.method == "POST" and form.is_valid():
        task = form.save()
        return redirect("planner:task_detail", pk=task.pk)
    return render(request, "planner/personal_form.html", {"form": form, "task": task})


@login_required
@require_http_methods(["GET", "POST"])
def task_delete(request, pk):
    task = get_object_or_404(PersonalTask, pk=pk, owner=request.user)
    if request.method == "POST":
        task.delete()
        return redirect("planner:task_list")
    return render(request, "planner/personal_delete.html", {"task": task})


@login_required
@require_POST
def task_completion(request, pk):
    task = get_object_or_404(PersonalTask, pk=pk, owner=request.user)
    action = request.POST.get("action")
    if action not in {"complete", "reopen"}:
        return HttpResponseBadRequest("Invalid completion action.")
    task.completed = action == "complete"
    task.save(update_fields=["completed"])
    destination = request.POST.get("return_to")
    if destination == "dashboard":
        return redirect("dashboard")
    if destination == "personal_list":
        return redirect("planner:task_list")
    return redirect("planner:task_detail", pk=task.pk)
