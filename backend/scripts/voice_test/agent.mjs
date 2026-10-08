// Agent responses have their own revisions; STT turn revisions are unrelated.
export class AgentStore {
  constructor(sessionId) { this.sessionId = sessionId; this.generation = 0; this.revision = 0; this.chunks = new Map(); this.response = null; }
  accept(message) {
    if (message?.version !== 1 || message.session_id !== this.sessionId) return null;
    if (!Number.isInteger(message.generation) || message.generation < this.generation) return null;
    if (message.generation > this.generation) { this.generation = message.generation; this.chunks.clear(); }
    if (message.type !== 'agent.response') return message;
    if (message.revision < this.revision || typeof message.text !== 'string') return null;
    const count = message.chunk_count, index = message.chunk_index;
    if (!Number.isInteger(count) || count < 1 || count > 64 || !Number.isInteger(index) || index < 0 || index >= count || message.text.length > 4000) return null;
    const key = message.turn_id;
    if (!this.chunks.has(key)) this.chunks.set(key, { count, parts: new Map() });
    if (this.chunks.size > 8) this.chunks.delete(this.chunks.keys().next().value);
    const chunk = this.chunks.get(key);
    if (!chunk || chunk.count !== count) return null;
    chunk.parts.set(index, message.text);
    if (chunk.parts.size !== count) return null;
    this.chunks.delete(key);
    try {
      const response = JSON.parse(Array.from({ length: count }, (_, i) => chunk.parts.get(i)).join(''));
      if (response.id !== key || response.revision !== message.revision || response.generation !== message.generation) return null;
      if (this.response?.id === response.id) return null;
      this.response = response; this.revision = response.revision;
      return response;
    } catch { return null; }
  }
}
