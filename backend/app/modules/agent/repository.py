"""All authoritative transitions are short transactions fenced by lease and generation."""

from copy import deepcopy
from uuid import UUID, uuid4

from sqlalchemy import select, update

from app.core.errors import ApiError
from app.db.base import now
from app.db.models.agent import (
    AgentInputRow,
    AgentResponseRow,
    ConversationRow,
    HandoffRow,
    LearningJobRow,
)
from app.db.models.voice_session import TERMINAL, VoiceJobRow, VoiceSessionRow
from app.modules.agent.responses import fresh, prepare_handoff, render
from app.modules.agent.schemas import (
    ActionAccepted,
    AgentResponse,
    Candidate,
    Conversation,
    Handoff,
)
from app.modules.users.service import require_user
from app.modules.voice.jobs import LeaseLost
from app.modules.voice.schemas import Location
from app.modules.voice.service import closed


class Superseded(Exception):
    pass


def lease(db, session_id, owner):
    job = db.get(VoiceJobRow, session_id, with_for_update=True)
    if not job or job.done or job.owner != owner or not job.lease_until or job.lease_until <= now():
        raise LeaseLost()


def state(db, session_id, *, active=True):
    # Lock session before conversation; API and worker use this same order.
    session = db.get(VoiceSessionRow, session_id, with_for_update=True)
    if not session or active and (session.status in TERMINAL or session.status == 'STOPPING' or session.expires_at <= now()):
        raise closed()
    row = db.get(ConversationRow, session_id, with_for_update=True)
    if row is None:
        row = ConversationRow(session_id=session_id, location=deepcopy(session.location))
        db.add(row)
        db.flush()
    return session, row


def invalidate(db, row):
    db.execute(update(AgentInputRow).where(AgentInputRow.session_id == row.session_id,
        AgentInputRow.status.in_(['PENDING', 'RUNNING', 'CAPTURING'])).values(status='SUPERSEDED', updated_at=now()))
    db.execute(update(HandoffRow).where(HandoffRow.session_id == row.session_id).values(active=False))
    row.generation += 1
    row.revision += 1
    row.updated_at = now()


def ingest(factory, session_id, owner, event):
    with factory.begin() as db:
        lease(db, session_id, owner)
        _, row = state(db, session_id)
        existing = db.get(AgentInputRow, event.turn_id)
        if existing and (existing.session_id != session_id or existing.sequence != event.sequence):
            raise ValueError('Input identity changed')
        if existing is None:
            is_latest = event.sequence > row.speech_sequence
            if is_latest:
                invalidate(db, row)
                row.speech_sequence = event.sequence
                row.current_input_id = event.turn_id
            existing = AgentInputRow(id=event.turn_id, session_id=session_id,
                generation=row.generation if is_latest else -1, sequence=event.sequence,
                kind='SPEECH', payload={}, status='CAPTURING' if is_latest else 'SUPERSEDED')
            db.add(existing)
        if event.event == 'agent_final' and event.transcript:
            if existing.payload.get('text') and existing.payload['text'] != event.transcript:
                raise ValueError('Final transcript changed')
            existing.payload = {'text': event.transcript}
            if existing.status == 'CAPTURING':
                existing.status = 'PENDING'
        elif event.event == 'agent_aborted' and existing.status == 'CAPTURING':
            existing.status = 'CANCELLED'
        return row.generation


def owned(db, uid, session_id, active=False):
    user = require_user(db, uid)
    session = db.get(VoiceSessionRow, session_id)
    if not session or session.user_id != user.id:
        raise ApiError(404, 'VOICE_SESSION_NOT_FOUND', 'Voice session not found.')
    return state(db, session_id, active=active)


def action(db, uid, session_id, key, body):
    with db.begin():
        _, row = owned(db, uid, session_id, active=True)
        payload = body.model_dump(mode='json')
        existing = db.get(AgentInputRow, key)
        if existing:
            if existing.session_id != session_id or existing.kind != 'ACTION' or existing.payload != payload:
                raise ApiError(409, 'IDEMPOTENCY_CONFLICT', 'Action key belongs to another request.')
            return ActionAccepted(input_id=key, generation=existing.generation, revision=row.revision)
        if body.expected_revision != row.revision:
            raise ApiError(409, 'STALE_CONVERSATION', 'Refresh the conversation before acting.')
        if body.action == 'SELECT_CANDIDATE' and body.place_ref not in {p['ref'] for p in row.candidates}:
            raise ApiError(422, 'INVALID_CANDIDATE', 'Choose a currently displayed destination.')
        if body.action == 'CONFIRM_DESTINATION' and row.phase != 'AWAITING_CONFIRMATION':
            raise ApiError(409, 'CONFIRMATION_REQUIRED', 'A destination must be presented first.')
        invalidate(db, row)
        row.current_input_id = key
        db.add(AgentInputRow(id=key, session_id=session_id, generation=row.generation,
                            kind='ACTION', payload=payload))
        return ActionAccepted(input_id=key, generation=row.generation, revision=row.revision)


def update_location(db, uid, session_id, body):
    with db.begin():
        _, row = owned(db, uid, session_id, active=True)
        if not fresh(body.location):
            raise ApiError(422, 'LOCATION_STALE', 'A fresh device location is required.')
        previous = Location.model_validate(row.location)
        if body.location.captured_at <= previous.captured_at:
            return ActionAccepted(input_id=row.current_input_id or UUID(int=0), generation=row.generation, revision=row.revision)
        row.location = body.location.model_dump(mode='json')
        row.revision += 1
        # Resume only when a confirmed destination is waiting for GPS and there is no new speech.
        pending = db.get(AgentInputRow, row.current_input_id) if row.current_input_id else None
        if row.phase == 'WAITING_FOR_LOCATION' and row.confirmation_id and (not pending or pending.status == 'COMPLETED'):
            invalidate(db, row)
            key = uuid4()
            row.current_input_id = key
            db.add(AgentInputRow(id=key, session_id=session_id, generation=row.generation,
                                kind='LOCATION', payload={}))
        return ActionAccepted(input_id=row.current_input_id or UUID(int=0), generation=row.generation, revision=row.revision)


def poll(factory, session_id, owner):
    with factory.begin() as db:
        lease(db, session_id, owner)
        session, row = state(db, session_id)
        item = db.get(AgentInputRow, row.current_input_id) if row.current_input_id else None
        if not item or item.status not in ('PENDING', 'RUNNING'):
            return None
        item.status = 'RUNNING'
        item.updated_at = now()
        return {'id': item.id, 'generation': item.generation, 'kind': item.kind,
                'payload': deepcopy(item.payload), 'language': session.language, 'user_id': session.user_id}


def current(factory, session_id, owner, input_id, generation):
    with factory.begin() as db:
        lease(db, session_id, owner)
        _, row = state(db, session_id)
        if row.generation != generation or row.current_input_id != input_id:
            raise Superseded()


def finish(factory, session_id, owner, item, proposal, *, model, error_code=None):
    with factory.begin() as db:
        lease(db, session_id, owner)
        session, row = state(db, session_id)
        source = db.get(AgentInputRow, item['id'])
        if row.generation != item['generation'] or row.current_input_id != source.id:
            raise Superseded()
        old = db.scalar(select(AgentResponseRow).where(AgentResponseRow.input_id == source.id))
        if old:
            return old.id
        handoff = None
        code = proposal.code
        intent = proposal.intent
        if error_code:
            code = 'PROVIDER_UNAVAILABLE'
        elif intent in ('CANCEL_REQUEST', 'REJECT_DESTINATION', 'CHANGE_DESTINATION'):
            row.selected, row.confirmation_id, row.candidates = None, None, []
            row.phase = 'AWAITING_DESTINATION'
            code = 'CANCELLED' if intent == 'CANCEL_REQUEST' else 'ASK_DESTINATION'
        if not error_code and intent in ('REQUEST_DESTINATION', 'CHANGE_DESTINATION', 'SELECT_CANDIDATE'):
            row.confirmation_id = None
            if proposal.selected:
                if not proposal.selected.resolved:
                    raise ValueError('Unresolved destination')
                row.selected = proposal.selected.model_dump(mode='json')
                row.candidates = [row.selected]
                row.phase, code = 'AWAITING_CONFIRMATION', 'CONFIRM_PLACE'
            elif proposal.candidates:
                row.selected = None
                row.candidates = [p.model_dump(mode='json') for p in proposal.candidates[:3]]
                row.phase, code = 'AWAITING_SELECTION', 'CHOOSE_PLACE'
            else:
                row.selected, row.candidates = None, []
                row.phase, code = 'AWAITING_DESTINATION', 'NO_PLACES'
        if not error_code and intent == 'CONFIRM_DESTINATION':
            # The engine may propose confirmation only from a full affirmative utterance or UI action.
            from app.modules.agent.engine import explicit_intent
            valid = (source.kind == 'ACTION' and source.payload['action'] == intent or
                     source.kind == 'SPEECH' and explicit_intent(source.payload.get('text', '')) == intent)
            resumed = source.kind == 'LOCATION' and row.confirmation_id and row.phase == 'WAITING_FOR_LOCATION'
            if not row.selected or not (resumed or valid and row.phase == 'AWAITING_CONFIRMATION'):
                code = 'PLEASE_REPEAT'
            else:
                if not resumed:
                    row.confirmation_id = source.id
                    # This immutable job is committed with confirmation, not with later inference.
                    texts = list(db.scalars(select(AgentInputRow).where(
                        AgentInputRow.session_id == session_id, AgentInputRow.kind == 'SPEECH')
                        .order_by(AgentInputRow.created_at.desc()).limit(6)))
                    db.add(LearningJobRow(source_id=source.id, user_id=session.user_id,
                        payload={'place': row.selected, 'language': session.language,
                                 'texts': [x.payload.get('text', '') for x in reversed(texts)],
                                 'confirmed_at': now().isoformat()}))
                pickup = Location.model_validate(row.location)
                if fresh(pickup):
                    handoff = prepare_handoff(pickup, Candidate.model_validate(row.selected))
                    row.phase, code = 'HANDOFF_READY', 'HANDOFF_READY'
                    db.add(HandoffRow(id=handoff.id, session_id=session_id, input_id=source.id,
                        generation=row.generation, payload=handoff.model_dump(mode='json'), expires_at=handoff.expires_at))
                else:
                    row.phase, code = 'WAITING_FOR_LOCATION', 'LOCATION_REQUIRED'
        if code is None:
            code = {'HELP': 'HELP', 'UNSUPPORTED': 'UNSUPPORTED', 'REPEAT': {
                'AWAITING_CONFIRMATION': 'CONFIRM_PLACE', 'AWAITING_SELECTION': 'CHOOSE_PLACE',
                'WAITING_FOR_LOCATION': 'LOCATION_REQUIRED'}.get(row.phase, 'ASK_DESTINATION')}.get(intent, 'PLEASE_REPEAT')
        row.revision += 1
        row.updated_at = now()
        selected = Candidate.model_validate(row.selected) if row.selected else None
        candidates = [Candidate.model_validate(p) for p in row.candidates]
        response = AgentResponse(id=uuid4(), input_id=source.id, generation=row.generation,
            revision=row.revision, code=code, text=render(code, session.language, selected, candidates),
            candidates=candidates, handoff=handoff, created_at=now())
        db.add(AgentResponseRow(id=response.id, session_id=session_id, input_id=source.id,
            revision=row.revision, generation=row.generation, result=response.model_dump(mode='json')))
        source.status, source.model, source.error_code = 'COMPLETED', model, error_code
        source.updated_at = now()
        return response.id


def pending_delivery(factory, session_id, owner):
    with factory.begin() as db:
        lease(db, session_id, owner)
        _, row = state(db, session_id)
        response = db.scalar(select(AgentResponseRow).where(AgentResponseRow.session_id == session_id,
            AgentResponseRow.generation == row.generation, ~AgentResponseRow.delivered))
        return {**deepcopy(response.result), '_speech_sequence': row.speech_sequence} if response else None


def delivered(factory, session_id, owner, response_id):
    with factory.begin() as db:
        lease(db, session_id, owner)
        response = db.get(AgentResponseRow, response_id)
        if response and response.session_id == session_id:
            response.delivered = True


def history(db, uid, session_id, query):
    with db.begin():
        session, row = owned(db, uid, session_id)
        responses = list(db.scalars(select(AgentResponseRow).where(AgentResponseRow.session_id == session_id,
            AgentResponseRow.revision > query.after_revision).order_by(AgentResponseRow.revision).limit(query.limit + 1)))
        handoff = db.scalar(select(HandoffRow).where(HandoffRow.session_id == session_id,
            HandoffRow.active, HandoffRow.expires_at > now(), HandoffRow.generation == row.generation))
        item = db.get(AgentInputRow, row.current_input_id) if row.current_input_id else None
        return Conversation(session_id=session_id, revision=row.revision, generation=row.generation,
            phase=row.phase, processing=bool(item and item.status in ('PENDING', 'RUNNING', 'CAPTURING')),
            selected=row.selected, candidates=row.candidates,
            responses=[AgentResponse.model_validate(x.result) for x in responses[:query.limit]],
            next_after_revision=responses[query.limit - 1].revision if len(responses) > query.limit else None,
            active_handoff=Handoff.model_validate(handoff.payload) if handoff and session.status not in TERMINAL and session.status != 'STOPPING' else None)


def cancel_session(db, session_id):
    row = db.get(ConversationRow, session_id)
    if row:
        invalidate(db, row)
        row.current_input_id = None


def stop_pending(factory, session_id, owner):
    with factory.begin() as db:
        lease(db, session_id, owner)
        _, row = state(db, session_id)
        invalidate(db, row)
        row.current_input_id = None
