from math import sqrt, isfinite

from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .models import Enrollment


# Метод наименьших квадратов с QR-разложением и повторной ортогонализацией.
def fit_polynomial(clicks, values, degree):
    center = (min(clicks) + max(clicks)) / 2
    scale = (max(clicks) - min(clicks)) / 2
    if scale == 0:
        raise ValueError("At least six distinct click totals are required.")
    z = [(click - center) / scale for click in clicks]
    columns = [[value ** power for value in z] for power in range(degree + 1)]
    q = []
    r = [[0.0] * (degree + 1) for _ in columns]
    for j, column in enumerate(columns):
        vector = column[:]
        for _ in range(2):
            for i, basis in enumerate(q):
                projection = sum(a * b for a, b in zip(basis, vector))
                r[i][j] += projection
                vector = [a - projection * b for a, b in zip(vector, basis)]
        norm = sqrt(sum(value * value for value in vector))
        if norm < 1e-12:
            raise ValueError("Not enough independent observations.")
        r[j][j] = norm
        q.append([value / norm for value in vector])
    rhs = [sum(a * b for a, b in zip(basis, values)) for basis in q]
    coefficients = [0.0] * len(columns)
    for i in range(degree, -1, -1):
        coefficients[i] = (rhs[i] - sum(r[i][j] * coefficients[j]
                                       for j in range(i + 1, degree + 1))) / r[i][i]

    def predict(clicks):
        x = (clicks - center) / scale
        result = 0.0
        for coefficient in reversed(coefficients):
            result = result * x + coefficient
        return result

    return coefficients, center, scale, predict


@require_safe
def approximations(request):
    enrollments = Enrollment.objects.filter(mean_score__isnull=False)
    for parameter, field in {
        "module": "presentation__module_code", "presentation": "presentation__presentation_code",
        "outcome": "final_result", "age": "age_band",
    }.items():
        if request.GET.get(parameter):
            enrollments = enrollments.filter(**{field: request.GET[parameter]})
    rows = list(enrollments.order_by("total_clicks", "pk").values_list("total_clicks", "mean_score"))
    if len({clicks for clicks, score in rows}) < 6:
        return JsonResponse({"error": "At least six distinct click totals with recorded scores are required."}, status=400)
    clicks, scores = map(list, zip(*rows))
    if not all(isfinite(score) for score in scores):
        return JsonResponse({"error": "Recorded scores must be finite."}, status=400)
    curve_clicks = [clicks[0] + (clicks[-1] - clicks[0]) * i / 200 for i in range(201)]
    mean_score = sum(scores) / len(scores)
    variation = sum((score - mean_score) ** 2 for score in scores)
    models = []
    for degree in range(1, 6):
        try:
            coefficients, center, scale, predict = fit_polynomial(clicks, scores, degree)
        except ValueError as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        fitted = [predict(value) for value in clicks]
        curve = [predict(value) for value in curve_clicks]
        squared_error = sum((actual - estimate) ** 2 for actual, estimate in zip(scores, fitted))
        if not all(isfinite(value) for value in fitted + curve + coefficients):
            return JsonResponse({"error": "Numerical overflow. Choose a different cohort."}, status=400)
        models.append({
            "degree": degree, "coefficients": coefficients, "center": center, "scale": scale,
            "curve": curve, "rmse": sqrt(squared_error / len(scores)),
            "r2": 1 - squared_error / variation if variation else None,
        })
    return JsonResponse({
        "count": len(rows), "clicks": clicks, "scores": scores,
        "curve_clicks": curve_clicks, "models": models, "metrics_on": "training",
    }, json_dumps_params={"allow_nan": False})
