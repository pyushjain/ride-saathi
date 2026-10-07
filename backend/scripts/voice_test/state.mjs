// Event revisions and database revisions are independent clocks.
const terminal = new Set(['FINALIZED', 'FAILED', 'CANCELLED']);
export class TurnStore {
  constructor(sessionId) { this.sessionId = sessionId; this.turns = new Map(); this.chunks = new Map(); }
  item(id, sequence) {
    if (!this.turns.has(id)) this.turns.set(id, { id, sequence, liveRevision: 0, textRevision: 0, dbRevision: 0 });
    return this.turns.get(id);
  }
  accept(message) {
    if (!message || message.version !== 1 || message.session_id !== this.sessionId) return null;
    if (!['turn.started', 'turn.failed', 'turn.limit', 'turn.persistence', 'transcript.partial', 'transcript.final'].includes(message.type)) return null;
    if (!message.turn_id) return message;
    if (!Number.isInteger(message.revision) || !Number.isInteger(message.sequence)) return null;
    let event = message;
    if (message.chunk_count !== undefined) {
      const { chunk_count: count, chunk_index: index, text } = message;
      if (!Number.isInteger(count) || count < 1 || count > 64 || !Number.isInteger(index) || index < 0 || index >= count || typeof text !== 'string' || text.length > 4000) return null;
      const key = `${message.turn_id}:${message.type}:${message.revision}`;
      for (const [k, v] of this.chunks) if (Date.now() - v.time > 10000) this.chunks.delete(k);
      if (!this.chunks.has(key)) this.chunks.set(key, { time: Date.now(), count, parts: new Map() });
      if (this.chunks.size > 64) this.chunks.delete(this.chunks.keys().next().value);
      const pending = this.chunks.get(key);
      if (!pending || pending.count !== count) return null;
      pending.parts.set(index, text);
      if (pending.parts.size !== count) return null;
      event = { ...message, text: Array.from({ length: count }, (_, i) => pending.parts.get(i)).join('') };
      this.chunks.delete(key);
    }
    const item = this.item(event.turn_id, event.sequence);
    if (event.type.startsWith('transcript.')) {
      if (event.revision <= item.textRevision || item.terminal) return null;
      item.textRevision = event.revision;
      item.text = event.text;
      if (event.type === 'transcript.final') { item.terminal = true; item.state = 'FINALIZED'; }
      else item.state = 'CAPTURING';
    }
    if (event.revision > item.liveRevision) {
      item.liveRevision = event.revision;
      if (event.type === 'turn.started' && !item.terminal) item.state = 'CAPTURING';
      if (event.type === 'turn.failed') { item.state = 'FAILED'; item.terminal = true; item.text = ''; }
      if (event.type === 'turn.limit' && !item.terminal) item.state = 'WAITING_FOR_FINAL_TRANSCRIPT';
      if (event.audio_status) item.audio = event.audio_status;
      if (event.transcript_status) item.saved = event.transcript_status;
      if (event.code) item.code = event.code;
    }
    return event;
  }
  history(row) {
    if (row.session_id !== this.sessionId) return;
    const item = this.item(row.id, row.sequence);
    if (row.revision < item.dbRevision) return;
    item.dbRevision = row.revision;
    item.db = row;
    if (terminal.has(row.state)) {
      item.terminal = true; item.state = row.state; item.text = row.transcript || ''; item.saved = 'SAVED';
      if (row.error_code) item.code = row.error_code;
    } else if (!item.terminal) item.state = row.state;
    // An older DB snapshot cannot undo a completed live upload.
    if (row.audio_status !== 'PENDING' || !item.audio) item.audio = row.audio_status;
  }
  list() { return [...this.turns.values()].sort((a, b) => a.sequence - b.sequence); }
}
