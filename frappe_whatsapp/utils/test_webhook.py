# Copyright (c) 2025, Shridhar Patil and Contributors
# See license.txt

import json
from unittest.mock import patch, MagicMock, PropertyMock

import frappe
from frappe_whatsapp.testing import IntegrationTestCase

from frappe_whatsapp.utils.webhook import (
    update_message_status,
    update_status,
    update_template_status,
)


class TestWebhookHelpers(IntegrationTestCase):
    """Tests for webhook helper functions."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._ensure_test_account()

    @classmethod
    def _ensure_test_account(cls):
        if not frappe.db.exists("WhatsApp Account", "Test WA Webhook Account"):
            account = frappe.get_doc({
                "doctype": "WhatsApp Account",
                "account_name": "Test WA Webhook Account",
                "status": "Active",
                "url": "https://graph.facebook.com",
                "version": "v17.0",
                "phone_id": "webhook_test_phone_id",
                "business_id": "webhook_test_business_id",
                "app_id": "webhook_test_app_id",
                "webhook_verify_token": "webhook_test_verify_token",
                "is_default_incoming": 1,
                "is_default_outgoing": 1,
            })
            account.insert(ignore_permissions=True)
            from frappe.utils.password import set_encrypted_password
            set_encrypted_password("WhatsApp Account", account.name, "test_webhook_token", "token")
            frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

    def setUp(self):
        # Set password within each test's transaction scope
        from frappe.utils.password import set_encrypted_password
        set_encrypted_password("WhatsApp Account", "Test WA Webhook Account", "test_webhook_token", "token")

    def tearDown(self):
        for name in frappe.get_all("WhatsApp Message", filters={"message_id": ["like", "wamid.webhook_%"]}, pluck="name"):
            frappe.delete_doc("WhatsApp Message", name, force=True)
        for name in frappe.get_all("WhatsApp Notification Log", filters={"template": "Webhook"}, pluck="name"):
            frappe.delete_doc("WhatsApp Notification Log", name, force=True)
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

    def test_update_status_template_status(self):
        """Test update_status routes to template status update."""
        data = {
            "field": "message_template_status_update",
            "value": {
                "event": "APPROVED",
                "message_template_id": "999999",
            }
        }
        # Should not raise
        update_status(data)

    def test_update_message_status(self):
        """Test update_message_status updates WhatsApp Message status."""
        # Create a message first
        msg = frappe.get_doc({
            "doctype": "WhatsApp Message",
            "type": "Outgoing",
            "to": "919900112233",
            "message": "Status test",
            "message_id": "wamid.webhook_status_test",
            "content_type": "text",
            "whatsapp_account": "Test WA Webhook Account",
        })
        msg.flags.ignore_validate = True
        msg.db_insert()
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

        data = {
            "statuses": [{
                "id": "wamid.webhook_status_test",
                "status": "delivered",
                "conversation": {"id": "conv_123"}
            }]
        }
        update_message_status(data)

        msg.reload()
        self.assertEqual(msg.status, "delivered")
        self.assertEqual(msg.conversation_id, "conv_123")

    def test_update_message_status_without_conversation(self):
        """Test update_message_status when no conversation ID."""
        msg = frappe.get_doc({
            "doctype": "WhatsApp Message",
            "type": "Outgoing",
            "to": "919900112234",
            "message": "No conv test",
            "message_id": "wamid.webhook_no_conv",
            "content_type": "text",
            "whatsapp_account": "Test WA Webhook Account",
        })
        msg.flags.ignore_validate = True
        msg.db_insert()
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

        data = {
            "statuses": [{
                "id": "wamid.webhook_no_conv",
                "status": "sent",
            }]
        }
        update_message_status(data)

        msg.reload()
        self.assertEqual(msg.status, "sent")

    def test_update_template_status(self):
        """Test update_template_status updates template status via SQL."""
        # Create a template directly
        template_name = "test_webhook_tmpl-en"
        if not frappe.db.exists("WhatsApp Templates", template_name):
            doc = frappe.get_doc({
                "doctype": "WhatsApp Templates",
                "template_name": "test_webhook_tmpl",
                "actual_name": "test_webhook_tmpl",
                "template": "Webhook test template",
                "category": "TRANSACTIONAL",
                "language": frappe.db.get_value("Language", {"language_code": "en"}) or "en",
                "language_code": "en",
                "whatsapp_account": "Test WA Webhook Account",
                "status": "PENDING",
                "id": "webhook_tmpl_id_123",
            })
            doc.db_insert()
            frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

        data = {
            "event": "APPROVED",
            "message_template_id": "webhook_tmpl_id_123",
        }
        update_template_status(data)

        status = frappe.db.get_value("WhatsApp Templates", {"id": "webhook_tmpl_id_123"}, "status")
        self.assertEqual(status, "APPROVED")


class TestWebhookEndpoint(IntegrationTestCase):
    """Tests for the webhook endpoint."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not frappe.db.exists("WhatsApp Account", "Test WA Webhook EP Account"):
            account = frappe.get_doc({
                "doctype": "WhatsApp Account",
                "account_name": "Test WA Webhook EP Account",
                "status": "Active",
                "url": "https://graph.facebook.com",
                "version": "v17.0",
                "phone_id": "webhook_ep_phone_id",
                "business_id": "webhook_ep_business_id",
                "app_id": "webhook_ep_app_id",
                "webhook_verify_token": "Test WA Webhook EP Account",
                "is_default_incoming": 1,
                "is_default_outgoing": 1,
            })
            account.insert(ignore_permissions=True)
            from frappe.utils.password import set_encrypted_password
            set_encrypted_password("WhatsApp Account", account.name, "ep_token", "token")
            frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

    def setUp(self):
        # Set password within each test's transaction scope
        from frappe.utils.password import set_encrypted_password
        set_encrypted_password("WhatsApp Account", "Test WA Webhook EP Account", "ep_token", "token")
        # Clear ALL defaults then set ours (db.set_value bypasses on_update hooks)
        frappe.db.sql("UPDATE `tabWhatsApp Account` SET is_default_outgoing=0, is_default_incoming=0")
        frappe.db.set_value("WhatsApp Account", "Test WA Webhook EP Account", {
            "is_default_outgoing": 1,
            "is_default_incoming": 1,
        })

    def tearDown(self):
        for name in frappe.get_all("WhatsApp Message", filters={"message_id": ["like", "wamid.webhook_ep_%"]}, pluck="name"):
            frappe.delete_doc("WhatsApp Message", name, force=True)
        for name in frappe.get_all("WhatsApp Notification Log", filters={"template": "Webhook"}, pluck="name"):
            frappe.delete_doc("WhatsApp Notification Log", name, force=True)
        for name in frappe.get_all("WhatsApp Profiles", filters={"number": ["like", "9199%"]}, pluck="name"):
            frappe.delete_doc("WhatsApp Profiles", name, force=True)
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

    def _make_mock_request(self, method="GET"):
        """Create a mock request object."""
        mock_request = MagicMock()
        mock_request.method = method
        return mock_request

    def test_webhook_get_verification(self):
        """Test GET webhook verification."""
        mock_request = self._make_mock_request("GET")
        frappe.local.form_dict = frappe._dict({
            "hub.challenge": "test_challenge_123",
            "hub.verify_token": "Test WA Webhook EP Account",
            "hub.mode": "subscribe",
        })

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            response = webhook()
            self.assertEqual(response.status_code, 200)

    def test_webhook_get_wrong_token(self):
        """Test GET webhook with wrong verify token."""
        mock_request = self._make_mock_request("GET")
        frappe.local.form_dict = frappe._dict({
            "hub.challenge": "test_challenge",
            "hub.verify_token": "wrong_token",
        })

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            with self.assertRaises(frappe.ValidationError):
                webhook()

    def test_webhook_post_text_message(self):
        """Test POST webhook with incoming text message."""
        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{"profile": {"name": "Test Sender"}}],
                        "messages": [{
                            "from": "919900112288",
                            "id": "wamid.webhook_ep_text_1",
                            "type": "text",
                            "text": {"body": "Hello from webhook test"},
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        self.assertTrue(
            frappe.db.exists("WhatsApp Message", {"message_id": "wamid.webhook_ep_text_1"})
        )
        msg = frappe.get_doc("WhatsApp Message", {"message_id": "wamid.webhook_ep_text_1"})
        self.assertEqual(msg.type, "Incoming")
        self.assertEqual(msg.message, "Hello from webhook test")
        self.assertEqual(msg.content_type, "text")

    def test_webhook_post_message_with_hidden_phone_number(self):
        """Test POST webhook with a message from a user who hides their phone number.

        Meta then leaves out "from" and sends only "from_user_id" (the
        business-scoped user ID), which takes the place of the phone number.
        """
        user_id = "IN.9199webhookbsuid1"
        self.addCleanup(self._delete_profile, user_id)
        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{
                            "profile": {"name": "Username User", "username": "username_user"},
                            "user_id": user_id,
                        }],
                        "messages": [{
                            "from_user_id": user_id,
                            "id": "wamid.webhook_ep_bsuid_1",
                            "type": "text",
                            "text": {"body": "Hello without a phone number"},
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        msg = frappe.get_doc("WhatsApp Message", {"message_id": "wamid.webhook_ep_bsuid_1"})
        self.assertEqual(msg.type, "Incoming")
        self.assertEqual(msg.get("from"), user_id)
        self.assertEqual(msg.message, "Hello without a phone number")
        self.assertTrue(frappe.db.exists("WhatsApp Profiles", {"number": user_id}))

    def _post_messages(self, *messages):
        """POST the messages to the webhook, as Meta sends them."""
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{"profile": {"name": "Identity Test"}}],
                        "messages": list(messages),
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)
        with patch("frappe_whatsapp.utils.webhook.frappe.request", self._make_mock_request("POST")):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

    def _text_message(self, message_id, phone=None, user_id=None):
        message = {"id": message_id, "type": "text", "text": {"body": "Identity test"}}
        if phone:
            message["from"] = phone
        if user_id:
            message["from_user_id"] = user_id
        return message

    def _message_sender(self, message_id):
        return frappe.db.get_value("WhatsApp Message", {"message_id": message_id}, "from")

    def _profiles(self, *numbers):
        return frappe.get_all(
            "WhatsApp Profiles",
            or_filters=[["number", "in", numbers], ["user_id", "in", numbers]],
            fields=["number", "user_id"],
        )

    def test_webhook_hidden_then_shared_phone_number_keeps_profile(self):
        """A user first seen with a hidden phone number keeps their profile when the phone is shared."""
        user_id, phone = "IN.9199identity1", "919900112401"
        self.addCleanup(self._delete_profile, user_id)
        self.addCleanup(self._delete_profile, phone)

        self._post_messages(self._text_message("wamid.webhook_ep_identity_1a", user_id=user_id))
        self._post_messages(self._text_message("wamid.webhook_ep_identity_1b", phone=phone, user_id=user_id))

        self.assertEqual(self._message_sender("wamid.webhook_ep_identity_1b"), user_id)
        self.assertEqual(self._profiles(user_id, phone), [{"number": user_id, "user_id": user_id}])

    def test_webhook_shared_then_hidden_phone_number_keeps_profile(self):
        """A user first seen with their phone number keeps their profile when they hide it."""
        user_id, phone = "IN.9199identity2", "919900112402"
        self.addCleanup(self._delete_profile, user_id)
        self.addCleanup(self._delete_profile, phone)

        self._post_messages(self._text_message("wamid.webhook_ep_identity_2a", phone=phone, user_id=user_id))
        self._post_messages(self._text_message("wamid.webhook_ep_identity_2b", user_id=user_id))

        self.assertEqual(self._message_sender("wamid.webhook_ep_identity_2b"), phone)
        self.assertEqual(self._profiles(user_id, phone), [{"number": phone, "user_id": user_id}])

    def test_webhook_user_changed_user_id_moves_profile(self):
        """A user_changed_user_id system message moves the profile and its messages to the new user ID."""
        old_user_id, new_user_id = "IN.9199identity3", "IN.9199identity3new"
        self.addCleanup(self._delete_profile, old_user_id)
        self.addCleanup(self._delete_profile, new_user_id)

        self._post_messages(self._text_message("wamid.webhook_ep_identity_3a", user_id=old_user_id))
        self._post_messages({
            "id": "wamid.webhook_ep_identity_3b",
            "type": "system",
            "system": {
                "body": f"User changed from {old_user_id} to {new_user_id}",
                "user_id": new_user_id,
                "previous_user_id": old_user_id,
                "type": "user_changed_user_id",
            },
        })

        self.assertEqual(self._profiles(old_user_id, new_user_id), [{"number": new_user_id, "user_id": new_user_id}])
        self.assertEqual(self._message_sender("wamid.webhook_ep_identity_3a"), new_user_id)
        self.assertFalse(frappe.db.exists("WhatsApp Message", {"message_id": "wamid.webhook_ep_identity_3b"}))

    def test_webhook_user_changed_number_moves_profile(self):
        """A user_changed_number system message moves the profile and its messages to the new number."""
        old_phone, new_phone = "919900112404", "919900112405"
        old_user_id, new_user_id = "IN.9199identity4", "IN.9199identity4new"
        self.addCleanup(self._delete_profile, old_phone)
        self.addCleanup(self._delete_profile, new_phone)

        self._post_messages(self._text_message("wamid.webhook_ep_identity_4a", phone=old_phone, user_id=old_user_id))
        self._post_messages({
            "from": old_phone,
            "id": "wamid.webhook_ep_identity_4b",
            "type": "system",
            "system": {
                "body": f"User changed from {old_phone} to {new_phone}",
                "wa_id": new_phone,
                "user_id": new_user_id,
                "previous_user_id": old_user_id,
                "type": "user_changed_number",
            },
        })

        self.assertEqual(self._profiles(old_phone, new_phone), [{"number": new_phone, "user_id": new_user_id}])
        self.assertEqual(self._message_sender("wamid.webhook_ep_identity_4a"), new_phone)

    def _delete_profile(self, number):
        for name in frappe.get_all("WhatsApp Profiles", filters={"number": number}, pluck="name"):
            frappe.delete_doc("WhatsApp Profiles", name, force=True)
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

    def test_webhook_post_reaction_message(self):
        """Test POST webhook with reaction message."""
        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{"profile": {"name": "Reactor"}}],
                        "messages": [{
                            "from": "919900112289",
                            "id": "wamid.webhook_ep_reaction_1",
                            "type": "reaction",
                            "reaction": {
                                "emoji": "\U0001f44d",
                                "message_id": "wamid.original_reacted_to"
                            },
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        self.assertTrue(
            frappe.db.exists("WhatsApp Message", {"message_id": "wamid.webhook_ep_reaction_1"})
        )
        msg = frappe.get_doc("WhatsApp Message", {"message_id": "wamid.webhook_ep_reaction_1"})
        self.assertEqual(msg.content_type, "reaction")
        self.assertEqual(msg.message, "\U0001f44d")

    def test_webhook_post_button_message(self):
        """Test POST webhook with button reply message."""
        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{"profile": {"name": "Button User"}}],
                        "messages": [{
                            "from": "919900112290",
                            "id": "wamid.webhook_ep_button_1",
                            "type": "button",
                            "button": {"text": "Yes, confirm"},
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        msg = frappe.get_doc("WhatsApp Message", {"message_id": "wamid.webhook_ep_button_1"})
        self.assertEqual(msg.content_type, "button")
        self.assertEqual(msg.message, "Yes, confirm")

    def test_webhook_post_reply_message(self):
        """Test POST webhook with reply context."""
        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{"profile": {"name": "Reply User"}}],
                        "messages": [{
                            "from": "919900112291",
                            "id": "wamid.webhook_ep_reply_1",
                            "type": "text",
                            "text": {"body": "This is a reply"},
                            "context": {"id": "wamid.original_msg_replied_to"},
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        msg = frappe.get_doc("WhatsApp Message", {"message_id": "wamid.webhook_ep_reply_1"})
        self.assertEqual(msg.is_reply, 1)
        self.assertEqual(msg.reply_to_message_id, "wamid.original_msg_replied_to")

    def test_webhook_post_status_update(self):
        """Test POST webhook with status update (no messages)."""
        # Create a message to update
        msg = frappe.get_doc({
            "doctype": "WhatsApp Message",
            "type": "Outgoing",
            "to": "919900112292",
            "message": "Status update test",
            "message_id": "wamid.webhook_ep_status_1",
            "content_type": "text",
            "whatsapp_account": "Test WA Webhook EP Account",
        })
        msg.flags.ignore_validate = True
        msg.db_insert()
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "field": "messages",
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "statuses": [{
                            "id": "wamid.webhook_ep_status_1",
                            "status": "read",
                            "conversation": {"id": "conv_456"}
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        msg.reload()
        self.assertEqual(msg.status, "read")
        self.assertEqual(msg.conversation_id, "conv_456")

    def test_webhook_post_template_status_update(self):
        """Template status updates have no metadata.phone_number_id; the handler
        must still route them to update_status. Regression for PR #231."""
        template_id = "webhook_ep_tmpl_id_status"
        template_name = "ep_status_template-en"

        # Seed the template (or reset its status if a prior run left it APPROVED)
        if frappe.db.exists("WhatsApp Templates", template_name):
            frappe.db.set_value(
                "WhatsApp Templates", template_name, "status", "PENDING"
            )
        else:
            doc = frappe.get_doc({
                "doctype": "WhatsApp Templates",
                "template_name": "ep_status_template",
                "actual_name": "ep_status_template",
                "template": "Status webhook regression template",
                "category": "TRANSACTIONAL",
                "language": frappe.db.get_value("Language", {"language_code": "en"}) or "en",
                "language_code": "en",
                "whatsapp_account": "Test WA Webhook EP Account",
                "status": "PENDING",
                "id": template_id,
            })
            doc.db_insert()
        frappe.db.commit()  # nosemgrep: frappe-manual-commit -- test fixture must be visible to later queries

        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "field": "message_template_status_update",
                    "value": {
                        "event": "APPROVED",
                        "message_template_id": template_id,
                        "message_template_name": "ep_status_template",
                        "message_template_language": "en_US",
                        "reason": None,
                    },
                }],
            }],
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        status = frappe.db.get_value(
            "WhatsApp Templates", {"id": template_id}, "status"
        )
        self.assertEqual(status, "APPROVED")

    def test_webhook_creates_notification_log(self):
        """Test that webhook POST creates a notification log entry."""
        mock_request = self._make_mock_request("POST")
        payload = {
            "entry": [{
                "changes": [{
                    "value": {
                        "metadata": {"phone_number_id": "webhook_ep_phone_id"},
                        "contacts": [{"profile": {"name": "Log Test"}}],
                        "messages": [{
                            "from": "919900112293",
                            "id": "wamid.webhook_ep_log_1",
                            "type": "text",
                            "text": {"body": "Log test"},
                        }]
                    }
                }]
            }]
        }
        frappe.local.form_dict = frappe._dict(payload)

        with patch("frappe_whatsapp.utils.webhook.frappe.request", mock_request):
            from frappe_whatsapp.utils.webhook import webhook
            webhook()

        # Should have created a notification log
        logs = frappe.get_all("WhatsApp Notification Log", filters={"template": "Webhook"})
        self.assertTrue(len(logs) > 0)
