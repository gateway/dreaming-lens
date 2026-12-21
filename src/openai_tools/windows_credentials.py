"""One Windows Credential Manager target; never probe or migrate compound/legacy keys."""

from collections.abc import Callable
from typing import cast

from keyring.backends.Windows import DecodingCredential, WinVaultKeyring

from .credential_file import CredentialError


class WindowsKeyring(WinVaultKeyring):
    # WinVaultKeyring's default replacement copies the old key to a compound target.
    # Use its pinned native primitives directly so replacement/removal touch one target.
    def get_password(self, service: str, username: str) -> str | None:
        read = cast(Callable[[str], DecodingCredential | None], self._read_credential)
        record = read(service)
        if record is None:
            return None
        if record["UserName"] != username:
            raise CredentialError("Windows credential target belongs to a different account.")
        return str(record.value)

    def set_password(self, service: str, username: str, password: str) -> None:
        self.get_password(service, username)  # Refuse unexpected accounts without moving them.
        write = cast(Callable[[str, str, str], None], self._set_password)
        write(service, username, password)

    def delete_password(self, service: str, username: str) -> None:
        if self.get_password(service, username) is not None:
            delete = cast(Callable[[str], None], self._delete_password)
            delete(service)
