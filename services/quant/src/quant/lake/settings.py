"""R2 settings. Read and write keys stay separate (engineering standards, rule 9)."""

from enum import StrEnum
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from quant.constants.errors import ErrorCode
from quant.errors import AppError
from quant.lake.constants import R2_ENDPOINT_TEMPLATE

# services/quant/src/quant/lake/settings.py -> repository root holds the shared .env.
REPO_ROOT = Path(__file__).resolve().parents[5]
ENV_FILES = (REPO_ROOT / ".env", Path(".env"))


class Access(StrEnum):
    READ = "read"
    WRITE = "write"


class LakeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore")

    r2_account_id: str = ""
    r2_bucket: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: SecretStr = SecretStr("")
    r2_read_access_key_id: str = ""
    r2_read_secret_access_key: SecretStr = SecretStr("")

    @property
    def endpoint(self) -> str:
        return R2_ENDPOINT_TEMPLATE.format(account_id=self.r2_account_id)

    def credentials(self, access: Access) -> tuple[str, str]:
        """(key id, secret) for the requested access level, or LAKE_NOT_CONFIGURED."""
        if access is Access.READ:
            pair = (
                ("R2_READ_ACCESS_KEY_ID", self.r2_read_access_key_id),
                (
                    "R2_READ_SECRET_ACCESS_KEY",
                    self.r2_read_secret_access_key.get_secret_value(),
                ),
            )
        else:
            pair = (
                ("R2_ACCESS_KEY_ID", self.r2_access_key_id),
                (
                    "R2_SECRET_ACCESS_KEY",
                    self.r2_secret_access_key.get_secret_value(),
                ),
            )
        required = (("R2_ACCOUNT_ID", self.r2_account_id), ("R2_BUCKET", self.r2_bucket), *pair)
        missing = [name for name, value in required if not value]
        if missing:
            raise AppError(ErrorCode.LAKE_NOT_CONFIGURED, f"Set {', '.join(missing)} in .env or the CI environment.")
        return pair[0][1], pair[1][1]
