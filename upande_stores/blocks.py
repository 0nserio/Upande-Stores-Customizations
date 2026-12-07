"""Where a fertilizer ticket's Block comes from.

The app does not need upande_production. A site's Block field links to:

    Production Unit   when upande_production is installed (farm, crop, area and cost center come with it)
    Location          otherwise: ERPNext's own location tree (Farm is the parent location; Crop and
                      Area are typed in; the cost center is the one on the request)

The choice is made once, when the fields are first created. After that the Block field's own
link is the answer, so installing upande_production later does not break existing requests.
"""

import frappe
from frappe.utils import cint, flt

PRODUCTION_UNIT = "Production Unit"
LOCATION = "Location"

# For each kind of block: which of its fields holds the farm, crop, area (ha) and cost center,
# and which filter keeps the Block picker to active, single blocks. None = the block has no such field.
SOURCES = {
	PRODUCTION_UNIT: {
		"farm": "farm",
		"crop": "crop",
		"area_ha": "area_ha",
		"cost_center": "cost_center",
		"active": {"status": "Active"},
	},
	LOCATION: {
		"farm": "parent_location",
		"crop": None,
		"area_ha": None,
		"cost_center": None,
		"active": {},
	},
}


def default_block_doctype() -> str:
	"""For a site getting the fields for the first time."""
	return PRODUCTION_UNIT if frappe.db.exists("DocType", PRODUCTION_UNIT) else LOCATION


def block_doctype() -> str:
	"""The doctype this site's Block field links to."""
	df = frappe.get_meta("Material Request").get_field("production_fa_block")
	if df and df.options in SOURCES:
		return df.options
	return default_block_doctype()


def block_details(name) -> frappe._dict | None:
	"""is_group, farm, crop, area_ha and cost_center of a block (None for what its kind lacks),
	or None if there is no such block."""
	doctype = block_doctype()
	source = SOURCES[doctype]
	meta = frappe.get_meta(doctype)
	wanted = {key: source[key] for key in ("farm", "crop", "area_ha", "cost_center") if source[key] and meta.has_field(source[key])}
	row = frappe.db.get_value(doctype, name, ["is_group", *wanted.values()], as_dict=True)
	if not row:
		return None
	details = frappe._dict(is_group=cint(row.is_group))
	for key in ("farm", "crop", "area_ha", "cost_center"):
		details[key] = row.get(wanted[key]) if key in wanted else None
	details.area_ha = flt(details.area_ha) if details.area_ha is not None else None
	return details


@frappe.whitelist()
def block_picker() -> dict:
	"""The Block picker on the form and the report: what it links to and how it is filtered."""
	doctype = block_doctype()
	return {"doctype": doctype, "filters": {"is_group": 0, **SOURCES[doctype]["active"]}}
