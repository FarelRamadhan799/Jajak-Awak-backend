from django.contrib.auth.models import AbstractUser
from django.db import models

class CustomUser(AbstractUser):
    email = models.EmailField(unique=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.email

    @property 
    def bmr(self):
        if not all([self.weight_kg, self.height_cm, self.age, self.gender]):
            return 0

        # rumus Mifflin-St Jeor
        base = (10 * self.weight_kg) + (6.25 * self.height_cm) - (5 * self.age)
        if self.gender == 'M':
            return round(base + 5)
        else: # 'F' (wanita)
            return round(base - 161)

    @property
    def tdee(self):
        if not self.bmr:
            return 0

        # faktor pengali berdasarkan aktivitas
        multipliers = {
            'sedentary': 1.2,
            'light': 1.375,
            'moderate': 1.55,
            'active': 1.725
        }
        multiplier = multipliers.get(self.activity_level, 1.2)
        return round(self.bmr * multiplier)

    @property 
    def target_calories(self):
        if not self.tdee:
            return 0

        # hitung surplus/defisit berdasarkan target
        if self.goal == 'fat_loss':
            return self.tdee - 500
        elif self.goal == 'muscle_gain':
            return self.tdee + 300
        else:
            return self.tdee
# Create your models here.
