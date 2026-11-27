from django.db import migrations, models


def verify_existing(apps, schema_editor):
    apps.get_model('accounts', 'User').objects.update(email_verified=True)      # people who joined before verification existed are not locked out


class Migration(migrations.Migration):
    dependencies = [('accounts', '0005_user_sms_alerts')]
    operations = [migrations.AddField(model_name='user', name='email_verified', field=models.BooleanField(default=False)), migrations.RunPython(verify_existing, migrations.RunPython.noop)]
