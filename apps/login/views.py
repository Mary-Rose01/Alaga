from django.contrib.auth.views import LoginView
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control


@method_decorator(
    cache_control(no_cache=True, must_revalidate=True, no_store=True),
    name='dispatch',
)
class AlagaLoginView(LoginView):
    template_name = 'login/login.html'
    redirect_authenticated_user = True
