import os
import secrets
from typing import Optional


def normalize_code(code: str) -> str:
    """Normalize line endings and trailing spaces for deterministic code matching."""
    return "\n".join(line.rstrip() for line in (code or "").strip().splitlines())


def evaluate_local_contract(
    source_code: str,
    official_solution: Optional[str],
    expected_output: Optional[str],
) -> tuple[bool, str, str]:
    """Deterministic local evaluation matching the Judge0 contract fallback."""
    if normalize_code(source_code) == normalize_code(official_solution or ""):
        return True, "Accepted", expected_output or ""
    return False, "Wrong Answer", "Output did not match expected result."


def check_admin_credentials(
    provided_user: Optional[str],
    provided_pass: Optional[str],
) -> tuple[bool, str]:
    """Validate admin HTTP Basic credentials against configured environment variables."""
    expected_user = os.getenv("ADMIN_USERNAME", "admin")
    expected_pass = os.getenv("ADMIN_PASSWORD")
    if not expected_pass:
        return False, "unconfigured"
    if (
        provided_user is None
        or provided_pass is None
        or not secrets.compare_digest(provided_user, expected_user)
        or not secrets.compare_digest(provided_pass, expected_pass)
    ):
        return False, "unauthorized"
    return True, "ok"
