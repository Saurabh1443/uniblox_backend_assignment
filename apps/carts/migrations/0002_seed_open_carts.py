from django.db import migrations, transaction


def seed_open_carts(apps, schema_editor):
    User = apps.get_model("users", "User")
    Cart = apps.get_model("carts", "Cart")

    with transaction.atomic():
        for user in User.objects.all().iterator():
            if Cart.objects.filter(user=user, status="open").exists():
                continue
            Cart.objects.create(user=user, status="open")


def unseed_open_carts(apps, schema_editor):
    Cart = apps.get_model("carts", "Cart")
    Cart.objects.filter(status="open", items__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("carts", "0001_initial"),
        ("users", "0002_seed_users"),
    ]

    operations = [
        migrations.RunPython(seed_open_carts, unseed_open_carts),
    ]
