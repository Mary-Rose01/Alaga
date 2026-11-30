from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AuditLog

User = get_user_model()
STRONG = 'Str0ng!Passw0rd#2026'


class ProfilePageAndEditTests(TestCase):
    def setUp(self):
        self.mho = User.objects.create_user(
            'mho_prof', password=STRONG, role='MHO',
            first_name='Maria', last_name='Lopez',
            email='maria@example.com', contact_number='09171234567',
        )
        self.bhw = User.objects.create_user(
            'bhw_prof', password=STRONG, role='BHW',
            first_name='Ana', last_name='Torres',
            email='ana@example.com',
        )

    def test_profile_page_structure_and_navigation_refinements(self):
        self.client.force_login(self.mho)
        resp = self.client.get(reverse('profile'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()

        # Profile sections & action
        for expected in (
            'Personal information',
            'Account information',
            'Edit profile',
            'Active account',
            'MHO Admin',
            'Municipal Health Office Admin',
            'View profile',
            'Sign out',
        ):
            self.assertIn(expected, html)

        # Simplified dropdown does not duplicate Settings or Sign out
        dropdown = html.split('id="userMenuPanel"')[1].split('</div>\n        </div>')[0]
        self.assertIn('View profile', dropdown)
        self.assertNotIn('Settings', dropdown)
        self.assertNotIn('Sign out', dropdown)

    def test_bhw_short_role_badge_in_topbar(self):
        self.client.force_login(self.bhw)
        resp = self.client.get(reverse('profile'))
        self.assertContains(resp, '>BHW<')
        self.assertContains(resp, 'Barangay Health Worker')

    def test_profile_edit_updates_permitted_fields_only(self):
        self.client.force_login(self.bhw)
        resp = self.client.post(reverse('profile_edit'), {
            'first_name': 'Ana Marie',
            'last_name': 'Torres-Cruz',
            'email': 'anamarie@example.com',
            'contact_number': '+639181234567',
            # Attempt to tamper with read-only fields
            'username': 'hacked_user',
            'role': 'MHO',
        })
        self.assertEqual(resp.status_code, 302)
        self.bhw.refresh_from_db()
        self.assertEqual(self.bhw.first_name, 'Ana Marie')
        self.assertEqual(self.bhw.last_name, 'Torres-Cruz')
        self.assertEqual(self.bhw.email, 'anamarie@example.com')
        self.assertEqual(self.bhw.contact_number, '09181234567')
        self.assertEqual(self.bhw.username, 'bhw_prof')
        self.assertEqual(self.bhw.role, 'BHW')
        self.assertTrue(AuditLog.objects.filter(action='profile.update', actor=self.bhw).exists())

    def test_profile_edit_rejects_duplicate_email_and_bad_phone(self):
        self.client.force_login(self.bhw)
        resp = self.client.post(reverse('profile_edit'), {
            'first_name': 'Ana',
            'last_name': 'Torres',
            'email': 'MARIA@example.com',
            'contact_number': 'invalid-phone',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Another account is already using this email address.')
        self.assertContains(resp, 'Enter a valid Philippine mobile number')

    def test_edit_profile_has_single_cancel_button(self):
        self.client.force_login(self.bhw)
        resp = self.client.get(reverse('profile_edit'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertEqual(html.count('>Cancel<'), 1)
        self.assertIn('Save changes', html)

    def test_auth_pages_have_no_emoji_toggles_and_have_password_checklist(self):
        for name in ('login', 'register'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode()
            self.assertNotIn('👁', html)
            self.assertNotIn('🔒', html)
            self.assertIn('icon-eye', html)
            self.assertIn('icon-eye-off', html)

        reg_html = self.client.get(reverse('register')).content.decode()
        for rule in ('At least 8 characters', 'Not entirely numeric', 'Not similar to your username or email', 'Not a commonly used password'):
            self.assertIn(rule, reg_html)
