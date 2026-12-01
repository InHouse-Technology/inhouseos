"""Company admission shared by upstream login and iht: the agent domain is never a person."""
from iho.agents import is_agent_email
from iho.config import AuthMode, Settings


def allowed_person(settings: Settings, email: str, *, direct_login: bool = False) -> bool:
    # In iht mode, iht already checked membership before minting the token.
    iht_member = settings.auth_mode is AuthMode.IHT and not direct_login
    return ("@" in email and not is_agent_email(email) and
            (iht_member or email in settings.allowed_email_set
             or email.rsplit("@", 1)[1] in settings.allowed_domain_set))
