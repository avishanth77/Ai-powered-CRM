from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from contacts.models import Contact
from leads.models import Lead, LeadSource, LeadStage

User = get_user_model()


class ContactApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.manager = User.objects.create_user(
            email='contact_mgr@crmlite.com',
            password='Password@123',
            first_name='Mgr',
            last_name='User',
            role=User.Role.MANAGER,
        )
        self.exec1 = User.objects.create_user(
            email='contact_exec1@crmlite.com',
            password='Password@123',
            first_name='Exec',
            last_name='One',
            role=User.Role.EXECUTIVE,
        )
        self.exec2 = User.objects.create_user(
            email='contact_exec2@crmlite.com',
            password='Password@123',
            first_name='Exec',
            last_name='Two',
            role=User.Role.EXECUTIVE,
        )
        self.stage_new, _ = LeadStage.objects.get_or_create(
            slug='new',
            defaults={'name': 'New', 'display_order': 1, 'is_system': True, 'is_active': True},
        )
        self.source = LeadSource.objects.create(name='Website')

    def test_create_and_filter_unconverted_contacts(self):
        self.client.force_authenticate(user=self.exec1)
        res = self.client.post('/api/contacts/', {
            'name': 'Priya Nair',
            'phone': '+919876543210',
            'email': 'priya@example.com',
            'company_name': 'Nair Tech',
            'lead_info': 'Asked for product brochure at trade show; not ready for sales pipeline yet.',
            'source': self.source.id,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertFalse(res.data['is_converted'])
        self.assertEqual(res.data['assigned_to'], self.exec1.id)

        # Executive 2 cannot see Executive 1's contact
        self.client.force_authenticate(user=self.exec2)
        list_exec2 = self.client.get('/api/contacts/?converted=false')
        self.assertEqual(list_exec2.status_code, status.HTTP_200_OK)
        self.assertEqual(list_exec2.data['count'], 0)

        # Manager can see it
        self.client.force_authenticate(user=self.manager)
        list_mgr = self.client.get('/api/contacts/?converted=false')
        self.assertEqual(list_mgr.status_code, status.HTTP_200_OK)
        self.assertEqual(list_mgr.data['count'], 1)
        self.assertEqual(list_mgr.data['results'][0]['name'], 'Priya Nair')

    def test_convert_contact_to_lead_prevents_double_conversion(self):
        contact = Contact.objects.create(
            name='Rohan Verma',
            phone='+919111222333',
            email='rohan@example.com',
            company_name='Verma Logistics',
            lead_info='Interested in fleet tracking module.',
            source=self.source,
            assigned_to=self.exec1,
            created_by=self.exec1,
        )

        self.client.force_authenticate(user=self.exec1)
        conv_res = self.client.post(f'/api/contacts/{contact.id}/convert-to-lead/', {
            'priority': 'HIGH',
            'expected_value': '45000.00',
        }, format='json')
        self.assertEqual(conv_res.status_code, status.HTTP_200_OK)
        self.assertTrue(conv_res.data['success'])
        lead_id = conv_res.data['lead_id']

        lead = Lead.objects.get(pk=lead_id)
        self.assertEqual(lead.name, 'Rohan Verma')
        self.assertEqual(lead.phone, '+919111222333')
        self.assertEqual(lead.email, 'rohan@example.com')
        self.assertEqual(lead.customer_requirements, 'Interested in fleet tracking module.')
        self.assertEqual(lead.assigned_to, self.exec1)

        # Unconverted filter should no longer return it
        unconverted = self.client.get('/api/contacts/?converted=false')
        self.assertEqual(unconverted.data['count'], 0)

        # Second conversion attempt must be rejected
        dup_res = self.client.post(f'/api/contacts/{contact.id}/convert-to-lead/', {}, format='json')
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)
