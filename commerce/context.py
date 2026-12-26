from .services import active_premium

def premium_context(request):
    user=request.user
    premium=active_premium(user) if user.is_authenticated else False
    profile=None
    if user.is_authenticated:
        try:profile=user.profile
        except Exception:pass
    return {'hk_premium':premium,'hk_profile':profile}
