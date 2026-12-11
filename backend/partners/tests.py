from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from activity.models import ActivityLog
from leads.models import InternalComment, Lead, LeadSource, LeadStage, Pipeline
from notifications.models import Notification
from partners.models import (
    DealRegistration,
    Partner,
    PartnerCertification,
    PartnerCommission,
    PartnerProduct,
    PartnerUser,
)
from products.models import LeadProduct, Product


class PartnerFrameworkTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Users
        self.admin = User.objects.create_user(
            email='admin@texol.test',
            password='Password@123',
            first_name='Admin',
            last_name='User',
            role=User.Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.manager = User.objects.create_user(
            email='manager@texol.test',
            password='Password@123',
            first_name='Sales',
            last_name='Manager',
            role=User.Role.MANAGER,
        )
        self.partner_manager = User.objects.create_user(
            email='pm@texol.test',
            password='Password@123',
            first_name='Partner',
            last_name='Manager',
            role=User.Role.PARTNER_MANAGER,
        )
        self.exec_user = User.objects.create_user(
            email='exec@texol.test',
            password='Password@123',
            first_name='Sales',
            last_name='Exec',
            role=User.Role.EXECUTIVE,
        )

        # Partners
        self.partner_a = Partner.objects.create(
            name='Alpha Resellers',
            code='PRT-ALPHA',
            partner_type=Partner.PartnerType.RESELLER,
            status=Partner.Status.ACTIVE,
            territory='APAC',
            default_commission_pct=Decimal('15.00'),
            owner=self.partner_manager,
            created_by=self.admin,
        )
        self.partner_b = Partner.objects.create(
            name='Beta Integrators',
            code='PRT-BETA',
            partner_type=Partner.PartnerType.SYSTEM_INTEGRATOR,
            status=Partner.Status.AUTHORISED,
            territory='EMEA',
            default_commission_pct=Decimal('10.00'),
            owner=self.partner_manager,
            created_by=self.admin,
        )

        # Partner Users
        self.pu_a_admin_user = User.objects.create_user(
            email='padmin_a@alpha.test',
            password='Password@123',
            first_name='Alice',
            last_name='Alpha',
            role=User.Role.PARTNER_USER,
        )
        self.pu_a_admin = PartnerUser.objects.create(
            partner=self.partner_a,
            user=self.pu_a_admin_user,
            role=PartnerUser.Role.PARTNER_ADMIN,
        )

        self.pu_a_rep_user = User.objects.create_user(
            email='prep_a@alpha.test',
            password='Password@123',
            first_name='Bob',
            last_name='Alpha',
            role=User.Role.PARTNER_USER,
        )
        self.pu_a_rep = PartnerUser.objects.create(
            partner=self.partner_a,
            user=self.pu_a_rep_user,
            role=PartnerUser.Role.PARTNER_REP,
        )

        self.pu_b_user = User.objects.create_user(
            email='puser_b@beta.test',
            password='Password@123',
            first_name='Carl',
            last_name='Beta',
            role=User.Role.PARTNER_USER,
        )
        self.pu_b = PartnerUser.objects.create(
            partner=self.partner_b,
            user=self.pu_b_user,
            role=PartnerUser.Role.PARTNER_ADMIN,
        )

        # Pipeline & Stages
        self.default_pipeline = Pipeline.get_default()
        self.stage_new, _ = LeadStage.objects.get_or_create(
            pipeline=self.default_pipeline,
            slug='new',
            defaults={'name': 'New', 'display_order': 1, 'is_system': True, 'win_probability': 10},
        )
        self.stage_qualified, _ = LeadStage.objects.get_or_create(
            pipeline=self.default_pipeline,
            slug='qualified',
            defaults={'name': 'Qualified', 'display_order': 2, 'is_system': False, 'win_probability': 70},
        )
        self.stage_won, _ = LeadStage.objects.get_or_create(
            pipeline=self.default_pipeline,
            slug='won',
            defaults={'name': 'Won', 'display_order': 3, 'is_system': True, 'win_probability': 100},
        )
        self.stage_lost, _ = LeadStage.objects.get_or_create(
            pipeline=self.default_pipeline,
            slug='lost',
            defaults={'name': 'Lost', 'display_order': 4, 'is_system': True, 'win_probability': 0},
        )

        # Products & custom product pipeline
        self.product_crm = Product.objects.create(
            name='Entaura CRM',
            code='ENTAURA-CRM',
            unit_price=Decimal('10000.00'),
            is_active=True,
            created_by=self.admin,
        )
        self.product_ai = Product.objects.create(
            name='Entaura AI Suite',
            code='ENTAURA-AI',
            unit_price=Decimal('25000.00'),
            is_active=True,
            created_by=self.admin,
        )
        self.ai_pipeline = Pipeline.objects.create(
            name='AI Suite Pipeline',
            slug='ai-suite-pipeline',
            product=self.product_ai,
            is_active=True,
        )
        self.ai_stage_new = LeadStage.objects.create(
            pipeline=self.ai_pipeline,
            name='New',
            slug='new',
            display_order=1,
            is_system=True,
            win_probability=15,
        )
        self.ai_stage_won = LeadStage.objects.create(
            pipeline=self.ai_pipeline,
            name='Won',
            slug='won',
            display_order=2,
            is_system=True,
            win_probability=100,
        )

        # Leads (Direct, Partner A, Partner B)
        self.source_direct = LeadSource.objects.create(name='Website')
        self.direct_lead = Lead.objects.create(
            name='Direct Prospect',
            phone='+15559990001',
            email='direct@prospect.com',
            company_name='Direct Corp',
            source=self.source_direct,
            pipeline=self.default_pipeline,
            stage=self.stage_new,
            assigned_to=self.exec_user,
            created_by=self.exec_user,
            expected_value=Decimal('5000.00'),
            win_probability_override=55,
            win_probability_reason='Internal executive assessment',
        )
        LeadProduct.objects.create(
            lead=self.direct_lead,
            product=self.product_crm,
            unit_price=self.product_crm.unit_price,
            quantity=1,
        )

        self.partner_a_lead = Lead.objects.create(
            name='Partner A Client',
            phone='+15558880001',
            email='client_a@example.com',
            company_name='Client A Ltd',
            pipeline=self.default_pipeline,
            stage=self.stage_qualified,
            lead_type=Lead.LeadType.PARTNER,
            partner=self.partner_a,
            assigned_to=self.pu_a_rep_user,
            created_by=self.partner_manager,
            expected_value=Decimal('20000.00'),
            win_probability_override=80,
            win_probability_reason='Confidential internal margin note',
        )

        self.partner_b_lead = Lead.objects.create(
            name='Partner B Client',
            phone='+15557770001',
            email='client_b@example.com',
            company_name='Client B Ltd',
            pipeline=self.default_pipeline,
            stage=self.stage_new,
            lead_type=Lead.LeadType.PARTNER,
            partner=self.partner_b,
            assigned_to=self.pu_b_user,
            created_by=self.partner_manager,
            expected_value=Decimal('30000.00'),
        )

    # ============================================================
    # 1. AUTH & ROLE EXPOSURE TESTS
    # ============================================================

    def test_auth_login_and_me_expose_partner_fields(self):
        login_res = self.client.post('/api/auth/login/', {
            'email': self.pu_a_admin_user.email,
            'password': 'Password@123',
        })
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        user_data = login_res.data['data']['user']
        self.assertEqual(user_data['role'], 'PARTNER_USER')
        self.assertEqual(user_data['partner_id'], self.partner_a.id)
        self.assertEqual(user_data['partner_name'], 'Alpha Resellers')
        self.assertEqual(user_data['partner_code'], 'PRT-ALPHA')
        self.assertEqual(user_data['partner_role'], 'PARTNER_ADMIN')

        self.client.force_authenticate(user=self.pu_a_admin_user)
        me_res = self.client.get('/api/auth/me/')
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['data']['partner_id'], self.partner_a.id)
        self.assertEqual(me_res.data['data']['partner_code'], 'PRT-ALPHA')
        self.assertEqual(me_res.data['data']['partner_role'], 'PARTNER_ADMIN')

    def test_partner_manager_can_manage_partner_users_but_not_internal_users(self):
        self.client.force_authenticate(user=self.partner_manager)

        # Create PARTNER_USER linked to partner_a
        res = self.client.post('/api/users/', {
            'email': 'newpartner@alpha.test',
            'first_name': 'New',
            'last_name': 'Partner',
            'role': 'PARTNER_USER',
            'password': 'StrongPassword@123',
            'partner_id': self.partner_a.id,
            'partner_role': 'PARTNER_REP',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['partner_id'], self.partner_a.id)
        self.assertEqual(res.data['partner_role'], 'PARTNER_REP')

        # Cannot create internal user
        res_internal = self.client.post('/api/users/', {
            'email': 'hacker@texol.test',
            'first_name': 'Hack',
            'last_name': 'Admin',
            'role': 'ADMIN',
            'password': 'StrongPassword@123',
        })
        self.assertEqual(res_internal.status_code, status.HTTP_403_FORBIDDEN)

        # Cannot modify internal executive user
        res_patch = self.client.patch(f'/api/users/{self.exec_user.id}/', {'first_name': 'Changed'})
        self.assertEqual(res_patch.status_code, status.HTTP_403_FORBIDDEN)

        # Cannot delete internal user
        res_del = self.client.delete(f'/api/users/{self.exec_user.id}/')
        self.assertEqual(res_del.status_code, status.HTTP_403_FORBIDDEN)

        # Can deactivate partner user
        new_uid = res.data['id']
        res_del_pu = self.client.delete(f'/api/users/{new_uid}/')
        self.assertEqual(res_del_pu.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.get(pk=new_uid).is_active)

    # ============================================================
    # 2. PARTNER CRUD, TRANSITION, DASHBOARD, PRODUCTS, CERTS
    # ============================================================

    def test_partner_crud_transition_and_dashboard(self):
        self.client.force_authenticate(user=self.partner_manager)
        create_res = self.client.post('/api/partners/', {
            'name': 'Gamma Cloud',
            'partner_type': 'REFERRAL',
            'territory': 'NA',
            'default_commission_pct': '12.50',
        })
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        pid = create_res.data['id']
        self.assertTrue(create_res.data['code'].startswith('PRT-'))

        trans_res = self.client.post(f'/api/partners/{pid}/transition-status/', {'status': 'AUTHORISED'})
        self.assertEqual(trans_res.status_code, status.HTTP_200_OK)
        self.assertEqual(trans_res.data['data']['status'], 'AUTHORISED')

        dash_res = self.client.get('/api/partners/dashboard/')
        self.assertEqual(dash_res.status_code, status.HTTP_200_OK)
        self.assertEqual(dash_res.data['data']['total_partners'], 3)
        self.assertEqual(dash_res.data['data']['active_partners'], 3)

    def test_partner_product_and_certification_crud(self):
        self.client.force_authenticate(user=self.partner_manager)
        pp_res = self.client.post('/api/partners/products/', {
            'partner': self.partner_a.id,
            'product': self.product_ai.id,
            'status': 'AUTHORISED',
            'territory': 'APAC',
            'commission_pct': '20.00',
        })
        self.assertEqual(pp_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(pp_res.data['authorised_by'], self.partner_manager.id)

        cert_res = self.client.post('/api/partners/certifications/', {
            'partner': self.partner_a.id,
            'user': self.pu_a_rep_user.id,
            'product': self.product_ai.id,
            'title': 'AI Suite Certified Architect',
            'status': 'CERTIFIED',
        })
        self.assertEqual(cert_res.status_code, status.HTTP_201_CREATED)
        self.assertIsNotNone(cert_res.data['certified_at'])

    def test_partner_admin_can_manage_own_partner_users_only(self):
        self.client.force_authenticate(user=self.pu_a_admin_user)
        # List only sees partner A users
        list_res = self.client.get('/api/partners/users/')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        partner_ids = {row['partner'] for row in list_res.data['results']}
        self.assertEqual(partner_ids, {self.partner_a.id})

        # Create inline user within partner A (even if partner B passed, forced to partner A)
        create_res = self.client.post('/api/partners/users/', {
            'partner': self.partner_b.id,
            'email': 'rep2@alpha.test',
            'password': 'StrongPassword@123',
            'first_name': 'Rep',
            'last_name': 'Two',
            'role': 'PARTNER_REP',
        })
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data['partner'], self.partner_a.id)

        # Cannot access partner B user
        other_res = self.client.get(f'/api/partners/users/{self.pu_b.id}/')
        self.assertEqual(other_res.status_code, status.HTTP_404_NOT_FOUND)

    # ============================================================
    # 3. DEAL REGISTRATION CONFLICT DETECTION & APPROVAL WORKFLOW
    # ============================================================

    def test_deal_registration_clean_submission_and_approval_creates_lead(self):
        self.client.force_authenticate(user=self.pu_a_rep_user)
        res = self.client.post('/api/partners/deal-registrations/', {
            'product': self.product_ai.id,
            'customer_name': 'Elena Rostova',
            'customer_company': 'Nova Robotics',
            'customer_email': 'elena@novarobotics.io',
            'customer_phone': '+14155551234',
            'territory': 'APAC',
            'expected_value': '50000.00',
            'evidence': 'Signed discovery notes',
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['status'], 'SUBMITTED')
        self.assertFalse(res.data['has_conflict'])
        self.assertTrue(res.data['registration_code'].startswith('DR-'))
        reg_id = res.data['id']

        # Partner Manager & Admin notified
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.partner_manager,
                entity_type='deal_registration',
                entity_id=str(reg_id),
            ).exists()
        )

        # Partner User cannot review
        forbidden_review = self.client.post(f'/api/partners/deal-registrations/{reg_id}/review/', {
            'decision': 'ACCEPT',
        })
        self.assertEqual(forbidden_review.status_code, status.HTTP_403_FORBIDDEN)

        # Partner Manager accepts deal registration
        self.client.force_authenticate(user=self.partner_manager)
        review_res = self.client.post(f'/api/partners/deal-registrations/{reg_id}/review/', {
            'decision': 'ACCEPT',
            'protection_days': 90,
            'review_notes': 'Approved for APAC protection',
        })
        self.assertEqual(review_res.status_code, status.HTTP_200_OK)
        data = review_res.data['data']
        self.assertEqual(data['status'], 'ACCEPTED')
        self.assertIsNotNone(data['protection_expires_at'])
        self.assertIsNotNone(data['lead'])

        lead = Lead.objects.get(pk=data['lead'])
        self.assertEqual(lead.partner_id, self.partner_a.id)
        self.assertEqual(lead.lead_type, Lead.LeadType.PARTNER)
        self.assertEqual(lead.source.name, 'Partner')
        self.assertEqual(lead.pipeline_id, self.ai_pipeline.id)
        self.assertTrue(LeadProduct.objects.filter(lead=lead, product=self.product_ai).exists())
        self.assertTrue(ActivityLog.objects.filter(entity_type='LEAD', entity_id=str(lead.id)).exists())
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.pu_a_rep_user,
                entity_type='lead',
                entity_id=str(lead.id),
            ).exists()
        )

    def test_deal_registration_conflict_detection_against_leads_and_registrations(self):
        self.client.force_authenticate(user=self.pu_a_rep_user)

        # 1. Conflict against active Lead via normalized phone
        res_phone = self.client.post('/api/partners/deal-registrations/', {
            'product': self.product_crm.id,
            'customer_name': 'Someone Else',
            'customer_company': 'Other Co',
            'customer_phone': '(555) 999-0001',
            'territory': 'APAC',
            'expected_value': '10000.00',
        })
        self.assertEqual(res_phone.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_phone.data['status'], 'CONFLICT_REVIEW')
        self.assertTrue(res_phone.data['has_conflict'])
        self.assertEqual(len(res_phone.data['conflict_details']['lead_conflicts']), 1)

        # 2. Conflict against active Lead via case-insensitive email
        res_email = self.client.post('/api/partners/deal-registrations/', {
            'product': self.product_crm.id,
            'customer_name': 'Direct Prospect',
            'customer_email': 'DIRECT@PROSPECT.COM',
            'territory': 'APAC',
        })
        self.assertEqual(res_email.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_email.data['status'], 'CONFLICT_REVIEW')
        self.assertTrue(res_email.data['has_conflict'])

        # 3. Conflict against active Lead via company + product
        res_comp = self.client.post('/api/partners/deal-registrations/', {
            'product': self.product_crm.id,
            'customer_name': 'New Contact',
            'customer_company': 'direct corp',
            'territory': 'APAC',
        })
        self.assertEqual(res_comp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_comp.data['status'], 'CONFLICT_REVIEW')
        self.assertTrue(res_comp.data['has_conflict'])

        # 4. Clean registration from Partner A, then duplicate registration from Partner B in same territory
        res_clean = self.client.post('/api/partners/deal-registrations/', {
            'product': self.product_ai.id,
            'customer_name': 'Orion Labs',
            'customer_company': 'Orion Labs Inc',
            'customer_email': 'buyer@orionlabs.com',
            'territory': 'GLOBAL',
            'expected_value': '40000.00',
        })
        self.assertEqual(res_clean.data['status'], 'SUBMITTED')

        self.client.force_authenticate(user=self.pu_b_user)
        res_dup_reg = self.client.post('/api/partners/deal-registrations/', {
            'product': self.product_ai.id,
            'customer_name': 'Orion Labs',
            'customer_company': 'Orion Labs Inc',
            'customer_email': 'BUYER@orionlabs.com',
            'territory': 'global',
            'expected_value': '42000.00',
        })
        self.assertEqual(res_dup_reg.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_dup_reg.data['status'], 'CONFLICT_REVIEW')
        self.assertTrue(res_dup_reg.data['has_conflict'])
        self.assertEqual(len(res_dup_reg.data['conflict_details']['registration_conflicts']), 1)

    def test_deal_registration_reject_workflow(self):
        reg = DealRegistration.objects.create(
            partner=self.partner_a,
            submitted_by=self.pu_a_rep_user,
            product=self.product_crm,
            customer_name='Reject Target',
            customer_email='reject@target.com',
            status=DealRegistration.Status.CONFLICT_REVIEW,
            has_conflict=True,
        )
        self.client.force_authenticate(user=self.partner_manager)
        res = self.client.post(f'/api/partners/deal-registrations/{reg.id}/review/', {
            'decision': 'REJECT',
            'review_notes': 'Duplicate of direct pipeline',
        })
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['data']['status'], 'REJECTED')
        self.assertIsNone(res.data['data']['lead'])
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.pu_a_rep_user,
                entity_type='deal_registration',
                entity_id=str(reg.id),
            ).exists()
        )

    # ============================================================
    # 4. COMMISSION AUTO-CREATION, APPROVE, MARK-PAID
    # ============================================================

    def test_won_partner_lead_auto_creates_commission_without_duplicates(self):
        # Product-specific commission rate 20%
        PartnerProduct.objects.create(
            partner=self.partner_a,
            product=self.product_ai,
            status=PartnerProduct.Status.AUTHORISED,
            commission_pct=Decimal('20.00'),
        )
        reg = DealRegistration.objects.create(
            partner=self.partner_a,
            submitted_by=self.pu_a_rep_user,
            product=self.product_ai,
            customer_name='Acme AI',
            customer_email='acme@ai.test',
            expected_value=Decimal('50000.00'),
            status=DealRegistration.Status.SUBMITTED,
        )
        self.client.force_authenticate(user=self.partner_manager)
        rev = self.client.post(f'/api/partners/deal-registrations/{reg.id}/review/', {'decision': 'ACCEPT'})
        lead = Lead.objects.get(pk=rev.data['data']['lead'])

        # Move lead to Won via API
        self.client.force_authenticate(user=self.admin)
        patch_res = self.client.patch(f'/api/leads/{lead.id}/', {'stage': self.ai_stage_won.id})
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)

        comms = PartnerCommission.objects.filter(partner=self.partner_a, lead=lead)
        self.assertEqual(comms.count(), 1)
        comm = comms.first()
        self.assertEqual(comm.commission_pct, Decimal('20.00'))
        self.assertEqual(comm.commission_amount, Decimal('10000.00'))
        self.assertEqual(comm.status, PartnerCommission.Status.ESTIMATED)

        reg.refresh_from_db()
        self.assertEqual(reg.status, DealRegistration.Status.CONVERTED)

        # Saving again should NOT create duplicate commission
        lead.notes.all()
        lead.expected_value = Decimal('55000.00')
        lead.save()
        self.assertEqual(PartnerCommission.objects.filter(partner=self.partner_a, lead=lead).count(), 1)

        # Partner user cannot approve commission
        self.client.force_authenticate(user=self.pu_a_admin_user)
        forbid_app = self.client.post(f'/api/partners/commissions/{comm.id}/approve/')
        self.assertEqual(forbid_app.status_code, status.HTTP_403_FORBIDDEN)

        # Partner Manager approves and marks paid
        self.client.force_authenticate(user=self.partner_manager)
        app_res = self.client.post(f'/api/partners/commissions/{comm.id}/approve/', {'notes': 'Verified PO'})
        self.assertEqual(app_res.status_code, status.HTTP_200_OK)
        self.assertEqual(app_res.data['data']['status'], 'APPROVED')

        paid_res = self.client.post(f'/api/partners/commissions/{comm.id}/mark-paid/', {'notes': 'Wire #901'})
        self.assertEqual(paid_res.status_code, status.HTTP_200_OK)
        self.assertEqual(paid_res.data['data']['status'], 'PAID')

    def test_portal_summary_scoping(self):
        self.client.force_authenticate(user=self.pu_a_admin_user)
        res = self.client.get('/api/partners/portal-summary/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['data']['partner']['id'], self.partner_a.id)

        # Probing another partner_id is blocked
        probe_res = self.client.get(f'/api/partners/portal-summary/?partner_id={self.partner_b.id}')
        self.assertEqual(probe_res.status_code, status.HTTP_403_FORBIDDEN)

        # Manager can inspect any partner_id
        self.client.force_authenticate(user=self.partner_manager)
        mgr_res = self.client.get(f'/api/partners/portal-summary/?partner_id={self.partner_b.id}')
        self.assertEqual(mgr_res.status_code, status.HTTP_200_OK)
        self.assertEqual(mgr_res.data['data']['partner']['id'], self.partner_b.id)

    # ============================================================
    # 5. BR-008 STRICT PARTNER ISOLATION TESTS
    # ============================================================

    def test_br008_strict_lead_isolation_and_internal_field_redaction(self):
        self.client.force_authenticate(user=self.pu_a_rep_user)

        # List leads: only Partner A leads visible
        list_res = self.client.get('/api/leads/')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        ids = {item['id'] for item in list_res.data['results']}
        self.assertEqual(ids, {self.partner_a_lead.id})
        lead_item = list_res.data['results'][0]
        self.assertEqual(lead_item['partner'], self.partner_a.id)
        self.assertEqual(lead_item['partner_name'], 'Alpha Resellers')
        self.assertEqual(lead_item['partner_code'], 'PRT-ALPHA')
        # Internal win probability override/reason stripped
        self.assertNotIn('win_probability_override', lead_item)
        self.assertNotIn('win_probability_reason', lead_item)
        self.assertNotIn('win_probability_reason', lead_item['stage_details'])

        # Detail of Partner A lead works, but win_probability_override/reason stripped
        det_res = self.client.get(f'/api/leads/{self.partner_a_lead.id}/')
        self.assertEqual(det_res.status_code, status.HTTP_200_OK)
        self.assertNotIn('win_probability_override', det_res.data)
        self.assertNotIn('win_probability_reason', det_res.data)

        # Partner user cannot mutate win_probability_override
        override_res = self.client.patch(f'/api/leads/{self.partner_a_lead.id}/', {
            'win_probability_override': 99,
        })
        self.assertEqual(override_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Cannot see or update Partner B lead or direct lead
        self.assertEqual(self.client.get(f'/api/leads/{self.partner_b_lead.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/leads/{self.direct_lead.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.patch(f'/api/leads/{self.partner_b_lead.id}/', {'name': 'Hacked'}).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Admin can filter leads by ?partner=
        self.client.force_authenticate(user=self.admin)
        filter_res = self.client.get(f'/api/leads/?partner={self.partner_b.id}')
        self.assertEqual(filter_res.status_code, status.HTTP_200_OK)
        self.assertEqual([r['id'] for r in filter_res.data['results']], [self.partner_b_lead.id])

    def test_br008_partner_user_blocked_from_internal_and_admin_endpoints(self):
        InternalComment.objects.create(
            lead=self.partner_a_lead,
            author=self.manager,
            content='Internal pricing margin discussion',
        )

        self.client.force_authenticate(user=self.pu_a_admin_user)

        # Internal comments -> 403
        self.assertEqual(
            self.client.get(f'/api/leads/{self.partner_a_lead.id}/comments/').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(f'/api/leads/{self.partner_a_lead.id}/comments/', {'content': 'Sneak'}).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get('/api/users/mention-suggestions/').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Non-partner admin endpoints -> 403
        self.assertEqual(self.client.get('/api/users/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post('/api/users/', {}).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/reports/summary/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/reports/export/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/reports/preview/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/chat/conversations/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/targets/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/leads/assignment-config/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post('/api/lead-stages/', {'name': 'Hack'}).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.post('/api/products/', {'name': 'Hack', 'code': 'HACK'}).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.post(f'/api/leads/{self.partner_a_lead.id}/convert/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post('/api/leads/import/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/partners/dashboard/').status_code, status.HTTP_403_FORBIDDEN)

