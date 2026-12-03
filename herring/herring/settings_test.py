"""
Settings for running the test suite: `manage.py test --settings=herring.settings_test`.
"""
from .settings import *  # noqa: F401,F403

# Run Celery tasks inline, so tests never need a broker.
CELERY_TASK_ALWAYS_EAGER = True

# External integrations stay off in tests regardless of what .env says.
HERRING_ACTIVATE_DISCORD = False
HERRING_ACTIVATE_GAPPS = False
HERRING_ENABLE_STANDALONE_DISCORD = False
HERRING_SECRETS = {'magic-secret': 'test-magic'}
# The site settings start empty in tests, whatever .env says (the seeding migration copies these).
HERRING_DISCORD_GUILD_ID = 0
HERRING_HUNT_ID = 0
HERRING_DISCORD_PROTECTED_CATEGORIES = set()
# Each test sees the site settings as they are (tests change them within their own transactions).
SITE_SETTINGS_CACHE_SECONDS = 0

# The test client speaks plain http (tests that need HTTPS settings override these).
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_HSTS_SECONDS = 0

# Hashing passwords slowly is pointless in tests.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Captured logs and log level settings go to separate Redis keys in tests.
import copy  # noqa: E402
HERRING_LOG_STREAM_KEY = 'herring-test:logs'
HERRING_LOG_LEVELS_KEY = 'herring-test:log-levels'
LOGGING = copy.deepcopy(LOGGING)  # noqa: F405
if HERRING_LOG_BUFFER:  # noqa: F405 (LOG_BUFFER=0 leaves the handler out)
    LOGGING['handlers']['buffer'].update(stream_key=HERRING_LOG_STREAM_KEY, levels_key=HERRING_LOG_LEVELS_KEY)
