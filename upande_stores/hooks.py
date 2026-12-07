app_name = "upande_stores"
app_title = "Upande Stores"
app_publisher = "Upande"
app_description = "Stores customizations for Upande ERPNext sites: Fertilizer Application ticket (MOLFM27) on Material Request"
app_license = "mit"

# Works on its own. With upande_production on the site, blocks are its Production Units;
# without it, ERPNext Locations (see blocks.py). The custom fields are made in code
# (setup/fields.py) because of that, not shipped as fixtures.
after_install = "upande_stores.install.after_install"
after_migrate = "upande_stores.install.after_migrate"

# Fertilizer Application ticket (MOLFM27) section and sign-off buttons.
doctype_js = {"Material Request": "public/js/material_request_fertilizer.js"}

doc_events = {
	"Material Request": {
		"validate": "upande_stores.fertilizer.material_request_validate",
		"before_submit": "upande_stores.fertilizer.material_request_before_submit",
	},
	"Stock Entry": {
		"validate": "upande_stores.fertilizer.stock_entry_validate",
		"on_submit": "upande_stores.fertilizer.stock_entry_on_submit",
		"on_cancel": "upande_stores.fertilizer.stock_entry_on_cancel",
	},
}

