from datetime import timedelta
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from ai.models import Call
from followups.models import FollowUp
from leads.models import Lead, LeadStage, LeadStageTask
from products.models import Product, LeadProduct


class ReleaseAuthorizationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.executive = User.objects.create_user(email='one@example.com')
        cls.other = User.objects.create_user(email='two@example.com')
        cls.manager = User.objects.create_user(email='manager@example.com', role=User.Role.MANAGER)
        cls.stage = LeadStage.objects.get(slug='qualified')
        cls.won = LeadStage.objects.get(slug='won')
        cls.own_lead = Lead.objects.create(name='Own', email='own@example.com', stage=cls.stage, assigned_to=cls.executive)
        cls.other_lead = Lead.objects.create(name='Other', email='other@example.com', stage=cls.stage, assigned_to=cls.other)

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.executive)

    def test_followup_parent_scope_on_create_update_and_calendar(self):
        payload = {'lead': self.own_lead.pk, 'follow_up_at': (timezone.now() + timedelta(days=1)).isoformat()}
        created = self.client.post('/api/follow-ups/', payload, format='json')
        self.assertEqual(created.status_code, 201)
        followup = FollowUp.objects.get(lead=self.own_lead)

        rejected = self.client.patch(f'/api/follow-ups/{followup.pk}/', {'lead': self.other_lead.pk}, format='json')
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.client.post('/api/follow-ups/', {**payload, 'lead': self.other_lead.pk}, format='json').status_code, 400)

        followup.refresh_from_db()
        self.assertEqual(followup.lead_id, self.own_lead.pk)
        self.assertEqual(self.client.get(f'/api/follow-ups/{followup.pk}/').status_code, 200)

        FollowUp.objects.filter(pk=followup.pk).update(lead=self.other_lead)
        self.assertEqual(self.client.get(f'/api/follow-ups/{followup.pk}/').status_code, 404)
        calendar = self.client.get('/api/calendar/events/')
        self.assertEqual(calendar.status_code, 200)
        self.assertNotContains(calendar, self.other_lead.email)

    def test_task_management_and_completion_use_different_permissions(self):
        payload = {
            'lead': self.own_lead.pk, 'stage': self.stage.pk, 'title': 'Test task',
            'due_date': (timezone.now() + timedelta(days=1)).isoformat(),
        }
        self.assertEqual(self.client.post('/api/leads/stage-tasks/', payload, format='json').status_code, 403)
        self.assertEqual(self.client.post(f'/api/leads/{self.own_lead.pk}/stage-tasks/', payload, format='json').status_code, 403)
        self.client.force_authenticate(self.manager)
        self.assertEqual(self.client.post('/api/leads/stage-tasks/', payload, format='json').status_code, 201)

        task = LeadStageTask.objects.get(title='Test task')
        self.client.force_authenticate(self.executive)
        path = f'/api/leads/stage-tasks/{task.pk}/'
        self.assertEqual(self.client.patch(path, {'is_mandatory': False}, format='json').status_code, 403)
        self.assertEqual(self.client.post(path + 'toggle-complete/', {}, format='json').status_code, 200)

    def test_call_and_product_parent_cannot_be_changed(self):
        call = Call.objects.create(lead=self.own_lead, created_by=self.executive)
        product = Product.objects.create(name='Example', code='TEST', unit_price=100)
        item = LeadProduct.objects.create(lead=self.own_lead, product=product, unit_price=100)
        for path in (f'/api/calls/{call.pk}/', f'/api/products/lead-products/{item.pk}/'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
                self.assertEqual(self.client.patch(path, {'lead': self.other_lead.pk}, format='json').status_code, 400)
                self.assertEqual(self.client.get(path).status_code, 200)
        call.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(call.lead_id, self.own_lead.pk)
        self.assertEqual(item.lead_id, self.own_lead.pk)

    @override_settings(ENABLE_CALL_AUDIO=True)
    def test_recordings_require_lead_access_and_are_attachments(self):
        with TemporaryDirectory() as media:
            with self.settings(MEDIA_ROOT=media):
                invalid = SimpleUploadedFile('bad.wav', b'invalid audio', content_type='audio/wav')
                payload = {'lead': self.own_lead.pk, 'audio_file': invalid}
                self.assertEqual(self.client.post('/api/calls/', payload, format='multipart').status_code, 400)

                audio = b'RIFF\x00\x00\x00\x00WAVE'
                payload['audio_file'] = SimpleUploadedFile('voice.wav', audio, content_type='audio/wav')
                created = self.client.post('/api/calls/', payload, format='multipart')
                self.assertEqual(created.status_code, 201)
                path = f"/api/calls/{created.data['id']}/audio/"
                self.assertTrue(created.data['audio_file'].endswith(path))

                self.client.force_authenticate(self.other)
                self.assertEqual(self.client.get(path).status_code, 404)
                self.client.force_authenticate(self.executive)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Type'], 'application/octet-stream')
                self.assertIn('attachment', response['Content-Disposition'])
                self.assertEqual(b''.join(response.streaming_content), audio)
                response.close()

    def test_only_manager_can_convert_qualified_lead(self):
        payload = {'name': 'Not yet won', 'email': 'new@example.com', 'assigned_to': self.other.pk}
        self.assertEqual(self.client.post('/api/leads/', payload, format='json').status_code, 400)
        path = f'/api/leads/{self.own_lead.pk}/'
        self.assertEqual(self.client.patch(path, {'stage': self.won.pk}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(path, {'status': 'WON'}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(path, {'stage': self.stage.pk, 'status': 'WON'}, format='json').status_code, 200)
        self.own_lead.refresh_from_db()
        self.assertEqual(self.own_lead.stage, self.stage)

        self.client.force_authenticate(self.manager)
        self.assertEqual(self.client.patch(path, {'stage': self.won.pk}, format='json').status_code, 200)
        self.own_lead.refresh_from_db()
        self.assertTrue(hasattr(self.own_lead, 'customer_profile'))
