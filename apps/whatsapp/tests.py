import hashlib
import hmac
import json
from datetime import timedelta
from unittest import mock

import requests
from django.test import override_settings
from django.urls import reverse

from apps.core.testing import GymTestCase
from apps.core.utils import today
from apps.membership import services as membership

from . import services
from .models import MessageLog


def reply(status=200, body=None):
    response = mock.Mock(ok=status < 400, status_code=status)
    response.json.return_value = body if body is not None else {"messages": [{"id": "wamid.1"}]}
    return response


@override_settings(WHATSAPP_ACCESS_TOKEN="t", WHATSAPP_PHONE_NUMBER_ID="1", WHATSAPP_APP_SECRET="s")
class WhatsAppTests(GymTestCase):
    def test_welcome_and_payment_confirmation_payload(self):
        from apps.members.services import register_member
        from apps.members.forms import MemberForm

        form = MemberForm({"full_name": "Asha", "mobile": "9876500000", "joining_date": today(), "status": "active",
                           "whatsapp_opt_in": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        register_member(form, {"plan": self.plan, "start_date": today(), "amount_paid": 1000, "method": "cash"},
                        self.admin)
        self.assertEqual(set(MessageLog.objects.values_list("kind", flat=True)), {"welcome", "payment"})
        with mock.patch("requests.post", return_value=reply()) as post:
            self.assertEqual(services.process_queue(), 2)
        payloads = {c.kwargs["json"]["template"]["name"]: c.kwargs["json"] for c in post.call_args_list}
        sent = payloads["gym_welcome"]
        self.assertEqual((sent["to"], sent["type"], sent["template"]["name"]), ("919876500000", "template", "gym_welcome"))

    def test_expiry_reminder_exactly_two_days_before_and_only_once(self):
        due = self.make_member("Due", subscribe=False)
        for member, offset in [(due, 2), (self.make_member("Later", subscribe=False), 3),
                               (self.make_member("Sooner", subscribe=False), 1)]:
            sub = membership.create_subscription(member, self.plan, today())
            sub.end_date = today() + timedelta(days=offset)
            sub.save()
        services.queue_daily_reminders()
        services.queue_daily_reminders()
        reminders = MessageLog.objects.filter(kind="expiry")
        self.assertEqual([m.member for m in reminders], [due])
        self.assertIn("is going to expire on", reminders[0].preview)
        self.assertIn("₹1,000", reminders[0].preview)

    def test_renewed_member_gets_no_reminder(self):
        member = self.make_member()
        sub = member.subscriptions.get()
        sub.end_date = today() + timedelta(days=2)
        sub.save()
        services.queue_daily_reminders()
        membership.renew(member, self.admin, plan=self.plan, start_date=membership.next_start_for(member))
        with mock.patch("requests.post", return_value=reply()):
            services.process_queue()
        self.assertEqual(MessageLog.objects.get(kind="expiry").status, "skipped")

    def test_failure_retry_and_manual_retry(self):
        self.make_member()
        log = services.queue(self.make_member("B"), "welcome", ["a", "b", "c", "d", "e"], "k1")
        with mock.patch("requests.post", side_effect=requests.ConnectionError):
            services.process_queue()
        log.refresh_from_db()
        self.assertEqual((log.status, log.attempts), ("queued", 1))
        log.scheduled_at = log.created_at
        log.save()
        with mock.patch("requests.post", return_value=reply(400, {"error": {"message": "Template not approved"}})):
            services.process_queue()
        log.refresh_from_db()
        self.assertEqual((log.status, log.error), ("failed", "Template not approved"))
        self.assertTrue(services.retry(log))

    def test_ambiguous_timeout_is_not_resent_automatically(self):
        log = services.queue(self.make_member(subscribe=False), "welcome", list("abcde"), "k2")
        with mock.patch("requests.post", side_effect=requests.ReadTimeout):
            services.process_queue()
        log.refresh_from_db()
        self.assertEqual(log.status, "failed")

    def test_opt_out_and_disable(self):
        member = self.make_member(subscribe=False)
        member.whatsapp_opt_in = False
        self.assertIsNone(services.queue(member, "welcome", [], "k3"))

    def test_signed_webhook_updates_delivery_status(self):
        log = services.queue(self.make_member(subscribe=False), "welcome", list("abcde"), "k4")
        log.status, log.wa_message_id = "sent", "wamid.9"
        log.save()
        body = json.dumps({"entry": [{"changes": [{"value": {"statuses": [{"id": "wamid.9", "status": "read"}]}}]}]})
        url = reverse("whatsapp_webhook")
        self.assertEqual(self.client.post(url, body, content_type="application/json").status_code, 403)
        signature = "sha256=" + hmac.new(b"s", body.encode(), hashlib.sha256).hexdigest()
        response = self.client.post(url, body, content_type="application/json",
                                    headers={"X-Hub-Signature-256": signature})
        self.assertEqual(response.status_code, 200)
        log.refresh_from_db()
        self.assertEqual(log.status, "read")

    def test_stale_backlog_is_not_sent(self):
        log = services.queue(self.make_member(subscribe=False), "welcome", list("abcde"), "old")
        old = log.created_at - timedelta(days=5)
        MessageLog.objects.filter(pk=log.pk).update(created_at=old, scheduled_at=old)
        with mock.patch("requests.post") as post:
            services.process_queue()
        post.assert_not_called()
        self.assertEqual(MessageLog.objects.get(pk=log.pk).status, "skipped")
