import tempfile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from leads.models import Lead, LeadStage

User = get_user_model()


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class FileCenterApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.manager = User.objects.create_user(
            email='files_mgr@crmlite.com',
            password='Password@123',
            role=User.Role.MANAGER,
        )
        self.exec1 = User.objects.create_user(
            email='files_exec1@crmlite.com',
            password='Password@123',
            role=User.Role.EXECUTIVE,
        )
        self.exec2 = User.objects.create_user(
            email='files_exec2@crmlite.com',
            password='Password@123',
            role=User.Role.EXECUTIVE,
        )
        self.stage_new, _ = LeadStage.objects.get_or_create(
            slug='new',
            defaults={'name': 'New', 'display_order': 1, 'is_system': True, 'is_active': True},
        )
        self.lead1 = Lead.objects.create(
            name='Acme Lead',
            company_name='Acme Corp',
            stage=self.stage_new,
            assigned_to=self.exec1,
            created_by=self.exec1,
        )
        self.lead2 = Lead.objects.create(
            name='Beta Lead',
            company_name='Beta Corp',
            stage=self.stage_new,
            assigned_to=self.exec2,
            created_by=self.exec2,
        )

    def test_upload_filter_and_download_lead_files(self):
        self.client.force_authenticate(user=self.exec1)
        pdf_file = SimpleUploadedFile('proposal_v1.pdf', b'%PDF-1.4 test proposal', content_type='application/pdf')
        img_file = SimpleUploadedFile('site_photo.png', b'\x89PNG\r\n\x1a\n test img', content_type='image/png')

        res1 = self.client.post('/api/files/', {
            'lead': self.lead1.id,
            'title': 'Enterprise Proposal',
            'category': 'PROPOSAL',
            'notes': 'Q4 pricing proposal',
            'file': pdf_file,
        }, format='multipart')
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)

        res2 = self.client.post('/api/files/', {
            'lead': self.lead1.id,
            'title': 'Site Photo',
            'category': 'IMAGE',
            'file': img_file,
        }, format='multipart')
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)

        # Filter by category
        prop_res = self.client.get('/api/files/?category=PROPOSAL')
        self.assertEqual(prop_res.status_code, status.HTTP_200_OK)
        self.assertEqual(prop_res.data['count'], 1)
        self.assertEqual(prop_res.data['results'][0]['title'], 'Enterprise Proposal')

        # Filter by file_type=image
        img_res = self.client.get('/api/files/?file_type=image')
        self.assertEqual(img_res.status_code, status.HTTP_200_OK)
        self.assertEqual(img_res.data['count'], 1)
        self.assertEqual(img_res.data['results'][0]['title'], 'Site Photo')

        # Download file safely
        file_id = res1.data['id']
        dl_res = self.client.get(f'/api/files/{file_id}/download/')
        self.assertEqual(dl_res.status_code, status.HTTP_200_OK)
        self.assertEqual(dl_res['X-Content-Type-Options'], 'nosniff')

        # Preview PDF and image inline without attachment disposition
        pdf_preview = self.client.get(f'/api/files/{file_id}/preview/')
        self.assertEqual(pdf_preview.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_preview['Content-Type'], 'application/pdf')
        self.assertIn('inline', pdf_preview.get('Content-Disposition', ''))
        self.assertEqual(pdf_preview['X-Content-Type-Options'], 'nosniff')

        img_id = res2.data['id']
        img_preview = self.client.get(f'/api/files/{img_id}/preview/')
        self.assertEqual(img_preview.status_code, status.HTTP_200_OK)
        self.assertEqual(img_preview['Content-Type'], 'image/png')

        # Executive 2 cannot access or download Executive 1's lead files
        self.client.force_authenticate(user=self.exec2)
        list_exec2 = self.client.get('/api/files/')
        self.assertEqual(list_exec2.data['count'], 0)
        self.assertEqual(self.client.get(f'/api/files/{file_id}/download/').status_code, status.HTTP_404_NOT_FOUND)

    def test_blocked_executable_extension_rejected(self):
        self.client.force_authenticate(user=self.exec1)
        bad_file = SimpleUploadedFile('payload.exe', b'MZ...', content_type='application/octet-stream')
        res = self.client.post('/api/files/', {
            'lead': self.lead1.id,
            'category': 'OTHER',
            'file': bad_file,
        }, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
