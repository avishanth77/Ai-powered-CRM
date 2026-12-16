import io
import uuid
from decimal import Decimal
from django.core.management import call_command
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from activity.models import ActivityLog
from contacts.models import Contact
from customers.models import Customer
from leads.models import (
    Lead,
    LeadNote,
    LeadStage,
    LeadStageTask,
    Pipeline,
    StageTaskRule,
    WebsiteInquiry,
    WebsiteProfile,
    WebsiteSyncState,
)
from notifications.models import Notification
from products.models import LeadProduct, Product


class WebsiteSyncTests(APITestCase):
    """Tests T1–T21 for entaura.ai server-to-server website sync."""

    def setUp(self):
        self.url = '/api/leads/website-sync/'
        self.settings_url = '/api/leads/website-sync/settings/'
        self.regen_url = '/api/leads/website-sync/regenerate-secret/'

        self.admin = User.objects.create_superuser(
            email='admin@example.com',
            password='Password123!',
            first_name='Admin',
            last_name='User',
        )
        self.manager = User.objects.create_user(
            email='manager@example.com',
            password='Password123!',
            first_name='Manager',
            last_name='User',
            role=User.Role.MANAGER,
        )
        self.exec1 = User.objects.create_user(
            email='exec1@example.com',
            password='Password123!',
            first_name='Exec',
            last_name='One',
            role=User.Role.EXECUTIVE,
        )
        self.exec2 = User.objects.create_user(
            email='exec2@example.com',
            password='Password123!',
            first_name='Exec',
            last_name='Two',
            role=User.Role.EXECUTIVE,
        )
        self.partner = User.objects.create_user(
            email='partner@example.com',
            password='Password123!',
            first_name='Partner',
            last_name='User',
            role=User.Role.PARTNER_USER,
        )

        self.pipeline, _ = Pipeline.objects.get_or_create(
            slug='default',
            defaults={'name': 'Default Pipeline', 'is_default': True, 'is_active': True},
        )
        self.stage_new, _ = LeadStage.objects.get_or_create(
            pipeline=self.pipeline,
            slug='new',
            defaults={'name': 'New', 'display_order': 1, 'is_system': True, 'is_active': True},
        )
        self.stage_won, _ = LeadStage.objects.get_or_create(
            pipeline=self.pipeline,
            slug='won',
            defaults={'name': 'Won', 'display_order': 9, 'is_system': True, 'is_active': True},
        )
        self.stage_lost, _ = LeadStage.objects.get_or_create(
            pipeline=self.pipeline,
            slug='lost',
            defaults={'name': 'Lost', 'display_order': 10, 'is_system': True, 'is_active': True},
        )
        self.stage_qualified, _ = LeadStage.objects.get_or_create(
            pipeline=self.pipeline,
            slug='qualified',
            defaults={'name': 'Qualified', 'display_order': 4, 'is_active': True},
        )

        self.prod_insight, _ = Product.objects.get_or_create(
            code='insight',
            defaults={'name': 'Insight', 'unit_price': Decimal('0.00'), 'is_active': True},
        )
        self.prod_watch, _ = Product.objects.get_or_create(
            code='watch',
            defaults={'name': 'Watch', 'unit_price': Decimal('0.00'), 'is_active': True},
        )

        self.state = WebsiteSyncState.get_solo()
        self.state.enabled = True
        self.state.save(update_fields=['enabled'])
        self.secret = self.state.generate_secret(save=True)

    def _post_sync(self, payload, secret=None, query=''):
        headers = {}
        if secret is not None:
            headers['HTTP_X_WEBHOOK_SECRET'] = secret
        return self.client.post(f'{self.url}{query}', payload, format='json', **headers)

    def _person_payload(self, **overrides):
        base = {
            'website_lead_id': str(uuid.uuid4()),
            'updated_at': '2026-12-20T09:58:12Z',
            'deleted': False,
            'name': 'Test Person',
            'email': 'person@example.com',
            'phone': '+44 20 0000 0000',
            'company': 'Example Ltd',
            'vertical': 'Retail',
            'business_size': '11–50 people',
            'country': 'United Kingdom',
            'country_source': 'phone',
            'time_zone': 'Europe/London',
            'classification': 'unclassified',
            'classification_reason': None,
            'email_verified': True,
            'auth_method': 'google',
            'first_capture_method': 'demo',
            'last_capture_method': 'demo',
            'first_touch': {
                'at': '2026-12-18T08:00:00Z',
                'channel': 'Paid search',
                'utm_source': 'google',
                'utm_medium': 'cpc',
                'utm_campaign': 'uk-insight',
                'click_id': True,
                'landing_page': '/insight',
            },
            'latest_touch': {
                'at': '2026-12-20T09:50:00Z',
                'channel': 'Direct',
                'click_id': False,
                'landing_page': '/insight',
            },
            'products_interest': ['insight'],
            'products_viewed': ['insight', 'watch'],
            'chat_answers': {'tools': 'Tally, Excel', 'goal': 'Weekly sales numbers'},
            'question': 'Can Insight read our SQL Server?',
            'updates_opt_in': False,
            'whatsapp_ok': False,
            'submissions': 1,
            'sign_in_count': 1,
            'created_at': '2026-12-18T08:01:00Z',
            'last_sign_in_at': '2026-12-18T08:01:00Z',
            'last_activity_at': '2026-12-20T09:58:12Z',
            'enquiries': [
                {
                    'external_id': f'activity:{uuid.uuid4().hex[:12]}',
                    'kind': 'demo_request',
                    'occurred_at': '2026-12-20T09:58:12Z',
                    'products': ['insight'],
                    'interests': [],
                    'message': 'Demo please',
                    'page': '/insight',
                    'touch': {},
                }
            ],
            'activities': [],
        }
        base.update(overrides)
        return base

    def test_t1_auth_and_enabled_checks(self):
        payload = {'mode': 'live', 'people': [self._person_payload()]}
        r_missing = self._post_sync(payload, secret=None)
        self.assertEqual(r_missing.status_code, status.HTTP_401_UNAUTHORIZED)

        r_wrong = self._post_sync(payload, secret='wrong_secret')
        self.assertEqual(r_wrong.status_code, status.HTTP_401_UNAUTHORIZED)

        self.state.enabled = False
        self.state.save(update_fields=['enabled'])
        r_off = self._post_sync(payload, secret=self.secret)
        self.assertEqual(r_off.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(WebsiteProfile.objects.count(), 0)

    def test_t2_batch_over_50_rejected(self):
        people = [self._person_payload(email=f'p{i}@example.com') for i in range(51)]
        resp = self._post_sync({'mode': 'live', 'people': people}, secret=self.secret)
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_t3_chat_only_unclassified_creates_inbox_contact_only(self):
        person = self._person_payload(
            first_capture_method='chat',
            classification='unclassified',
            enquiries=[],
            activities=[{'external_id': 'act:1', 'kind': 'chat_answer', 'occurred_at': '2026-12-20T09:58:12Z'}],
        )
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        res = resp.data['results'][0]
        self.assertEqual(res['status'], 'created')
        self.assertIsNotNone(res['contact_id'])
        self.assertIsNone(res['lead_id'])
        self.assertEqual(Lead.objects.count(), 0)
        self.assertEqual(Notification.objects.count(), 0)

    def test_t4_demo_request_creates_lead_product_inquiry_activity_and_notification(self):
        person = self._person_payload()
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        res = resp.data['results'][0]
        self.assertEqual(res['status'], 'created')
        lead = Lead.objects.get(pk=res['lead_id'])
        self.assertEqual(lead.stage, self.stage_new)
        self.assertEqual(lead.source.name, 'entaura.ai: Book a demo')
        self.assertEqual(lead.lead_type, Lead.LeadType.INBOUND)
        self.assertEqual(lead.company_size, '11-50')
        self.assertTrue(LeadProduct.objects.filter(lead=lead, product=self.prod_insight).exists())
        self.assertEqual(WebsiteInquiry.objects.filter(lead=lead, kind='demo_request').count(), 1)
        self.assertTrue(ActivityLog.objects.filter(entity_id=str(lead.id), action=ActivityLog.ActionType.WEBSITE_DEMO_REQUESTED).exists())
        self.assertGreater(Notification.objects.count(), 0)

    def test_t5_idempotent_duplicate_payload(self):
        person = self._person_payload()
        r1 = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        self.assertEqual(r1.data['results'][0]['status'], 'created')
        counts_before = (Contact.objects.count(), Lead.objects.count(), WebsiteProfile.objects.count(), WebsiteInquiry.objects.count())

        r2 = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        self.assertEqual(r2.data['results'][0]['status'], 'unchanged')
        counts_after = (Contact.objects.count(), Lead.objects.count(), WebsiteProfile.objects.count(), WebsiteInquiry.objects.count())
        self.assertEqual(counts_before, counts_after)

    def test_t6_older_updated_at_does_not_rollback_profile_but_adds_new_enquiry(self):
        wid = str(uuid.uuid4())
        p1 = self._person_payload(website_lead_id=wid, updated_at='2026-12-20T12:00:00Z', time_zone='Europe/London')
        self._post_sync({'mode': 'live', 'people': [p1]}, secret=self.secret)

        p2 = self._person_payload(
            website_lead_id=wid,
            updated_at='2026-12-19T12:00:00Z',
            time_zone='America/New_York',
            enquiries=[{'external_id': 'enq:new_older_ts', 'kind': 'contact_enquiry', 'occurred_at': '2026-12-19T12:00:00Z', 'message': 'Late arrival'}],
        )
        r2 = self._post_sync({'mode': 'live', 'people': [p2]}, secret=self.secret)
        self.assertEqual(r2.data['results'][0]['status'], 'updated')
        prof = WebsiteProfile.objects.get(website_lead_id=wid)
        self.assertEqual(prof.time_zone, 'Europe/London')
        self.assertTrue(WebsiteInquiry.objects.filter(external_id='enq:new_older_ts').exists())

    def test_t7_email_matches_open_lead_preserves_owner_stage_and_typed_fields(self):
        existing_lead = Lead.objects.create(
            name='Typed Name',
            email='open@example.com',
            phone='+1 999-000-1111',
            company_name='Typed Co',
            pipeline=self.pipeline,
            stage=self.stage_qualified,
            assigned_to=self.exec1,
        )
        person = self._person_payload(
            email='OPEN@example.com',
            name='Different Name',
            phone='+44 111 222 333',
            company='Different Co',
        )
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        res = resp.data['results'][0]
        self.assertEqual(res['lead_id'], existing_lead.id)
        existing_lead.refresh_from_db()
        self.assertEqual(existing_lead.assigned_to, self.exec1)
        self.assertEqual(existing_lead.stage, self.stage_qualified)
        self.assertEqual(existing_lead.name, 'Typed Name')
        self.assertEqual(existing_lead.phone, '+1 999-000-1111')
        self.assertTrue(Notification.objects.filter(recipient=self.exec1).exists())

    def test_t8_email_matches_won_lead_customer_creates_new_existing_customer_lead(self):
        old_lead = Lead.objects.create(
            name='Won Person',
            email='won@example.com',
            pipeline=self.pipeline,
            stage=self.stage_won,
            assigned_to=self.exec1,
        )
        Customer.objects.create(
            lead=old_lead,
            name='Won Person',
            email='won@example.com',
            company_name='Won Co',
        )
        person = self._person_payload(email='won@example.com', name='Won Person')
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        new_lead_id = resp.data['results'][0]['lead_id']
        self.assertNotEqual(new_lead_id, old_lead.id)
        new_lead = Lead.objects.get(pk=new_lead_id)
        self.assertEqual(new_lead.lead_type, Lead.LeadType.EXISTING_CUSTOMER)
        old_lead.refresh_from_db()
        self.assertEqual(old_lead.stage, self.stage_won)
        prof = WebsiteProfile.objects.get(website_lead_id=person['website_lead_id'])
        self.assertEqual(prof.lead_id, new_lead.id)

    def test_t9_same_phone_different_email_sets_possible_duplicate_without_merge(self):
        c1 = Contact.objects.create(name='Original', email='first@example.com', phone='+44 20 1234 5678')
        person = self._person_payload(email='second@example.com', phone='00442012345678')
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        res = resp.data['results'][0]
        self.assertNotEqual(res['contact_id'], c1.id)
        self.assertIn('possible_duplicate', res['flags'])
        prof = WebsiteProfile.objects.get(website_lead_id=person['website_lead_id'])
        self.assertEqual(prof.possible_duplicate_of_id, c1.id)

    def test_t10_company_domain_vs_public_domain_duplicate_flag(self):
        Contact.objects.create(name='Colleague', email='a@acme-corp.example', phone='')
        Contact.objects.create(name='Gmail User', email='x@gmail.com', phone='')

        p_corp = self._person_payload(email='b@acme-corp.example', phone='')
        p_gmail = self._person_payload(email='y@gmail.com', phone='')
        resp = self._post_sync({'mode': 'live', 'people': [p_corp, p_gmail]}, secret=self.secret)
        self.assertIn('possible_duplicate', resp.data['results'][0]['flags'])
        self.assertNotIn('possible_duplicate', resp.data['results'][1]['flags'])

    def test_t11_unverified_email_matching_existing_lead_does_not_overwrite_or_add_products(self):
        lead = Lead.objects.create(
            name='Existing',
            email='unverified@example.com',
            phone='',
            company_name='',
            pipeline=self.pipeline,
            stage=self.stage_new,
        )
        person = self._person_payload(
            email='unverified@example.com',
            email_verified=False,
            phone='+44 7777 888999',
            company='Spoofed Co',
            products_interest=['insight'],
        )
        self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        lead.refresh_from_db()
        self.assertEqual(lead.phone, '')
        self.assertEqual(lead.company_name, '')
        self.assertFalse(LeadProduct.objects.filter(lead=lead).exists())
        self.assertEqual(WebsiteInquiry.objects.filter(lead=lead).count(), 1)

    def test_t12_internal_classification_for_new_person_skipped(self):
        person = self._person_payload(classification='internal')
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        self.assertEqual(resp.data['results'][0]['status'], 'skipped')
        self.assertEqual(WebsiteProfile.objects.count(), 0)
        self.assertEqual(Contact.objects.count(), 0)

    def test_t13_synced_person_reclassified_to_spam_logs_type_changed_without_deletion(self):
        wid = str(uuid.uuid4())
        p1 = self._person_payload(website_lead_id=wid, classification='unclassified')
        r1 = self._post_sync({'mode': 'live', 'people': [p1]}, secret=self.secret)
        lead_id = r1.data['results'][0]['lead_id']

        p2 = self._person_payload(website_lead_id=wid, classification='spam', updated_at='2026-12-21T10:00:00Z')
        r2 = self._post_sync({'mode': 'live', 'people': [p2]}, secret=self.secret)
        self.assertEqual(r2.data['results'][0]['status'], 'updated')
        self.assertTrue(WebsiteProfile.objects.filter(website_lead_id=wid, classification='spam').exists())
        self.assertTrue(ActivityLog.objects.filter(entity_id=str(lead_id), action=ActivityLog.ActionType.WEBSITE_TYPE_CHANGED).exists())

    def test_t14_first_touch_immutable_latest_touch_updates(self):
        wid = str(uuid.uuid4())
        p1 = self._person_payload(website_lead_id=wid)
        self._post_sync({'mode': 'live', 'people': [p1]}, secret=self.secret)

        p2 = self._person_payload(
            website_lead_id=wid,
            updated_at='2026-12-21T10:00:00Z',
            first_touch={'at': '2026-12-21T09:00:00Z', 'channel': 'Organic social'},
            latest_touch={'at': '2026-12-21T09:55:00Z', 'channel': 'Referral'},
        )
        self._post_sync({'mode': 'live', 'people': [p2]}, secret=self.secret)
        prof = WebsiteProfile.objects.get(website_lead_id=wid)
        self.assertEqual(prof.first_channel, 'Paid search')
        self.assertEqual(prof.latest_channel, 'Referral')

    def test_t15_products_viewed_only_does_not_create_lead_product(self):
        person = self._person_payload(
            products_interest=[],
            products_viewed=['watch'],
            enquiries=[{'external_id': 'enq:pv', 'kind': 'contact_enquiry', 'occurred_at': '2026-12-20T10:00:00Z', 'products': []}],
        )
        r = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        lead_id = r.data['results'][0]['lead_id']
        self.assertFalse(LeadProduct.objects.filter(lead_id=lead_id).exists())

    def test_t16_unmapped_business_size_leaves_company_size_empty_and_stores_raw(self):
        person = self._person_payload(business_size='201–1,000 people')
        r = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        lead = Lead.objects.get(pk=r.data['results'][0]['lead_id'])
        prof = WebsiteProfile.objects.get(website_lead_id=person['website_lead_id'])
        self.assertEqual(lead.company_size, '')
        self.assertEqual(prof.company_size_raw, '201–1,000 people')

    def test_t17_deleted_true_removes_profile_inquiries_blanks_notes_and_flags_lead(self):
        wid = str(uuid.uuid4())
        p1 = self._person_payload(website_lead_id=wid)
        r1 = self._post_sync({'mode': 'live', 'people': [p1]}, secret=self.secret)
        lead_id = r1.data['results'][0]['lead_id']

        r2 = self._post_sync({'mode': 'live', 'people': [{'website_lead_id': wid, 'deleted': True}]}, secret=self.secret)
        self.assertEqual(r2.data['results'][0]['status'], 'updated')
        self.assertFalse(WebsiteProfile.objects.filter(website_lead_id=wid).exists())
        self.assertEqual(WebsiteInquiry.objects.filter(lead_id=lead_id).count(), 0)
        lead = Lead.objects.get(pk=lead_id)
        self.assertTrue(lead.website_deleted_flag)
        notes = list(LeadNote.objects.filter(lead=lead).values_list('note_text', flat=True))
        self.assertTrue(all(n == '[Website data removed]' for n in notes))

    def test_t18_dry_run_returns_planned_actions_without_db_writes(self):
        person = self._person_payload()
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret, query='?dry_run=1')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        flags = resp.data['results'][0]['flags']
        self.assertIn('would_create_contact', flags)
        self.assertIn('would_create_lead', flags)
        self.assertEqual(WebsiteProfile.objects.count(), 0)
        self.assertEqual(Contact.objects.count(), 0)
        self.assertEqual(Lead.objects.count(), 0)

    def test_t19_test_mode_uses_test_source_and_skips_notifications(self):
        person = self._person_payload()
        resp = self._post_sync({'mode': 'test', 'people': [person]}, secret=self.secret)
        lead = Lead.objects.get(pk=resp.data['results'][0]['lead_id'])
        self.assertEqual(lead.source.name, 'entaura.ai: TEST')
        self.assertEqual(Notification.objects.count(), 0)

    def test_t20_role_permissions_for_sync_settings_and_lead_isolation(self):
        # Executive & Partner cannot access sync settings or regenerate secret
        for usr in (self.exec1, self.partner):
            self.client.force_authenticate(user=usr)
            self.assertEqual(self.client.get(self.settings_url).status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(self.client.post(self.regen_url).status_code, status.HTTP_403_FORBIDDEN)

        # Manager & Admin can access sync settings
        self.client.force_authenticate(user=self.manager)
        self.assertEqual(self.client.get(self.settings_url).status_code, status.HTTP_200_OK)

        self.client.force_authenticate(user=self.admin)
        regen = self.client.post(self.regen_url)
        self.assertEqual(regen.status_code, status.HTTP_200_OK)
        self.assertIn('secret', regen.data)

        # Executive 2 cannot view Executive 1's lead
        lead_e1 = Lead.objects.create(name='E1 Lead', email='e1@example.com', pipeline=self.pipeline, stage=self.stage_new, assigned_to=self.exec1)
        self.client.force_authenticate(user=self.exec2)
        self.assertIn(self.client.get(f'/api/leads/{lead_e1.id}/').status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))

    def test_t21_no_pii_in_sync_logs(self):
        person = self._person_payload(
            name='Sensitive SecretName',
            email='sensitive.pii@example.com',
            phone='+44 7700 900123',
            question='Secret private message text',
        )
        with self.assertLogs('leads.views_website_sync', level='INFO') as cm:
            self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        joined = '\n'.join(cm.output)
        self.assertNotIn('Sensitive SecretName', joined)
        self.assertNotIn('sensitive.pii@example.com', joined)
        self.assertNotIn('900123', joined)
        self.assertNotIn('Secret private message text', joined)

    @override_settings(WEBSITE_SYNC_GO_LIVE_DATE='2026-12-19T00:00:00Z')
    def test_history_mode_skips_stage_tasks_and_notifications_before_go_live(self):
        StageTaskRule.objects.create(
            stage=self.stage_new,
            name='Auto Task',
            title='Auto Task',
            is_mandatory=True,
            is_active=True,
        )
        person = self._person_payload(created_at='2026-12-10T10:00:00Z')
        resp = self._post_sync({'mode': 'history', 'people': [person]}, secret=self.secret)
        lead_id = resp.data['results'][0]['lead_id']
        self.assertEqual(LeadStageTask.objects.filter(lead_id=lead_id).count(), 0)
        self.assertEqual(Notification.objects.count(), 0)

    def test_website_sync_report_command(self):
        self._post_sync({'mode': 'live', 'people': [self._person_payload()]}, secret=self.secret)
        out = io.StringIO()
        call_command('website_sync_report', stdout=out)
        text = out.getvalue()
        self.assertIn('Website Sync Report', text)
        self.assertIn('Profiles total: 1', text)
        self.assertNotIn('person@example.com', text)

    def test_phase3_and_phase4_endpoints_and_partner_blocking(self):
        # Create a lead via sync + an inbox contact via sync
        r_lead = self._post_sync({'mode': 'live', 'people': [self._person_payload()]}, secret=self.secret)
        lead_id = r_lead.data['results'][0]['lead_id']
        Lead.objects.filter(pk=lead_id).update(assigned_to=self.exec1)

        inbox_person = self._person_payload(
            email='inbox@example.com',
            classification='unclassified',
            enquiries=[],
        )
        self._post_sync({'mode': 'live', 'people': [inbox_person]}, secret=self.secret)

        # Partner cannot access lead website endpoint, inbox, or marketing-sales report
        self.client.force_authenticate(user=self.partner)
        self.assertIn(self.client.get(f'/api/leads/{lead_id}/website/').status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))
        self.assertEqual(self.client.get('/api/reports/marketing-sales/').status_code, status.HTTP_403_FORBIDDEN)
        inbox_partner = self.client.get('/api/contacts/?website_inbox=1')
        self.assertIn(inbox_partner.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_200_OK))
        if inbox_partner.status_code == status.HTTP_200_OK:
            self.assertEqual(len(inbox_partner.data.get('results', [])), 0)

        # Exec1 can view own lead's website tab & mark inquiry handled
        self.client.force_authenticate(user=self.exec1)
        w_res = self.client.get(f'/api/leads/{lead_id}/website/')
        self.assertEqual(w_res.status_code, status.HTTP_200_OK)
        self.assertEqual(w_res.data['profile']['first_touch']['channel'], 'Paid search')
        inq_id = w_res.data['enquiries'][0]['id']
        h_res = self.client.post(f'/api/leads/website-inquiries/{inq_id}/handled/')
        self.assertEqual(h_res.status_code, status.HTTP_200_OK)
        self.assertTrue(h_res.data['handled'])

        # Admin can filter leads, view website inbox, and fetch marketing-sales report + CSV
        self.client.force_authenticate(user=self.admin)
        filtered = self.client.get('/api/leads/?from_website=yes&website_channel=Paid+search')
        self.assertEqual(filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(len(filtered.data.get('results', [])), 1)
        self.assertIsNotNone(filtered.data['results'][0]['website_summary'])

        inbox = self.client.get('/api/contacts/?website_inbox=1')
        self.assertEqual(inbox.status_code, status.HTTP_200_OK)
        self.assertEqual(len(inbox.data.get('results', [])), 1)

        rep = self.client.get('/api/reports/marketing-sales/?group=channel')
        self.assertEqual(rep.status_code, status.HTTP_200_OK)
        self.assertEqual(len(rep.data['rows']), 1)
        self.assertEqual(rep.data['rows'][0]['group_value'], 'Paid search')

        csv_res = self.client.get('/api/reports/marketing-sales/?group=channel&export=csv')
        self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
        self.assertIn('Paid search', csv_res.content.decode('utf-8'))

    def test_d3_general_enquiry_without_product_creates_valid_lead_with_zero_price(self):
        person = self._person_payload(
            products_interest=[],
            products_viewed=['watch'],
            enquiries=[{
                'external_id': 'enq:general_no_prod',
                'kind': 'contact_enquiry',
                'occurred_at': '2026-12-20T10:00:00Z',
                'products': [],
                'message': 'General Entaura enterprise inquiry',
            }],
        )
        resp = self._post_sync({'mode': 'live', 'people': [person]}, secret=self.secret)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        lead = Lead.objects.get(pk=resp.data['results'][0]['lead_id'])
        self.assertEqual(lead.pipeline, self.pipeline)
        self.assertEqual(lead.expected_value, Decimal('0.00'))
        self.assertFalse(LeadProduct.objects.filter(lead=lead).exists())
