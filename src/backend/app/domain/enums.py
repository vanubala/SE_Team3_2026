"""Sizes and statuses used by the services, the database and the API."""
from enum import StrEnum


class SizeCategory(StrEnum):
    SMALL = 'SMALL'
    MEDIUM = 'MEDIUM'
    LARGE = 'LARGE'


class LockerStatus(StrEnum):
    ONLINE = 'ONLINE'
    OFFLINE = 'OFFLINE'
    MAINTENANCE = 'MAINTENANCE'


class CompartmentStatus(StrEnum):
    AVAILABLE = 'AVAILABLE'
    RESERVED = 'RESERVED'
    OCCUPIED = 'OCCUPIED'
    MAINTENANCE = 'MAINTENANCE'


class ParcelStatus(StrEnum):
    REGISTERED = 'REGISTERED'
    ASSIGNED = 'ASSIGNED'
    READY_FOR_PICKUP = 'READY_FOR_PICKUP'
    COLLECTED = 'COLLECTED'
    EXPIRED = 'EXPIRED'
