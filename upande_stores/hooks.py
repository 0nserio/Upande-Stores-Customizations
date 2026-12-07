app_name = "upande_stores"
app_title = "Upande Stores"
app_publisher = "Upande"
app_description = "Stores customizations for Upande ERPNext sites: Fertilizer Application ticket (MOLFM27) on Material Request"
app_license = "mit"

# Needs upande_production (Production Unit, the farm blocks). Checked in before_install
# rather than required_apps, so getting this app does not try to fetch upande_production.
before_install = "upande_stores.install.before_install"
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

# Custom fields for the Fertilizer Application ticket (MOLFM27) on Material Request.
FERTILIZER_TICKET_FIELDS = [
	"Material Request-production_is_fertilizer_request",
	"Material Request-production_fa_section",
	"Material Request-production_fa_block",
	"Material Request-production_fa_farm",
	"Material Request-production_fa_location",
	"Material Request-production_fa_department",
	"Material Request-production_fa_cb1",
	"Material Request-production_fa_area_ha",
	"Material Request-production_fa_crop",
	"Material Request-production_fa_crop_stage",
	"Material Request-production_fa_cb2",
	"Material Request-production_fa_app_week",
	"Material Request-production_fa_operator",
	"Material Request-production_fa_operator_name",
	"Material Request-production_fa_ticks_section",
	"Material Request-production_fa_eq_heading",
	"Material Request-production_fa_eq_graduated_container",
	"Material Request-production_fa_eq_knapsack",
	"Material Request-production_fa_eq_injector_pump",
	"Material Request-production_fa_eq_others",
	"Material Request-production_fa_eq_others_detail",
	"Material Request-production_fa_cb3",
	"Material Request-production_fa_m_heading",
	"Material Request-production_fa_m_broadcasting",
	"Material Request-production_fa_m_drilling",
	"Material Request-production_fa_m_foliar",
	"Material Request-production_fa_m_fertigation",
	"Material Request-production_fa_m_banding",
	"Material Request-production_fa_cb4",
	"Material Request-production_fa_t_heading",
	"Material Request-production_fa_t_base_dressing",
	"Material Request-production_fa_t_top_dressing",
	"Material Request-production_fa_t_marking",
	"Material Request-production_fa_signoff_section",
	"Material Request-production_fa_prepared_by",
	"Material Request-production_fa_prepared_on",
	"Material Request-production_fa_authorized_by",
	"Material Request-production_fa_authorized_on",
	"Material Request-production_fa_cb5",
	"Material Request-production_fa_issued_by",
	"Material Request-production_fa_issued_on",
	"Material Request-production_fa_collected_by",
	"Material Request-production_fa_collected_on",
	"Material Request-production_fa_cb6",
	"Material Request-production_fa_application_date",
	"Material Request Item-production_fertilizer_composition",
	"Material Request Item-production_rate_per_ha",
	"Item-production_fertilizer_composition",
]

fixtures = [
	{"dt": "Custom Field", "filters": [["name", "in", FERTILIZER_TICKET_FIELDS]]},
]
