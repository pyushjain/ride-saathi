"""Non-blocking per-session orchestration. DB state, not HTTP cancellation, authorizes commits."""

import asyncio
from uuid import UUID

from app.core.request_logging import event
from app.integrations.llm import ModelError
from app.integrations.llm.azure import AzureChat, AzureEmbeddings
from app.integrations.places.ola import OlaProvider
from app.modules.agent import context
from app.modules.agent import repository as repo
from app.modules.agent.engine import Proposal, RideEngine, explicit_intent
from app.modules.agent.places import AgentPlaces
from app.modules.agent.schemas import SpeechEvent


class AgentCoordinator:
    def __init__(self, factory, session_id, owner, settings, client, send, *, on_failure=lambda: None):
        self.factory, self.session_id, self.owner = factory, session_id, owner
        self.settings, self.send = settings, send
        self.on_failure = on_failure
        self.engine = RideEngine(AzureChat(settings, client), AgentPlaces(OlaProvider(settings.ola_key, client)))
        self.embeddings = AzureEmbeddings(settings, client)
        self.queue = asyncio.Queue(maxsize=64)
        self.speech_epoch = 0
        self.ingesting = False
        self.latest_sequence = 0
        self.task = None
        self.running_id = None
        self.ingester = asyncio.create_task(self._ingest())
        self.poller = asyncio.create_task(self._poll())
        self.closed = False
        self.paused = False
        self.last_delivery = None

    def offer(self, data):
        if self.closed:
            return
        parsed = SpeechEvent.model_validate(data)
        if parsed.event == 'agent_started' and parsed.sequence > self.latest_sequence:
            self.latest_sequence = parsed.sequence
            # Cancel immediately, even while the durable generation update waits for the DB.
            self.speech_epoch += 1
            if self.task:
                self.task.cancel()
        try:
            self.queue.put_nowait(parsed)
        except asyncio.QueueFull:
            self.closed = True
            if self.task:
                self.task.cancel()
            event('voice.agent.backpressure', session_id=str(self.session_id))
            self.on_failure()

    async def _ingest(self):
        while True:
            data = await self.queue.get()
            self.ingesting = True
            try:
                for attempt in range(3):
                    try:
                        generation = await asyncio.to_thread(repo.ingest, self.factory, self.session_id, self.owner, data)
                        if data.event == 'agent_started':
                            await self.send({'command': 'agent_status', 'type': 'agent.superseded', 'generation': generation})
                        break
                    except Exception:
                        if attempt == 2:
                            self.closed = True
                            if self.task:
                                self.task.cancel()
                            event('voice.agent.intake_failed', session_id=str(self.session_id))
                            self.on_failure()
                        else:
                            await asyncio.sleep(0.25 * (attempt + 1))
            finally:
                self.ingesting = False
                self.queue.task_done()

    async def _check(self, item, epoch):
        if self.closed or self.paused or epoch != self.speech_epoch or self.ingesting or not self.queue.empty():
            raise repo.Superseded()
        await asyncio.to_thread(repo.current, self.factory, self.session_id, self.owner, item['id'], item['generation'])

    async def _run(self, item, epoch):
        began = asyncio.get_running_loop().time()
        try:
            async with asyncio.timeout(20):
                await self._check(item, epoch)
                direct = item['payload'].get('action') if item['kind'] == 'ACTION' else explicit_intent(item['payload'].get('text', ''))
                if item['kind'] == 'LOCATION':
                    proposal = Proposal('CONFIRM_DESTINATION')
                elif direct in ('CONFIRM_DESTINATION', 'REJECT_DESTINATION', 'CANCEL_REQUEST'):
                    proposal = Proposal(direct)
                else:
                    ctx = await context.build(self.factory, self.session_id, item, self.embeddings)
                    proposal = await self.engine.run(ctx, lambda: self._check(item, epoch))
                await self._check(item, epoch)
                await asyncio.to_thread(repo.finish, self.factory, self.session_id, self.owner, item, proposal,
                                        model=self.settings.azure_openai_model_deployment)
            event('voice.agent.completed', session_id=str(self.session_id),
                  duration_ms=round((asyncio.get_running_loop().time() - began) * 1000))
        except (asyncio.CancelledError, repo.Superseded):
            event('voice.agent.superseded', session_id=str(self.session_id))
        except Exception as error:
            code = error.code if isinstance(error, ModelError) else 'AGENT_UNAVAILABLE'
            event('voice.agent.failed', session_id=str(self.session_id), error_code=code)
            try:
                await self._check(item, epoch)
                await asyncio.to_thread(repo.finish, self.factory, self.session_id, self.owner, item,
                    Proposal('HELP'), model=self.settings.azure_openai_model_deployment, error_code=code)
            except repo.Superseded:
                # A newer turn can arrive while the failed provider request unwinds.
                # Its generation owns recovery; the old failure must not close it.
                return
            except Exception:
                event('voice.agent.commit_failed', session_id=str(self.session_id))
                self.closed = True
                self.on_failure()
                await self.send({'command': 'agent_status', 'type': 'agent.error', 'generation': item['generation']})

    async def _poll(self):
        while True:
            try:
                if not self.closed and not self.paused and not self.ingesting and self.queue.empty():
                    item = await asyncio.to_thread(repo.poll, self.factory, self.session_id, self.owner)
                    key = item['id'] if item else None
                    # A harmless overlapping ingestion can suspend a check without changing
                    # the input ID. Resume it once ingestion completes instead of stranding it.
                    resumable = item and self.task and self.task.done()
                    if key != self.running_id or resumable:
                        if self.task:
                            self.task.cancel()
                            await asyncio.gather(self.task, return_exceptions=True)
                        self.running_id = key
                        if item:
                            await self.send({'command': 'agent_status', 'type': 'agent.processing', 'generation': item['generation']})
                            self.task = asyncio.create_task(self._run(item, self.speech_epoch))
                    response = await asyncio.to_thread(repo.pending_delivery, self.factory, self.session_id, self.owner)
                    if response and response['id'] != self.last_delivery:
                        speech_sequence = response.pop('_speech_sequence', 0)
                        tts_error = None
                        if self.settings.voice_tts_enabled:
                            from app.modules.voice.tts import admit
                            try:
                                tts_error = await asyncio.to_thread(admit, self.factory, self.session_id,
                                                                   self.owner, response, self.settings)
                            except Exception:
                                tts_error = 'TTS_ADMISSION_UNAVAILABLE'
                        await self.send({'command': 'agent_response', 'response': response,
                                         'speech_sequence': speech_sequence, 'tts_error': tts_error})
                        self.last_delivery = response['id']
            except asyncio.CancelledError:
                raise
            except Exception:
                event('voice.agent.poll_failed', session_id=str(self.session_id))
            await asyncio.sleep(0.25)

    async def participant(self, present):
        self.paused = not present
        if not present:
            self.speech_epoch += 1
            if self.task:
                self.task.cancel()
            await asyncio.to_thread(repo.stop_pending, self.factory, self.session_id, self.owner)

    async def acknowledge(self, response_id):
        await asyncio.to_thread(repo.delivered, self.factory, self.session_id, self.owner, UUID(response_id))

    async def close(self):
        self.closed = True
        for task in (self.task, self.poller, self.ingester):
            if task:
                task.cancel()
        await asyncio.gather(*(t for t in (self.task, self.poller, self.ingester) if t), return_exceptions=True)
