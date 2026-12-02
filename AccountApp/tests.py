from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from AppointmentApp.models import Appointment

from .models import Doctor, Patient, Specialty

User = get_user_model()


class AccountModelsAndAdminTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser("su", "su@test.com", "Pass1234!")
        self.cardio = Specialty.objects.create(name="Cardiologie")
        self.doctor = Doctor.objects.create(
            username="doc1",
            first_name="Amine",
            last_name="Ben Ali",
            email="doc1@test.com",
            license_number="ABC123",
            phone="21456789",
        )
        self.doctor.specialties.add(self.cardio)
        self.patient = Patient.objects.create(
            username="pat1",
            first_name="Rania",
            last_name="Baklouti",
            email="pat1@test.com",
            national_id="11223344",
            phone="51112233",
            birth_date=date(1999, 5, 14),
        )

    def test_multi_table_inheritance_and_str(self):
        self.assertEqual(str(self.cardio), "Cardiologie")
        self.assertEqual(str(self.doctor), "Dr. Amine Ben Ali")
        self.assertEqual(str(self.patient), "Rania Baklouti")
        self.assertTrue(User.objects.filter(pk=self.doctor.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.patient.pk).exists())

    def test_doctor_validators(self):
        bad_license = Doctor(
            username="doc_bad_lic",
            license_number="123",
            phone="21456789",
        )
        with self.assertRaises(ValidationError):
            bad_license.full_clean()

        bad_phone = Doctor(
            username="doc_bad_phone",
            license_number="XYZ789",
            phone="1234",
        )
        with self.assertRaises(ValidationError):
            bad_phone.full_clean()

    def test_patient_validators(self):
        future_birth = Patient(
            username="pat_future",
            national_id="99887766",
            phone="51112233",
            birth_date=timezone.localdate() + timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            future_birth.full_clean()

        bad_cin = Patient(
            username="pat_bad_cin",
            national_id="1234ABCD",
            phone="51112233",
            birth_date=date(2000, 1, 1),
        )
        with self.assertRaises(ValidationError):
            bad_cin.full_clean()

    def test_admin_readonly_identifiers_and_doctor_add(self):
        self.client.force_login(self.superuser)

        # Add Doctor via admin (without password field)
        add_url = reverse("admin:AccountApp_doctor_add")
        res = self.client.get(add_url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'name="license_number"')

        res = self.client.post(
            add_url,
            {
                "username": "doc2",
                "email": "doc2@test.com",
                "first_name": "Salma",
                "last_name": "Trabelsi",
                "license_number": "MED999",
                "phone": "22334455",
                "specialties": [self.cardio.pk],
            },
        )
        self.assertEqual(res.status_code, 302)
        self.assertTrue(Doctor.objects.filter(license_number="MED999").exists())

        # Change Doctor: license_number is readonly
        change_doc_url = reverse("admin:AccountApp_doctor_change", args=[self.doctor.pk])
        res = self.client.get(change_doc_url)
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, 'name="license_number"')

        # Change Patient: national_id is readonly and AppointmentInline is rendered
        change_pat_url = reverse("admin:AccountApp_patient_change", args=[self.patient.pk])
        res = self.client.get(change_pat_url)
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, 'name="national_id"')
        self.assertContains(res, "appointments-TOTAL_FORMS")

    def test_confirmed_duration_today_display(self):
        now = timezone.now()
        Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=now + timedelta(minutes=30),
            duration_minutes=45,
            status=Appointment.Status.CONFIRMED,
            reason="Visite 1",
        )
        Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=now + timedelta(minutes=90),
            duration_minutes=30,
            status=Appointment.Status.PENDING,
            reason="Visite 2",
        )
        self.client.force_login(self.superuser)
        res = self.client.get(reverse("admin:AccountApp_doctor_changelist"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "45")
