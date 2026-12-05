FROM python:3-alpine

RUN pip install --no-cache-dir pyftpdlib==2.2.0

COPY server.py /usr/local/bin/server.py

EXPOSE 21

ENTRYPOINT ["python", "-u", "/usr/local/bin/server.py"]
