from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone

from apps.scheduling.models import Task, TaskComment
from apps.accounts.models import User
from apps.courses.models import Course
from apps.batches.models import Batch

@login_required
def tasks_list_view(request):
    user = request.user
    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    category_filter = request.GET.get('category', '')

    tasks_qs = Task.objects.all().select_related('assigned_to', 'created_by', 'course')

    # Non-admins see tasks assigned to them or created by them
    if not (user.is_superadmin or user.is_admin_or_staff):
        tasks_qs = tasks_qs.filter(assigned_to=user)

    if status_filter:
        tasks_qs = tasks_qs.filter(status=status_filter)
    if priority_filter:
        tasks_qs = tasks_qs.filter(priority=priority_filter)
    if category_filter:
        tasks_qs = tasks_qs.filter(category=category_filter)

    # Check for overdue tasks
    for t in tasks_qs:
        t.check_and_update_overdue()

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_task':
            title = request.POST.get('title')
            category = request.POST.get('category')
            priority = request.POST.get('priority', 'MEDIUM')
            due_date = request.POST.get('due_date')
            assigned_to_id = request.POST.get('assigned_to_id', user.id)
            course_id = request.POST.get('course_id')
            desc = request.POST.get('description', '')

            assigned_user = get_object_or_404(User, id=assigned_to_id)
            course = Course.objects.filter(id=course_id).first() if course_id else None

            Task.objects.create(
                title=title,
                description=desc,
                category=category,
                priority=priority,
                due_date=due_date,
                assigned_to=assigned_user,
                created_by=user,
                course=course,
                status=Task.Status.NOT_STARTED
            )
            messages.success(request, f"Task '{title}' assigned to {assigned_user.username} successfully.")
            return redirect('tasks_list')

        elif action == 'update_status':
            task_id = request.POST.get('task_id')
            new_status = request.POST.get('status')
            progress = int(request.POST.get('progress_percentage', '0'))
            task = get_object_or_404(Task, id=task_id)

            task.status = new_status
            task.progress_percentage = progress
            if new_status == Task.Status.COMPLETED:
                task.completed_at = timezone.now()
            task.save()
            messages.success(request, f"Task '{task.title}' updated to {task.get_status_display()}.")
            return redirect('tasks_list')

        elif action == 'add_comment':
            task_id = request.POST.get('task_id')
            comment_text = request.POST.get('comment')
            task = get_object_or_404(Task, id=task_id)
            TaskComment.objects.create(task=task, user=user, comment=comment_text)
            messages.success(request, "Comment posted.")
            return redirect('tasks_list')

    users = User.objects.filter(is_active=True)
    courses = Course.objects.all()

    context = {
        'active_menu': 'tasks',
        'tasks': tasks_qs,
        'users': users,
        'courses': courses,
        'categories': Task.Category.choices,
        'priorities': Task.Priority.choices,
        'statuses': Task.Status.choices,
        'selected_status': status_filter,
        'selected_priority': priority_filter,
        'selected_category': category_filter,
        'is_admin': user.is_superadmin or user.is_admin_or_staff,
    }
    return render(request, 'scheduling/tasks_list.html', context)
