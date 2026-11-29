from django.db import migrations


SEED_USERS = [
    {
        "email": "admin@example.com",
        "name": "Store Admin",
        "role": "admin",
    },
    {
        "email": "alice@example.com",
        "name": "Alice Customer",
        "role": "user",
    },
    {
        "email": "bob@example.com",
        "name": "Bob Customer",
        "role": "user",
    },
    {
        "email": "carol@example.com",
        "name": "Carol Customer",
        "role": "user",
    },
]

SEED_EMAILS = [u["email"] for u in SEED_USERS]


def seed_users(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.bulk_create([User(**data) for data in SEED_USERS])


def unseed_users(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.filter(email__in=SEED_EMAILS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_users, unseed_users),
    ]
