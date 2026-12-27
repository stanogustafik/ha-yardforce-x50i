// Mowing schedule as a sidebar panel and a dashboard card. Plain web components, no build.

const DOMAIN = "yardforce_x50i";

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
    rain: "skipped because of rain",
    raining: "It is raining. Scheduled mowing waits until the grass is dry.",
    drying: "The grass is drying after rain. Scheduled mowing waits until",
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
    noMower: "No mower is connected.",
    cardDescription: "Shows and edits when Home Assistant starts the mower.",
    ownTitle: "The mower has its own schedule too",
    ownText:
      "It may start the mower at other times than Home Assistant. To leave the mowing to Home Assistant, turn off all mowing days in the MOWAP app.",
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
    rain: "vynechaný pre dážď",
    raining: "Prší. Kosenie podľa rozvrhu čaká, kým tráva uschne.",
    drying: "Tráva po daždi schne. Kosenie podľa rozvrhu čaká do:",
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
    noMower: "Nie je pripojená žiadna kosačka.",
    cardDescription: "Zobrazí a upraví, kedy Home Assistant spustí kosačku.",
    ownTitle: "Aj kosačka má uložený vlastný rozvrh",
    ownText:
      "Môže ju spustiť aj v inom čase než Home Assistant. Ak má kosenie riadiť iba Home Assistant, vypni v aplikácii MOWAP všetky dni kosenia.",
  },
};

const STYLE = `
  :host { display: block; container-type: inline-size; color: var(--primary-text-color); }
  :host(yardforce-x50i-panel) { min-height: 100%; background: var(--primary-background-color); }
  header { display: flex; align-items: center; height: var(--header-height, 56px); padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); font-size: 20px; position: sticky; top: 0; z-index: 1; }
  header h1 { font: inherit; margin: 0 0 0 12px; }
  main { max-width: 720px; margin: 0 auto; padding: 16px 16px 96px; }
  h2 { font-size: 18px; font-weight: 500; margin: 8px 0; }
  .card { background: var(--card-background-color, #fff); border: 1px solid var(--divider-color); border-radius: 12px; padding: 16px; margin-bottom: 16px; }
  .switch { display: flex; justify-content: space-between; align-items: center; gap: 16px; font-weight: 500; }
  .switch input { width: 22px; height: 22px; flex: none; accent-color: var(--primary-color); }
  .hint { color: var(--secondary-text-color); margin: 4px 0 0; line-height: 1.4; }
  .rain { color: var(--primary-text-color); font-weight: 500; }
  .day { display: grid; grid-template-columns: 110px 1fr; gap: 4px 12px; padding: 12px 0; border-top: 1px solid var(--divider-color); }
  .day:first-child { border-top: 0; padding-top: 0; }
  .day h3 { font-size: 15px; font-weight: 500; margin: 0; line-height: 40px; }
  .free { color: var(--secondary-text-color); line-height: 40px; }
  .day.empty .slots { display: flex; align-items: center; gap: 16px; }
  .interval { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
  input[type="time"] { font: inherit; color: inherit; background: var(--secondary-background-color); border: 1px solid var(--divider-color); border-radius: 8px; padding: 0 8px; height: 40px; box-sizing: border-box; color-scheme: light dark; }
  input[aria-invalid="true"] { border-color: var(--error-color); }
  button { font: inherit; font-size: 14px; font-weight: 500; color: var(--primary-color); background: none; border: 0; border-radius: 8px; min-height: 40px; padding: 0 10px; cursor: pointer; }
  button:hover { background: var(--secondary-background-color); }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); padding: 0 20px; }
  .actions { margin-left: -10px; }
  .footer { position: sticky; bottom: 0; display: flex; align-items: center; gap: 8px; padding: 12px 0; background: var(--primary-background-color); }
  .footer.idle { display: none; }
  .message { color: var(--secondary-text-color); }
  .message.error { color: var(--error-color); }
  .warning { border-left: 4px solid var(--warning-color); }
  .warning p { margin: 4px 0 0; line-height: 1.4; }
  .day.fixed { line-height: 28px; }
  .day.fixed h3 { line-height: inherit; }
  .content { padding: 0 16px 16px; }
  .content .card { border: 0; padding: 0; }
  .content .footer { background: var(--ha-card-background, var(--card-background-color, #fff)); }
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
        this._messages.set(mower.entry_id, { text: this._t.saved });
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
      return [el("p", { className: "message error" }, text)];
    }
    if (this._mowers && !this._mowers.length) return [el("p", {}, t.noMower)];
    return (this._mowers ?? []).flatMap((mower) => this._mower(mower));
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
      this._mowers.length > 1 ? el("h2", {}, mower.title) : "",
      this._status(mower),
      this._ownSchedule(this._own.get(id)),
      el(
        "div",
        { className: "card" },
        ...days.map((day, index) => this._day(mower, day, index)),
      ),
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
          message?.text ?? "",
        ),
      ),
    ].filter(Boolean);
  }

  _status(mower) {
    const t = this._t;
    const toggle = el("input", {
      id: `${mower.entry_id}-enabled`,
      type: "checkbox",
      checked: mower.enabled,
      disabled: !this._editable,
      onchange: (event) => this._save(mower, { enabled: event.target.checked }),
    });
    const rain = mower.raining
      ? t.raining
      : mower.dry_at && `${t.drying} ${this._when(mower.dry_at)}`;
    const next = mower.next_start ? this._when(mower.next_start) : t.nothing;
    return el(
      "div",
      { className: "card" },
      el("label", { className: "switch" }, t.enabled, toggle),
      el("p", { className: "hint" }, t.enabledHint),
      mower.enabled && rain ? el("p", { className: "hint rain" }, rain) : null,
      mower.enabled ? el("p", { className: "hint" }, `${t.next}: ${next}`) : null,
      mower.last_time
        ? el(
            "p",
            { className: "hint" },
            `${t.last}: ${this._when(mower.last_time)}, ${t[mower.last_outcome]}`,
          )
        : null,
    );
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
    const time = (position, key, label) =>
      el("input", {
        id: `${id}-${position}-${key}`,
        type: "time",
        value: day[position][key],
        "aria-label": `${name}, ${label}`,
        "aria-invalid": !(day[position].start < day[position].end),
        onchange: (event) =>
          this._edit(mower, (days) => {
            days[index][position][key] = event.target.value;
          }),
      });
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
                time(position, "start", t.from),
                "–",
                time(position, "end", t.to),
                el(
                  "button",
                  {
                    "aria-label": `${t.remove}: ${name}, ${day[position].start}`,
                    onclick: () =>
                      this._edit(mower, (days) => days[index].splice(position, 1)),
                  },
                  t.remove,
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
    return 9;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _frame(contents) {
    const header = this._config?.title || this._t.title;
    return [el("ha-card", { header }, el("div", { className: "content" }, ...contents))];
  }
}

// Suggest two hours, starting an hour after the previous interval.
function nextInterval(previous) {
  const hour = previous?.end ? Number(previous.end.slice(0, 2)) + 1 : 9;
  if (hour > 21) return { start: "", end: "" };
  const format = (value) => `${String(value).padStart(2, "0")}:00`;
  return { start: format(hour), end: format(hour + 2) };
}

customElements.define("yardforce-x50i-panel", SchedulePanel);
customElements.define("yardforce-x50i-schedule-card", ScheduleCard);

const texts = () => TEXTS[document.documentElement.lang] ?? TEXTS.en;
window.customCards = window.customCards || [];
window.customCards.push({
  type: "yardforce-x50i-schedule-card",
  preview: true,
  get name() {
    return `Yard Force X50i: ${texts().title}`;
  },
  get description() {
    return texts().cardDescription;
  },
});
