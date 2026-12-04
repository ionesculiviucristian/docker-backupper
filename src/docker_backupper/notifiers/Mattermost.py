import json
import time
from collections.abc import Mapping
from pathlib import Path
from typing import TypedDict

import requests

from docker_backupper.config import REQUEST_TIMEOUT_SECONDS
from docker_backupper.loggers.LogManager import LogManager
from docker_backupper.notifiers.Notifier import Notifier, TypeConstructorHelpersParam
from docker_backupper.typehints import TypeConfigNotifierMattermost


class TypeMattermostPost(TypedDict):
    create_at: int


class TypeClearMessagesReturn(TypedDict):
    failed: int
    succeeded: int


class Mattermost(Notifier[TypeConfigNotifierMattermost]):
    deletable_posts: list[str]

    def __init__(
        self,
        config: TypeConfigNotifierMattermost,
        log_manager: LogManager,
        helpers: TypeConstructorHelpersParam,
    ) -> None:
        super().__init__(config, log_manager, helpers)
        self.deletable_posts = []

    def clear_messages(self) -> TypeClearMessagesReturn | None:
        succeeded = 0
        failed = 0
        try:
            page = 0
            while True:
                self.log_manager.info(f"Reading posts from page {page}")

                posts = self.__get_posts(page, 100)

                if not posts:
                    break

                for post_id, post in posts.items():
                    if self.__is_post_deletable(post["create_at"]):
                        self.deletable_posts.append(post_id)
                page += 1

            for deletable_post in self.deletable_posts:
                response = requests.delete(
                    f"{self.config['api_url']}/posts/{deletable_post}",
                    headers=self.__get_headers(),
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                if response.status_code != 200:
                    failed += 1
                    self.log_manager.warning(f"Failed to delete post {deletable_post}: {response.text}")
                else:
                    succeeded += 1
                    self.log_manager.debug(f"Deleted post {deletable_post}")

            self.log_manager.debug(f"Deleted {succeeded} and failed {failed}")

        except Exception:
            self.log_manager.exception("Unable to get posts")
            return None

        else:
            return {"failed": failed, "succeeded": succeeded}

    def send_log_file(self, path: str, /) -> bool:
        try:
            data = {"channel_id": self.config["channel"]}

            headers = {
                "Authorization": f"Bearer {self.config['token']}",
            }

            with Path(path).open("rb") as stream:
                files = {"files": ("report.txt", stream)}

                response = requests.post(
                    f"{self.config['api_url']}/files",
                    headers=headers,
                    files=files,
                    data=data,
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                response.raise_for_status()

                file_info = response.json()
                file_id = file_info["file_infos"][0]["id"]

                payload: dict[str, str | list[str]] = {
                    "channel_id": self.config["channel"],
                    "file_ids": [file_id],
                }

                response = requests.post(
                    f"{self.config['api_url']}/posts",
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
                "channel_id": self.config["channel"],
                "message": message,
            }

            response = requests.post(
                f"{self.config['api_url']}/posts",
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

    def __get_headers(self) -> Mapping[str, str]:
        return {
            "Authorization": f"Bearer {self.config['token']}",
            "Content-Type": "application/json",
        }

    def __get_posts(self, page: int = 0, per_page: int = 100) -> Mapping[str, TypeMattermostPost]:
        response = requests.get(
            f"{self.config['api_url']}/channels/{self.config['channel']}/posts?page={page}&per_page={per_page}",
            headers=self.__get_headers(),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()

        return response.json().get("posts", {})

    def __is_post_deletable(self, created_at: int) -> bool:
        now = int(time.time() * 1000)
        post_age = (now - created_at) / (24 * 60 * 60 * 1000)
        return post_age > self.config["retention_days"]
