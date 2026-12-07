"""Fertilizer Application ticket (MOLFM27) on Material Request.

A Material Request whose items are in the Fertilizer item group (or a group
under it) is a fertilizer requisition. It must be a Material Issue for one
block, contain fertilizer only, and carry the ticket fields from the paper
form. The paper sign-offs are recorded on the request itself:

    Prepared by      who created the request
    Authorized by    the HOD who takes the workflow's Authorize action
    Issued by        who submitted the Stock Entry against it
    Collected by     supervisor confirms collection after issue
    Application date entered when the fertilizer has been applied

Technical authorization is a step in the site's Material Request workflow
(see fertilizer_workflow.py): fertilizer requests go Draft -> Pending HOD
Authorization -> Pending Approval -> Approved. Where a site's workflow has no
HOD step, the authorization requirement is not enforced.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime, nowdate

from upande_stores.blocks import PRODUCTION_UNIT, block_details, block_doctype


FERTILIZER_ROOT_GROUP = "Fertilizer"
REQUEST_TYPE = "Material Issue"
# Technical authorization is given by the head of the responsible department.
# When HR has ticked "Is HOD" on employees of that department (with a login),
# only they may authorize; until then any user with the HOD role may.
AUTHORIZE_ROLE = "HOD"
HOD_STATE = "Pending HOD Authorization"
AUTHORIZED_STATE = "Pending Approval"
COLLECT_ROLES = (
	"Production Supervisor",
	"SCP Production Supervisor",
	"Supervisor",
	"Production Manager",
	"Farm Manager",
	"System Manager",
)

# (fieldname, paper label) for each tick-box group on MOLFM27.
EQUIPMENT = (
	("production_fa_eq_graduated_container", "Graduated container"),
	("production_fa_eq_knapsack", "Knapsack"),
	("production_fa_eq_injector_pump", "Injector Pump"),
	("production_fa_eq_others", "Others"),
)
METHODS = (
	("production_fa_m_broadcasting", "Broadcasting"),
	("production_fa_m_drilling", "Drilling"),
	("production_fa_m_foliar", "Spraying (foliar)"),
	("production_fa_m_fertigation", "Fertigation"),
	("production_fa_m_banding", "Banding"),
)
APPLICATION_TYPES = (
	("production_fa_t_base_dressing", "Base dressing"),
	("production_fa_t_top_dressing", "Top dressing"),
	("production_fa_t_marking", "Marking"),
)
# Paper header fields the preparer must fill (Farm, Crop and App Week fill in on their own).
REQUIRED_HEADER = (
	("production_fa_location", _("Location")),
	("production_fa_crop_stage", _("Crop Stage")),
	("production_fa_operator", _("Operator")),
)
TICK_GROUPS = (
	(_("Equipment / Machinery Used"), EQUIPMENT),
	(_("Method of Application"), METHODS),
	(_("Type of Application"), APPLICATION_TYPES),
)


# ---------------------------------------------------------------- pure helpers


def app_week(transaction_date) -> int:
	"""ISO week number printed as 'App Week No' on the ticket."""
	return getdate(transaction_date).isocalendar()[1] if transaction_date else 0


def rate_per_ha(qty, area_ha) -> float:
	area = flt(area_ha)
	return round(flt(qty) / area, 3) if area > 0 else 0.0


def ticked(doc, group) -> list[str]:
	return [label for fieldname, label in group if cint(doc.get(fieldname))]


def ticket_errors(doc, row_groups, fertilizer_groups) -> list[str]:
	"""Rule check for a fertilizer request. `row_groups` is the item group of
	each items row, in order. Returns readable messages; empty means valid."""
	errors = []
	others = [i + 1 for i, g in enumerate(row_groups) if g not in fertilizer_groups]
	if others:
		errors.append(
			_("A fertilizer requisition can only hold fertilizer items. Move row(s) {0} to a separate Material Request.").format(
				", ".join(str(i) for i in others)
			)
		)
	if doc.get("material_request_type") != REQUEST_TYPE:
		errors.append(_("A fertilizer requisition must have Purpose set to {0}.").format(REQUEST_TYPE))
	if not doc.get("production_fa_block"):
		errors.append(_("Select the Block the fertilizer is for."))
	if not doc.get("production_fa_department"):
		errors.append(_("Select the Department responsible. Its HOD gives the technical authorization."))
	if flt(doc.get("production_fa_area_ha")) <= 0:
		errors.append(_("Area (ha) must be more than 0."))
	for fieldname, label in REQUIRED_HEADER:
		if not (doc.get(fieldname) or "").strip():
			errors.append(_("Fill in {0}.").format(label))
	for label, group in TICK_GROUPS:
		if not ticked(doc, group):
			errors.append(_("Tick at least one option under {0}.").format(label))
	if cint(doc.get("production_fa_eq_others")) and not (doc.get("production_fa_eq_others_detail") or "").strip():
		errors.append(_("Equipment 'Others' is ticked: say which equipment."))
	return errors


def authorizer_problem(user, user_roles, department, department_hods) -> str | None:
	"""Why `user` may not authorize a ticket for `department`, or None if they may.
	`department_hods` is the set of logins HR has marked as HOD of that department."""
	if department_hods:
		if user not in department_hods:
			return _("Only the HOD of {0} can authorize this requisition.").format(department)
		return None
	if AUTHORIZE_ROLE not in user_roles:
		return _("Only a user with the {0} role can authorize this requisition.").format(AUTHORIZE_ROLE)
	return None


def approver_problem(user, authorized_by) -> str | None:
	"""The person who authorized may not also approve the same requisition."""
	if not authorized_by:
		return None
	if user == authorized_by:
		return _("You gave the technical authorization for this requisition, so someone else in the stores must approve it.")
	return None


# ---------------------------------------------------------------- lookups


def department_hods(department) -> set[str]:
	"""Logins of active employees HR has marked 'Is HOD' in this department.
	Empty when the site has no such field or nobody is marked yet."""
	if not department or not frappe.get_meta("Employee").has_field("custom_is_hod"):
		return set()
	return set(
		frappe.get_all(
			"Employee",
			filters={"department": department, "custom_is_hod": 1, "status": "Active", "user_id": ["is", "set"]},
			pluck="user_id",
		)
	)


def fertilizer_groups() -> set[str]:
	"""The Fertilizer item group and every group under it (empty if the site has none)."""
	if not frappe.db.exists("Item Group", FERTILIZER_ROOT_GROUP):
		return set()
	from frappe.utils.nestedset import get_descendants_of

	return {FERTILIZER_ROOT_GROUP, *get_descendants_of("Item Group", FERTILIZER_ROOT_GROUP)}


def _row_groups(doc) -> list[str]:
	groups = []
	for row in doc.get("items") or []:
		if not row.item_group and row.item_code:
			row.item_group = frappe.db.get_value("Item", row.item_code, "item_group")
		groups.append(row.item_group)
	return groups


def is_fertilizer_request(doc, groups=None) -> bool:
	groups = fertilizer_groups() if groups is None else groups
	return bool(groups) and any(g in groups for g in _row_groups(doc))


def _has_any_role(roles) -> bool:
	return bool(set(roles) & set(frappe.get_roles()))


# ---------------------------------------------------------------- Material Request hooks


def material_request_validate(doc, method=None):
	groups = fertilizer_groups()
	is_fert = is_fertilizer_request(doc, groups)
	doc.production_is_fertilizer_request = 1 if is_fert else 0
	if not is_fert:
		return

	block = None
	if doc.production_fa_block:
		block = block_details(doc.production_fa_block)
		if not block:
			frappe.throw(_("Block {0} does not exist.").format(doc.production_fa_block))
		if block.is_group:
			frappe.throw(_("{0} is a group. Pick a single block.").format(doc.production_fa_block))
		# What the block knows overrides the form; what it does not know stays as typed.
		if block.farm:
			doc.production_fa_farm = block.farm
		if block.crop:
			doc.production_fa_crop = block.crop
		if flt(doc.production_fa_area_ha) <= 0 and block.area_ha:
			doc.production_fa_area_ha = block.area_ha

	errors = ticket_errors(doc, _row_groups(doc), groups)
	if errors:
		frappe.throw("<br>".join(errors), title=_("Fertilizer Application ticket incomplete"))

	doc.production_fa_app_week = app_week(doc.transaction_date)
	for row in doc.items:
		row.production_rate_per_ha = rate_per_ha(row.qty, doc.production_fa_area_ha)
		if block and block.cost_center:
			row.cost_center = block.cost_center
	if block and block.cost_center and doc.meta.has_field("custom_cost_center"):
		doc.custom_cost_center = block.cost_center

	if not doc.production_fa_prepared_by:
		doc.production_fa_prepared_by = doc.owner or frappe.session.user
		doc.production_fa_prepared_on = doc.creation or now_datetime()

	_record_hod_step(doc)


def _record_hod_step(doc):
	"""Fill 'Technical Authorization by' when the workflow moves the request out
	of the HOD step, and clear it if the request goes back to be redone."""
	before = doc.get_doc_before_save()
	old_state = before.get("workflow_state") if before else None
	new_state = doc.get("workflow_state")
	if old_state == new_state:
		return
	if old_state == HOD_STATE and new_state == AUTHORIZED_STATE:
		problem = authorizer_problem(
			frappe.session.user,
			set(frappe.get_roles()),
			doc.production_fa_department,
			department_hods(doc.production_fa_department),
		)
		if problem:
			frappe.throw(problem, frappe.PermissionError)
		doc.production_fa_authorized_by = frappe.session.user
		doc.production_fa_authorized_on = now_datetime()
	elif new_state in (HOD_STATE, "Draft", "Rejected"):
		doc.production_fa_authorized_by = None
		doc.production_fa_authorized_on = None


def hod_step_enabled() -> bool:
	"""True when the active Material Request workflow has the HOD step."""
	workflow = frappe.db.get_value("Workflow", {"document_type": "Material Request", "is_active": 1}, "name")
	return bool(workflow) and bool(
		frappe.db.exists("Workflow Transition", {"parent": workflow, "next_state": HOD_STATE})
	)


def material_request_before_submit(doc, method=None):
	if not cint(doc.production_is_fertilizer_request):
		return
	if not doc.production_fa_authorized_by:
		if not hod_step_enabled():
			return
		frappe.throw(
			_("This fertilizer requisition needs technical authorization from the HOD of {0} before the stores can approve it.").format(
				doc.production_fa_department or _("the responsible department")
			),
			title=_("Not authorized yet"),
		)
	problem = approver_problem(frappe.session.user, doc.production_fa_authorized_by)
	if problem:
		frappe.throw(problem, title=_("Approval needs a second person"))


# ---------------------------------------------------------------- Stock Entry hooks


def _fertilizer_requests(stock_entry) -> dict[str, frappe._dict]:
	names = {r.material_request for r in stock_entry.get("items") or [] if r.get("material_request")}
	if not names:
		return {}
	rows = frappe.get_all(
		"Material Request",
		filters={"name": ["in", list(names)], "production_is_fertilizer_request": 1},
		fields=["name", "production_fa_block", "production_fa_issued_by"],
	)
	return {r.name: r for r in rows}


def stock_entry_validate(doc, method=None):
	requests = _fertilizer_requests(doc)
	if not requests:
		return
	# upande_production's own column on Stock Entry rows; only filled when blocks are its Production Units.
	has_unit = block_doctype() == PRODUCTION_UNIT and frappe.get_meta("Stock Entry Detail").has_field("production_unit")
	for row in doc.items:
		mr = requests.get(row.get("material_request"))
		if not mr or not mr.production_fa_block:
			continue
		if has_unit:
			row.production_unit = mr.production_fa_block
		if not row.cost_center:
			block = block_details(mr.production_fa_block)
			if block and block.cost_center:
				row.cost_center = block.cost_center


def stock_entry_on_submit(doc, method=None):
	for mr in _fertilizer_requests(doc).values():
		if not mr.production_fa_issued_by:
			frappe.db.set_value(
				"Material Request",
				mr.name,
				{"production_fa_issued_by": frappe.session.user, "production_fa_issued_on": now_datetime()},
			)


def stock_entry_on_cancel(doc, method=None):
	for mr in _fertilizer_requests(doc).values():
		still_issued = frappe.db.sql(
			"""select 1 from `tabStock Entry Detail` d join `tabStock Entry` s on s.name = d.parent
			where d.material_request = %s and s.docstatus = 1 and s.name != %s limit 1""",
			(mr.name, doc.name),
		)
		if still_issued:
			continue
		if frappe.db.get_value("Material Request", mr.name, "production_fa_collected_by"):
			frappe.throw(
				_("{0} has already been collected by the supervisor, so its issue cannot be cancelled.").format(mr.name)
			)
		frappe.db.set_value(
			"Material Request", mr.name, {"production_fa_issued_by": None, "production_fa_issued_on": None}
		)


# ---------------------------------------------------------------- sign-off actions


def _load_request(name):
	doc = frappe.get_doc("Material Request", name)
	doc.check_permission("read")
	if not cint(doc.production_is_fertilizer_request):
		frappe.throw(_("{0} is not a fertilizer requisition.").format(name))
	return doc


@frappe.whitelist()
def get_fertilizer_groups():
	return sorted(fertilizer_groups())


@frappe.whitelist()
def mark_collected(name):
	doc = _load_request(name)
	if not _has_any_role(COLLECT_ROLES):
		frappe.throw(_("Only a supervisor can confirm collection."), frappe.PermissionError)
	if not doc.production_fa_issued_by:
		frappe.throw(_("The stores have not issued {0} yet.").format(name))
	if doc.production_fa_collected_by:
		frappe.throw(_("{0} was already collected by {1}.").format(name, doc.production_fa_collected_by))
	doc.db_set(
		{"production_fa_collected_by": frappe.session.user, "production_fa_collected_on": now_datetime()},
		notify=True,
	)
	doc.add_comment("Info", _("Collected by supervisor (MOLFM27)."))


@frappe.whitelist()
def mark_applied(name, application_date):
	doc = _load_request(name)
	if not _has_any_role(COLLECT_ROLES):
		frappe.throw(_("Only a supervisor can record the application date."), frappe.PermissionError)
	if not doc.production_fa_collected_by:
		frappe.throw(_("Confirm collection before recording the application date."))
	if doc.production_fa_application_date:
		frappe.throw(
			_("{0} already has an application date ({1}).").format(
				name, frappe.format(doc.production_fa_application_date, "Date")
			)
		)
	applied = getdate(application_date)
	if applied > getdate(nowdate()):
		frappe.throw(_("The application date cannot be in the future."))
	if applied < getdate(doc.transaction_date):
		frappe.throw(_("The application date cannot be before the advice date ({0}).").format(doc.transaction_date))
	doc.db_set({"production_fa_application_date": applied}, notify=True)
	doc.add_comment("Info", _("Applied on {0} (MOLFM27).").format(frappe.format(applied, "Date")))
