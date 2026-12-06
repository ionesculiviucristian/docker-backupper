FROM python:3-alpine

COPY server.py /usr/local/bin/server.py
COPY mmctl /usr/local/bin/mmctl

RUN chmod +x /usr/local/bin/mmctl

EXPOSE 8080

ENTRYPOINT ["python", "-u", "/usr/local/bin/server.py"]
