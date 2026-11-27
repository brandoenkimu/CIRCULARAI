# Kept so databases that already applied it (and projects that merged it) stay consistent; 0004 removes the field again.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0001_initial')]
    operations = [migrations.AddField(model_name='user', name='username', field=models.CharField(max_length=150, null=True, blank=True))]
