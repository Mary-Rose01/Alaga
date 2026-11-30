from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from apps.accounts.audit import log_action

from .forms import ProfileEditForm


@login_required
def profile_view(request):
    return render(request, 'user_profile/profile.html', {'user': request.user})


@login_required
def profile_edit_view(request):
    if request.method == 'POST':
        form = ProfileEditForm(request.POST, instance=request.user)
        if form.is_valid():
            user = form.save()
            log_action(request.user, 'profile.update', user, {'fields': form.changed_data})
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile')
        messages.error(request, 'Please correct the highlighted fields.')
    else:
        form = ProfileEditForm(instance=request.user)
    return render(request, 'user_profile/profile_edit.html', {'form': form, 'user': request.user})
