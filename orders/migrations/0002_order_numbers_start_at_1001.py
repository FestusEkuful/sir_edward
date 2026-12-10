"""Order numbers (the id) start at 1001, so the first order isn't "#1".

Each database keeps its counter differently, so this asks the one in use: SQLite while developing,
Postgres on the live server. It does nothing once orders exist.
"""
from django.db import migrations

FIRST_NUMBER = 1001


def start_at_1001(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    if Order.objects.exists():
        return
    table = Order._meta.db_table
    vendor = schema_editor.connection.vendor
    with schema_editor.connection.cursor() as cur:
        if vendor == 'sqlite':
            cur.execute('DELETE FROM sqlite_sequence WHERE name = %s', [table])
            cur.execute('INSERT INTO sqlite_sequence (name, seq) VALUES (%s, %s)', [table, FIRST_NUMBER - 1])
        elif vendor == 'postgresql':
            cur.execute(f'ALTER TABLE {schema_editor.quote_name(table)} ALTER COLUMN id RESTART WITH {FIRST_NUMBER}')


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(start_at_1001, migrations.RunPython.noop),
    ]
