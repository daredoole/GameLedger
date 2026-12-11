// GameLedger dashboard cards: now playing, this week and gamer card.
// Plain custom elements with no build step. They read the same websocket commands as the Games page,
// follow the dashboard's theme, and build every node with textContent (never innerHTML).

const PLATFORMS = [
  ["steam", "Steam", "#338ced"],
  ["xbox", "Xbox", "#0aac23"],
  ["psn", "PlayStation", "#7b61ff"],
  ["epic", "Epic Games", "#e24d8b"],
  ["nintendo", "Nintendo Switch", "#e67700"],
  ["gog", "GOG", "#00a3a3"],
  ["retro", "RetroAchievements", "#b8860b"],
  ["pc", "PC", "#8b8f98"],
];
const NAME = Object.fromEntries(PLATFORMS.map(([k, n]) => [k, n]));
const REFRESH_MS = 60000;
// Text in the dashboard's language: German, Spanish and French, English otherwise.
// Keys are the English text; {name} marks a value. tests/test_card_translations.py keeps them complete.
const TEXT = /* translations */ {
  "de": {
    "Title": "Titel",
    "Player (leave empty for the first)": "Spieler (leer lassen für den ersten)",
    "Days": "Tage",
    "just now": "gerade eben",
    "{n} min ago": "vor {n} Min.",
    "{n} h ago": "vor {n} Std.",
    "{n} days ago": "vor {n} Tagen",
    "Daily limit reached": "Tageslimit erreicht",
    "{time} left today": "heute noch {time}",
    "of {time}": "von {time}",
    "Play time used today": "Heute genutzte Spielzeit",
    "GameLedger isn't set up for this player.": "GameLedger ist für diesen Spieler nicht eingerichtet.",
    "Couldn't load GameLedger.": "GameLedger konnte nicht geladen werden.",
    "Nothing played yet.": "Noch nichts gespielt.",
    "Playing on {platform} · {time}": "Spielt auf {platform} · {time}",
    "Last played on {platform} · {ago}": "Zuletzt gespielt auf {platform} · {ago}",
    "Unknown game": "Unbekanntes Spiel",
    "this week": "diese Woche",
    "last {n} days": "letzte {n} Tage",
    "{label} on {platform}": "{label} auf {platform}",
    "Same as the period before": "Gleich wie im Zeitraum davor",
    "{time} vs the period before": "{time} gegenüber dem Zeitraum davor",
    "Play time per day, {label}": "Spielzeit pro Tag, {label}",
    "{n} days": "{n} Tage",
    "Player": "Spieler",
    "Level {n}": "Stufe {n}",
    "{played} of {games} games played": "{played} von {games} Spielen gespielt",
    "Today": "Heute",
    "Last 7 days": "Letzte 7 Tage",
    "Lifetime": "Insgesamt",
    "Achievements": "Erfolge",
    "Playing {game} on {platform}": "Spielt {game} auf {platform}",
    "a game": "ein Spiel",
    "GameLedger: now playing": "GameLedger: Läuft gerade",
    "What you're playing right now, or last played, with today's time left.": "Was du gerade spielst oder zuletzt gespielt hast, mit der heute verbleibenden Zeit.",
    "GameLedger: play time per day": "GameLedger: Spielzeit pro Tag",
    "Play time per day for the last 7, 14 or 30 days, by platform.": "Spielzeit pro Tag der letzten 7, 14 oder 30 Tage, nach Plattform.",
    "GameLedger: gamer card": "GameLedger: Spielerkarte",
    "Your profile, play time, achievements and today's limit at a glance.": "Dein Profil, deine Spielzeit, Erfolge und das heutige Limit auf einen Blick."
  },
  "es": {
    "Title": "Título",
    "Player (leave empty for the first)": "Jugador (déjalo vacío para el primero)",
    "Days": "Días",
    "just now": "justo ahora",
    "{n} min ago": "hace {n} min",
    "{n} h ago": "hace {n} h",
    "{n} days ago": "hace {n} días",
    "Daily limit reached": "Límite diario alcanzado",
    "{time} left today": "quedan {time} hoy",
    "of {time}": "de {time}",
    "Play time used today": "Tiempo de juego usado hoy",
    "GameLedger isn't set up for this player.": "GameLedger no está configurado para este jugador.",
    "Couldn't load GameLedger.": "No se pudo cargar GameLedger.",
    "Nothing played yet.": "Aún no has jugado a nada.",
    "Playing on {platform} · {time}": "Jugando en {platform} · {time}",
    "Last played on {platform} · {ago}": "Última partida en {platform} · {ago}",
    "Unknown game": "Juego desconocido",
    "this week": "esta semana",
    "last {n} days": "últimos {n} días",
    "{label} on {platform}": "{label} en {platform}",
    "Same as the period before": "Igual que el periodo anterior",
    "{time} vs the period before": "{time} frente al periodo anterior",
    "Play time per day, {label}": "Tiempo de juego por día, {label}",
    "{n} days": "{n} días",
    "Player": "Jugador",
    "Level {n}": "Nivel {n}",
    "{played} of {games} games played": "{played} de {games} juegos jugados",
    "Today": "Hoy",
    "Last 7 days": "Últimos 7 días",
    "Lifetime": "Total",
    "Achievements": "Logros",
    "Playing {game} on {platform}": "Jugando a {game} en {platform}",
    "a game": "un juego",
    "GameLedger: now playing": "GameLedger: jugando ahora",
    "What you're playing right now, or last played, with today's time left.": "Lo que juegas ahora o jugaste por última vez, con el tiempo que te queda hoy.",
    "GameLedger: play time per day": "GameLedger: tiempo de juego por día",
    "Play time per day for the last 7, 14 or 30 days, by platform.": "Tiempo de juego por día de los últimos 7, 14 o 30 días, por plataforma.",
    "GameLedger: gamer card": "GameLedger: tarjeta de jugador",
    "Your profile, play time, achievements and today's limit at a glance.": "Tu perfil, tiempo de juego, logros y el límite de hoy de un vistazo."
  },
  "fr": {
    "Title": "Titre",
    "Player (leave empty for the first)": "Joueur (laisser vide pour le premier)",
    "Days": "Jours",
    "just now": "à l’instant",
    "{n} min ago": "il y a {n} min",
    "{n} h ago": "il y a {n} h",
    "{n} days ago": "il y a {n} jours",
    "Daily limit reached": "Limite quotidienne atteinte",
    "{time} left today": "encore {time} aujourd’hui",
    "of {time}": "sur {time}",
    "Play time used today": "Temps de jeu utilisé aujourd’hui",
    "GameLedger isn't set up for this player.": "GameLedger n’est pas configuré pour ce joueur.",
    "Couldn't load GameLedger.": "Impossible de charger GameLedger.",
    "Nothing played yet.": "Rien joué pour l’instant.",
    "Playing on {platform} · {time}": "En jeu sur {platform} · {time}",
    "Last played on {platform} · {ago}": "Dernière partie sur {platform} · {ago}",
    "Unknown game": "Jeu inconnu",
    "this week": "cette semaine",
    "last {n} days": "{n} derniers jours",
    "{label} on {platform}": "{label} sur {platform}",
    "Same as the period before": "Comme la période précédente",
    "{time} vs the period before": "{time} par rapport à la période précédente",
    "Play time per day, {label}": "Temps de jeu par jour, {label}",
    "{n} days": "{n} jours",
    "Player": "Joueur",
    "Level {n}": "Niveau {n}",
    "{played} of {games} games played": "{played} jeux joués sur {games}",
    "Today": "Aujourd’hui",
    "Last 7 days": "7 derniers jours",
    "Lifetime": "Au total",
    "Achievements": "Succès",
    "Playing {game} on {platform}": "Joue à {game} sur {platform}",
    "a game": "un jeu",
    "GameLedger: now playing": "GameLedger : en cours",
    "What you're playing right now, or last played, with today's time left.": "Ce que vous jouez en ce moment, ou la dernière partie, avec le temps restant aujourd’hui.",
    "GameLedger: play time per day": "GameLedger : temps de jeu par jour",
    "Play time per day for the last 7, 14 or 30 days, by platform.": "Temps de jeu par jour sur les 7, 14 ou 30 derniers jours, par plateforme.",
    "GameLedger: gamer card": "GameLedger : carte de joueur",
    "Your profile, play time, achievements and today's limit at a glance.": "Votre profil, votre temps de jeu, vos succès et la limite du jour en un coup d’œil."
  }
} /* end translations */;
let LANG = String(document.documentElement.lang || "en");
function t(key, vars = {}) {
  const text = (TEXT[LANG.split("-")[0]] || {})[key] || key;
  return text.replace(/\{(\w+)\}/g, (_, k) => vars[k]);
}
const fmtInt = (n) => Math.round(n).toLocaleString(LANG);
const LABELS = { title: "Title", entry_id: "Player (leave empty for the first)", days: "Days" };

/** Images may come from https, Home Assistant itself or an inline image. */
const safeUrl = (u) => typeof u === "string" && /^(https:\/\/|\/(?!\/)|data:image\/)/.test(u);

function h(tag, props, ...kids) {
  const el = tag.startsWith("svg:")
    ? document.createElementNS("http://www.w3.org/2000/svg", tag.slice(4))
    : document.createElement(tag);
  for (const [k, v] of Object.entries(props)) el.setAttribute(k, v === true ? "" : String(v));
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
}

/** 0 min, 45 min, 2 h, 2 h 5 min. */
function duration(minutes) {
  const total = Math.max(0, Math.round(minutes));
  if (total < 60) return `${total} min`;
  const hrs = Math.floor(total / 60);
  const rest = total % 60;
  return rest ? `${hrs} h ${rest} min` : `${hrs} h`;
}

/** 45m, 2h, 2h 5m: for the small stat tiles. */
function short(minutes) {
  const total = Math.max(0, Math.round(minutes));
  const hrs = Math.floor(total / 60);
  if (!hrs) return `${total}m`;
  if (hrs >= 100) return `${fmtInt(total / 60)}h`;
  return total % 60 ? `${hrs}h ${total % 60}m` : `${hrs}h`;
}

/** The last n local days ending today, oldest first, stepping from the same time of day so DST never skips one. */
function lastDays(n, summary) {
  return Array.from({ length: n }, (_, i) => dayKey(summary.now - (n - 1 - i) * 86400, summary.tz));
}

/** "just now", "5 min ago", "3 h ago", "2 days ago". */
function ago(seconds) {
  const s = Math.max(0, seconds);
  if (s < 90) return t("just now");
  if (s < 5400) return t("{n} min ago", { n: Math.round(s / 60) });
  if (s < 129600) return t("{n} h ago", { n: Math.round(s / 3600) });
  return t("{n} days ago", { n: Math.round(s / 86400) });
}


/** The local calendar day of an epoch second in a time zone, as YYYY-MM-DD. */
function dayKey(ts, tz) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    new Date(ts * 1000),
  );
}

function cover(game, platform) {
  const url = [...(game.cover || []), ...(game.hero || [])].find(safeUrl);
  const tile = h("div", { class: `cover ${platform}`, "aria-hidden": "true" });
  if (url) {
    const image = h("img", { src: url, alt: "", loading: "lazy", decoding: "async" });
    image.addEventListener("error", () => image.remove());
    tile.append(image);
  }
  tile.append(h("span", {}, String(game.name || "").trim().charAt(0).toUpperCase() || "?"));
  return tile;
}

function meter(st) {
  if (!st || !st.limit) return null;
  const used = Math.min(1, st.today / st.limit);
  const label = st.over_limit ? t("Daily limit reached") : t("{time} left today", { time: duration(st.remaining) });
  return h(
    "div",
    { class: `meter${st.over_limit ? " over" : ""}` },
    h("div", { class: "meter-text" }, h("span", {}, label), h("span", { class: "dim" }, t("of {time}", { time: duration(st.limit) }))),
    h(
      "div",
      {
        class: "track",
        role: "progressbar",
        "aria-label": t("Play time used today"),
        "aria-valuemin": 0,
        "aria-valuemax": st.limit,
        "aria-valuenow": Math.round(st.today),
      },
      h("div", { class: "fill", style: `width:${(used * 100).toFixed(1)}%` }),
    ),
  );
}

const STYLE = `
:host{display:block}
ha-card{padding:16px;color:var(--primary-text-color);overflow:hidden;position:relative}
.title{font-size:var(--ha-card-header-font-size,20px);font-weight:500;margin:0 0 12px;line-height:1.3}
.dim{color:var(--secondary-text-color)}
.empty{color:var(--secondary-text-color);padding:8px 0}
.row{display:flex;gap:14px;align-items:center;min-width:0}
.cover{position:relative;flex:none;width:64px;height:86px;border-radius:10px;overflow:hidden;display:grid;place-items:center;
  background:var(--gl-color,var(--secondary-background-color));color:#fff;font-weight:700;font-size:26px}
.cover img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.cover.steam{--gl-color:#338ced}.cover.xbox{--gl-color:#0aac23}.cover.psn{--gl-color:#7b61ff}.cover.epic{--gl-color:#e24d8b}.cover.nintendo{--gl-color:#e67700}.cover.gog{--gl-color:#00a3a3}.cover.retro{--gl-color:#b8860b}.cover.pc{--gl-color:#8b8f98}
.game{font-size:18px;font-weight:600;line-height:1.25;overflow-wrap:anywhere}
.status{display:flex;align-items:center;gap:6px;margin-top:4px;color:var(--secondary-text-color);font-size:14px}
.live{width:8px;height:8px;border-radius:50%;background:var(--success-color,#43a047);flex:none;animation:pulse 2s ease-in-out infinite}
@keyframes pulse{50%{opacity:.35}}
.meter{margin-top:14px}
.meter-text{display:flex;justify-content:space-between;gap:8px;font-size:13px;margin-bottom:6px}
.track{height:8px;border-radius:4px;background:var(--divider-color,rgba(127,127,127,.25));overflow:hidden}
.fill{height:100%;border-radius:4px;background:var(--primary-color)}
.over .fill{background:var(--error-color,#db4437)}
.head{display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap}
.big{font-size:26px;font-weight:600;letter-spacing:-.01em}
.delta{font-size:13px}
.chart{position:relative;margin-top:10px}
.chart svg{display:block;width:100%;height:auto;overflow:visible}
.chart .axis{font-size:11px;fill:var(--secondary-text-color)}
.chart .base{stroke:var(--divider-color,rgba(127,127,127,.4));stroke-width:1}
.chart .hit{fill:transparent;cursor:default;outline:none}
.chart .hit:focus-visible{stroke:var(--primary-color);stroke-width:2}
.tip{position:absolute;top:50%;z-index:1;pointer-events:none;white-space:nowrap;padding:8px 10px;border-radius:8px;font-size:12px;line-height:1.5;
  background:var(--card-background-color,#fff);color:var(--primary-text-color);box-shadow:0 4px 16px rgba(0,0,0,.28);
  border:1px solid var(--divider-color,rgba(127,127,127,.3));transform:translate(14px,-50%)}
.tip.left{transform:translate(calc(-100% - 14px),-50%)}
.tip b{display:block;margin-bottom:2px}
.tip div{display:flex;align-items:center;gap:6px}
.tip span:last-child{margin-left:auto;padding-left:10px}
.key{width:10px;height:10px;border-radius:3px;flex:none}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:10px;font-size:12px;color:var(--secondary-text-color)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.avatar{width:56px;height:56px;border-radius:50%;flex:none;object-fit:cover;background:var(--secondary-background-color)}
.name{font-size:20px;font-weight:600;overflow-wrap:anywhere}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:2px 8px;border-radius:999px;font-size:12px;
  background:var(--secondary-background-color,rgba(127,127,127,.12));color:var(--secondary-text-color)}
.chip i{width:8px;height:8px;border-radius:50%}
ha-card{container-type:inline-size}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-top:16px}
@container (min-width:440px){.stats{grid-template-columns:repeat(4,1fr)}}
.stat{padding:10px 12px;border-radius:12px;background:var(--secondary-background-color,rgba(127,127,127,.1));min-width:0}
.stat b{display:block;font-size:20px;font-weight:600;line-height:1.2;white-space:nowrap}
.sub{font-size:13px;margin-top:4px}
.stat span{font-size:12px;color:var(--secondary-text-color)}
.now{margin-top:14px;font-size:14px;display:flex;align-items:center;gap:6px}
@media (prefers-reduced-motion:reduce){.live{animation:none}}
`;

class LedgerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._seq = 0;
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "entry_id", selector: { config_entry: { integration: "game_ledger" } } },
      ],
      computeLabel: (s) => t(LABELS[s.name]),
    };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") throw new Error("Invalid configuration");
    if ("entry_id" in config && (typeof config.entry_id !== "string" || !config.entry_id)) {
      throw new Error("entry_id must be a GameLedger player");
    }
    this._config = { ...config };
    if (this._seq) this._load();
    else this._kick();
  }

  set hass(hass) {
    this._hass = hass;
    LANG = String((hass.locale && hass.locale.language) || hass.language || LANG);
    this._kick();
  }

  connectedCallback() {
    this._timer = setInterval(() => this._load(), REFRESH_MS);
    this._kick();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 3;
  }

  /** Start once everything is in place: configured, given hass and on the page. */
  _kick() {
    if (!this._seq && this._config && this._hass && this.isConnected) this._load();
  }

  _ws(type, extra) {
    const id = this._config.entry_id;
    return this._hass.callWS({ type: `game_ledger/${type}`, ...(id ? { entry_id: id } : {}), ...extra });
  }

  async _load() {
    const seq = ++this._seq;
    let body;
    try {
      body = this.render(await this.fetch());
    } catch (err) {
      body = h(
        "div",
        { class: "empty" },
        err && err.code === "not_loaded" ? t("GameLedger isn't set up for this player.") : t("Couldn't load GameLedger."),
      );
    }
    if (seq !== this._seq) return; // a newer load (new settings) has started
    const title = this._config.title;
    this.shadowRoot.replaceChildren(
      h("style", {}, STYLE),
      h("ha-card", {}, title ? h("h1", { class: "title" }, title) : null, body),
    );
  }
}

class NowPlayingCard extends LedgerCard {
  async fetch() {
    const [summary, games] = await Promise.all([this._ws("summary"), this._ws("games")]);
    return { summary, games };
  }

  render({ summary, games }) {
    const live = summary.live[0];
    const shown = live || summary.last;
    if (!shown) return h("div", { class: "empty" }, t("Nothing played yet."));
    const game = games.find((g) => g.platform === shown.platform && g.id === shown.game_id);
    const status = live
      ? h(
          "div",
          { class: "status" },
          h("i", { class: "live", "aria-hidden": "true" }),
          t("Playing on {platform} · {time}", { platform: NAME[live.platform], time: duration((summary.now - live.start) / 60) }),
        )
      : h("div", { class: "status" }, t("Last played on {platform} · {ago}", { platform: NAME[shown.platform], ago: ago(summary.now - shown.last_played) }));
    return h(
      "div",
      {},
      h(
        "div",
        { class: "row" },
        cover(game || { name: shown.name }, shown.platform),
        h("div", {}, h("div", { class: "game" }, shown.name || t("Unknown game")), status),
      ),
      meter(summary.screen_time),
    );
  }
}

const W = 320;
const H = 120;
const PAD = 18;

class WeekCard extends LedgerCard {
  static getStubConfig() {
    return { days: 7 };
  }

  static getConfigForm() {
    const form = super.getConfigForm();
    form.schema.push({
      name: "days",
      selector: {
        select: {
          mode: "dropdown",
          options: [
            { value: "7", label: t("{n} days", { n: 7 }) },
            { value: "14", label: t("{n} days", { n: 14 }) },
            { value: "30", label: t("{n} days", { n: 30 }) },
          ],
        },
      },
    });
    return form;
  }

  setConfig(config) {
    const days = Number((config && config.days) ?? 7);
    if (![7, 14, 30].includes(days)) throw new Error("days must be 7, 14 or 30");
    this._days = days;
    super.setConfig(config);
  }

  async fetch() {
    const [summary, daily] = await Promise.all([this._ws("summary"), this._ws("daily", { days: this._days * 2 })]);
    return { summary, daily };
  }

  render({ summary, daily }) {
    const n = this._days;
    const keys = lastDays(n * 2, summary);
    const per = new Map(keys.map((k) => [k, Object.fromEntries(PLATFORMS.map(([p]) => [p, 0]))]));
    for (const r of daily) if (!r.est && per.has(r.day) && r.platform in per.get(r.day)) per.get(r.day)[r.platform] += r.minutes;
    const sum = (k) => PLATFORMS.reduce((t, [p]) => t + per.get(k)[p], 0);
    const shown = keys.slice(n);
    const total = shown.reduce((t, k) => t + sum(k), 0);
    const before = keys.slice(0, n).reduce((t, k) => t + sum(k), 0);
    const used = PLATFORMS.filter(([p]) => shown.some((k) => per.get(k)[p] > 0));
    const period = n === 7 ? t("this week") : t("last {n} days", { n });
    const label = used.length === 1 ? t("{label} on {platform}", { label: period, platform: used[0][1] }) : period;
    const diff = total - before;
    const delta =
      before > 0 || total > 0
        ? h(
            "span",
            { class: "delta dim" },
            Math.abs(diff) < 1 ? t("Same as the period before") : `${diff > 0 ? "▲" : "▼"} ${t("{time} vs the period before", { time: duration(Math.abs(diff)) })}`,
          )
        : null;

    const max = Math.max(60, ...shown.map(sum));
    const slot = (W - 2) / n;
    const bw = Math.max(4, Math.min(28, slot * 0.62));
    const tip = h("div", { class: "tip", hidden: true, role: "tooltip" });
    const svg = h("svg:svg", { viewBox: `0 0 ${W} ${H + PAD}`, role: "group", "aria-label": t("Play time per day, {label}", { label }) });
    svg.append(h("svg:line", { class: "base", x1: 0, x2: W, y1: H + 0.5, y2: H + 0.5 }));
    const every = n === 7 ? 1 : n === 14 ? 2 : 5;
    shown.forEach((k, i) => {
      const cx = 1 + slot * i + slot / 2;
      const x = cx - bw / 2;
      let y = H;
      const parts = used.filter(([p]) => per.get(k)[p] > 0);
      parts.forEach(([p, , color], j) => {
        const bottom = j ? y - 2 : y; // a 2px surface gap between stacked segments
        const segH = Math.max(1, (per.get(k)[p] / max) * (H - 4) - (j ? 2 : 0));
        const top = bottom - segH;
        // Only the top of the stack is rounded; the bottom stays square on the baseline.
        const r = j === parts.length - 1 ? Math.min(4, segH, bw / 2) : 0;
        const cap = r ? `V${top + r}q0,-${r} ${r},-${r}h${bw - 2 * r}q${r},0 ${r},${r}` : `V${top}h${bw}`;
        svg.append(h("svg:path", { fill: color, d: `M${x},${bottom}${cap}V${bottom}Z` }));
        y = top;
      });
      const date = new Date(`${k}T12:00:00`);
      const day = date.toLocaleDateString(LANG, { weekday: "short" });
      const long = date.toLocaleDateString(LANG, { weekday: "short", month: "short", day: "numeric" });
      if (i % every === 0 || i === n - 1) {
        svg.append(
          h("svg:text", { class: "axis", x: cx, y: H + 14, "text-anchor": "middle" }, n === 7 ? day : String(date.getDate())),
        );
      }
      const breakdown = parts.map(([p, name]) => `${name} ${duration(per.get(k)[p])}`).join(", ");
      const hit = h("svg:rect", {
        class: "hit",
        x: cx - slot / 2,
        y: 0,
        width: slot,
        height: H,
        tabindex: 0,
        role: "img",
        "aria-label": `${long}: ${duration(sum(k))}${breakdown ? ` (${breakdown})` : ""}`,
      });
      const show = () => {
        tip.replaceChildren(
          h("b", {}, `${long} · ${duration(sum(k))}`),
          ...parts.map(([p, name, color]) =>
            h("div", {}, h("i", { class: "key", style: `background:${color}` }), h("span", {}, name), h("span", {}, duration(per.get(k)[p]))),
          ),
        );
        // Beside the bar, on the side with room, so it never covers the bar or leaves the card.
        tip.style.left = `${(cx / W) * 100}%`;
        tip.classList.toggle("left", cx > W / 2);
        tip.hidden = false;
      };
      const hide = () => {
        tip.hidden = true;
      };
      for (const [ev, fn] of [
        ["mouseenter", show],
        ["focus", show],
        ["mouseleave", hide],
        ["blur", hide],
      ])
        hit.addEventListener(ev, fn);
      svg.append(hit);
    });

    const table = h(
      "table",
      { class: "sr" },
      h("caption", {}, t("Play time per day, {label}", { label })),
      ...shown.map((k) => h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, duration(sum(k))))),
    );
    return h(
      "div",
      {},
      h(
        "div",
        { class: "head" },
        h("div", {}, h("span", { class: "big" }, duration(total)), " ", h("span", { class: "dim" }, label)),
        delta,
      ),
      h("div", { class: "chart" }, svg, tip),
      used.length > 1 // one platform is named in the heading instead
        ? h(
            "div",
            { class: "legend" },
            used.map(([, name, color]) => h("span", {}, h("i", { class: "key", style: `background:${color}` }), name)),
          )
        : null,
      table,
    );
  }
}

class GamerCard extends LedgerCard {
  getCardSize() {
    return 4;
  }

  async fetch() {
    const [summary, daily] = await Promise.all([this._ws("summary"), this._ws("daily", { days: 7 })]);
    return { summary, daily };
  }

  render({ summary, daily }) {
    const profiles = PLATFORMS.map(([p]) => summary.profiles[p]).filter(Boolean);
    const me = profiles.find((p) => safeUrl(p.avatar_url)) || profiles[0];
    // With one player the entry title is just "GameLedger": use the gaming profile's name instead.
    const player = summary.players.length > 1 && summary.players.find((p) => p.entry_id === summary.player);
    const name = (player && player.name) || (me && me.name) || t("Player");
    const avatar =
      me && safeUrl(me.avatar_url) ? h("img", { class: "avatar", src: me.avatar_url, alt: "" }) : h("div", { class: "avatar" });
    if (avatar.tagName === "IMG") avatar.addEventListener("error", () => avatar.replaceWith(h("div", { class: "avatar" })));
    const chips = PLATFORMS.filter(([p]) => summary.configured[p]).map(([p, label, color]) => {
      const score = summary.profiles[p] && summary.profiles[p].score;
      const extra = score ? (p === "xbox" ? ` · ${fmtInt(score)} G` : p === "psn" ? ` · ${t("Level {n}", { n: fmtInt(score) })}` : "") : "";
      return h("span", { class: "chip" }, h("i", { style: `background:${color}` }), label + extra);
    });
    const today = summary.screen_time ? summary.screen_time.today : 0;
    const days = new Set(lastDays(7, summary));
    const week = daily.filter((r) => !r.est && days.has(r.day)).reduce((t, r) => t + r.minutes, 0);
    const tot = summary.totals;
    const stat = (value, label) => h("div", { class: "stat" }, h("b", {}, value), h("span", {}, label));
    const live = summary.live[0];
    return h(
      "div",
      {},
      h(
        "div",
        { class: "row" },
        avatar,
        h(
          "div",
          {},
          h("div", { class: "name" }, name),
          h("div", { class: "sub dim" }, t("{played} of {games} games played", { played: fmtInt(tot.played), games: fmtInt(tot.games) })),
          h("div", { class: "chips" }, chips),
        ),
      ),
      h(
        "div",
        { class: "stats" },
        stat(short(today), t("Today")),
        stat(short(week), t("Last 7 days")),
        stat(short(tot.minutes), t("Lifetime")),
        stat(fmtInt(tot.achievements), t("Achievements")),
      ),
      live
        ? h(
            "div",
            { class: "now" },
            h("i", { class: "live", "aria-hidden": "true" }),
            t("Playing {game} on {platform}", { game: live.name || t("a game"), platform: NAME[live.platform] }),
          )
        : null,
      meter(summary.screen_time),
    );
  }
}

const CARDS = [
  ["game-ledger-now-playing-card", NowPlayingCard, "GameLedger: now playing", "What you're playing right now, or last played, with today's time left."],
  ["game-ledger-week-card", WeekCard, "GameLedger: play time per day", "Play time per day for the last 7, 14 or 30 days, by platform."],
  ["game-ledger-gamer-card", GamerCard, "GameLedger: gamer card", "Your profile, play time, achievements and today's limit at a glance."],
];
window.customCards = window.customCards || [];
for (const [tag, cls, name, description] of CARDS) {
  if (customElements.get(tag)) continue;
  customElements.define(tag, cls);
  window.customCards.push({ type: tag, name: t(name), description: t(description), preview: true, documentationURL: "https://github.com/daredoole/GameLedger#dashboard-cards" });
}
