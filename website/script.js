const menuButton = document.querySelector('.menu-toggle');
const navigation = document.querySelector('.main-nav');

menuButton?.addEventListener('click', () => {
  const isOpen = menuButton.getAttribute('aria-expanded') === 'true';
  menuButton.setAttribute('aria-expanded', String(!isOpen));
  menuButton.setAttribute('aria-label', isOpen ? 'Open menu' : 'Close menu');
  navigation?.classList.toggle('open', !isOpen);
});

navigation?.querySelectorAll('a').forEach((link) => {
  link.addEventListener('click', () => {
    menuButton?.setAttribute('aria-expanded', 'false');
    menuButton?.setAttribute('aria-label', 'Open menu');
    navigation.classList.remove('open');
  });
});

document.querySelector('#year').textContent = new Date().getFullYear();

const waitlistForm = document.querySelector('#waitlist-form');
waitlistForm?.addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = waitlistForm.querySelector('button[type="submit"]');
  if (button.disabled || !waitlistForm.reportValidity()) return;
  const status = document.querySelector('#waitlist-status');
  const email = document.querySelector('#waitlist-email');
  button.disabled = true;
  button.textContent = 'Joining…';
  waitlistForm.setAttribute('aria-busy', 'true');
  status.textContent = '';
  status.dataset.state = '';
  try {
    const response = await fetch('/api/waitlist', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: email.value.trim(),
        website: waitlistForm.elements.website.value,
        consent: true,
      }),
      signal: AbortSignal.timeout(20000),
    });
    const result = await response.json();
    if (!response.ok || result.success !== true) {
      throw new Error(result.error || 'We couldn’t save your email. Please try again.');
    }
    status.dataset.state = 'success';
    status.textContent = 'You’re on the list! We’ll be in touch.';
    waitlistForm.reset();
    button.textContent = 'You’re on the list ✓';
  } catch (error) {
    status.dataset.state = 'error';
    status.textContent = error.name === 'TimeoutError' || error instanceof TypeError || error instanceof SyntaxError
      ? 'We couldn’t connect right now. Please try again in a moment.'
      : error.message;
    button.textContent = 'Join the waitlist →';
  } finally {
    button.disabled = false;
    waitlistForm.removeAttribute('aria-busy');
  }
});
