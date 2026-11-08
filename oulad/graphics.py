from math import isfinite
from statistics import NormalDist, StatisticsError, correlation

from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .models import Enrollment

# Связывает идентификаторы и подписи показателей с полями Django ORM.
METRICS = {
    "total_clicks": ("VLE clicks", "total_clicks"),
    "mean_score": ("Mean assessment score", "mean_score"),
    "studied_credits": ("Studied credits", "studied_credits"),
    "previous_attempts": ("Previous attempts", "previous_attempts"),
    "course_length": ("Presentation length (days)", "presentation__length_days"),
    "registration_day": ("Registration day", "registration__registered_day"),
}


# Проверяет, что значение присутствует и конечно.
def is_observed(value):
    return value is not None and isfinite(value)


# Распределяет наблюдения по равным интервалам и считает частоты.
def distribution(values, bins):
    if not values:
        return {"bins": []}

    low, high = min(values), max(values)
    # Для одинаковых значений создаёт один интервал ненулевой ширины.
    if low == high:
        return {"bins": [{"start": low - 0.5, "end": high + 0.5, "count": len(values)}]}

    width = (high - low) / bins
    counts = [0] * bins
    for value in values:
        # Максимальное значение включается в последний интервал.
        counts[min(bins - 1, int((value - low) / width))] += 1

    return {"bins": [
        {"start": low + i * width, "end": high if i == bins - 1 else low + (i + 1) * width,
         "count": count}
        for i, count in enumerate(counts)
    ]}


# Возвращает точки эмпирических процентилей или нормального Q–Q.
def quantiles(values, mode):
    values.sort()
    size = len(values)
    points = min(size, 101)
    normal = NormalDist()
    result = []
    for index in range(points):
        # Для Q–Q берёт внутренние вероятности, чтобы получить конечные квантили.
        if mode == "normal":
            probability = (index + 0.5) / points
            x = normal.inv_cdf(probability)
        else:
            probability = index / (points - 1) if points > 1 else 0.5
            x = probability * 100
        # Интерполирует наблюдаемый квантиль между соседними значениями.
        position = probability * (size - 1)
        left = int(position)
        right = min(left + 1, size - 1)
        y = values[left] + (position - left) * (values[right] - values[left])
        result.append({"x": x, "y": y})
    return {"points": result}


# Вычисляет симметричную матрицу коэффициентов Пирсона и числа наблюдений.
def correlation_matrix(metrics):
    fields = [METRICS[metric][1] for metric in metrics]
    data = list(Enrollment.objects.values_list(*fields))
    matrix = [[None for _ in metrics] for _ in metrics]
    for i in range(len(metrics)):
        for j in range(i, len(metrics)):
            # Для каждой ячейки берёт только записи с обоими значениями.
            pairs = [(row[i], row[j]) for row in data if is_observed(row[i]) and is_observed(row[j])]
            coefficient = None
            if len(pairs) >= 2:
                left, right = zip(*pairs)
                try:
                    coefficient = max(-1, min(1, correlation(left, right)))
                # Коэффициент для постоянного показателя остаётся неопределённым.
                except StatisticsError:
                    pass
            cell = {"value": coefficient, "count": len(pairs)}
            matrix[i][j] = matrix[j][i] = cell
    return {"metrics": metrics, "matrix": matrix}


# Проверяет параметры и возвращает справочник или данные запрошенного графика.
@require_safe
def graphics(request):
    chart = request.GET.get("chart")
    if chart is None:
        return JsonResponse({
            "metrics": [{"id": key, "label": label} for key, (label, _) in METRICS.items()],
        })

    if chart == "correlation":
        metrics = request.GET.getlist("metric") or list(METRICS)
        if len(metrics) < 2 or len(set(metrics)) != len(metrics) or any(key not in METRICS for key in metrics):
            return JsonResponse({"error": "Select at least two different supported metrics."}, status=400)
        return JsonResponse(correlation_matrix(metrics))

    if chart not in {"histogram", "quantile"}:
        return JsonResponse({"error": "Unsupported chart."}, status=400)

    metric = request.GET.get("metric", "total_clicks")
    if metric not in METRICS:
        return JsonResponse({"error": "Unsupported metric."}, status=400)

    if chart == "histogram":
        try:
            bins = int(request.GET.get("bins", 20))
        except ValueError:
            bins = 0
        if not 1 <= bins <= 60:
            return JsonResponse({"error": "Choose between 1 and 60 bins."}, status=400)
    else:
        mode = request.GET.get("mode", "empirical")
        if mode not in {"empirical", "normal"}:
            return JsonResponse({"error": "Unsupported quantile mode."}, status=400)

    # Загружает выбранный столбец и исключает пропуски перед расчётом.
    field = METRICS[metric][1]
    values = [value for value in Enrollment.objects.values_list(field, flat=True) if is_observed(value)]
    chart_data = distribution(values, bins) if chart == "histogram" else quantiles(values, mode)
    return JsonResponse({"count": len(values), **chart_data})
