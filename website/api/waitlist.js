const unavailable = 'We couldn’t save your email right now. Please try again in a moment.';

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return res.status(405).json({ error: 'Please use the waitlist form.' });
  }
  // Browser submissions must originate from this deployment.
  const origin = req.headers.origin;
  if (origin) {
    try {
      if (new URL(origin).host !== req.headers.host) throw new Error('Origin mismatch');
    } catch {
      return res.status(403).json({ error: 'Please join from the Ride Saathi website.' });
    }
  }
  if (req.headers['content-type']?.split(';')[0].trim() !== 'application/json') {
    return res.status(415).json({ error: 'Please use the waitlist form.' });
  }
  let body;
  try {
    if (Number(req.headers['content-length']) > 2048) throw new Error('Too large');
    body = typeof req.body === 'string' ? JSON.parse(req.body) : req.body;
    if (!body || typeof body !== 'object' || Array.isArray(body) ||
        Buffer.byteLength(JSON.stringify(body)) > 2048) throw new Error('Invalid body');
  } catch {
    return res.status(400).json({ error: 'Please enter a valid email address.' });
  }
  if (body.website) {
    return res.status(400).json({ error: 'We couldn’t accept this submission.' });
  }
  const email = typeof body.email === 'string' ? body.email.trim().toLowerCase() : '';
  if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return res.status(400).json({ error: 'Please enter a valid email address.' });
  }
  if (body.consent !== true) {
    return res.status(400).json({ error: 'Please agree to receive waitlist emails.' });
  }
  const { RESEND_API_KEY: apiKey, RESEND_WAITLIST_SEGMENT_ID: segmentId } = process.env;
  if (!apiKey || !segmentId) return res.status(503).json({ error: unavailable });

  // One deadline covers every upstream operation. Never log addresses or provider bodies.
  const signal = AbortSignal.timeout(12000);
  const request = (path, method = 'GET', data) => fetch(`https://api.resend.com${path}`, {
    method,
    headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
    ...(data ? { body: JSON.stringify(data) } : {}),
    signal,
  });
  const requireSuccess = (response) => {
    if (!response.ok) throw new Error(`Resend status ${response.status}`);
  };

  try {
    const contactPath = `/contacts/${encodeURIComponent(email)}`;
    const existing = await request(contactPath);
    if (existing.status === 404) {
      const created = await request('/contacts', 'POST', {
        email, unsubscribed: false, segments: [{ id: segmentId }],
      });
      if (created.ok) return res.status(200).json({ success: true });
      // A simultaneous signup can create the same contact; verify it exists before continuing.
      if (created.status !== 409) requireSuccess(created);
      requireSuccess(await request(contactPath));
    } else {
      requireSuccess(existing);
    }
    // Existing contacts retain their unsubscribe preference. Adding segment membership is safe to retry.
    requireSuccess(await request(`${contactPath}/segments/${encodeURIComponent(segmentId)}`, 'POST'));
    return res.status(200).json({ success: true });
  } catch {
    return res.status(503).json({ error: unavailable });
  }
}
