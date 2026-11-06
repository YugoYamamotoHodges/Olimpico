const r = await fetch('https://en.wikipedia.org/w/api.php?action=query&list=categorymembers&cmtitle=Category:Premier_League_players&cmlimit=5&format=json', { headers: { 'User-Agent': 'OlimpicoProbe/1.0 (playolimpico.com)' } });
console.log(r.status, (await r.text()).slice(0, 400));
