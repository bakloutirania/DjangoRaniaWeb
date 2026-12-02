from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from AccountApp.models import Doctor, Patient, Specialty

from .models import Appointment

User = get_user_model()


class AppointmentAndAdminTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser("su", "su@test.com", "Pass1234!")
        self.specialty = Specialty.objects.create(name="Cardiologie")
        self.doctor = Doctor.objects.create(
            username="doc1",
            first_name="Amine",
            last_name="Ben Ali",
            license_number="MED001",
            phone="21456789",
        )
        self.doctor.specialties.add(self.specialty)
        self.patient = Patient.objects.create(
            username="pat1",
            first_name="Rania",
            last_name="Baklouti",
            national_id="11223344",
            phone="51112233",
            birth_date=date(1999, 5, 14),
        )

        # Group Secrétaires + secretaire1
        self.group = Group.objects.create(name="Secrétaires")
        appt_ct = ContentType.objects.get_for_model(Appointment)
        doc_ct = ContentType.objects.get_for_model(Doctor)
        pat_ct = ContentType.objects.get_for_model(Patient)
        spec_ct = ContentType.objects.get_for_model(Specialty)
        perms = Permission.objects.filter(
            content_type=appt_ct,
            codename__in=["view_appointment", "add_appointment", "change_appointment"],
        ) | Permission.objects.filter(
            content_type=doc_ct, codename="view_doctor"
        ) | Permission.objects.filter(
            content_type=pat_ct, codename="view_patient"
        ) | Permission.objects.filter(
            content_type=spec_ct, codename="view_specialty"
        )
        self.group.permissions.set(perms)

        self.secretaire = User.objects.create_user(
            "secretaire1", "sec@test.com", "Secret1234!", is_staff=True
        )
        self.secretaire.groups.add(self.group)

    def test_status_choices_and_str(self):
        self.assertTrue(issubclass(Appointment.Status, str))
        future_dt = timezone.now() + timedelta(days=1)
        appt = Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=future_dt,
            reason="Contrôle",
        )
        self.assertEqual(appt.status, Appointment.Status.PENDING)
        self.assertIn("Rania Baklouti", str(appt))
        self.assertIn("Dr. Amine Ben Ali", str(appt))

    def test_clean_future_on_create_and_editable_when_past(self):
        past_dt = timezone.now() - timedelta(days=2)

        # Creating a past appointment fails clean()
        new_past = Appointment(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=past_dt,
            reason="Passé",
        )
        with self.assertRaises(ValidationError):
            new_past.full_clean()

        # Existing past appointment can be edited without changing appointment_date
        existing_past = Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=past_dt,
            reason="Passé existant",
        )
        existing_past.status = Appointment.Status.CONFIRMED
        existing_past.prescription = SimpleUploadedFile(
            "ordonnance.pdf", b"%PDF-1.4 content", content_type="application/pdf"
        )
        existing_past.full_clean()

        # Changing appointment_date to another past datetime fails clean()
        existing_past.appointment_date = past_dt - timedelta(hours=1)
        with self.assertRaises(ValidationError):
            existing_past.full_clean()

    def test_prescription_pdf_only(self):
        future_dt = timezone.now() + timedelta(days=2)
        appt = Appointment(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=future_dt,
            reason="Test fichier",
            prescription=SimpleUploadedFile("note.txt", b"hello", content_type="text/plain"),
        )
        with self.assertRaises(ValidationError):
            appt.full_clean()

    def test_unique_doctor_appointment_date_constraint(self):
        dt = timezone.now() + timedelta(days=3)
        Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=dt,
            reason="RDV 1",
        )
        with self.assertRaises(IntegrityError):
            Appointment.objects.create(
                doctor=self.doctor,
                patient=self.patient,
                appointment_date=dt,
                reason="RDV 2",
            )

    def test_admin_filters_search_and_bulk_actions(self):
        now = timezone.now()
        past_appt = Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=now - timedelta(days=2),
            reason="Passé",
        )
        today_appt = Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=now + timedelta(minutes=10),
            reason="Aujourd'hui",
        )
        upcoming_appt = Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=now + timedelta(days=10),
            reason="Futur",
        )

        self.client.force_login(self.superuser)
        changelist_url = reverse("admin:AppointmentApp_appointment_changelist")

        # Changelist + search + custom DateRangeFilter
        self.assertEqual(self.client.get(changelist_url).status_code, 200)
        self.assertEqual(self.client.get(f"{changelist_url}?q=11223344").status_code, 200)
        res_today = self.client.get(f"{changelist_url}?date_range=today")
        self.assertContains(res_today, "Aujourd&#x27;hui" if False else str(today_appt.patient))
        self.assertEqual(self.client.get(f"{changelist_url}?date_range=week").status_code, 200)
        self.assertEqual(self.client.get(f"{changelist_url}?date_range=upcoming").status_code, 200)

        # Bulk confirm (including past appointment)
        self.client.post(
            changelist_url,
            {
                "action": "confirm_appointments",
                "_selected_action": [str(past_appt.pk), str(today_appt.pk)],
            },
        )
        past_appt.refresh_from_db()
        today_appt.refresh_from_db()
        self.assertEqual(past_appt.status, Appointment.Status.CONFIRMED)
        self.assertEqual(today_appt.status, Appointment.Status.CONFIRMED)

        # Bulk cancel
        self.client.post(
            changelist_url,
            {
                "action": "cancel_appointments",
                "_selected_action": [str(upcoming_appt.pk)],
            },
        )
        upcoming_appt.refresh_from_db()
        self.assertEqual(upcoming_appt.status, Appointment.Status.CANCELLED)

    def test_secretaire_permissions(self):
        appt = Appointment.objects.create(
            doctor=self.doctor,
            patient=self.patient,
            appointment_date=timezone.now() + timedelta(days=1),
            reason="Test perms",
        )
        self.client.force_login(self.secretaire)

        # Allowed
        self.assertEqual(self.client.get(reverse("admin:AppointmentApp_appointment_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:AppointmentApp_appointment_add")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:AppointmentApp_appointment_change", args=[appt.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:AccountApp_doctor_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:AccountApp_patient_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:AccountApp_specialty_changelist")).status_code, 200)

        # Forbidden (GET on change URL shows read-only view; POST is 403)
        self.assertEqual(self.client.get(reverse("admin:AppointmentApp_appointment_delete", args=[appt.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:AccountApp_doctor_add")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("admin:AccountApp_doctor_change", args=[self.doctor.pk]), {"phone": "29999999"}).status_code,
            403,
        )
        self.assertEqual(self.client.get(reverse("admin:AccountApp_doctor_delete", args=[self.doctor.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:AccountApp_patient_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:AccountApp_specialty_add")).status_code, 403)
