from django.dispatch import Signal

# Sent inside the approval transaction with sender=DoctorProfile, profile=<DoctorProfile>.
doctor_approved = Signal()
