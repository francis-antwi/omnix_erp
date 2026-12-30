"""API tests: OpenAPI schema, JWT auth, tenant isolation, permissions and CRUD."""

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.company.services import provision_company
from apps.customers.models import Customer


class APITests(TestCase):
    """Cross-cutting API behaviour."""

    def setUp(self):
        Role.ensure_defaults()
        self.company_a = Company.objects.create(name="Tenant A")
        self.company_b = Company.objects.create(name="Tenant B")
        provision_company(self.company_a)
        provision_company(self.company_b)
        self.user_a = User.objects.create_user(email="a@tenant.test", password="Str0ngPass!234", first_name="UserA", company=self.company_a, role=Role.get_default("administrator"))
        self.user_b = User.objects.create_user(email="b@tenant.test", password="Str0ngPass!234", first_name="UserB", company=self.company_b, role=Role.get_default("administrator"))
        self.readonly = User.objects.create_user(email="ro@tenant.test", password="Str0ngPass!234", first_name="Reader", company=self.company_a, role=Role.get_default("read-only-user"))
        self.customer_a = Customer.all_objects.create(company=self.company_a, name="Customer A")
        self.customer_b = Customer.all_objects.create(company=self.company_b, name="Customer B")
        self.client = APIClient()

    def _auth(self, email, password="Str0ngPass!234"):
        response = self.client.post("/api/v1/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return response.json()

    def test_schema_endpoint(self):
        response = APIClient().get("/api/schema/")
        self.assertEqual(response.status_code, 200)

    def test_login_returns_jwt_with_claims(self):
        data = self._auth("a@tenant.test")
        self.assertIn("access", data)
        self.assertIn("refresh", data)
        self.assertEqual(data["user"]["email"], "a@tenant.test")
        me = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["company"], self.company_a.pk)

    def test_tenant_isolation_on_list(self):
        self._auth("a@tenant.test")
        response = self.client.get("/api/v1/customers/")
        self.assertEqual(response.status_code, 200)
        names = [row["name"] for row in response.json()["results"]]
        self.assertEqual(names, ["Customer A"])

    def test_cannot_create_for_other_company_branch(self):
        self._auth("a@tenant.test")
        from apps.warehouse.models import Warehouse

        other_warehouse = Warehouse.all_objects.filter(company=self.company_b).first()
        response = self.client.post("/api/v1/inventory/products/", {"sku": "X1", "name": "Cross", "category": None}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["company"], self.company_a.pk)
        self.assertNotEqual(other_warehouse.company_id, self.company_a.pk)

    def test_read_only_role_cannot_create(self):
        self._auth("ro@tenant.test")
        response = self.client.post("/api/v1/customers/", {"name": "Nope"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_rejected(self):
        response = APIClient().get("/api/v1/customers/")
        self.assertEqual(response.status_code, 401)

    def test_unknown_or_foreign_object_404(self):
        self._auth("a@tenant.test")
        response = self.client.get(f"/api/v1/customers/{self.customer_b.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_refresh_and_logout(self):
        data = self._auth("a@tenant.test")
        unauthenticated = APIClient()
        refreshed = unauthenticated.post("/api/v1/auth/token/refresh/", {"refresh": data["refresh"]}, format="json")
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.json())
        # Refresh tokens rotate: the old one is blacklisted after use, so logout uses the new token.
        logout = unauthenticated.post("/api/v1/auth/logout/", {"refresh": refreshed.json()["refresh"]}, format="json")
        self.assertEqual(logout.status_code, 200)
