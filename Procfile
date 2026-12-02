# Heroku runs this before each new release goes live; if it fails, the release doesn't.
release: python herring/manage.py migrate --noinput
web: gunicorn --pythonpath=herring herring.wsgi --log-file -
# see https://github.com/celery/celery/issues/2839
# There's one worker, so Celery's features for coordinating and monitoring several (task events,
#   gossip, mingle, heartbeats; remote control is off in settings) would only cost Redis
#   connections; nothing in Herring uses them. Worker processes: CELERY_WORKER_CONCURRENCY.
worker: REMAP_SIGTERM=SIGQUIT celery --workdir=herring --app=herring worker --beat --without-gossip --without-mingle --without-heartbeat
