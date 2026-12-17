from django.core.cache import cache
from django.db import transaction
from django.db.models import Count
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser, AllowAny
from rest_framework.response import Response
from rest_framework import status

from config.cache_utils import (
    CATALOG_VERSION_KEY,
    get_cache_version,
    invalidate_all_store_caches,
)
from .models import Category
from .serializers import CategorySerializer


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def category_list_api(request):
    """
    Category List & Create API.
    - GET: Public. Returns list of all categories. Supports section filter (?section=DISPOSABLE|RAW_MATERIAL).
    - POST: Admin staff only. Creates a new category.
    """
    if request.method == 'GET':
        section_filter = request.GET.get('section', '').strip().upper()
        ver = get_cache_version(CATALOG_VERSION_KEY)
        cache_key = f"cat_list:v{ver}:{section_filter or 'ALL'}"
        cached_data = cache.get(cache_key)
        if cached_data is not None:
            return Response(cached_data, status=status.HTTP_200_OK)

        base_qs = Category.objects.annotate(annotated_products_count=Count('products'))
        if section_filter in ['DISPOSABLE', 'RAW_MATERIAL']:
            categories = base_qs.filter(category_type=section_filter, is_active=True)
        else:
            categories = base_qs

        serializer = CategorySerializer(categories, many=True)
        cache.set(cache_key, serializer.data, timeout=30)
        return Response(serializer.data, status=status.HTTP_200_OK)

    elif request.method == 'POST':
        if not request.user or not request.user.is_authenticated or not request.user.is_staff:
            return Response({"error": "Administrator credentials required to create categories."}, status=status.HTTP_403_FORBIDDEN)

        serializer = CategorySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_all_store_caches()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET', 'PUT', 'PATCH', 'DELETE'])
@permission_classes([AllowAny])
def category_detail_api(request, pk):
    """
    Category Detail, Edit & Delete API.
    - GET: Public. Returns details of a specific category.
    - PUT/PATCH: Admin staff only. Updates category details.
    - DELETE: Admin staff only. Deletes category safely if no active products are linked to it.
    """
    try:
        category = Category.objects.annotate(annotated_products_count=Count('products')).get(pk=pk)
    except Category.DoesNotExist:
        return Response({"error": "Category not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'GET':
        serializer = CategorySerializer(category)
        return Response(serializer.data, status=status.HTTP_200_OK)

    if not request.user or not request.user.is_authenticated or not request.user.is_staff:
        return Response({"error": "Administrator credentials required to modify categories."}, status=status.HTTP_403_FORBIDDEN)

    if request.method in ['PUT', 'PATCH']:
        serializer = CategorySerializer(category, data=request.data, partial=(request.method == 'PATCH'))
        if serializer.is_valid():
            updated_cat = serializer.save()
            invalidate_all_store_caches()
            return Response({
                "message": f"Category '{updated_cat.name}' updated successfully.",
                "category": CategorySerializer(updated_cat).data
            }, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'DELETE':
        linked_products_count = category.annotated_products_count
        if linked_products_count > 0:
            return Response(
                {"error": f"Cannot delete category '{category.name}' because it has {linked_products_count} active product(s) associated with it. Please reassign or delete the products first."},
                status=status.HTTP_400_BAD_REQUEST
            )

        cat_name = category.name
        category.delete()
        invalidate_all_store_caches()
        return Response({
            "message": f"Category '{cat_name}' deleted successfully.",
            "deleted_id": pk
        }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAdminUser])
def admin_categories_bulk_delete_api(request):
    """
    POST: Admin Bulk Categories Delete API.
    Enforces IsAdminUser staff permission.
    Protects categories that have linked products from being deleted.
    """
    ids = request.data.get('ids', [])
    if not isinstance(ids, list) or not ids:
        return Response({"error": "No category IDs provided for bulk deletion."}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        categories_map = {
            cat.pk: cat
            for cat in Category.objects.filter(pk__in=ids).annotate(annotated_products_count=Count('products'))
        }

        deletable_ids = []
        failed_items = []

        for cat_id in ids:
            category = categories_map.get(cat_id)
            if not category:
                failed_items.append({"id": cat_id, "name": "Unknown", "reason": "Category not found."})
            elif category.annotated_products_count > 0:
                failed_items.append({
                    "id": cat_id,
                    "name": category.name,
                    "reason": f"Contains {category.annotated_products_count} linked product(s)."
                })
            else:
                deletable_ids.append(cat_id)

        deleted_count = len(set(deletable_ids))
        if deletable_ids:
            Category.objects.filter(pk__in=deletable_ids).delete()
            invalidate_all_store_caches()

    failed_count = len(failed_items)
    msg = f"{deleted_count} category/categories deleted successfully."
    if failed_count > 0:
        msg += f" {failed_count} category/categories could not be deleted."

    return Response({
        "message": msg,
        "deleted_count": deleted_count,
        "failed_count": failed_count,
        "failed_items": failed_items
    }, status=status.HTTP_200_OK)
