"""Imports every module's models, so tables that refer to each other are all known.

The API gets them through its routers. Migrations and the worker import this instead.
"""

from app.modules.accounts import models as accounts_models  # noqa: F401
from app.modules.jobs import models as jobs_models  # noqa: F401
from app.modules.media import models as media_models  # noqa: F401
from app.modules.minutes import models as minutes_models  # noqa: F401
from app.modules.transcripts import models as transcripts_models  # noqa: F401
