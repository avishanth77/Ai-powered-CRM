from decimal import Decimal
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from activity.models import ActivityLog
from contacts.models import Contact
from leads.models import Lead, LeadStage, Pipeline, WebsiteChatSession
from notifications.models import Notification
from products.models import Product, LeadProduct


class WebsiteChatbotWebhookTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.webhook_url = '/api/leads/chatbot-webhook/'

        self.admin = User.objects.create_user(
            email='admin_bot@test.com',
            password='Password123!',
            first_name='Admin',
            last_name='Bot',
            role=User.Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.rep1 = User.objects.create_user(
            email='rep1_bot@test.com',
            password='Password123!',
            first_name='Rep',
            last_name='One',
            role=User.Role.EXECUTIVE,
        )
        self.rep2 = User.objects.create_user(
            email='rep2_bot@test.com',
            password='Password123!',
            first_name='Rep',
            last_name='Two',
            role=User.Role.EXECUTIVE,
        )

        self.default_pipeline = Pipeline.get_default()
        self.stage_new, _ = LeadStage.objects.get_or_create(
            pipeline=self.default_pipeline,
            slug='new',
            defaults={'name': 'New', 'display_order': 1, 'is_active': True, 'is_system': True},
        )
        self.stage_won, _ = LeadStage.objects.get_or_create(
            pipeline=self.default_pipeline,
            slug='won',
            defaults={'name': 'Won', 'display_order': 6, 'is_active': True, 'is_system': True},
        )

        self.product = Product.objects.create(
            name='Entaura AI',
            code='ENTAURA',
            unit_price=Decimal('25000.00'),
            chatbot_enabled=True,
            chatbot_source_name='entaura.ai',
        )
        self.secret = self.product.generate_chatbot_secret(save=True)

        # Custom pipeline for Entaura AI
        self.custom_pipeline = Pipeline.objects.create(
            name='Entaura AI Pipeline',
            slug='entaura-ai-pipeline',
            product=self.product,
            is_active=True,
        )
        self.custom_new = LeadStage.objects.create(
            pipeline=self.custom_pipeline,
            name='New Chat Lead',
            slug='new',
            display_order=1,
            is_active=True,
        )

    def _sample_payload(self, session_id='ent_sess_1001', **overrides):
        payload = {
            'source': 'entaura.ai',
            'session_id': session_id,
            'page_url': 'https://entaura.ai/pricing',
            'visitor': {
                'name': 'Aarav Sharma',
                'email': 'aarav.sharma@apextraders.in',
                'phone': '+91 98765 43210',
                'company': 'Apex Traders',
            },
            'detected_intent': 'Pricing & Enterprise Demo',
            'ai_summary': 'Visitor inquired about Enterprise plan for 25 sales reps.',
            'messages': [
                {'role': 'bot', 'text': 'Hi! Welcome to entaura.ai.', 'timestamp': '2026-12-07T15:40:00Z'},
                {'role': 'visitor', 'text': 'We have 25 sales reps at Apex Traders.', 'timestamp': '2026-12-07T15:41:00Z'},
            ],
        }
        payload.update(overrides)
        return payload

    def test_webhook_rejects_missing_or_invalid_secret(self):
        resp_missing = self.client.post(self.webhook_url, self._sample_payload(), format='json')
        self.assertEqual(resp_missing.status_code, status.HTTP_401_UNAUTHORIZED)

        resp_bad = self.client.post(
            self.webhook_url,
            self._sample_payload(),
            format='json',
            HTTP_X_WEBHOOK_SECRET='ent_whsec_wrong_secret',
        )
        self.assertEqual(resp_bad.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(WebsiteChatSession.objects.count(), 0)

    def test_webhook_rejects_disabled_product_and_product_mismatch(self):
        other_product = Product.objects.create(name='Other', code='OTHER', chatbot_enabled=True)
        other_product.generate_chatbot_secret(save=True)

        resp_mismatch = self.client.post(
            self.webhook_url,
            self._sample_payload(product_code='OTHER'),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp_mismatch.status_code, status.HTTP_403_FORBIDDEN)

        self.product.chatbot_enabled = False
        self.product.save(update_fields=['chatbot_enabled'])
        resp_disabled = self.client.post(
            self.webhook_url,
            self._sample_payload(),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp_disabled.status_code, status.HTTP_403_FORBIDDEN)

    def test_key_rotation_invalidates_old_key_and_restricts_executives(self):
        self.client.force_authenticate(user=self.rep1)
        rep_regen = self.client.post(f'/api/products/{self.product.id}/regenerate-chatbot-secret/')
        self.assertEqual(rep_regen.status_code, status.HTTP_403_FORBIDDEN)

        rep_get = self.client.get(f'/api/products/{self.product.id}/')
        self.assertEqual(rep_get.status_code, status.HTTP_200_OK)
        self.assertEqual(rep_get.data['chatbot_secret_preview'], '')

        self.client.force_authenticate(user=self.admin)
        admin_regen = self.client.post(f'/api/products/{self.product.id}/regenerate-chatbot-secret/')
        self.assertEqual(admin_regen.status_code, status.HTTP_200_OK)
        new_secret = admin_regen.data['data']['chatbot_secret']
        self.assertTrue(new_secret.startswith('ent_whsec_'))
        self.assertNotEqual(new_secret, self.secret)

        self.client.force_authenticate(user=None)
        old_resp = self.client.post(
            self.webhook_url,
            self._sample_payload(),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(old_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        new_resp = self.client.post(
            self.webhook_url,
            self._sample_payload(),
            format='json',
            HTTP_X_WEBHOOK_SECRET=new_secret,
        )
        self.assertEqual(new_resp.status_code, status.HTTP_201_CREATED)

    def test_auto_create_lead_contact_and_custom_pipeline_routing(self):
        resp = self.client.post(
            self.webhook_url,
            self._sample_payload(),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(resp.data['created'])
        self.assertFalse(resp.data['matched_existing_lead'])

        lead = Lead.objects.get(id=resp.data['data']['lead'])
        self.assertEqual(lead.name, 'Aarav Sharma')
        self.assertEqual(lead.pipeline, self.custom_pipeline)
        self.assertEqual(lead.stage, self.custom_new)
        self.assertTrue(LeadProduct.objects.filter(lead=lead, product=self.product).exists())

        contact = Contact.objects.get(lead=lead)
        self.assertEqual(contact.email, 'aarav.sharma@apextraders.in')
        self.assertTrue(
            ActivityLog.objects.filter(
                entity_type=ActivityLog.EntityType.LEAD,
                entity_id=str(lead.id),
            ).exists()
        )

    def test_match_existing_lead_by_normalized_phone_and_idempotent_update(self):
        existing_lead = Lead.objects.create(
            name='Aarav Existing',
            phone='9876543210',
            email='other@example.com',
            pipeline=self.default_pipeline,
            stage=self.stage_new,
            assigned_to=self.rep1,
        )

        resp1 = self.client.post(
            self.webhook_url,
            self._sample_payload(session_id='ent_sess_match_1'),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp1.status_code, status.HTTP_201_CREATED)
        self.assertTrue(resp1.data['matched_existing_lead'])
        self.assertEqual(resp1.data['data']['lead'], existing_lead.id)
        self.assertTrue(LeadProduct.objects.filter(lead=existing_lead, product=self.product).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.rep1, entity_id=str(existing_lead.id)).exists())

        # Re-send same session_id with an extra message -> updates session idempotently
        updated_payload = self._sample_payload(
            session_id='ent_sess_match_1',
            messages=[
                {'role': 'bot', 'text': 'Hi! Welcome to entaura.ai.', 'timestamp': '2026-12-07T15:40:00Z'},
                {'role': 'visitor', 'text': 'We have 25 sales reps at Apex Traders.', 'timestamp': '2026-12-07T15:41:00Z'},
                {'role': 'visitor', 'text': 'Can we book a demo tomorrow?', 'timestamp': '2026-12-07T15:42:00Z'},
            ],
        )
        resp2 = self.client.post(
            self.webhook_url,
            updated_payload,
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp2.status_code, status.HTTP_200_OK)
        self.assertFalse(resp2.data['created'])
        self.assertEqual(WebsiteChatSession.objects.filter(session_id='ent_sess_match_1').count(), 1)
        session = WebsiteChatSession.objects.get(session_id='ent_sess_match_1')
        self.assertEqual(len(session.messages), 3)

    def test_create_contact_first_and_link_on_conversion(self):
        self.product.chatbot_unmatched_behavior = Product.ChatbotUnmatchedBehavior.CREATE_CONTACT
        self.product.save(update_fields=['chatbot_unmatched_behavior'])

        resp = self.client.post(
            self.webhook_url,
            self._sample_payload(session_id='ent_sess_contact_only'),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(resp.data['data']['lead'])
        contact_id = resp.data['data']['contact']
        self.assertIsNotNone(contact_id)
        self.assertEqual(Lead.objects.count(), 0)

        # Convert contact to lead as admin
        self.client.force_authenticate(user=self.admin)
        conv = self.client.post(f'/api/contacts/{contact_id}/convert-to-lead/', {}, format='json')
        self.assertEqual(conv.status_code, status.HTTP_200_OK)
        lead_id = conv.data['lead_id']

        session = WebsiteChatSession.objects.get(session_id='ent_sess_contact_only')
        self.assertEqual(session.lead_id, lead_id)
        lead = Lead.objects.get(id=lead_id)
        self.assertEqual(lead.pipeline, self.custom_pipeline)
        self.assertTrue(LeadProduct.objects.filter(lead=lead, product=self.product).exists())

    def test_closed_lead_behavior_and_lead_website_chats_scoping(self):
        closed_lead = Lead.objects.create(
            name='Closed Lead',
            phone='+91 98765 43210',
            email='aarav.sharma@apextraders.in',
            pipeline=self.default_pipeline,
            stage=self.stage_won,
            assigned_to=self.rep1,
        )

        # Default NEW_LEAD opens a new lead rather than attaching to Won lead
        resp = self.client.post(
            self.webhook_url,
            self._sample_payload(session_id='ent_sess_closed_new'),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        new_lead_id = resp.data['data']['lead']
        self.assertNotEqual(new_lead_id, closed_lead.id)

        # Switch to ATTACH_EXISTING with only closed_lead matching (remove active new_lead first)
        Lead.objects.filter(id=new_lead_id).delete()
        self.product.chatbot_closed_lead_behavior = Product.ChatbotClosedLeadBehavior.ATTACH_EXISTING
        self.product.save(update_fields=['chatbot_closed_lead_behavior'])
        resp_attach = self.client.post(
            self.webhook_url,
            self._sample_payload(session_id='ent_sess_closed_attach'),
            format='json',
            HTTP_X_WEBHOOK_SECRET=self.secret,
        )
        self.assertEqual(resp_attach.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp_attach.data['data']['lead'], closed_lead.id)

        self.client.force_authenticate(user=self.rep1)
        ok_resp = self.client.get(f'/api/leads/{closed_lead.id}/website-chats/')
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(ok_resp.data['data']), 1)

        self.client.force_authenticate(user=self.rep2)
        denied_resp = self.client.get(f'/api/leads/{closed_lead.id}/website-chats/')
        self.assertEqual(denied_resp.status_code, status.HTTP_404_NOT_FOUND)
