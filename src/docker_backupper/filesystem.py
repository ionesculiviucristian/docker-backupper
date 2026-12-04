import shutil
import tarfile
from collections.abc import Buffer, Iterable, Iterator
from io import BufferedReader, RawIOBase
from pathlib import Path


class ChunkedStream(RawIOBase):
    chunks: Iterator[bytes]
    pending: bytes

    def __init__(self, chunks: Iterable[bytes]) -> None:
        super().__init__()
        self.chunks = iter(chunks)
        self.pending = b""

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer, /) -> int:
        while len(self.pending) == 0:
            chunk = next(self.chunks, b"")

            if len(chunk) == 0:
                return 0

            self.pending = chunk

        target = memoryview(buffer).cast("B")
        size = min(len(target), len(self.pending))
        target[:size] = self.pending[:size]
        self.pending = self.pending[size:]

        return size


def create_tar_gz(archive_path: str, source: str, arcname: str) -> None:
    with tarfile.open(archive_path, "w:gz") as tar:
        tar.add(source, arcname=arcname)


def extract_tar_stream(chunks: Iterable[bytes], destination: str) -> None:
    with (
        BufferedReader(ChunkedStream(chunks)) as stream,
        tarfile.open(fileobj=stream, mode="r|*") as tar,
    ):
        tar.extractall(destination, filter="data")


def directory_size(path: str) -> int:
    return sum(entry.stat().st_size for entry in Path(path).rglob("*") if entry.is_file())


def remove_path(path: str) -> None:
    target = Path(path)

    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
        return

    target.unlink(missing_ok=True)
