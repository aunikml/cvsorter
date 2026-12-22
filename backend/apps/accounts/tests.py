"""Tests for Login, Token/Session Auth, User Management, and RBAC enforcement."""

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import UserRole, UserRoleProfile
from apps.workspaces.models import RecruitmentWorkspace

User = get_user_model()


@override_settings(REQUIRE_API_AUTH=True, GEMINI_API_KEY="")
class LoginAndRBACTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_user",
            password="AdminPassword123!",
            is_staff=True,
        )
        admin_profile = self.admin.role_profile
        admin_profile.role = UserRole.ADMIN
        admin_profile.save()

        self.recruiter = User.objects.create_user(
            username="recruiter_user",
            password="RecruiterPassword123!",
        )
        rec_profile = self.recruiter.role_profile
        rec_profile.role = UserRole.RECRUITER
        rec_profile.save()

        self.reviewer = User.objects.create_user(
            username="reviewer_user",
            password="ReviewerPassword123!",
        )
        rev_profile = self.reviewer.role_profile
        rev_profile.role = UserRole.REVIEWER
        rev_profile.save()

        self.workspace = RecruitmentWorkspace.objects.create(
            workspace_name="Engineering Hiring",
            job_title="Backend Engineer",
            department="Engineering",
            status="active",
            created_by=self.admin,
        )

    def test_unauthenticated_requests_return_401(self):
        for url in ("/api/workspaces/", "/api/documents/", "/api/system/status/", "/api/users/"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 401, f"Expected 401 for {url}")

    def test_login_me_change_password_and_logout(self):
        me_anon = self.client.get("/api/auth/me/")
        self.assertEqual(me_anon.status_code, 200)
        self.assertFalse(me_anon.data["authenticated"])

        login_resp = self.client.post(
            "/api/auth/login/",
            {"username": "recruiter_user", "password": "RecruiterPassword123!"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, 200)
        token = login_resp.data["token"]
        self.assertEqual(login_resp.data["user"]["role"], UserRole.RECRUITER)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        me_auth = self.client.get("/api/auth/me/")
        self.assertTrue(me_auth.data["authenticated"])
        self.assertEqual(me_auth.data["user"]["username"], "recruiter_user")

        pw_resp = self.client.post(
            "/api/auth/change-password/",
            {
                "current_password": "RecruiterPassword123!",
                "new_password": "NewRecruiterPassword123!",
            },
            format="json",
        )
        self.assertEqual(pw_resp.status_code, 200)

        logout_resp = self.client.post("/api/auth/logout/")
        self.assertEqual(logout_resp.status_code, 200)

        # Token invalidated after logout
        after_logout = self.client.get("/api/workspaces/")
        self.assertEqual(after_logout.status_code, 401)

    def test_admin_user_management_and_self_protection(self):
        self.client.force_authenticate(user=self.admin)

        create_resp = self.client.post(
            "/api/users/",
            {
                "username": "new_hm",
                "email": "hm@example.com",
                "password": "StrongPassword123!",
                "role": UserRole.REVIEWER,
                "department": "Product",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201)
        self.assertEqual(create_resp.data["role"], UserRole.REVIEWER)

        # Admin cannot remove own admin role
        self_demote = self.client.patch(
            f"/api/users/{self.admin.id}/",
            {"role": UserRole.REVIEWER},
            format="json",
        )
        self.assertEqual(self_demote.status_code, 400)

        # Admin can access system status & delete workspaces
        sys_resp = self.client.get("/api/system/status/")
        self.assertEqual(sys_resp.status_code, 200)

        del_ws = self.client.delete(f"/api/workspaces/{self.workspace.id}/")
        self.assertEqual(del_ws.status_code, 200)

    def test_recruiter_permissions(self):
        self.client.force_authenticate(user=self.recruiter)

        # Can create/update workspaces
        create_ws = self.client.post(
            "/api/workspaces/",
            {
                "workspace_name": "Data Science",
                "job_title": "Data Scientist",
                "department": "Analytics",
                "job_description": "Build predictive models and analytics dashboards.",
                "status": "active",
            },
            format="json",
        )
        self.assertEqual(create_ws.status_code, 201)

        # Cannot delete workspaces, manage users, or inspect system settings
        self.assertEqual(
            self.client.delete(f"/api/workspaces/{self.workspace.id}/").status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/users/").status_code, 403)
        self.assertEqual(self.client.get("/api/system/status/").status_code, 403)

    def test_reviewer_is_strictly_read_only(self):
        self.client.force_authenticate(user=self.reviewer)

        # Allowed reads
        self.assertEqual(self.client.get("/api/workspaces/").status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/workspaces/{self.workspace.id}/").status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/candidates/").status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard/statistics/").status_code, 200)

        # Blocked writes & admin endpoints
        self.assertEqual(
            self.client.post(
                "/api/workspaces/",
                {
                    "workspace_name": "Blocked",
                    "job_title": "Role",
                    "department": "Dept",
                },
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/workspaces/{self.workspace.id}/upload/single/",
                {"file": SimpleUploadedFile("cv.pdf", b"%PDF-1.4\n")},
                format="multipart",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/workspaces/{self.workspace.id}/documents/bulk-action/",
                {"action": "delete", "document_ids": []},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/system/status/").status_code, 403)
        self.assertEqual(self.client.get("/api/users/").status_code, 403)
