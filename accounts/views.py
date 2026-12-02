from django.shortcuts import render
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import CustomUser
from .serializers import RegisterSerializer, UserDetailSerializer, CustomTokenObtainPairSerializer, AdminUserSerializer

class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer

class AdminUserListView(generics.ListAPIView):
    queryset = CustomUser.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [permissions.IsAdminUser]

class AdminUserDetailView(generics.RetrieveUpdateAPIView):
    queryset = CustomUser.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [permissions.IsAdminUser]

    def perform_update(self, serializer):
        target = serializer.instance
        actor = self.request.user

        if target == actor:
            if self.request.data.get('is_active') is False:
                raise ValidationError("Anda tidak bisa menonaktifkan akun Anda sendiri.")
            if self.request.data.get('is_staff') is False:
                raise ValidationError("Anda tidak bisa mencabut akses  admin Anda sendiri.")

        if (target.is_superuser or target.is_staff) and not actor.is_superuser:
            raise ValidationError("Hanya superuser yang boleh mengubah akun admin lain.")

        serializer.save()

class RegisterView(generics.CreateAPIView):
    queryset = CustomUser.objects.all()
    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer

class UserProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = UserDetailSerializer

    def get_object(self):
        return self.request.user

# Create your views here.
