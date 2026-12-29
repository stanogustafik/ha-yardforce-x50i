<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/yardforce_x50i/brand/dark_logo@2x.png">
    <img src="custom_components/yardforce_x50i/brand/logo@2x.png" width="494" alt="Zapny Yardforce">
  </picture>
</p>

<h1 align="center">Zapny Yardforce</h1>

<p align="center">
  <a href="#slovensky">Slovensky</a> · <a href="#english">English</a> · <a href="https://zapny.eu">zapny.eu</a>
</p>

<p align="center">
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-orange.svg" alt="HACS Custom"></a>
  <img src="https://img.shields.io/github/v/release/zapny-ha/zapny-yardforce" alt="Release">
</p>

---

## Slovensky

**Zapny Yardforce** pripája do Home Assistantu robotické kosačky Yard Force, ktoré používajú
aplikáciu MOWAP. Spojí sa s nimi cez cloud MOWAP alebo priamo cez WiFi. Je súčasťou rodiny
[Zapny](https://zapny.eu): malé, spoľahlivé doplnky pre Home Assistant.

> [!WARNING]
> Skorá verzia. Skúšanie na skutočnej kosačke sa len začalo. Skutočná X50i bola pridaná cez
> cloud. Príkazy a rozvrh na nej zatiaľ nie sú potvrdené. Protokol pochádza zo statickej
> analýzy aplikácie MOWAP 1.5.2.

Ide o neoficiálnu integráciu. Nie je spojená s firmou Yard Force ani s aplikáciou MOWAP.

### Modely

| Model | Ovládanie cez túto integráciu |
| --- | --- |
| X50i | Pridaná a čítaná na skutočnej kosačke |
| X60i, X80i, X100i | Neskúšané. Majú spoločný návod s X50i. |
| AMIRO 350i, AMIRO 400i | Neskúšané. Aj ich návod uvádza aplikáciu MOWAP. |

Model vyberieš pri pridávaní kosačky. Ak cloud uvedie model z tohto zoznamu, je už
predvyplnený. Neskôr ho zmeníš v možnostiach integrácie. Podľa modelu sa kosačka pomenuje a
karta [Zapny Yardforce Mower Card][card] ju nakreslí. Na príkazy nemá vplyv. Kosačky pridané pred
verziou 0.7.0 sú X50i.

### Pripojenie

| | Cez cloud MOWAP | Priamo |
| --- | --- | --- |
| Funguje, keď | je kosačka na domácej WiFi a v aplikácii funguje aj cez mobilné dáta | Home Assistant dosiahne kosačku na TCP porte 8088 |
| Potrebuje | účet MOWAP s e-mailom alebo telefónnym číslom a heslom | adresu kosačky |

MOWAP používa priame spojenie iba na vlastnom hotspote kosačky, na adrese `11.11.11.254`.
Pri prvej skúške v domácej sieti bol port 8088 zatvorený, preto začni cloudom.

O cloude:

- **Použi heslo, ktoré nemáš nikde inde.** Cloud výrobcu neponúka šifrovanie. Aplikácia
  posiela meno a MD5 odtlačok hesla nechránene a táto integrácia tiež. Home Assistant ukladá
  odtlačok, nie heslo.
- Prihlásenie môže odhlásiť aplikáciu MOWAP v telefóne. Integrácia sa prihlasuje len vtedy,
  keď pridávaš kosačku alebo meníš účet.
- Ak chceš používať aplikáciu aj Home Assistant, vytvor druhý účet MOWAP, zdieľaj s ním
  kosačku (**Share device** v aplikácii, potom naskenuj kód druhým účtom) a ten použi v Home
  Assistante.
- Účty s prihlásením cez Google, Facebook alebo Twitter nie sú podporované. Aj pre ne použi
  druhý účet.

Priame spojenie overíš z počítača s Pythonom 3.13 a kópiou tohto repozitára. Skript iba číta
hodnoty a vypíše celú komunikáciu:

```sh
python tools/probe.py 192.168.1.50  # adresa kosačky v domácej sieti
python tools/probe.py               # pripojenie na hotspot kosačky
```

### Inštalácia cez HACS

1. HACS → ⋮ → **Vlastné repozitáre** → vlož `https://github.com/zapny-ha/zapny-yardforce` →
   typ **Integrácia**.
2. Nainštaluj **Zapny Yardforce** a reštartuj Home Assistant.
3. **Nastavenia → Zariadenia a služby → Pridať integráciu → Zapny Yardforce**, vyber spojenie a
   potom model.

Aktualizácia zo staršej verzie zmení názov a vzhľad. Kosačka, jej rozvrh aj všetky ID entít
ostanú.

Vyžaduje Home Assistant 2026.2 alebo novší. Ikona integrácie sa zobrazuje od verzie 2026.3.

### Entity

| Entita | Obsah |
| --- | --- |
| Kosačka | Činnosť, štart, pauza a návrat do stanice. Funguje s bežnými kartami a akciami pre kosačky. |
| Batéria | Nabitie v percentách |
| Nabíja sa | Či sa kosačka nabíja |
| Stav | Podrobný stav, napríklad zdvihnutá, uviaznutá alebo mimo času kosenia |
| Rozvrh kosenia | Prepínač rozvrhu v Home Assistante, použiteľný aj v automatizácii podľa počasia |
| Vynechať najbližšie kosenie | Prepínač, ktorý vynechá najbližší plánovaný štart a potom sa sám vypne |
| Dážď | Sucho, prší alebo tráva schne, aj s časom, kedy uschne. Existuje, keď je vybraný dažďový senzor alebo počasie. |
| Najbližšie plánované kosenie | Kedy rozvrh kosačku najbližšie spustí |
| Ultrazvukový senzor, Vzdialenosť ultrazvukového senzora | Nastavenia uložené v kosačke |
| Kosenie po krajoch | Nastavenie uložené v kosačke (v aplikácii *Trimming*) |
| Šírka okraja | Nastavenie uložené v kosačke (v aplikácii *Width* v časti *Boundary set*) |
| Signál obvodového kábla | V aplikácii *Signal*, S1 alebo S2. Musí sedieť s nabíjacou stanicou, inak kosačka nemusí kábel rozpoznať. |
| Dažďový senzor, Oneskorenie po daždi | Nastavenia uložené v kosačke |
| Synchronizovať čas | Nastaví dátum a čas kosačky podľa Home Assistantu |
| Posledná porucha | Posledná porucha, ktorú kosačka ohlásila. Ostáva aj po jej odstránení. |

Nastavenia ukazujú, čo hlási kosačka, a znova sa čítajú každých 10 minút. Nastavenie, na
ktoré kosačka neodpovie, entitu nedostane.

### Rozvrh kosenia

Správcovia nájdu v bočnom paneli položku **Kosenie**. Tam nastavíš časy pre každý deň a
rozvrh zapneš. Po inštalácii je vypnutý.

<img src="docs/screenshots/panel.png" alt="Panel rozvrhu vo svetlej a tmavej téme" width="700">

- Rovnaký rozvrh je aj karta na dashboard. V úprave dashboardu zvoľ **Pridať kartu** a
  vyhľadaj **Zapny Yardforce Schedule Card**. Časy môžu meniť iba správcovia, ostatní ich vidia.
- Home Assistant kosačku na začiatku každého času spustí a na konci pošle späť. Kosenia,
  ktoré spustíš mimo týchto časov, nechá tak.
- Panel aj karta ukážu, či najbližší štart prebehne načas alebo čo ho zdržiava, a prečo sa
  posledný neuskutočnil. **Vynechať** zruší iba tento jeden štart a dovtedy sa dá vrátiť. Ak
  kosenie čaká, napríklad na suchú trávu, vynechá sa práve to.
- Ak má rozvrh čakať na suchú trávu, otvor možnosti integrácie (ozubené koliesko v časti
  **Nastavenia → Zariadenia a služby → Zapny Yardforce**) a vyber dažďový senzor, entitu počasia
  alebo oboje a čas schnutia. Keď je mokro, štart počká a plánované kosenie sa pošle späť.
  Začne alebo pokračuje, ak uschne aspoň 15 minút pred koncom plánovaného času. Ručný štart
  v Home Assistante funguje za každého počasia. Nedostupná entita sa berie ako sucho. Panel
  aj karta ukazujú hodnoty vybraných entít aj pri vypnutom rozvrhu.
- Štart sa vynechá, keď kosačka hlási problém alebo sa nedá spustiť do 5 minút. Nevyrazí
  teda, keď ju niekto zapne neskôr.
- Kým Home Assistant nebeží, nič sa nespustí a zmeškaný štart sa nenahrádza. Návrat sa
  dobehne, najviac do hodiny.
- Kosačka môže mať uložený vlastný rozvrh a spustiť sa v inom čase. Panel ho ukáže. Aby sa to
  nestalo, vypni v aplikácii MOWAP všetky dni kosenia.

Na skutočnej kosačke treba ešte potvrdiť dve veci: že sa na príkaz spustí aj s vypnutým
vlastným rozvrhom a či po nabití v plánovanom čase pokračuje v kosení.

Prepínače a pásiky majú jantárovú farbu Zapny. Zmeníš ju v téme cez `zapny-theme-accent`,
napríklad `zapny-theme-accent: "#4caf50"`.

### Bezpečnosť

Štart kosačky roztočí nože. Automatizácie chráň podmienkami a prvýkrát ju spúšťaj, keď na ňu
vidíš.

Integrácia nikdy neposiela obnovenie továrenských nastavení ani aktualizáciu firmvéru.

### Riešenie problémov

Na stránke integrácie zapni ladiace záznamy, zapíše sa celá komunikácia s kosačkou. Záznam
obsahuje MAC adresu kosačky, ale nie heslo ani jeho odtlačok.

### Podpora

- Chyby a nápady: [Issues](https://github.com/zapny-ha/zapny-yardforce/issues)
- Pri hlásení uveď verziu Home Assistantu, verziu integrácie a záznam
  (**Nastavenia → Systém → Záznamy**).
- Dokumentácia a novinky: [zapny.eu](https://zapny.eu)

---

## English

**Zapny Yardforce** connects Yard Force robotic mowers that use the MOWAP app to Home Assistant,
through the MOWAP cloud or directly over WiFi. It is part of the [Zapny](https://zapny.eu)
family: small, dependable add-ons for Home Assistant.

> [!WARNING]
> Early version. Testing on a real mower has only begun. A real X50i was added through the cloud.
> Commands and the schedule are not confirmed on it yet. The protocol comes from static
> analysis of MOWAP 1.5.2.

This is an unofficial integration. It is not affiliated with Yard Force or MOWAP.

### Models

| Model | Control through this integration |
| --- | --- |
| X50i | Added and read on a real mower |
| X60i, X80i, X100i | Not tried. They share a manual with the X50i. |
| AMIRO 350i, AMIRO 400i | Not tried. Their manual names the MOWAP app too. |

You choose the model when you add the mower. If the cloud names a model from this list, it
is already filled in. To change it later, open the integration's options. The model names
the mower and tells the [Zapny Yardforce Mower Card][card] which mower to draw. It has no effect on the
commands. Mowers added before 0.7.0 are an X50i.

[card]: https://github.com/zapny-ha/zapny-yardforce-mower-card

### Connection

| | Through the MOWAP cloud | Directly |
| --- | --- | --- |
| Works when | the mower is on the home WiFi and works in the app over mobile data | Home Assistant reaches the mower on TCP port 8088 |
| Needs | a MOWAP account with an email or phone number and a password | the mower's address |

MOWAP uses the direct connection only on the mower's own hotspot, at `11.11.11.254`. The
first test on a home network found port 8088 closed, so start with the cloud.

About the cloud:

- **Use a password you have nowhere else.** The manufacturer's cloud offers no encryption.
  The app sends the name and an MD5 hash of the password in the clear, and so does this
  integration. Home Assistant stores the hash, not the password.
- Signing in may log the MOWAP app out on your phone. The integration signs in only when
  you add the mower or change the account.
- To keep the app and Home Assistant apart, create a second MOWAP account, share the mower
  with it (**Share device** in the app, then scan the code with the second account) and use
  that account in Home Assistant.
- Accounts that sign in with Google, Facebook or Twitter are not supported. Use a second
  account for them too.

To check a direct connection from a computer with Python 3.13, use a copy of this
repository. This only reads values and prints all traffic:

```sh
python tools/probe.py 192.168.1.50  # mower's address on the home network
python tools/probe.py               # connected to the mower's hotspot
```

### Installation

1. In HACS, open the menu, choose **Custom repositories** and add
   `https://github.com/zapny-ha/zapny-yardforce` as an **Integration**.
2. Download **Zapny Yardforce** and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration**, choose **Zapny Yardforce**,
   pick the connection and then the model.

Updating from an older version changes only the visible name. The mower, its schedule and
all entity IDs stay.

Requires Home Assistant 2026.2 or newer. The integration icon is shown from 2026.3.

### Entities

| Entity | Content |
| --- | --- |
| Lawn mower | Activity, with start, pause and dock. Works with the standard mower cards and actions. |
| Battery | Charge in percent |
| Charging | Whether the mower is charging |
| State | Detailed state, such as lifted, trapped or outside mowing hours |
| Mowing schedule | Switch that turns the schedule in Home Assistant on and off, for example from a weather automation |
| Skip next mowing | Switch that leaves out the next scheduled start and then turns itself off |
| Rain | Dry, raining or grass drying, with the time when it will be dry. Exists when a rain sensor or weather is chosen. |
| Next scheduled mowing | When the schedule starts the mower next |
| Ultrasonic sensor, Ultrasonic sensor distance | Settings stored in the mower |
| Edge cutting | Setting stored in the mower (*Trimming* in the app) |
| Edge width | Setting stored in the mower (*Width* under *Boundary set* in the app). |
| Boundary signal | *Signal* in the app, S1 or S2. It has to match the charging station, otherwise the mower may not recognize the boundary wire. |
| Rain sensor, Delay after rain | Settings stored in the mower |
| Synchronize clock | Sets the mower's date and time to those of Home Assistant |
| Last fault | The last fault the mower announced. It stays after the fault is gone. |

The settings show what the mower reports and are read again every 10 minutes. A setting
the mower does not answer for gets no entity.

### Mowing schedule

Administrators find **Mowing** (**Kosenie** in Slovak) in the sidebar. Set the times for
each day there and turn the schedule on. It is off after installation.

<img src="docs/screenshots/panel.png" alt="The schedule panel in the light and the dark theme" width="700">

- The same schedule is available as a dashboard card. Edit a dashboard, choose **Add card**
  and look for **Zapny Yardforce Schedule Card**. Only administrators can change the
  times, other users see them.
- Home Assistant starts the mower at the beginning of each time and sends it back at the
  end. Runs you start yourself outside these times are left alone.
- The panel and the card show whether the next start will run on time or what holds it, and
  why the last one did not happen. **Skip it** leaves out only that start and can be taken
  back until then. If mowing is waiting, for example for dry grass, that one is skipped.
- To make the schedule wait for dry grass, open the integration's options (the gear in
  **Settings → Devices & services → Zapny Yardforce**) and choose a rain sensor, a weather
  entity or both, and how long the grass dries. When it is wet, a start waits and a
  scheduled run is sent back. Mowing begins or goes on when it dries at least 15 minutes
  before the end of the scheduled time. A start in Home Assistant works in any weather. An
  unavailable entity counts as dry. The panel and the card always show what the chosen
  entities report, also while the schedule is off.
- A start is skipped when the mower reports a problem or cannot be started within
  5 minutes, so it does not set off when somebody switches it on later.
- Nothing is started while Home Assistant is not running, and a missed start is not made up
  for. A due return is, for up to an hour.
- The mower can store a schedule of its own, which may start it at other times. The panel
  shows it. Turn off all mowing days in the MOWAP app to avoid this.

Two things are still to be confirmed on a real mower: that it starts on command while its
own schedule is off, and whether it goes on mowing after recharging within a scheduled
time.

The switches and bars use the Zapny amber. To change it, set `zapny-theme-accent` in your
theme, for example `zapny-theme-accent: "#4caf50"`.

### Safety

Starting the mower spins up the blades. Guard automations with conditions, and try it for
the first time with the mower in sight.

The integration never sends a factory reset or a firmware update.

### Troubleshooting

Enable debug logging on the integration page to record all traffic with the mower. The log
contains the mower's MAC address, but neither the password nor its hash.

### Support

- Bugs and ideas: [Issues](https://github.com/zapny-ha/zapny-yardforce/issues)
- Please include your Home Assistant version, the integration's version and a log
  (**Settings > System > Logs**).
- Docs and news: [zapny.eu](https://zapny.eu)

### Development

```sh
uv run pytest
uv run ruff check .
```

The tests run the integration in Home Assistant against a simulated mower. They check it
against the analysis, not against real hardware. The protocol library in
`custom_components/yardforce_x50i/mowap` does not depend on Home Assistant.

The images in `custom_components/yardforce_x50i/brand` are rendered from the SVG files in
`assets`. They belong to the Zapny brand and are not official Yard Force artwork.

Parts are adapted from [cloudhawk-mower](https://github.com/nathanmarlor/cloudhawk-mower)
(MIT), see
[THIRD_PARTY_NOTICES.md](custom_components/yardforce_x50i/THIRD_PARTY_NOTICES.md).

---

<sub>Zapny is an independent project and is not affiliated with Home Assistant, Nabu Casa, Yard Force or MOWAP. / Zapny je nezávislý projekt, nie je spojený s Home Assistant, Nabu Casa, Yard Force ani MOWAP.</sub>
