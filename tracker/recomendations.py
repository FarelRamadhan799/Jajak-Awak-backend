from datetime import date, timedelta, datetime
from django.db.models import Q, Count
from rest_framework import permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from .models import DailyFoodLog, Exercise, FoodItem, UserProfile, WorkoutLog
import random

MEAL_CATS = {
    'sarapan':     ['dish', 'staple', 'fruit', 'drink', 'protein'],
    'makan siang': ['dish', 'staple', 'protein', 'veg'],
    'cemilan':     ['fruit', 'snack', 'drink'],
    'makan malam': ['dish', 'protein', 'veg', 'staple'],
}
EXCLUDE_WORDS = ('mentah', 'raw', 'tanpa kulit', 'bubuk', 'isolate', 'whey', 'protein bar', 'high protein', 'suplemen')

FOOD_STYLE = {
    'fat_loss': 'cut', 'slow_cut': 'cut',
    'recomp': 'protein', 'lean_bulk': 'protein', 'muscle_gain': 'protein',
    'weight_gain': 'dense', 'maintenance': 'balanced',
}
DEFICIT_GOALS = {'fat_loss', 'slow_cut'}

TRAINING = {
    'fat_loss': ('3 set x 12-15 repetisi', 25),
    'slow_cut': ('3 set x 10-12 repetisi', 20),
    'recomp': ('3-4 set x 8-12 repetisi', 15),
    'maintenance': ('3 set x 10-12 repetisi', 15),
    'lean_bulk': ('4 set x 6-10 repetisi', 10),
    'muscle_gain': ('4 set x 6-10 repetisi', 10),
    'weight_gain': ('3-4 set x 6-10 repetisi', 10),
}

DEFAULT_SETS_REPS = {
    'fat_loss': (3, 12), 'slow_cut': (3, 10), 'recomp': (3, 10),
    'maintenance': (3, 10), 'lean_bulk': (4, 8), 'muscle_gain': (4, 8), 'weight_gain': (3, 8),
}

WEEKLY_TARGET ={'sedentary': 2, 'light': 3, 'moderate': 4, 'active': 5}
STRENGTH = ['chest', 'back', 'legs', 'core']
CATEGORY_LABEL = {'chest': 'Dada', 'back': 'Punggung', 'legs': 'Kaki', 'core': 'Core', 'cardio': 'Kardio'}

def current_meal():
    h = datetime.now().hour
    return 'sarapan' if h < 11 else 'makan siang' if h < 15 else 'cemilan' if h < 18 else 'makan malam'

def consumed_today(user, day):
    totals = {'calories': 0.0, 'protein': 0.0, 'carbs': 0.0, 'fat': 0.0}
    eaten = set()
    for log in DailyFoodLog.objects.filter(user=user, date=day).select_related('food_item'):
        f = log.food_item
        ratio = float(log.amount_grams) / (float(f.serving_size_grams) or 100)
        for k in totals:
            totals[k] += ratio * float(getattr(f, k))
        eaten.add(f.id)
    return totals, eaten

def recommend_foods(user, goal, rem_cal, rem_pro, eaten, today, limit=6):
    style = FOOD_STYLE.get(goal, 'balanced')
    meal = current_meal()
    preferred = MEAL_CATS[meal]

    qs = (
        FoodItem.objects.filter(
            Q(source__in=['tkpi', 'admin']) | Q(source__in=['manual', 'scan'], created_by=user),
            calories__gt=0,
            serving_size_grams__gte=30,
        )
        .exclude(id__in=eaten)
        .exclude(category='raw')[:500]
    )

    freq = dict(
        DailyFoodLog.objects.filter(user=user, date__gte=today - timedelta(days=30))
        .values_list('food_item_id').annotate(n=Count('id'))
    )

    rng = random.Random(f'{user.id}-{today}-{meal}')
    scored = []
    for f in qs:
        name = f.name.lower()
        if not f.category and any(w in name for w in EXCLUDE_WORDS):
            continue

        cal, pro = float(f.calories), float(f.protein)
        if rem_cal <= 0:
            if cal > 120:
                continue
            cal_ratio = 0
        else:
            if cal > rem_cal * 1.15:
                continue
            cal_ratio = cal / rem_cal
        density = min(pro / cal * 100, 12)
        pro_fit = min(pro, max(rem_pro, 0)) / max(rem_pro, 1)

        if style == 'cut':
            score = density + pro_fit * 8 - cal_ratio * 3
        elif style == 'protein':
            score = pro_fit * 10 + density * 0.5
        elif style == 'dense':
            score = cal_ratio * 10 + pro_fit * 4
        else:
            score = pro_fit * 6 - abs(cal_ratio - 0.3) * 5

        if f.category in preferred:
            score += 6 - preferred.index(f.category)
        elif f.category:
            score -= 4
        score += min(freq.get(f.id, 0), 5) * 1.15
        if f.is_verified:
            score += 1
        score += rng.random() * 6
        scored.append((score, f))

    scored.sort(key=lambda x: x[0], reverse=True)

    reasons = {
        'cut': 'Protein tinggi dengan kalori ringan, membantu kenyang saat defisit.',
        'protein': 'Membantu memenuhi sisa target protein hari ini.',
        'dense': 'Padat kalori, membantu mencapai surplus harian.',
        'balanced': 'Porsinya pas dengan sisa kalori hari ini.',
    }

    result, seen_names, seen_words, per_cat = [], set(), set(), {}
    for _, f in scored:
        key = f.name.strip().lower()
        first = key.split()[0] if key.split() else key
        if key in seen_names or first in seen_words:
            continue
        if f.category and per_cat.get(f.category, 0) >= 2:
            continue
        seen_names.add(key)
        seen_words.add(first)
        per_cat[f.category] = per_cat.get(f.category, 0) + 1
        result.append({
            'id': f.id,
            'name': f.name,
            'serving_size_grams': float(f.serving_size_grams),
            'calories': float(f.calories),
            'protein': float(f.protein),
            'carbs': float(f.carbs),
            'fat': float(f.fat),
            'reason': reasons[style],
        })
        if len(result) >= limit:
            break
    return result

def recommend_workout(user, goal, activity_level, today):
    scheme, cardio_min = TRAINING.get(goal, TRAINING['maintenance'])
    week_target = WEEKLY_TARGET.get(activity_level, 3)

    logs = list(
        WorkoutLog.objects.filter(user=user, date__gte=today - timedelta(days=14)).select_related('exercise')
    )
    last = {}
    for l in logs:
        cat = l.exercise.category
        last[cat] = max(last.get(cat, l.date), l.date)

    def days_since(cat):
        return (today - last[cat]).days if cat in last else 99

    week_sessions = len({l.date for l in logs if l.date > today - timedelta(days=7)})
    trained_today = any(l.date == today for l in logs)

    base = {'week_sessions': week_sessions, 'week_target': week_target}

    if trained_today:
        return {**base, 'rest': True, 'message': 'Latihan hari ini sudah tercatat. Pastikan cukup tidur dan makan protein.'}
    if week_sessions >= 6:
        return {**base, 'rest': True, 'message': 'Anda sudah berlatih 6 hari dalam seminggu. Ambil hari istirahat agar otot pulih.'}

    ready = [c for c in STRENGTH if days_since(c) >= 2]
    cardio_pref = goal in DEFICIT_GOALS and days_since('cardio') >= 2

    if cardio_pref or (not ready and days_since('cardio') >= 1):
        focus = 'cardio'
    elif ready:
        focus = max(ready, key=days_since)
    else:
        return {**base, 'rest': True, 'message': 'Semua kelompok otot baru dilatih. Hari istirahat atau jalan santai 20 menit baik untuk pemulihan.'}

    exercises = [
        {'id': e.id, 'name': e.name, 'video_id': e.video_id}
        for e in Exercise.objects.filter(category=focus).order_by('?')[:7]
    ]
    sets, reps = DEFAULT_SETS_REPS.get(goal, (3, 10))
    return {
        **base,
        'rest': False,
        'focus': focus,
        'focus_label': CATEGORY_LABEL[focus],
        'scheme': f'{cardio_min} menit, intensitas sedang' if focus == 'cardio' else scheme,
        'default_sets': sets,
        'default_reps': reps,
        'cardio_minutes': cardio_min,
        'exercises': exercises,
        'message': (
            f'{CATEGORY_LABEL[focus]} terakhir dilatih '
            + ('belum pernah tercatat.' if days_since(focus) == 99 else f'{days_since(focus)} hari lalu.')
        ),
    }

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def recommendations(request):
    user = request.user
    profile = UserProfile.objects.filter(user=user).first()
    if not profile or not profile.is_profile_complete:
        return Response({'needs_profile': True})

    today = date.today()
    goal = profile.goal
    caution = None

    if profile.age and profile.age < 18 and goal in DEFICIT_GOALS:
        goal = 'maintenance'
        caution = 'Untuk usia di bawah 18 tahun, direkomendasikan untuk tidak memakai defisit kalori. Konsultasikan target Anda dengan dokter atau ahli gizi.'

    consumed, eaten = consumed_today(user, today)
    rem_cal = profile.target_calories - consumed['calories']
    rem_pro = profile.target_protein - consumed['protein']

    return Response({
        'needs_profile': False,
        'goal': profile.goal,
        'caution': caution,
        'remaining': {
            'calories': round(rem_cal),
            'protein': round(rem_pro),
            'carbs': round(profile.target_carbs - consumed['carbs']),
            'fat': round(profile.target_fat - consumed['fat']),
        },
        'foods': recommend_foods(user, goal, rem_cal, rem_pro, eaten, today),
        'workout': recommend_workout(user, goal, profile.activity_level, today),
    })