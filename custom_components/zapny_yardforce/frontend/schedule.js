// Mowing schedule as a sidebar panel and a dashboard card. Plain web components, no build.

const DOMAIN = "zapny_yardforce";
const DOCUMENTATION = "https://github.com/zapny-ha/zapny-yardforce";

const TEXTS = {
  en: {
    title: "Mowing schedule",
    enabled: "Run the schedule",
    enabledHint: "Home Assistant starts the mower and sends it back at the end.",
    next: "Next start",
    nothing: "nothing planned",
    last: "Last scheduled start",
    started: "started",
    already_mowing: "the mower was already mowing",
    mower_error: "skipped, the mower reported a problem",
    no_contact: "skipped, the mower could not be started within 5 minutes",
    outcomeRain: "skipped because of rain",
    skipped: "skipped as you asked",
    outlook: {
      ready: "It will start on time.",
      raining: "It is raining. The start will wait if it is still wet.",
      drying: "The grass will be dry later, so it will start at",
      too_wet: "It will be left out, the grass will not be dry in time.",
      mower_error: "The mower reports a problem and will not start until it is solved.",
      no_contact: "The mower cannot be reached now.",
    },
    waiting: "Waiting since",
    waitingOutlook: {
      ready: "The mower is about to start.",
      raining: "It is raining.",
      drying: "The grass is drying. Mowing will start at",
      too_wet: "The grass will not be dry in time.",
      mower_error: "The mower reports a problem.",
      no_contact: "The mower cannot be reached.",
    },
    rain: { dry: "Dry", raining: "Raining", drying: "Grass will be dry:" },
    rainUnknown: "Rain is not being watched",
    unavailable: "unavailable",
    skip: "Skip it",
    skipping: "Will be skipped",
    unskip: "Do not skip",
    addShort: "+ time",
    copyShort: "To all days",
    add: "Add time",
    remove: "Remove",
    copy: "Copy to all days",
    free: "No mowing",
    from: "From",
    to: "To",
    save: "Save",
    discard: "Discard changes",
    saved: "Saved",
    invalid: "Every time must end after it starts.",
    failed: "Saving failed",
    loadFailed: "The schedule could not be loaded",
    loading: "Loading the schedule",
    noMower:
      "No mower is connected. Add one in Settings, Devices & services, or check that it is loaded there.",
    help: "Documentation",
    cardDescription: "Shows and edits when Home Assistant starts the mower.",
    ownTitle: "The mower has its own schedule too",
    ownText:
      "The mower follows it while this schedule is off. Once you turn this one on, Home Assistant writes its own times into the mower every day. Turning it off puts these back.",
  },
  sk: {
    title: "Rozvrh kosenia",
    enabled: "Kosiť podľa rozvrhu",
    enabledHint: "Home Assistant kosačku spustí a na konci pošle späť.",
    next: "Najbližší štart",
    nothing: "nič nie je naplánované",
    last: "Posledný plánovaný štart",
    started: "kosačka sa spustila",
    already_mowing: "kosačka už kosila",
    mower_error: "vynechaný, kosačka hlásila problém",
    no_contact: "vynechaný, kosačku sa nepodarilo spustiť do 5 minút",
    outcomeRain: "vynechaný pre dážď",
    skipped: "vynechaný na želanie",
    outlook: {
      ready: "Spustí sa načas.",
      raining: "Práve prší. Ak bude ešte mokro, štart počká.",
      drying: "Tráva uschne neskôr, preto sa spustí o",
      too_wet: "Vynechá sa, tráva neuschne včas.",
      mower_error: "Kosačka hlási problém. Kým sa neodstráni, nespustí sa.",
      no_contact: "Kosačka je teraz nedostupná.",
    },
    waiting: "Čaká sa od",
    waitingOutlook: {
      ready: "Kosačka sa práve spúšťa.",
      raining: "Prší.",
      drying: "Tráva schne. Kosenie sa začne o",
      too_wet: "Tráva neuschne včas.",
      mower_error: "Kosačka hlási problém.",
      no_contact: "Kosačka je nedostupná.",
    },
    rain: { dry: "Sucho", raining: "Prší", drying: "Tráva uschne:" },
    rainUnknown: "Dážď sa teraz nesleduje",
    unavailable: "nedostupné",
    skip: "Vynechať",
    skipping: "Vynechá sa",
    unskip: "Nevynechať",
    addShort: "+ čas",
    copyShort: "Na všetky dni",
    add: "Pridať čas",
    remove: "Odstrániť",
    copy: "Kopírovať na všetky dni",
    free: "Nekosí sa",
    from: "Od",
    to: "Do",
    save: "Uložiť",
    discard: "Zahodiť zmeny",
    saved: "Uložené",
    invalid: "Každý čas musí končiť neskôr, ako začína.",
    failed: "Uloženie zlyhalo",
    loadFailed: "Rozvrh sa nepodarilo načítať",
    loading: "Načítava sa rozvrh",
    noMower:
      "Nie je pripojená žiadna kosačka. Pridajte ju v časti Nastavenia, Zariadenia a služby, alebo tam skontrolujte, či je načítaná.",
    help: "Dokumentácia",
    cardDescription: "Zobrazí a upraví, kedy Home Assistant spustí kosačku.",
    ownTitle: "Aj kosačka má uložený vlastný rozvrh",
    ownText:
      "Riadi sa ním, kým je tento rozvrh vypnutý. Keď ho zapnete, Home Assistant bude do kosačky každý deň zapisovať svoje časy. Po vypnutí vráti tieto.",
  },
};

const RAIN_ICONS = {
  dry: "mdi:weather-sunny",
  raining: "mdi:weather-pouring",
  drying: "mdi:water-percent",
};

// The colors come from the Home Assistant theme, Zapny adds the accent. Amber and teal are
// too light for text on a light background, so they are only used as fills and outlines.
const STYLE = `
  :host {
    --zapny-accent: var(--zapny-theme-accent, #ffb400);
    --zapny-on-accent: #0f1b2d; /* navy, readable on amber */
    --zapny-radius: var(--ha-card-border-radius, 12px);
    --zapny-radius-s: 8px;
    --zapny-surface: var(--secondary-background-color);
    --zapny-border: var(--divider-color);
    --zapny-text: var(--primary-text-color);
    --zapny-text-2: var(--secondary-text-color);
    display: block; container-type: inline-size; color: var(--zapny-text); font-size: 14px; font-variant-numeric: tabular-nums;
  }
  :host(zapny-yardforce-panel) { min-height: 100%; background: var(--primary-background-color); }
  header { display: flex; align-items: center; height: var(--header-height, 56px); padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); font-size: 20px; position: sticky; top: 0; z-index: 1; }
  header h1 { font: inherit; margin: 0 0 0 12px; }
  main { max-width: 720px; margin: 0 auto; padding: 16px 16px 96px; }
  h2 { font-size: 18px; font-weight: 500; margin: 8px 0; }
  .card { background: var(--card-background-color, #fff); border: 1px solid var(--zapny-border); border-radius: var(--zapny-radius); padding: 16px; margin-bottom: 16px; }
  .switch { display: flex; justify-content: space-between; align-items: center; gap: 16px; font-weight: 500; }
  .hint { color: var(--zapny-text-2); margin: 4px 0 0; line-height: 1.4; }
  .news { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 44px; margin-top: 8px; line-height: 1.4; }
  .news strong { display: block; font-weight: 500; }
  .news span { color: var(--zapny-text-2); }
  .news button { flex: none; }
  .rain { display: flex; gap: 8px; margin: 4px 0; line-height: 1.4; }
  .rain ha-icon { flex: none; --mdc-icon-size: 20px; color: var(--zapny-text-2); }
  .rain strong { font-weight: 500; margin-right: 8px; }
  .rain span { display: inline-block; margin-right: 8px; color: var(--zapny-text-2); }
  .rain span.missing { color: var(--error-color); }
  .title { display: flex; align-items: center; justify-content: space-between; padding: 12px 0 4px; }
  .title h2 { font-size: var(--ha-card-header-font-size, 20px); font-weight: 400; margin: 0; }
  input[role="switch"] { appearance: none; flex: none; width: 44px; height: 24px; margin: 0; border-radius: 12px; background: var(--zapny-text-2); cursor: pointer; position: relative; transition: background 0.2s ease-out; }
  input[role="switch"]::before { content: ""; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff; transition: transform 0.2s ease-out; }
  input[role="switch"]::after { content: ""; position: absolute; inset: -10px 0; } /* 44 px to touch */
  input[role="switch"]:checked { background: var(--zapny-accent); }
  input[role="switch"]:checked::before { background: var(--zapny-on-accent); transform: translateX(20px); }
  input[role="switch"]:disabled { opacity: 0.5; cursor: default; }
  .week { margin-top: 8px; }
  .bar { display: grid; grid-template-columns: 28px 1fr; align-items: center; width: 100%; min-height: 24px; padding: 0 4px; font-size: 13px; background: none; text-align: left; }
  .bar.open { background: var(--zapny-surface); font-weight: 700; }
  .track { position: relative; height: 12px; border-radius: 6px; overflow: hidden; background: var(--zapny-border); }
  .track i { position: absolute; top: 0; bottom: 0; min-width: 3px; box-sizing: border-box; border: 1px solid var(--zapny-text); border-radius: 6px; background: var(--zapny-accent); }
  .track i.skipped { background: repeating-linear-gradient(135deg, var(--zapny-accent) 0 3px, transparent 3px 7px); }
  .off .track i { border-color: transparent; background: var(--zapny-text-2); opacity: 0.6; }
  .axis { display: flex; justify-content: space-between; padding: 0 4px 0 32px; font-size: 12px; color: var(--zapny-text-2); }
  .editor { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 12px; }
  .editor .head { flex-basis: 100%; display: flex; align-items: center; justify-content: space-between; }
  .editor h3 { font-size: 14px; font-weight: 500; margin: 0; }
  .pill { display: inline-flex; align-items: center; min-height: 36px; padding: 0 0 0 10px; border-radius: 22px; background: var(--zapny-surface); }
  .pill.fixed { padding-right: 10px; }
  .pill input[type="time"] { height: 36px; width: auto; padding: 0 2px; border: 0; background: none; }
  .pill input[aria-invalid="true"] { color: var(--error-color); }
  .pill input::-webkit-calendar-picker-indicator { display: none; }
  .pill button { min-width: 36px; min-height: 36px; padding: 0; border-radius: 50%; }
  .day { display: grid; grid-template-columns: 110px 1fr; gap: 4px 12px; padding: 12px 0; border-top: 1px solid var(--zapny-border); }
  .day:first-child { border-top: 0; padding-top: 0; }
  .day h3 { font-size: 15px; font-weight: 500; margin: 0; line-height: 44px; }
  .free { color: var(--zapny-text-2); line-height: 44px; }
  .day.empty .slots { display: flex; align-items: center; gap: 16px; }
  .interval { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
  input[type="time"] { font: inherit; color: inherit; background: var(--zapny-surface); border: 1px solid var(--zapny-border); border-radius: var(--zapny-radius-s); padding: 0 8px; height: 44px; box-sizing: border-box; color-scheme: light dark; }
  input[aria-invalid="true"] { border-color: var(--error-color); }
  button { font: inherit; font-size: 14px; font-weight: 500; color: var(--zapny-text); background: var(--zapny-surface); border: 0; border-radius: var(--zapny-radius-s); min-height: 36px; padding: 0 12px; cursor: pointer; }
  button:hover { box-shadow: inset 0 0 0 1px var(--zapny-text-2); }
  main button { min-height: 44px; }
  .remove { width: 44px; padding: 0; }
  a { color: inherit; }
  /* The dark ring keeps the amber outline visible on a light background. */
  button:focus-visible, input:focus-visible, a:focus-visible { outline: 2px solid var(--zapny-accent); outline-offset: 2px; box-shadow: 0 0 0 2px var(--zapny-text); }
  button.primary { background: var(--zapny-accent); color: var(--zapny-on-accent); padding: 0 20px; }
  button:disabled { opacity: 0.5; cursor: default; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; }
  .footer { position: sticky; bottom: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 12px 0; background: var(--primary-background-color); }
  .footer.idle { display: none; }
  .message { color: var(--zapny-text-2); }
  .message.error { color: var(--zapny-text); }
  .message ha-icon { --mdc-icon-size: 20px; margin-right: 8px; color: var(--error-color); }
  .warning { border-left: 4px solid var(--warning-color); }
  .warning p { margin: 4px 0 0; line-height: 1.4; }
  .day.fixed { line-height: 28px; }
  .day.fixed h3 { line-height: inherit; }
  .content { padding: 0 16px 16px; }
  .content .card { border: 0; padding: 0; }
  .content .footer { background: var(--ha-card-background, var(--card-background-color, #fff)); }
  @media (pointer: coarse) { button, .pill, .pill input[type="time"], .pill button { min-height: 44px; } .pill button { min-width: 44px; } .bar { min-height: 30px; } }
  @media (prefers-reduced-motion: reduce) { input[role="switch"], input[role="switch"]::before { transition: none; } }
  @container (max-width: 480px) { .day { grid-template-columns: 1fr; } .day h3, .free { line-height: 28px; } }
`;

function el(tag, properties = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(properties)) {
    if (name.startsWith("aria-")) node.setAttribute(name, value);
    else node[name] = value;
  }
  node.append(...children.filter((child) => child != null));
  return node;
}

function alertIcon() {
  const icon = el("ha-icon");
  icon.icon = "mdi:alert-circle-outline";
  return icon;
}

// Shows and edits the schedules. The panel and the card differ only in what is around it.
class ScheduleView extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._mowers = null;
    this._drafts = new Map(); // entry id -> days with unsaved changes
    this._messages = new Map(); // entry id -> { text, error }
    this._own = new Map(); // entry id -> schedule stored in the mower
    this._error = null;
    this.shadowRoot.addEventListener("focusout", (event) => {
      if (event.target.type === "time") this._leave();
    });
  }

  set hass(hass) {
    const language = this._hass?.language;
    this._hass = hass;
    if (!this._subscription) this._subscribe();
    else if (language !== hass.language) this._render();
  }

  connectedCallback() {
    this._subscribe();
  }

  disconnectedCallback() {
    this._subscription?.then((unsubscribe) => unsubscribe?.());
    this._subscription = null;
  }

  get _t() {
    return TEXTS[this._hass.language] ?? TEXTS.en;
  }

  get _editable() {
    return this._hass.user?.is_admin ?? false;
  }

  _subscribe() {
    if (!this._hass || !this.isConnected || this._subscription) return;
    this._render();
    this._subscription = this._hass.connection
      .subscribeMessage((mowers) => this._receive(mowers), {
        type: `${DOMAIN}/schedules`,
      })
      .catch((err) => {
        this._error = err.message;
        this._render();
      });
  }

  _receive(mowers) {
    this._mowers = mowers;
    this._error = null;
    if (!this._typing) this._render();
  }

  // Do not redraw under the user's hands.
  get _typing() {
    return this.shadowRoot.activeElement?.type === "time";
  }

  // Show what arrived while typing. The delay lets a click on a button finish first.
  _leave() {
    setTimeout(() => {
      if (this._hass && !this._typing) this._render();
    }, 500);
  }

  async _save(mower, changes) {
    try {
      const saved = await this._hass.callWS({
        type: `${DOMAIN}/schedule/save`,
        entry_id: mower.entry_id,
        ...changes,
      });
      if (changes.days) {
        this._drafts.delete(mower.entry_id);
        const message = { text: this._t.saved };
        this._messages.set(mower.entry_id, message);
        setTimeout(() => {
          if (this._messages.get(mower.entry_id) !== message) return;
          this._messages.delete(mower.entry_id);
          if (!this._typing) this._render();
        }, 4000);
      }
      this._mowers = this._mowers.map((other) =>
        other.entry_id === saved.entry_id ? saved : other,
      );
    } catch (err) {
      const text = `${this._t.failed}: ${err.message}`;
      this._messages.set(mower.entry_id, { text, error: true });
    }
    this._render();
  }

  _edit(mower, change) {
    const days = structuredClone(this._drafts.get(mower.entry_id) ?? mower.days);
    change(days);
    this._drafts.set(mower.entry_id, days);
    this._messages.delete(mower.entry_id);
    this._render();
  }

  _render() {
    // Rebuilding drops the focus, so it is put back on the same control.
    const focused = this.shadowRoot.activeElement?.id;
    this.shadowRoot.replaceChildren(
      el("style", {}, STYLE),
      ...this._frame(this._contents()),
    );
    if (focused) this.shadowRoot.getElementById(focused)?.focus();
  }

  _contents() {
    const t = this._t;
    if (this._error) {
      const text = `${t.loadFailed}: ${this._error}`;
      return [el("p", { className: "message error", role: "alert" }, alertIcon(), text)];
    }
    if (!this._mowers) return [el("p", { className: "message" }, t.loading)];
    if (!this._mowers.length) {
      const link = { href: DOCUMENTATION, target: "_blank", rel: "noreferrer" };
      return [el("p", {}, t.noMower, " ", el("a", link, t.help))];
    }
    return this._mowers.flatMap((mower) => this._mower(mower));
  }

  _mower(mower) {
    const id = mower.entry_id;
    const t = this._t;
    const draft = this._drafts.get(id);
    const days = draft ?? mower.days;
    const valid = days.every((day) =>
      day.every(({ start, end }) => start && end && start < end),
    );
    const message = valid
      ? this._messages.get(id)
      : { text: t.invalid, error: true };
    return [
      this._heading(mower),
      this._status(mower),
      mower.enabled ? "" : this._ownSchedule(this._own.get(id)),
      this._week(mower, days),
      el(
        "div",
        { className: draft || message ? "footer" : "footer idle" },
        draft &&
          el(
            "button",
            {
              id: `${id}-save`,
              className: "primary",
              disabled: !valid,
              onclick: () => this._save(mower, { days: draft }),
            },
            t.save,
          ),
        draft &&
          el(
            "button",
            {
              id: `${id}-discard`,
              onclick: () => {
                this._drafts.delete(id);
                this._render();
              },
            },
            t.discard,
          ),
        el(
          "span",
          {
            className: message?.error ? "message error" : "message",
            role: "status",
          },
          message?.error ? alertIcon() : null,
          message?.text ?? "",
        ),
      ),
    ].filter(Boolean);
  }

  _status(mower) {
    const t = this._t;
    return el(
      "div",
      { className: "card" },
      el("label", { className: "switch" }, t.enabled, this._toggle(mower)),
      el("p", { className: "hint" }, t.enabledHint),
      this._rain(mower),
      ...this._news(mower),
      mower.last_time ? this._last(mower) : null,
    );
  }

  _heading(mower) {
    return this._mowers.length > 1 ? el("h2", {}, mower.title) : "";
  }

  _week(mower, days) {
    return el(
      "div",
      { className: "card" },
      ...days.map((day, index) => this._day(mower, day, index)),
    );
  }

  _toggle(mower) {
    return el("input", {
      id: `${mower.entry_id}-enabled`,
      type: "checkbox",
      role: "switch",
      "aria-label": this._t.enabled,
      checked: mower.enabled,
      disabled: !this._editable,
      onchange: (event) => this._save(mower, { enabled: event.target.checked }),
    });
  }

  // What the schedule knows about rain and from which entities.
  _rain(mower) {
    if (!mower.rain) return null;
    const t = this._t;
    const { state, sources } = mower.rain;
    const icon = el("ha-icon");
    icon.icon = RAIN_ICONS[state] ?? "mdi:weather-cloudy-alert";
    const until = state === "drying" ? ` ${this._when(mower.dry_at)}` : "";
    return el(
      "div",
      { className: "rain" },
      icon,
      el(
        "div",
        {},
        el("strong", {}, state ? t.rain[state] + until : t.rainUnknown),
        ...sources.map((source) => this._source(source)),
      ),
    );
  }

  _source({ entity_id, state, available }) {
    const known = this._hass.states[entity_id];
    const name = known?.attributes.friendly_name ?? entity_id;
    const text = available
      ? (this._hass.formatEntityState?.({ ...known, entity_id, state }) ?? state)
      : this._t.unavailable;
    return el("span", { className: available ? "" : "missing" }, `${name}: ${text}`);
  }

  // What waits now, what comes next and what will be skipped.
  _news(mower) {
    const t = this._t;
    if (!mower.enabled) return [];
    const skip = (skip_next) =>
      this._editable &&
      el(
        "button",
        {
          id: `${mower.entry_id}-skip`,
          onclick: () => this._save(mower, { skip_next }),
        },
        skip_next ? t.skip : t.unskip,
      );
    const line = (text, detail, button) =>
      el(
        "div",
        { className: "news" },
        el("div", {}, el("strong", {}, text), detail && el("span", {}, detail)),
        button || null,
      );
    const outlook = (texts, state) =>
      state === "drying"
        ? `${texts.drying} ${this._clock(mower.dry_at)}.`
        : texts[state];
    const { skipped, waiting_since: waiting, next_start: next } = mower;
    const skipsWaiting = skipped && skipped === waiting;
    return [
      waiting &&
        !skipsWaiting &&
        line(
          `${t.waiting} ${this._clock(waiting)}`,
          outlook(t.waitingOutlook, mower.waiting_outlook),
          !skipped && skip(true),
        ),
      skipped && line(`${t.skipping}: ${this._when(skipped)}`, null, skip(false)),
      next
        ? line(
            `${t.next}: ${this._when(next)}`,
            outlook(t.outlook, mower.next_outlook),
            !skipped && !waiting && skip(true),
          )
        : line(`${t.next}: ${t.nothing}`),
    ].filter(Boolean);
  }

  _last(mower) {
    const t = this._t;
    const outcome =
      mower.last_outcome === "rain" ? t.outcomeRain : t[mower.last_outcome];
    const text = `${t.last}: ${this._when(mower.last_time)}, ${outcome}`;
    return el("p", { className: "hint" }, text);
  }

  _ownSchedule(own) {
    if (!own?.days.length || !own.intervals.length) return "";
    const days = own.days.map((day) => this._dayName(day, "short")).join(", ");
    const times = own.intervals.map((i) => `${i.start}–${i.end}`).join(", ");
    return el(
      "div",
      { className: "card warning" },
      el("strong", {}, this._t.ownTitle),
      el("p", {}, `${days}: ${times}`),
      el("p", {}, this._t.ownText),
    );
  }

  _day(mower, day, index) {
    const t = this._t;
    const id = `${mower.entry_id}-${index}`;
    const name = this._dayName(index, "long");
    const time = (position, key) => this._time(mower, day, index, position, key);
    const last = day.at(-1);
    if (!this._editable) {
      const times = day.map(({ start, end }) => el("div", {}, `${start} – ${end}`));
      return el(
        "div",
        { className: "day fixed" },
        el("h3", {}, name),
        el("div", {}, ...(times.length ? times : [t.free])),
      );
    }
    return el(
      "div",
      { className: day.length ? "day" : "day empty" },
      el("h3", {}, name),
      el(
        "div",
        { className: "slots" },
        ...(day.length
          ? day.map((_, position) =>
              el(
                "div",
                { className: "interval" },
                time(position, "start"),
                "–",
                time(position, "end"),
                el(
                  "button",
                  {
                    className: "remove",
                    "aria-label": `${t.remove}: ${name}, ${day[position].start}`,
                    onclick: () =>
                      this._edit(mower, (days) => days[index].splice(position, 1)),
                  },
                  "✕",
                ),
              ),
            )
          : [el("div", { className: "free" }, t.free)]),
        el(
          "div",
          { className: "actions" },
          el(
            "button",
            {
              id: `${id}-add`,
              "aria-label": `${t.add}: ${name}`,
              onclick: () =>
                this._edit(mower, (days) => days[index].push(nextInterval(last))),
            },
            t.add,
          ),
          day.length
            ? el(
                "button",
                {
                  id: `${id}-copy`,
                  "aria-label": `${t.copy}: ${name}`,
                  onclick: () =>
                    this._edit(mower, (days) =>
                      days.forEach((_, other) => {
                        days[other] = structuredClone(days[index]);
                      }),
                    ),
                },
                t.copy,
              )
            : null,
        ),
      ),
    );
  }

  _time(mower, day, index, position, key) {
    const { start, end } = day[position];
    const label = key === "start" ? this._t.from : this._t.to;
    return el("input", {
      id: `${mower.entry_id}-${index}-${position}-${key}`,
      type: "time",
      value: day[position][key],
      "aria-label": `${this._dayName(index, "long")}, ${label}`,
      "aria-invalid": !(start < end),
      onchange: (event) =>
        this._edit(mower, (days) => {
          days[index][position][key] = event.target.value;
        }),
    });
  }

  _dayName(index, weekday) {
    // 1 January 2024 was a Monday.
    const date = new Date(Date.UTC(2024, 0, 1 + index));
    const name = date.toLocaleDateString(this._hass.language, {
      weekday,
      timeZone: "UTC",
    });
    return name[0].toUpperCase() + name.slice(1);
  }

  _when(iso) {
    return new Date(iso).toLocaleString(this._hass.language, {
      weekday: "long",
      day: "numeric",
      month: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: this._hass.config.time_zone,
    });
  }

  _clock(iso) {
    return new Date(iso).toLocaleTimeString(this._hass.language, {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: this._hass.config.time_zone,
    });
  }
}

class SchedulePanel extends ScheduleView {
  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) this._menu.narrow = narrow;
  }

  set hass(hass) {
    super.hass = hass;
    if (this._menu) this._menu.hass = hass;
  }

  _receive(mowers) {
    super._receive(mowers);
    for (const { entry_id } of mowers) {
      if (!this._own.has(entry_id)) this._loadOwn(entry_id);
    }
  }

  async _loadOwn(entry_id) {
    this._own.set(entry_id, null);
    const own = await this._hass
      .callWS({ type: `${DOMAIN}/mower_schedule`, entry_id })
      .catch(() => null);
    this._own.set(entry_id, own);
    if (own) this._receive(this._mowers);
  }

  _frame(contents) {
    this._menu = el("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    return [
      el("header", {}, this._menu, el("h1", {}, this._t.title)),
      el("main", {}, ...contents),
    ];
  }
}

class ScheduleCard extends ScheduleView {
  setConfig(config) {
    this._config = config;
    if (this._hass) this._render();
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    return { schema: [{ name: "title", selector: { text: {} } }] };
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _frame(contents) {
    return [el("ha-card", {}, el("div", { className: "content" }, ...contents))];
  }

  _heading(mower) {
    const title = this._config?.title || this._t.title;
    return el(
      "div",
      { className: "title" },
      el("h2", {}, this._mowers.length > 1 ? mower.title : title),
      this._toggle(mower),
    );
  }

  _status(mower) {
    const missed = !["started", "already_mowing"].includes(mower.last_outcome);
    return el(
      "div",
      {},
      this._rain(mower),
      ...this._news(mower),
      mower.last_time && missed ? this._last(mower) : null,
    );
  }

  // One low row per day with the times as bars. Only the chosen day shows its times.
  _week(mower, days) {
    const open = this._open?.id === mower.entry_id ? this._open.index : null;
    return el(
      "div",
      { className: mower.enabled ? "week" : "week off" },
      ...days.map((day, index) => this._bar(mower, day, index, index === open)),
      el(
        "div",
        { className: "axis", "aria-hidden": true },
        ...[0, 6, 12, 18, 24].map((hour) => el("span", {}, String(hour))),
      ),
      open === null ? null : this._editor(mower, days[open], open),
    );
  }

  _bar(mower, day, index, open) {
    const times = day.map(({ start, end }) => `${start}–${end}`).join(", ");
    const valid = day.filter(({ start, end }) => start && end && start < end);
    return el(
      "button",
      {
        id: `${mower.entry_id}-${index}-bar`,
        className: open ? "bar open" : "bar",
        "aria-expanded": open,
        "aria-label": `${this._dayName(index, "long")}: ${times || this._t.free}`,
        onclick: () => {
          this._open = open ? null : { id: mower.entry_id, index };
          this._render();
        },
      },
      el("span", {}, this._dayName(index, "short")),
      el(
        "span",
        { className: "track" },
        ...valid.map(({ start, end }) => {
          const from = dayShare(start);
          const mark = el("i", {
            className: this._isSkipped(mower, index, start) ? "skipped" : "",
          });
          mark.style.left = `${from}%`;
          mark.style.width = `${dayShare(end) - from}%`;
          return mark;
        }),
      ),
    );
  }

  _isSkipped(mower, index, start) {
    if (!mower.skipped) return false;
    const skipped = new Date(mower.skipped);
    const day = skipped.toLocaleDateString(this._hass.language, {
      weekday: "long",
      timeZone: this._hass.config.time_zone,
    });
    const time = skipped.toLocaleTimeString("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: this._hass.config.time_zone,
    });
    return time === start && day.toLowerCase() === this._dayName(index, "long").toLowerCase();
  }

  _editor(mower, day, index) {
    const t = this._t;
    const id = `${mower.entry_id}-${index}`;
    const name = this._dayName(index, "long");
    const button = (key, text, label, change) =>
      el(
        "button",
        {
          id: `${id}-${key}`,
          "aria-label": `${label}: ${name}`,
          onclick: () => this._edit(mower, change),
        },
        text,
      );
    return el(
      "div",
      { className: "editor" },
      el(
        "div",
        { className: "head" },
        el("h3", {}, name),
        this._editable && day.length
          ? button("copy", t.copyShort, t.copy, (days) =>
              days.forEach((_, other) => {
                days[other] = structuredClone(days[index]);
              }),
            )
          : null,
      ),
      ...day.map((interval, position) =>
        el(
          "div",
          { className: this._editable ? "pill" : "pill fixed" },
          ...(this._editable
            ? [
                this._time(mower, day, index, position, "start"),
                "–",
                this._time(mower, day, index, position, "end"),
                button(
                  `${position}-remove`,
                  "✕",
                  `${t.remove} ${interval.start}`,
                  (days) => days[index].splice(position, 1),
                ),
              ]
            : [`${interval.start} – ${interval.end}`]),
        ),
      ),
      day.length ? null : el("span", { className: "message" }, t.free),
      this._editable
        ? button("add", t.addShort, t.add, (days) =>
            days[index].push(nextInterval(day.at(-1))),
          )
        : null,
    );
  }
}

// How much of the day has passed at a time, in percent.
function dayShare(time) {
  const [hours, minutes] = time.split(":").map(Number);
  return ((hours * 60 + minutes) / 1440) * 100;
}

// Suggest two hours, starting an hour after the previous interval.
function nextInterval(previous) {
  const hour = previous?.end ? Number(previous.end.slice(0, 2)) + 1 : 9;
  if (hour > 21) return { start: "", end: "" };
  const format = (value) => `${String(value).padStart(2, "0")}:00`;
  return { start: format(hour), end: format(hour + 2) };
}

// Home Assistant replaces the element registry while it starts. What was defined earlier
// is lost, and this file may load first.
await customElements.whenDefined("home-assistant");
customElements.define("zapny-yardforce-panel", SchedulePanel);
customElements.define("zapny-yardforce-schedule-card", ScheduleCard);

const texts = () => TEXTS[document.documentElement.lang] ?? TEXTS.en;
window.customCards = window.customCards || [];
window.customCards.push({
  type: "zapny-yardforce-schedule-card",
  preview: true,
  name: "Zapny Yardforce Schedule Card",
  get description() {
    return texts().cardDescription;
  },
});
