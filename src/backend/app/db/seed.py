import os
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid5
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.db.models import (
    Compartment,
    CompartmentStatus,
    Locker,
    Parcel,
    ParcelStatus,
    PickupCode,
    Role,
    SizeCategory,
    User,
)
from app.security.passwords import hash_password
from app.security.pickup_codes import PickupCodeHasher

NAMESPACE = UUID("84a16ee9-4133-4b14-b5ee-8d9e2256d6aa")
DEMO_PICKUP_PIN = "123456"


def demo_id(label: str) -> UUID:
    return uuid5(NAMESPACE, label)


def _upsert_compartment(
    db: Session,
    *,
    compartment_id: UUID,
    locker_id: UUID,
    number: int,
    size: SizeCategory,
    status: CompartmentStatus,
) -> None:
    comp = db.get(Compartment, compartment_id)
    if comp is None:
        db.add(
            Compartment(
                compartment_id=compartment_id,
                locker_id=locker_id,
                compartment_number=number,
                size_category=size.value,
                status=status.value,
            )
        )
    elif comp.status != status.value:
        comp.status = status.value
        comp.version += 1


def _upsert_parcel(
    db: Session,
    *,
    parcel_id: UUID,
    tracking_number: str,
    size_category: SizeCategory,
    status: ParcelStatus,
    preferred_locker_id: UUID | None,
    compartment_id: UUID | None,
    courier_id: UUID,
    recipient_contact: str,
    notes: str | None,
    expected_delivery: datetime,
    deposited_at: datetime | None = None,
    pickup_deadline: datetime | None = None,
    collected_at: datetime | None = None,
) -> None:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        db.add(
            Parcel(
                parcel_id=parcel_id,
                tracking_number=tracking_number,
                size_category=size_category.value,
                status=status.value,
                preferred_locker_id=preferred_locker_id,
                compartment_id=compartment_id,
                registered_by_courier_id=courier_id,
                recipient_contact=recipient_contact,
                notes=notes,
                expected_delivery=expected_delivery,
                deposited_at=deposited_at,
                pickup_deadline=pickup_deadline,
                collected_at=collected_at,
            )
        )


def seed_demo(db: Session, courier_password: str, admin_password: str) -> None:
    if min(len(courier_password), len(admin_password)) < 12 or courier_password == admin_password:
        raise ValueError("Provide two different demo passwords, at least 12 characters each")

    for key, name, email, password, role, company in (
        ("courier", "Demo Courier", "courier@example.test", courier_password, Role.COURIER, "Demo Carrier"),
        ("admin", "Demo Administrator", "admin@example.test", admin_password, Role.ADMIN, None),
    ):
        uid = demo_id(key)
        if db.get(User, uid) is None:
            if db.scalar(select(User).where(func.lower(User.email) == email)) is not None:
                raise ValueError(f"Demo account collision: {email}; no existing account overwritten")
            db.add(
                User(
                    user_id=uid,
                    name=name,
                    email=email,
                    password_hash=hash_password(password),
                    role=role.value,
                    company_name=company,
                )
            )
    db.flush()

    locker_specs = [
        ("belval", "Demo Belval Station", "49.5045,5.9482"),
        ("kirchberg", "Demo Kirchberg Station", "49.6236,6.1434"),
    ]
    compartment_sizes = [
        SizeCategory.SMALL, SizeCategory.SMALL, SizeCategory.SMALL, SizeCategory.SMALL,
        SizeCategory.MEDIUM, SizeCategory.MEDIUM, SizeCategory.MEDIUM, SizeCategory.MEDIUM,
        SizeCategory.LARGE, SizeCategory.LARGE, SizeCategory.LARGE, SizeCategory.LARGE,
    ]
    for label, name, gps in locker_specs:
        lid = demo_id(label)
        if db.get(Locker, lid) is None:
            db.add(
                Locker(
                    locker_id=lid,
                    name=name,
                    address="Synthetic demo address",
                    gps_location=gps,
                    opening_hours="24/7",
                    instructions="Simulation only",
                )
            )
        db.flush()
        for number, size in enumerate(compartment_sizes, 1):
            _upsert_compartment(
                db,
                compartment_id=demo_id(f"{label}:{number}"),
                locker_id=lid,
                number=number,
                size=size,
                status=CompartmentStatus.AVAILABLE,
            )

    _upsert_compartment(
        db,
        compartment_id=demo_id("belval:2"),
        locker_id=demo_id("belval"),
        number=2,
        size=SizeCategory.SMALL,
        status=CompartmentStatus.RESERVED,
    )
    _upsert_compartment(
        db,
        compartment_id=demo_id("kirchberg:9"),
        locker_id=demo_id("kirchberg"),
        number=9,
        size=SizeCategory.LARGE,
        status=CompartmentStatus.OCCUPIED,
    )
    db.flush()

    now = datetime.now(timezone.utc)
    courier_id = demo_id("courier")
    belval_id = demo_id("belval")
    kirchberg_id = demo_id("kirchberg")

    _upsert_parcel(
        db,
        parcel_id=demo_id("sample-parcel"),
        tracking_number="DEMO-0001",
        size_category=SizeCategory.MEDIUM,
        status=ParcelStatus.COLLECTED,
        preferred_locker_id=belval_id,
        compartment_id=demo_id("belval:5"),
        courier_id=courier_id,
        recipient_contact="recipient@example.test",
        notes="Synthetic demonstration parcel",
        expected_delivery=now - timedelta(days=1),
        deposited_at=now - timedelta(days=1),
        pickup_deadline=now + timedelta(days=6),
        collected_at=now - timedelta(hours=2),
    )

    _upsert_parcel(
        db,
        parcel_id=demo_id("parcel-assigned-1"),
        tracking_number="LU-2026-849201",
        size_category=SizeCategory.SMALL,
        status=ParcelStatus.ASSIGNED,
        preferred_locker_id=belval_id,
        compartment_id=demo_id("belval:2"),
        courier_id=courier_id,
        recipient_contact="recipient.example@contact.lu",
        notes=None,
        expected_delivery=now + timedelta(days=1),
    )

    ready_parcel_id = demo_id("parcel-ready-1")
    pickup_deadline = now + timedelta(days=7)
    _upsert_parcel(
        db,
        parcel_id=ready_parcel_id,
        tracking_number="LU-2026-88410",
        size_category=SizeCategory.LARGE,
        status=ParcelStatus.READY_FOR_PICKUP,
        preferred_locker_id=kirchberg_id,
        compartment_id=demo_id("kirchberg:9"),
        courier_id=courier_id,
        recipient_contact="name@example.lu",
        notes="Fragile - handle with care",
        expected_delivery=now + timedelta(days=1),
        deposited_at=now,
        pickup_deadline=pickup_deadline,
    )
    db.flush()

    secret = os.getenv("PICKUP_CODE_SECRET")
    if secret and db.scalar(select(PickupCode).where(PickupCode.parcel_id == ready_parcel_id)) is None:
        hasher = PickupCodeHasher(secret)
        db.add(
            PickupCode(
                parcel_id=ready_parcel_id,
                code_hash=hasher.hash(DEMO_PICKUP_PIN),
                expires_at=pickup_deadline,
            )
        )

    _upsert_parcel(
        db,
        parcel_id=demo_id("parcel-registered-1"),
        tracking_number="LU-2026-99205",
        size_category=SizeCategory.SMALL,
        status=ParcelStatus.REGISTERED,
        preferred_locker_id=kirchberg_id,
        compartment_id=None,
        courier_id=courier_id,
        recipient_contact="+352621456789",
        notes=None,
        expected_delivery=now + timedelta(days=1),
    )
    db.flush()