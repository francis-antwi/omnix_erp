from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siteconfig", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="sitesetting",
            name="default_theme",
            field=models.CharField(choices=[("light", "Light"), ("dark", "Dark")], default="dark", max_length=10),
        ),
    ]
