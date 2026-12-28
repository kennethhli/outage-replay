#!/bin/bash
# same as the image's own start script, except it restarts crashed programs
# after a second or two. normally it waits a minute, then two, then four...
log_success_msg() { echo "$@"; }
log_warning_msg() { echo "$@" >&2; }
log_failure_msg() { echo "$@" >&2; }
source /usr/lib/frr/frrcommon.sh
exec /usr/lib/frr/watchfrr --interval 1 --min-restart-interval 1 --max-restart-interval 2 $(daemon_list)
