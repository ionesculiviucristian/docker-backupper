import io
import tarfile
from pathlib import Path

from docker_backupper.filesystem import (
    ChunkedStream,
    create_tar_gz,
    directory_size,
    extract_tar_stream,
    remove_path,
)


def build_tar_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()

    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, content in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))

    return buffer.getvalue()


def test_create_tar_gz_keeps_the_given_arcname(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "note.txt").write_text("first order")
    archive_path = tmp_path / "backup.tar.gz"

    create_tar_gz(str(archive_path), str(source), "backups")

    with tarfile.open(archive_path) as archive:
        assert sorted(archive.getnames()) == ["backups", "backups/note.txt"]


def test_chunked_stream_reads_across_chunk_boundaries() -> None:
    stream = io.BufferedReader(ChunkedStream([b"first", b" ", b"order"]))

    assert stream.read(3) == b"fir"
    assert stream.read() == b"st order"
    assert stream.read() == b""


def test_extract_tar_stream_writes_every_member(tmp_path: Path) -> None:
    payload = build_tar_bytes({"backups/note.txt": b"first order", "backups/.profile": b"hidden"})
    chunks = [payload[index : index + 7] for index in range(0, len(payload), 7)]

    extract_tar_stream(chunks, str(tmp_path))

    assert (tmp_path / "backups" / "note.txt").read_text() == "first order"
    assert (tmp_path / "backups" / ".profile").read_text() == "hidden"


def test_directory_size_counts_only_files(tmp_path: Path) -> None:
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "a.bin").write_bytes(b"1234")
    (tmp_path / "b.bin").write_bytes(b"12345678")

    assert directory_size(str(tmp_path)) == 12


def test_remove_path_deletes_a_folder_with_its_contents(tmp_path: Path) -> None:
    folder = tmp_path / "2020-01-01"
    folder.mkdir()
    (folder / "note.txt").write_text("first order")

    remove_path(str(folder))

    assert not folder.exists()


def test_remove_path_unlinks_a_symlink_without_touching_its_target(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    (target / "note.txt").write_text("first order")
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)

    remove_path(str(link))

    assert not link.exists()
    assert (target / "note.txt").read_text() == "first order"


def test_remove_path_accepts_a_missing_path(tmp_path: Path) -> None:
    remove_path(str(tmp_path / "missing"))

    assert not (tmp_path / "missing").exists()
