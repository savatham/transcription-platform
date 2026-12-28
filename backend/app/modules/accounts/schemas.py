from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr


def _complete_text(value: str) -> str:
    # JSON can smuggle in half characters that no database or hash can handle.
    if any("\ud800" <= character <= "\udfff" for character in value):
        raise ValueError("contains an incomplete character")
    return value


def _complete_secret(value: SecretStr) -> SecretStr:
    _complete_text(value.get_secret_value())
    return value


EmailText = Annotated[str, Field(max_length=254), AfterValidator(_complete_text)]
# The upper limit stops very long input from tying up the server.
Password = Annotated[SecretStr, Field(max_length=128), AfterValidator(_complete_secret)]
Code = Annotated[str, Field(max_length=32), AfterValidator(_complete_text)]


class Credentials(BaseModel):
    email: EmailText
    password: Password


class PasswordResetRequest(BaseModel):
    email: EmailText


class VerificationResponse(BaseModel):
    """Keep this ID: it is needed, together with the code from the email, to finish."""

    model_config = ConfigDict(from_attributes=True)

    verification_id: UUID


class ResendRequest(BaseModel):
    verification_id: UUID


class SignUpConfirmation(BaseModel):
    verification_id: UUID
    code: Code


class PasswordResetConfirmation(BaseModel):
    verification_id: UUID
    code: Code
    password: Password


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
