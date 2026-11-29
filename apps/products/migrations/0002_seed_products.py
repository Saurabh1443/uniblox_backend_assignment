from django.db import migrations


SEED_PRODUCTS = [
    # Low inventory (3)
    {
        "name": "Limited Edition Mug",
        "price": 1299,
        "description": "Ceramic mug with store logo. Limited stock.",
        "inventory": 2,
    },
    {
        "name": "Vintage Sticker Pack",
        "price": 499,
        "description": "Assorted vinyl stickers. Almost sold out.",
        "inventory": 1,
    },
    {
        "name": "Signed Print",
        "price": 4599,
        "description": "Numbered art print. Only a few left.",
        "inventory": 3,
    },
    # Regular inventory (7)
    {
        "name": "Classic T-Shirt",
        "price": 2499,
        "description": "100% cotton crew neck tee.",
        "inventory": 100,
    },
    {
        "name": "Hoodie",
        "price": 5999,
        "description": "Fleece-lined hoodie with kangaroo pocket.",
        "inventory": 50,
    },
    {
        "name": "Water Bottle",
        "price": 1899,
        "description": "Insulated stainless steel bottle, 750ml.",
        "inventory": 75,
    },
    {
        "name": "Notebook",
        "price": 999,
        "description": "A5 dotted hardcover notebook.",
        "inventory": 120,
    },
    {
        "name": "Wireless Mouse",
        "price": 3499,
        "description": "Ergonomic wireless mouse with USB receiver.",
        "inventory": 40,
    },
    {
        "name": "Desk Mat",
        "price": 2799,
        "description": "Extended desk mat with stitched edges.",
        "inventory": 60,
    },
    {
        "name": "USB-C Cable",
        "price": 1499,
        "description": "Braided USB-C cable, 2 meters.",
        "inventory": 200,
    },
]

SEED_NAMES = [p["name"] for p in SEED_PRODUCTS]


def seed_products(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    Product.objects.bulk_create([Product(**data) for data in SEED_PRODUCTS])


def unseed_products(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    Product.objects.filter(name__in=SEED_NAMES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_products, unseed_products),
    ]
