"""Check a user's password against Active Directory (LDAP bind)."""
import logging
from ldap3 import Server, Connection, SIMPLE
from ldap3.core.exceptions import LDAPException
from backend.app.core.config import settings

log = logging.getLogger("ad_auth")

def ad_check_password(username: str, password: str) -> bool:
    """True only if AD accepts DOMAIN\\username + password. Empty passwords are rejected
    (LDAP treats an empty password as an anonymous bind, which would 'succeed')."""
    if not username or not password:
        return False
    try:
        server = Server(settings.LDAP_HOST, port=settings.LDAP_PORT,
                        use_ssl=settings.LDAP_USE_SSL, connect_timeout=5)
        conn = Connection(server, user=f"{settings.AD_DOMAIN}\\{username}",
                          password=password, authentication=SIMPLE, receive_timeout=8)
        ok = conn.bind()
        conn.unbind()
        return bool(ok)
    except LDAPException as exc:
        log.warning("LDAP error for %s: %s", username, exc)
        return False
