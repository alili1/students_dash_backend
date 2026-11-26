from django.urls import path

from oulad.graphics import graphics
from oulad.approximations import approximations
from oulad.views import dashboard, options

# Связывает JSON-эндпоинты с обработчиками данных, фильтров и графиков.
urlpatterns = [
    path("api/approximations/", approximations, name="approximations"),
    path("api/options/", options, name="options"),
    path("api/dashboard/", dashboard, name="dashboard"),
    path("api/graphics/", graphics, name="graphics"),
]
