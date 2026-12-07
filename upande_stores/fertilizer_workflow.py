"""Adds the HOD technical-authorization step to a site's Material Request workflow,
for fertilizer requisitions (Material Issue) only:

    Draft --Submit for Approval--> Pending HOD Authorization   (fertilizer only)
    Pending HOD Authorization --Authorize--> Pending Approval  (HOD of the department)
    Pending HOD Authorization --Reject-->    Rejected          (HOD of the department)

Other Material Issue requests keep going straight from Draft to Pending Approval.

The workflow is site data. ensure() runs after install and after every migrate:
it adds the step when the site is ready for it and otherwise says why it skipped,
without failing the install. It can also be run by hand:

    bench --site <site> execute upande_stores.fertilizer_workflow.install
    bench --site <site> execute upande_stores.fertilizer_workflow.remove

remove() also stops migrate from adding the step back; install() by hand undoes that.
All three are safe to run more than once.
"""

import frappe

from upande_stores.fertilizer import AUTHORIZE_ROLE, AUTHORIZED_STATE, HOD_STATE

ACTION = "Authorize"
SUBMIT_FROM = ("Draft", "Rejected")
MATERIAL_ISSUE = 'doc.material_request_type == "Material Issue"'
IS_FERT = "doc.production_is_fertilizer_request"
NOT_FERT = " and not " + IS_FERT
ONLY_FERT = " and " + IS_FERT
# Site default set by remove(), so after_migrate does not put the step back.
OPTED_OUT = "upande_stores_no_fertilizer_hod_step"

# Authorize/Reject are offered only to the HOD(s) HR has marked for the request's
# department, or to any HOD-role user while that department has none marked.
# Same rule as fertilizer.authorizer_problem(), which still guards the save.
_HOD_FILTERS = '"department": doc.production_fa_department, "custom_is_hod": 1, "status": "Active"'
BY_DEPARTMENT_HOD = (
	f' and (frappe.db.get_value("Employee", {{{_HOD_FILTERS}, "user_id": frappe.session.user}}, "name")'
	f' or not frappe.db.get_value("Employee", {{{_HOD_FILTERS}, "user_id": ["is", "set"]}}, "name"))'
)
_PLAIN_HOD_CONDITION = MATERIAL_ISSUE + ONLY_FERT


def split_submit_condition(condition) -> tuple[str, str] | None:
	"""(non-fertilizer, fertilizer) conditions for a Material Issue submit route,
	or None if the route is not one this module knows how to split.

	Works on the plain condition and on one another app has wrapped, such as
	'(doc.material_request_type == "Material Issue") and not doc.get("custom_department_routing")'.
	"""
	c = (condition or "").strip()
	if c.count(MATERIAL_ISSUE) != 1 or IS_FERT in c or " or " in c:
		return None
	return c.replace(MATERIAL_ISSUE, MATERIAL_ISSUE + NOT_FERT), c.replace(MATERIAL_ISSUE, MATERIAL_ISSUE + ONLY_FERT)


def hod_condition() -> str:
	"""Condition for the transitions out of the HOD step on this site."""
	if frappe.get_meta("Employee").has_field("custom_is_hod"):
		return _PLAIN_HOD_CONDITION + BY_DEPARTMENT_HOD
	return _PLAIN_HOD_CONDITION


def _sync_hod_conditions(wf) -> int:
	"""Bring the HOD step's transitions on an installed workflow up to date.
	Leaves alone any condition someone has since changed by hand."""
	wanted, known = hod_condition(), {_PLAIN_HOD_CONDITION, _PLAIN_HOD_CONDITION + BY_DEPARTMENT_HOD}
	changed = 0
	for t in wf.transitions:
		if t.state != HOD_STATE:
			continue
		current = (t.condition or "").strip()
		if current == wanted:
			continue
		if current not in known:
			print(f"{wf.name}: row {t.idx} ({t.action}) has a custom condition, left unchanged: {current}")
			continue
		t.condition = wanted
		changed += 1
	return changed


def _workflow_name():
	return frappe.db.get_value("Workflow", {"document_type": "Material Request", "is_active": 1}, "name")


def _submit_routes(wf):
	return [
		t
		for t in wf.transitions
		if t.state in SUBMIT_FROM and t.next_state == AUTHORIZED_STATE and split_submit_condition(t.condition)
	]


def _installed(wf) -> bool:
	return any(t.next_state == HOD_STATE for t in wf.transitions)


def not_ready_reason() -> str | None:
	"""Why the step cannot be added to this site's workflow yet, or None."""
	name = _workflow_name()
	if not name:
		return "no active Material Request workflow"
	if not frappe.db.exists("Role", AUTHORIZE_ROLE):
		return f'no "{AUTHORIZE_ROLE}" role'
	wf = frappe.get_doc("Workflow", name)
	if not _installed(wf) and not _submit_routes(wf):
		return f'no Material Issue route from Draft or Rejected into "{AUTHORIZED_STATE}" in {name}'
	return None


def ensure():
	"""after_install / after_migrate: add or update the step if the site is ready; never fails."""
	if frappe.db.get_default(OPTED_OUT):
		return
	reason = not_ready_reason()
	if reason:
		print(f"Upande Stores: fertilizer HOD step not added ({reason}). Run upande_stores.fertilizer_workflow.install once that is in place.")
		return
	_apply()


def install():
	frappe.db.set_default(OPTED_OUT, None)
	reason = not_ready_reason()
	if reason:
		frappe.throw(f"Cannot add the fertilizer HOD step: {reason}.")
	_apply()


def _ensure_masters():
	if not frappe.db.exists("Workflow State", HOD_STATE):
		frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": HOD_STATE, "style": "Warning"}).insert(
			ignore_permissions=True
		)
	if not frappe.db.exists("Workflow Action Master", ACTION):
		frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": ACTION}).insert(
			ignore_permissions=True
		)


def _apply():
	wf = frappe.get_doc("Workflow", _workflow_name())
	if _installed(wf):
		changed = _sync_hod_conditions(wf)
		if changed:
			wf.save(ignore_permissions=True)
			print(f"{wf.name}: fertilizer HOD step updated ({changed} condition(s))")
		return

	_ensure_masters()
	if not any(s.state == HOD_STATE for s in wf.states):
		wf.append("states", {"state": HOD_STATE, "doc_status": "0", "allow_edit": AUTHORIZE_ROLE})

	# Material Issue submissions: non-fertilizer keep their route, fertilizer goes to the HOD.
	submits = _submit_routes(wf)
	for t in submits:
		non_fert, fert = split_submit_condition(t.condition)
		t.condition = non_fert
		wf.append(
			"transitions",
			{
				"state": t.state,
				"action": t.action,
				"next_state": HOD_STATE,
				"allowed": t.allowed,
				"allow_self_approval": t.allow_self_approval,
				"condition": fert,
			},
		)

	for action, next_state in ((ACTION, AUTHORIZED_STATE), ("Reject", "Rejected")):
		wf.append(
			"transitions",
			{
				"state": HOD_STATE,
				"action": action,
				"next_state": next_state,
				"allowed": AUTHORIZE_ROLE,
				"allow_self_approval": 1,
				"condition": hod_condition(),
			},
		)
	wf.save(ignore_permissions=True)
	print(f"{wf.name}: fertilizer HOD step installed ({len(submits)} submit route(s) split)")


def remove():
	name = _workflow_name()
	if not name:
		frappe.throw("No active Material Request workflow on this site.")
	if frappe.db.count("Material Request", {"workflow_state": HOD_STATE, "docstatus": 0}):
		frappe.throw(f'Some Material Requests are still "{HOD_STATE}". Move them on before removing the step.')
	wf = frappe.get_doc("Workflow", name)
	wf.transitions = [t for t in wf.transitions if HOD_STATE not in (t.state, t.next_state)]
	for t in wf.transitions:
		if MATERIAL_ISSUE + NOT_FERT in (t.condition or ""):
			t.condition = t.condition.replace(MATERIAL_ISSUE + NOT_FERT, MATERIAL_ISSUE)
	wf.states = [s for s in wf.states if s.state != HOD_STATE]
	wf.save(ignore_permissions=True)
	frappe.db.set_default(OPTED_OUT, 1)
	print(f"{wf.name}: fertilizer HOD step removed")
