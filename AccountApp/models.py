from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator, RegexValidator
from django.db import models
from django.utils import timezone


number_validator = RegexValidator(
    regex=r'^\d{8}$',
    message="Ce numéro doit contenir exactement 8 chiffres.",
)


def validate_past_date(value):
    if value >= timezone.localdate():
        raise ValidationError("La date de naissance doit être antérieure à aujourd'hui.")


class User(AbstractUser):
    pass


class Specialty(models.Model):
    name = models.CharField(max_length=255)

    class Meta:
        verbose_name_plural = "Specialties"

    def __str__(self):
        return self.name


class Doctor(User):
    license_number = models.CharField(
        max_length=6,
        unique=True,
        validators=[MinLengthValidator(6)],
    )
    phone = models.CharField(max_length=8, validators=[number_validator])
    specialties = models.ManyToManyField(
        Specialty,
        related_name="doctors",
    )

    def __str__(self):
        full_name = f"{self.first_name} {self.last_name}".strip()
        return f"Dr. {full_name}" if full_name else f"Dr. {self.username}"


class Patient(User):
    national_id = models.CharField(
        max_length=8,
        unique=True,
        validators=[number_validator],
    )
    phone = models.CharField(max_length=8, validators=[number_validator])
    birth_date = models.DateField(validators=[validate_past_date])

    def __str__(self):
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name if full_name else self.username
