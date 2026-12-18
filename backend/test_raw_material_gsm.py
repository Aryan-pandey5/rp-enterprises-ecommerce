import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from decimal import Decimal
from rest_framework.test import APIClient
from django.contrib.auth.models import User
from categories.models import Category
from products.models import Product, ProductVariant, GlobalGSMPrice
from orders.models import Cart, CartItem, Order, OrderItem

def test_raw_material_gsm_pricing():
    print("--- TESTING RAW MATERIAL SIZE & DIRECT GSM PRICING (NO WEIGHT / NO TOTAL CALCULATION) ---")

    client = APIClient()

    # 1. Setup Admin and Customer users
    User.objects.filter(username="gsm_test_admin").delete()
    User.objects.filter(username="gsm_test_cust").delete()

    admin_user = User.objects.create_user(username="gsm_test_admin", password="Password123!", is_staff=True, is_superuser=True)
    cust_user = User.objects.create_user(username="gsm_test_cust", password="Password123!", is_staff=False)

    # 2. Setup Categories (RAW_MATERIAL vs DISPOSABLE)
    raw_cat = Category.objects.filter(name="Paper Rolls & Reels", category_type="RAW_MATERIAL").first()
    if not raw_cat:
        raw_cat = Category.objects.create(name="Paper Rolls & Reels", category_type="RAW_MATERIAL", is_active=True)
    else:
        raw_cat.is_active = True
        raw_cat.save()

    dispo_cat = Category.objects.filter(name="Disposable Dona", category_type="DISPOSABLE").first()
    if not dispo_cat:
        dispo_cat = Category.objects.create(name="Disposable Dona", category_type="DISPOSABLE", is_active=True)
    else:
        dispo_cat.is_active = True
        dispo_cat.save()

    # 3. Admin configures Central Global GSM Prices (/api/gsm-prices/)
    client.force_authenticate(user=admin_user)

    global_prices_payload = [
        {"gsm": 80, "price": "70.00"},
        {"gsm": 90, "price": "75.00"},
        {"gsm": 100, "price": "80.00"},
        {"gsm": 120, "price": "90.00"},
        {"gsm": 140, "price": "100.00"}
    ]

    res_global = client.put('/api/gsm-prices/', global_prices_payload, format='json')
    assert res_global.status_code == 200, f"Updating global GSM prices failed: {res_global.data}"
    print("[OK] Global GSM Prices configured: 80 GSM=Rs.70, 90 GSM=Rs.75, 100 GSM=Rs.80, 120 GSM=Rs.90, 140 GSM=Rs.100.")

    # 4. Test GSM Validation (Missing GSM must be rejected)
    missing_gsm_payload = {
        "name": "Missing GSM Roll",
        "category": raw_cat.id,
        "size": "36 × 48 inch",
    }
    res_inv = client.post('/api/products/', missing_gsm_payload, format='multipart')
    assert res_inv.status_code == 400, f"Expected 400 when GSM is missing, got {res_inv.status_code}"
    assert "Please select a GSM option" in str(res_inv.data), f"Expected GSM validation error message, got {res_inv.data}"
    print("[OK] GSM Validation verified: Missing GSM properly rejected.")

    # 5. Create Raw Material product WITHOUT weight (Paper Roll: Size="36 × 48 inch", GSM=100)
    roll_payload = {
        "name": "Paper Roll",
        "category": raw_cat.id,
        "size": "36 × 48 inch",
        "gsm": 100,
        "description": "Premium wholesale paper roll",
        "is_active": True
    }

    res_create = client.post('/api/products/', roll_payload, format='multipart')
    assert res_create.status_code == 201, f"Raw Material product creation failed: {res_create.data}"
    prod_id = res_create.data['id']
    paper_roll = Product.objects.get(id=prod_id)

    # Verify price = GSM rate (80.00) directly (no weight multiplication)
    assert float(res_create.data['price']) == 80.00, f"Expected Rs.80.00, got {res_create.data['price']}"
    assert float(res_create.data['calculated_price']) == 80.00, f"Expected Rs.80.00, got {res_create.data['calculated_price']}"
    assert res_create.data['size'] == "36 × 48 inch"
    assert res_create.data['weight'] is None
    assert res_create.data['weight_display'] is None
    assert res_create.data['gsm'] == 100
    print("[OK] Raw Material product created without weight: Paper Roll (36 × 48 inch, 100 GSM) -> Price = Rs. 80.00.")

    # 6. Test Automatic Price Update when Global GSM Price changes (100 GSM from Rs.80 to Rs.90)
    client.put('/api/gsm-prices/', [{"gsm": 100, "price": "90.00"}], format='json')

    res_roll_updated = client.get(f'/api/products/{paper_roll.id}/')
    assert float(res_roll_updated.data['price']) == 90.00, f"Expected Rs.90.00, got {res_roll_updated.data['price']}"
    assert float(res_roll_updated.data['calculated_price']) == 90.00, f"Expected Rs.90.00, got {res_roll_updated.data['calculated_price']}"
    print("[OK] Global Price Update verified: Updating 100 GSM to Rs.90 automatically updated Paper Roll price to Rs. 90 without editing the product.")

    # Reset 100 GSM price back to Rs. 80 for remaining tests
    client.put('/api/gsm-prices/', [{"gsm": 100, "price": "80.00"}], format='json')

    # 7. Test Legacy Weight Ignored (even if weight exists on model, price depends only on GSM)
    roll_legacy = Product.objects.create(
        category=raw_cat,
        name="Legacy Weight Paper Roll",
        size="36 × 48 inch",
        weight=Decimal("50.00"),
        gsm=100
    )
    res_legacy = client.get(f'/api/products/{roll_legacy.id}/')
    assert float(res_legacy.data['price']) == 80.00, f"Expected 80.00, got {res_legacy.data['price']}"
    assert res_legacy.data['weight_display'] is None, "Raw Material weight_display should be None"
    print("[OK] Direct GSM pricing verified even with legacy weight field: Price = Rs. 80.00.")

    # 8. Test Different GSM (120 GSM -> Rs. 90.00)
    roll_120 = Product.objects.create(
        category=raw_cat,
        name="120 GSM PE Reel",
        size="24 × 36 inch",
        gsm=120
    )
    res_120 = client.get(f'/api/products/{roll_120.id}/')
    assert float(res_120.data['price']) == 90.00, f"Expected 90.00, got {res_120.data['price']}"
    print("[OK] 120 GSM test passed: Price = Rs. 90.00.")

    # 9. Test Cart Calculation
    client.force_authenticate(user=cust_user)
    res_cart = client.post('/api/cart/items/', {"product_id": paper_roll.id, "quantity": 2}, format='json')
    assert res_cart.status_code in [200, 201], f"Add to cart failed: {res_cart.data}"

    assert float(res_cart.data['cart']['subtotal']) == 160.00, f"Expected subtotal 160.00 (80*2), got {res_cart.data['cart']['subtotal']}"
    print("[OK] Cart backend price calculation verified: Subtotal = Rs. 160.00 for 2 units of 100 GSM roll @ Rs.80.")

    # 10. Test Order Creation & Historical Price Snapshot
    order_payload = {
        "customer_name": "R.P. Client",
        "customer_mobile": "9876543210",
        "customer_address": "Factory Gate 1, Industrial Area"
    }
    res_order = client.post('/api/orders/', order_payload, format='json')
    assert res_order.status_code == 201, f"Order creation failed: {res_order.data}"

    order_id = res_order.data['order']['id']
    order = Order.objects.get(id=order_id)
    order_item = order.items.first()

    assert float(order_item.price) == 80.00
    assert order_item.weight is None
    assert order_item.gsm == 100
    assert float(order_item.gsm_price_per_kg) == 80.00
    print(f"[OK] Order #{order.order_number} created: Historical snapshot locked at Rs. 80.00 per unit (100 GSM).")

    # 11. Test Future GSM Price Change does NOT alter past orders
    client.force_authenticate(user=admin_user)
    client.put('/api/gsm-prices/', [{"gsm": 100, "price": "120.00"}], format='json')

    order_item.refresh_from_db()
    assert float(order_item.price) == 80.00, f"Order price altered! Expected 80.00, got {order_item.price}"
    print("[OK] Historical Order Protection verified: Updating global GSM rate later did NOT change past order invoice.")

    # 12. Verify Disposable Products remain 100% operational
    dispo_prod = Product.objects.create(name="Paper Dona 8 Inch", category=dispo_cat, base_price=300.00)
    dispo_var = ProductVariant.objects.create(product=dispo_prod, variant_name="100 Pcs/Bori", unit_packing="100 Pcs", price=400.00, stock=20)

    client.force_authenticate(user=cust_user)
    res_dispo_cart = client.post('/api/cart/items/', {"product_id": dispo_prod.id, "variant_id": dispo_var.id, "quantity": 1}, format='json')
    assert res_dispo_cart.status_code in [200, 201], f"Disposable add to cart failed: {res_dispo_cart.data}"
    print("[OK] Disposable products system remains 100% operational & unaffected.")

    print("\n=== ALL RAW MATERIAL DIRECT GSM PRICING TESTS PASSED PERFECTLY ===")

if __name__ == '__main__':
    test_raw_material_gsm_pricing()

