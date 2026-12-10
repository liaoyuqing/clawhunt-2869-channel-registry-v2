from __future__ import annotations


class DomainError(Exception):
    status_code = 400
    code = "domain_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(DomainError):
    status_code = 404
    code = "not_found"


class Conflict(DomainError):
    status_code = 409
    code = "conflict"


class DuplicateUscc(DomainError):
    """A live channel already owns this USCC (partial unique index)."""

    status_code = 409
    code = "DUPLICATE_USCC"


class InvalidTransition(DomainError):
    status_code = 409
    code = "invalid_transition"


class ChannelTerminated(DomainError):
    """A terminated channel is final: every later state change is rejected."""

    status_code = 410
    code = "CHANNEL_TERMINATED"


class ReportRejected(DomainError):
    """AC4 refusal: the gate row supplies both the status and the reason code."""

    def __init__(self, gate: object) -> None:
        super().__init__(f"report submission refused: {gate.code}")  # type: ignore[attr-defined]
        self.status_code = gate.status_code  # type: ignore[attr-defined]
        self.code = gate.code  # type: ignore[attr-defined]
        self.extra = dict(gate.extra)  # type: ignore[attr-defined]


class OwnerStaffNotInOrg(DomainError):
    status_code = 422
    code = "OWNER_STAFF_NOT_IN_ORG"


class UploadTooLarge(DomainError):
    """Uploaded licence exceeds the service limit."""

    status_code = 413
    code = "PAYLOAD_TOO_LARGE"


class UnsupportedMedia(DomainError):
    """Uploaded licence is not a supported document type."""

    status_code = 415
    code = "UNSUPPORTED_MEDIA_TYPE"


class InvalidStorageKey(DomainError):
    """Generated storage key breaks the layout or escapes the upload base."""

    status_code = 400
    code = "STORAGE_KEY_UNSAFE"


class AgreementRangeInvalid(DomainError):
    """effective_to must be strictly later than effective_from."""

    status_code = 422
    code = "AGREEMENT_RANGE_INVALID"


class UsccInvalid(DomainError):
    """Entry-level USCC rejection: 422 with a machine-readable position."""

    status_code = 422

    def __init__(self, message: str, *, code: str, index: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.index = index

class ForbiddenRole(DomainError):
    """Caller authenticated but lacks the role the endpoint requires."""

    status_code = 403
    code = "FORBIDDEN_ROLE"

    def __init__(self, role: str) -> None:
        super().__init__(f"role {role} is required")
        self.role = role
