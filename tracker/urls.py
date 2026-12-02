from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import FoodItemViewSet, DailyFoodLogViewSet, ExerciseViewSet, WorkoutLogViewSet, UserProfileView, ExerciseHistoryView, search_external_food, daily_summary,last_workout_record, weekly_workout_volume, weight_trend, calorie_history_trend
from .scan_view import FoodScanView
from .admin_ai_views import FoodEstimateView, FoodReviewView
from .recomendations import recommendations
from .gpx_view import ParseGPXView

router = DefaultRouter()
router.register(r'foods', FoodItemViewSet)
router.register(r'food-logs', DailyFoodLogViewSet, basename='food-log')
router.register(r'exercise', ExerciseViewSet, basename='exercise')
router.register(r'workout-logs', WorkoutLogViewSet, basename='workout-log')

urlpatterns = [
    path('profile/', UserProfileView.as_view(), name='user-profile'),
    path('search-food/', search_external_food, name='search-external-food'),
    path('summary/', daily_summary, name='daily_summary'),
    path('workout/last-record/', last_workout_record, name='last-workout-record'),
    path('history/workout-volume/', weekly_workout_volume, name='history-workout-volume'),
    path('history/calorie-trend/', calorie_history_trend, name='history-calorie-trend'),
    path('workout-logs/history/<int:exercise_id>/', ExerciseHistoryView.as_view(), name='exercise-history'),
    path('weight-trend/', weight_trend, name='weight-trend'),
    path('scan/', FoodScanView.as_view(), name='food-scan'),
    path('admin-ai/estimate/', FoodEstimateView.as_view(), name='admin-ai-estimate'),
    path('admin-ai/review/', FoodReviewView.as_view(), name='admin-ai-review'),
    path('recommendations/', recommendations, name='recommendations'),
    path('workouts/parse-gpx/', ParseGPXView.as_view(), name='parse-gpx'),
    path('', include(router.urls))
]