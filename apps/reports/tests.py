from django.urls import reverse

from apps.core.exports import safe_cell
from apps.core.testing import GymTestCase

from .services import REPORTS


class ReportTests(GymTestCase):
    def test_every_report_in_every_format(self):
        self.make_member(amount_paid=500)
        self.client.force_login(self.admin)
        for slug in REPORTS:
            for kind in ["", "print", "pdf", "xlsx", "csv"]:
                url = f"{reverse('reports')}?report={slug}&format={kind}"
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_formula_injection_neutralised(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell(-5), -5)
