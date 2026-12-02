from django.shortcuts import render
from django.db.models import Q, Count, Sum
from rest_framework import viewsets, generics, permissions, filters, status
from .models import FoodItem, DailyFoodLog, Exercise, WorkoutLog, UserProfile, WeightLog
from .serializers import FoodItemSerializer, DailyFoodLogSerializer, ExerciseSerializer, WorkoutLogSerializer, UserProfileSerializer
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.response import Response
from rest_framework.views import APIView
from .services import search_openfoodfacts
from .permissions import IsAdminOrReadOnly
from datetime import date, timedelta, datetime


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def search_external_food(request):
    query = request.GET.get('q','')

    if not query:
        return Response({"error": "Parameter 'q' tidak boleh kosong"}, status=400)

    results = search_openfoodfacts(query)
    if isinstance(results, list):
        return Response({"results": results})
    
    return Response(results)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def daily_summary(request):
    #ambil tanggal
    target_date = request.GET.get('date', date.today().isoformat())
    #ambil semua log makanan pada tanggal tersebut
    logs = DailyFoodLog.objects.filter(user=request.user, date=target_date).select_related('food_item')
    total_cals = 0
    total_pro = 0
    total_carbs = 0
    total_fat = 0

    for log in logs:
        ratio = float(log.amount_grams) / float(log.food_item.serving_size_grams)

        total_cals += ratio * float(log.food_item.calories)
        total_pro += ratio * float(log.food_item.protein)
        total_carbs += ratio * float(log.food_item.carbs)
        total_fat += ratio * float(log.food_item.fat)
    
    #ambil target harian dari profil
    try:
        profile = UserProfile.objects.get(user=request.user)
        target_cal = profile.target_calories
        target_pro = profile.target_protein
        target_carbs = profile.target_carbs
        target_fat = profile.target_fat
        profile_complete = profile.is_profile_complete
    except UserProfile.DoesNotExist:
        target_cal = target_pro = target_carbs = target_fat = 0
        profile_complete = False

    workouts = WorkoutLog.objects.filter(user=request.user, date=target_date)
    total_burned = sum(workout.calories_burned for workout in workouts)
    net_calories = total_cals - total_burned
    remaining_cals = target_cal - net_calories

    return Response({
        "user_name": request.user.first_name,
        "date": target_date,
        "is_profile_complete": profile_complete,
        "calories": {
            "consumed": round(total_cals),
            "target": target_cal,
            "remaining": remaining_cals,
            "burned": total_burned,
            "net": net_calories
        },
        "macros": {
            "protein": {"consumed" : round(total_pro), "target": target_pro},
            "carbs": {"consumed": round(total_carbs), "target": target_carbs},
            "fat": {"consumed": round(total_fat), "target": target_fat},
        }
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def last_workout_record(request):
    exercise_id = request.GET.get('exercise_id')

    if not exercise_id:
        return Response({"error": "Parameter exercise_id diperlukan"}, status=400)

    last_log = WorkoutLog.objects.filter(
        user=request.user,
        exercise_id=exercise_id
    ).order_by('-date', '-id').first()

    if last_log:
        return Response({
            "found": True,
            "date": last_log.date,
            "weight_kg": last_log.weight_kg,
            "sets": last_log.sets,
            "reps": last_log.reps,
        })

    return Response({"found": False})

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def weekly_workout_volume(request):
    today = date.today()
    history = []

    for i in range(6, -1, -1):
        target_date = today - timedelta(days=i)

        logs = WorkoutLog.objects.filter(user=request.user, date=target_date)

        total_volume = 0
        for log in logs:
            total_volume += (log.sets * log.reps * float(log.weight_kg))

        history.append({
            "day": target_date.strftime("%a"),
            "date": target_date.isoformat(),
            "volume": round(total_volume),
        })

    return Response(history)

@api_view(['GET', 'POST'])
@permission_classes([permissions.IsAuthenticated])
def weight_trend(request):
    if request.method == 'POST':
        new_weight = request.data.get('weight')
        input_date = request.data.get('date')

        if not new_weight:
            return Response({"error": "Berat badan diperlukan"}, status=400)

        if input_date:
            record_date = datetime.strptime(input_date, '%Y-%m-%d').date()
        else:
            record_date = date.today()

        WeightLog.objects.update_or_create(
            user=request.user,
            date=record_date,
            defaults={'weight': new_weight}
        )

        if record_date >= date.today():
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            profile.weight = new_weight
            profile.save()

        return Response({"message": "Berat badan berhasil dicatat"})

    # Ambil 365 catatan TERBARU, lalu balik urutannya agar kronologis (lama -> baru) untuk grafik
    recent_logs = list(
        WeightLog.objects.filter(user=request.user).order_by('-date', '-id')[:365]
    )
    recent_logs.reverse()

    chart_data = [
        {
            "date": log.date.isoformat(),
            "weight": float(log.weight)
        } for log in recent_logs
    ]

    return Response(chart_data)

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def calorie_history_trend(request):
    today = date.today()
    history = []

    try:
        target_cal = request.user.profile.target_calories
    except:
        target_cal = 0

    for i in range(6, -1, -1):
        target_date = today -timedelta(days=i)

        logs = DailyFoodLog.objects.filter(user=request.user, date=target_date)

        total_cals = 0
        for log in logs:
            ratio = float(log.amount_grams) / float(log.food_item.serving_size_grams)
            total_cals += ratio * float(log.food_item.calories)

        history.append({
            "date": target_date.strftime("%d %b"),
            "consumed": round(total_cals),
            "target": target_cal
        })

    return Response(history)

class FoodItemViewSet(viewsets.ModelViewSet):
    queryset = FoodItem.objects.all()
    serializer_class = FoodItemSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = ['name']

    def get_permissions(self):
        if self.action in ('update', 'partial_update', 'destroy', 'stats'):
            return [permissions.IsAdminUser()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = FoodItem.objects.select_related('created_by')
        user = self.request.user

        source = self.request.query_params.get('source')
        is_verified = self.request.query_params.get('is_verified')
        is_featured = self.request.query_params.get('is_featured')

        if source and source != 'all':
            qs = qs.filter(source=source)
        if is_verified is not None:
            qs = qs.filter(is_verified=is_verified.lower() == 'true')
        if is_featured is not None:
            qs = qs.filter(is_featured=is_featured.lower() == 'true')

        if user.is_staff:
            return qs.order_by('-id')
        
        return qs.filter(
            Q(source__in=['tkpi', 'off', 'admin']) |
            Q(source__in=['manual', 'scan'], created_by=user)
        ).order_by('name')

    @action(detail=False, methods=['get'])
    def stats(self, request):
        total = FoodItem.objects.count()
        featured_qs = FoodItem.objects.filter(is_featured=True)
        by_source = FoodItem.objects.values('source').annotate(count=Count('id'))

        counts = {
            'all': total,
            'featured_count': featured_qs.count(),
            'featured_items': FoodItemSerializer(featured_qs.order_by('-id')[:5], many=True).data,
        }
        for item in by_source:
            counts[item['source']] = item['count']

        return Response(counts)

    def perform_create(self, serializer):
        user = self.request.user
        source = self.request.data.get('source', 'manual')
        external_id = self.request.data.get('external_id')

        if source == 'off' and external_id:
            obj, _= FoodItem.objects.get_or_create(
                external_id=external_id,
                defaults={**serializer.validated_data, 'source': 'off', 'is_verified': True, 'is_featured': False, 'created_by': user,}
            )
            serializer.instance = obj
            return
        if user.is_staff:
            allowed = ('manual', 'scan', 'admin', 'tkpi', 'off')
            serializer.save(
                created_by=user,
                source=source if source in allowed else 'admin',
                is_verified=(source in ('admin', 'tkpi', 'off')),
            )
        else:
            serializer.save(created_by=user, source=source if source in ('manual', 'scan') else 'manual', is_featured=False, is_verified=False,)

    @action(detail=False, methods=['get'])
    def featured(self, request):
        foods = FoodItem.objects.filter(is_featured=True).order_by('name')

        page = self.paginate_queryset(foods)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(foods, many=True)
        return Response(serializer.data)

class DailyFoodLogViewSet(viewsets.ModelViewSet):
    serializer_class = DailyFoodLogSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # isolasi data
        queryset = DailyFoodLog.objects.filter(user=self.request.user).select_related('food_item')
        target_date = self.request.query_params.get('date', None)

        if target_date is not None:
            queryset = queryset.filter(date=target_date)
        return queryset

    def perform_create(self, serializer):
        #Otomatis isi kolom 'user' dengan user yang sedang login saat menyimpan
        serializer.save(user=self.request.user)

class ExerciseViewSet(viewsets.ModelViewSet):
    queryset = Exercise.objects.all().order_by('-id')
    serializer_class = ExerciseSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = ['name']

    def get_queryset(self):
        qs = super().get_queryset()
        category = self.request.query_params.get('category')
        if category and category != 'all':
            qs = qs.filter(category=category)
        return qs

class WorkoutLogViewSet(viewsets.ModelViewSet):
    serializer_class = WorkoutLogSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = WorkoutLog.objects.filter(user=self.request.user).select_related('exercise')

        target_date = self.request.query_params.get('date', None)
        if target_date is not None:
            queryset = queryset.filter(date=target_date)
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

class ExerciseHistoryView(generics.ListAPIView):
    serializer_class = WorkoutLogSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        exercise_id = self.kwargs.get('exercise_id')
        seven_days_ago = date.today() - timedelta(days=7)

        return (
            WorkoutLog.objects.filter(
                user=self.request.user,
                exercise_id=exercise_id,
                date__gte=seven_days_ago,  # Hapus baris ini jika ingin menampilkan 7 sesi terakhir kapan pun tanggalnya
            )
            .select_related('exercise')
            .order_by('-date', '-id')[:7]
        )

class UserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        profile, created = UserProfile.objects.get_or_create(user=self.request.user)
        return profile

    def perform_update(self, serializer):
        new_name = self.request.data.get('name')
        if new_name is not None:
            self.request.user.first_name = new_name
            self.request.user.save()
        profile = serializer.save()

        if profile.weight:
            WeightLog.objects.update_or_create(
                user=self.request.user,
                date=date.today(),
                defaults={'weight': profile.weight}
            )

        
# Create your views here.
