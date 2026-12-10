from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import render
from django.urls import reverse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .services.errors import RoutePlanError
from .services.planner import plan_trip


class RouteRequest(serializers.Serializer):
    start = serializers.CharField(max_length=120)
    finish = serializers.CharField(max_length=120)
    start_gallons = serializers.FloatField(
        default=0.0, min_value=0.0, max_value=settings.TRUCK_RANGE_MILES / settings.TRUCK_MPG
    )


class RouteView(APIView):
    """POST a start and finish, get the route, the cheapest fuel stops and the total cost."""

    def post(self, request):
        form = RouteRequest(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        try:
            plan = plan_trip(data["start"], data["finish"], data["start_gallons"])
        except RoutePlanError as exc:
            return Response({"error": str(exc)}, status=exc.status)
        return Response({"map_url": request.build_absolute_uri(_map_url(data)), **plan})


def map_view(request):
    """A web page that draws the same plan on a map."""
    form = RouteRequest(data=request.GET)
    context, status = {}, 200
    if not form.is_valid():
        context, status = {"error": "Add ?start=Dallas, TX&finish=Chicago, IL to the address."}, 400
    else:
        data = form.validated_data
        try:
            context["plan"] = plan_trip(data["start"], data["finish"], data["start_gallons"])
        except RoutePlanError as exc:
            context, status = {"error": str(exc)}, exc.status
    return render(request, "routing/map.html", context, status=status)


def _map_url(data):
    return f"{reverse('map')}?{urlencode(data)}"
