from accounts.models import Profile

from .models import FeatureToggle, SiteBanner

def feature_flags(request):
    flags = {ft.slug: ft.is_active for ft in FeatureToggle.objects.all()}
    return {"features": flags}

def admin_globals(request):
    active_banner = SiteBanner.objects.filter(is_active=True).order_by("-created_at", "-pk").first()
    profile = getattr(getattr(request, "user", None), "profile", None)
    return {
        "active_banner": active_banner,
        "planner_theme": profile.theme if profile else Profile.Theme.SYSTEM,
        "is_impersonating": getattr(request, "is_impersonating", False),
        "original_user": getattr(request, "original_user", None),
    }