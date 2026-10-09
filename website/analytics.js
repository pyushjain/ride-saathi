// Vercel serves this script after Web Analytics is enabled for the project.
if (!['localhost', '127.0.0.1', ''].includes(window.location.hostname)) {
  window.va = window.va || function () {
    (window.vaq = window.vaq || []).push(arguments);
  };
  // Do not record query strings or fragments, which may contain personal data.
  window.va('beforeSend', (event) => {
    const url = new URL(event.url);
    url.search = '';
    url.hash = '';
    return { ...event, url: url.toString() };
  });
  const script = document.createElement('script');
  script.defer = true;
  script.src = '/_vercel/insights/script.js';
  document.head.appendChild(script);
}
