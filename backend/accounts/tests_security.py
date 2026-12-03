import io
from django.test import TestCase, override_settings
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from rest_framework import status
from rest_framework.test import APIClient
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import User
from leads.models import Lead, LeadStage
from products.models import Product, LeadProduct
from customers.models import Customer
from ai.serializers import CallSummaryRequestSerializer


class SecurityAppSecTests(TestCase):
    """
    AppSec automated regression suite verifying vulnerability fixes:
    - Privilege escalation prevention on self profile (CWE-269 / CWE-915)
    - Password minimum length enforcement (OWASP A07)
    - Open mail relay protection (CWE-306)
    - IDOR protection on lead product attachments (OWASP A01)
    - Malicious audio file upload rejection (OWASP file upload)
    """

    def setUp(self):
        self.client = APIClient()

        # Regular sales executive
        self.executive = User.objects.create_user(
            email='exec_security@crm.com',
            password='Password@123',
            first_name='Executive',
            last_name='Security',
            role=User.Role.EXECUTIVE
        )

        # Another executive
        self.other_exec = User.objects.create_user(
            email='other_security@crm.com',
            password='Password@123',
            first_name='Other',
            last_name='Rep',
            role=User.Role.EXECUTIVE
        )

        # Admin user
        self.admin = User.objects.create_user(
            email='admin_security@crm.com',
            password='Password@123',
            first_name='Admin',
            last_name='Security',
            role=User.Role.ADMIN,
            is_staff=True
        )

        # Lead stage (get seeded stage or create)
        self.stage, _ = LeadStage.objects.get_or_create(name='New', defaults={'display_order': 1})

        # Lead owned by other_exec
        self.other_lead = Lead.objects.create(
            name='Target Corp Lead',
            email='target@corp.com',
            stage=self.stage,
            assigned_to=self.other_exec,
            created_by=self.other_exec
        )

        # Product
        self.product = Product.objects.create(
            name='Cloud SaaS Enterprise',
            code='SAAS-ENT',
            unit_price=1000.00,
            is_active=True,
            created_by=self.admin
        )

    def test_privilege_escalation_blocked(self):
        """Executive cannot escalate role or status via PATCH /api/auth/me/."""
        self.client.force_authenticate(user=self.executive)
        res = self.client.patch('/api/auth/me/', {
            'role': 'ADMIN',
            'is_active': False,
            'first_name': 'HackedName'
        }, format='json')

        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.executive.refresh_from_db()
        # Role must remain EXECUTIVE, not elevated to ADMIN
        self.assertEqual(self.executive.role, User.Role.EXECUTIVE)
        # Active must remain True
        self.assertTrue(self.executive.is_active)
        # Safe fields like first_name can be updated
        self.assertEqual(self.executive.first_name, 'HackedName')

    def test_password_minimum_length_ten(self):
        """Passwords under 10 chars must fail validation per OWASP guidelines."""
        # 6-9 char password should raise ValidationError
        with self.assertRaises(ValidationError):
            validate_password('Short1!', user=self.executive)

        # 10+ char password passes
        try:
            validate_password('ValidPass123!', user=self.executive)
        except ValidationError:
            self.fail("validate_password raised ValidationError unexpectedly for >= 10 chars.")

    def test_open_email_relay_blocked_for_anonymous(self):
        """Unauthenticated requester cannot trigger /api/email/test/ to relay spam."""
        res = self.client.post('/api/email/test/', {
            'recipient': 'victim@external.com',
            'subject': 'Spam subject',
            'message': 'Spam body'
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_open_email_relay_blocked_for_regular_user(self):
        """Non-admin user cannot use email test relay."""
        self.client.force_authenticate(user=self.executive)
        res = self.client.post('/api/email/test/', {
            'recipient': 'victim@external.com',
            'subject': 'Spam',
            'message': 'Spam'
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_lead_product_idor_blocked_for_unauthorized_exec(self):
        """Executive cannot attach or mutate products on leads assigned to another executive."""
        self.client.force_authenticate(user=self.executive)

        # 1. Attempt to create lead product for other_lead
        res = self.client.post('/api/lead-products/', {
            'lead': self.other_lead.id,
            'product_id': self.product.id,
            'quantity': 2,
            'unit_price': '1000.00'
        }, format='json')
        self.assertIn(res.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND])

        # 2. Even if product was attached by someone else, executive cannot list or modify it
        lead_product = LeadProduct.objects.create(
            lead=self.other_lead,
            product=self.product,
            quantity=1,
            unit_price=1000.00
        )
        res_get = self.client.get(f'/api/lead-products/{lead_product.id}/')
        self.assertEqual(res_get.status_code, status.HTTP_404_NOT_FOUND)

    @override_settings(ENABLE_CALL_AUDIO=True)
    def test_audio_file_upload_extension_validation(self):
        """CallSummaryRequestSerializer rejects dangerous/unsupported file types."""
        fake_executable = SimpleUploadedFile("malicious.exe", b"MZ\x90\x00\x03\x00\x00\x00", content_type="application/octet-stream")
        serializer = CallSummaryRequestSerializer(data={'audio_file': fake_executable})
        self.assertFalse(serializer.is_valid())
        self.assertIn('audio_file', serializer.errors)

        # Valid audio extension (.mp3) passes
        fake_audio = SimpleUploadedFile("recording.mp3", b"ID3\x03\x00\x00\x00\x00\x00\x00", content_type="audio/mpeg")
        valid_serializer = CallSummaryRequestSerializer(data={'audio_file': fake_audio})
        self.assertTrue(valid_serializer.is_valid())

    def test_executive_sees_minimal_staff_directory(self):
        """Executives must see minimal staff directory (id, names, role) without email, phone, or counts."""
        self.client.force_authenticate(user=self.executive)
        res = self.client.get('/api/users/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        results = res.data.get('results', res.data)
        self.assertTrue(len(results) > 0)
        first_user = results[0]
        self.assertIn('first_name', first_user)
        self.assertIn('role', first_user)
        self.assertNotIn('email', first_user)
        self.assertNotIn('phone', first_user)
        self.assertNotIn('assigned_leads_count', first_user)

        # Admin receives full UserSerializer with email and phone
        self.client.force_authenticate(user=self.admin)
        res_admin = self.client.get('/api/users/')
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)
        admin_results = res_admin.data.get('results', res_admin.data)
        self.assertIn('email', admin_results[0])
        self.assertIn('phone', admin_results[0])

    def test_executive_cannot_export_reports(self):
        """Report CSV exports must be restricted exclusively to Managers and Admins."""
        self.client.force_authenticate(user=self.executive)
        res = self.client.get('/api/reports/export/?type=leads')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)
        res_admin = self.client.get('/api/reports/export/?type=leads')
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)

    def test_customer_directory_scoped_to_executive_leads(self):
        """Executives can only see customers linked to their assigned/created leads."""
        exec_lead = Lead.objects.create(
            name='Exec Customer Lead',
            email='exec_cust@corp.com',
            stage=self.stage,
            assigned_to=self.executive,
            created_by=self.executive,
        )
        my_customer = Customer.objects.create(
            name='My Customer',
            email='my_cust@corp.com',
            lead=exec_lead,
            created_by=self.executive,
        )
        other_customer = Customer.objects.create(
            name='Other Customer',
            email='other_cust@corp.com',
            lead=self.other_lead,
            created_by=self.other_exec,
        )

        self.client.force_authenticate(user=self.executive)
        res = self.client.get('/api/customers/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        results = res.data.get('results', res.data)
        returned_ids = [c['id'] for c in results]
        self.assertIn(my_customer.id, returned_ids)
        self.assertNotIn(other_customer.id, returned_ids)

        # Object permission: Executive cannot access other_customer directly
        res_get_other = self.client.get(f'/api/customers/{other_customer.id}/')
        self.assertEqual(res_get_other.status_code, status.HTTP_404_NOT_FOUND)

        # Admin can view all customers
        self.client.force_authenticate(user=self.admin)
        res_admin = self.client.get('/api/customers/')
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)
        admin_cust_ids = [c['id'] for c in res_admin.data.get('results', res_admin.data)]
        self.assertIn(my_customer.id, admin_cust_ids)
        self.assertIn(other_customer.id, admin_cust_ids)

    def test_unhandled_exception_returns_generic_error_and_request_id(self):
        """Unhandled exceptions must not leak raw traceback or exception string to callers."""
        from common.exceptions import custom_exception_handler
        raw_exc = Exception("InternalDatabaseSecret: postgres://admin:secretpass@db.internal:5432")
        context = {'request': None}
        response = custom_exception_handler(raw_exc, context)

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertFalse(response.data['success'])
        self.assertIn('request_id', response.data)
        self.assertNotIn("secretpass", str(response.data))
        self.assertNotIn("InternalDatabaseSecret", str(response.data))
        self.assertIn("Reference ID", response.data['errors']['server'][0])

    def test_sensitive_data_redaction(self):
        """Operational logs must redact PII and credentials."""
        from ai.services.ai_provider import redact_sensitive_data
        sample = "Error with user john.doe@company.com and phone +1-555-987-6543 and key AIzaSyD9876543210123456789012345678"
        redacted = redact_sensitive_data(sample)
        self.assertNotIn("john.doe@company.com", redacted)
        self.assertNotIn("555-987-6543", redacted)
        self.assertNotIn("AIzaSyD9876543210123456789012345678", redacted)
        self.assertIn("[REDACTED_EMAIL]", redacted)
        self.assertIn("[REDACTED_PHONE]", redacted)
        self.assertIn("[REDACTED_KEY]", redacted)
