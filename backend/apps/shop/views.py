from __future__ import annotations

import uuid

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import turnstile
from apps.core.fields import require_text_in
from apps.core.i18n import get_request_lang

from . import selectors, services
from . import serializers as s
from .models import Product, Redemption


class ProductListView(ListAPIView):
    """Filters: category, sort=featured|popular|newest|price_asc|price_desc, max_points, in_stock=1, q."""

    serializer_class = s.ProductListSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):  # type: ignore[override]
        p = self.request.GET
        max_points = p.get("max_points")
        return selectors.product_list(
            category=p.get("category"),
            sort=p.get("sort", "featured"),
            max_points=int(max_points) if max_points and max_points.isdigit() else None,
            in_stock=p.get("in_stock") == "1",
            q=p.get("q"),
            lang=get_request_lang(self.request),
        )


class ProductDetailView(RetrieveAPIView):
    serializer_class = s.ProductDetailSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"
    queryset = Product.objects.filter(is_active=True).select_related("donated_by")

    def retrieve(self, request: Request, *args, **kwargs) -> Response:  # type: ignore[no-untyped-def]
        product = self.get_object()
        require_text_in(product.name, get_request_lang(request))
        return Response(self.get_serializer(product).data)


class RedemptionListView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "write"

    def get(self, request: Request) -> Response:
        orders = selectors.redemptions_for_user(request.user)[:100]
        return Response({"results": s.RedemptionSerializer(orders, many=True, context={"request": request}).data})

    @extend_schema(request=s.RedeemSerializer, responses={201: s.RedemptionSerializer})
    def post(self, request: Request) -> Response:
        ser = s.RedeemSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        key = request.headers.get("Idempotency-Key") or uuid.uuid4().hex
        order = services.redeem(
            request.user,
            ser.validated_data["product"],
            quantity=ser.validated_data["quantity"],
            idempotency_key=key[:64],
            shipping=ser.validated_data.get("shipping"),
            note=ser.validated_data["note"],
        )
        return Response(
            s.RedemptionSerializer(order, context={"request": request}).data, status=status.HTTP_201_CREATED
        )


class RedemptionCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, pk: int) -> Response:
        order = get_object_or_404(Redemption, pk=pk)
        order = services.cancel_redemption(request.user, order)
        return Response(s.RedemptionSerializer(order, context={"request": request}).data)


class DonationListView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_scope = "write"

    def get(self, request: Request) -> Response:
        donations = selectors.donations_for_user(request.user)[:100]
        return Response({"results": s.DonationSerializer(donations, many=True).data})

    @extend_schema(request={"multipart/form-data": s.DonationWriteSerializer}, responses={201: s.DonationSerializer})
    def post(self, request: Request) -> Response:
        # Multipart: request.data merges fields and files; ListField reads repeated "photos" parts.
        ser = s.DonationWriteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        turnstile.verify(request, request.data.get("turnstile_token"))
        validated = dict(ser.validated_data)
        donation = services.submit_donation(request.user, validated, validated.pop("photos", []))
        return Response(s.DonationSerializer(donation).data, status=status.HTTP_201_CREATED)
