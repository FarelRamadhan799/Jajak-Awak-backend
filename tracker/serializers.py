from rest_framework import serializers
from .models import FoodItem, DailyFoodLog, Exercise, WorkoutLog, UserProfile

class UserProfileSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='user.first_name', required=False, allow_blank=True, read_only=True)
    age = serializers.ReadOnlyField()
    is_profile_complete = serializers.ReadOnlyField()

    class Meta:
        model = UserProfile
        exclude = ['user']
        read_only_fields = ['target_protein', 'target_carbs', 'target_calories', 'target_fats', 'age']

    def update(self, instance, validated_data):
        user_data = self.context['request'].data.get('user', {})

        if isinstance(user_data, dict) and 'first_name' in user_data:
            instance.user.first_name = user_data['first_name']
            instance.user.save()

        return super().update(instance, validated_data)



class FoodItemSerializer(serializers.ModelSerializer):
    created_by_email = serializers.SerializerMethodField()

    class Meta:
        model = FoodItem
        fields = '__all__'
        read_only_fields = ['created_by', 'created_at']

    def get_created_by_email(self, obj):
        return obj.created_by.email if obj.created_by else None

class DailyFoodLogSerializer(serializers.ModelSerializer):
    # Mengambil property kalkulasi otomatis dari model
    total_calories = serializers.ReadOnlyField()
    food_name = serializers.CharField(source='food_item.name', read_only=True)
    total_protein = serializers.ReadOnlyField()
    total_carbs = serializers.ReadOnlyField()
    total_fat = serializers.ReadOnlyField()
     
    class Meta:
        model = DailyFoodLog
        fields = '__all__'
        read_only_fields = ['user', 'date']

class ExerciseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exercise
        fields = '__all__'

class WorkoutLogSerializer(serializers.ModelSerializer):
    exercise = serializers.PrimaryKeyRelatedField(
        queryset=Exercise.objects.all(), required=False, allow_null=True
    )
    exercise_name = serializers.CharField(required=False, allow_blank=True)
    category = serializers.CharField(source='exercise.category', read_only=True)
    has_distance = serializers.BooleanField(source='exercise.has_distance', read_only=True)
    calories_burned = serializers.ReadOnlyField()
    
    class Meta:
        model = WorkoutLog
        fields = '__all__'
        read_only_fields = ['user']

    def validate(self, attrs):
        if not self.instance:
            has_exercise = bool(attrs.get('exercise'))
            has_custom_name = bool((attrs.get('exercise_name') or '').strip())
            if not has_exercise and not has_custom_name:
                raise serializers.ValidationError(
                    {"exercise_name": "Pilih gerakan dari daftar atau ketik nama latihan."}
                )
        return attrs

    def create(self, validated_data):
        custom_name = validated_data.pop('exercise_name', '').strip()
        has_dist = bool(validated_data.get('distance_km'))
        
        if not validated_data.get('exercise') and custom_name:
            exercise_obj = Exercise.objects.filter(name__iexact=custom_name).first()
            if not exercise_obj:
                exercise_obj = Exercise.objects.create(
                    name=custom_name,
                    category='cardio',
                    has_distance=True,
                )
            elif has_dist and not exercise_obj.has_distance:
                exercise_obj.has_distance = True
                exercise_obj.save(update_fields=['has_distance']) 
            validated_data['exercise'] = exercise_obj
        elif validated_data.get('exercise') and has_dist:
            exercise_obj = validated_data['exercise']
            if not exercise_obj.has_distance:
                exercise_obj.has_distance = True
                exercise_obj.save(update_fields=['has_distance'])
                
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop('exercise_name', None)
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.exercise:
            data['exercise_name'] = instance.exercise.name
        return data