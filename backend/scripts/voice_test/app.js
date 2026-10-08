import { TurnStore } from './state.mjs';
import { AgentStore } from './agent.mjs';
import { PlaybackState, RemoteAudio } from './playback.mjs';
let playbackState = null;
let agentStore = null, conversation = null;
const $ = (id) => document.getElementById(id);
const remoteAudio = new RemoteAudio($('assistant-audio'), (blocked) => { $('enable-audio').hidden = !blocked; });
const terminal = new Set(['ENDED', 'FAILED', 'EXPIRED']);
let paired = false, busy = false, call = null, stream = null, locationData = null;
let current = null, store = null, pollTimer = null, polling = false, sessionState = 'IDLE';
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
try { current = JSON.parse(sessionStorage.getItem('voice-test-session')); } catch { /* Fresh session. */ }
if (current?.id) { store = new TurnStore(current.id); $('session-id').textContent = current.id; }
function notice(text, error = false) { $('notice').textContent = text; $('notice').classList.toggle('error', error); }
function log(type, detail = '') {
  const row = document.createElement('div'); row.className = 'event';
  const time = document.createElement('time'); time.textContent = new Date().toLocaleTimeString();
  const value = document.createElement('div'); value.textContent = `${type}${detail ? ' · ' + detail : ''}`;
  row.append(time, value); $('timeline').prepend(row);
  while ($('timeline').children.length > 100) $('timeline').lastChild.remove();
}
function save() { if (current) sessionStorage.setItem('voice-test-session', JSON.stringify(current)); }
function controls() {
  $('start').disabled = !paired || busy || !!call || (!!current && !terminal.has(sessionState));
  $('rejoin').disabled = !paired || busy || !!call || !current?.key || terminal.has(sessionState);
  $('end').disabled = !paired || busy || !current?.id || terminal.has(sessionState);
  $('mute').disabled = !call || busy;
  $('refresh').disabled = !paired || !current?.id;
}
async function api(path, method = 'GET', body, headers = {}) {
  const response = await fetch(path, { method, headers: { 'Content-Type': 'application/json', ...headers },
    body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(30000) });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401) { paired = false; $('pair-panel').hidden = false; controls(); }
    const error = new Error(data.error?.message || (typeof data.detail === 'string' ? data.detail : 'Request failed'));
    error.data = data; error.status = response.status; throw error;
  }
  return data;
}
function handleError(error) { notice(error.message || 'Operation failed. Check the timeline and server.', true); log('error', error.data?.error?.code || error.name || 'Operation failed'); }
function selectSession(id) {
  if (!current) return;
  current.id = id; save();
  if (playbackState?.sessionId !== id) playbackState = new PlaybackState(id);
  if (agentStore?.sessionId !== id) { agentStore = new AgentStore(id); conversation = null; }
  if (store?.sessionId !== id) store = new TurnStore(id);
  $('session-id').textContent = id; controls();
  if (!pollTimer) pollTimer = setInterval(() => refresh().catch(handleError), 5000);
}
function render() {
  if (!store) return;
  const turns = store.list(); const last = turns.filter((turn) => turn.db?.speaker !== 'ASSISTANT').at(-1);
  if (!last) {
    $('turn-state').textContent = 'Waiting';
    $('transcript').textContent = 'Speak a short sentence, then pause.';
    $('transcript-hint').textContent = 'Pause when you finish to hear a reply.';
  }
  if (last) {
    $('turn-state').textContent = last.state || 'Waiting';
    $('transcript').textContent = last.text || (last.code ? `No final transcript: ${last.code}` : 'Listening…');
    $('transcript-hint').textContent = last.terminal ? 'The assistant can now respond.' : 'Listening…';
  }
  $('turns').replaceChildren();
  if (!turns.length) { const p = document.createElement('p'); p.className = 'empty'; p.textContent = 'No turns yet. If the microphone moves but no turns appear, verify VOICE_STT_ENABLED=true on the worker.'; $('turns').append(p); }
  for (const turn of turns.slice().reverse()) {
    const row = document.createElement('article'); row.className = 'turn';
    const title = document.createElement('div'); title.className = 'turn-title'; title.textContent = `${turn.db?.speaker === 'ASSISTANT' ? 'Assistant' : 'User'} turn ${turn.sequence} · ${turn.state || 'Pending'}`;
    const text = document.createElement('p'); text.textContent = turn.text || 'No transcript';
    const meta = document.createElement('div'); meta.className = 'meta';
    meta.textContent = `DB: ${turn.saved || (turn.db ? 'Snapshot saved' : 'Pending')} · Audio: ${turn.audio || 'PENDING'}${turn.db ? ` · ${(turn.db.audio_duration_ms / 1000).toFixed(2)}s · ${turn.db.language}` : ''}${turn.code ? ` · ${turn.code}` : ''}`;
    row.append(title, text, meta); $('turns').append(row);
  }
}
async function refresh() {
  if (!paired || !current?.id || polling) return;
  polling = true;
  const id = current.id;
  try {
    const status = await api(`/api/v1/voice/sessions/${id}`);
    if (current?.id !== id) return;
    if (sessionState !== status.status) log('session', status.status + (status.end_reason ? ` / ${status.end_reason}` : ''));
    sessionState = status.status; $('session-state').textContent = sessionState;
    let after = 0;
    do {
      const page = await api(`/api/v1/voice/sessions/${id}/turns?after_sequence=${after}&limit=100`);
      if (current?.id !== id) return;
      page.turns.forEach((row) => store.history(row));
      after = page.next_after_sequence;
    } while (after !== null);
    render();
    await refreshAgent(id);
    if (terminal.has(sessionState) && call) await leave();
  } finally { polling = false; controls(); }
}
$('pair-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    await api('/dev/pair', 'POST', { code: $('pair-code').value.trim() });
    $('pair-code').value = ''; paired = true; $('pair-panel').hidden = true;
    $('account').textContent = 'Connected'; notice('Connected. Choose your location, then tap Start talking.');
    log('browser paired'); controls();
    if (current?.id) { selectSession(current.id); await refresh(); }
  } catch (error) { handleError(error); }
});
$('locate').onclick = () => {
  if (!navigator.geolocation) return notice('Device location unavailable. Use a manual test location.', true);
  navigator.geolocation.getCurrentPosition((position) => {
    locationData = { latitude: position.coords.latitude, longitude: position.coords.longitude,
      accuracy_m: position.coords.accuracy, captured_at: new Date(position.timestamp).toISOString() };
    if (locationData.accuracy_m > 200) { locationData = null; return notice('GPS accuracy exceeds 200 m. Retry outdoors or enter a manual test location.', true); }
    $('location-status').textContent = `${locationData.latitude.toFixed(5)}, ${locationData.longitude.toFixed(5)} · ±${Math.round(locationData.accuracy_m)} m`;
    notice('Location ready. Tap Start talking.');
  }, () => notice('Location permission or GPS unavailable. Enter a manual test location below.', true), { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
};
$('manual').onclick = () => {
  const lat = $('latitude').value, lng = $('longitude').value;
  if (!lat || !lng || !Number.isFinite(+lat) || !Number.isFinite(+lng) || Math.abs(+lat) > 90 || Math.abs(+lng) > 180) return notice('Enter valid latitude and longitude.', true);
  locationData = { latitude: +lat, longitude: +lng, accuracy_m: 10, captured_at: new Date().toISOString(), manual: true };
  $('location-status').textContent = `Synthetic test location · ${lat}, ${lng}`; notice('Manual test location selected.');
};
async function credentials() {
  for (let attempt = 0; attempt < 4; attempt++) {
    try {
      return await api('/api/v1/voice/sessions', 'POST', current.body, { 'Idempotency-Key': current.key });
    } catch (error) {
      const id = error.data?.error?.details?.session_id;
      if (id) selectSession(id);
      // Retain the original location and key for every uncertain provisioning retry.
      if (error.status === 503 && id && attempt < 3) { log('provisioning', 'Waiting; retrying the same session'); await sleep(2000); continue; }
      throw error;
    }
  }
}
function participants() {
  if (!call || !current?.id) return;
  const expected = 'bot-' + current.id.replaceAll('-', '');
  $('bot-state').textContent = Object.values(call.participants()).some((p) => !p.local && p.user_id === expected) ? 'Joined' : 'Not present';
}
async function connect(retry) {
  if (!window.isSecureContext || !navigator.mediaDevices) return notice('Microphone access requires localhost or trusted HTTPS. See the phone setup guide.', true);
  if (!window.Daily) return notice('Daily SDK did not load. Check internet access and reload.', true);
  busy = true; controls();
  try {
    if (!retry) {
      if (!locationData) throw new Error('Choose a device or manual test location first.');
      const { manual, ...location } = locationData;
      if (manual) location.captured_at = new Date().toISOString();
      if (Date.now() - Date.parse(location.captured_at) > 120000) throw new Error('Location expired. Capture device location again.');
      // Ask for the microphone on this click, before provisioning starts.
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true }, video: false });
      await api('/dev/prepare', 'POST', { language: $('language').value, location });
      current = { key: crypto.randomUUID(), body: { location } }; save(); store = null;
      sessionState = 'CREATING'; $('session-state').textContent = sessionState;
      log('session.create', 'Test account prepared');
    } else stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true }, video: false });
    const result = await credentials(); selectSession(result.id);
    sessionState = result.status; $('session-state').textContent = result.status;
    call = window.Daily.createCallObject({ audioSource: stream.getAudioTracks()[0], videoSource: false, startVideoOff: true });
    const joinedCall = call;
    const updateAudio = () => {
      participants();
      const bot = Object.values(joinedCall.participants()).find((p) => p.user_id === 'bot-' + current?.id?.replaceAll('-', ''));
      const track = bot?.tracks?.audio?.persistentTrack || bot?.tracks?.audio?.track;
      remoteAudio.attach(track);
    };
    for (const name of ['participant-joined', 'participant-updated', 'participant-left', 'track-started', 'track-stopped']) call.on(name, updateAudio);
    call.on('joining-meeting', () => { $('transport-state').textContent = 'Joining'; });
    call.on('joined-meeting', () => { $('transport-state').textContent = 'Connected'; participants(); log('Daily connected'); });
    call.on('left-meeting', () => { $('transport-state').textContent = 'Disconnected'; $('bot-state').textContent = 'Not present'; log('Daily disconnected'); if (call === joinedCall) leave().catch(handleError); });
    call.on('local-audio-level', ({ audioLevel }) => { $('mic-level').style.width = `${Math.min(100, audioLevel * 200)}%`; });
    call.on('error', () => { notice('Daily connection error. End the session or retry joining.', true); log('Daily error'); });
    call.on('app-message', ({ data, fromId }) => {
      if (!call || !current?.id) return;
      const sender = Object.values(call.participants()).find((p) => p.session_id === fromId);
      if (sender?.user_id !== 'bot-' + current.id.replaceAll('-', '')) return;
      if (data?.type?.startsWith('assistant.')) {
        if (!playbackState?.accept(data, agentStore?.generation || 0)) return;
        $('assistant-playback').textContent = ({ 'assistant.started': 'Speaking… You can interrupt by talking.', 'assistant.completed': 'Your turn. Tell me what you need.', 'assistant.interrupted': 'Listening to you…', 'assistant.failed': 'Voice is unavailable for this reply. Read the message above.' })[data.type];
        log(data.type, data.code || '');
        refresh().catch(handleError);
        return;
      }
      if (data?.type?.startsWith('agent.') || data?.type === 'location.required') {
        const accepted = agentStore?.accept(data);
        if (accepted) { log(data.type); refreshAgent(current.id).catch(handleError); }
        return;
      }
      const event = store.accept(data);
      if (!event) return;
      if (event.type === 'turn.started' && conversation) { conversation.processing = true; $('uber-link').hidden = true; $('agent-actions').replaceChildren(); }
      if (event.type !== 'transcript.partial') log(event.type, [event.sequence ? `Turn ${event.sequence}` : '', event.code, event.audio_status, event.transcript_status].filter(Boolean).join(' · '));
      if (event.code && !event.turn_id) notice(event.code + ' — pause, then try again.', true);
      render();
    });
    await call.join({ url: result.transport.room_url, token: result.transport.token, userName: 'Voice Browser Test' });
    await call.setLocalAudio(true); await call.startLocalAudioLevelObserver();
    $('mic-state').textContent = 'On'; $('mute').textContent = 'Mute microphone';
    notice('Tell me where you want to go, then pause to hear my reply. Keep your volume on.');
    await refresh();
  } catch (error) {
    await leave();
    if (!current?.id && error.status && error.status < 500) {
      current = null; sessionState = 'IDLE'; sessionStorage.removeItem('voice-test-session');
      $('session-state').textContent = sessionState;
    }
    handleError(error);
  }
  finally { busy = false; controls(); }
}
$('enable-audio').onclick = () => remoteAudio.play();
async function leave() {
  remoteAudio.clear();
  $('assistant-playback').textContent = 'Replies will play here. Keep your volume on.';
  const old = call; call = null;
  stream?.getTracks().forEach((track) => track.stop()); stream = null;
  if (old) { try { await old.leave(); } catch {} try { await old.destroy(); } catch {} }
  $('mic-level').style.width = '0%'; $('mic-state').textContent = 'Off';
  $('transport-state').textContent = 'Disconnected'; $('bot-state').textContent = 'Not present'; controls();
}
$('start').onclick = () => connect(false);
$('rejoin').onclick = () => connect(true);
$('mute').onclick = async () => {
  try { const enabled = !call.localAudio(); await call.setLocalAudio(enabled); $('mute').textContent = enabled ? 'Mute microphone' : 'Unmute microphone'; $('mic-state').textContent = enabled ? 'On' : 'Muted'; }
  catch (error) { handleError(error); }
};
$('end').onclick = async () => {
  busy = true; controls();
  try { await api(`/api/v1/voice/sessions/${current.id}/end`, 'POST', {}); notice('Conversation ended. Saving your recording…'); }
  catch (error) { handleError(error); }
  finally { await leave(); busy = false; controls(); await refresh().catch(handleError); }
};
$('refresh').onclick = () => refresh().catch(handleError);
$('clear').onclick = () => $('timeline').replaceChildren();
window.addEventListener('pagehide', () => { stream?.getTracks().forEach((track) => track.stop()); });
notice(window.isSecureContext ? 'Ready. Pair this browser with the code from your server terminal.' : 'This LAN HTTP page cannot access the microphone. Restart with --https and trust the local CA on this device.', !window.isSecureContext);
controls();

async function refreshAgent(id) {
  try {
    const data = await api(`/api/v1/voice/sessions/${id}/conversation`);
    if (current?.id !== id || data.revision < (conversation?.revision || 0)) return;
    conversation = data;
    if (agentStore) { agentStore.generation = Math.max(agentStore.generation, data.generation); agentStore.revision = Math.max(agentStore.revision, data.revision); }
    $('agent-phase').textContent = data.processing ? 'Thinking…' : ({ AWAITING_DESTINATION: 'Listening', AWAITING_SELECTION: 'Choose a place', AWAITING_CONFIRMATION: 'Confirm destination', WAITING_FOR_LOCATION: 'Update location', HANDOFF_READY: 'Ready for Uber' })[data.phase] || 'Ready';
    let page = data, responses = [...data.responses];
    while (page.next_after_revision !== null) {
      page = await api(`/api/v1/voice/sessions/${id}/conversation?after_revision=${page.next_after_revision}`);
      if (current?.id !== id) return;
      responses.push(...page.responses);
    }
    const last = responses.at(-1);
    $('agent-text').textContent = last?.text || 'Tell me where you would like to go.';
    $('agent-actions').replaceChildren(); $('agent-credits').replaceChildren();
    const button = (text, action, place_ref = null) => {
      const b = document.createElement('button'); b.textContent = text; b.disabled = data.processing || terminal.has(sessionState);
      b.onclick = () => agentAction(action, place_ref).catch(handleError); $('agent-actions').append(b);
    };
    if (data.phase === 'AWAITING_SELECTION') for (const p of data.candidates) button(`${p.name} · ${p.formatted_address}`, 'SELECT_CANDIDATE', p.ref);
    if (data.phase === 'AWAITING_CONFIRMATION') { button('Yes, this destination', 'CONFIRM_DESTINATION'); button('No, change destination', 'REJECT_DESTINATION'); }
    button('Cancel request', 'CANCEL_REQUEST');
    for (const p of data.candidates) for (const credit of p.attributions || []) {
      const span = document.createElement('span'); span.textContent = credit.text + ' '; $('agent-credits').append(span);
    }
    $('refresh-gps').hidden = data.phase !== 'WAITING_FOR_LOCATION' || data.processing;
    const handoff = data.active_handoff;
    const valid = handoff && Date.parse(handoff.expires_at) > Date.now() && !data.processing;
    $('uber-link').hidden = !valid;
    if (valid) $('uber-link').href = handoff.web_url;
    else $('uber-link').removeAttribute('href');
  } catch (error) {
    if (error.data?.error?.code === 'AGENT_DISABLED') { $('agent-phase').textContent = 'Disabled'; return; }
    throw error;
  }
}
async function agentAction(action, place_ref) {
  if (!conversation || !current?.id) return;
  const id = current.id;
  await api(`/api/v1/voice/sessions/${id}/actions`, 'POST', { action, place_ref, expected_revision: conversation.revision }, { 'Idempotency-Key': crypto.randomUUID() });
  await refreshAgent(id);
}
$('refresh-gps').onclick = async () => {
  if (!current?.id) return;
  const id = current.id;
  try {
    const p = await new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }));
    await api(`/api/v1/voice/sessions/${id}/location`, 'PUT', { location: { latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy_m: p.coords.accuracy, captured_at: new Date(p.timestamp).toISOString() } });
    await refreshAgent(id);
  } catch (error) { handleError(error); }
};
$('uber-link').onclick = async (event) => {
  event.preventDefault();
  try {
    await refreshAgent(current.id);
    const handoff = conversation?.active_handoff;
    if (!handoff || Date.parse(handoff.expires_at) <= Date.now() || conversation.processing) {
      return notice('This handoff is no longer active. Please confirm your destination again.', true);
    }
    window.location.assign(handoff.web_url);
  } catch (error) { handleError(error); }
};
