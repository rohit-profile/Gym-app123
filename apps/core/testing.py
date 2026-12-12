"""Shared test fixtures."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from apps.core.utils import today
from apps.members.models import Member
from apps.membership.models import Plan
from apps.membership.services import create_subscription, ensure_default_plans
from apps.staff.models import Staff
from apps.whatsapp.services import ensure_templates


class GymTestCase(TestCase):
    def setUp(self):
        cache.clear()
        ensure_default_plans()
        ensure_templates()
        self.plan = Plan.objects.get(name="1 Month")
        self.plan.fee = Decimal("1000")
        self.plan.save()
        self.admin = User.objects.create_superuser("owner", "o@example.com", "Str0ng-pass!")
        self._mobile = 9000000000

    def make_member(self, name="Rahul Sharma", subscribe=True, start=None, **sub):
        self._mobile += 1
        member = Member.objects.create(full_name=name, mobile=str(self._mobile), joining_date=today())
        if subscribe:
            create_subscription(member, self.plan, start or today(), actor=self.admin, **sub)
        return member

    def make_staff(self, role):
        self._mobile += 1
        user = User.objects.create_user(f"u_{role}", password="Str0ng-pass!")
        Staff.objects.create(user=user, name=role, mobile=str(self._mobile), role=role, joining_date=today())
        return user
