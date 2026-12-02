from django.contrib import admin
from .models import FoodItem, DailyFoodLog, UserProfile, Exercise, WorkoutLog

@admin.register(FoodItem)
class FoodItemAdmin(admin.ModelAdmin):
    list_display = ['name', 'source', 'created_by', 'is_verified', 'created_at', 'serving_size_grams', 'calories', 'protein', 'carbs', 'fat', 'is_featured']
    list_filter = ['source', 'is_verified', 'is_featured']
    list_editable = ['is_featured', 'source']
    search_fields = ['name']
    ordering = ['-id']

@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'video_id')
    list_filter = ('category',)
    search_fields = ('name',)

admin.site.register(DailyFoodLog)
admin.site.register(UserProfile)
admin.site.register(WorkoutLog)
# Register your models here.
