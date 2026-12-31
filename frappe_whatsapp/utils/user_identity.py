"""Keep one WhatsApp Profile for each WhatsApp user.

Meta sends "from_user_id", the user's business-scoped user ID (BSUID), with
every incoming message. "from" (the phone number) is sent only when the phone
can be shared: a user with a WhatsApp username can hide it. A profile found by
"from" only would split one user into two profiles when their phone number
appears, disappears or changes.

The BSUID is the stable key: it is stored on the profile (user_id), and the
profile of a message is found:

1. by the BSUID,
2. else by a profile number that is the BSUID (a user first seen with a
   hidden phone number),
3. else by the phone number.

A new user's profile gets the phone number, or the BSUID when the phone
number is hidden.

When a user changes their phone number or BSUID, Meta sends a "system"
message (user_changed_number, user_changed_user_id). The profile and its
messages then move to the new number or BSUID, so the conversation continues
and replies reach the user.

See https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids
"""

import frappe

from frappe_whatsapp.utils import format_number, is_business_scoped_user_id

IDENTITY_CHANGE_TYPES = ("user_changed_number", "user_changed_user_id")


def get_sender_number(message):
	"""Return the number to store an incoming message under: the number of the sender's profile."""
	user_id = message.get("from_user_id")
	phone = format_number(message["from"]) if message.get("from") else None

	profile = find_profile(user_id, phone)
	if profile:
		return profile.number
	return phone or user_id


def remember_user_id(number, user_id):
	"""Store the BSUID on the profile of *number* when it has none yet."""
	if not (number and user_id):
		return

	frappe.db.set_value(
		"WhatsApp Profiles",
		{"number": number, "user_id": ("is", "not set")},
		"user_id",
		user_id,
		update_modified=False,
	)


def find_profile(user_id=None, phone=None):
	filters = []
	if user_id:
		filters += [{"user_id": user_id}, {"number": user_id}]
	if phone:
		filters.append({"number": phone})

	for profile_filters in filters:
		profile = frappe.db.get_value(
			"WhatsApp Profiles", profile_filters, ["name", "number", "user_id"], as_dict=True
		)
		if profile:
			return profile
	return None


def apply_identity_change(message):
	"""Move the profile of a user who changed their phone number or BSUID to the new identity.

	The new identity is in message["system"]: "user_id" (new BSUID),
	"previous_user_id" (old BSUID) and "wa_id" (new phone number, when it can
	be shared). "from" is the old phone number, when it can be shared.
	"""
	system = message.get("system") or {}
	if system.get("type") not in IDENTITY_CHANGE_TYPES:
		return

	new_user_id = system.get("user_id")
	new_phone = format_number(system["wa_id"]) if system.get("wa_id") else None
	old_phone = format_number(message["from"]) if message.get("from") else None

	profile = find_profile(system.get("previous_user_id"), old_phone)
	if not profile:
		return

	if new_phone:
		new_number = new_phone
	elif is_business_scoped_user_id(profile.number) and new_user_id:
		new_number = new_user_id
	else:
		new_number = profile.number

	if new_number != profile.number:
		move_profile(profile, new_number)

	if new_user_id:
		frappe.db.set_value("WhatsApp Profiles", profile.name, "user_id", new_user_id, update_modified=False)


def move_profile(profile, new_number):
	"""Give the profile and its messages the new number, so that they stay together."""
	if frappe.db.exists("WhatsApp Profiles", {"number": new_number, "name": ("!=", profile.name)}):
		frappe.log_error(
			title=f"WhatsApp number change: {new_number} already has a profile",
			message=f"WhatsApp Profile {profile.name} ({profile.number}) was not moved to {new_number}.",
		)
		return

	old_number = profile.number
	doc = frappe.get_doc("WhatsApp Profiles", profile.name)
	doc.number = new_number
	doc.save(ignore_permissions=True)

	for fieldname in ("from", "to"):
		frappe.db.set_value(
			"WhatsApp Message", {fieldname: old_number}, fieldname, new_number, update_modified=False
		)
	profile.number = new_number
