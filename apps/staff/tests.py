from django.urls import reverse

from apps.core.testing import GymTestCase
from apps.core.utils import today

from .models import Staff


class PermissionTests(GymTestCase):
    def test_role_matrix(self):
        pages = {"members": "mtr", "payments": "mr", "invoices": "mr", "expenses": "m", "reports": "m",
                 "settings": "m", "staff": "", "attendance": "mtr", "plans": "m", "whatsapp": "m", "sheets": "m"}
        for role, letter in [("manager", "m"), ("receptionist", "r"), ("trainer", "t")]:
            self.client.force_login(self.make_staff(role))
            for name, allowed in pages.items():
                expected = 200 if letter in allowed else 403
                self.assertEqual(self.client.get(reverse(name)).status_code, expected, f"{role} {name}")
        self.assertNotContains(self.client.get("/"), "Total revenue")

    def test_inactive_staff_locked_out_and_temp_password(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("staff"), {"name": "T", "mobile": "9888888888", "role": "trainer", "salary": 0,
                                            "joining_date": today(), "status": "active", "username": "tina",
                                            "password": "Str0ng-pass!"})
        staff = Staff.objects.get()
        self.assertEqual(staff.staff_id, "ST-0001")
        self.assertTrue(staff.user.flag.must_change_password)
        staff.status = "inactive"
        staff.save()
        self.client.force_login(staff.user)
        self.assertIn(self.client.get(reverse("attendance")).status_code, [302, 403])

    def test_anonymous_redirected_and_login_throttled(self):
        self.assertEqual(self.client.get(reverse("members")).status_code, 302)
        for _ in range(8):
            self.client.post("/login/", {"username": "owner", "password": "no"})
        self.assertEqual(self.client.post("/login/", {"username": "owner", "password": "no"}).status_code, 429)

    def test_secure_login(self):
        response = self.client.post("/login/", {"username": "owner", "password": "Str0ng-pass!"})
        self.assertRedirects(response, "/")

    def test_csrf_enforced(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(reverse("expenses"), {}).status_code, 403)

    def test_help_guide_for_staff_only(self):
        self.assertEqual(self.client.get(reverse("guide")).status_code, 302)
        self.client.force_login(self.make_staff("trainer"))
        self.assertContains(self.client.get(reverse("guide")), "Add a new member")
