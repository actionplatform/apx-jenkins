"""The contract of a Jenkins client."""

from __future__ import annotations

from abc import ABC, abstractmethod

from apx_jenkins.client.models import Job


class JenkinsClient(ABC):
    @abstractmethod
    def jobs(self, folder: str = "") -> list[Job]:
        """Jobs of a folder, or of the root, with the last build."""
