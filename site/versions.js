async function refreshGestionPlusVersion() {
  try {
    const response = await fetch('https://api.github.com/repos/AliceSavry/PGI-Plus/releases/latest', {
      headers: { Accept: 'application/vnd.github+json' },
    });
    if (!response.ok) return;

    const release = await response.json();
    const version = /^v(\d+\.\d+\.\d+)$/.exec(release?.tag_name);
    const published = Date.parse(release?.published_at);
    if (!version || !Number.isFinite(published) || release.draft || release.prerelease) return;

    const date = new Intl.DateTimeFormat('fr-FR', {
      dateStyle: 'long',
      timeStyle: 'short',
      timeZone: 'Europe/Paris',
    }).format(published);

    for (const info of document.querySelectorAll('[data-gestion-plus]')) {
      info.querySelector('span').textContent = version[1];
      const time = info.querySelector('time');
      time.dateTime = new Date(published).toISOString();
      time.textContent = date;
    }
  } catch {
    // Conserver les informations inscrites dans la page si GitHub est indisponible.
  }
}

refreshGestionPlusVersion();
