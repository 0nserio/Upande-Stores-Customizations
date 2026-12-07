from upande_stores import fertilizer_workflow
from upande_stores.setup.fields import ensure_fields


def after_install():
	ensure_fields()
	fertilizer_workflow.ensure()


def after_migrate():
	ensure_fields()
	fertilizer_workflow.ensure()
