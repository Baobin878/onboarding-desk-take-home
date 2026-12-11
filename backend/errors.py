"""Only these safe errors are sent to clients. CRM payloads stay internal."""


class DeskError(Exception):
    def __init__(self, status: int, code: str, message: str, **details):
        super().__init__(code)
        self.status = status
        self.body = {"error": code, "message": message, **details}


def unavailable() -> DeskError:
    return DeskError(503, "crm_unavailable", "The CRM is unavailable. Please try again shortly.")


def unconfirmed() -> DeskError:
    return DeskError(503, "write_unconfirmed", "The CRM did not confirm the change. Reload to check its status.")


def conflict(record: dict) -> DeskError:
    return DeskError(
        409, "conflict", "This record changed. Reload it before trying again.",
        changedBy=record["lastModifiedBy"]["name"], changedAt=record["lastModifiedAt"],
    )
