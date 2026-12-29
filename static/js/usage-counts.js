/* Counts feature use without cookies: no search text, no page address, no record of which summary was read. */
(function () {
  'use strict';
  const key = document.currentScript.dataset.key;
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
  if (!key || local || navigator.globalPrivacyControl === true || navigator.doNotTrack === '1') return;

  const SETTLED_MS = 1500;
  // Lives in memory only, so it is gone when the page is reloaded or closed.
  let visit = '';
  let searched = false;
  let timer;

  function countUse(event, props) {
    try {
      visit = visit || crypto.randomUUID();
      fetch('https://us.i.posthog.com/i/v0/e/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        keepalive: true,
        body: JSON.stringify({
          api_key: key,
          event,
          distinct_id: visit,
          properties: {
            ...props,
            // readoutkorea reports to the same PostHog project; its dashboard leaves this value out.
            app: 'readoutrussia',
            section: '/' + location.pathname.split('/')[1],
            $process_person_profile: false,
            $geoip_disable: true,
          },
        }),
      }).catch(() => {});
    } catch {
      // Counting must never break the page.
    }
  }

  document.addEventListener('input', (e) => {
    if (!(e.target instanceof HTMLInputElement) || e.target.type !== 'search') return;
    clearTimeout(timer);
    if (searched || e.target.value.trim().length < 2) return;
    timer = setTimeout(() => {
      searched = true;
      countUse('search_used', {});
    }, SETTLED_MS);
  });

  function onClick(e) {
    if (e.button > 1 || !(e.target instanceof Element)) return;
    if (e.target.closest('.readout-tab[data-tab="transcript"][aria-selected="false"]')) {
      countUse('transcript_opened', {});
      return;
    }
    const link = e.target.closest('a[href]');
    if (!link || link.closest('.site-footer') || !/^https?:$/.test(link.protocol)) return;
    if (link.host !== location.host) countUse('source_opened', { site: link.hostname });
    else if (link.pathname.startsWith('/t/') && link.pathname !== location.pathname) countUse('transcript_opened', {});
  }
  // Capture phase: the tab button marks itself selected before a bubbling listener would run.
  document.addEventListener('click', onClick, true);
  document.addEventListener('auxclick', onClick, true);
})();
