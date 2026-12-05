FROM python:3-alpine

RUN apk add --no-cache openssl && pip install --no-cache-dir aiosmtpd==1.4.6

COPY entrypoint.sh server.py /usr/local/bin/

EXPOSE 465

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
