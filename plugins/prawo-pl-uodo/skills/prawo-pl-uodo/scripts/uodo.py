#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Helper do OFICJALNEGO API Portalu Orzeczeń UODO (https://orzeczenia.uodo.gov.pl/api-doc/).
Tylko biblioteka standardowa Pythona (urllib/json/re/html.parser) — brak zależności pip.
Operacje WYŁĄCZNIE read-only (GET), bez klucza i bez autoryzacji.

Portal (od 2025 r.) publikuje DECYZJE PREZESA UODO (kary za naruszenia RODO, upomnienia, nakazy)
oraz rekordy powiązane (orzeczenia sądów, akty prawne) BEZ treści — z samymi metadanymi.
Identyfikatory: sygnatura (np. DKN.5131.9.2025) i URN (urn:ndoc:gov:pl:uodo:2025:dkn_5131_9).
Treść RODO bierz z EUR-Lex (skill prawo-eu-eurlex); wyroki WSA/NSA ze skarg na decyzje UODO
— z CBOSA (prawo-pl-cbosa). Portal zapisuje kontrolę sądową decyzji w meta.json (dates[] z
use=repealed/defended/trial + refid orzeczenia) — silnik ją pokazuje, a --strict blokuje decyzje
uchylone oraz decyzje, w których sąd rozpatrywał sprawę, a portal nie podaje rozstrzygnięcia.
Prawomocność ustala z historii (dates[] use=validation = „Uprawomocnienie”), nie z pola
publication.status, którego API nie aktualizuje po uprawomocnieniu.

Komendy:
  najnowsze [--limit N]                          ostatnio WYDANE dokumenty (API sortuje po dacie decyzji)
  szukaj ["<fraza>"] [--tytul F] [--od RRRR-MM-DD] [--do RRRR-MM-DD] (po dacie DECYZJI = announcement)
         [--pub-od RRRR-MM-DD] [--pub-do RRRR-MM-DD] (po dacie publikacji w portalu)
         [--warunek "indeks:operator:wartość"] [--limit N] [--strona N]
  decyzja <sygnatura|URN> [--fragment "<fraza>"]  metadane + kontrola sądowa + pełna treść decyzji
Globalnie: --json  (zrzut surowego JSON zamiast podsumowania)
           --strict  (decyzja: blokuje wynik bez treści, UCHYLONY przez sąd albo z rozpatrzeniem
                      sądowym bez rozstrzygnięcia w portalu; na listach nie działa)
Kody wyjścia: 0 = jest wynik; 1 = ZWERYFIKOWANY brak wyników (zapytanie poprawne, zero trafień albo
frazy --fragment nie ma w treści); 2 = wszystko inne (sieć/HTTP, zła odpowiedź API, zły argument,
nieznana sygnatura, blokada --strict, pusty wynik będący artefaktem zapytania, nieprzewidziany błąd).
"""
import sys, json, re, time, warnings, argparse, urllib.request, urllib.parse, urllib.error
from html.parser import HTMLParser

__version__ = "2.7.1"  # trzymaj w zgodzie z plugin.json (sprawdza tools/validate.py)
BASE = "https://orzeczenia.uodo.gov.pl/api"
CONTENT_HOSTS = ("orzeczenia.uodo.gov.pl",)
POLA = "id,refid,refname,title,dates,kind,parts,publication"  # domyślne pola listy wyników
URN_UODO = "urn:ndoc:gov:pl:uodo:"          # decyzje Prezesa UODO (jedyne rekordy z treścią)
DATY_PODSTAWOWE = ("announcement", "publication", "validation")
ZNACZENIE_USE = {                           # dates[].use poza datami podstawowymi = kontrola sądowa
    "repealed": "UCHYLONA (w całości lub w części)",
    "defended": "utrzymana (oddalono skargę)",
    # „Rozpatrzenie” w historii portalu: orzeczenie sądu w sprawie decyzji (wyrok WSA/NSA albo
    # postanowienie, np. o zawieszeniu), którego WYNIKU portal nie oznacza — nie „sprawa w toku”
    # (sprawdzone 2026-10-05 w CBOSA: II SA/Wa 1266/24, III OSK 4367/21 to wyroki z dnia wpisu)
    "trial": "rozpatrzenie przez sąd (wynik nieoznaczony w portalu)",
    "other": "inne",
}
STATUS_PL = {"final": "prawomocna wg portalu", "nonfinal": "NIEPRAWOMOCNA",
             "repealed": "UCHYLONA", "published": "rekord niebędący decyzją"}
MIESIACE_DOPELNIACZ = ("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia",
                      "września", "października", "listopada", "grudnia")
HEDGE_BRAK = ("UWAGA: brak w portalu ≠ nieistnienie decyzji (portal działa od 2025 r., starsze decyzje "
              "dodawane sukcesywnie) — sprawdź wyszukiwarkę na https://uodo.gov.pl i zaznacz to w odpowiedzi.")


class BrakWynikow(SystemExit):
    """ZWERYFIKOWANY brak wyników → kod wyjścia 1: zapytanie poprawne, API odpowiedziało, zero trafień
    (albo frazy nie ma w pobranej treści). Wszystko inne — błąd sieci/HTTP, nieoczekiwana odpowiedź,
    zły argument, nieznana sygnatura, blokada --strict, brak będący artefaktem zapytania — to kod 2
    (zwykłe sys.exit("tekst") przechwytuje main()). Ujednolicone z orzeczenia_ms.py (2026-11): przy
    jednym kodzie 1 dla wszystkiego model brał awarię portalu za „UODO nie wydał takiej decyzji”."""


def _wymus_https(url):
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    dozwolony = any(host == allowed or host.endswith("." + allowed)
                    for allowed in CONTENT_HOSTS)
    if parsed.scheme.lower() == "http" and dozwolony:
        return "https" + url[len(parsed.scheme):]
    return url


class _PrzekierowaniaHttps(urllib.request.HTTPRedirectHandler):
    """Podnosi HTTP na hostach treści UODO, a obce cele HTTP odrzuca."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        bezpieczny_url = _wymus_https(newurl)
        if urllib.parse.urlsplit(bezpieczny_url).scheme.lower() == "http":
            raise urllib.error.URLError(
                f"odrzucono przekierowanie treści na niezaufany host po HTTP: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, bezpieczny_url)


_opener = urllib.request.build_opener(_PrzekierowaniaHttps())


def _get(path, params=None, raw=False, brak_ok=False, podpowiedz_5xx=""):
    """GET z jednym ponowieniem na błąd przejściowy. raw=True: zwróć tekst (body.txt/html).
    brak_ok=True: HTTP 404 zwraca None zamiast kończyć program. podpowiedz_5xx: dopisek do
    komunikatu, gdy HTTP 5xx trwa także po ponowieniu (np. składnia wyrażenia regularnego)."""
    url = BASE + path
    if params:
        # `v not in (None, "", False)` odrzucałoby też int 0 (0 == False) — np. from=0 pierwszej strony
        q = urllib.parse.urlencode({k: v for k, v in params.items()
                                    if v is not None and v != "" and v is not False})
        if q:
            url += "?" + q
    req = urllib.request.Request(url, headers={
        "User-Agent": f"prawo-pl-uodo/{__version__} (+https://github.com/jamarpl21/prawo-pl-eli)",
        "Accept": "text/plain" if raw else "application/json"})
    for attempt in (1, 2):
        try:
            with _opener.open(req, timeout=40) as r:
                tresc = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            if e.code >= 500 and attempt == 1:
                time.sleep(2); continue
            if e.code == 404:
                if brak_ok:
                    return None
                sys.exit(f"BŁĄD HTTP 404 (nie znaleziono): {url}\n"
                         "Sprawdź sygnaturę/URN — format np. DKN.5131.9.2025 albo "
                         f"urn:ndoc:gov:pl:uodo:2025:dkn_5131_9.\n{HEDGE_BRAK}")
            if e.code in (401, 403):
                sys.exit(f"BŁĄD HTTP {e.code}: {url}\n"
                         "API UODO zaczęło wymagać autoryzacji na tym endpointcie — sprawdź "
                         "https://orzeczenia.uodo.gov.pl/api-doc/ (dotąd działało bez klucza).")
            if e.code >= 500 and podpowiedz_5xx:
                sys.exit(f"BŁĄD HTTP {e.code}: {url}\n{podpowiedz_5xx}")
            sys.exit(f"BŁĄD HTTP {e.code}: {url}")
        except Exception as e:  # noqa: BLE001
            if attempt == 1:
                time.sleep(2); continue
            sys.exit(f"BŁĄD sieci: {url} ({e})")
    if raw:
        return tresc
    try:
        return json.loads(tresc)
    except json.JSONDecodeError:
        sys.exit(f"BŁĄD: API UODO zwróciło nie-JSON dla {url} — spróbuj ponownie za chwilę.")


def _get_opcjonalnie(path, params=None, raw=False):
    """GET danych pomocniczych: każda awaria (404, sieć, 5xx) → None, bez przerywania programu."""
    try:
        return _get(path, params, raw=raw, brak_ok=True)
    except SystemExit:
        return None


def _pl(v):
    """Pole wielojęzyczne ({'pl': …}) albo zwykły string → tekst."""
    if isinstance(v, dict):
        return v.get("pl") or next(iter(v.values()), "")
    return v or ""


def _expect_list(d, what):
    if not isinstance(d, list):
        sys.exit(f"BŁĄD: API UODO zwróciło nieoczekiwaną odpowiedź ({what}).")
    return d


def _expect_dict(d, what):
    if not isinstance(d, dict):
        sys.exit(f"BŁĄD: API UODO zwróciło nieoczekiwaną odpowiedź ({what}).")
    return d


def _daty(item):
    """Lista dates[] → {use: data} dla dat podstawowych (announcement = data decyzji,
    publication = publikacja w portalu, validation). Wpisy sądowe: _kontrola_sadowa()."""
    out = {}
    for d in item.get("dates") or []:
        out[d.get("use", "")] = _data_wpisu(d)
    return out


def _data_wpisu(d):
    """Data wpisu dates[] bez białych znaków (portal miewa '2019-10-18 ' — psuje porównania)."""
    return str(d.get("date") or "").strip()


def _zakres_walidacji(d):
    """Zakres wpisu validation: tekst („w zakresie punktu 1)”) albo kod fragmentu sentencji (scope
    inny niż '*', np. n0a:bi:p1). Portal pokazuje wtedy „częściowo prawomocna” — także BEZ tekstu
    (DKN.5130.4179.2020, sprawdzone w historii portalu 2026-10-05). None = cała decyzja."""
    zakres = re.sub(r"\s+", " ", _pl(d.get("text"))).strip()
    if zakres:
        return zakres
    scope = str(d.get("scope") or "").strip()
    if scope and scope != "*":
        return f"część sentencji oznaczona w portalu kodem {scope}"
    return None


def _walidacja(item):
    """Wpis dates[] use=validation → opis z zakresem, np. '2025-04-17 (final, w zakresie punktu 1))'.
    Portal zapisuje częściową prawomocność w polach text/scope — bez nich data walidacji wygląda
    jak prawomocność całej decyzji. Zwraca (opis, zakres_tekst) albo (None, None)."""
    for d in item.get("dates") or []:
        if d.get("use") != "validation":
            continue
        zakres = _zakres_walidacji(d)
        dopisek = ", ".join(x for x in (d.get("status") or "", zakres) if x)
        return ((_data_wpisu(d) or "?") + (f" ({dopisek})" if dopisek else "")), zakres
    return None, None


def _zapytania_cbosa(meta, kontrola=None):
    """Gotowe zapytania CBOSA o orzeczenia w sprawie skargi na decyzję Prezesa UODO.

    Najpierw `cbosa.py sygnatura` dla spraw sądowych, które zna portal UODO (najpewniejsze — CBOSA
    pokazuje też orzeczenia powiązane WSA↔NSA). Po sygnaturze DKN.… CBOSA nic nie znajdzie, bo
    anonimizuje numer i dzień decyzji — ale zostawia cytat „z dnia [...] <miesiąc> <rok> r. nr [...]”
    w sentencji wyroku. Ta fraza (w cudzysłowie) + rodzaj organu UODO + WSA w Warszawie + okno od daty
    decyzji daje kilka–kilkanaście trafień; CBOSA sortuje od najnowszych i nie ma sortowania rosnąco.
    Sprawdzone na żywo 2026-10-05 — wyrok na 1. stronie: ZSOŚS.440.90.2018 → II SA/Wa 496/19
    (7 trafień, wcześniej 120), DKN.5131.42.2022 → II SA/Wa 252/24 i DKN.5131.32.2023 →
    II SA/Wa 285/24 (5 trafień z „kary”), DKN.5131.1.2025 → II SA/Wa 837/25 (6 trafień)."""
    zapytania, widziane = [], set()
    for k in kontrola or []:
        sygn = (k.get("sygnatura") or "").strip()
        if sygn and not sygn.lower().startswith("urn:") and sygn not in widziane:
            widziane.add(sygn)
            zapytania.append((f'cbosa.py sygnatura "{sygn}"',
                              f"sprawa wskazana przez portal UODO ({k.get('date') or '?'}) — "
                              "najpewniejsze; pokaże też orzeczenia powiązane (WSA↔NSA)"))
    data = _daty(meta).get("announcement", "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
        return zapytania
    fraza = f'"z dnia [...] {MIESIACE_DOPELNIACZ[int(data[5:7]) - 1]} {data[:4]} r. nr"'
    kary = " kary" if re.search(r"\bkar[aęyą]?\b", _pl(meta.get("title")), re.I) else ""
    return zapytania + [
        (f"cbosa.py szukaj '{fraza}{kary}' --organ UODO --symbol 647 --sad \"WSA Warszawa\" "
         f"--rodzaj wyrok --od {data}",
         "wyrok WSA — anonimizowany cytat daty decyzji z sentencji (zwykle kilka trafień)"),
        (f"cbosa.py szukaj '{fraza}' --organ UODO --sad \"WSA Warszawa\" --od {data}",
         "ta sama fraza bez rodzaju i symbolu — także postanowienia (odrzucenie, umorzenie, zawieszenie)"),
        (f"cbosa.py szukaj --organ UODO --sad NSA --od {data}", "skarga kasacyjna / zażalenie do NSA"),
        (f"cbosa.py szukaj --organ UODO --symbol 647 --sad \"WSA Warszawa\" --od {data}",
         "pełna lista WSA od daty decyzji (od najnowszych) — ostateczność, przejrzyj strony"),
    ]


def _sygnatura_z_urn(refid):
    """URN orzeczenia → sygnatura: urn:ndoc:court:pl:sa:2019:ii_sa-wa_1030 → 'II SA/Wa 1030/19',
    urn:ndoc:court:pl:sa:2021:iii_osk_3945 → 'III OSK 3945/21', TSUE …:c_621 → 'C-621/22'.
    Gdy nie umiemy odtworzyć — zwraca URN bez zmian."""
    refid = (refid or "").strip()
    m = re.fullmatch(r"urn:ndoc:court:pl:(sa|sp):(\d{4}):([^:]+)", refid.lower())
    if m:
        rok, reszta = m.group(2), re.sub(r"_p(_\d{8})?$", "", m.group(3))
        czl = reszta.split("_")
        if len(czl) >= 3 and czl[-1].isdigit():
            baza, _, miasto = czl[1].partition("-")
            baza = {"aca": "ACa", "pa": "Pa", "ca": "Ca"}.get(baza, baza.upper())
            if miasto:
                baza += "/" + miasto[:1].upper() + miasto[1:]
            return f"{czl[0].upper()} {baza} {czl[-1]}/{rok[2:]}"
    m = re.fullmatch(r"urn:ndoc:court:eu:tsue:(\d{4}):c_(\d+)", refid.lower())
    if m:
        return f"C-{m.group(2)}/{m.group(1)[2:]}"
    return refid


def _kontrola_sadowa(item):
    """Wpisy dates[] o use=repealed/defended/trial/other z refid orzeczenia — historia kontroli
    sądowej decyzji, którą portal zapisuje w meta.json (a body/status jej nie odzwierciedlają)."""
    out = []
    for d in item.get("dates") or []:
        use = d.get("use", "")
        refid = d.get("refid") or ""
        # „Uprawomocnienie” z refid orzeczenia też jest śladem kontroli sądowej — bez tego blok i zapytania
        # CBOSA gubiły wyrok NSA (kontrola 2026-11-13: ZSOŚS.440.8.2018 → III OSK 2986/21, status
        # wpisu nonfinal; DKN.5131.49.2021 → III OSK 251/24; DKN.5112.1.2020 → III OSK 2694/23)
        if use == "validation" and refid:
            znaczenie = ("uprawomocnienie (wpis z orzeczeniem sądu)" if d.get("status") == "final" else
                         f"wpis „Uprawomocnienie” ze statusem {d.get('status') or '?'} — NIE potwierdza "
                         "prawomocności")
        elif use in DATY_PODSTAWOWE or (not refid and use not in ("repealed", "defended", "trial")):
            continue
        else:
            znaczenie = ZNACZENIE_USE.get(use, use)
        out.append({"date": _data_wpisu(d), "use": use,
                    "znaczenie": znaczenie, "refid": refid,
                    "sygnatura": _sygnatura_z_urn(refid) if refid else "", "sad": ""})
    return out


def _uchylona(meta, kontrola):
    """Decyzja uchylona (w całości lub w części): status 'repealed' ALBO wpis use=repealed — portal
    zostawia status 'final' przy częściowym uchyleniu (np. samej kary). Wyjątek: późniejsze
    „Uprawomocnienie” (validation final) — DKN.5131.3.2021: WSA uchylił decyzję 2022-04-19, NSA
    III OSK 1830/22 uchylił ten wyrok 2025-10-01, a portal od 2025-12-11 podaje decyzję jako prawomocną."""
    if (meta.get("publication") or {}).get("status") == "repealed":
        return True
    uchylenia = [k["date"] for k in kontrola if k["use"] == "repealed"]
    if not uchylenia:
        return False
    # tylko uprawomocnienie CAŁEJ decyzji (scope '*', bez opisu zakresu) podważa uchylenie; częściowe
    # (np. „w zakresie punktu 1" po uchyleniu samej kary) zostawia uchylenie w mocy. Sprawdzone 2026-10-05
    # na wszystkich 586 decyzjach portalu: oba przypadki „uchylenie → potem uprawomocnienie całości"
    # (DKN.5131.3.2021, DKN.5131.49.2021 — NSA III OSK 251/24 „uchylono zaskarżony wyrok i oddalono
    # skargę") to decyzje utrzymane w mocy.
    wal = [_data_wpisu(d) for d in meta.get("dates") or []
           if d.get("use") == "validation" and d.get("status") == "final" and _data_wpisu(d)
           and (d.get("scope") or "*") == "*" and not d.get("text")]
    return not wal or max(uchylenia) >= max(wal)


def _uchylenie_podwazone(meta, kontrola):
    """Wpisy uchylenia, po których portal podaje uprawomocnienie — do ostrzeżenia (wcześniejsze uchylenie
    zostało najpewniej uchylone w wyższej instancji; sprawdź w CBOSA)."""
    if _uchylona(meta, kontrola):
        return []
    return [k for k in kontrola if k["use"] == "repealed"]


def _stan_prawny(meta, kontrola):
    """Faktyczny stan prawomocności decyzji wg HISTORII portalu (dates[]), nie wg publication.status.

    - API nie aktualizuje publication.status po uprawomocnieniu: DS.523.5648.2023 ma status
      „nonfinal”, a w historii „Uprawomocnienie” 2025-07-31 — portal pokazuje PRAWOMOCNA.
    - Uprawomocnienie (validation, status final) bez zakresu = cała decyzja; z zakresem (text albo
      scope ≠ '*') = częściowo.
    - „Rozpatrzenie” (trial) PO ostatnim rozstrzygnięciu (defended/repealed/uprawomocnienie) =
      sąd orzekał, a portal nie zna wyniku. Status „final” niczego wtedy nie dowodzi — portal bierze
      go z ostatniego wpisu historii, którym bywa prawomocne POSTANOWIENIE sądu (DKN.5131.32.2023:
      III OZ 542/24 „prawomocna”, a WSA II SA/Wa 285/24 z 2026-03-02 uchylił decyzję).
    Zwraca dict: status (final | czesciowo | nonfinal | repealed | nieustalony | status API),
    status_api, uprawomocnienie, zakres, otwarte (wpisy trial bez rozstrzygnięcia)."""
    status_api = (meta.get("publication") or {}).get("status") or ""
    wal = [d for d in meta.get("dates") or []
           if d.get("use") == "validation" and d.get("status") == "final" and _data_wpisu(d)]
    wal = max(wal, key=_data_wpisu) if wal else None
    rozstrzygniecia = [_data_wpisu(d) for d in meta.get("dates") or []
                       if d.get("use") in ("defended", "repealed")]
    if wal:
        rozstrzygniecia.append(_data_wpisu(wal))
    ostatnie = max(rozstrzygniecia, default="")
    otwarte = [k for k in kontrola if k["use"] == "trial" and k["date"] > ostatnie]
    zakres = _zakres_walidacji(wal) if wal else None
    # rozpatrzenie PO uchyleniu (DKN.5131.3.2021: WSA uchylił decyzję w 2022, NSA III OSK 1830/22
    # w 2025 uchylił wyrok WSA i przekazał sprawę) — uchylenie przestaje być pewne
    if otwarte:
        status = "nieustalony"
    elif _uchylona(meta, kontrola):
        status = "repealed"
    elif wal:
        status = "czesciowo" if zakres else "final"
    else:
        status = status_api
    return {"status": status, "status_api": status_api,
            "uprawomocnienie": _data_wpisu(wal) if wal else None, "zakres": zakres,
            "otwarte": otwarte, "uchylenia": [k for k in kontrola if k["use"] == "repealed"]}


def _status_stanu(stan):
    """Opis statusu do wydruku: faktyczny stan + rozbieżność z publication.status API."""
    api, st, data = stan["status_api"], stan["status"], stan["uprawomocnienie"]
    if st == "nieustalony":
        sygn = ", ".join(k["sygnatura"] or k["refid"] or "?" for k in stan["otwarte"])
        return (f"NIEUSTALONY — sąd rozpatrywał sprawę ({sygn}), portal nie podaje rozstrzygnięcia "
                f"(pole API status: „{api or '?'}” — NIE potwierdza prawomocności)")
    if st == "final" and api != "final":
        return (f"final (PRAWOMOCNA od {data} wg historii portalu — „Uprawomocnienie”; "
                f"pole API status: „{api or '?'}” jest nieaktualne)")
    if st == "czesciowo":
        return (f"CZĘŚCIOWO prawomocna (uprawomocnienie {data} tylko: {stan['zakres']}; "
                f"pole API status: {api or '?'})")
    # uchylenie z historii przy innym polu API: wiersz statusu mówił „nonfinal (NIEPRAWOMOCNA)” albo
    # „final (prawomocna wg portalu)” pod nagłówkiem „DECYZJA UCHYLONA” (kontrola 2026-11-13: 9 z 12
    # uchylonych, np. DKN.5130.3114.2020 — WSA II SA/Wa 2465/21 uchylił, pole API „nonfinal”).
    # Prawomocności WYROKU nie wywodzimy z dates[].status — to status decyzji po zdarzeniu, nie wyroku.
    if st == "repealed" and api != "repealed":
        wyroki = ", ".join(f"{k['sygnatura'] or k['refid'] or '?'} z {k['date'] or '?'}"
                           for k in stan.get("uchylenia") or [])
        return (f"UCHYLONA wg historii portalu (w całości lub w części{': ' + wyroki if wyroki else ''}); "
                f"pole API status: „{api or '?'}” nie odzwierciedla uchylenia")
    return _status_opis(api)


def _czy_decyzja(refid):
    return not refid or refid.lower().startswith(URN_UODO)


def _wskazowka_zrodla(refid, refname):
    """Rekordy powiązane (bez treści w portalu UODO) → gdzie jest ich treść."""
    r = (refid or "").lower()
    if r.startswith("urn:ndoc:court:pl:"):
        return f'(orzeczenie sądu — bez treści w portalu UODO; treść: prawo-pl-cbosa sygnatura "{refname}")'
    if r.startswith("urn:ndoc:court:eu:tsue:"):
        return f"(wyrok TSUE — bez treści w portalu UODO; treść: prawo-eu-eurlex, CELEX {refname})"
    if r.startswith("urn:ndoc:pro:pl:durp:"):
        return f"(akt prawny — bez treści w portalu UODO; treść: prawo-pl-eli, {refname})"
    if r.startswith("urn:ndoc:pro:eu:ojol:"):
        return f"(akt prawa UE — bez treści w portalu UODO; treść: prawo-eu-eurlex, CELEX {refname})"
    if r.startswith("urn:ndoc:gov:eu:edpb:"):
        return f"(wytyczne EROD {refname} — bez treści w portalu UODO; źródło: edpb.europa.eu)"
    return f"(rekord powiązany {refid} — bez treści w portalu UODO)"


def _status_opis(status):
    return f"{status or '?'}" + (f" ({STATUS_PL[status]})" if status in STATUS_PL else "")


def _refid(s):
    """Sygnatura (DKN.5131.9.2025) albo URN → URN. Rok = ostatni 4-cyfrowy człon sygnatury.
    URN-y portalu są w ASCII — polskie znaki sygnatur transliterujemy (ZSOŚS → zsoss).
    Sygnatura sądowa (II SA/Wa 1030/19, III OSK 377/23) → URN rekordu powiązanego
    (urn:ndoc:court:pl:sa:2019:ii_sa-wa_1030) — taki rekord nie ma treści w portalu."""
    s = s.strip()
    if s.lower().startswith("urn:"):
        return s.lower()
    m = re.fullmatch(r"([IVXLivxl]+)\s+([A-Za-z]+)(?:/([A-Za-zĄ-ż]+))?\s+(\d+)/(\d{2}|\d{4})", s)
    if m:
        wydz, rodzaj, miasto, nr, rr = m.groups()
        rok = rr if len(rr) == 4 else ("20" if int(rr) < 50 else "19") + rr
        typ = "sa" if rodzaj.lower() in ("sa", "sab", "osk", "oz", "ops", "gsk", "gz", "gps",
                                         "fsk", "fz", "fps", "nsa") else "sp"
        czlon = rodzaj.lower() + (f"-{miasto.lower()}" if miasto else "")
        return f"urn:ndoc:court:pl:{typ}:{rok}:{wydz.lower()}_{czlon}_{nr}"
    czlony = [c for c in re.split(r"[.\s/]+", s) if c]
    i_rok = next((i for i in range(len(czlony) - 1, -1, -1) if re.fullmatch(r"(19|20)\d{2}", czlony[i])), None)
    if i_rok is None or len(czlony) < 2:
        sys.exit(f"Nie umiem zbudować URN z {s!r}. Podaj sygnaturę (np. DKN.5131.9.2025) "
                 "albo pełny URN (urn:ndoc:gov:pl:uodo:2025:dkn_5131_9).")
    # pomijamy tylko TEN jeden człon roku — numer sprawy równy rokowi (DKN.5130.2025.2025) zostaje w URN
    reszta = "_".join(c.lower().translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))
                      for i, c in enumerate(czlony) if i != i_rok)
    return f"urn:ndoc:gov:pl:uodo:{czlony[i_rok]}:{reszta}"


def _timespan(od, do):
    return f"{od or ''},{do or ''}"


LIMIT_API = 100  # maksymalny rozmiar strony API UODO


def _limit(n, glosno=False):
    """API tnie stronę do 100 — obcinamy JAWNIE (i przed liczeniem offsetu), bo
    from = strona × limit z surowym --limit 200 pomijałby rekordy 100–199 każdej strony."""
    if glosno and n > LIMIT_API:
        print(f"UWAGA: --limit {n} obcięty do {LIMIT_API} (maksimum API); kolejne wyniki: --strona N.",
              file=sys.stderr)
    return max(1, min(n, LIMIT_API))


def _szukaj(timespan, warunek=None, limit=10, strona=0):
    """GET /documents/search/PublicDocument/{timespan}[/{warunek}] — lista dokumentów.
    timespan filtruje po dacie DECYZJI/orzeczenia (announcement), NIE po dacie publikacji."""
    sciezka = f"/documents/search/PublicDocument/{urllib.parse.quote(timespan, safe=',')}"
    podpowiedz = ""
    if warunek:
        sciezka += "/" + urllib.parse.quote(warunek, safe=":,()")
        indeks_op_wartosc = warunek.split(":", 2)
        # podpowiedź tylko, gdy wyrażenie ma znak specjalny — przy zwykłym „monitoring” 5xx to awaria
        if (indeks_op_wartosc[1:2] == ["regex"]
                and any(z in ZNAKI_SPECJALNE_REGEX for z in indeks_op_wartosc[2])):
            podpowiedz = PODPOWIEDZ_REGEX_5XX
    limit = _limit(limit)
    return _get(sciezka, {"order": "-id", "from": max(0, strona) * limit,
                          "count": limit, "fields": POLA}, podpowiedz_5xx=podpowiedz)


# Pomiar na żywo 2026-11-13 (content_pl/title_pl:regex:…): wyrażenie, którego silnik API nie umie
# skompilować, kończy się gołym HTTP 500 — tak dla „lit. f)”, „(monitoring”, „C++”, „[a”, „?a”,
# „*a”, „a\” (z końcowym ukośnikiem), „x{2,1}”. Ucieczka „\x” działa dla każdego znaku specjalnego
# (\. \( \) \[ \] \{ \} \* \+ \? \| \^ \$ \\ → HTTP 200). Silnik API NIE jest pythonowym `re`:
# kwantyfikatory zaborcze („C++”, „a*+”) i grupy atomowe „(?>…)” odrzuca, choć Python ≥ 3.11 je
# przyjmuje — dlatego sam `re.compile` nie wystarcza (wynik zależałby od wersji Pythona).
# Grupy nazwane „(?P<x>…)” też dają 500, ale to świadomy regex — zostawiamy je podpowiedzi przy 5xx.
ZNAKI_SPECJALNE_REGEX = "\\.^$*+?()[]{}|"
_ZABORCZY_LUB_ATOMOWY = re.compile(r"[*+?}]\+|\(\?>")
PODPOWIEDZ_REGEX_5XX = (
    "Warunek zawiera wyrażenie regularne (operator regex): przyczyną HTTP 5xx może być SKŁADNIA "
    "wyrażenia, a nie awaria portalu — silnik API nie jest zgodny z pythonowym (odrzuca m.in. "
    "grupy nazwane (?P<…>), kwantyfikatory zaborcze ++, grupy atomowe (?>…), \\Z i \\z oraz "
    "powtórzenia {m,n} powyżej 255). Aby szukać "
    "dosłownie, poprzedź znaki . ^ $ * + ? ( ) [ ] { } | \\ ukośnikiem odwrotnym, np. 'lit\\. f\\)'. "
    "Jeśli zwykła fraza (np. 'monitoring') też daje 5xx — to awaria portalu, spróbuj później.")

# Pomiar na żywo 2026-11-13 (ok. 90 zapytań, content_pl/title_pl:regex:…): API ZAMIENIA WZORZEC NA MAŁE
# LITERY (stąd brak rozróżniania wielkości liter; tekst najpewniej też — [[:upper:]] i \x41 dają 0) i stosuje składnię POSIX/Tcl, nie pythonową. Skutki
# bez błędu HTTP: \b (tam: znak backspace) → zawsze 0 (\bmonitor → 0, \ymonitor → trafienia); \B → \b
# → 0; \A → \a (znak dzwonka) → 0; \M → \m (początek słowa) → monitoring\M → 0; \D \S \W → \d \s \w
# po cichu ODWRÓCONE (^\S i ^\s dają po 0, choć ^. trafia; ^\W = ^\w); \Y → \y. ^ i $ działają, ale
# kotwiczą CAŁE pole: w treści (content_pl) ^monitoring → 0, a ^.{0,20}decyzj → trafienia; w tytule
# ^nałożenie działa jak należy. \Z i \z → HTTP 500. Działają: \y (granica słowa, także przy polskich
# literach: \yśrodk = środk, \ykażdego = każdego, \ydego → 0, choć „każdego” jest w 100+ decyzjach), \m, [[:<:]], [^0-9], [^[:space:]], [^[:alnum:]_], \d \s \w, klasy POSIX.
# Fraza w `szukaj`/`--tytul` jest więc przepisywana na równoważnik albo NADZBIÓR (usunięta kotwica
# tylko poszerza wynik), z komunikatem; --warunek idzie surowo i dostaje podpowiedź przy pustym wyniku.
_ZAMIANY_API = {   # konstrukcja → (zamiennik w content_pl, zamiennik w title_pl, opis)
    "\\b": ("\\y", "\\y", "\\b to w API znak backspace (zawsze 0 trafień); granica słowa w API to \\y"),
    "\\B": ("", "", "\\B zmienia się w API w \\b (zawsze 0 trafień); odpowiednika brak — usunięte"),
    "\\A": ("", "^", "\\A zmienia się w API w \\a (zawsze 0 trafień)"),
    "\\Z": ("", "$", "\\Z daje w API błąd HTTP 500"),
    "\\z": ("", "$", "\\z daje w API błąd HTTP 500"),
    "\\M": ("\\y", "\\y", "\\M zmienia się w API w \\m (początek słowa); koniec słowa: \\y"),
    "\\Y": ("", "", "\\Y zmienia się w API w \\y (granica słowa — odwrotność); usunięte"),
    "\\D": ("[^0-9]", "[^0-9]", "\\D zmienia się w API w \\d (cyfra — odwrotność)"),
    "\\S": ("[^[:space:]]", "[^[:space:]]", "\\S zmienia się w API w \\s (biały znak — odwrotność)"),
    "\\W": ("[^[:alnum:]_]", "[^[:alnum:]_]", "\\W zmienia się w API w \\w (znak słowa — odwrotność)"),
}
_KOTWICE_TRESCI = ("^ i $ kotwiczą w API początek/koniec CAŁEJ treści decyzji (nie wiersza ani słowa) "
                   "— w treści praktycznie zawsze 0 trafień")


def _zamien_pulapki(wzorzec, pole):
    """Wzorzec pythonowy → postać, która na API UODO znaczy to samo albo WIĘCEJ (zob. pomiar wyżej).
    Pomija ucieczki (\\^, \\\\b) i wnętrze klas znaków ([^0-9], [\\b]). Zwraca (wzorzec, zmiany), gdzie
    zmiany = [(konstrukcja, zamiennik, opis)]; pusty zamiennik = usunięta asercja → wynik to nadzbiór."""
    tresc = pole != "title_pl"
    out, zmiany, i, n, w_klasie = [], [], 0, len(wzorzec), False
    while i < n:
        z = wzorzec[i]
        if z == "\\" and i + 1 < n:
            tok = wzorzec[i:i + 2]
            i += 2
            if not w_klasie and tok in _ZAMIANY_API:
                w_tresci, w_tytule, opis = _ZAMIANY_API[tok]
                zam = w_tresci if tresc else w_tytule
                out.append(zam)
                zmiany.append((tok, zam, opis))
            else:
                out.append(tok)
            continue
        if w_klasie:
            if wzorzec.startswith("[:", i) and ":]" in wzorzec[i + 2:]:
                k = wzorzec.index(":]", i + 2) + 2   # klasa POSIX [:alpha:] — jej „]” nie zamyka klasy
                out.append(wzorzec[i:k])
                i = k
                continue
            w_klasie = z != "]"
            out.append(z)
            i += 1
            continue
        if z == "[":
            j = i + 1
            if j < n and wzorzec[j] == "^":
                j += 1
            if j < n and wzorzec[j] == "]":
                j += 1   # „]” tuż po „[” albo „[^” jest dosłowny
            out.append(wzorzec[i:j])
            i, w_klasie = j, True
            continue
        if z in "^$" and tresc:
            zmiany.append((z, "", _KOTWICE_TRESCI))
            i += 1
            continue
        out.append(z)
        i += 1
    return "".join(out), zmiany


def _opis_zmian(zmiany):
    widziane, czesci = set(), []
    for tok, zam, opis in zmiany:
        if tok not in widziane:
            widziane.add(tok)
            czesci.append(f"{tok} → {zam or 'usunięte'} ({opis})")
    return "; ".join(czesci)


def _nadzbior(zmiany):
    return any(not zam or tok == "\\M" for tok, zam, _ in zmiany)


def _doslownie(fraza):
    """Zabezpiecza znaki specjalne wyrażenia regularnego — fraza dopasowuje się dosłownie.
    Własna lista zamiast re.escape: ten ucieka też spację, #, &, ~, a takich ucieczek
    na API nie mierzyliśmy (a wynik ma być czytelny w komunikacie)."""
    return "".join("\\" + z if z in ZNAKI_SPECJALNE_REGEX else z for z in fraza)


def _poprawny_regex(fraza):
    """Przybliżenie składni silnika API: kompiluje się w Pythonie ORAZ (po usunięciu ucieczek
    i klas znaków) nie ma kwantyfikatora zaborczego ani grupy atomowej (zob. pomiar wyżej).
    Ucieczki dialektu API \\y \\m (oraz \\M \\Y \\z, które silnik przepisuje) Python odrzuca, a \\z
    przyjmuje dopiero od 3.14 — sprawdzamy je jak \\b, by wynik nie zależał od wersji Pythona."""
    try:
        with warnings.catch_warnings():   # klasy POSIX [[:space:]] → FutureWarning „nested set” w Pythonie
            warnings.simplefilter("ignore")
            re.compile(re.sub(r"\\(.)", lambda m: "\\b" if m.group(1) in "ymMYz" else m.group(0), fraza))
    except re.error:
        return False
    bez_ucieczek = re.sub(r"\\.|\[(?:\\.|[^\]\\])*\]", "_", fraza)
    return not _ZABORCZY_LUB_ATOMOWY.search(bez_ucieczek)


def _regex_lub_doslownie(fraza, opis, pole="content_pl"):
    """Fraza poprawna jako regex → bez zmian (świadome „monitoring|biometr” działa jak dotąd), poza
    konstrukcjami, które API rozumie inaczej (\\b, ^ w treści, \\S… — zob. _zamien_pulapki);
    niepoprawna („lit. f)”, „(monitoring”, „C++”) → dosłownie, z jednym wierszem na stderr.
    Zwraca (wzorzec wysyłany do API, lista zmian)."""
    if _poprawny_regex(fraza):
        wzorzec, zmiany = _zamien_pulapki(fraza, pole)
        if zmiany:
            print(f"UWAGA: {opis} '{fraza}' zawiera konstrukcje, które API UODO rozumie inaczej niż "
                  f"Python (zmierzone 2026-11-13): {_opis_zmian(zmiany)}. Wysyłam: '{wzorzec}'."
                  + (" Usunięta kotwica/asercja tylko POSZERZA wynik — lista może zawierać trafienia, "
                     "których oryginalna fraza by nie dopuściła (nadzbiór); sprawdź je w treści "
                     "(decyzja <sygnatura> --fragment)." if _nadzbior(zmiany) else ""),
                  file=sys.stderr)
        return wzorzec, zmiany
    doslowna = _doslownie(fraza)
    # bez !r — repr podwoiłby ukośniki i pokazał inną postać niż faktycznie wysłana
    print(f"UWAGA: {opis} '{fraza}' nie jest poprawnym wyrażeniem regularnym dla API UODO — "
          f"traktuję ją DOSŁOWNIE: '{doslowna}'.", file=sys.stderr)
    return doslowna, []


def _pulapki_warunku(warunek):
    """Surowy --warunek z regex na content_pl/title_pl: (konstrukcje-pułapki, warunek bez nich)."""
    czesci = (warunek or "").split(":", 2)
    if len(czesci) < 3 or czesci[1] != "regex" or czesci[0] not in ("content_pl", "title_pl"):
        return [], warunek
    wzorzec, zmiany = _zamien_pulapki(czesci[2], czesci[0])
    return zmiany, f"{czesci[0]}:regex:{wzorzec}"


def _wiersz(item):
    refname = item.get("refname") or item.get("refid") or "?"
    refid = item.get("refid") or ""
    daty = _daty(item)
    status = (item.get("publication") or {}).get("status", "")
    tytul = re.sub(r"\s+", " ", _pl(item.get("title"))).strip()
    opis_statusu = _status_opis(status)
    if _czy_decyzja(refid):
        opis_statusu = _status_stanu(_stan_prawny(item, _kontrola_sadowa(item)))
    print(f"  [{refname}]  (decyzja/orzeczenie {daty.get('announcement', '?')}, publikacja "
          f"{daty.get('publication', '—')})  {item.get('kind', '')}  status: {opis_statusu}")
    if tytul:
        print(f"    {tytul[:400]}{'…' if len(tytul) > 400 else ''}")
    if _czy_decyzja(refid):
        kontrola = _kontrola_sadowa(item)
        if kontrola:
            print("    kontrola sądowa: " + "; ".join(
                f"{k['znaczenie']} — {k['sygnatura'] or k['use']} ({k['date']})" for k in kontrola)
                + " → treść wyroku: prawo-pl-cbosa")
        print(f"    → decyzja {refname}")
    else:
        print(f"    {_wskazowka_zrodla(refid, refname)}")
    print()


def cmd_najnowsze(a):
    a.limit = _limit(a.limit, glosno=True)
    d = _expect_list(_szukaj(_timespan(None, None), limit=a.limit), "najnowsze dokumenty")
    if not d:   # portal ma setki dokumentów — pusta lista bez warunku to anomalia API (kod 2), nie brak
        sys.exit("BŁĄD: API UODO zwróciło pustą listę najnowszych dokumentów (bez żadnego warunku) — "
                 "to anomalia portalu, nie brak decyzji; spróbuj ponownie za chwilę.")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=2)); return
    print(f"Ostatnio WYDANE dokumenty w portalu orzeczeń UODO ({len(d)}) — API sortuje po dacie "
          "decyzji/orzeczenia (announcement), NIE po dacie publikacji w portalu\n"
          "(ostatnio opublikowane, także starsze decyzje: szukaj --pub-od RRRR-MM-DD).\n")
    for it in d:
        _wiersz(it)


def _w_zakresie(data, od, do):
    return bool(data) and (not od or data >= od) and (not do or data <= do)


def cmd_szukaj(a):
    warunki, zmiany = [], {}   # zmiany: warunek → konstrukcje przepisane przez _zamien_pulapki
    if a.warunek:
        warunki.append(a.warunek)
    for wartosc, pole, opis in ((a.fraza, "content_pl", "fraza"), (a.tytul, "title_pl", "fraza --tytul")):
        if wartosc:   # --warunek zostaje surowy (zaawansowany); fraza i tytuł — zabezpieczane
            wzorzec, zm = _regex_lub_doslownie(wartosc, opis, pole)
            warunki.append(f"{pole}:regex:{wzorzec}")
            if zm:
                zmiany[warunki[-1]] = zm
    pub_od, pub_do = a.pub_od, a.pub_do
    if not warunki and not (a.od or a.do or pub_od or pub_do):
        sys.exit("Podaj kryterium: frazę (pełnotekstowo) albo --tytul / --warunek / zakres dat "
                 "--od/--do (data decyzji) lub --pub-od/--pub-do (data publikacji).")
    pub_serwer = False
    if pub_od and not warunki:   # jeden warunek na zapytanie — wolny → filtr publikacji po stronie API
        warunki.append(f"date_publication:ge:{pub_od}"); pub_serwer = True
    if len(warunki) > 1:
        print(f"UWAGA: API UODO stosuje JEDEN warunek na zapytanie — używam: {warunki[0]!r} "
              f"(pomijam: {', '.join(repr(w) for w in warunki[1:])}).\n", file=sys.stderr)
    do = a.do
    if pub_do and (not do or pub_do < do):
        do = pub_do  # data decyzji ≤ data publikacji — bezpieczne zawężenie okna API
    a.limit = _limit(a.limit, glosno=True)
    warunek = warunki[0] if warunki else None
    pulapki_surowe, warunek_bez_pulapek = ([], None) if warunek in zmiany else _pulapki_warunku(warunek)
    if pulapki_surowe:
        print(f"UWAGA: surowy --warunek '{warunek}' zawiera konstrukcje, które API UODO rozumie inaczej "
              f"niż Python (zmierzone 2026-11-13): {_opis_zmian(pulapki_surowe)}. Wysyłam bez zmian; "
              f"odpowiednik: '{warunek_bez_pulapek}'.", file=sys.stderr)
    d = _szukaj(_timespan(a.od, do), warunek, a.limit, a.strona)
    d = _expect_list(d, "wyniki wyszukiwania")
    pobrane = len(d)
    if pub_od or pub_do:
        d = [it for it in d if _w_zakresie(_daty(it).get("publication"), pub_od, pub_do)]
    if not d:
        # tylko pusty wynik POPRAWNEGO zapytania na pierwszej stronie jest zweryfikowanym brakiem (kod 1)
        if pobrane:
            sys.exit(f"Brak wyników po filtrze daty publikacji ({pub_od or '…'}–{pub_do or '…'}) "
                     f"spośród {pobrane} pobranych rekordów tej strony. Filtr publikacji działa "
                     "po stronie klienta (API przyjmuje jeden warunek) — sprawdź kolejne strony "
                     f"(--strona {a.strona + 1}) albo zawęź --od/--do po dacie decyzji. "
                     "To NIE dowód, że takich decyzji nie ma.")
        if pulapki_surowe:
            sys.exit(f"Brak wyników, ale to ARTEFAKT zapytania, nie zweryfikowany brak: surowy --warunek "
                     f"'{warunek}' zawiera konstrukcje, które na API UODO dają fałszywe zero albo inny "
                     f"wynik niż w Pythonie: {_opis_zmian(pulapki_surowe)}. Ponów bez nich: "
                     f"--warunek '{warunek_bez_pulapek}' (albo zwykłe `szukaj \"<fraza>\"` / `--tytul`, "
                     "które przepisują je same).")
        if a.strona > 0:
            sys.exit(f"Brak wyników na stronie {a.strona} (--strona liczy od 0, po {a.limit}) — lista "
                     "skończyła się na wcześniejszej stronie. To NIE jest zweryfikowany brak trafień: "
                     "sprawdź --strona 0.")
        wyslana = (f" Wysłano do API: '{warunek}'"
                   + (f" (po zamianie konstrukcji: {_opis_zmian(zmiany[warunek])} — zapytanie znaczy "
                      "to samo albo więcej niż fraza, więc zero jest wiarygodne)" if warunek in zmiany else "")
                   + "." if warunek else "")
        raise BrakWynikow(
            "Brak wyników." + wyslana + " Fraza działa jak regex (bez rozróżniania wielkości liter) i szuka "
            "DOSŁOWNIE — a tytuły i treści są po polsku ODMIENIONE ('nałożenie kary "
            "pieniężnej', nie 'kara pieniężna'). Podaj RDZEŃ bez końcówki: 'pieniężn', "
            "'biometr', 'monitoring'. To NIE dowód, że takich decyzji nie ma.")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=2)); return
    filtry = []
    if warunek in zmiany:
        filtry.append(f"fraza wysłana do API: '{warunek}' — zamienione konstrukcje: "
                      f"{_opis_zmian(zmiany[warunek])}"
                      + (" — wynik może być NADZBIOREM (usunięta kotwica/asercja)"
                         if _nadzbior(zmiany[warunek]) else ""))
    if a.od or do:
        filtry.append(f"filtr po dacie decyzji (announcement): {a.od or '…'}–{do or '…'}")
    if pub_od or pub_do:
        filtry.append(f"filtr po dacie publikacji: {pub_od or '…'}–{pub_do or '…'} "
                      + ("(od: po stronie API; do: po stronie klienta)" if pub_serwer
                         else f"(po stronie klienta, tylko w obrębie {pobrane} pobranych rekordów)"))
    print(f"Znaleziono: {len(d)}  (strona {a.strona}, po {a.limit}; sortowanie API od najnowszych "
          "po dacie decyzji)" + ("\n  " + "; ".join(filtry) if filtry else "") + "\n")
    for it in d:
        _wiersz(it)
    if pobrane == a.limit:
        print(f"Kolejna strona: --strona {a.strona + 1}")


class _TekstZHtml(HTMLParser):
    """body.html portalu → tekst. Zachowuje numerację list (<dt>: '1.', 'a)'), odnośniki przypisów
    [n] w tekście (<sup>) i JEDEN blok przypisów (<div class="glosses">) — body.txt API gubi
    numerację i odnośniki, a przypisy dubluje."""
    BLOKI = {"div", "dd", "dt", "h1", "h2", "h3", "h4", "p", "li", "tr", "br", "table", "ul", "ol"}

    NAGLOWKI = ("h1", "h2", "h3", "h4")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.linie, self._buf, self._etykieta = [], [], None
        self._dl = []                   # stos <dl>: True = lista zagnieżdżona (wcina), False = first_level
        self._w_dt = self._w_h = False
        self._div = 0                   # głębokość <div>; przypisy od poziomu _glosy
        self._glosy = None

    @property
    def _wciecie(self):
        return sum(1 for zagniezdzona in self._dl if zagniezdzona)

    def _flush(self):
        tekst = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        self._buf = []
        if not tekst:
            return
        if self._w_dt:
            self._etykieta = tekst
            return
        if self._w_h:
            self.linie += ["", tekst, ""]
            return
        if self._etykieta:
            sep = "" if self._etykieta in ("„", "\"", "«", "»") else " "
            tekst, self._etykieta = self._etykieta + sep + tekst, None
        self.linie.append(("" if self._glosy is not None else "  " * self._wciecie) + tekst)

    def _granica(self, tag):
        """Granica bloku: wewnątrz nagłówka tylko odstęp (numer + tytuł w jednej linii)."""
        if tag in self.BLOKI:
            if self._w_h and tag not in self.NAGLOWKI:
                self._buf.append(" ")
            else:
                self._flush()

    def handle_starttag(self, tag, attrs):
        self._granica(tag)
        klasa = dict(attrs).get("class") or ""
        if tag == "div":
            self._div += 1
            if "glosses" in klasa and self._glosy is None:
                self._glosy = self._div
                self.linie += ["", "Przypisy:"]
        elif tag == "dl":
            self._dl.append("first_level" not in klasa)
        elif tag == "dt":
            self._w_dt = True
        elif tag in self.NAGLOWKI:
            self._w_h = True

    def handle_endtag(self, tag):
        self._granica(tag)
        if tag == "div":
            if self._glosy is not None and self._div <= self._glosy:
                self._glosy = None
            self._div = max(0, self._div - 1)
        elif tag == "dl" and self._dl:
            self._dl.pop()
        elif tag == "dt":
            self._w_dt = False
        elif tag in self.NAGLOWKI:
            self._w_h = False

    def handle_data(self, data):
        self._buf.append(data)

    def tekst(self):
        self._flush()
        return re.sub(r"\n{3,}", "\n\n", "\n".join(self.linie)).strip()


def _tekst_z_html(html):
    p = _TekstZHtml()
    p.feed(html or "")
    p.close()
    return p.tekst()


def _tresc(refid):
    """Treść części 0 decyzji: z body.html (numeracja list, odnośniki i pojedynczy blok
    przypisów), awaryjnie body.txt API. Zwraca (tekst, źródło)."""
    czesc = urllib.parse.quote(refid + ":0", safe=":")
    html = _get_opcjonalnie(f"/documents/public/items/{czesc}/body.html", {"lang": "pl"}, raw=True)
    if html:
        txt = _tekst_z_html(html)
        if txt:
            return txt, "body.html"
    txt = _get(f"/documents/public/items/{czesc}/body.txt", params={"lang": "pl"}, raw=True)
    return (txt or "").strip(), "body.txt"


def _rozwin_kontrole(kontrola):
    """Dla wpisów kontroli sądowej dociąga meta.json orzeczenia (sygnatura i sąd z portalu);
    bez odpowiedzi zostaje sygnatura odtworzona z URN."""
    for k in kontrola:
        if not k["refid"]:
            continue
        m = _get_opcjonalnie(f"/documents/public/items/{urllib.parse.quote(k['refid'], safe=':')}/meta.json")
        if isinstance(m, dict):
            k["sygnatura"] = m.get("refname") or k["sygnatura"]
            k["sad"] = re.sub(r"\s+", " ", _pl(m.get("name"))).strip()
    return kontrola


def _opis_otwartych(otwarte):
    """Wpisy „Rozpatrzenie” bez rozstrzygnięcia → 'II SA/Wa 285/24 — Wyrok - WSA…, 2024-10-23; …'."""
    return "; ".join(f"{k['sygnatura'] or k['refid'] or '?'}"
                     + (f" — {k['sad']}" if k.get("sad") else "") + f", {k['date'] or '?'}"
                     for k in otwarte)


def _wyjasnij_rekord_powiazany(meta, refid):
    refname = meta.get("refname") or refid
    daty = _daty(meta)
    tytul = re.sub(r"\s+", " ", _pl(meta.get("title"))).strip()
    sys.exit(f"To NIE jest decyzja Prezesa UODO, lecz rekord powiązany bez treści w portalu: "
             f"{_pl(meta.get('name')) or meta.get('kind', '?')} {refname} "
             f"(data orzeczenia/aktu: {daty.get('announcement', '?')}; URN {meta.get('refid', refid)}).\n"
             + (f"Początek sentencji/tezy z metadanych: {tytul[:400]}{'…' if len(tytul) > 400 else ''}\n"
                if tytul else "")
             + f"Pełna treść: {_wskazowka_zrodla(meta.get('refid', refid), refname)}")


def cmd_decyzja(a):
    refid = _refid(a.id)
    meta = _get(f"/documents/public/items/{urllib.parse.quote(refid, safe=':')}/meta.json", brak_ok=True)
    if meta is None:
        if not _czy_decyzja(refid):
            sys.exit(f"Nie znaleziono w portalu UODO rekordu {a.id} (URN {refid}) — to sygnatura "
                     "orzeczenia sądu, a portal UODO i tak nie ma treści wyroków. Treść: "
                     f'prawo-pl-cbosa sygnatura "{a.id}".')
        sys.exit(f"Nie znaleziono w portalu orzeczeń UODO: {a.id} (URN {refid}).\n"
                 "Sprawdź sygnaturę — format np. DKN.5131.9.2025 albo URN "
                 f"urn:ndoc:gov:pl:uodo:2025:dkn_5131_9.\n{HEDGE_BRAK}")
    meta = _expect_dict(meta, "metadane decyzji")
    if not _czy_decyzja(meta.get("refid") or refid) or meta.get("parts") == 0:
        _wyjasnij_rekord_powiazany(meta, refid)
    kontrola = _rozwin_kontrole(_kontrola_sadowa(meta))
    stan = _stan_prawny(meta, kontrola)
    otwarte = stan["otwarte"]
    # uchylenie, po którym sąd wyższej instancji znów orzekał (wynik nieznany) — nie jest pewne
    uchylona_wczesniej = _uchylona(meta, kontrola) and bool(otwarte)
    uchylona = _uchylona(meta, kontrola) and not otwarte
    txt, zrodlo = _tresc(refid)
    refname = meta.get("refname", a.id)
    pub = meta.get("publication") or {}
    uchylajace = [k for k in kontrola if k["use"] == "repealed"]
    sprawdz_otwarte = "; ".join(f'cbosa.py sygnatura "{k["sygnatura"]}"' for k in otwarte
                                if k["sygnatura"] and not k["sygnatura"].lower().startswith("urn:"))
    if getattr(a, "strict", False):
        if uchylona:
            wyroki = ", ".join(f"{k['sygnatura']} z {k['date']}" for k in uchylajace) or "wg statusu portalu"
            sys.exit(f"BŁĄD: tryb strict blokuje decyzję {refname} — UCHYLONA przez sąd (w całości "
                     f"lub w części): {wyroki}. Treść decyzji nie odzwierciedla stanu prawnego; zakres "
                     "uchylenia ustal w sentencji wyroku: "
                     + "; ".join(f'prawo-pl-cbosa sygnatura "{k["sygnatura"]}"' for k in uchylajace)
                     + ". Bez --strict decyzja wyświetli się z ostrzeżeniem.")
        if otwarte:
            sys.exit(f"BŁĄD: tryb strict blokuje decyzję {refname} — sąd rozpatrywał sprawę "
                     f"({_opis_otwartych(otwarte)}), a portal UODO nie podaje rozstrzygnięcia ani "
                     "uprawomocnienia: prawomocności nie da się potwierdzić (portal UODO może nie znać "
                     "wyroku — decyzja mogła zostać uchylona"
                     + (f"; status „{stan['status_api']}” z API tego nie wyklucza" if stan["status_api"] else "")
                     + "). Sprawdź wynik w CBOSA: " + (sprawdz_otwarte or "prawo-pl-cbosa")
                     + ". Bez --strict decyzja wyświetli się z ostrzeżeniem.")
        if not txt:
            sys.exit(f"BŁĄD: tryb strict blokuje decyzję {refname} bez zweryfikowanej pełnej treści.")
    do_zweryfikowania = stan["status"] in ("nonfinal", "czesciowo", "nieustalony")
    if a.json:
        meta["_body"] = txt
        meta["_tresc_zrodlo"] = zrodlo
        meta["_kontrola_sadowa"] = kontrola
        meta["_uchylona"] = uchylona
        meta["_stan_prawny"] = {
            "status": stan["status"], "status_api": stan["status_api"],
            "uprawomocnienie": stan["uprawomocnienie"], "zakres_uprawomocnienia": stan["zakres"],
            "rozpatrzenie_bez_rozstrzygniecia": [k["sygnatura"] or k["refid"] for k in otwarte],
            "opis": _status_stanu(stan)}
        if do_zweryfikowania:
            meta["_zapytania_cbosa"] = [k for k, _ in _zapytania_cbosa(meta, kontrola)]
        print(json.dumps(meta, ensure_ascii=False, indent=2)); return
    daty = _daty(meta)
    if uchylona:
        wyroki = ", ".join(f"{k['sygnatura']} z {k['date']}" for k in uchylajace) or "(brak wpisu wyroku w meta)"
        print(f"!!! DECYZJA UCHYLONA PRZEZ SĄD (w całości lub w części) — sprawdź zakres w wyroku {wyroki}: "
              + ("; ".join(f'prawo-pl-cbosa sygnatura "{k["sygnatura"]}"' for k in uchylajace)
                 or "prawo-pl-cbosa") + " !!!\n")
    elif _uchylenie_podwazone(meta, kontrola):
        wcz = _uchylenie_podwazone(meta, kontrola)
        print("!!! UWAGA: decyzję wcześniej UCHYLONO (" + ", ".join(f"{k['sygnatura']} z {k['date']}" for k in wcz)
              + "), ale portal UODO podaje ją później jako PRAWOMOCNĄ (uprawomocnienie "
              + f"{stan['uprawomocnienie']}) — wyrok uchylający został najpewniej uchylony w wyższej instancji. "
              "Potwierdź przebieg w CBOSA: "
              + "; ".join(f'prawo-pl-cbosa sygnatura "{k["sygnatura"]}"' for k in kontrola if k["sygnatura"])
              + " !!!\n")
    if otwarte and uchylona_wczesniej:
        wyroki = ", ".join(f"{k['sygnatura']} z {k['date']}" for k in uchylajace) or "wg statusu portalu"
        print(f"!!! STAN PRAWNY NIEUSTALONY — decyzję uchylono ({wyroki}), ale PÓŹNIEJ sąd znów orzekał w "
              f"sprawie ({_opis_otwartych(otwarte)}), a portal UODO nie podaje wyniku: sąd wyższej instancji "
              "mógł uchylić wyrok uchylający decyzję i przekazać sprawę do ponownego rozpoznania. Sprawdź "
              "w CBOSA: " + (sprawdz_otwarte or "prawo-pl-cbosa") + " !!!\n")
    elif otwarte:
        print(f"!!! STAN PRAWNY NIEUSTALONY — sąd rozpatrywał sprawę tej decyzji ({_opis_otwartych(otwarte)}), "
              "a portal UODO nie podaje rozstrzygnięcia ani uprawomocnienia. Portal UODO może nie znać "
              "wyroku — decyzja mogła zostać uchylona"
              + (" (status „final” tego nie wyklucza)" if stan["status_api"] == "final" else "")
              + ". Sprawdź wynik w CBOSA: " + (sprawdz_otwarte or "prawo-pl-cbosa") + " !!!\n")
    print(f"# {_pl(meta.get('name')) or refname}   [{refname}]")
    print(f"  URN:        {meta.get('refid', refid)}")
    inforce = "tak" if pub.get("inforce") else "nie/brak danych"
    zastrzezenie = ""
    if pub.get("inforce") and uchylona:
        zastrzezenie = " (pole nie odzwierciedla uchylenia)"
    elif pub.get("inforce") and do_zweryfikowania:
        zastrzezenie = (" (pole NIE oznacza prawomocności ani tego, że decyzja nie została zaskarżona "
                        "lub uchylona — status: " + ("NIEUSTALONY)" if otwarte else "NIEPRAWOMOCNA)"))
    print(f"  Rodzaj:     {meta.get('kind', '?')}   status: {_status_stanu(stan)}"
          f"   publication.inforce wg API: {inforce}{zastrzezenie}")
    walidacja, zakres_walidacji = _walidacja(meta)
    print(f"  Daty:       decyzja (ogłoszenie) {daty.get('announcement', '?')}, publikacja w portalu "
          f"{daty.get('publication', '?')}, walidacja {walidacja or '—'}")
    print(f"  Portal:     https://orzeczenia.uodo.gov.pl (API: {BASE}/documents/public/items/{refid}/meta.json)")
    if stan["status"] == "final" and stan["status_api"] != "final":
        print(f"  UWAGA:      pole API publication.status = „{stan['status_api'] or '?'}”, ale historia portalu "
              f"ma „Uprawomocnienie” {stan['uprawomocnienie']} bez ograniczenia zakresu — portal pokazuje "
              "PRAWOMOCNA. API nie aktualizuje tego pola po uprawomocnieniu; rozstrzyga historia.")
    if zakres_walidacji:
        print(f"  UWAGA:      prawomocność CZĘŚCIOWA wg portalu — walidacja dotyczy tylko: "
              f"„{zakres_walidacji}”; pozostała część decyzji nie jest oznaczona jako prawomocna "
              "(zwykle: zaskarżona do WSA).")
    if stan["status"] in ("nonfinal", "czesciowo"):
        print("  UWAGA:      decyzja NIEPRAWOMOCNA " + ("w części nieobjętej uprawomocnieniem "
                                                         if stan["status"] == "czesciowo" else "")
              + "(status nonfinal) — przysługuje skarga do WSA; "
              "cytuj z zastrzeżeniem (kontrola sądowa: prawo-pl-cbosa).")
        if not kontrola:
            print("              Brak wpisów kontroli sądowej w meta.json NIE oznacza, że wyroku nie ma — "
                  "portal dopisuje je z opóźnieniem.")
    if otwarte:
        print("  UWAGA:      „Rozpatrzenie” w historii portalu to orzeczenie sądu, którego WYNIKU portal nie "
              "oznacza; brak późniejszego „Uprawomocnienia” albo wpisu o utrzymaniu/uchyleniu = stan "
              "prawny decyzji nieznany portalowi. Ustal go z sentencji orzeczeń w CBOSA.")
    if do_zweryfikowania:
        zapytania = _zapytania_cbosa(meta, kontrola)
        if zapytania:
            ogl = daty.get("announcement", "")
            przyklad = (f"{MIESIACE_DOPELNIACZ[int(ogl[5:7]) - 1]} {ogl[:4]}"
                        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", ogl) else "<miesiąc> <rok>")
            print(f"  Wyrok sądu: NIE szukaj w CBOSA po numerze {refname} — CBOSA anonimizuje numer "
                  f"i dzień decyzji („z dnia [...] {przyklad} r. nr [...]”), więc zero trafień "
                  "nie dowodzi braku wyroku. Gotowe zapytania (skill prawo-pl-cbosa, scripts/):")
            for komenda, opis in zapytania:
                print(f"    {komenda}\n      ↳ {opis}")
            print("    W wynikach rozpoznasz sprawę po stronie skarżącej, kwocie kary i przedmiocie "
                  "(sentencja/uzasadnienie wyroku).")
    if kontrola:
        print("\n## Kontrola sądowa (wg meta.json portalu; treść wyroków: skill prawo-pl-cbosa)")
        for k in kontrola:
            opis = f"{k['sad']}, " if k["sad"] else ""
            print(f"  {k['date']}  {k['znaczenie']}  {opis}{k['sygnatura'] or k['refid'] or '?'}"
                  + (f'  → prawo-pl-cbosa sygnatura "{k["sygnatura"]}"' if k["sygnatura"] else ""))
        print("  (zakres uchylenia — cała decyzja czy tylko niektóre punkty, np. kara — wynika "
              "WYŁĄCZNIE z sentencji wyroku; kolejne orzeczenia, np. NSA, odnoszą się do wcześniejszego "
              "wyroku; poniżej jest tekst PIERWOTNY decyzji.)")
    tytul = _pl(meta.get("title"))
    if tytul:
        print(f"\n## Przedmiot\n{tytul.strip()}")
    print(f"\n## Treść decyzji ({len(txt)} znaków, źródło: {zrodlo})")
    if not txt:
        print("(brak treści w API — zob. portal wyżej)")
        return
    if a.fragment:
        spans = _fragmenty(txt, a.fragment)
        if not spans:   # treść pobrana, frazy w niej nie ma — zweryfikowany brak (kod 1)
            raise BrakWynikow(f"Nie znaleziono frazy {a.fragment!r} w treści ({len(txt)} znaków). Tekst jest "
                     "po polsku odmieniony — podaj RDZEŃ bez końcówki ('pieniężn' zamiast 'kara "
                     "pieniężna'). To NIE dowód, że decyzja o tym nie mówi.")
        for i, (s, e) in enumerate(spans):
            if i:
                print("\n[...]\n")
            print(txt[s:e].strip())
        print(f"\n(okna: {len(spans)} — pominięto resztę; pełna treść: bez --fragment)")
        return
    if len(txt) > 40000:
        print(f"(UWAGA: długa decyzja {len(txt)} znaków — do wycinka użyj --fragment \"<fraza>\")\n")
    print(txt)


def _fragmenty(txt, fraza, maks=6, okno=600):
    """Okna tekstu wokół wystąpień frazy (bez rozróżniania wielkości liter) — jak w saos.py."""
    low, f = txt.lower(), fraza.lower().strip()
    if not f:
        return []
    spans, p = [], low.find(f)
    while p != -1 and len(spans) < maks:
        start = max(0, p - okno // 3)
        end = min(len(txt), p + len(f) + okno)
        if spans and start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], end))
        else:
            spans.append((start, end))
        p = low.find(f, p + len(f))
    return spans


def main():
    ap = argparse.ArgumentParser(
        description="Oficjalne API Portalu Orzeczeń UODO (read-only, bez klucza): "
                    "decyzje Prezesa UODO (z treścią i historią kontroli sądowej) oraz rekordy "
                    "powiązane (orzeczenia sądów, akty prawne — same metadane).")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--json", action="store_true", help="zrzut surowego JSON")
    ap.add_argument("--strict", action="store_true",
                    help="decyzja: zakończ błędem, gdy brak pełnej treści, decyzja została "
                         "UCHYLONA przez sąd (w całości lub w części) albo sąd rozpatrywał sprawę, "
                         "a portal nie podaje rozstrzygnięcia; na listach nic nie zmienia")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("najnowsze", help="ostatnio WYDANE dokumenty (API sortuje po dacie decyzji, nie publikacji)")
    n.add_argument("--limit", type=int, default=10, help="ile wyników (1–100)")
    n.set_defaults(func=cmd_najnowsze)

    s = sub.add_parser("szukaj")
    s.add_argument("fraza", nargs="?", default=None,
                   help="wyszukiwanie pełnotekstowe (regex, bez rozróżniania wielkości liter)")
    s.add_argument("--tytul", help="fraza w tytule/przedmiocie decyzji (regex)")
    s.add_argument("--warunek", help='surowy warunek API: "indeks:operator:wartość", '
                                     'np. "publicator_subtype:eq:uodo" (operatory: eq ne lt gt le ge in glob regex)')
    s.add_argument("--od", help="data DECYZJI/orzeczenia (announcement) od (RRRR-MM-DD) — tak filtruje API; "
                                "to NIE jest data publikacji w portalu")
    s.add_argument("--do", help="data DECYZJI/orzeczenia (announcement) do (RRRR-MM-DD)")
    s.add_argument("--pub-od", dest="pub_od", help="data PUBLIKACJI w portalu od (RRRR-MM-DD); po stronie API, "
                                                    "gdy nie ma innego warunku, inaczej tylko w obrębie pobranej strony")
    s.add_argument("--pub-do", dest="pub_do", help="data PUBLIKACJI w portalu do (RRRR-MM-DD); filtr po stronie klienta")
    s.add_argument("--limit", type=int, default=10, help="ile wyników (1–100)")
    s.add_argument("--strona", type=int, default=0, help="numer strony (od 0)")
    s.set_defaults(func=cmd_szukaj)

    d = sub.add_parser("decyzja")
    d.add_argument("id", help="sygnatura (DKN.5131.9.2025) albo URN (urn:ndoc:gov:pl:uodo:2025:dkn_5131_9)")
    d.add_argument("--fragment", help='wytnij okna wokół frazy w treści — podawaj RDZEŃ, np. "pieniężn"')
    d.set_defaults(func=cmd_decyzja)

    # Flagi globalne działają też PO komendzie (modele piszą je właśnie tam); SUPPRESS sprawia,
    # że brak flagi w subparserze nie kasuje wartości podanej przed komendą
    for p in sub.choices.values():
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="zrzut surowego JSON")
        p.add_argument("--strict", action="store_true", default=argparse.SUPPRESS,
                       help="decyzja: zakończ błędem przy braku treści, uchyleniu przez sąd albo "
                            "rozpatrzeniu sądowym bez rozstrzygnięcia w portalu")

    a = ap.parse_args()   # błędy argparse: SystemExit(2), --help/--version: SystemExit(0) — bez zmian
    try:
        a.func(a)
    except BrakWynikow as e:   # zweryfikowany brak — jedyna droga do kodu 1
        print(e.code, file=sys.stderr)
        sys.exit(1)
    except SystemExit as e:
        if e.code is None or isinstance(e.code, int):
            raise
        print(e.code, file=sys.stderr)   # sys.exit("tekst"): błąd, blokada --strict, artefakt → kod 2
        sys.exit(2)
    except Exception as e:  # noqa: BLE001 — nieprzewidziany wyjątek nigdy nie może wyglądać jak „brak”
        print(f"BŁĄD: nieoczekiwany błąd helpera uodo.py: {e!r} — to NIE jest brak wyników; "
              "spróbuj ponownie, a przy powtórce zgłoś błąd.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
