import datetime


def local_now() -> datetime.datetime:
    return datetime.datetime.now(tz=datetime.UTC).astimezone()
