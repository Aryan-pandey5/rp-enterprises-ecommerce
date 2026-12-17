import json
from decimal import Decimal
from django.db import transaction
from rest_framework import serializers
from config.cache_utils import get_gsm_price_map
from .models import Product, ProductVariant, GlobalGSMPrice, ProductGSM, GSM_CHOICES
from categories.models import Category


class ProductVariantSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductVariant
        fields = ['id', 'variant_name', 'unit_packing', 'price', 'stock', 'is_active']

    def validate_variant_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Variant name cannot be empty.")
        return value.strip()

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Variant price cannot be negative.")
        return value

    def validate_stock(self, value):
        if value < 0:
            raise serializers.ValidationError("Variant stock cannot be negative.")
        return value


class GlobalGSMPriceSerializer(serializers.ModelSerializer):
    """
    Serializes central global GSM prices.
    Supported choices: 80 GSM, 90 GSM, 100 GSM, 120 GSM, 140 GSM.
    """
    gsm_display = serializers.CharField(source='get_gsm_display', read_only=True)

    class Meta:
        model = GlobalGSMPrice
        fields = ['id', 'gsm', 'gsm_display', 'price', 'updated_at']

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("GSM global price cannot be negative.")
        return value


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    category_type = serializers.CharField(source='category.category_type', read_only=True)
    category_type_display = serializers.CharField(source='category.get_category_type_display', read_only=True)
    weight = serializers.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        required=False, 
        allow_null=True,
        error_messages={
            'min_value': 'Weight must be greater than 0 kg.',
            'invalid': 'Weight must be greater than 0 kg.'
        }
    )
    variants = ProductVariantSerializer(many=True, required=False)
    image_url = serializers.SerializerMethodField()

    # Raw Material specific calculated fields
    gsm_display = serializers.SerializerMethodField()
    weight_display = serializers.SerializerMethodField()
    gsm_price_per_kg = serializers.SerializerMethodField()
    calculated_price = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    price_available = serializers.SerializerMethodField()
    gsms = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'category', 'category_name', 'category_type', 'category_type_display',
            'name', 'description', 'size', 'weight', 'weight_display', 'gsm', 'gsm_display',
            'gsm_price_per_kg', 'calculated_price', 'price', 'price_available',
            'image', 'image_url', 'base_price', 'is_active', 'variants', 'gsms',
            'created_at', 'updated_at'
        ]

    def get_image_url(self, obj):
        if obj.image:
            try:
                url = obj.image.url
                request = self.context.get('request')
                if request:
                    full_url = request.build_absolute_uri(url)
                    if request.is_secure() or request.META.get('HTTP_X_FORWARDED_PROTO') == 'https':
                        if full_url.startswith('http://'):
                            full_url = full_url.replace('http://', 'https://', 1)
                    return full_url
                return url
            except Exception:
                return None
        return None

    def get_gsm_display(self, obj):
        if obj.gsm:
            return f"{obj.gsm} GSM"
        return None

    def get_weight_display(self, obj):
        if obj.weight is not None:
            w_str = f"{obj.weight:g}" if hasattr(obj.weight, '__format__') else str(obj.weight)
            return f"{w_str} kg"
        return None

    def _get_gsm_price_map(self):
        if 'gsm_price_map' in self.context and self.context['gsm_price_map'] is not None:
            return self.context['gsm_price_map']
        if not hasattr(self, '_cached_gsm_price_map'):
            self._cached_gsm_price_map = get_gsm_price_map()
        return self._cached_gsm_price_map

    def _compute_calculated_price(self, obj):
        if obj.category and obj.category.category_type == 'RAW_MATERIAL':
            if obj.gsm and obj.weight and obj.weight > 0:
                rate = self._get_gsm_price_map().get(obj.gsm)
                if rate is not None and rate > 0:
                    return (Decimal(str(rate)) * Decimal(str(obj.weight))).quantize(Decimal('0.01'))
            return None
        return obj.base_price

    def get_gsm_price_per_kg(self, obj):
        if obj.category and obj.category.category_type == 'RAW_MATERIAL' and obj.gsm:
            rate = self._get_gsm_price_map().get(obj.gsm)
            if rate is not None:
                return str(rate)
        return None

    def get_calculated_price(self, obj):
        calc = self._compute_calculated_price(obj)
        if calc is not None:
            return str(calc)
        return None

    def get_price_available(self, obj):
        if obj.category and obj.category.category_type == 'RAW_MATERIAL':
            return self._compute_calculated_price(obj) is not None
        return True

    def get_price(self, obj):
        if obj.category and obj.category.category_type == 'RAW_MATERIAL':
            calc = self._compute_calculated_price(obj)
            return str(calc) if calc is not None else None
        return str(obj.base_price)

    def get_gsms(self, obj):
        if not obj.category or obj.category.category_type != 'RAW_MATERIAL' or not obj.gsm:
            return []

        rate = self._get_gsm_price_map().get(obj.gsm)
        price_str = str(rate) if rate is not None else '0.00'
        return [{
            'gsm': obj.gsm,
            'gsm_display': f"{obj.gsm} GSM",
            'price': price_str
        }]

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Product name cannot be empty.")
        return value.strip()

    def validate_base_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Product price cannot be negative.")
        return value

    def validate_weight(self, value):
        if value is not None and value <= Decimal('0'):
            raise serializers.ValidationError("Weight must be greater than 0 kg.")
        return value

    def validate(self, data):
        category = data.get('category') or getattr(self.instance, 'category', None)
        if category and category.category_type == 'RAW_MATERIAL':
            weight_val = data.get('weight') if 'weight' in data else getattr(self.instance, 'weight', None)
            if weight_val is None:
                raise serializers.ValidationError({"weight": "Weight must be greater than 0 kg."})
            try:
                dec_w = Decimal(str(weight_val))
                if dec_w <= Decimal('0'):
                    raise serializers.ValidationError({"weight": "Weight must be greater than 0 kg."})
            except Exception:
                raise serializers.ValidationError({"weight": "Weight must be greater than 0 kg."})

            gsm_val = data.get('gsm') if 'gsm' in data else getattr(self.instance, 'gsm', None)
            if not gsm_val:
                raise serializers.ValidationError({"gsm": "Please select a GSM option for this raw material product."})
        return data

    def create(self, validated_data):
        variants_data = validated_data.pop('variants', [])
        validated_data.pop('gsms', [])

        request = self.context.get('request')
        if request and 'variants_json' in request.data:
            try:
                parsed_variants = json.loads(request.data['variants_json'])
                if isinstance(parsed_variants, list):
                    variants_data = parsed_variants
            except Exception:
                pass

        with transaction.atomic():
            product = Product.objects.create(**validated_data)

            if variants_data:
                ProductVariant.objects.bulk_create([
                    ProductVariant(
                        product=product,
                        variant_name=var_data.get('variant_name', ''),
                        unit_packing=var_data.get('unit_packing', ''),
                        price=var_data.get('price', Decimal('0.00')),
                        stock=var_data.get('stock', 0),
                        is_active=var_data.get('is_active', True),
                    )
                    for var_data in variants_data
                ])

            if product.gsm:
                ProductGSM.objects.get_or_create(product=product, gsm=product.gsm)

        return product

    def update(self, instance, validated_data):
        variants_data = validated_data.pop('variants', None)
        validated_data.pop('gsms', None)

        request = self.context.get('request')
        if request:
            if 'variants_json' in request.data:
                try:
                    parsed_variants = json.loads(request.data['variants_json'])
                    if isinstance(parsed_variants, list):
                        variants_data = parsed_variants
                except Exception:
                    pass

            remove_image = str(request.data.get('remove_image', '')).lower() == 'true'
            if remove_image:
                instance.image = None
            elif 'image' not in request.FILES:
                validated_data.pop('image', None)
        else:
            if 'image' in validated_data and validated_data['image'] is None:
                validated_data.pop('image', None)

        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()

            if variants_data is not None:
                existing_by_id = {v.id: v for v in instance.variants.all()}
                kept_ids = set()
                to_update = []
                to_create = []

                for var_data in variants_data:
                    vid = var_data.get('id')
                    if vid and vid in existing_by_id:
                        v_obj = existing_by_id[vid]
                        kept_ids.add(vid)
                        new_name = var_data.get('variant_name', v_obj.variant_name)
                        new_pack = var_data.get('unit_packing', v_obj.unit_packing)
                        new_price = Decimal(str(var_data.get('price', v_obj.price)))
                        new_stock = int(var_data.get('stock', v_obj.stock))
                        new_active = bool(var_data.get('is_active', v_obj.is_active))
                        if (
                            v_obj.variant_name != new_name
                            or v_obj.unit_packing != new_pack
                            or v_obj.price != new_price
                            or v_obj.stock != new_stock
                            or v_obj.is_active != new_active
                        ):
                            v_obj.variant_name = new_name
                            v_obj.unit_packing = new_pack
                            v_obj.price = new_price
                            v_obj.stock = new_stock
                            v_obj.is_active = new_active
                            to_update.append(v_obj)
                    else:
                        to_create.append(
                            ProductVariant(
                                product=instance,
                                variant_name=var_data.get('variant_name', ''),
                                unit_packing=var_data.get('unit_packing', ''),
                                price=var_data.get('price', Decimal('0.00')),
                                stock=var_data.get('stock', 0),
                                is_active=var_data.get('is_active', True),
                            )
                        )

                delete_ids = [vid for vid in existing_by_id.keys() if vid not in kept_ids]
                if delete_ids:
                    ProductVariant.objects.filter(pk__in=delete_ids).delete()
                if to_update:
                    ProductVariant.objects.bulk_update(
                        to_update,
                        ['variant_name', 'unit_packing', 'price', 'stock', 'is_active'],
                    )
                if to_create:
                    ProductVariant.objects.bulk_create(to_create)

            if instance.gsm:
                existing_gsms = set(instance.product_gsms.values_list('gsm', flat=True))
                if existing_gsms != {instance.gsm}:
                    instance.product_gsms.exclude(gsm=instance.gsm).delete()
                    if instance.gsm not in existing_gsms:
                        ProductGSM.objects.create(product=instance, gsm=instance.gsm)

        return instance
