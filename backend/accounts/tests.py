import re

from django.core import mail
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import User, StaffTarget
from leads.models import Lead, LeadStage
from followups.models import FollowUp
from chat.models import ChatMessage

class AuthenticationTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            email='testuser@crmlite.com',
            password='Password@123',
            first_name='Test',
            last_name='User',
            role=User.Role.EXECUTIVE
        )

    def test_valid_login(self):
        response = self.client.post('/api/auth/login/', {
            'email': 'testuser@crmlite.com',
            'password': 'Password@123'
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        self.assertIn('access', response.data['data'])
        self.assertIn('refresh', response.data['data'])
        self.assertEqual(response.data['data']['user']['email'], 'testuser@crmlite.com')

    def test_invalid_login(self):
        response = self.client.post('/api/auth/login/', {
            'email': 'testuser@crmlite.com',
            'password': 'WrongPassword'
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data['success'])

    def test_unauthenticated_protected_api(self):
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_authenticated_me_endpoint(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['data']['email'], 'testuser@crmlite.com')
        self.assertEqual(response.data['data']['role'], 'EXECUTIVE')

    def test_change_password_success(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post('/api/auth/change-password/', {
            'old_password': 'Password@123',
            'new_password': 'NewPassword@456',
            'confirm_new_password': 'NewPassword@456',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPassword@456'))

    def test_change_password_invalid_old(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post('/api/auth/change-password/', {
            'old_password': 'IncorrectPassword',
            'new_password': 'NewPassword@456',
            'confirm_new_password': 'NewPassword@456',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data['success'])

    def test_forgot_and_reset_password_flow(self):
        # 1. Request reset OTP (ensure no token/uid leaked in response)
        forgot_res = self.client.post('/api/auth/forgot-password/', {
            'email': 'testuser@crmlite.com'
        })
        self.assertEqual(forgot_res.status_code, status.HTTP_200_OK)
        self.assertTrue(forgot_res.data['success'])
        self.assertNotIn('token', forgot_res.data.get('data', {}))
        self.assertNotIn('uid', forgot_res.data.get('data', {}))

        # 2. Verify OTP was set in database
        self.user.refresh_from_db()
        self.assertTrue(self.user.reset_otp)
        self.assertEqual(len(self.user.reset_otp), 64)
        self.assertEqual(mail.outbox[-1].to, [self.user.email])
        otp = re.search(r'\b[0-9]{6}\b', mail.outbox[-1].body).group()
        self.assertNotEqual(otp, self.user.reset_otp)
        unknown = self.client.post('/api/auth/forgot-password/', {'email': 'unknown@example.com'})
        self.assertEqual(unknown.status_code, forgot_res.status_code)
        self.assertEqual(unknown.data, forgot_res.data)

        # 3. Test wrong code fails
        wrong_code_res = self.client.post('/api/auth/reset-password/', {
            'email': 'testuser@crmlite.com',
            'code': '000000',
            'new_password': 'ResetPassword@789',
            'confirm_new_password': 'ResetPassword@789'
        })
        self.assertEqual(wrong_code_res.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Reset password using valid 6-digit OTP code and email
        reset_res = self.client.post('/api/auth/reset-password/', {
            'email': 'testuser@crmlite.com',
            'code': otp,
            'new_password': 'ResetPassword@789',
            'confirm_new_password': 'ResetPassword@789'
        })
        self.assertEqual(reset_res.status_code, status.HTTP_200_OK)
        self.assertTrue(reset_res.data['success'])

        # 5. Verify OTP was invalidated after reset
        self.user.refresh_from_db()
        self.assertIsNone(self.user.reset_otp)

        # 6. Verify user can log in with new password
        login_res = self.client.post('/api/auth/login/', {
            'email': 'testuser@crmlite.com',
            'password': 'ResetPassword@789'
        })
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.assertTrue(login_res.data['success'])


    def test_public_admin_bootstrap_is_unavailable(self):
        self.assertEqual(self.client.get('/api/auth/bootstrap-admin/').status_code, 404)
        self.assertEqual(self.client.post('/api/auth/bootstrap-admin/', {}).status_code, 404)

    def test_authentication_rejects_unusable_password(self):
        self.user.set_unusable_password()
        self.user.save(update_fields=['password'])
        response = self.client.post('/api/auth/login/', {
            'email': self.user.email, 'password': 'Password@123',
        })
        self.assertEqual(response.status_code, 401)

    def test_password_reset_stops_after_five_wrong_codes(self):
        self.client.post('/api/auth/forgot-password/', {'email': self.user.email})
        code = re.search(r'\b[0-9]{6}\b', mail.outbox[-1].body).group()
        payload = {
            'email': self.user.email,
            'code': '000000',
            'new_password': 'Testing-Secure@2026',
            'confirm_new_password': 'Testing-Secure@2026',
        }
        for _ in range(5):
            self.assertEqual(self.client.post('/api/auth/reset-password/', payload).status_code, 400)
        payload['code'] = code
        self.assertEqual(self.client.post('/api/auth/reset-password/', payload).status_code, 400)

    def test_login_sets_httponly_refresh_cookie(self):
        response = self.client.post('/api/auth/login/', {
            'email': 'testuser@crmlite.com',
            'password': 'Password@123',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('refresh_token', response.cookies)
        cookie = response.cookies['refresh_token']
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')

    def test_logout_validates_token_ownership(self):
        other_user = User.objects.create_user(
            email='other@crmlite.com',
            password='Password@123',
            first_name='Other',
            last_name='User',
        )
        login_other = self.client.post('/api/auth/login/', {
            'email': 'other@crmlite.com',
            'password': 'Password@123',
        })
        other_refresh = login_other.data['data']['refresh']

        self.client.force_authenticate(user=self.user)
        res = self.client.post('/api/auth/logout/', {'refresh': other_refresh})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('does not belong', res.data['message'])

    def test_logout_blacklists_token_and_clears_cookie(self):
        login_res = self.client.post('/api/auth/login/', {
            'email': 'testuser@crmlite.com',
            'password': 'Password@123',
        })
        refresh_token = login_res.data['data']['refresh']

        self.client.force_authenticate(user=self.user)
        logout_res = self.client.post('/api/auth/logout/', {'refresh': refresh_token})
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        self.assertEqual(logout_res.cookies['refresh_token'].value, '')

        refresh_res = self.client.post('/api/auth/refresh/', {'refresh': refresh_token})
        self.assertEqual(refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password_revokes_all_refresh_tokens(self):
        login_res = self.client.post('/api/auth/login/', {
            'email': 'testuser@crmlite.com',
            'password': 'Password@123',
        })
        old_refresh = login_res.data['data']['refresh']

        self.client.force_authenticate(user=self.user)
        change_res = self.client.post('/api/auth/change-password/', {
            'old_password': 'Password@123',
            'new_password': 'NewPassword@456',
            'confirm_new_password': 'NewPassword@456',
        })
        self.assertEqual(change_res.status_code, status.HTTP_200_OK)

        refresh_res = self.client.post('/api/auth/refresh/', {'refresh': old_refresh})
        self.assertEqual(refresh_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_per_account_lockout_after_five_failed_attempts(self):
        from accounts.views import clear_failed_login
        locked_user = User.objects.create_user(
            email='locked_user@crmlite.com',
            password='Password@123',
            first_name='Locked',
            last_name='User',
        )
        clear_failed_login('locked_user@crmlite.com')

        for i in range(5):
            res = self.client.post('/api/auth/login/', {
                'email': 'locked_user@crmlite.com',
                'password': f'WrongPass{i}',
            })
            if i < 4:
                self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
            else:
                self.assertEqual(res.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
                self.assertIn('temporarily locked', res.data['message'])

        locked_res = self.client.post('/api/auth/login/', {
            'email': 'locked_user@crmlite.com',
            'password': 'Password@123',
        })
        self.assertEqual(locked_res.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        other = User.objects.create_user(
            email='unaffected@crmlite.com',
            password='Password@123',
            first_name='Unaffected',
            last_name='User',
        )
        unaffected_res = self.client.post('/api/auth/login/', {
            'email': 'unaffected@crmlite.com',
            'password': 'Password@123',
        })
        self.assertEqual(unaffected_res.status_code, status.HTTP_200_OK)
        clear_failed_login('locked_user@crmlite.com')

    def test_login_successful_resets_failed_counter(self):
        from accounts.views import clear_failed_login, get_failed_login_attempts
        counter_user = User.objects.create_user(
            email='counter_test@crmlite.com',
            password='Password@123',
            first_name='Counter',
            last_name='Test',
        )
        clear_failed_login('counter_test@crmlite.com')

        for _ in range(2):
            self.client.post('/api/auth/login/', {
                'email': 'counter_test@crmlite.com',
                'password': 'WrongPassword',
            })

        success_res = self.client.post('/api/auth/login/', {
            'email': 'counter_test@crmlite.com',
            'password': 'Password@123',
        })
        self.assertEqual(success_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_failed_login_attempts('counter_test@crmlite.com'), 0)
        clear_failed_login('counter_test@crmlite.com')


class StaffTargetTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin_user = User.objects.create_superuser(
            email='admin@crmlite.com',
            password='AdminPassword@123',
            first_name='Admin',
            last_name='Mentor',
            role=User.Role.ADMIN
        )
        self.staff_user1 = User.objects.create_user(
            email='sarah.rep@crmlite.com',
            password='StaffPassword@123',
            first_name='Sarah',
            last_name='Connor',
            role=User.Role.EXECUTIVE
        )
        self.staff_user2 = User.objects.create_user(
            email='john.rep@crmlite.com',
            password='StaffPassword@123',
            first_name='John',
            last_name='Doe',
            role=User.Role.EXECUTIVE
        )

        self.won_stage, _ = LeadStage.objects.get_or_create(
            slug='won',
            defaults={
                'name': 'Won Stage',
                'display_order': 10,
                'is_active': True,
                'is_system': True,
            }
        )
        self.new_stage, _ = LeadStage.objects.get_or_create(
            slug='new',
            defaults={
                'name': 'New Stage',
                'display_order': 1,
                'is_active': True,
                'is_system': True,
            }
        )

    def test_admin_can_set_custom_staff_target(self):
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.post('/api/targets/', {
            'user': self.staff_user1.id,
            'period_month': '2026-11',
            'daily_calls_target': 25,
            'daily_leads_target': 8,
            'daily_revenue_target': '12000.00',
            'monthly_calls_target': 500,
            'monthly_leads_target': 120,
            'monthly_deals_won_target': 10,
            'monthly_revenue_target': '250000.00',
            'notes': 'Q4 High-priority push for enterprise SaaS.'
        }, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        target = StaffTarget.objects.get(user=self.staff_user1, period_month='2026-11')
        self.assertEqual(target.daily_calls_target, 25)
        self.assertEqual(target.monthly_calls_target, 500)
        self.assertEqual(target.set_by, self.admin_user)
        self.assertEqual(target.notes, 'Q4 High-priority push for enterprise SaaS.')

    def test_executive_cannot_create_or_modify_targets(self):
        self.client.force_authenticate(user=self.staff_user1)
        response = self.client.post('/api/targets/', {
            'user': self.staff_user2.id,
            'period_month': '2026-11',
            'daily_calls_target': 50,
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_executive_can_view_own_target_and_progress(self):
        from decimal import Decimal
        from django.utils import timezone

        # Admin sets target for Sarah
        StaffTarget.objects.create(
            user=self.staff_user1,
            period_month='2026-11',
            daily_calls_target=10,
            daily_leads_target=4,
            daily_revenue_target=Decimal('10000.00'),
            monthly_calls_target=200,
            monthly_leads_target=50,
            monthly_deals_won_target=5,
            monthly_revenue_target=Decimal('100000.00'),
            set_by=self.admin_user
        )

        # Log some activities for Sarah
        now = timezone.now()
        lead = Lead.objects.create(
            name='Enterprise Prospect',
            phone='+919876543210',
            email='client@enterprise.com',
            stage=self.new_stage,
            assigned_to=self.staff_user1,
            expected_value=Decimal('50000.00')
        )

        FollowUp.objects.create(
            lead=lead,
            assigned_to=self.staff_user1,
            follow_up_at=now,
            status=FollowUp.Status.COMPLETED,
            completed_at=now
        )

        # Authenticate as Sarah
        self.client.force_authenticate(user=self.staff_user1)
        response = self.client.get('/api/targets/current/?month=2026-11')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        data = response.data['data']
        self.assertEqual(data['user_email'], 'sarah.rep@crmlite.com')
        self.assertEqual(data['daily']['calls']['actual'], 1)
        self.assertEqual(data['daily']['calls']['target'], 10)
        self.assertEqual(data['daily']['calls']['percentage'], 10.0)
        self.assertEqual(data['daily']['leads']['actual'], 1)

    def test_team_targets_overview_endpoint(self):
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.get('/api/targets/overview/?month=2026-11')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        data = response.data['data']
        self.assertIn('team_aggregates', data)
        self.assertIn('leaderboard', data)
        self.assertIn('presets', data)
        self.assertGreaterEqual(data['total_staff_count'], 2)


class UserManagementAndLifecycleTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()

        self.admin1 = User.objects.create_user(
            email='admin1@crmlite.com',
            password='AdminPassword@123',
            first_name='Admin',
            last_name='One',
            role=User.Role.ADMIN
        )
        self.stage = LeadStage.objects.create(name='New Stage M11', slug='new-m11', display_order=1)

    def test_admin_cannot_delete_self(self):
        self.client.force_authenticate(user=self.admin1)
        response = self.client.delete(f'/api/users/{self.admin1.id}/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('cannot delete your own', response.data['message'].lower())

    def test_last_admin_cannot_be_deleted(self):
        other_user = User.objects.create_user(
            email='other_admin@crmlite.com',
            password='Password@123',
            role=User.Role.EXECUTIVE
        )
        # Authenticate as executive first, should be forbidden
        self.client.force_authenticate(user=other_user)
        response = self.client.delete(f'/api/users/{self.admin1.id}/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        # Authenticate as a temporary second admin who deletes admin1 when admin1 is the target
        admin2 = User.objects.create_user(
            email='admin2@crmlite.com',
            password='Password@123',
            role=User.Role.ADMIN
        )
        # Now 2 active admins. Deleting admin2 is permitted.
        self.client.force_authenticate(user=self.admin1)
        response = self.client.delete(f'/api/users/{admin2.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Now only 1 active admin remains (admin1). Deactivating admin1 from admin2 (who is now inactive) or any other path fails.
        # Let's verify admin1 cannot be deleted when it is the sole active admin:
        # Re-activate admin2 temporarily to attempt deletion
        admin2.is_active = True
        admin2.save()
        admin1_temp = User.objects.create_user(
            email='admin_temp@crmlite.com',
            password='Password@123',
            role=User.Role.ADMIN
        )
        # admin1, admin2, admin_temp are active (3). Deactivate admin2 and admin_temp.
        admin2.is_active = False
        admin2.save()
        # Authenticate as admin_temp, delete admin1
        self.client.force_authenticate(user=admin1_temp)
        # But if admin_temp is the ONLY active admin left:
        self.admin1.is_active = False
        self.admin1.save()
        # Now admin1_temp is the only active admin
        response = self.client.delete(f'/api/users/{admin1_temp.id}/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_last_admin_cannot_be_demoted_or_deactivated_via_patch(self):
        # admin1 is the only active admin
        self.client.force_authenticate(user=self.admin1)

        # Try demoting role to MANAGER
        response = self.client.patch(f'/api/users/{self.admin1.id}/', {'role': User.Role.MANAGER})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot demote or deactivate', str(response.data))

        # Try setting is_active to False
        response = self.client.patch(f'/api/users/{self.admin1.id}/', {'is_active': False})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Cannot demote or deactivate', str(response.data))

        # Adding another active admin allows demotion
        admin2 = User.objects.create_user(
            email='admin2@crmlite.com',
            password='Password@123',
            role=User.Role.ADMIN
        )
        response = self.client.patch(f'/api/users/{self.admin1.id}/', {'role': User.Role.MANAGER})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.admin1.refresh_from_db()
        self.assertEqual(self.admin1.role, User.Role.MANAGER)

    def test_user_deletion_performs_soft_deactivation_and_reassigns_leads(self):
        self.client.force_authenticate(user=self.admin1)

        target_user = User.objects.create_user(
            email='sales_rep@crmlite.com',
            password='Password@123',
            first_name='Sales',
            last_name='Rep',
            role=User.Role.EXECUTIVE
        )

        lead1 = Lead.objects.create(
            name='Target Prospect',
            company_name='Target Company',
            stage=self.stage,
            assigned_to=target_user
        )

        chat_msg = ChatMessage.objects.create(
            sender=target_user,
            recipient=self.admin1,
            message='Confirmed initial deal discussion with Client A'
        )

        # Delete (soft deactivate) target_user with reassignment to admin1
        response = self.client.delete(f'/api/users/{target_user.id}/', {'reassign_to': self.admin1.id})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['reassigned_leads_count'], 1)

        target_user.refresh_from_db()
        self.assertFalse(target_user.is_active)
        self.assertFalse(target_user.has_usable_password())

        # Verify chat message was NOT cascaded/deleted
        self.assertTrue(ChatMessage.objects.filter(id=chat_msg.id).exists())
        self.assertEqual(ChatMessage.objects.get(id=chat_msg.id).sender, target_user)

        # Verify lead was reassigned
        lead1.refresh_from_db()
        self.assertEqual(lead1.assigned_to, self.admin1)

        # Verify deactivated user cannot log in
        unauth_client = APIClient()
        login_resp = unauth_client.post('/api/auth/login/', {
            'email': 'sales_rep@crmlite.com',
            'password': 'Password@123'
        })
        self.assertEqual(login_resp.status_code, status.HTTP_401_UNAUTHORIZED)


