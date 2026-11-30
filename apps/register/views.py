# apps/register/views.py
from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import render, redirect
from django.views.decorators.cache import cache_control

from .forms import CustomUserCreationForm


@cache_control(no_cache=True, must_revalidate=True, no_store=True)
def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.info(
                request,
                'Account created. You can view basic information now; full access '
                'starts once the Municipal Health Office approves your account.',
            )
            return redirect('home')
    else:
        form = CustomUserCreationForm()
    return render(request, 'register/register.html', {'form': form})
