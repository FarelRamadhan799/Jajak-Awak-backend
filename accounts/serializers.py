import uuid
from rest_framework import serializers, exceptions
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import CustomUser
from tracker.serializers import UserProfileSerializer

class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['is_staff'] = user.is_staff
        token['email'] = user.email
        return token

    def validate(self, attrs):
        email = attrs.get(self.username_field)
        password = attrs.get('password')

        user = CustomUser.objects.filter(email__iexact=email).first()
        if user and not user.is_active and user.check_password(password):
            raise exceptions.AuthenticationFailed(
                {'detail': 'Akun Anda telah dinonaktifkan oleh admin.', 'code': 'account_disabled'}
            )

        return super().validate(attrs)

class AdminUserSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer(read_only=True)

    class Meta:
        model = CustomUser
        fields = ['id', 'email', 'username', 'is_active', 'is_staff', 'date_joined', 'profile']
        read_only_fields = ['id', 'email', 'username', 'date_joined', 'profile']

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    username = serializers.CharField(required=False)
    class Meta:
        model = CustomUser
        fields = ['id', 'email', 'username', 'password']

    def create(self, validated_data):
        raw_username = f"user_{uuid.uuid4().hex[:8]}"

        if not raw_username:
            raw_username = f"user_{uuid.uuid4().hex[:8]}"

        user = CustomUser.objects.create_user(
            email=validated_data['email'],
            username=raw_username,
            password=validated_data['password']
        )
        return user

class UserDetailSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer()

    class Meta:
        model = CustomUser
        fields = ['id', 'email', 'username', 'profile']

    def update(self, instance, validated_data):
        profile_data = validated_data.pop('profile', {})

        instance.email = validated_data.get('email', instance.email)
        instance.username = validated_data.get('username', instance.username)
        instance.save()

        profile = instance.profile
        for attr, value in profile_data.items():
            setattr(profile, attr, value)
        profile.save()

        return instance