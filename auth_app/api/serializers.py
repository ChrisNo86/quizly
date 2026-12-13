"""Serializers for registration and user representation."""

from django.contrib.auth.models import User
from rest_framework import serializers


class RegistrationSerializer(serializers.ModelSerializer):
    """Validate and create a new user account."""

    confirmed_password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["username", "email", "password", "confirmed_password"]
        extra_kwargs = {
            "password": {"write_only": True},
            "email": {"required": True, "allow_blank": False},
        }

    def validate_email(self, value):
        """Reject e-mail addresses that are already registered."""
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("This e-mail address is already in use.")
        return value

    def validate(self, attrs):
        """Ensure password and confirmed_password match."""
        if attrs["password"] != attrs["confirmed_password"]:
            raise serializers.ValidationError({"password": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        """Create the user with a hashed password."""
        validated_data.pop("confirmed_password")
        return User.objects.create_user(**validated_data)


class UserSerializer(serializers.ModelSerializer):
    """Public representation of a user returned after login."""

    class Meta:
        model = User
        fields = ["id", "username", "email"]
