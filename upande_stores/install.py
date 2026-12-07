import frappe

from upande_stores import fertilizer_workflow


def before_install():
	if not frappe.db.exists("DocType", "Production Unit"):
		frappe.throw(
			"Upande Stores needs the upande_production app (its Production Unit blocks). "
			"Install upande_production on this site first.",
			title="upande_production is missing",
		)


def after_install():
	fertilizer_workflow.ensure()


def after_migrate():
	fertilizer_workflow.ensure()
