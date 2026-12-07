import unittest

import frappe

from upande_stores.fertilizer import (
	app_week,
	approver_problem,
	authorizer_problem,
	rate_per_ha,
	ticket_errors,
)

FERT = {"Fertilizer"}


def _ticket(**kw):
	base = {
		"material_request_type": "Material Issue",
		"production_fa_block": "P1-B1",
		"production_fa_department": "Production - MO",
		"production_fa_location": "Pivot 1",
		"production_fa_crop_stage": "Vegetative",
		"production_fa_operator": "MO-055",
		"production_fa_area_ha": 2.13,
		"production_fa_eq_injector_pump": 1,
		"production_fa_m_fertigation": 1,
		"production_fa_t_top_dressing": 1,
	}
	base.update(kw)
	return frappe._dict(base)


class TestFertilizerTicket(unittest.TestCase):
	def test_app_week_is_iso_week(self):
		self.assertEqual(app_week("2026-11-25"), 48)
		self.assertEqual(app_week("2027-01-02"), 53)
		self.assertEqual(app_week(None), 0)

	def test_rate_per_ha(self):
		self.assertEqual(rate_per_ha(42.6, 2.13), 20.0)
		self.assertEqual(rate_per_ha(10, 3), 3.333)
		self.assertEqual(rate_per_ha(10, 0), 0.0)

	def test_complete_ticket_has_no_errors(self):
		self.assertEqual(ticket_errors(_ticket(), ["Fertilizer", "Fertilizer"], FERT), [])

	def test_mixed_items_are_rejected(self):
		errors = ticket_errors(_ticket(), ["Fertilizer", "Consumables", "Fertilizer", "Chemicals"], FERT)
		self.assertEqual(len(errors), 1)
		self.assertIn("2, 4", errors[0])

	def test_purpose_block_and_area_required(self):
		errors = ticket_errors(
			_ticket(material_request_type="Purchase", production_fa_block=None, production_fa_area_ha=0, production_fa_department=None),
			["Fertilizer"],
			FERT,
		)
		self.assertEqual(len(errors), 4)

	def test_each_tick_group_needs_one_tick(self):
		doc = _ticket(production_fa_eq_injector_pump=0, production_fa_m_fertigation=0, production_fa_t_top_dressing=0)
		self.assertEqual(len(ticket_errors(doc, ["Fertilizer"], FERT)), 3)

	def test_several_ticks_allowed(self):
		doc = _ticket(production_fa_m_broadcasting=1, production_fa_m_banding=1, production_fa_t_marking=1)
		self.assertEqual(ticket_errors(doc, ["Fertilizer"], FERT), [])

	def test_others_needs_detail(self):
		doc = _ticket(production_fa_eq_others=1)
		self.assertEqual(len(ticket_errors(doc, ["Fertilizer"], FERT)), 1)
		doc.production_fa_eq_others_detail = "Tractor spreader"
		self.assertEqual(ticket_errors(doc, ["Fertilizer"], FERT), [])

	def test_any_hod_may_authorize_until_hr_names_the_department_hod(self):
		self.assertIsNone(authorizer_problem("hod@x", {"HOD"}, "Production - MO", set()))
		self.assertIn("HOD role", authorizer_problem("store@x", {"Stock Manager"}, "Production - MO", set()))

	def test_only_the_named_department_hod_may_authorize(self):
		hods = {"prod.hod@x"}
		self.assertIsNone(authorizer_problem("prod.hod@x", {"HOD"}, "Production - MO", hods))
		self.assertIn("Only the HOD of Production - MO", authorizer_problem("other.hod@x", {"HOD"}, "Production - MO", hods))

	def test_authorizer_cannot_approve(self):
		self.assertIsNone(approver_problem("store@x", "hod@x"))
		self.assertIn("someone else", approver_problem("hod@x", "hod@x"))

	def test_paper_header_fields_required(self):
		doc = _ticket(production_fa_location="", production_fa_crop_stage=None, production_fa_operator="  ")
		errors = ticket_errors(doc, ["Fertilizer"], FERT)
		self.assertEqual(len(errors), 3)
		self.assertTrue(any("Crop Stage" in e for e in errors))


class TestHodTransitionCondition(unittest.TestCase):
	"""The workflow condition that decides who sees Authorize/Reject."""

	HODS = {("Production - MO", "prod.hod@x")}

	def _shows_for(self, user, department="Production - MO", hods=None):
		from upande_stores.fertilizer_workflow import BY_DEPARTMENT_HOD, _PLAIN_HOD_CONDITION

		hods = self.HODS if hods is None else hods

		def get_value(doctype, filters, fieldname):
			self.assertEqual(doctype, "Employee")
			for dept, login in hods:
				if dept != filters["department"]:
					continue
				if filters["user_id"] == ["is", "set"] or filters["user_id"] == login:
					return "EMP-1"
			return None

		fake = frappe._dict(db=frappe._dict(get_value=get_value), session=frappe._dict(user=user))
		doc = _ticket(production_fa_department=department, production_is_fertilizer_request=1)
		return bool(eval(_PLAIN_HOD_CONDITION + BY_DEPARTMENT_HOD, {"frappe": fake}, {"doc": doc}))

	def test_only_the_department_hod_sees_authorize(self):
		self.assertTrue(self._shows_for("prod.hod@x"))
		self.assertFalse(self._shows_for("other.hod@x"))
		self.assertFalse(self._shows_for("Administrator"))

	def test_any_hod_sees_it_while_the_department_has_none_marked(self):
		self.assertTrue(self._shows_for("other.hod@x", department="Irrigation - MO"))


class TestSubmitRouteSplit(unittest.TestCase):
	"""install() splits each Material Issue submit route into a fertilizer and a non-fertilizer one."""

	def test_plain_route(self):
		from upande_stores.fertilizer_workflow import split_submit_condition

		non_fert, fert = split_submit_condition('doc.material_request_type == "Material Issue"')
		self.assertEqual(non_fert, 'doc.material_request_type == "Material Issue" and not doc.production_is_fertilizer_request')
		self.assertEqual(fert, 'doc.material_request_type == "Material Issue" and doc.production_is_fertilizer_request')

	def test_route_wrapped_by_department_routing(self):
		from upande_stores.fertilizer_workflow import split_submit_condition

		wrapped = '(doc.material_request_type == "Material Issue") and not doc.get("custom_department_routing")'
		non_fert, fert = split_submit_condition(wrapped)
		self.assertEqual(
			non_fert,
			'(doc.material_request_type == "Material Issue" and not doc.production_is_fertilizer_request) and not doc.get("custom_department_routing")',
		)
		self.assertEqual(
			fert,
			'(doc.material_request_type == "Material Issue" and doc.production_is_fertilizer_request) and not doc.get("custom_department_routing")',
		)

	def test_routes_it_will_not_touch(self):
		from upande_stores.fertilizer_workflow import split_submit_condition

		self.assertIsNone(split_submit_condition('doc.material_request_type == "Purchase"'))
		self.assertIsNone(split_submit_condition('doc.material_request_type == "Material Issue" and not doc.production_is_fertilizer_request'))
		self.assertIsNone(split_submit_condition('doc.material_request_type == "Material Issue" or doc.x'))
		self.assertIsNone(split_submit_condition(None))


class TestFieldsFitTheSite(unittest.TestCase):
	"""The ticket's fields link to Production Unit with upande_production, Location without it."""

	def _fields(self, block_doctype, link_options):
		from upande_stores.setup.fields import adapt_fields, load_rows

		fields = adapt_fields(load_rows(), block_doctype, link_options)
		return {df["fieldname"]: df for dfs in fields.values() for df in dfs}

	def test_with_upande_production(self):
		f = self._fields("Production Unit", {"farm": "Farm", "crop": "Production Crop"})
		self.assertEqual(f["production_fa_block"]["options"], "Production Unit")
		self.assertEqual((f["production_fa_farm"]["fieldtype"], f["production_fa_farm"]["options"]), ("Link", "Farm"))
		self.assertEqual(f["production_fa_farm"]["fetch_from"], "production_fa_block.farm")
		self.assertEqual((f["production_fa_crop"]["fieldtype"], f["production_fa_crop"]["options"]), ("Link", "Production Crop"))
		self.assertEqual(f["production_fa_area_ha"]["fetch_from"], "production_fa_block.area_ha")

	def test_without_upande_production(self):
		f = self._fields("Location", {"parent_location": "Location"})
		self.assertEqual(f["production_fa_block"]["options"], "Location")
		self.assertEqual((f["production_fa_farm"]["fieldtype"], f["production_fa_farm"]["options"]), ("Link", "Location"))
		self.assertEqual(f["production_fa_farm"]["fetch_from"], "production_fa_block.parent_location")
		# Crop and Area are typed in.
		self.assertEqual((f["production_fa_crop"]["fieldtype"], f["production_fa_crop"]["options"]), ("Data", None))
		self.assertFalse(f["production_fa_crop"]["fetch_from"])
		self.assertEqual(f["production_fa_crop"]["read_only"], 0)
		self.assertFalse(f["production_fa_area_ha"]["fetch_from"])

	def test_no_link_to_an_upande_production_doctype_without_it(self):
		f = self._fields("Location", {"parent_location": "Location"})
		links = {df["options"] for df in f.values() if df["fieldtype"] == "Link"}
		self.assertFalse(links & {"Production Unit", "Farm", "Production Crop"}, links)

	def test_all_48_fields_are_made(self):
		from upande_stores.setup.fields import adapt_fields, load_rows

		fields = adapt_fields(load_rows(), "Location", {"parent_location": "Location"})
		self.assertEqual({dt: len(dfs) for dt, dfs in fields.items()}, {"Material Request": 45, "Material Request Item": 2, "Item": 1})
