FROM alpine:3.22

# the real GitLab image runs the clean up commands through /bin/bash
RUN apk add --no-cache bash

COPY gitlab-ctl gitlab-backup entrypoint.sh /usr/local/bin/

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
