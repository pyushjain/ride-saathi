"""User-scoped structured retrieval, bounded semantic candidates, and compact context."""

import asyncio
import json
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.db.base import now
from app.db.models.agent import AgentInputRow, AgentResponseRow, ConversationRow, MemoryRow
from app.db.models.saved_place import PlaceRow
from app.db.models.voice_turn import VoiceTurnRow
from app.modules.agent.engine import normalize
from app.modules.agent.schemas import Candidate


def load(factory, session_id, item):
    with factory() as db:
        state = db.get(ConversationRow, session_id)
        places = list(db.scalars(select(PlaceRow).where(PlaceRow.user_id == item['user_id']).order_by(PlaceRow.created_at).limit(30)))
        known = []
        for p in places:
            if p.provider == 'ola':
                known.append(Candidate(ref='saved-' + p.id.hex, provider='ola', provider_place_id=p.provider_place_id,
                    name=p.label, formatted_address=p.formatted_address, latitude=p.latitude, longitude=p.longitude).model_dump(mode='json'))
        inputs = list(db.scalars(select(AgentInputRow).where(AgentInputRow.session_id == session_id,
            AgentInputRow.kind == 'SPEECH').order_by(AgentInputRow.created_at.desc()).limit(6)))
        responses = list(db.scalars(select(AgentResponseRow).where(AgentResponseRow.session_id == session_id)
            .order_by(AgentResponseRow.revision.desc()).limit(6)))
        playback = {t.response_id: t for t in db.scalars(select(VoiceTurnRow).where(
            VoiceTurnRow.response_id.in_([r.id for r in responses])))}
        memories = list(db.scalars(select(MemoryRow).where(MemoryRow.user_id == item['user_id'])
            .order_by(MemoryRow.confirmed_at.desc()).limit(200)))
        text = item['payload'].get('text', '')
        needle = normalize(text)
        exact = [m for m in memories if m.kind in ('ALIAS', 'PREFERENCE') and normalize(m.label) in needle and m.confidence >= 0.5]
        for m in exact[:5]:
            known.append({**m.place, 'ref': 'memory-' + m.id.hex, 'resolved': False})
        context = {'language': item['language'], 'text': text, 'action': item['payload'] if item['kind'] == 'ACTION' else None,
            'location': state.location, 'state': {'phase': state.phase, 'selected': state.selected, 'candidates': state.candidates},
            'known_places': known, 'memories': [],
            '_has_semantic_memories': any(m.embedding is not None for m in memories),
            'recent_inputs': [p.payload.get('text', '') for p in reversed(inputs) if p.payload.get('text')],
            'recent_responses': [{'text': r.result['text'],
                'speech_state': playback[r.id].state if r.id in playback else 'UNKNOWN',
                'speech_end_reason': playback[r.id].end_reason if r.id in playback else None}
                for r in reversed(responses)]}
        return context


def semantic(factory, user_id, vector, model, text):
    with factory() as db:
        query = select(MemoryRow).where(MemoryRow.user_id == user_id, MemoryRow.embedding_model == model,
                                       MemoryRow.embedding.is_not(None))
        # Calendar dates describe confirmations, never verified journeys.
        if any(s in text.casefold() for s in ('last week', 'पिछले हफ्ते', 'पिछले सप्ताह', 'గత వారం')):
            local = now().astimezone(ZoneInfo('Asia/Kolkata'))
            end = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
            query = query.where(MemoryRow.confirmed_at >= end - timedelta(days=7), MemoryRow.confirmed_at < end)
        rows = db.scalars(query.order_by(MemoryRow.embedding.cosine_distance(vector)).limit(5))
        return [{'kind': m.kind, 'label': m.label, 'confidence': m.confidence,
            'confirmed_at': m.confirmed_at.isoformat(), 'place': {**m.place, 'ref': 'memory-' + m.id.hex, 'resolved': False}}
            for m in rows]


def compact(context):
    # Byte length is a conservative token upper bound and avoids tokenizer network downloads.
    # Reserve 1,000 of the 8,000-token budget for the fixed instructions and schema.
    def size():
        return len(json.dumps(context, ensure_ascii=False).encode())
    for key in ('recent_responses', 'recent_inputs', 'memories', 'known_places'):
        while size() > 7000 and context[key]:
            context[key].pop(0 if key.startswith('recent') else -1)
    if size() > 7000:
        raise ValueError('Context exceeds budget')
    return context


async def build(factory, session_id, item, embeddings):
    context = await asyncio.to_thread(load, factory, session_id, item)
    has_memories = context.pop('_has_semantic_memories', False)
    if item['kind'] == 'SPEECH' and context['text'] and has_memories:
        try:
            async with asyncio.timeout(2):
                vector = await embeddings.embed(context['text'])
                context['memories'] = await asyncio.to_thread(semantic, factory, item['user_id'], vector,
                                                            embeddings.name, context['text'])
            context['known_places'].extend(m['place'] for m in context['memories'])
        except Exception:
            # Recall is optional; a memory outage must not disable normal place search.
            pass
    return compact(context)
