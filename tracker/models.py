from django.db import models
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from datetime import date

# ==========================
# MODUL TRACKER NUTRISI
# ==========================

class FoodItem(models.Model):
    SOURCE_CHOICES = [
        ('off', 'Open Food Facts'),
        ('tkpi', 'TKPI (kemenkes)'),
        ('manual', 'Input Manual User'),
        ('scan', 'Scan AI'),
        ('admin', 'Ditambahkan Admin'),
    ]

    CATEGORY_CHOICES = [
            ('staple', 'Makanan Pokok'),
            ('protein', 'Lauk Protein'),
            ('veg', 'Sayur'),
            ('fruit', 'Buah'),
            ('dish', 'Hidangan Lengkap'),
            ('snack', 'Camilan'),
            ('drink', 'Minuman'),
            ('raw', 'Bahan Mentah'),
    ]


    external_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default='manual')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='custom_foods'
    )
    is_verified = models.BooleanField(default=False, help_text="True untuk data OFF/TKPI, False untuk input manual user")

    # Nutrisi per porsi standar
    serving_size_grams = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    calories = models.DecimalField(max_digits=6, decimal_places=2)
    protein = models.DecimalField(max_digits=6, decimal_places=2)
    carbs = models.DecimalField(max_digits=6, decimal_places=2)
    fat = models.DecimalField(max_digits=6, decimal_places=2)
    is_featured = models.BooleanField(default=False, help_text="Tampilkan sebagai makanan umum sebelum user mencari")
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES, blank=True, default='')

    def __str__(self):
        return f"{self.name} ({self.get_source_display()})"

class DailyFoodLog(models.Model):
    MEAL_CHOICES = [
        ('sarapan', 'Sarapan'),
        ('makan siang', 'Makan Siang'),
        ('makan malam', 'Makan Malam'),
        ('cemilan', 'Cemilan'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='food_logs')
    food_item = models.ForeignKey(FoodItem, on_delete=models.CASCADE)
    meal_type = models.CharField(max_length=20, choices=MEAL_CHOICES)
    amount_grams = models.DecimalField(max_digits=6, decimal_places=2)
    date = models.DateField(auto_now_add=True)

    @property
    def total_calories(self):
        return (self.amount_grams / self.food_item.serving_size_grams) * self.food_item.calories
    @property
    def total_protein(self):
        if self.food_item and self.food_item.protein:
            return (self.amount_grams / self.food_item.serving_size_grams) * self.food_item.protein
        return 0
    @property
    def total_carbs(self):
        if self.food_item and self.food_item.carbs:
            return (self.amount_grams / self.food_item.serving_size_grams) * self.food_item.carbs
        return 0
    @property
    def total_fat(self):
        if self.food_item and self.food_item.fat:
            return (self.amount_grams / self.food_item.serving_size_grams) * self.food_item.fat
        return 0

    def __str__(self):
        return f"{self.user.username} - {self.food_item.name} ({self.date})"

# ==========================
# MODUL JURNAL FITNESS
# ==========================
class Exercise(models.Model):
    CATEGORY_CHOICES = [
        ('chest', 'Chest'),
        ('back', 'Back'),
        ('shoulders', 'Shoulders'),
        ('arms',  'Arms'),
        ('legs', 'Legs'),
        ('glutes', 'glutes'),
        ('core', 'Core'),
        ('cardio', 'Cardio')
    ]
    external_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    video_id = models.CharField(max_length=50, blank=True, null=True)
    has_distance = models.BooleanField(
        default=False,
        help_text="True untuk kardio berbasis jarak (jogging, lari, sepeda); False untuk kardio stationer (switch kicks, battle rope)"
    )
    
    def __str__(self):
        return self.name

class WorkoutLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='workout_logs')
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE)
    date = models.DateField(default=date.today)

    # Detail Latihan beban
    sets = models.IntegerField(default=1)
    reps = models.IntegerField(default=0)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=2, default=0.0)

    # Detail latihan kardio
    duration_minutes = models.IntegerField(default=0)
    distance_km = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    manual_calories = models.IntegerField(null=True, blank=True)

    @property
    def calories_burned(self):
        if self.manual_calories is not None:
            return self.manual_calories
        
        if self.duration_minutes > 0:
            if self.exercise.category == 'cardio':
                weight = float(getattr(self.user.profile, 'weight', 0) or 65)
                if self.distance_km and self.distance_km > 0:
                    return round(weight * float(self.distance_km) * 1.036)
                return self.duration_minutes * 10
            return self.duration_minutes * 5
        
        elif self.sets > 0:
            return self.sets * 8

        return 0

    def __str__(self):
        return f"{self.user.username} - {self.exercise.name} ({self.date})"

class UserProfile(models.Model):
    GENDER_CHOICES = [
        ('M', 'Laki-laki'),
        ('F', 'Perempuan'),
    ]

    ACTIVITY_CHOICES = [
        ('sedentary', 'Sedentary (Jarang Olahraga)'),
        ('light', 'Lightly Active (Olahragar 1-3x/minggu)'),
        ('moderate', 'Moderately Active (Olahraga 3-5x/minggu)'),
        ('active', 'Very Active (Olahraga 6-7x/minggu)'),
    ]

    GOAL_CHOICES = [
        ('fat_loss', 'Fat Loss (Turun Berat Badan)'),
        ('slow_cut', 'Cutting Ringan'),
        ('recomp', 'Body Recomposition'),
        ('maintenance', 'Maintenance (Jaga Berat Badan)'),
        ('lean_bulk', 'Lean Bulk'),
        ('muscle_gain', 'Muscle Gain (Tambah Massa Otot)'),
        ('weight_gain', 'Weight Gain (Tambah Berat Badan)'),
    ]

    GOAL_RULES = {
        'fat_loss': (-500, 2.0),
        'slow_cut': (-250, 2.0),
        'recomp':   (0, 2.0),
        'maintenance': (0, 1.6),
        'lean_bulk': (+175, 1.8),
        'muscle_gain': (+300, 1.8),
        'weight_gain': (+500, 1.6),
    }

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, default='M')
    birthdate = models.DateField(null=True, blank=True)
    weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    height = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    activity_level = models.CharField(max_length=20, choices=ACTIVITY_CHOICES, default='sedentary')
    goal = models.CharField(max_length=20, choices=GOAL_CHOICES, default='maintenance')
    target_calories = models.IntegerField(default=2000)
    target_protein = models.IntegerField(default=150)
    target_carbs = models.IntegerField(default=200)
    target_fat = models.IntegerField(default=65)

    @property
    def age(self):
        if self.birthdate:
            today = date.today()
            return today.year - self.birthdate.year - ((today.month, today.day) < (self.birthdate.month, self.birthdate.day))
        return 0

    @property
    def is_profile_complete(self):
        return bool(self.weight and self.height and self.birthdate)
    
    def calculate_nutrition_targets(self):
        current_age = self.age

        if self.weight and self.height and current_age > 0:
            w = float(self.weight)
            h = float(self.height)
            a = float(current_age)

            # hitung BMR dengan rumus Mifflin-St Jeor
            if self.gender == 'M':
                bmr = (10 * w) + (6.25 * h) - (5 * a) + 5
            else:
                bmr = (10 * w) + (6.25 * h) - (5 * a) - 161

            # hitung TDEE 
            activity_multipliers = {
                'sedentary': 1.2,
                'light': 1.375,
                'moderate': 1.55,
                'active': 1.725
            }
            tdee = bmr * activity_multipliers.get(self.activity_level, 1.2)

            delta, protein_per_kg = self.GOAL_RULES.get(self.goal, (0, 1.6))
            self.target_calories = max(int(tdee + delta), int(bmr))

            self.target_protein = int(w * protein_per_kg)
            self.target_fat = int ((self.target_calories * 0.25) / 9)
            carb_kcal = self.target_calories - self.target_protein * 4 - self.target_fat * 9
            self.target_carbs = max(int(carb_kcal / 4), 0)

            # distribusi makronutrisi standar: P 30%, F 25%, C 45%
            # 1g P = 4Kcal, 1g C = 4Kcal, 1g F = 9Kcal
            self.target_protein = int((self.target_calories * 0.30) / 4)
            self.target_fat = int((self.target_calories * 0.25) / 9)
            self.target_carbs = int((self.target_calories * 0.45) / 4)

    def save(self, *args, **kwargs):
        self.calculate_nutrition_targets()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Profil: {self.user.username}"

class WeightLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    weight = models.DecimalField(max_digits=5, decimal_places=2)
    date = models.DateField(default=date.today)

    class Meta:
        ordering = ['date']

    def __str__(self):
        return f"{self.user.username} - {self.weight}kg ({self.date})"


#signal
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    try:
        instance.userprofile.save()
    except UserProfile.DoesNotExist:
        UserProfile.objects.create(user=instance)
