
from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect


def authentication_required(message="You must be logged in to access this page."):
    def decorator(view_func):

        @wraps(view_func)
        def wrapper(request, *args, **kwargs):

            if not request.user.is_authenticated:
                messages.warning(request, message)

                return redirect(
                    f"/accounts/login/?next={request.get_full_path()}"
                )

            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
