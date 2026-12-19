"""Bounded per-user admission for image-only operations."""
import asyncio
from collections import Counter, OrderedDict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
import time
import uuid

from fastapi import HTTPException


@dataclass
class Job:
    user: str
    identifier: str
    ready: asyncio.Future
    state: str = "uploading"
    fingerprint: tuple | None = None
    queued_at: float = 0
    wait_ms: int = 0


class ImageAdmission:
    def __init__(self, workers, backlog, per_user, active_per_user, timeout):
        self.workers = workers
        self.backlog = backlog
        self.per_user = per_user
        self.active_per_user = active_per_user
        self.timeout = timeout
        self.jobs = {}
        self.active = Counter()
        self.pending = OrderedDict()
        self.fingerprints = set()

    @staticmethod
    def overloaded(message, wait=2):
        return HTTPException(429, message, headers={"Retry-After": str(wait)})

    @asynccontextmanager
    async def upload(self, user, identifier=None):
        if identifier:
            try:
                identifier = uuid.UUID(identifier).hex
            except ValueError:
                raise HTTPException(422, "Invalid image job ID") from None
        else:
            identifier = uuid.uuid4().hex
        key = (user, identifier)
        if key in self.jobs:
            raise HTTPException(409, "이미 처리 중인 이미지 요청입니다.")
        if len(self.jobs) >= self.workers+self.backlog:
            raise self.overloaded("이미지 처리 대기열이 찼습니다.")
        if sum(job.user == user for job in self.jobs.values()) >= self.per_user:
            raise self.overloaded("이 계정의 이미지 요청 한도를 초과했습니다.")
        job = Job(user, identifier, asyncio.get_running_loop().create_future())
        self.jobs[key] = job
        try:
            yield job
        finally:
            self.jobs.pop(key, None)
            if job.fingerprint:
                self.fingerprints.discard(job.fingerprint)
            if job.state == "processing":
                self.active[user] -= 1
                if not self.active[user]:
                    del self.active[user]
            elif job.state == "queued":
                pending = self.pending[user]
                pending.remove(job)
                if not pending:
                    del self.pending[user]
                job.ready.cancel()
            self.dispatch()

    def dispatch(self):
        for user in list(self.pending):
            if sum(self.active.values()) >= self.workers:
                return
            if self.active[user] >= self.active_per_user:
                continue
            jobs = self.pending.pop(user)
            job = jobs.popleft()
            if jobs:
                self.pending[user] = jobs
            job.state = "processing"
            job.wait_ms = round((time.monotonic()-job.queued_at)*1000)
            self.active[user] += 1
            job.ready.set_result(None)

    async def wait(self, job, request, fingerprint):
        key = (job.user, *fingerprint)
        if key in self.fingerprints:
            raise HTTPException(409, "이 이미지와 설정을 이미 처리 중입니다.", headers={"Retry-After": "2"})
        self.fingerprints.add(key)
        job.fingerprint = key
        job.state = "queued"
        job.queued_at = time.monotonic()
        self.pending.setdefault(job.user, deque()).append(job)
        self.dispatch()
        if job.ready.done():
            return

        async def disconnected():
            while (await request.receive())["type"] != "http.disconnect":
                pass

        watcher = asyncio.create_task(disconnected())
        try:
            done, _ = await asyncio.wait((job.ready, watcher), timeout=self.timeout, return_when=asyncio.FIRST_COMPLETED)
            if watcher in done:
                raise HTTPException(499, "Image request cancelled")
            if job.ready not in done:
                raise self.overloaded("이미지 대기 시간이 초과되었습니다.")
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)

    def status(self, user, identifier):
        try:
            key = (user, uuid.UUID(identifier).hex)
        except ValueError:
            return None
        job = self.jobs.get(key)
        if job:
            return {"state": job.state, "queue_ms": (
                round((time.monotonic()-job.queued_at)*1000) if job.state == "queued" else job.wait_ms
            )}
