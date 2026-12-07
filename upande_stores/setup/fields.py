"""Creates and updates the Fertilizer Application ticket's custom fields.

Fields are made in code rather than shipped as fixtures, because four of them depend on
what the site has (see blocks.py): Block links to Production Unit or Location, and Farm,
Crop and Area fetch from the block when it has them and are typed in when it does not.
"""

import json
import os

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from upande_stores.blocks import SOURCES

FIELDS_FILE = os.path.join(os.path.dirname(__file__), "custom_fields.json")
# What a stored Custom Field row carries that is not a field property.
_ROW_ONLY = {"name", "doctype", "dt", "creation", "modified", "modified_by", "owner", "docstatus", "idx"}
# Ticket field -> key in blocks.SOURCES it is filled from.
FROM_BLOCK = {"production_fa_farm": "farm", "production_fa_crop": "crop", "production_fa_area_ha": "area_ha"}


def adapt_fields(rows, block_doctype, block_link_options) -> dict[str, list[dict]]:
	"""{doctype: [field properties]} for create_custom_fields, fitted to the site's block doctype.

	`block_link_options` maps each block fieldname that is a Link to the doctype it links to,
	e.g. {"farm": "Farm", "crop": "Production Crop"} for Production Unit."""
	source = SOURCES[block_doctype]
	fields: dict[str, list[dict]] = {}
	for row in rows:
		df = {k: v for k, v in row.items() if k not in _ROW_ONLY}
		name = df["fieldname"]
		if name == "production_fa_block":
			df["options"] = block_doctype
		elif name in FROM_BLOCK:
			source_field = source[FROM_BLOCK[name]]
			if source_field:
				df["fetch_from"] = f"production_fa_block.{source_field}"
			else:
				df["fetch_from"] = None
				df["read_only"] = 0
			if df["fieldtype"] == "Link":
				link_to = block_link_options.get(source_field) if source_field else None
				if link_to:
					df["options"] = link_to
				else:
					df["fieldtype"], df["options"] = "Data", None
		fields.setdefault(row["dt"], []).append(df)
	# Item first: Material Request Item fetches its composition from the Item field.
	return dict(sorted(fields.items(), key=lambda kv: kv[0] != "Item"))


def load_rows() -> list[dict]:
	with open(FIELDS_FILE) as f:
		return json.load(f)


def ensure_fields():
	from upande_stores.blocks import block_doctype

	doctype = block_doctype()
	meta = frappe.get_meta(doctype)
	link_options = {df.fieldname: df.options for df in meta.fields if df.fieldtype == "Link"}
	create_custom_fields(adapt_fields(load_rows(), doctype, link_options), update=True)
