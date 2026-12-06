import json
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypedDict

import requests

from docker_backupper.config import REQUEST_TIMEOUT_SECONDS
from docker_backupper.models import MattermostConfig
from docker_backupper.notifiers.Notifier import Notifier

type TypeContainerCommand = Callable[[str], tuple[int, str]]


class TypeMattermostPost(TypedDict):
    create_at: int
    props: Mapping[str, str]


class TypePurgePostsReturn(TypedDict):
    failed: int
    succeeded: int


class TypeClearMessagesReturn(TypePurgePostsReturn):
    unreachable: list[str]


class Mattermost(Notifier[MattermostConfig]):
    def clear_messages(self, run_in_container: TypeContainerCommand) -> TypeClearMessagesReturn:
        result: TypeClearMessagesReturn = {"failed": 0, "succeeded": 0, "unreachable": []}

        for channel in self.config.clear_channels or [self.config.channel]:
            try:
                purged = self.__purge_posts(self.__find_expired_posts(channel), run_in_container)
            except Exception:
                self.log_manager.exception(f"Unable to clear the posts of channel {channel}")
                result["unreachable"].append(channel)
            else:
                result["failed"] += purged["failed"]
                result["succeeded"] += purged["succeeded"]

        self.log_manager.debug(f"Deleted {result['succeeded']} and failed {result['failed']}")

        return result

    def send_log_file(self, path: str, /) -> bool:
        try:
            data = {"channel_id": self.config.channel}

            headers = {
                "Authorization": f"Bearer {self.config.token}",
            }

            with Path(path).open("rb") as stream:
                files = {"files": ("report.txt", stream)}

                response = requests.post(
                    f"{self.config.api_url}/files",
                    headers=headers,
                    files=files,
                    data=data,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                response.raise_for_status()

                file_info = response.json()
                file_id = file_info["file_infos"][0]["id"]

                payload: dict[str, str | list[str]] = {
                    "channel_id": self.config.channel,
                    "file_ids": [file_id],
                }

                response = requests.post(
                    f"{self.config.api_url}/posts",
                    headers=headers,
                    json=payload,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                response.raise_for_status()

                return True
        except Exception:
            self.log_manager.exception(f"Unable to upload {path}")
            return False

    def send_message(self, message: str) -> bool:
        try:
            payload = {
                "channel_id": self.config.channel,
                "message": message,
            }

            response = requests.post(
                f"{self.config.api_url}/posts",
                data=json.dumps(payload),
                headers=self.__get_headers(),
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
        except Exception:
            self.log_manager.exception("Unable to send post")
            return False

        else:
            return True

    def __find_expired_posts(self, channel: str) -> list[str]:
        expired_posts: list[str] = []
        page = 0

        while True:
            self.log_manager.info(f"Reading posts from channel {channel} page {page}")

            posts = self.__get_posts(channel, page)

            if not posts:
                return expired_posts

            expired_posts += [post_id for post_id, post in posts.items() if self.__is_post_deletable(post)]
            page += 1

    def __get_headers(self) -> Mapping[str, str]:
        return {
            "Authorization": f"Bearer {self.config.token}",
            "Content-Type": "application/json",
        }

    def __get_posts(self, channel: str, page: int = 0, per_page: int = 100) -> Mapping[str, TypeMattermostPost]:
        response = requests.get(
            f"{self.config.api_url}/channels/{channel}/posts?page={page}&per_page={per_page}",
            headers=self.__get_headers(),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()

        return response.json().get("posts", {})

    def __is_post_deletable(self, post: TypeMattermostPost) -> bool:
        if post.get("props", {}).get("from_bot") != "true":
            return False

        now = int(time.time() * 1000)
        post_age = (now - post["create_at"]) / (24 * 60 * 60 * 1000)

        return post_age > self.config.retention_days

    def __purge_posts(self, post_ids: list[str], run_in_container: TypeContainerCommand) -> TypePurgePostsReturn:
        succeeded = 0
        failed = 0
        batch_size = 200

        for start in range(0, len(post_ids), batch_size):
            batch = post_ids[start : start + batch_size]
            command = f"mmctl --local post delete --permanent --confirm {' '.join(batch)}"
            exit_code, output = run_in_container(command)

            if exit_code != 0:
                failed += len(batch)
                self.log_manager.warning(f"Failed to purge {len(batch)} posts: {output}")
            else:
                succeeded += len(batch)
                self.log_manager.debug(f"Purged {len(batch)} posts")

        return {"failed": failed, "succeeded": succeeded}
