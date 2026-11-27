"""Integration tests. Each test creates and drops its own PostgreSQL database."""
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
import re
import unittest
from uuid import uuid4

import psycopg
from psycopg import errors, sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from app import create_app
from config import Config


DATABASE_DIR = Path(__file__).resolve().parents[1] / "database"
SECTIONS = ("properties", "owners", "tenants", "leases", "payments", "maintenance")


class EstateDeskTests(unittest.TestCase):
    def setUp(self):
        self.database_name = "estatedesk_test_" + uuid4().hex
        server = Config.DATABASE_URL or make_conninfo(
            host=Config.DB_HOST, port=Config.DB_PORT, dbname=Config.POSTGRES_DB,
            user=Config.POSTGRES_USER, password=Config.POSTGRES_PASSWORD,
        )
        registry = psycopg.connect(server, autocommit=True)
        self.addCleanup(registry.close)
        quoted_name = sql.Identifier(self.database_name)
        registry.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(quoted_name))
        self.addCleanup(registry.execute, sql.SQL("DROP DATABASE {}").format(quoted_name))

        self.dsn = make_conninfo(server, dbname=self.database_name)
        self.db = self.connect()
        self.addCleanup(self.db.close)
        with self.db.transaction():
            for name in ("schema.sql", "sample_data.sql"):
                self.db.execute((DATABASE_DIR / name).read_text(encoding="utf-8"))
        self.today = self.db.execute("SELECT CURRENT_DATE AS today").fetchone()["today"]

        self.client = create_app({
            "TESTING": True, "SECRET_KEY": "test-session-signing-key",
            "DATABASE_URL": self.dsn, "SESSION_COOKIE_SECURE": False,
        }).test_client()

    def connect(self):
        return psycopg.connect(
            self.dsn, autocommit=True, row_factory=dict_row,
            options="-c timezone=Europe/Istanbul",
        )

    def csrf(self, path="/"):
        body = self.client.get(path).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', body)[1]

    def post(self, path, data=None, token_path="/"):
        return self.client.post(path, data={**(data or {}), "csrf_token": self.csrf(token_path)})

    def login(self, username="admin", password="AdminDemo!341"):
        return self.post("/login", {"username": username, "password": password}, "/login")

    def test_exactly_seven_tables_and_seed_counts(self):
        tables = self.db.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        """).fetchall()
        expected = {"owners": 5, "properties": 8, "tenants": 5, "leases": 5,
                    "payments": 10, "maintenance": 5, "app_users": 3}
        self.assertEqual({row["table_name"] for row in tables}, set(expected))
        for table, count in expected.items():
            query = sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(table))
            self.assertEqual(self.db.execute(query).fetchone()["n"], count)
        cities = self.db.execute("SELECT DISTINCT city FROM properties").fetchall()
        self.assertEqual({row["city"] for row in cities}, {"Ankara", "Istanbul", "Izmir"})
        hashes = self.db.execute("SELECT password_hash FROM app_users").fetchall()
        self.assertTrue(all(row["password_hash"].startswith("scrypt:") for row in hashes))

    def test_login_logout_and_authentication_required(self):
        for path in ("/", "/properties", "/properties/1", "/owners/new"):
            self.assertIn("/login", self.client.get(path).location)
        wrong = self.login(password="wrong password")
        self.assertEqual(wrong.status_code, 401)
        self.assertIn(b"Invalid username or password", wrong.data)
        self.assertEqual(self.login().status_code, 302)
        self.assertIn(b"Welcome back, admin", self.client.get("/").data)
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.post("/logout").status_code, 302)
        self.assertIn("/login", self.client.get("/").location)

    def test_standard_users_can_read_but_cannot_write(self):
        for username, password in (("viewer1", "ViewerOne!341"), ("viewer2", "ViewerTwo!341")):
            with self.subTest(username=username):
                self.assertEqual(self.login(username, password).status_code, 302)
                token = self.csrf()
                for section in SECTIONS:
                    listing = self.client.get(f"/{section}")
                    self.assertEqual(listing.status_code, 200)
                    self.assertNotIn(b">Edit ", listing.data)
                    self.assertNotIn(b"> Add ", listing.data)
                    self.assertEqual(self.client.get(f"/{section}/new").status_code, 403)
                    self.assertEqual(self.client.get(f"/{section}/1/edit").status_code, 403)
                    for path in ("new", "1/edit", "1/delete"):
                        response = self.client.post(f"/{section}/{path}", data={"csrf_token": token})
                        self.assertEqual(response.status_code, 403)
                self.assertEqual(self.client.get("/tenants/1").status_code, 200)
                self.assertEqual(self.post("/logout").status_code, 302)

    def test_csrf_required_for_login_logout_and_crud(self):
        self.assertEqual(self.client.post("/login").status_code, 400)
        self.login()
        for path in ("/logout", "/owners/new", "/owners/1/edit", "/owners/1/delete"):
            self.assertEqual(self.client.post(path, data={"csrf_token": "invalid"}).status_code, 400)

    def test_admin_creates_updates_and_deletes_all_modules(self):
        self.login()
        start = self.today + timedelta(days=400)
        end = start + timedelta(days=30)
        contact = {"first_name": "Alex", "last_name": "Fixture", "phone": "DEMO-PHONE-00",
                   "email": "alex.fixture@example.test"}

        def exercise(section, key, values, field, new_value):
            self.assertEqual(self.client.get(f"/{section}/new").status_code, 200)
            response = self.post(f"/{section}/new", values)
            self.assertEqual(response.status_code, 303, response.get_data(as_text=True))
            select = sql.SQL("SELECT * FROM {} ORDER BY {} DESC LIMIT 1").format(
                sql.Identifier(section), sql.Identifier(key)
            )
            record_id = self.db.execute(select).fetchone()[key]
            edit = f"/{section}/{record_id}/edit"
            self.assertEqual(self.client.get(edit).status_code, 200)
            response = self.post(edit, {**values, field: new_value})
            self.assertEqual(response.status_code, 303, response.get_data(as_text=True))
            self.assertEqual(str(self.db.execute(select).fetchone()[field]), str(new_value))
            return section, key, record_id

        owner = exercise("owners", "owner_id", contact, "phone", "DEMO-PHONE-01")
        tenant = exercise("tenants", "tenant_id", contact, "last_name", "Updated")
        property_ = exercise("properties", "property_id", {
            "owner_id": owner[2], "address": "Fixture Street 20", "city": "Ankara",
            "district": "Cankaya", "property_type": "Office", "area_m2": "85.50",
            "room_count": "0", "monthly_rent": "24000", "description": "Fixture office.",
        }, "district", "Kecioren")
        lease = exercise("leases", "lease_id", {
            "property_id": property_[2], "tenant_id": tenant[2], "start_date": start,
            "end_date": end, "monthly_rent": "23500", "deposit": "0",
        }, "deposit", "2000.00")
        payment = exercise("payments", "payment_id", {
            "lease_id": lease[2], "amount": "23500", "due_date": start,
            "payment_date": self.today, "payment_method": "Bank Transfer",
        }, "payment_method", "Cash")
        maintenance = exercise("maintenance", "maintenance_id", {
            "property_id": property_[2], "description": "Check fixtures.",
            "request_date": self.today, "cost": "0", "status": "Pending", "priority": "Low",
        }, "status", "In Progress")

        for section, key, record_id in (payment, maintenance, lease, property_, tenant, owner):
            self.assertEqual(self.post(f"/{section}/{record_id}/delete").status_code, 303)
            query = sql.SQL("SELECT 1 FROM {} WHERE {} = %s").format(
                sql.Identifier(section), sql.Identifier(key)
            )
            self.assertIsNone(self.db.execute(query, (record_id,)).fetchone())

    def test_admin_records_existing_payment_as_paid(self):
        self.login()
        form = self.client.get("/payments/3/edit?mark=paid").get_data(as_text=True)
        self.assertRegex(form, rf'name="payment_date"\s+type="date" value="{self.today}"')
        self.assertEqual(self.post("/payments/3/edit", {
            "lease_id": 1, "amount": "27500", "due_date": self.today - timedelta(days=5),
            "payment_date": self.today, "payment_method": "Bank Transfer",
        }).status_code, 303)
        result = self.db.execute("SELECT status, payment_method FROM payment_overview WHERE payment_id = 3")
        self.assertEqual(result.fetchone(), {"status": "Paid", "payment_method": "Bank Transfer"})

    def test_search_and_filters(self):
        self.login("viewer1", "ViewerOne!341")
        examples = [
            ("/properties?q=Cankaya&property_type=Apartment&status=Rented", b"Demo Residential Block A", b"Demo Office Center G"),
            ("/properties?q=Istanbul", b"Demo Office Center B", b"Demo Garden House C"),
            ("/owners?q=Owner+05", b"Demo Owner 05", b"Demo Owner 03"),
            ("/tenants?q=tenant+01", b"Demo Tenant 01", b"Demo Tenant 03"),
            ("/leases?status=Expired", b"Demo Tenant 04", b"Demo Tenant 05"),
            ("/payments?status=Overdue", b"Demo Tenant 01", b"Demo Tenant 05"),
            ("/maintenance?status=In+Progress&priority=High", b"water ingress", b"faucet cartridge"),
            ("/properties?q=%25", b"No records found", b"Demo Residential Block A"),
        ]
        for path, match, excluded in examples:
            with self.subTest(path=path):
                body = self.client.get(path).data
                self.assertIn(match, body)
                self.assertNotIn(excluded, body)

    def test_invalid_forms_and_friendly_constraint_errors(self):
        self.login()
        invalid = self.post("/owners/new", {"first_name": "Only first name"})
        self.assertEqual(invalid.status_code, 422)
        self.assertIn(b"This field is required", invalid.data)
        response = self.post("/properties/new", {
            "owner_id": 9000, "address": "Fixture Street 20", "city": "Ankara",
            "district": "Cankaya", "property_type": "Office", "area_m2": "50",
            "monthly_rent": "7000",
        })
        self.assertEqual(response.status_code, 422)
        self.assertIn(b"related record no longer exists", response.data)
        self.assertEqual(self.db.execute("SELECT count(*) AS n FROM properties").fetchone()["n"], 8)
        duplicate = self.post("/owners/new", {
            "first_name": "Alex", "last_name": "Fixture", "phone": "DEMO-PHONE-02",
            "email": "owner-01@demo.invalid",
        })
        self.assertEqual(duplicate.status_code, 422)
        self.assertIn(b"already used by an owner", duplicate.data)

    def test_foreign_keys_restrict_deletion(self):
        self.login()
        for section in ("owners", "properties", "tenants", "leases"):
            response = self.post(f"/{section}/1/delete")
            self.assertEqual(response.status_code, 303)
            self.assertIn(b"linked to other records", self.client.get(response.location).data)
        for command in (
            "UPDATE properties SET owner_id = -1 WHERE property_id = 1",
            "UPDATE leases SET tenant_id = -1 WHERE lease_id = 1",
            "UPDATE leases SET property_id = -1 WHERE lease_id = 1",
            "UPDATE payments SET lease_id = -1 WHERE payment_id = 1",
            "UPDATE maintenance SET property_id = -1 WHERE maintenance_id = 1",
        ):
            with self.subTest(command=command), self.assertRaises(errors.ForeignKeyViolation):
                self.db.execute(command)

    def test_sql_check_constraints(self):
        for command in (
            "UPDATE properties SET area_m2 = 0 WHERE property_id = 1",
            "UPDATE properties SET area_m2 = 'NaN' WHERE property_id = 1",
            "UPDATE properties SET room_count = -1 WHERE property_id = 1",
            "UPDATE properties SET monthly_rent = 0 WHERE property_id = 1",
            "UPDATE properties SET property_type = 'Other' WHERE property_id = 1",
            "UPDATE leases SET monthly_rent = 0 WHERE lease_id = 1",
            "UPDATE leases SET deposit = -1 WHERE lease_id = 1",
            "UPDATE leases SET end_date = start_date WHERE lease_id = 1",
            "UPDATE payments SET amount = 0 WHERE payment_id = 1",
            "UPDATE payments SET payment_date = CURRENT_DATE + 1 WHERE payment_id = 1",
            "UPDATE payments SET payment_method = NULL WHERE payment_id = 1",
            "UPDATE payments SET payment_method = 'Other' WHERE payment_id = 1",
            "UPDATE app_users SET role = 'owner' WHERE user_id = 1",
        ):
            with self.subTest(command=command), self.assertRaises(errors.CheckViolation):
                self.db.execute(command)

    def test_exclusion_constraint_blocks_overlaps_and_allows_adjacent_leases(self):
        lease = self.db.execute("SELECT end_date FROM leases WHERE lease_id = 1").fetchone()
        end = lease["end_date"]
        insert = """
            INSERT INTO leases (property_id, tenant_id, start_date, end_date, monthly_rent)
            VALUES (1, 2, %s, %s, 10000)
        """
        with self.assertRaises(errors.ExclusionViolation):
            self.db.execute(insert, (end - timedelta(days=1), end + timedelta(days=1)))
        rejected = self.post_after_login_overlap()
        self.assertEqual(rejected.status_code, 422)
        self.assertIn(b"overlaps the selected dates", rejected.data)

        with self.db.transaction():
            self.db.execute(insert, (end, end + timedelta(days=10)))
            with self.connect() as concurrent:
                concurrent.execute("SET lock_timeout = '250ms'")
                with self.assertRaises(errors.LockNotAvailable):
                    concurrent.execute(insert, (end, end + timedelta(days=3)))
        with self.assertRaises(errors.ExclusionViolation):
            self.db.execute(insert, (end, end + timedelta(days=3)))

    def post_after_login_overlap(self):
        self.login()
        return self.post("/leases/new", {
            "property_id": 1, "tenant_id": 2, "start_date": self.today,
            "end_date": self.today + timedelta(days=10), "monthly_rent": "1", "deposit": "0",
        })

    def test_status_precedence_and_lease_date_boundaries(self):
        def statuses():
            return [row["status"] for row in self.db.execute(
                "SELECT status FROM property_overview ORDER BY property_id"
            ).fetchall()]
        self.assertEqual(statuses(), ["Rented", "Rented", "Rented", "Maintenance"] + ["Available"] * 4)
        self.db.execute("UPDATE leases SET start_date = CURRENT_DATE WHERE lease_id = 1")
        self.assertEqual(statuses()[0], "Rented")  # Inclusive start
        self.db.execute("UPDATE leases SET start_date = CURRENT_DATE - 1, end_date = CURRENT_DATE WHERE lease_id = 1")
        self.assertEqual(statuses()[0], "Maintenance")  # Exclusive end
        self.db.execute("UPDATE maintenance SET status = 'Pending' WHERE property_id = 1")
        self.assertEqual(statuses()[0], "Available")
        results = self.db.execute("SELECT status FROM lease_overview ORDER BY lease_id").fetchall()
        self.assertEqual([row["status"] for row in results], ["Expired", "Active", "Active", "Expired", "Upcoming"])

    def test_payment_status_and_due_today_boundary(self):
        rows = self.db.execute("SELECT status FROM payment_overview ORDER BY payment_id").fetchall()
        self.assertEqual([row["status"] for row in rows],
                         ["Paid", "Paid", "Overdue", "Paid", "Paid", "Overdue", "Paid", "Pending", "Paid", "Pending"])
        self.db.execute("UPDATE payments SET due_date = CURRENT_DATE WHERE payment_id = 3")
        result = self.db.execute("SELECT status FROM payment_overview WHERE payment_id = 3")
        self.assertEqual(result.fetchone()["status"], "Pending")

    def test_maintenance_status_validation(self):
        for command in (
            "UPDATE maintenance SET status = 'Completed' WHERE maintenance_id = 1",
            "UPDATE maintenance SET completion_date = request_date WHERE maintenance_id = 1",
            "UPDATE maintenance SET completion_date = request_date - 1 WHERE maintenance_id = 5",
            "UPDATE maintenance SET cost = -1 WHERE maintenance_id = 1",
            "UPDATE maintenance SET priority = 'Other' WHERE maintenance_id = 1",
            "UPDATE maintenance SET status = 'Other' WHERE maintenance_id = 1",
        ):
            with self.subTest(command=command), self.assertRaises(errors.CheckViolation):
                self.db.execute(command)
        self.login()
        response = self.post("/maintenance/1/edit", {
            "property_id": 4, "description": "Work completed.", "request_date": self.today,
            "priority": "High", "status": "Completed", "cost": "0",
        })
        self.assertEqual(response.status_code, 422)
        self.assertIn(b"require a completion date", response.data)

    def test_example_sql_queries(self):
        query = self.db.execute((DATABASE_DIR / "queries.sql").read_text(encoding="utf-8"))
        self.assertEqual(
            [(row["first_name"], row["last_name"]) for row in query.fetchall()],
            [("Demo", "Tenant 01"), ("Demo", "Tenant 02"), ("Demo", "Tenant 03")],
        )
        self.assertTrue(query.nextset())
        self.assertEqual([row["property_count"] for row in query.fetchall()], [2, 2, 2, 2, 0])
        self.assertTrue(query.nextset())
        self.assertEqual([int(row["monthly_rent"]) for row in query.fetchall()], [59000, 46000, 42500, 39500])
        self.assertIsNone(query.nextset())

    def test_dashboard_and_details_use_database_records(self):
        self.login()
        response = self.client.get("/")
        self.assertIn("₺113,500.00".encode(), response.data)
        self.assertIn(b"water ingress", response.data)
        self.db.execute("UPDATE leases SET monthly_rent = 10000 WHERE lease_id = 1")
        self.assertIn("₺96,000.00".encode(), self.client.get("/").data)
        detail = self.client.get("/properties/1")
        self.assertIn(b"Demo Owner 01", detail.data)
        self.assertIn(b'src="/static/images/demo/ankara-block-a-apartment.webp"', detail.data)
        tenant = self.client.get("/tenants/1")
        self.assertIn(b"Lease history", tenant.data)
        self.assertIn(b"Demo Residential Block A", tenant.data)

    def test_demo_contacts_and_eight_distinct_local_property_images(self):
        contacts = self.db.execute("""
            SELECT first_name, last_name, phone, email FROM owners
            UNION ALL
            SELECT first_name, last_name, phone, email FROM tenants
        """).fetchall()
        for contact in contacts:
            self.assertEqual(contact["first_name"], "Demo")
            self.assertRegex(contact["last_name"], r"^(Owner|Tenant) 0[1-5]$")
            self.assertRegex(contact["phone"], r"^DEMO-(OWNER|TENANT)-0[1-5]$")
            self.assertTrue(contact["email"].endswith("@demo.invalid"))

        self.login()
        listing = self.client.get("/properties").get_data(as_text=True)
        images = set()
        rows = self.db.execute("SELECT property_id, address, image_url FROM properties").fetchall()
        for row in rows:
            url = row["image_url"]
            self.assertTrue(row["address"].startswith("Demo "))
            self.assertIn(f'src="{url}"', listing)
            detail = self.client.get(f"/properties/{row['property_id']}").get_data(as_text=True)
            self.assertIn(f'src="{url}"', detail)
            with self.client.get(url) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "image/webp")
                images.add(sha256(response.data).digest())
        self.assertEqual(len(images), 8)

    def test_property_image_form_supports_local_demo_images_and_fallback(self):
        self.login()
        self.assertIn(b"Use fictional information only", self.client.get("/properties/new").data)
        fields = {
            "owner_id": 1, "address": "Demo Fixture Office", "city": "Ankara",
            "district": "Cankaya", "property_type": "Office", "area_m2": "50",
            "monthly_rent": "7000",
        }
        local_image = "/static/images/demo/ankara-center-g-office.webp"
        self.assertEqual(self.post("/properties/new", {**fields, "image_url": local_image}).status_code, 303)
        self.assertIn(
            f'src="{local_image}"'.encode(), self.client.get("/properties/9").data,
        )
        invalid = self.post("/properties/9/edit", {
            **fields, "image_url": "/static/images/demo/../property-placeholder.webp",
        })
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(self.post("/properties/9/edit", fields).status_code, 303)
        self.assertIn(b'src="/static/images/property-placeholder.webp"', self.client.get("/properties/9").data)

    def test_existing_fixture_refresh_preserves_other_records_and_user_images(self):
        self.db.execute("""
            UPDATE owners
            SET first_name = 'Aylin', last_name = 'Demir',
                phone = '0555 010 1001', email = 'aylin.demir@example.test'
            WHERE owner_id = 1;
            UPDATE owners SET last_name = 'Custom Fixture' WHERE owner_id = 2;
            UPDATE tenants
            SET first_name = 'Elif', last_name = 'Celik',
                phone = '0555 010 2001', email = 'elif.celik@example.test'
            WHERE tenant_id = 1;
            UPDATE app_users SET email = 'admin@example.test' WHERE username = 'admin';
            UPDATE properties SET address = 'Atolye Street 14, Unit 6', image_url = NULL
            WHERE property_id = 1;
            UPDATE properties
            SET address = 'Meridian Avenue 8, Suite 4', image_url = 'https://example.invalid/custom.webp'
            WHERE property_id = 2;
            UPDATE properties SET address = 'Demo Custom Address', image_url = NULL WHERE property_id = 3;
        """)
        original_payments = self.db.execute("SELECT * FROM payments ORDER BY payment_id").fetchall()

        refresh = (DATABASE_DIR / "refresh_demo_data.sql").read_text(encoding="utf-8")
        for _ in range(2):
            self.db.execute(refresh)
            owners = self.db.execute("SELECT last_name FROM owners ORDER BY owner_id").fetchall()
            self.assertEqual([row["last_name"] for row in owners[:2]], ["Owner 01", "Custom Fixture"])
            tenant = self.db.execute("SELECT email FROM tenants WHERE tenant_id = 1").fetchone()
            self.assertEqual(tenant["email"], "tenant-01@demo.invalid")
            user = self.db.execute("SELECT email FROM app_users WHERE username = 'admin'").fetchone()
            self.assertEqual(user["email"], "admin@demo.invalid")
            rows = self.db.execute("SELECT address, image_url FROM properties ORDER BY property_id").fetchall()
            self.assertEqual(rows[0], {
                "address": "Demo Residential Block A, Unit 6",
                "image_url": "/static/images/demo/ankara-block-a-apartment.webp",
            })
            self.assertEqual(rows[1]["image_url"], "https://example.invalid/custom.webp")
            self.assertEqual(rows[2], {"address": "Demo Custom Address", "image_url": None})
            self.assertEqual(self.db.execute("SELECT * FROM payments ORDER BY payment_id").fetchall(), original_payments)
