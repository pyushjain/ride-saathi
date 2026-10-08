// Speech events have a separate revision clock from the agent's text response.
export class PlaybackState {
  constructor(sessionId) { this.sessionId = sessionId; this.generation = 0; this.sequence = 0; this.revision = 0; }
  accept(event, minimumGeneration = 0) {
    if (event?.version !== 1 || event.session_id !== this.sessionId || !['assistant.started', 'assistant.completed', 'assistant.interrupted', 'assistant.failed'].includes(event.type)) return false;
    if (![event.generation, event.sequence, event.revision].every(Number.isInteger)) return false;
    if (event.generation < Math.max(this.generation, minimumGeneration) || event.sequence < this.sequence) return false;
    if (event.sequence === this.sequence && event.revision <= this.revision) return false;
    this.generation = event.generation; this.sequence = event.sequence; this.revision = event.revision;
    return true;
  }
}

export class RemoteAudio {
  constructor(player, blocked, streamFactory = (track) => new MediaStream([track])) {
    this.player = player; this.blocked = blocked; this.streamFactory = streamFactory; this.epoch = 0;
  }
  async play() {
    const epoch = this.epoch;
    try { await this.player.play(); if (epoch === this.epoch) this.blocked(false); }
    catch { if (epoch === this.epoch) this.blocked(true); }
  }
  attach(track) {
    if (!track) { this.clear(); return; }
    if (this.player.srcObject?.getAudioTracks()[0] === track) return;
    this.epoch++;
    this.player.srcObject = this.streamFactory(track);
    this.play();
  }
  clear() {
    this.epoch++; this.player.pause(); this.player.srcObject = null; this.blocked(false);
  }
}
