from app.core.errors import ApiError


def upstream():
    return ApiError(502, "PLACES_UPSTREAM_ERROR", "Places provider returned an invalid response.")


def unavailable():
    return ApiError(503, "PLACES_UNAVAILABLE", "Places provider unavailable.")


def missing():
    return ApiError(404, "PLACE_NOT_FOUND", "Place not found.")
