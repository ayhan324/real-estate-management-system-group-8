"""Field definitions and read queries shared by the six business modules."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
import re
from urllib.parse import urlsplit


PROPERTY_TYPES = ("Apartment", "House", "Office", "Shop")
PROPERTY_STATUSES = ("Available", "Rented", "Maintenance")
LEASE_STATUSES = ("Upcoming", "Active", "Expired")
PAYMENT_STATUSES = ("Paid", "Pending", "Overdue")
METHODS = ("Cash", "Bank Transfer", "Credit Card")
PRIORITIES = ("Low", "Medium", "High")
MAINTENANCE_STATUSES = ("Pending", "In Progress", "Completed")
STATIC_DIR = Path(__file__).resolve().parent / "static"


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str = "text"
    required: bool = True
    max_length: int = 255
    choices: tuple = ()
    default: str = ""
    reference: str = ""
    positive: bool = False
    digits: int = 10


@dataclass(frozen=True)
class Module:
    title: str
    singular: str
    icon: str
    description: str
    view: str
    key: str
    search: tuple
    order_by: str
    fields: tuple
    filters: tuple = ()


CONTACT_FIELDS = (
    Field("first_name", "First name", max_length=50),
    Field("last_name", "Last name", max_length=50),
    Field("phone", "Phone", "tel", max_length=20),
    Field("email", "Email", "email", required=False, max_length=100),
)

MODULES = {
    "properties": Module(
        "Properties", "Property", "buildings", "Manage addresses, ownership, and rental availability.",
        "property_overview", "property_id", ("address", "city", "district"), "property_id",
        (
            Field("owner_id", "Owner", "select", reference="owners"),
            Field("address", "Address"),
            Field("city", "City", max_length=100),
            Field("district", "District", max_length=100),
            Field("property_type", "Property type", "select", choices=PROPERTY_TYPES),
            Field("area_m2", "Area (m²)", "decimal", positive=True, digits=8),
            Field("room_count", "Rooms", "integer", required=False),
            Field("monthly_rent", "Monthly rent (TRY)", "decimal", positive=True),
            Field("description", "Description", "textarea", required=False, max_length=4000),
            Field("image_url", "Image URL", "image", required=False, max_length=2048),
        ),
        (("property_type", "Property type", PROPERTY_TYPES), ("status", "Status", PROPERTY_STATUSES)),
    ),
    "owners": Module(
        "Owners", "Owner", "person-vcard", "Find owner contact details and portfolio sizes.",
        "owner_overview", "owner_id", ("full_name", "phone", "email"), "last_name, first_name, owner_id",
        CONTACT_FIELDS,
    ),
    "tenants": Module(
        "Tenants", "Tenant", "people", "Manage tenant contacts and view their lease history.",
        "tenant_overview", "tenant_id", ("full_name", "phone", "email"), "last_name, first_name, tenant_id",
        CONTACT_FIELDS,
    ),
    "leases": Module(
        "Leases", "Lease", "file-earmark-text", "Review rental agreements, contract dates, and deposits.",
        "lease_overview", "lease_id", ("address", "city", "tenant_name"), "start_date DESC, lease_id DESC",
        (
            Field("property_id", "Property", "select", reference="properties"),
            Field("tenant_id", "Tenant", "select", reference="tenants"),
            Field("start_date", "Start date (inclusive)", "date"),
            Field("end_date", "End date (exclusive)", "date"),
            Field("monthly_rent", "Monthly rent (TRY)", "decimal", positive=True),
            Field("deposit", "Deposit (TRY)", "decimal", default="0"),
        ),
        (("status", "Status", LEASE_STATUSES),),
    ),
    "payments": Module(
        "Payments", "Payment", "credit-card", "Record rent payments and track amounts due.",
        "payment_overview", "payment_id", ("address", "city", "tenant_name"), "due_date DESC, payment_id DESC",
        (
            Field("lease_id", "Lease", "select", reference="leases"),
            Field("amount", "Amount (TRY)", "decimal", positive=True),
            Field("due_date", "Due date", "date"),
            Field("payment_date", "Payment date", "date", required=False),
            Field("payment_method", "Payment method", "select", required=False, choices=METHODS),
        ),
        (("status", "Status", PAYMENT_STATUSES),),
    ),
    "maintenance": Module(
        "Maintenance", "Maintenance request", "tools", "Track property issues, priorities, and repair costs.",
        "maintenance_overview", "maintenance_id", ("address", "city", "description"),
        "request_date DESC, maintenance_id DESC",
        (
            Field("property_id", "Property", "select", reference="properties"),
            Field("description", "Description", "textarea", max_length=4000),
            Field("request_date", "Request date", "date", default="today"),
            Field("completion_date", "Completion date", "date", required=False),
            Field("cost", "Cost (TRY)", "decimal", default="0"),
            Field("priority", "Priority", "select", choices=PRIORITIES, default="Medium"),
            Field("status", "Status", "select", choices=MAINTENANCE_STATUSES, default="Pending"),
        ),
        (("status", "Status", MAINTENANCE_STATUSES), ("priority", "Priority", PRIORITIES)),
    ),
}


# Each foreign-key value is validated by PostgreSQL, including changes between requests.
REFERENCE_QUERIES = {
    "owners": "SELECT owner_id AS id, full_name || ' (#' || owner_id || ')' AS label "
              "FROM owner_overview ORDER BY full_name, owner_id",
    "tenants": "SELECT tenant_id AS id, full_name || ' (#' || tenant_id || ')' AS label "
               "FROM tenant_overview ORDER BY full_name, tenant_id",
    "properties": "SELECT property_id AS id, address || ', ' || city || ' (#' || property_id || ')' AS label "
                  "FROM properties ORDER BY city, address, property_id",
    "leases": "SELECT lease_id AS id, '#' || lease_id || ' · ' || tenant_name || ' — ' || address "
              "|| ' (' || start_date || ' to ' || end_date || ')' AS label "
              "FROM lease_overview ORDER BY start_date DESC, lease_id DESC",
}

CONSTRAINT_MESSAGES = {
    "leases_no_overlap": "This property already has a lease that overlaps the selected dates.",
    "lease_dates_ordered": "The lease end date must be after the start date.",
    "payment_date_not_future": "The payment date cannot be in the future.",
    "paid_payment_has_method": "Select a payment method for a paid payment.",
    "maintenance_dates_ordered": "Completion date cannot be before the request date.",
    "maintenance_completion_matches_status": "Completed requests require a completion date. Clear the date for other statuses.",
    "owners_email_key": "That email is already used by an owner.",
    "tenants_email_key": "That email is already used by a tenant.",
}


def validate_form(module, form):
    values = {field.name: form.get(field.name, "").strip() for field in module.fields}
    cleaned, errors = {}, {}
    for field in module.fields:
        try:
            cleaned[field.name] = parse_field(field, values[field.name])
        except ValueError as error:
            errors[field.name] = str(error)
    return values, cleaned, errors


def parse_field(field, raw):
    if not raw:
        if field.required:
            raise ValueError("This field is required.")
        return None
    if "\x00" in raw:
        raise ValueError("Remove unsupported characters.")
    if field.reference or field.kind == "integer":
        if not re.fullmatch(r"[0-9]{1,10}", raw) or int(raw) > 2147483647:
            raise ValueError("Enter a valid non-negative whole number.")
        number = int(raw)
        if field.reference and number == 0:
            raise ValueError("Choose a record from the list.")
        return number
    if field.kind == "decimal":
        if not re.fullmatch(rf"[0-9]{{1,{field.digits}}}(?:\.[0-9]{{1,2}})?", raw):
            raise ValueError(f"Enter up to {field.digits} digits and two decimal places.")
        amount = Decimal(raw)
        if field.positive and amount <= 0:
            raise ValueError("Enter a value greater than zero.")
        return amount
    if field.kind == "date":
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
            try:
                return date.fromisoformat(raw)
            except ValueError:
                pass
        raise ValueError("Enter a valid calendar date.")
    if field.choices and raw not in field.choices:
        raise ValueError("Choose a value from the list.")
    if len(raw) > field.max_length:
        raise ValueError(f"Use at most {field.max_length} characters.")
    if field.kind == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", raw):
        raise ValueError("Enter a valid email address.")
    if field.kind == "image" and not (local_demo_image(raw) or is_https_image_url(raw)):
        raise ValueError("Enter a valid HTTPS image URL or use an existing demo image path.")
    return raw


def local_demo_image(value):
    """Return the static filename for a bundled demo image URL."""
    match = re.fullmatch(r"/static/(images/demo/[a-z0-9-]+\.webp)", value or "")
    if match and (STATIC_DIR / match[1]).is_file():
        return match[1]
    return None


def is_https_image_url(value):
    if not value or any(character.isspace() for character in value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme == "https" and bool(url.hostname) and url.username is None
    except ValueError:
        return False
