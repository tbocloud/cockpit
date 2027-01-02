app_name = "cockpit"
app_title = "Cockpit"
app_publisher = "sammish"
app_description = "One dashboard design for every workspace of ERPNext, HRMS and the compliance apps"
app_email = "sammish.thundiyil@gail.com"
app_license = "mit"

# Shows the dashboards at the top of their workspaces. No workspace of another app is changed.
app_include_css = "cockpit.bundle.css"
extend_bootinfo = "cockpit.desk.extend_bootinfo"
override_whitelisted_methods = {"frappe.desk.desktop.get_desktop_page": "cockpit.desk.get_desktop_page"}

# Another app adds its own with the same hook; see cockpit/registry.py
cockpit_dashboards = ["cockpit.dashboards.DASHBOARDS"]

# a target names its company; the field is no link, because a site without ERPNext has no companies
permission_query_conditions = {
	"Cockpit Target": "cockpit.targets.query_conditions",
	"Cockpit Alert": "cockpit.alerts.query_conditions",
}
has_permission = {
	"Cockpit Target": "cockpit.targets.has_permission",
	"Cockpit Alert": "cockpit.alerts.has_permission",
}
doc_events = {
	"Company": {"after_rename": ["cockpit.targets.rename_company", "cockpit.alerts.rename_company"]},
	"User": {"on_trash": "cockpit.alerts.forget_reader"},
}

# every morning, in the time zone of the site
scheduler_events = {"cron": {"0 7 * * *": ["cockpit.alerts.check"]}}

after_install = "cockpit.setup.sync"
after_migrate = ["cockpit.setup.sync"]
after_app_install = "cockpit.setup.sync"
after_app_uninstall = "cockpit.setup.sync"
before_uninstall = "cockpit.setup.before_uninstall"
