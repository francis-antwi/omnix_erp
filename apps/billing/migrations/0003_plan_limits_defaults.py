"""Give the existing default plans their user and module limits."""

from django.db import migrations


def apply_limits(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    starter_modules = ["sales", "pos", "customers", "crm", "inventory", "warehouse", "suppliers", "procurement"]
    business_modules = starter_modules + [
        "accounting", "finance", "payroll", "hr", "projects", "helpdesk", "calendar",
        "reports", "analytics", "messaging", "documents", "company", "audit",
    ]
    limits = {
        "starter": (5, starter_modules),
        "business": (25, business_modules),
        "enterprise": (0, []),
    }
    for slug, (max_users, modules) in limits.items():
        Plan.objects.filter(slug=slug).update(max_users=max_users, allowed_modules=modules)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("billing", "0002_plan_allowed_modules_plan_max_users"),
    ]

    operations = [
        migrations.RunPython(apply_limits, noop),
    ]
