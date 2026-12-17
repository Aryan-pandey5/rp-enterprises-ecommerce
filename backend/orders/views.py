import datetime
from decimal import Decimal
from django.core.cache import cache
from django.db import transaction
from django.db.models import Sum, Count, Q
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from django.contrib.auth.models import User
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework import status

from config.cache_utils import (
    DASHBOARD_VERSION_KEY,
    get_cache_version,
    get_gsm_price_map,
    invalidate_all_store_caches,
    invalidate_dashboard_cache,
)
from .models import Cart, CartItem, Order, OrderItem
from .serializers import CartSerializer, CartItemSerializer, OrderSerializer
from products.models import Product, ProductVariant
from inventory.models import StockHistory
from notifications.models import Notification


def _get_prefetched_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return Cart.objects.prefetch_related('items__product__category', 'items__variant').get(pk=cart.pk)


def _cart_context(request):
    return {'request': request, 'gsm_price_map': get_gsm_price_map()}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cart_detail_api(request):
    """
    Retrieves the shopping cart of the authenticated customer.
    Creates a new empty cart automatically if one does not exist.
    """
    cart = _get_prefetched_cart(request.user)
    serializer = CartSerializer(cart, context=_cart_context(request))
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cart_item_add_api(request):
    """
    Adds a product item (with optional variant or raw material GSM) to the customer's cart.
    Validates product availability and active status before adding.
    """
    product_id = request.data.get('product_id')
    variant_id = request.data.get('variant_id')
    gsm_val = request.data.get('gsm')
    try:
        quantity = int(request.data.get('quantity', 1))
    except (ValueError, TypeError):
        return Response({"error": "Quantity must be a valid positive integer."}, status=status.HTTP_400_BAD_REQUEST)

    if not product_id:
        return Response({"error": "product_id is required."}, status=status.HTTP_400_BAD_REQUEST)

    if quantity < 1:
        return Response({"error": "Quantity must be at least 1."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        product = Product.objects.select_related('category').get(pk=product_id)
    except Product.DoesNotExist:
        return Response({"error": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    if not product.is_active:
        return Response(
            {"error": "This product is currently not available."},
            status=status.HTTP_400_BAD_REQUEST
        )

    variant = None
    if variant_id:
        try:
            variant = ProductVariant.objects.get(pk=variant_id, product=product)
        except ProductVariant.DoesNotExist:
            return Response({"error": "Product variant not found."}, status=status.HTTP_404_NOT_FOUND)

    cart, _ = Cart.objects.get_or_create(user=request.user)

    existing_item = CartItem.objects.filter(
        cart=cart,
        product=product,
        variant=variant,
        gsm=gsm_val
    ).first()

    if existing_item:
        existing_item.quantity += quantity
        existing_item.save(update_fields=['quantity', 'updated_at'])
        item = existing_item
        res_status = status.HTTP_200_OK
    else:
        item = CartItem.objects.create(
            cart=cart,
            product=product,
            variant=variant,
            gsm=gsm_val,
            quantity=quantity
        )
        res_status = status.HTTP_201_CREATED

    ctx = _cart_context(request)
    cart = _get_prefetched_cart(request.user)
    serializer = CartItemSerializer(item, context=ctx)
    cart_serializer = CartSerializer(cart, context=ctx)
    return Response({
        "message": f"Added '{product.name}' to your cart.",
        "item": serializer.data,
        "cart": cart_serializer.data
    }, status=res_status)


@api_view(['PUT', 'PATCH'])
@permission_classes([IsAuthenticated])
def cart_item_update_api(request, pk):
    """
    Updates item quantity in customer's cart.
    """
    try:
        item = CartItem.objects.select_related('product__category', 'variant', 'cart').get(pk=pk, cart__user=request.user)
    except CartItem.DoesNotExist:
        return Response({"error": "Cart item not found."}, status=status.HTTP_404_NOT_FOUND)

    try:
        quantity = int(request.data.get('quantity', item.quantity))
    except (ValueError, TypeError):
        return Response({"error": "Quantity must be a valid positive integer."}, status=status.HTTP_400_BAD_REQUEST)

    if quantity < 1:
        return Response({"error": "Quantity must be at least 1."}, status=status.HTTP_400_BAD_REQUEST)

    item.quantity = quantity
    item.save(update_fields=['quantity', 'updated_at'])

    ctx = _cart_context(request)
    cart = _get_prefetched_cart(request.user)
    serializer = CartItemSerializer(item, context=ctx)
    cart_serializer = CartSerializer(cart, context=ctx)
    return Response({
        "message": "Cart item updated successfully.",
        "item": serializer.data,
        "cart": cart_serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def cart_item_delete_api(request, pk):
    """
    Removes a specific item from customer's cart.
    """
    try:
        item = CartItem.objects.select_related('product').get(pk=pk, cart__user=request.user)
    except CartItem.DoesNotExist:
        return Response({"error": "Cart item not found."}, status=status.HTTP_404_NOT_FOUND)

    prod_name = item.product.name
    item.delete()

    cart = _get_prefetched_cart(request.user)
    cart_serializer = CartSerializer(cart, context=_cart_context(request))
    return Response({
        "message": f"Removed '{prod_name}' from your cart.",
        "cart": cart_serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def cart_clear_api(request):
    """
    Empties all items from customer's cart.
    """
    cart, _ = Cart.objects.get_or_create(user=request.user)
    cart.items.all().delete()
    cart = _get_prefetched_cart(request.user)
    cart_serializer = CartSerializer(cart, context=_cart_context(request))
    return Response({
        "message": "Cart cleared successfully.",
        "cart": cart_serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def order_list_create_api(request):
    """
    Customer Checkout & Order List API.
    - GET: Returns all historical orders placed by the authenticated customer.
    - POST: Checkout API. Converts cart items into a locked Order with OrderItem snapshots inside an atomic transaction.
    """
    if request.method == 'GET':
        orders = Order.objects.filter(user=request.user).select_related('user').prefetch_related('items__product', 'items__variant').order_by('-created_at')
        serializer = OrderSerializer(orders, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'POST':
        cart, _ = Cart.objects.get_or_create(user=request.user)
        cart_items = list(cart.items.select_related('product', 'variant', 'product__category').all())

        if not cart_items:
            return Response({"error": "Your cart is empty. Please add products before checking out."}, status=status.HTTP_400_BAD_REQUEST)

        customer_name = request.data.get('customer_name') or request.user.first_name or request.user.username
        customer_mobile = request.data.get('customer_mobile') or (getattr(request.user, 'profile', None) and request.user.profile.mobile_number) or request.user.username
        customer_address = request.data.get('customer_address') or (getattr(request.user, 'profile', None) and request.user.profile.address) or ""

        if not customer_mobile or not customer_address:
            return Response(
                {"error": "Shipping mobile number and delivery address are required to complete checkout."},
                status=status.HTTP_400_BAD_REQUEST
            )

        gsm_price_map = get_gsm_price_map()

        with transaction.atomic():
            variant_ids = [item.variant_id for item in cart_items if item.variant_id]
            locked_variants = {}
            if variant_ids:
                locked_variants = {
                    v.pk: v
                    for v in ProductVariant.objects.select_for_update().select_related('product').filter(pk__in=variant_ids)
                }

            now_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
            order_number = f"RP-{now_str}-{request.user.id}"

            total_amount = Decimal('0.00')
            order_items_to_create = []
            variants_to_update = []
            stock_histories_to_create = []
            notifications_to_create = []
            now_ts = timezone.now()

            for item in cart_items:
                prod = item.product
                var = locked_variants.get(item.variant_id) if item.variant_id else None
                gsm_val = item.gsm or (prod.gsm if prod else None)

                if prod and not prod.is_active:
                    return Response(
                        {"error": f"Product '{prod.name}' is currently unavailable."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                size_str = prod.size if prod else ""
                weight_val = prod.weight if prod else None
                gsm_price_per_kg_val = None

                if prod and prod.category and prod.category.category_type == 'RAW_MATERIAL':
                    if gsm_val and weight_val:
                        rate = gsm_price_map.get(gsm_val)
                        if rate is not None and rate > 0:
                            gsm_price_per_kg_val = rate
                            unit_price = (Decimal(str(rate)) * Decimal(str(weight_val))).quantize(Decimal('0.01'))
                        else:
                            unit_price = Decimal('0.00')
                    else:
                        unit_price = Decimal('0.00')
                    var_name_str = f"{gsm_val} GSM Roll" if gsm_val else "Raw Material Reel"
                    unit_pack_str = f"{weight_val:g} kg" if weight_val else ""
                elif var:
                    if var.stock < item.quantity:
                        return Response(
                            {"error": f"Insufficient stock for '{prod.name} ({var.variant_name})'. Available: {var.stock}, requested: {item.quantity}."},
                            status=status.HTTP_400_BAD_REQUEST
                        )
                    unit_price = var.price
                    var_name_str = var.variant_name
                    unit_pack_str = var.unit_packing

                    old_stock = var.stock
                    var.stock -= item.quantity
                    var.updated_at = now_ts
                    variants_to_update.append(var)

                    stock_histories_to_create.append(
                        StockHistory(
                            variant=var,
                            previous_stock=old_stock,
                            change_amount=-item.quantity,
                            new_stock=var.stock,
                            reason=StockHistory.REASON_ORDER,
                            user=request.user
                        )
                    )
                    if var.stock == 0:
                        notifications_to_create.append(
                            Notification(
                                user=None,
                                is_admin_notification=True,
                                notification_type=Notification.TYPE_OUT_OF_STOCK,
                                title=f"Out of Stock Alert: {var.product.name}",
                                message=f"Variant '{var.variant_name}' of product '{var.product.name}' is completely out of stock (0 units)."
                            )
                        )
                    elif var.stock <= 10:
                        notifications_to_create.append(
                            Notification(
                                user=None,
                                is_admin_notification=True,
                                notification_type=Notification.TYPE_LOW_STOCK,
                                title=f"Low Stock Warning: {var.product.name}",
                                message=f"Variant '{var.variant_name}' of product '{var.product.name}' is low in stock ({var.stock} units remaining)."
                            )
                        )
                else:
                    unit_price = prod.base_price if prod else Decimal('0.00')
                    var_name_str = ""
                    unit_pack_str = ""

                item_total = (unit_price * Decimal(str(item.quantity))).quantize(Decimal('0.01'))
                total_amount += item_total

                order_items_to_create.append(
                    OrderItem(
                        product=prod,
                        variant=var,
                        gsm=gsm_val,
                        product_name=prod.name if prod else "Deleted Product",
                        size=size_str,
                        weight=weight_val,
                        gsm_price_per_kg=gsm_price_per_kg_val,
                        variant_name=var_name_str,
                        unit_packing=unit_pack_str,
                        price=unit_price,
                        quantity=item.quantity,
                        item_total=item_total
                    )
                )

            order = Order.objects.create(
                user=request.user,
                order_number=order_number,
                status=Order.STATUS_PENDING,
                total_amount=total_amount,
                customer_name=customer_name,
                customer_mobile=customer_mobile,
                customer_address=customer_address
            )

            for oi in order_items_to_create:
                oi.order = order

            if variants_to_update:
                ProductVariant.objects.bulk_update(variants_to_update, ['stock', 'updated_at'])
            if order_items_to_create:
                OrderItem.objects.bulk_create(order_items_to_create)
            if stock_histories_to_create:
                StockHistory.objects.bulk_create(stock_histories_to_create)

            notifications_to_create.extend([
                Notification(
                    user=request.user,
                    is_admin_notification=False,
                    notification_type=Notification.TYPE_ORDER_STATUS,
                    title=f"Order #{order.order_number} Placed",
                    message=f"Your order #{order.order_number} for ₹{float(total_amount):.2f} has been placed successfully and is pending confirmation.",
                    order=order
                ),
                Notification(
                    user=None,
                    is_admin_notification=True,
                    notification_type=Notification.TYPE_NEW_ORDER,
                    title=f"New Order Received: #{order.order_number}",
                    message=f"New order placed by {customer_name} ({customer_mobile}) worth ₹{float(total_amount):.2f}.",
                    order=order
                ),
            ])
            Notification.objects.bulk_create(notifications_to_create)

            cart.items.all().delete()

        invalidate_all_store_caches()
        order = Order.objects.select_related('user').prefetch_related('items__product', 'items__variant').get(pk=order.pk)
        serializer = OrderSerializer(order, context={'request': request})
        return Response({
            "message": f"Order #{order.order_number} placed successfully!",
            "order": serializer.data
        }, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def order_detail_api(request, pk):
    """
    Retrieves complete snapshot details of a specific customer order.
    """
    try:
        order = Order.objects.select_related('user').prefetch_related('items__product', 'items__variant').get(pk=pk, user=request.user)
    except Order.DoesNotExist:
        return Response({"error": "Order not found."}, status=status.HTTP_404_NOT_FOUND)

    serializer = OrderSerializer(order, context={'request': request})
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def order_cancel_api(request, pk):
    """
    Customer Order Cancellation API.
    Cancels order if status is PENDING and restores variant stock.
    """
    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=pk, user=request.user)
        except Order.DoesNotExist:
            return Response({"error": "Order not found."}, status=status.HTTP_404_NOT_FOUND)

        if order.status != Order.STATUS_PENDING:
            return Response(
                {"error": f"Cannot cancel order with status '{order.get_status_display()}'. Only 'Pending' orders can be cancelled."},
                status=status.HTTP_400_BAD_REQUEST
            )

        order.status = Order.STATUS_CANCELLED
        order.save(update_fields=['status', 'updated_at'])

        items = list(order.items.all())
        variant_ids = [item.variant_id for item in items if item.variant_id]
        variants_to_update = []
        stock_histories = []

        if variant_ids:
            locked_variants = {
                v.pk: v
                for v in ProductVariant.objects.select_for_update().filter(pk__in=variant_ids)
            }
            now_ts = timezone.now()
            for item in items:
                var = locked_variants.get(item.variant_id)
                if var:
                    old_stock = var.stock
                    var.stock += item.quantity
                    var.updated_at = now_ts
                    if var not in variants_to_update:
                        variants_to_update.append(var)
                    stock_histories.append(
                        StockHistory(
                            variant=var,
                            previous_stock=old_stock,
                            change_amount=item.quantity,
                            new_stock=var.stock,
                            reason=StockHistory.REASON_RESTORE,
                            user=request.user
                        )
                    )

            if variants_to_update:
                ProductVariant.objects.bulk_update(variants_to_update, ['stock', 'updated_at'])
            if stock_histories:
                StockHistory.objects.bulk_create(stock_histories)

        Notification.objects.create(
            user=request.user,
            is_admin_notification=False,
            notification_type=Notification.TYPE_ORDER_STATUS,
            title=f"Order #{order.order_number} Cancelled",
            message=f"Your order #{order.order_number} has been cancelled successfully.",
            order=order
        )

    invalidate_all_store_caches()
    order = Order.objects.select_related('user').prefetch_related('items__product', 'items__variant').get(pk=order.pk)
    serializer = OrderSerializer(order, context={'request': request})
    return Response({
        "message": f"Order #{order.order_number} cancelled successfully.",
        "order": serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def admin_dashboard_api(request):
    """
    Admin Executive Dashboard Analytics API.
    Calculates live metrics using single-pass SQL aggregates & short-TTL cache.
    Filters out soft-removed orders (is_removed_by_admin=False).
    """
    ver = get_cache_version(DASHBOARD_VERSION_KEY)
    host_key = f"{request.scheme}:{request.get_host()}"
    cache_key = f"admin_dashboard:v{ver}:{host_key}"
    cached_payload = cache.get(cache_key)
    if cached_payload is not None:
        return Response(cached_payload, status=status.HTTP_200_OK)

    total_customers = User.objects.filter(is_staff=False).count()
    total_products = Product.objects.count()
    unread_admin_notifications = Notification.objects.filter(is_admin_notification=True, is_read=False).count()

    active_orders = Order.objects.filter(is_removed_by_admin=False)
    order_agg = active_orders.aggregate(
        total_orders=Count('id'),
        total_sales=Coalesce(Sum('total_amount', filter=~Q(status=Order.STATUS_CANCELLED)), Decimal('0.00')),
        pending=Count('id', filter=Q(status=Order.STATUS_PENDING)),
        confirmed=Count('id', filter=Q(status=Order.STATUS_CONFIRMED)),
        processing=Count('id', filter=Q(status=Order.STATUS_PROCESSING)),
        shipped=Count('id', filter=Q(status=Order.STATUS_SHIPPED)),
        received=Count('id', filter=Q(status=Order.STATUS_RECEIVED)),
        cancelled=Count('id', filter=Q(status=Order.STATUS_CANCELLED)),
    )

    total_orders = order_agg['total_orders'] or 0
    pending_orders = order_agg['pending'] or 0
    received_orders = order_agg['received'] or 0
    total_sales = float(order_agg['total_sales'] or Decimal('0.00'))

    today = timezone.now().date()
    start_day = today - datetime.timedelta(days=6)
    start_dt = timezone.make_aware(datetime.datetime.combine(start_day, datetime.time.min), datetime.timezone.utc)
    chart_rows = (
        active_orders.exclude(status=Order.STATUS_CANCELLED)
        .filter(created_at__gte=start_dt)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(total=Sum('total_amount'), orders=Count('id'))
    )
    chart_map = {row['day']: row for row in chart_rows}

    sales_chart = []
    for i in range(6, -1, -1):
        day_date = today - datetime.timedelta(days=i)
        row = chart_map.get(day_date)
        day_sales = float(row['total'] or Decimal('0.00')) if row else 0.0
        sales_chart.append({
            "date": day_date.strftime("%b %d"),
            "sales": round(day_sales, 2),
            "orders": (row['orders'] or 0) if row else 0
        })

    status_counts = {
        "PENDING": pending_orders,
        "CONFIRMED": order_agg['confirmed'] or 0,
        "PROCESSING": order_agg['processing'] or 0,
        "SHIPPED": order_agg['shipped'] or 0,
        "RECEIVED": received_orders,
        "DELIVERED": received_orders,
        "CANCELLED": order_agg['cancelled'] or 0,
    }

    low_stock_variants = (
        ProductVariant.objects.filter(stock__lte=10)
        .select_related('product')
        .only('id', 'variant_name', 'unit_packing', 'stock', 'product__name')
    )
    low_stock_list = [
        {
            "id": v.id,
            "product_name": v.product.name,
            "variant_name": v.variant_name,
            "unit_packing": v.unit_packing,
            "stock": v.stock,
            "status": "OUT_OF_STOCK" if v.stock == 0 else "LOW_STOCK"
        }
        for v in low_stock_variants
    ]

    recent_orders_qs = active_orders.select_related('user').prefetch_related('items__product', 'items__variant').order_by('-created_at')[:5]
    recent_orders_data = OrderSerializer(recent_orders_qs, many=True, context={'request': request}).data

    payload = {
        "summary": {
            "total_customers": total_customers,
            "total_products": total_products,
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "received_orders": received_orders,
            "delivered_orders": received_orders,
            "total_sales": round(total_sales, 2),
            "unread_admin_notifications": unread_admin_notifications
        },
        "sales_chart": sales_chart,
        "status_counts": status_counts,
        "low_stock_products": low_stock_list,
        "recent_orders": recent_orders_data
    }
    cache.set(cache_key, payload, timeout=15)
    return Response(payload)


@api_view(['GET'])
@permission_classes([IsAdminUser])
def admin_orders_api(request):
    """
    Admin Orders List & Search API.
    Filters out soft-removed orders (is_removed_by_admin=False).
    """
    status_filter = request.GET.get('status', '').strip().upper()
    search_query = request.GET.get('search', '').strip()

    orders = Order.objects.filter(is_removed_by_admin=False)

    if status_filter:
        if status_filter == 'DELIVERED':
            status_filter = Order.STATUS_RECEIVED
        orders = orders.filter(status=status_filter)

    if search_query:
        orders = orders.filter(
            Q(order_number__icontains=search_query) |
            Q(customer_name__icontains=search_query) |
            Q(customer_mobile__icontains=search_query)
        )

    orders = orders.select_related('user').prefetch_related('items__product', 'items__variant').order_by('-created_at')
    serializer = OrderSerializer(orders, many=True, context={'request': request})
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['PATCH'])
@permission_classes([IsAdminUser])
def admin_order_status_api(request, pk):
    """
    Admin Order Status Update API.
    Maps legacy 'DELIVERED' status to 'RECEIVED'.
    """
    try:
        order = Order.objects.select_related('user').prefetch_related('items__product', 'items__variant').get(pk=pk)
    except Order.DoesNotExist:
        return Response({"error": "Order not found."}, status=status.HTTP_404_NOT_FOUND)

    new_status = request.data.get('status', '').strip().upper()
    if new_status == 'DELIVERED':
        new_status = Order.STATUS_RECEIVED

    valid_statuses = [choice[0] for choice in Order.STATUS_CHOICES]
    if new_status not in valid_statuses:
        return Response({"error": f"Invalid status '{new_status}'."}, status=status.HTTP_400_BAD_REQUEST)

    if order.status == Order.STATUS_RECEIVED and new_status != Order.STATUS_RECEIVED:
        return Response({"error": "Order marked as Received cannot be reverted."}, status=status.HTTP_400_BAD_REQUEST)

    old_status_display = order.get_status_display()
    order.status = new_status
    order.save(update_fields=['status', 'updated_at'])

    new_status_display = order.get_status_display()

    if order.user:
        Notification.objects.create(
            user=order.user,
            is_admin_notification=False,
            notification_type=Notification.TYPE_ORDER_STATUS,
            title=f"Order #{order.order_number} Status Updated",
            message=f"Your order #{order.order_number} status has been updated to '{new_status_display}'.",
            order=order
        )

    invalidate_dashboard_cache()
    serializer = OrderSerializer(order, context={'request': request})
    return Response({
        "message": f"Order #{order.order_number} status updated from '{old_status_display}' to '{new_status_display}'.",
        "order": serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['DELETE'])
@permission_classes([IsAdminUser])
def admin_order_delete_api(request, pk):
    """
    Admin Soft Order Removal API.
    Sets is_removed_by_admin=True to hide order from active list while preserving DB history.
    """
    try:
        order = Order.objects.get(pk=pk)
    except Order.DoesNotExist:
        return Response({"error": "Order not found."}, status=status.HTTP_404_NOT_FOUND)

    order.is_removed_by_admin = True
    order.save(update_fields=['is_removed_by_admin', 'updated_at'])
    invalidate_dashboard_cache()

    return Response({
        "message": f"Order #{order.order_number} soft-removed from active admin orders list. Customer order history & DB metrics preserved.",
        "removed_order_id": pk
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def admin_orders_bulk_remove_api(request):
    """
    POST: Admin Bulk Soft Order Removal API.
    """
    ids = request.data.get('ids', [])
    if not isinstance(ids, list) or not ids:
        return Response({"error": "No order IDs provided for bulk removal."}, status=status.HTTP_400_BAD_REQUEST)

    valid_orders = Order.objects.filter(pk__in=ids)
    found_ids = set(valid_orders.values_list('pk', flat=True))
    removed_count = valid_orders.update(is_removed_by_admin=True)
    failed_items = [{"id": oid, "reason": "Order record not found."} for oid in ids if oid not in found_ids]
    failed_count = len(failed_items)

    if removed_count > 0:
        invalidate_dashboard_cache()

    msg = f"{removed_count} order(s) soft-removed from active list."
    if failed_count > 0:
        msg += f" {failed_count} order(s) could not be removed."

    return Response({
        "message": msg,
        "removed_count": removed_count,
        "deleted_count": removed_count,
        "failed_count": failed_count,
        "failed_items": failed_items
    }, status=status.HTTP_200_OK)
