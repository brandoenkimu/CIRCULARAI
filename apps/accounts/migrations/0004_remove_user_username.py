from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('accounts', '0003_merge_0002_alter_user_role_0002_user_username')]
    operations = [migrations.RemoveField(model_name='user', name='username')]
