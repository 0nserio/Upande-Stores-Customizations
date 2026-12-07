"""Adds the HOD technical-authorization step to a site's Material Request workflow,
for fertilizer requisitions (Material Issue) only:

    Draft --Submit for Approval--> Pending HOD Authorization   (fertilizer only)
    Pending HOD Authorization --Authorize--> Pending Approval  (HOD of the department)
    Pending HOD Authorization --Reject-->    Rejected          (HOD of the department)

Other Material Issue requests keep going straight from Draft to Pending Approval.
The workflow is site data, so this is run per site, by hand. Running install
again on a site that has the step brings its HOD conditions up to date:

    bench --site <site> execute upande_production.production.logic.fertilizer_workflow.install
    bench --site <site> execute upande_production.production.logic.fertilizer_workflow.remove

Both are safe to run more than once.
"""

import frappe

from upande_production.production.logic.fertilizer import AUTHORIZE_ROLE, AUTHORIZED_STATE, HOD_STATE

ACTION = "Authorize"
MATERIAL_ISSUE = 'doc.material_request_type == "Material Issue"'
IS_FERT = "doc.production_is_fertilizer_request"
NOT_FERT = " and not " + IS_FERT
ONLY_FERT = " and " + IS_FERT

# Authorize/Reject are offered only to the HOD(s) HR has marked for the request's
# department, or to any HOD-role user while that department has none marked.
# Same rule as fertilizer.authorizer_problem(), which still guards the save.
_HOD_FILTERS = '"department": doc.production_fa_department, "custom_is_hod": 1, "status": "Active"'
BY_DEPARTMENT_HOD = (
	f' and (frappe.db.get_value("Employee", {{{_HOD_FILTERS}, "user_id": frappe.session.user}}, "name")'
	f' or not frappe.db.get_value("Employee", {{{_HOD_FILTERS}, "user_id": ["is", "set"]}}, "name"))'
)
_PLAIN_HOD_CONDITION = MATERIAL_ISSUE + ONLY_FERT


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


def _workflow():
	name = frappe.db.get_value("Workflow", {"document_type": "Material Request", "is_active": 1}, "name")
	if not name:
		frappe.throw("No active Material Request workflow on this site.")
	return frappe.get_doc("Workflow", name)


def _ensure_masters():
	if not frappe.db.exists("Workflow State", HOD_STATE):
		frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": HOD_STATE, "style": "Warning"}).insert(
			ignore_permissions=True
		)
	if not frappe.db.exists("Workflow Action Master", ACTION):
		frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": ACTION}).insert(
			ignore_permissions=True
		)


def install():
	_ensure_masters()
	wf = _workflow()
	if any(t.next_state == HOD_STATE for t in wf.transitions):
		changed = _sync_hod_conditions(wf)
		if changed:
			wf.save(ignore_permissions=True)
		print(f"{wf.name}: HOD step already installed ({changed} HOD transition condition(s) updated)")
		return

	if not any(s.state == HOD_STATE for s in wf.states):
		wf.append("states", {"state": HOD_STATE, "doc_status": "0", "allow_edit": AUTHORIZE_ROLE})

	# Material Issue submissions: non-fertilizer keep their route, fertilizer goes to the HOD.
	submits = [
		t
		for t in wf.transitions
		if t.next_state == AUTHORIZED_STATE and (t.condition or "").strip() == MATERIAL_ISSUE
	]
	if not submits:
		frappe.throw(f'No Material Issue transition into "{AUTHORIZED_STATE}" found in {wf.name}.')
	for t in submits:
		t.condition = MATERIAL_ISSUE + NOT_FERT
		wf.append(
			"transitions",
			{
				"state": t.state,
				"action": t.action,
				"next_state": HOD_STATE,
				"allowed": t.allowed,
				"allow_self_approval": t.allow_self_approval,
				"condition": MATERIAL_ISSUE + ONLY_FERT,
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
	print(f"{wf.name}: HOD step installed ({len(submits)} submit route(s) split)")


def remove():
	wf = _workflow()
	if frappe.db.count("Material Request", {"workflow_state": HOD_STATE, "docstatus": 0}):
		frappe.throw(f'Some Material Requests are still "{HOD_STATE}". Move them on before removing the step.')
	wf.transitions = [t for t in wf.transitions if HOD_STATE not in (t.state, t.next_state)]
	for t in wf.transitions:
		if (t.condition or "").strip() == MATERIAL_ISSUE + NOT_FERT:
			t.condition = MATERIAL_ISSUE
	wf.states = [s for s in wf.states if s.state != HOD_STATE]
	wf.save(ignore_permissions=True)
	print(f"{wf.name}: HOD step removed")
