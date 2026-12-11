"""Orders record how they reached us (online, phone, walk-in), and walk-ins may leave the phone empty.

On SQLite, Django adds a column by rebuilding the table, which resets the order-number counter:
the last step puts it back to 1001 again (it does nothing once orders exist, or on Postgres's
side of things, where the counter survives).
"""
from importlib import import_module

from django.db import migrations, models

start_at_1001 = import_module('orders.migrations.0002_order_numbers_start_at_1001').start_at_1001


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0002_order_numbers_start_at_1001'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='channel',
            field=models.CharField(choices=[('online', 'Online'), ('phone', 'Phone'), ('walk_in', 'Walk-in')], db_index=True, default='online', max_length=10),
        ),
        migrations.AlterField(
            model_name='order',
            name='phone',
            field=models.CharField(blank=True, db_index=True, help_text="Empty only for walk-in customers who didn't give one.", max_length=30),
        ),
        migrations.RunPython(start_at_1001, migrations.RunPython.noop),
    ]
