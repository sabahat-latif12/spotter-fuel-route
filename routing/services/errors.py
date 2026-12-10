class RoutePlanError(Exception):
    """A problem we can explain to the API user. Carries the HTTP status to return."""

    status = 400


class LocationNotFound(RoutePlanError):
    status = 400


class NoFuelInRange(RoutePlanError):
    """There is a stretch of road longer than the truck's range with no station."""

    status = 422


class RoutingServiceError(RoutePlanError):
    """The external routing API failed or timed out."""

    status = 502
