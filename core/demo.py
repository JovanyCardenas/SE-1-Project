from datetime import timedelta
from secrets import token_hex

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from planner.models import PersonalTask

from .models import DemoAccount


DEMO_USERNAME = "demo"


class DemoAccountError(ValueError):
    pass


@transaction.atomic
def create_demo_account():
    user, created = get_user_model().objects.select_for_update().get_or_create(
        username=DEMO_USERNAME,
        defaults={"first_name": "Demo Student", "password": make_password(None)},
    )
    if not created:
        if not DemoAccount.objects.filter(user=user).exists() or user.is_staff or user.is_superuser:
            raise DemoAccountError("The demo username belongs to an existing account.")
        return False

    set_demo_password(DemoAccount.objects.create(user=user), user)
    today = timezone.localdate()
    PersonalTask.objects.bulk_create([
        PersonalTask(owner=user, title=title, due_date=today + timedelta(days=offset))
        for title, offset in (
            ("Review lecture notes", 0),
            ("Submit practice assignment", 2),
            ("Prepare for midterm", 6),
            ("Draft final project outline", 12),
        )
    ])
    return True


def demo_password(account):
    if account and account.password_token:
        return salted_hmac(
            "core.demo.login", account.password_token, algorithm="sha256",
        ).hexdigest()[:24]
    return ""


def set_demo_password(account, user):
    account.password_token = token_hex(32)
    user.set_password(demo_password(account))
    user.save(update_fields=["password"])
    account.save(update_fields=["password_token"])


@transaction.atomic
def reset_demo_password():
    user = get_user_model().objects.select_for_update().filter(
        username=DEMO_USERNAME, is_active=True, is_staff=False, is_superuser=False,
    ).first()
    account = DemoAccount.objects.filter(user=user).first() if user else None
    if account is None:
        return False
    set_demo_password(account, user)
    return True


def find_demo_account(accounts):
    return accounts.filter(
        user__username=DEMO_USERNAME, user__is_staff=False, user__is_superuser=False,
    ).first()


@transaction.atomic
def delete_demo_account():
    user = get_user_model().objects.select_for_update().filter(username=DEMO_USERNAME).first()
    if user is None or user.is_staff or user.is_superuser or not DemoAccount.objects.filter(user=user).exists():
        return False
    user.delete()
    return True
