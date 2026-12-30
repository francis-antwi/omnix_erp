"""Document tests: upload, checksums, versioning, access control and bulk upload."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from apps.accounts.models import Role, User
from apps.company.models import Company
from apps.core.exceptions import BusinessRuleError
from apps.documents import services
from apps.documents.models import DocumentVersion


class DocumentTests(TestCase):
    """Document service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Docs Co")
        Role.ensure_defaults()
        self.owner = User.objects.create_user(email="owner@docs.test", password="Str0ngPass!234", first_name="Owner", company=self.company, role=Role.get_default("employee"))
        self.other = User.objects.create_user(email="other@docs.test", password="Str0ngPass!234", first_name="Other", company=self.company, role=Role.get_default("employee"))
        self.admin = User.objects.create_user(email="admin@docs.test", password="Str0ngPass!234", first_name="Admin", company=self.company, role=Role.get_default("administrator"))

    def _file(self, name="report.pdf", content=b"%PDF-1.4 test content", content_type="application/pdf"):
        return SimpleUploadedFile(name, content, content_type=content_type)

    def test_upload_creates_document_and_version(self):
        doc = services.upload_document(self.company, "Annual Report", self._file(), user=self.owner, tags="finance, annual")
        self.assertEqual(doc.version, 1)
        self.assertEqual(doc.file_type, "pdf")
        self.assertEqual(len(doc.checksum), 64)
        self.assertEqual(doc.tag_list, ["finance", "annual"])
        self.assertEqual(DocumentVersion.all_objects.filter(document=doc, version=1).count(), 1)

    def test_new_version_increments_and_keeps_history(self):
        doc = services.upload_document(self.company, "Policy", self._file("policy.docx", b"v1"), user=self.owner)
        services.create_new_version(doc, self._file("policy.docx", b"version two"), user=self.owner, notes="Updated")
        doc.refresh_from_db()
        self.assertEqual(doc.version, 2)
        self.assertEqual(doc.versions.count(), 2)
        self.assertEqual(doc.versions.order_by("-version").first().notes, "Updated")

    def test_invalid_extension_rejected(self):
        with self.assertRaises(BusinessRuleError):
            services.upload_document(self.company, "Bad", self._file("virus.exe", b"MZ"), user=self.owner)

    def test_access_control(self):
        public = services.upload_document(self.company, "Public", self._file(), user=self.owner, visibility="company")
        private = services.upload_document(self.company, "Private", self._file(), user=self.owner, visibility="private")
        restricted = services.upload_document(self.company, "Restricted", self._file(), user=self.owner, visibility="restricted", allowed_roles=[Role.get_default("accountant")])
        self.assertTrue(services.user_can_access(public, self.other))
        self.assertFalse(services.user_can_access(private, self.other))
        self.assertTrue(services.user_can_access(private, self.owner))
        self.assertFalse(services.user_can_access(restricted, self.other))
        self.assertTrue(services.user_can_access(restricted, self.admin))  # administrators manage documents
        accountant = User.objects.create_user(email="acc@docs.test", password="Str0ngPass!234", first_name="Acc", company=self.company, role=Role.get_default("accountant"))
        self.assertTrue(services.user_can_access(restricted, accountant))
        ids = {d.pk for d in services.accessible_documents(self.company, self.other)}
        self.assertIn(public.pk, ids)
        self.assertNotIn(private.pk, ids)

    def test_search_documents(self):
        services.upload_document(self.company, "Quarterly Budget", self._file(), user=self.owner, tags="budget")
        services.upload_document(self.company, "Employee Handbook", self._file(), user=self.owner)
        results = services.search_documents(self.company, self.other, "budget")
        self.assertEqual([d.title for d in results], ["Quarterly Budget"])
