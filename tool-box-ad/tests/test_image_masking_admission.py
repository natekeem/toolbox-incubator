import asyncio

import pytest
from fastapi import HTTPException

from services.image_masking_admission import ImageAdmission


class Waiting:
    def __init__(self):
        self.disconnected = asyncio.Event()

    async def receive(self):
        await self.disconnected.wait()
        return {"type": "http.disconnect"}


def test_queue_is_bounded_and_does_not_starve_other_account():
    async def flow():
        queue = ImageAdmission(workers=1, backlog=2, per_user=2, active_per_user=1, timeout=.1)
        async with queue.upload("one") as running, queue.upload("one") as second, queue.upload("two") as peer:
            client = Waiting()
            await queue.wait(running, client, ("initial",))
            with pytest.raises(HTTPException) as limit:
                async with queue.upload("two"):
                    pass
            assert limit.value.status_code == 429 and limit.value.headers["Retry-After"] == "2"
            peer_task = asyncio.create_task(queue.wait(peer, client, ("peer",)))
            other_task = asyncio.create_task(queue.wait(second, client, ("other",)))
            await asyncio.sleep(0)
            assert queue.status("two", peer.identifier)["state"] == "queued"
            assert queue.status("one", peer.identifier) is None
            queue.active["one"] -= 1
            running.state = "done"
            queue.dispatch()
            await peer_task
            with pytest.raises(HTTPException) as timeout:
                await other_task
            assert timeout.value.status_code == 429
        assert not queue.jobs and not queue.pending and not queue.fingerprints

    asyncio.run(flow())


def test_queue_cancellation_and_duplicate_cleanup():
    async def flow():
        queue = ImageAdmission(workers=1, backlog=3, per_user=3, active_per_user=1, timeout=1)
        async with queue.upload("one") as running:
            await queue.wait(running, Waiting(), ("same-file",))
            with pytest.raises(HTTPException) as duplicate:
                async with queue.upload("one") as second:
                    await queue.wait(second, Waiting(), ("same-file",))
            assert duplicate.value.status_code == 409 and duplicate.value.headers["Retry-After"] == "2"
            with pytest.raises(HTTPException) as cancelled:
                async with queue.upload("two") as third:
                    client = Waiting()
                    client.disconnected.set()
                    await queue.wait(third, client, ("waiting-file",))
            assert cancelled.value.status_code == 499 and not queue.pending
        assert not queue.jobs and not queue.fingerprints

    asyncio.run(flow())
