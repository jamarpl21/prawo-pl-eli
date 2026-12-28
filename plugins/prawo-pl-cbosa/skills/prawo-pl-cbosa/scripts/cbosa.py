#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Helper do CBOSA — Centralnej Bazy Orzeczeń Sądów Administracyjnych (https://orzeczenia.nsa.gov.pl).
Tylko biblioteka standardowa Pythona (urllib/re/json) — brak zależności pip.
Operacje WYŁĄCZNIE read-only (publiczne strony, bez logowania).

CBOSA to urzędowa baza orzecznictwa SĄDÓW ADMINISTRACYJNYCH: NSA i 16 WSA (~2,4 mln orzeczeń
od 2004 r., wybrane starsze). CBOSA NIE MA oficjalnego API — ten silnik czyta publiczne strony
HTML wyszukiwarki (/cbo/search) i orzeczeń (/doc/{id}) z throttlingiem >=0,5 s między żądaniami.
Zmiana układu stron CBOSA może wymagać aktualizacji silnika. Orzecznictwo SN/TK/sądów
powszechnych/KIO bierz z SAOS (skill prawo-pl-saos); treść przepisów z ELI (prawo-pl-eli).

Komendy:
  szukaj ["<fraza>"] [--sad NSA|"WSA Warszawa"] [--sygnatura S] [--rodzaj wyrok|postanowienie|uchwala]
         [--symbol 6119] [--organ UODO|"<rodzaj skarżonego organu>"] [--sedzia N]
         [--haslo H] [--akt A] [--przepis "art. 15 ust. 1"] [--prawomocne | --nieprawomocne]
         [--z-uzasadnieniem]
         [--od RRRR-MM-DD] [--do RRRR-MM-DD] [--strona N]
  orzeczenie <doc_id | numer> [--fragment "<fraza>"] [--potwierdz]
                                                pełne orzeczenie: metadane, sentencja, uzasadnienie
  sygnatura <sygnatura...>                      znajdź orzeczenie po sygnaturze
  baza zbuduj [--katalog DIR] [--plik ARCHIWUM]  lokalna kopia bazy z urzędowego pliku NSA
  baza stan | aktualizuj | usun                 stan kopii, odświeżenie, usunięcie
szukaj, orzeczenie, sygnatura: --zrodlo auto|siec|kopia (domyślnie auto)
Globalnie: --json  (zrzut sparsowanych danych jako JSON zamiast podsumowania; działa przed
                    komendą i po niej)
           --strict  (blokuje wynik, gdy nie udało się zweryfikować aktualności lub kompletności:
                      TLS niezweryfikowany, nierozpoznana strona, orzeczenie NIEPRAWOMOCNE albo
                      bez oznaczenia prawomocności na stronie CBOSA, treść z kopii bez potwierdzenia
                      w sieci, lista z samej kopii starszej niż 14 dni)

Kody wyjścia: 0 = jest wynik; 1 = ZWERYFIKOWANY brak (zero trafień `szukaj` / `sygnatura` na rozpoznanej
stronie wyników CBOSA, a gdy jest lokalna kopia — także w niej; albo frazy --fragment nie ma w uzasadnieniu
pobranym z sieci); 2 = wszystko inne (sieć, brak trafień w samych danych lokalnych,
awaria serwera, strona „Błąd przy szukaniu orzeczeń”, odrzucone zapytanie, zły argument, nieistniejący
doc_id, zero dla numeru decyzji organu, --fragment bez uzasadnienia, blokada --strict, nieprzewidziany
błąd). Przy kodzie innym niż 0 stdout jest pusty (także z --json), komunikat idzie na stderr.

Pokrycie: pierwszy wiersz wydruku i klucz JSON `pokrycie` mówią, skąd jest wynik:
  cbosa        z sieci
  cbosa+kopia  z sieci, uzupełniony lokalną kopią bazy NSA (albo CBOSA dała zero, a trafienia są z kopii)
  kopia        z samej lokalnej kopii: CBOSA niedostępna, --zrodlo kopia albo `orzeczenie <numer>`
  pamiec       z pamięci podręcznej
Lokalna kopia (`baza zbuduj`) nie zastępuje działającej wyszukiwarki: `szukaj` i `sygnatura` zawsze pytają
CBOSA i dopisują do pozycji `numer` rekordu, pod którym `orzeczenie <numer>` pokaże treść z kopii bez sieci.
Kopia nie jest pełnym odbiciem CBOSA: nie ma orzeczeń opublikowanych po dacie stanu, plik NSA pomija ok. 3%
orzeczeń dostępnych w CBOSA (orzeczeń NSA ok. 7%), nie ma w nim też prawomocności (potwierdza ją
--potwierdz). Brak trafień w kopii nie znaczy więc, że orzeczenia nie ma (nigdy kod 1).
Pamięć (<katalog danych>/pamiec.sqlite) trzyma orzeczenia pobrane wcześniej komendą `orzeczenie` i działa
tylko, gdy CBOSA jest niedostępna: `orzeczenie` i `sygnatura` pokazują z niej zapisaną treść z ostrzeżeniem
(z --strict: kod 2), `szukaj` nigdy z niej nie korzysta, a brak wpisu też nie daje kodu 1.
Zmienne środowiska: CBOSA_DANE (katalog danych, domyślnie ~/.prawo-pl-cbosa), CBOSA_BAZA (katalog
lokalnej kopii, domyślnie <katalog danych>/baza), CBOSA_BEZ_PAMIECI=1
(wyłącza pamięć), CBOSA_PAMIEC_MB (limit, domyślnie 200; usuwane są najstarsze wpisy),
CBOSA_INSECURE_TLS=1 (zgoda na niezweryfikowany TLS; takiej treści pamięć nie zapisuje).

Anonimizacja: CBOSA zastępuje w treści numery i dni decyzji organów („decyzja z [...] marca 2025 r.
nr [...]") — znak sprawy organu (np. DKN.5131.1.2025) NIE jest wyszukiwalny; wyrok w sprawie skargi
na decyzję znajdziesz po rodzaju skarżonego organu (--organ), symbolu sprawy, sądzie i oknie dat.

Prawomocność: strona /doc/{id} niesie w wierszu „Data orzeczenia" kursywę „orzeczenie prawomocne"
/ „orzeczenie nieprawomocne". Silnik ją parsuje (pole JSON `prawomocne`: true/false/null) — lista
wyników wyszukiwarki tego oznaczenia NIE ma, więc flaga jest dostępna tylko przez `orzeczenie`.
"""
import sys, os, json, re, time, argparse, ssl, socket, calendar, contextlib, functools, html as html_mod
import datetime, email.utils, pathlib, queue, shutil, tarfile, threading, unicodedata, zlib
import urllib.request, urllib.parse, urllib.error, http.client, http.cookiejar
try:
    import sqlite3
except ImportError:  # Python zbudowany bez sqlite3: nie ma lokalnej kopii ani pamięci, sieć działa normalnie
    sqlite3 = None

__version__ = "2.8.1"  # trzymaj w zgodzie z plugin.json (sprawdza tools/validate.py)
BASE = "https://orzeczenia.nsa.gov.pl"
CONTENT_HOSTS = ("orzeczenia.nsa.gov.pl",)


class VerificationUnknown(RuntimeError):
    """Zapytanie nie pozwoliło ustalić, czy dane istnieją.

    `porada` — co zrobić dalej (zależy od przyczyny: blokada środowiska, brak sieci, awaria
    serwera CBOSA); main() dopisuje ją do komunikatu zamiast ogólnego „spróbuj ponownie"."""

    def __init__(self, *args, porada=None):
        super().__init__(*args)
        self.porada = porada


class BrakWynikow(SystemExit):
    """ZWERYFIKOWANY brak wyników → kod wyjścia 1: CBOSA zwróciła rozpoznaną stronę wyników z zerem
    trafień („Nie znaleziono orzeczeń…”) albo frazy --fragment nie ma w pobranym uzasadnieniu.
    Każde inne zakończenie z komunikatem (zwykłe sys.exit("tekst")) main() zamienia na kod 2.

    Dlaczego osobna klasa: do wersji 2.4.0 włącznie każde sys.exit("tekst") dawało kod 1, więc awaria serwera
    CBOSA, zły argument, nieistniejący doc_id, zero dla zanonimizowanego numeru decyzji organu i
    blokada --strict wyglądały dla skryptu tak samo jak „nie ma takiego orzeczenia”. Mechanizm jak
    w saos.py i uodo.py: 0 = wynik, 1 = zweryfikowany brak, 2 = wszystko inne."""


def _wymus_https(url):
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    dozwolony = any(host == allowed or host.endswith("." + allowed)
                    for allowed in CONTENT_HOSTS)
    if parsed.scheme.lower() == "http" and dozwolony:
        return "https" + url[len(parsed.scheme):]
    return url


class _PrzekierowaniaHttps(urllib.request.HTTPRedirectHandler):
    """Podnosi HTTP na hostach treści CBOSA, a obce cele HTTP odrzuca."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        bezpieczny_url = _wymus_https(newurl)
        if urllib.parse.urlsplit(bezpieczny_url).scheme.lower() == "http":
            raise urllib.error.URLError(
                f"odrzucono przekierowanie treści na niezaufany host po HTTP: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, bezpieczny_url)

# Miasta WSA (klucz bez diakrytyków) → końcówka pełnej nazwy z formularza CBOSA.
# Wartości pola 'sad' to PEŁNE nazwy sądów — wartość spoza listy CBOSA po cichu zwraca 0 wyników.
_WSA = {
    "bialystok": "w Białymstoku", "bydgoszcz": "w Bydgoszczy", "gdansk": "w Gdańsku",
    "gliwice": "w Gliwicach", "gorzow": "w Gorzowie Wlkp.", "kielce": "w Kielcach",
    "krakow": "w Krakowie", "lublin": "w Lublinie", "lodz": "w Łodzi",
    "olsztyn": "w Olsztynie", "opole": "w Opolu", "poznan": "w Poznaniu",
    "rzeszow": "w Rzeszowie", "szczecin": "w Szczecinie", "warszawa": "w Warszawie",
    "wroclaw": "we Wrocławiu",
}
# Rodzaj skarżonego organu (pole formularza „rodzaj_organu", słownik /cbo/servlet/slownik?sl=rodzaj_organu).
# CBOSA dopasowuje wartość jako fragment nazwy — sprawdzone na żywo 2026-10-05: sprawy Prezesa UODO są
# opisane przeważnie jako „Generalny Inspektor Ochrony Danych Osobowych" (nazwa sprzed 2018 r.),
# a nieliczne jako „Prezes Urzędu Ochrony Danych Osobowych" — fragment wspólny łapie obie nazwy.
_ORGANY = {"UODO": "Ochrony Danych Osobowych", "PUODO": "Ochrony Danych Osobowych",
           "GIODO": "Ochrony Danych Osobowych", "PREZES UODO": "Ochrony Danych Osobowych"}
_RODZAJE = {"WYROK": "Wyrok", "POSTANOWIENIE": "Postanowienie",
            "UCHWAŁA": "Uchwała", "UCHWALA": "Uchwała"}


def _ascii(s):
    return s.lower().translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))


def _sad(s):
    """Alias sądu → pełna nazwa z formularza CBOSA (NSA, 'WSA Warszawa', pełna nazwa)."""
    if not s:
        return "dowolny"
    raw = s.strip()
    if raw.lower() == "dowolny":
        return "dowolny"
    if raw.upper() == "NSA":
        return "Naczelny Sąd Administracyjny"
    low = _ascii(raw)
    if low.startswith(("naczelny", "wojewodzki", "nsa oz", "nsa w warszawie")):
        return raw  # pełna nazwa z formularza CBOSA (także historyczne ośrodki zamiejscowe NSA)
    miasto = re.sub(r"^(wsa|wojewodzki sad administracyjny)?\s*(we?\s+)?", "", low).strip().rstrip(".")
    for klucz, koncowka in _WSA.items():
        if miasto == klucz or miasto.startswith(klucz):
            return "Wojewódzki Sąd Administracyjny " + koncowka
    sys.exit(f"Nieznany sąd: {s!r}. Użyj: NSA albo WSA <miasto> (np. \"WSA Warszawa\"), "
             f"albo pełnej nazwy z formularza CBOSA. Miasta WSA: {', '.join(sorted(_WSA))}.")


def _rodzaj(s):
    if not s:
        return "dowolny"
    r = _RODZAJE.get(s.strip().upper())
    if not r:
        sys.exit(f"Nieznany rodzaj orzeczenia: {s!r}. Użyj: wyrok, postanowienie, uchwala.")
    return r


def _organ(s):
    """Alias organu (UODO/GIODO) → fragment nazwy rodzaju organu w CBOSA; inne wartości bez zmian."""
    if not s:
        return ""
    raw = re.sub(r"\s+", " ", s.strip())
    return _ORGANY.get(raw.upper(), raw)


# Znak sprawy organu administracji (DKN.5131.1.2025, ZSPR.421.2.2019, DS.523.1.2024): człony po
# kropkach, zakończone rokiem, bez „/" (sygnatury sądowe mają postać „II SA/Wa 837/25").
_ZNAK_ORGANU = re.compile(r"[A-ZĄĆĘŁŃÓŚŹŻ]{2,}[A-ZĄĆĘŁŃÓŚŹŻ0-9-]*(?:\.[A-Za-z0-9-]+)+\.(?:19|20)\d{2}")


def _znak_organu(*teksty):
    """Pierwszy znak sprawy organu znaleziony w podanych tekstach (fraza, sygnatura) albo None."""
    for t in teksty:
        m = _ZNAK_ORGANU.search(t or "")
        if m:
            return m.group(0)
    return None


def _uwaga_anonimizacja(znak, od=None):
    """Zero trafień dla znaku sprawy organu NIE jest zweryfikowanym brakiem wyroku."""
    rok = znak.rsplit(".", 1)[-1]
    od = od or f"{rok}-01-01"
    return (f"Brak wyników dla {znak!r} — ale to NIE dowodzi braku wyroku. {znak!r} wygląda na znak "
            "sprawy ORGANU (numer decyzji), a CBOSA anonimizuje w treści numery i dni decyzji "
            "(„decyzja z [...] marca 2025 r. nr [...]”), więc wyszukiwanie po tym numerze nie działa.\n"
            "Szukaj wyroku po skarżonym organie, symbolu, sądzie i oknie dat od daty decyzji, np. dla "
            "decyzji Prezesa UODO (skargi rozpoznaje WSA w Warszawie, symbol 647):\n"
            f'  cbosa.py szukaj --organ UODO --symbol 647 --sad "WSA Warszawa" --rodzaj wyrok --od {od}\n'
            f"  cbosa.py szukaj --organ UODO --sad NSA --od {od}   (skarga kasacyjna)\n"
            "Zawęź frazą z decyzji (miesiąc i rok jej wydania w cudzysłowie, kwota, przedmiot). "
            "Dla decyzji UODO gotowe zapytania poda: uodo.py decyzja <sygnatura>.")


def _data(s, koniec=False):
    """--od/--do → RRRR-MM-DD. Formularz CBOSA przyjmuje WYŁĄCZNIE ten format (inny zwraca
    stronę błędu bez wyników, nie do odróżnienia od przeciążenia). Skróty RRRR i RRRR-MM
    uzupełniamy do początku okresu (--od) albo jego końca (--do)."""
    if not s:
        return ""
    t = s.strip().replace(".", "-").replace("/", "-")
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", t)
    if not m:
        sys.exit(f"Nieprawidłowa data: {s!r}. Format RRRR-MM-DD (np. 2024-01-31); "
                 "można też podać sam rok (2024) albo rok z miesiącem (2024-01).")
    rok, mies, dzien = m.group(1), m.group(2), m.group(3)
    mm = int(mies) if mies else (12 if koniec else 1)
    if not 1 <= mm <= 12:
        sys.exit(f"Nieprawidłowa data: {s!r} — miesiąc poza zakresem. Format RRRR-MM-DD.")
    ostatni = calendar.monthrange(int(rok), mm)[1]
    dd = int(dzien) if dzien else (ostatni if koniec else 1)
    if not 1 <= dd <= ostatni:
        sys.exit(f"Nieprawidłowa data: {s!r} — nie ma takiego dnia. Format RRRR-MM-DD.")
    return f"{rok}-{mm:02d}-{dd:02d}"


# ── Diagnoza błędów transportu ──────────────────────────────────────────────────────────
# Dawniej KAŻDY błąd sieci kończył się dopiskiem „serwer CBOSA ucina połączenia" — także blokada
# proxy piaskownicy i brak DNS, co odsyłało użytkownika do czekania na naprawę serwera, który działał.
PROXY, BRAK_SIECI, SERWER, TIMEOUT, INNY = "proxy", "brak_sieci", "serwer", "timeout", "inny"
_WZORCE_PROXY = ("tunnel connection failed", "proxy")
_WZORCE_BRAK_SIECI = ("getaddrinfo", "nodename nor servname", "name or service not known",
                      "temporary failure in name resolution", "no address associated",
                      "connection refused", "network is unreachable", "no route to host",
                      "host is unreachable")
_WZORCE_SERWER = ("remote end closed", "connection reset", "broken pipe", "connection aborted",
                  "eof occurred in violation", "unexpected eof", "incompleteread",
                  "remotedisconnected", "badstatusline")


def _diagnoza(e):
    """Błąd transportu → PROXY / BRAK_SIECI / SERWER / TIMEOUT / INNY.

    urllib owija błędy gniazda w URLError(reason=<OSError>) — rozpakowujemy `reason`. Przy
    ustawionym proxy (zmienne HTTP(S)_PROXY albo systemowe) brak połączenia to też sprawa
    środowiska: łączymy się wtedy z proxy, a nie z CBOSA."""
    if isinstance(e, urllib.error.HTTPError):
        return SERWER if e.code >= 500 else INNY
    przyczyna = getattr(e, "reason", None) if isinstance(e, urllib.error.URLError) else e
    if not isinstance(przyczyna, BaseException):
        przyczyna = e
    opis = f"{type(przyczyna).__name__} {przyczyna} {e}".lower()
    if any(w in opis for w in _WZORCE_PROXY):
        return PROXY
    if isinstance(przyczyna, (socket.timeout, TimeoutError)) or "timed out" in opis:
        return TIMEOUT
    if isinstance(przyczyna, (socket.gaierror, ConnectionRefusedError)) \
            or any(w in opis for w in _WZORCE_BRAK_SIECI):
        try:
            proxy = bool(urllib.request.getproxies())
        except Exception:  # noqa: BLE001
            proxy = False
        return PROXY if proxy else BRAK_SIECI
    if isinstance(przyczyna, (http.client.RemoteDisconnected, http.client.IncompleteRead,
                              http.client.BadStatusLine, ConnectionResetError,
                              ConnectionAbortedError, BrokenPipeError, ssl.SSLEOFError,
                              ssl.SSLZeroReturnError)) \
            or any(w in opis for w in _WZORCE_SERWER):
        return SERWER
    return INNY


def _blad_transportu(url, e, rodzaj):
    """VerificationUnknown z prawdziwą diagnozą błędu transportu i poradą dla użytkownika."""
    godz = time.strftime("%H:%M")
    if rodzaj == PROXY:
        return VerificationUnknown(
            f"blokada środowiska, nie awaria CBOSA: proxy/zapora odrzuca połączenie z "
            f"orzeczenia.nsa.gov.pl ({e})",
            porada="Ponawianie nic nie da — to ustawienie środowiska (np. lista dozwolonych hostów "
                   "piaskownicy albo proxy firmowe). Zgłoś: „CBOSA zablokowana w tym środowisku "
                   "(proxy)”; nie obchodź blokady innym narzędziem do pobierania stron.")
    if rodzaj == BRAK_SIECI:
        return VerificationUnknown(
            f"brak sieci w tym środowisku — nie da się nawiązać połączenia z orzeczenia.nsa.gov.pl "
            f"(DNS albo połączenie odrzucone; {e})",
            porada="To problem łączności środowiska, nie serwera CBOSA — sprawdź połączenie "
                   "z internetem / DNS i ponów.")
    if rodzaj == TIMEOUT:
        return VerificationUnknown(
            f"przekroczony czas oczekiwania na odpowiedź ({url}; {e}) — serwer CBOSA odpowiada "
            "wolno albo łącze jest niestabilne",
            porada=f"Ponów za kilka minut (stan o {godz}); jeśli się powtarza, zgłoś: „CBOSA nie "
                   f"odpowiada (sprawdzono o {godz})”.")
    if rodzaj == SERWER:
        return VerificationUnknown(
            f"awaria po stronie serwera CBOSA — połączenie zrywane zaraz po nawiązaniu albo "
            f"błąd 5xx mimo ponawiania przez ~26 s ({url}; {e})",
            porada=f"Ponów za kilka–kilkanaście minut. Zgłoś: „CBOSA niedostępne (sprawdzono o "
                   f"{godz})”; CBOSA ma też codzienne krótkie okno serwisowe ok. 21:00. To nie "
                   "błąd skilla — nie obchodź go własnym pobieraniem stron.")
    return VerificationUnknown(f"błąd sieci: {url} ({e})")


# ── HTTP: throttling, ciasteczka sesji (paginacja), jawny opt-in TLS ────────────────────
_jar = http.cookiejar.CookieJar()
_ostatnie = [0.0]
_transport_tls_verified = True


def _dane_z_transportem(dane):
    """Dodaje do wyniku JSON stan uwierzytelnienia transportu w tym przebiegu."""
    return {**dane, "transport_tls_verified": _transport_tls_verified}


def _uwaga_o_transporcie():
    if _transport_tls_verified:
        return ""
    return ("UWAGA: transport TLS nie został zweryfikowany (CBOSA_INSECURE_TLS=1). "
            "Treść nie jest uwierzytelniona i przed cytowaniem wymaga sprawdzenia "
            "w innym źródle.")


def _drukuj_uwage_o_transporcie():
    uwaga = _uwaga_o_transporcie()
    if uwaga:
        print(uwaga + "\n")


def _z_uwaga_o_transporcie(komunikat):
    uwaga = _uwaga_o_transporcie()
    return f"{uwaga}\n{komunikat}" if uwaga else komunikat


def _sprawdz_transport_strict(a):
    if getattr(a, "strict", False) and not _transport_tls_verified:
        raise VerificationUnknown(
            "tryb strict odrzuca wynik pobrany bez weryfikacji certyfikatu TLS")


def _kto(d):
    return d.get("sygnatura") or d.get("doc_id") or d.get("numer")


def _sprawdz_prawomocnosc_strict(a, d):
    """--strict a prawomocność: CBOSA sama oznacza orzeczenie jako (nie)prawomocne. Orzeczenie
    NIEPRAWOMOCNE mogło zostać uchylone w wyższej instancji — strict nie zwraca takiej treści.
    Brak oznaczenia (None) = aktualność niepotwierdzona — strict też blokuje (jawnie, nie
    jako „awaria": to nie jest błąd przejściowy, więc nie przez VerificationUnknown)."""
    if not getattr(a, "strict", False):
        return
    if d.get("prawomocne") is False:
        sys.exit(_z_uwaga_o_transporcie(
            f"BŁĄD (strict): {_kto(d)} — orzeczenie nieprawomocne — tryb "
            "strict nie zwraca treści, której aktualność nie jest potwierdzona; bez --strict "
            "dostaniesz tekst z ostrzeżeniem. Sprawdź orzeczenie powiązane (WSA ↔ NSA): "
            + (", ".join(p["opis"] + (f" [{p['doc_id']}]" if p.get("doc_id") else "")
                         for p in d.get("powiazane") or [])
               or "brak sygnatur powiązanych na stronie CBOSA") + f". Źródło: {d['url']}"))
    if d.get("prawomocne") is None:
        sys.exit(_z_uwaga_o_transporcie(
            f"BŁĄD (strict): {_kto(d)} — {_opis_braku_oznaczenia(d)} "
            "— tryb strict nie potwierdza aktualności takiej treści; bez --strict dostaniesz tekst "
            f"z adnotacją. Sprawdź w przeglądarce: {d['url']}"))


def _opis_braku_oznaczenia(d):
    if d.get("prawomocnosc") == "":
        return ("CBOSA nie podaje prawomocności tego orzeczenia (pole przy dacie orzeczenia jest "
                "puste — tak bywa przy postanowieniach wpadkowych i świeżych orzeczeniach)")
    return ("na stronie CBOSA nie znaleziono oznaczenia „orzeczenie prawomocne / nieprawomocne” "
            "(zmiana układu strony?)")


def _ponow(url, e, odstep):
    """Po błędzie transportu: True = odczekaj `odstep` i ponów; inaczej VerificationUnknown.

    Blokada proxy jest deterministyczna — bez ponawiania. Brak sieci/DNS — jedna krótka próba
    (chwilowa czkawka łącza). Zerwane połączenia, timeouty i błędy nierozpoznane — pełne ~26 s
    ponawiania (CBOSA miewa kilkunastosekundowe okna, w których ucina połączenia)."""
    rodzaj = _diagnoza(e)
    if odstep is None or rodzaj == PROXY or (rodzaj == BRAK_SIECI and odstep != 2):
        raise _blad_transportu(url, e, rodzaj) from e
    time.sleep(odstep)
    return True


def _fetch(path, data=None):
    """GET/POST strony CBOSA (HTML). Throttling >=0,5 s; ponowienia z rosnącym odstępem.
    Zwraca pobrany HTML jako FOUND; UNKNOWN przekazuje przez VerificationUnknown.
    VERIFIED_ABSENT ustala dopiero parser _wyniki z poprawnej strony CBOSA.

    CBOSA miewa kilkunastosekundowe okna, w których ucina połączenia bez odpowiedzi — stąd
    łącznie ~26 s ponawiania (za krótkie okno ponowień = fałszywy raport „skill nie działa").
    CBOSA może serwować łańcuch certyfikatów, którego część systemów nie potrafi zweryfikować.
    Domyślnie taki błąd daje UNKNOWN. Dopiero CBOSA_INSECURE_TLS=1 pozwala ponowić żądanie bez
    weryfikacji; wynik jawnie niesie wtedy stan nieuwierzytelnionego transportu."""
    global _transport_tls_verified
    url = BASE + path
    body = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
    headers = {
        "User-Agent": f"Mozilla/5.0 (compatible; prawo-pl-cbosa/{__version__}; "
                      f"+https://github.com/jamarpl21/prawo-pl-eli)",
        "Accept-Language": "pl-PL,pl;q=0.9",
    }
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    # Kontekst jest lokalny dla jednego pobrania. Jawny opt-in nie zatruwa kolejnych
    # wywołań _fetch w tym samym procesie ustawieniem CERT_NONE.
    ssl_ctx = ssl.create_default_context()
    insecure_tls = False
    # odstęp przed kolejną próbą; None = ostatnia zwykła próba (dalej już błąd)
    for odstep in (2, 4, 8, 12, None):
        # Wewnętrzna pętla gwarantuje jedną realną, natychmiastową próbę po zmianie
        # kontekstu, nawet jeśli błąd certyfikatu wystąpił w ostatnim obiegu pętli zewnętrznej.
        while True:
            czekaj = 0.5 - (time.time() - _ostatnie[0])
            if czekaj > 0:
                time.sleep(czekaj)
            _ostatnie[0] = time.time()
            opener = urllib.request.build_opener(
                _PrzekierowaniaHttps(),
                urllib.request.HTTPSHandler(context=ssl_ctx),
                urllib.request.HTTPCookieProcessor(_jar))
            req = urllib.request.Request(url, data=body, headers=headers)
            if insecure_tls:
                _transport_tls_verified = False
            try:
                with opener.open(req, timeout=40) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code >= 500 and odstep is not None:
                    time.sleep(odstep)
                    break
                if e.code in (404, 410) and path.startswith("/doc/"):
                    # CBOSA odpowiada 410 (Gone) dla nieistniejącego doc_id — błąd identyfikatora,
                    # a nie awaria; "spróbuj ponownie" odsyłałoby użytkownika w nieskończoną pętlę.
                    # Kod 2 (jak nieistniejące id w saos.py): kod 1 jest tylko dla zera wyszukiwania
                    sys.exit(_z_uwaga_o_transporcie(
                        f"BŁĄD: nie ma orzeczenia o id {path[len('/doc/'):]!r} w CBOSA "
                        f"(HTTP {e.code}) — zły albo nieaktualny identyfikator, nie awaria serwera. "
                        "doc_id bierz z komendy szukaj albo sygnatura."))
                if e.code >= 500:
                    raise _blad_transportu(url, f"HTTP {e.code}", SERWER) from e
                raise VerificationUnknown(f"HTTP {e.code}: {url}") from e
            except urllib.error.URLError as e:
                if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                    # Domyślnie odmawiamy; obniżenie wymaga jawnej decyzji operatora.
                    if os.environ.get("CBOSA_INSECURE_TLS") != "1":
                        raise VerificationUnknown(
                            f"błąd weryfikacji certyfikatu TLS: {url} ({e.reason}). "
                            "Treść z niezweryfikowanego połączenia nie nadaje się do cytowania. "
                            "Jeśli świadomie akceptujesz to ryzyko (np. znany problem po stronie "
                            "serwera), ustaw CBOSA_INSECURE_TLS=1 dla tego wywołania."
                        ) from e
                    if not insecure_tls:
                        print("UWAGA: CBOSA_INSECURE_TLS=1 — weryfikacja certyfikatu WYŁĄCZONA dla "
                              f"{url}. Treść pobrana tym połączeniem NIE jest uwierzytelniona i nie "
                              "powinna być cytowana bez sprawdzenia w innym źródle.", file=sys.stderr)
                        ssl_ctx = ssl.create_default_context()
                        ssl_ctx.check_hostname, ssl_ctx.verify_mode = False, ssl.CERT_NONE
                        insecure_tls = True
                        continue
                if _ponow(url, e, odstep):
                    break
            except Exception as e:  # noqa: BLE001
                if _ponow(url, e, odstep):
                    break
    raise VerificationUnknown(f"nie udało się pobrać {url} po kilku próbach")


# ── Pamięć podręczna pobranych orzeczeń ─────────────────────────────────────────────────
# Zapas na czas awarii CBOSA: treść orzeczeń pobranych wcześniej, do odczytu WYŁĄCZNIE po doc_id albo
# pełnej sygnaturze. Nie jest bazą do wyszukiwania i nigdy nie dowodzi braku orzeczenia (kod 1).
# Każda operacja łapie własne awarie (brak sqlite3, katalogu domowego, prawa zapisu, blokada, uszkodzony
# plik): pamięć jest dodatkiem i nie może zmienić wyniku ani kodu wyjścia komendy.
PAMIEC_MB = 200  # domyślny limit sumy rozmiarów wpisów (CBOSA_PAMIEC_MB)


def _katalog_danych():
    """Katalog danych lokalnych: CBOSA_DANE albo ~/.prawo-pl-cbosa. Tworzy go dopiero pierwszy zapis."""
    return os.path.expanduser(os.environ.get("CBOSA_DANE") or "~/.prawo-pl-cbosa")


def _plik_pamieci():
    katalog = _katalog_danych()
    if katalog.startswith("~"):  # expanduser nie znalazł katalogu domowego — nie twórz „./~/…”
        raise OSError("brak katalogu domowego")
    return os.path.join(katalog, "pamiec.sqlite")


def _pamiec_wylaczona():
    return os.environ.get("CBOSA_BEZ_PAMIECI") == "1"


def _limit_pamieci():
    """Limit w bajtach; wartość nieczytelna = domyślna, 0 albo ujemna = nic nie zapisujemy."""
    try:
        return int(float(os.environ.get("CBOSA_PAMIEC_MB") or PAMIEC_MB) * 1024 * 1024)
    except (ValueError, OverflowError):
        return PAMIEC_MB * 1024 * 1024


def _pamiec_wstaw(sqlite3, plik, wiersz, limit):
    baza = sqlite3.connect(plik, timeout=0.3)  # zablokowana baza: rezygnujemy z zapisu, nie czekamy
    try:
        with baza:
            baza.execute("CREATE TABLE IF NOT EXISTS orzeczenia (doc_id TEXT PRIMARY KEY, sygnatura TEXT, "
                         "numer TEXT, pobrano TEXT, rozmiar INTEGER, dane BLOB)")
            baza.execute("CREATE INDEX IF NOT EXISTS wg_sygnatury ON orzeczenia (sygnatura)")
            baza.execute("CREATE INDEX IF NOT EXISTS wg_daty ON orzeczenia (pobrano, rozmiar)")
            baza.execute("INSERT OR REPLACE INTO orzeczenia VALUES (?, ?, ?, ?, ?, ?)", wiersz)
            nadmiar = baza.execute("SELECT SUM(rozmiar) FROM orzeczenia").fetchone()[0] - limit
            if nadmiar > 0:
                najstarsze = []
                for rowid, rozmiar in baza.execute(
                        "SELECT rowid, rozmiar FROM orzeczenia ORDER BY pobrano, rowid"):
                    if nadmiar <= 0:
                        break
                    najstarsze.append((rowid,))
                    nadmiar -= rozmiar
                baza.executemany("DELETE FROM orzeczenia WHERE rowid = ?", najstarsze)
    finally:
        baza.close()


def _pamiec_zapisz(d):
    """Zapisuje sparsowane orzeczenie. Treści z połączenia, którego TLS nie zweryfikowano (albo wolno
    było nie zweryfikować), nie zapisuje: po czasie nie dałoby się jej odróżnić od uwierzytelnionej."""
    if _pamiec_wylaczona() or not _transport_tls_verified or os.environ.get("CBOSA_INSECURE_TLS") == "1":
        return
    try:
        import sqlite3
        limit = _limit_pamieci()
        if limit <= 0:
            return
        dane = zlib.compress(json.dumps(d, ensure_ascii=False).encode("utf-8"))
        wiersz = (d["doc_id"], _norm_sygn(d.get("sygnatura")) or None, d.get("numer"),
                  time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), len(dane), dane)
        plik = _plik_pamieci()
        os.makedirs(os.path.dirname(plik), mode=0o700, exist_ok=True)  # historia odczytów to sprawa użytkownika
        try:
            _pamiec_wstaw(sqlite3, plik, wiersz, limit)
        except sqlite3.DatabaseError as e:
            # Uszkodzony plik to dokładnie DatabaseError; blokada i brak praw to podklasa OperationalError
            if type(e) is not sqlite3.DatabaseError:
                return
            for zbedny in (plik, plik + "-journal"):
                if os.path.exists(zbedny):
                    os.remove(zbedny)
            _pamiec_wstaw(sqlite3, plik, wiersz, limit)
    except Exception:  # noqa: BLE001 — awaria pamięci nie może wpłynąć na wynik komendy
        pass


def _pamiec_czytaj(kolumna, wartosc):
    """Wpisy z pamięci (kolumna: „doc_id” albo „sygnatura”) → [(dict orzeczenia, ISO daty pobrania)].
    None = pamięci nie dało się sprawdzić (wyłączona, nieczytelna); [] = sprawdzona, wpisu nie ma."""
    if _pamiec_wylaczona():
        return None
    try:
        plik = _plik_pamieci()
        if not os.path.exists(plik):
            return []
        import sqlite3
        # tylko do odczytu: działa też na niezapisywalnym systemie plików i niczego nie tworzy
        baza = sqlite3.connect(pathlib.Path(plik).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.3)
        try:
            wiersze = baza.execute(f"SELECT dane, pobrano FROM orzeczenia WHERE {kolumna} = ? "
                                   "ORDER BY pobrano DESC", (wartosc,)).fetchall()
        finally:
            baza.close()
        wpisy = [(json.loads(zlib.decompress(dane).decode("utf-8")), pobrano) for dane, pobrano in wiersze]
        return [(d, pobrano) for d, pobrano in wpisy if d["doc_id"] and isinstance(d["metadane"], dict)]
    except Exception:  # noqa: BLE001 — jak wyżej: zostaje dotychczasowy błąd CBOSA
        return None


def _z_dopiskiem(e, dopisek):
    """Ten sam błąd CBOSA (diagnoza i porada bez zmian) z dodatkowym zdaniem w komunikacie."""
    return VerificationUnknown(*e.args, porada=(e.porada or "Spróbuj ponownie za chwilę.") + " " + dopisek)


def _awaryjnie_z_pamieci(a, kolumna, wartosc, e, porada_bez_wpisu=""):
    """CBOSA niedostępna (`e`) → wpisy z pamięci; bez wpisu albo z --strict: błąd CBOSA z dopiskiem.
    `porada_bez_wpisu` = co jeszcze można zrobić, gdy pamięć nic nie dała."""
    global _transport_tls_verified
    wpisy = _pamiec_czytaj(kolumna, wartosc)
    if wpisy is None:
        raise _z_dopiskiem(e, "Pamięci podręcznej nie sprawdzono (wyłączona albo nieczytelna)."
                             + porada_bez_wpisu) from e
    if not wpisy:
        raise _z_dopiskiem(e, "W pamięci podręcznej (orzeczenia pobrane wcześniej) też nie ma tego "
                              "orzeczenia — to nie oznacza, że ono nie istnieje." + porada_bez_wpisu) from e
    if getattr(a, "strict", False):
        raise _z_dopiskiem(e, f"W pamięci podręcznej jest treść pobrana {wpisy[0][1][:10]}, ale tryb strict "
                              "jej nie zwraca: aktualności nie da się teraz potwierdzić. Bez --strict "
                              "dostaniesz ją z ostrzeżeniem.") from e
    # do pamięci trafia tylko treść ze zweryfikowanego TLS; nieudane połączenie z tego przebiegu
    # (możliwe przy CBOSA_INSECURE_TLS=1) nie dotyczy tego, co zaraz pokażemy
    _transport_tls_verified = True
    return wpisy


# ── Pokrycie wyniku: skąd pochodzi i co obejmuje (klucz JSON `pokrycie`, pierwszy wiersz wydruku) ──
_POKRYCIE = {
    "cbosa": "CBOSA — {co} w sieci",
    "cbosa+kopia": "CBOSA — {co} w sieci + LOKALNA KOPIA bazy NSA, {stan}",
    "kopia": "LOKALNA KOPIA bazy NSA, {stan} — {powod}; bez orzeczeń opublikowanych później; plik pomija ok. 3% pozostałych",
    "pamiec": "PAMIĘĆ PODRĘCZNA — tylko orzeczenia pobrane wcześniej; to nie jest wyszukiwanie",
}


def _wiersz_pokrycia(pokrycie, **szczegoly):
    """Wiersz „Pokrycie: …”; `szczegoly` wypełniają pola w opisie ze słownika _POKRYCIE."""
    return "Pokrycie: " + _POKRYCIE[pokrycie].format(**{"co": "wyszukiwarka", **szczegoly})


# ── Parsowanie HTML (regexy zweryfikowane na żywych stronach CBOSA) ─────────────────────
def _flat(h):
    return re.sub(r"[\r\n\t]", " ", h)


def _text(fragment):
    """Fragment HTML → czysty tekst (akapity <P>/<BR> → nowe linie, encje, NBSP)."""
    t = re.sub(r"(?i)<(?:p|br|div|tr|li)\b[^>]*>", "\n", fragment)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html_mod.unescape(t).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# Granica zdania: akapit albo .!?;: + odstęp + wielka litera/cudzysłów/nawias. Kropka po skrócie
# („art.", „ust.", „2018 r.", „Dz.U.") ani po pojedynczej literze nie kończy zdania.
_GRANICA = re.compile(r"\n+|[.!?;:]\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ„\"(])")
_SKROTY = {"art", "ust", "pkt", "lit", "poz", "nr", "np", "tj", "tzw", "tzn", "ww", "zw", "sygn",
           "str", "por", "zob", "wg", "itd", "itp", "ok", "ds", "m.in", "dz.u", "dz", "proc",
           "zd", "red", "wyd"}


def _granice_zdan(txt, a, b):
    """Pozycje (koniec granicy) początków zdań/akapitów w txt[a:b]."""
    out = []
    for m in _GRANICA.finditer(txt, a, b):
        if m.group(0)[0] in ".!?":
            przed = re.search(r"(\S+)$", txt[a:m.start()])
            tok = przed.group(1).lower().strip("„\"()[]") if przed else ""
            if (tok in _SKROTY or len(tok) <= 1) and "\n" not in m.group(0):
                continue
        out.append(m.end())
    return out


def _dopasuj_brzegi(txt, start, end, min_start, max_end, luz=150):
    """Przesuwa brzegi okna do granicy zdania (w zapasie `luz` znaków), a gdy jej nie ma — do
    granicy wyrazu. Okno nigdy nie kurczy się poza [min_start, max_end] (pozycje frazy), więc
    fraza zostaje w środku. Bez żadnej granicy (ciągły ciąg znaków) brzeg zostaje jak był."""
    if start > 0:
        limit = min(start + luz, min_start)
        zdania = _granice_zdan(txt, start, limit)
        if zdania:
            start = zdania[0]
        else:
            m = re.compile(r"\s+").search(txt, start, limit)
            if m:
                start = m.end()
    if end < len(txt):
        limit = max(end - luz, max_end)
        zdania = _granice_zdan(txt, limit, end)
        if zdania:
            end = zdania[-1]
        else:
            spacje = [m.start() for m in re.finditer(r"\s", txt[limit:end])]
            if spacje:
                end = limit + spacje[-1]
    return start, end


def _fragmenty(txt, fraza, maks=6, okno=600):
    """Okna tekstu wokół wystąpień frazy (bez rozróżniania wielkości liter) — jak w saos.py.
    Brzegi okien dopasowane do granic zdań/wyrazów (_dopasuj_brzegi), żeby wycinek nie zaczynał
    się ani nie kończył w środku słowa (audyt: „kupno i sprz", „aluty tradycyjne")."""
    low, f = txt.lower(), fraza.lower().strip()
    if not f:
        return []
    spans, p = [], low.find(f)  # (start, end, pierwsza_fraza, koniec_ostatniej_frazy)
    while p != -1 and len(spans) < maks:
        start = max(0, p - okno // 3)
        end = min(len(txt), p + len(f) + okno)
        if spans and start <= spans[-1][1]:
            s0, e0, p0, _ = spans[-1]
            spans[-1] = (s0, max(e0, end), p0, p + len(f))
        else:
            spans.append((start, end, p, p + len(f)))
        p = low.find(f, p + len(f))
    return [_dopasuj_brzegi(txt, s, e, p0, p1) for s, e, p0, p1 in spans]


def _prawomocnosc(flat):
    """Oznaczenie prawomocności ze strony /doc/{id} → (bool|None, tekst etykiety|None).
    CBOSA wstawia je w komórce „Data orzeczenia" jako zagnieżdżoną tabelę:
      <td>2018-06-06</td><td style="… font-style: italic;">orzeczenie nieprawomocne</td>
    — ogólny parser metadanych (_orzeczenie) czyta tylko datę, stąd osobny odczyt tej komórki.
    Wynik (bool|None, etykieta): etykieta = tekst oznaczenia; "" = komórka kursywy jest, ale PUSTA
    (&nbsp; — CBOSA nie podaje prawomocności, zweryfikowane na żywo np. dla postanowienia
    o wstrzymaniu wykonania z 2026-08); None = komórki nie znaleziono (zmiana układu strony?).
    Nie zgadujemy: brak oznaczenia to „nie wiadomo", nie „prawomocne"."""
    m = re.search(r'Data orzeczenia</td>.*?<td[^>]*class="info-list-value"[^>]*>(.*?)</tr>\s*</table>',
                  flat, re.S)
    komorka = m.group(1) if m else ""
    if not komorka:  # awaryjnie: etykieta gdziekolwiek na stronie (poza treścią uzasadnienia)
        tresc = flat.find('class="info-list-value-uzasadnienie"')
        komorka = flat[:tresc] if tresc != -1 else flat
    m = re.search(r"orzeczenie\s+(nie)?prawomocne", komorka, re.I)
    if m:
        return (m.group(1) is None), re.sub(r"\s+", " ", m.group(0)).lower()
    kursywa = re.search(r'<td[^>]*font-style:\s*italic[^>]*>(.*?)</td>', komorka, re.S)
    if kursywa and not _text(kursywa.group(1)).strip():
        return None, ""  # pole prawomocności istnieje, ale CBOSA zostawiła je puste
    return None, None


def _wyniki(strona_html):
    """Lista wyników wyszukiwarki → (liczba trafień, [pozycje], komunikat CBOSA). Pozycja:
    doc_id, numer, opis, snippet, powiazane (True = link z sekcji „orzeczenia powiązane", nie
    samodzielne trafienie). `numer` = identyfikator rekordu z <table id="tab_{numer}">, ten sam co na
    stronie orzeczenia i w pliku NSA; pozycje powiązane leżą w tabeli trafienia i własnego nie mają (None).
    `konczace` = czy orzeczenie kończy postępowanie: niekończące mają komórkę tytułu z klasą „nk” (bledszy
    kolor; 27.12.2026 zgodne z polem `konczace` pliku NSA dla 36 z 36 pozycji). To NIE jest prawomocność.

    Komunikaty formularza CBOSA siedzą w <div class="warning"> i NIE są błędem serwera:
    „Nie znaleziono orzeczeń…" to ZWERYFIKOWANE zero (total=0 — inaczej każde puste
    wyszukiwanie wyglądałoby jak awaria), „Niepoprawny format daty…" to błąd zapytania."""
    flat = _flat(strona_html)
    komunikat = ""
    m = re.search(r'<div class="warning">(.*?)</div>', flat, re.S)
    if m:
        komunikat = re.sub(r"\s+", " ", _text(m.group(1))).strip()
    total = None
    m = re.search(r"Znaleziono\s+([\d\s\xa0]+)\s+orzecze", flat)
    if m:
        total = int(re.sub(r"[\s\xa0]", "", m.group(1)))
    elif _ascii(komunikat).startswith("nie znaleziono orzecze"):
        total = 0
    pozycje, uzyta_tabela = [], None
    tabele = [(t.start(), t.group(1)) for t in re.finditer(r'<table\b[^>]*\bid="tab_([^"]+)"', flat, re.I)]
    for m in re.finditer(r'<a href="/doc/([A-F0-9]{6,})"[^>]*>(.*?)</a>', flat, re.I):
        opis = re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if not opis:  # ikonki „wszystkie orzeczenia powiązane" itp.
            continue
        przed = flat[:m.start()]
        powiazane = przed.rfind('class="powiazane"') > przed.rfind("font-size: 12pt")
        snippet = ""
        if not powiazane:
            za = flat[m.end():m.end() + 4000]
            nast = re.search(r'<a href="/doc/', za)
            za = za[:nast.start()] if nast else za
            sm = re.search(r'<td class="info-list-value[^"]*"[^>]*font-size: 10pt[^>]*>(.*?)</td>', za, re.S)
            if sm:
                snippet = re.sub(r"\s+", " ", _text(sm.group(1))).strip()
        numer = None
        tabela = max((t for t in tabele if t[0] < m.start()), default=None)
        # numer tylko dla pierwszego trafienia w swojej tabeli: przy innym układzie strony lepszy brak numeru
        # niż treść cudzego orzeczenia z kopii
        if not powiazane and tabela and tabela != uzyta_tabela and "</table" not in flat[tabela[0]:m.start()].lower():
            numer, uzyta_tabela = html_mod.unescape(tabela[1]), tabela
        konczace = None
        komorka = re.match(r'<td\b[^>]*\bclass="([^"]*)"', flat[przed.lower().rfind("<td"):m.start()], re.I)
        if komorka and not powiazane:
            konczace = "nk" not in komorka.group(1).split()
        pozycje.append({"doc_id": m.group(1), "numer": numer, "opis": opis, "snippet": snippet,
                        "powiazane": powiazane, "konczace": konczace})
    if total is None and not pozycje and not komunikat:
        raise VerificationUnknown("CBOSA zwróciło stronę bez licznika i listy wyników")
    if total is None and not pozycje and _ascii(komunikat).startswith("blad przy szukaniu"):
        # „Błąd przy szukaniu orzeczeń" (2026-10-05, w czasie awarii serwera) to błąd SERWERA, nie
        # odrzucone zapytanie: to samo zapytanie po kilku minutach zwróciło 297 wyników
        raise VerificationUnknown(f"CBOSA zwróciło stronę błędu wyszukiwarki („{komunikat}”)",
                                  porada="To błąd po stronie serwera CBOSA, a nie złe zapytanie ani brak "
                                         "wyników — ponów to samo zapytanie za kilka minut; nie zmieniaj "
                                         "zapytania i nie obchodź helpera innym narzędziem.")
    return total, pozycje, komunikat


def _orzeczenie(strona_html, doc_id):
    """Strona /doc/{id} → dict: tytuł, sygnatura, metadane (tabela) i sekcje sentencja, tezy, uzasadnienie,
    odrebne (zdanie odrębne) — klucze jak w treści z lokalnej kopii; sekcji, której strona nie ma, nie ma też tutaj."""
    flat = _flat(strona_html)
    d = {"doc_id": doc_id, "url": f"{BASE}/doc/{doc_id}"}
    m = re.search(r'<table\b[^>]*\bid="tab_([^"]+)"', flat, re.I)
    d["numer"] = m.group(1) if m else None  # identyfikator rekordu CBOSA, np. lu66323-87817
    m = re.search(r"<TITLE>([^<]+)</TITLE>", flat, re.I)
    if m:
        d["tytul"] = html_mod.unescape(m.group(1)).strip()
        if " - " in d["tytul"]:
            d["sygnatura"] = d["tytul"].split(" - ")[0].strip()
    meta, powiazane = {}, []
    for m in re.finditer(r'class="info-list-label"[^>]*>(.*?)</td>\s*<td[^>]*class="info-list-value"[^>]*>(.*?)</td>',
                         flat, re.S):
        lab = re.sub(r"\s+", " ", _text(m.group(1))).strip()
        if not lab:
            continue
        meta[lab] = _text(m.group(2))
        if "powiązane" in lab.lower():
            powiazane = [{"doc_id": pm.group(1), "opis": re.sub(r"\s+", " ", _text(pm.group(2))).strip()}
                         for pm in re.finditer(r'<a href="/doc/([A-F0-9]{6,})"[^>]*>(.*?)</a>', m.group(2), re.I)]
    if "~" in meta.get("Skarżony organ", ""):  # przy dwóch organach strona drukuje surowy znak rozdzielający z bazy
        meta["Skarżony organ"] = re.sub(r"\s*~\s*", "\n", meta["Skarżony organ"]).strip()
    d["metadane"] = meta
    if powiazane:
        d["powiazane"] = powiazane
    if meta:
        # oznaczenie CBOSA „orzeczenie prawomocne / nieprawomocne" (komórka „Data orzeczenia")
        d["prawomocne"], d["prawomocnosc"] = _prawomocnosc(flat)
    for klucz, sekcja in (("tezy", "Tezy"), ("sentencja", "Sentencja"), ("uzasadnienie", "Uzasadnienie"),
                          ("odrebne", r"Zdanie\s+odrębne")):
        m = re.search(r'<div class="lista-label">\s*' + sekcja +
                      r'\s*</div>\s*<span class="info-list-value-uzasadnienie">(.*?)</span>', flat, re.S)
        if m:
            d[klucz] = _text(m.group(1))
    return d


def _wskazanie(p):
    """„opis → orzeczenie <identyfikator>”; powiązane z kopii mają `numer`, a bywa, że samą sygnaturę."""
    identyfikator = p.get("doc_id") or p.get("numer")
    return p["opis"] + (f" → orzeczenie {identyfikator}" if identyfikator else "")


def _wyroki_nsa_w_sprawie_wsa(d):
    """Powiązane wyroki NSA przy orzeczeniu WSA (tytuł strony „… - Wyrok WSA w …” / „Postanowienie WSA
    …”; nie orzeczenia NSA ani NSA oz. sprzed 2004 r. z sygnaturą „SA/Sz …”) — lista pozycji."""
    if not re.search(r"\bWSA\b", d.get("tytul") or ""):
        return []
    return [p for p in d.get("powiazane") or [] if re.search(r"\bWyrok NSA\b", p.get("opis", ""))]


def _etykieta_prawomocnosci(d):
    if not d.get("doc_id"):  # treść z lokalnej kopii
        return "NIEPOTWIERDZONA — archiwum NSA jej nie zawiera — zob. UWAGA wyżej"
    if d.get("prawomocne") is True:
        return "prawomocne (oznaczenie CBOSA „orzeczenie prawomocne”)" + (
            " — zob. UWAGA wyżej" if _wyroki_nsa_w_sprawie_wsa(d) else "")
    if d.get("prawomocne") is False:
        return "NIEPRAWOMOCNE (oznaczenie CBOSA „orzeczenie nieprawomocne”) — zob. UWAGA wyżej"
    if d.get("prawomocnosc") == "":
        return "nieznana — CBOSA nie podaje (puste pole prawomocności) — zob. UWAGA wyżej"
    return "nieznana — brak oznaczenia „orzeczenie prawomocne / nieprawomocne” na stronie — zob. UWAGA wyżej"


def _uwaga_o_prawomocnosci(d):
    """Głośne ostrzeżenie do wyniku tekstowego i JSON, gdy CBOSA oznacza orzeczenie jako
    NIEPRAWOMOCNE (mogło zostać uchylone/zmienione w NSA) albo oznaczenia brak.

    Wyrok WSA oznaczony jako PRAWOMOCNY, z którym CBOSA wiąże wyrok NSA, też dostaje uwagę
    (powiązanie bywa błędne — II SA/Wa 546/21 ma podpięty wyrok NSA z innej sprawy — dlatego uwaga
    nie twierdzi, że NSA orzekał w tej sprawie):
    audyt 13.11.2026 — II SA/Wa 1341/22 ma „orzeczenie prawomocne”, choć NSA (III OSK 3311/23)
    uchylił ten wyrok i decyzję, a inne wyroki WSA uchylone przez NSA (II SA/Wa 2559/19,
    II SA/Wa 863/23) CBOSA oznacza jako nieprawomocne. Oznaczenie nie mówi więc, czy NSA uchylił wyrok."""
    kto = _kto(d)
    if d.get("prawomocne") is True:
        nsa = _wyroki_nsa_w_sprawie_wsa(d)
        if not nsa:
            return ""
        return (f"UWAGA: CBOSA wiąże z orzeczeniem {kto} wyrok NSA (" + "; ".join(map(_wskazanie, nsa)) + "). Oznaczenie CBOSA "
                "„orzeczenie prawomocne” przy orzeczeniu WSA NIE wyklucza, że NSA je uchylił (CBOSA bywa tu "
                "niekonsekwentna) — przed cytowaniem sprawdź „Treść wyniku” wyroku NSA. Tryb --strict "
                "tego nie sprawdza.")
    if d.get("prawomocne") is False:
        pow_ = d.get("powiazane") or []
        if pow_:
            dokad = ("sprawdź orzeczenie powiązane (WSA ↔ NSA, pole „Sygn. powiązane”) i jego "
                     "„Treść wyniku”: " + "; ".join(map(_wskazanie, pow_)))
        else:
            dokad = ("CBOSA nie podaje sygnatur powiązanych — sprawdź w CBOSA, czy zapadł wyrok "
                     "NSA ze skargi kasacyjnej w tej sprawie (szukaj --sygnatura / sygnatura)")
        return (f"UWAGA: {kto} jest oznaczone w CBOSA jako ORZECZENIE NIEPRAWOMOCNE — mogło zostać "
                f"uchylone lub zmienione w wyższej instancji i nie musi już obowiązywać. Przed "
                f"cytowaniem {dokad}. Tryb --strict takiej treści nie zwraca.")
    return (f"UWAGA: {kto} — {_opis_braku_oznaczenia(d)} — prawomocność NIEPOTWIERDZONA; "
            f"sprawdź w przeglądarce: {d['url']}. Tryb --strict takiej treści nie zwraca.")


# ── Router: wyszukiwarka CBOSA i lokalna kopia bazy NSA ──────────────────────────────────
# Zasady: (1) gdy CBOSA działa, zawsze pytamy CBOSA, a kopia tylko uzupełnia wynik; (2) kopia zastępuje
# wyszukiwarkę wyłącznie przy awarii albo na życzenie (--zrodlo kopia) i wtedy zero to kod 2, nigdy 1;
# (3) awaria kopii nie zmienia wyniku z sieci; (4) prawomocność pochodzi tylko ze strony CBOSA.
WIEK_OSTRZEZENIE, WIEK_STRICT = 8, 14  # dni od daty stanu kopii
MAX_STRON_POTWIERDZENIA = 5
_PORADA_KOPII = ("Lokalna kopia bazy NSA pozwala szukać mimo awarii CBOSA: baza zbuduj (pobranie ok. 9 GB, plik "
                 "ok. 13 GB, kilkanaście minut plus czas pobierania). Przed jej budową zapytaj użytkownika o zgodę.")
# Pomiar 27.12.2026: CBOSA ma 2 437 064 orzeczenia z datą do 22.12.2026, plik 2 363 394; samych orzeczeń NSA
# 450 792 wobec 418 674.
_LUKI_PLIKU = "plik NSA pomija ok. 3% orzeczeń dostępnych w CBOSA (orzeczeń NSA ok. 7%)"
_POWOD_KOPII = "CBOSA nie pytano (--zrodlo kopia)"


class _Kopia:
    """Otwarta lokalna kopia: połączenie i opis tego, z jakiego dnia są dane."""

    def __init__(self, con):
        s = baza_stan(con)
        self.con, self.data, self.wiek = con, s.get("data_stanu") or "nieznany dzień", s["wiek_dni"]
        # data pobrania pliku i data z przyszłości nic nie mówią o świeżości: wiek traktujemy jak przekroczony
        self._wiek_znany = self.wiek is not None and self.wiek >= -1 and s.get("data_stanu_z") != "data pliku"
        self.stan = {k: s.get(k) for k in ("data_stanu", "wiek_dni", "orzeczen", "plik")}
        self.opis = f"stan na {self.data} ({_opis_wieku(self.wiek if self._wiek_znany else None)})"

    def starsza_niz(self, dni):
        return not self._wiek_znany or self.wiek > dni

    def uwaga_o_wieku(self):
        if not self.starsza_niz(WIEK_OSTRZEZENIE):
            return ""
        wiek = f"ma {_opis_wieku(self.wiek)}" if self._wiek_znany else "jest w nieustalonym wieku"
        return (f"UWAGA: lokalna kopia bazy NSA {wiek} (stan na {self.data}) — nowszych orzeczeń w niej nie ma. "
                "Odśwież ją: baza aktualizuj.")


def _otworz_kopie():
    """_Kopia albo None. Kopia istniejąca, ale nie do użycia, jest zgłaszana na stderr."""
    con, powod = None, None
    try:
        con = baza_otworz()
        if con is not None:
            return _Kopia(con)
        if sqlite3 is not None and os.path.exists(os.path.join(_katalog_bazy(), PLIK_BAZY)):
            powod = "plik jest nieczytelny albo w niezgodnym schemacie"
    except Exception as e:  # noqa: BLE001 — awaria kopii nie może zatrzymać zapytania do CBOSA
        powod = str(e)
        if con is not None:
            con.close()
    if powod:
        print(f"UWAGA: pomijam lokalną kopię bazy NSA ({powod}). Sprawdź: baza stan.", file=sys.stderr)
    return None


@contextlib.contextmanager
def _kopia_lokalna(a):
    """Kopia na czas komendy; None, gdy jej nie ma albo wyłączył ją --zrodlo siec."""
    kopia = None if a.zrodlo == "siec" else _otworz_kopie()
    if kopia is None and a.zrodlo == "kopia":
        sys.exit("BŁĄD: --zrodlo kopia wymaga lokalnej kopii bazy NSA, a nie ma gotowej (szczegóły: baza stan). "
                 + _PORADA_KOPII)
    try:
        yield kopia
    finally:
        if kopia is not None:
            kopia.con.close()


# Pole formularza CBOSA → kryterium baza_szukaj. Kopia dostaje kryteria z tego samego formularza, który idzie
# do CBOSA, więc aliasy sądów i organów, skróty dat itd. są rozwinięte tylko raz.
_POLA_KOPII = {"wszystkieSlowa": "fraza", "wystepowanie": "wystepowanie", "sygnatura": "sygnatura", "sad": "sad",
               "rodzaj": "rodzaj", "symbole": "symbol", "rodzaj_organu": "organ", "odDaty": "od", "doDaty": "do",
               "sedziowie": "sedzia", "hasla": "haslo", "akty": "akt", "przepisy": "przepis",
               "takUzasadnienie": "z_uzasadnieniem"}


def _zapytaj_kopie(kopia, form, strona=1, limit=10):
    """Zapytanie z formularza CBOSA → (trafienia, pozycje, uwagi) z kopii.
    VerificationUnknown = kopia nie potrafi odpowiedzieć (powód w treści)."""
    if form.get("takPrawomocne") or form.get("niePrawomocne"):
        raise VerificationUnknown("archiwum NSA nie zawiera prawomocności, więc kopia nie obsługuje filtrów "
                                  "--prawomocne i --nieprawomocne")
    try:
        trafienia, pozycje, uwagi = baza_szukaj(
            kopia.con, {nazwa: form[pole] for pole, nazwa in _POLA_KOPII.items() if form.get(pole)},
            limit, (strona - 1) * 10)
    except SystemExit as e:  # np. fraza bez ani jednego słowa
        raise VerificationUnknown(str(e.code).rstrip(".")) from e
    except VerificationUnknown:
        raise
    except Exception as e:  # noqa: BLE001 — uszkodzony plik, błąd SQLite
        raise VerificationUnknown(f"lokalna kopia bazy NSA nie odpowiedziała: {e}",
                                  porada="Sprawdź ją: baza stan; w razie uszkodzenia zbuduj od nowa.") from e
    return trafienia, [{
        "doc_id": None, "numer": p["numer"], "opis": p["opis"], "snippet": "", "powiazane": False,
        "konczace": p["konczace"], "w_kopii": True, "ma_uzasadnienie_w_kopii": p["ma_uzasadnienie"],
        **{k: p[k] for k in ("sygnatura", "rodzaj", "sad", "data", "tresc_wyniku", "symbole", "hasla", "przepisy")}}
        for p in pozycje], uwagi


def _uzasadnienia_w_kopii(kopia, numery):
    """{numer: czy ma uzasadnienie} dla numerów obecnych w kopii."""
    numery = [n for n in numery if n]
    return {n: bool(dl) for n, dl in kopia.con.execute(
        f"SELECT numer, dl_uzasadnienie FROM orzeczenia WHERE numer IN ({','.join('?' * len(numery))})", numery)}


def _sprawy_bez_orzeczen(kopia, sygnatura, limit=10):
    """Sprawy z pliku NSA o tej sygnaturze, dla których plik nie ma ani jednego orzeczenia → (liczba, pierwsze)."""
    zapytanie = (f"FROM sprawy s WHERE s.sprawa IN ({_SPRAWY_PO_SYGNATURZE}) "
                 "AND NOT EXISTS (SELECT 1 FROM orzeczenia o WHERE o.sprawa = s.sprawa)")
    czlony = (f" {_norm_sygn(sygnatura)} ",)
    ile = kopia.con.execute("SELECT count(*) " + zapytanie, czlony).fetchone()[0]
    return ile, [{"sygnatura": s, "sad": sad or None, "data_wplywu": data or None} for s, sad, data in kopia.con.execute(
        f"SELECT s.sygnatura, s.sad, s.data_wplywu {zapytanie} ORDER BY s.data_wplywu DESC, s.sygnatura_norm LIMIT ?",
        (*czlony, limit))] if ile else []


def _uwaga_o_sprawach(ile, sprawy):
    if not ile:
        return ""
    return ("UWAGA: w pliku NSA jest sprawa, ale nie ma żadnego jej orzeczenia — plik najpewniej je pominął "
            "(w próbie 48 takich spraw CBOSA miała orzeczenie w 47); szukaj w CBOSA: " + "; ".join(f"{s['sygnatura']} ({s['sad'] or 'sąd nieznany'}, wpływ {s['data_wplywu'] or 'nieznany'})"
                        for s in sprawy)
            + (f" i {ile - len(sprawy)} innych" if ile > len(sprawy) else "") + ".")


class _Porownanie:
    """Co o wyniku CBOSA mówi lokalna kopia: liczba trafień dla tych samych kryteriów i które pozycje w niej są.

    Uzupełnia pozycje kluczami `w_kopii` i `ma_uzasadnienie_w_kopii` (None = nie wiadomo). Nigdy nie zgłasza
    błędu: gdy kopia zawiedzie, `powod` mówi dlaczego, a wynik z sieci zostaje bez zmian."""

    def __init__(self, kopia, form, strona, total, pozycje):
        self.kopia, self.total, self.trafienia, self.pozycje, self.uwagi, self.powod = kopia, total, None, [], [], ""
        for p in pozycje:
            p["w_kopii"] = p["ma_uzasadnienie_w_kopii"] = None
        self.sparowane = kopia is not None and self._sparuj(pozycje)
        if kopia is not None:
            try:
                if form.get("wszystkieSlowa") and not _fts_dostepny(kopia.con):
                    raise VerificationUnknown("kopia nie ma indeksu pełnotekstowego, a przegląd całej treści trwa długo")
                self.trafienia, self.pozycje, self.uwagi = _zapytaj_kopie(kopia, form, strona, 0 if total else 10)
            except Exception as e:  # noqa: BLE001 — zob. docstring
                self.powod = str(e)
        self.pokrycie = "cbosa+kopia" if self.sparowane or self.trafienia is not None else "cbosa"

    def _sparuj(self, pozycje):
        try:
            w_kopii = _uzasadnienia_w_kopii(self.kopia, [p["numer"] for p in pozycje])
        except Exception:  # noqa: BLE001 — zob. docstring
            return False
        for p in pozycje:
            if p["numer"]:
                p["w_kopii"], p["ma_uzasadnienie_w_kopii"] = p["numer"] in w_kopii, w_kopii.get(p["numer"])
        return True

    def klucze(self):
        uzyta = self.pokrycie == "cbosa+kopia"
        return {"pokrycie": self.pokrycie, "trafienia_cbosa": self.total, "trafienia_kopia": self.trafienia,
                **({"trafienia_kopia_powod": self.powod} if self.powod else {}),
                "stan_kopii": self.kopia.stan if uzyta else None}

    def wiersz_pokrycia(self):
        return _wiersz_pokrycia(self.pokrycie, stan=self.kopia.opis if self.kopia else "")

    def ostrzezenia(self):
        if self.kopia is None:
            return []
        if self.pokrycie == "cbosa":
            return [f"UWAGA: lokalnej kopii bazy NSA nie użyto ({self.powod}); wynik pochodzi tylko z CBOSA."]
        return [u for u in (self.kopia.uwaga_o_wieku(), *(f"UWAGA (kopia): {u}" for u in self.uwagi)) if u]

    def opis_trafien(self):
        if self.pokrycie == "cbosa":
            return ""
        cbosa = self.total if self.total is not None else "?"
        if self.trafienia is None:
            return f"Trafienia: CBOSA {cbosa}, lokalna kopia: nie policzono — {self.powod}."
        return (f"Trafienia: CBOSA {cbosa}, lokalna kopia {self.trafienia}. Liczby mogą się różnić: kopia nie ma "
                f"orzeczeń opublikowanych po {self.kopia.data}, {_LUKI_PLIKU}, a odmianę słów kopia dopasowuje inaczej.")

    def wiersz_pozycji(self, p):
        """Wiersz pod pozycją listy CBOSA: skąd wziąć pełną treść."""
        if not self.sparowane or p["powiazane"]:
            return ""
        if p["w_kopii"] is None:
            return "w kopii: nie ustalono (CBOSA nie podała numeru rekordu)"
        if not p["w_kopii"]:
            return ("NIE MA w pliku NSA (nowsze niż stan kopii albo pominięte w pliku) → treść z sieci: orzeczenie "
                    + p["doc_id"])
        if not p["ma_uzasadnienie_w_kopii"]:
            return (f"w kopii: {p['numer']}, ale bez uzasadnienia (mogło zostać opublikowane po {self.kopia.data}) → "
                    f"aktualna treść: orzeczenie {p['doc_id']}")
        return f"w kopii: {p['numer']} → pełna treść bez sieci: orzeczenie {p['numer']}"

    def dopisek_do_zera(self):
        if self.kopia is None:
            return ""
        if self.trafienia is None:
            return f"\nLokalnej kopii bazy NSA nie sprawdzono: {self.powod}."
        return (f"\nLokalna kopia bazy NSA ({self.kopia.opis}) też nie ma trafień."
                + "".join(f" {u}" for u in self.uwagi))


def _dopisek_konczace(p):
    return "  (niekończące postępowania)" if p.get("konczace") is False else ""


def _drukuj_pozycje_z_kopii(pozycje):
    for p in pozycje:
        if p.get("pamiec_pobrano"):
            print(f"  [{p['doc_id']}]  {p['opis']}  (z pamięci podręcznej, pobrano {p['pamiec_pobrano'][:10]})")
            continue
        print(f"  [{p['numer']}]  {p['opis']}{_dopisek_konczace(p)}")
        for nazwa, wartosc in (("wynik", p["tresc_wyniku"]), ("symbole", p["symbole"]), ("hasła", p["hasla"])):
            if wartosc:
                print(f"    {nazwa}: {wartosc.replace(chr(10), ' | ')[:220]}")
        if not p["ma_uzasadnienie_w_kopii"]:
            print("    (w kopii bez uzasadnienia)")


def _wpisy_spoza_kopii(kopia, sygnatura):
    """Pozycje z pamięci podręcznej o tej sygnaturze, których kopia nie ma; None = pamięci nie dało się sprawdzić."""
    wpisy = _pamiec_czytaj("sygnatura", _norm_sygn(sygnatura))
    if wpisy is None:
        return None
    w_kopii = _uzasadnienia_w_kopii(kopia, [d.get("numer") for d, _ in wpisy])
    return [{"doc_id": d["doc_id"], "numer": d.get("numer"), "opis": d.get("tytul") or d["doc_id"], "snippet": "",
             "powiazane": False, "konczace": None, "w_kopii": False if d.get("numer") else None,
             "ma_uzasadnienie_w_kopii": None, "pamiec_pobrano": pobrano}
            for d, pobrano in wpisy if d.get("numer") not in w_kopii]


DNI_SWIEZYCH = 90
# Pomiar pliku z 23.12.2026: orzeczenia z ostatniego miesiąca przed dniem pliku w 74% nie mają uzasadnienia, haseł
# ani powołanych przepisów, z poprzedniego miesiąca w 43%, a starsze zwykle w ok. 20%.
_UWAGA_O_SWIEZYCH = (
    "UWAGA: świeże orzeczenia (zwykle z ostatnich 2 miesięcy przed dniem pliku) często nie mają jeszcze w pliku NSA "
    "uzasadnienia, haseł ani powołanych przepisów — fraza i filtry --haslo, --akt, --przepis, --z-uzasadnieniem ich "
    "nie znajdują. Najnowsze orzeczenia sprawdź w CBOSA.")


def _uwaga_o_swiezych(form, kopia):
    """Uwaga do listy z samej kopii, gdy zapytanie zależy od treści, haseł albo przepisów, a zakres dat sięga
    ostatnich DNI_SWIEZYCH dni przed datą stanu (przy nieznanej dacie stanu: zawsze)."""
    if not any(form.get(p) for p in ("wszystkieSlowa", "hasla", "akty", "przepisy", "takUzasadnienie")):
        return ""
    try:
        granica = datetime.date(*map(int, kopia.data.split("-"))) - datetime.timedelta(days=DNI_SWIEZYCH)
    except (TypeError, ValueError):
        return _UWAGA_O_SWIEZYCH
    do = form.get("doDaty")
    return _UWAGA_O_SWIEZYCH if not do or do > granica.isoformat() else ""


def _wynik_z_kopii(a, form, strona, kopia, awaria=None, porownanie=None, sygnatura=None):
    """Lista z lokalnej kopii dla `szukaj` i `sygnatura`. `awaria` = błąd CBOSA; `porownanie` = CBOSA zwróciła
    zero, a kopia ma trafienia; bez obu użytkownik wybrał --zrodlo kopia. Przy `sygnatura` bez odpowiedzi CBOSA
    dochodzą wpisy z pamięci podręcznej, których kopia nie ma."""
    global _transport_tls_verified
    pamiec = None
    if porownanie:
        trafienia, pozycje, uwagi = porownanie.trafienia, porownanie.pozycje, porownanie.uwagi
        powod = "CBOSA zwróciła 0 trafień"
    else:
        powod = f"CBOSA niedostępna ({awaria})" if awaria else _POWOD_KOPII
        _transport_tls_verified = True  # nieudane połączenie z CBOSA nie dotyczy treści z kopii
        try:
            trafienia, pozycje, uwagi = _zapytaj_kopie(kopia, form, strona)
        except VerificationUnknown as e:
            if awaria:
                blad = _z_dopiskiem(awaria, f"Lokalna kopia też nie odpowie na to zapytanie: {e}.")
                if sygnatura is None:
                    raise blad from e
                _drukuj_sygnature_z_pamieci(
                    a, sygnatura, _awaryjnie_z_pamieci(a, "sygnatura", _norm_sygn(sygnatura), blad), blad)
                return
            sys.exit(f"BŁĄD: kopia nie odpowie na to zapytanie: {e}. "
                     + (e.porada or "Użyj wyszukiwarki CBOSA (bez --zrodlo kopia)."))
        if sygnatura is not None and not a.strict:  # strict nie zwraca treści z pamięci
            pamiec = _wpisy_spoza_kopii(kopia, sygnatura)
    ile_spraw, sprawy = _sprawy_bez_orzeczen(kopia, form["sygnatura"]) if form.get("sygnatura") else (0, [])
    uwaga_o_sprawach = _uwaga_o_sprawach(ile_spraw, sprawy)
    uwaga_o_swiezych = "" if porownanie else _uwaga_o_swiezych(form, kopia)
    znak = _znak_organu(form.get("wszystkieSlowa"), form.get("sygnatura"))
    if not trafienia and not pamiec:
        sys.exit(f"BŁĄD: w lokalnej kopii bazy NSA ({kopia.opis}) nie znaleziono orzeczeń — brak NIEPOTWIERDZONY: "
                 f"{powod}. To nie znaczy, że orzeczenia nie ma: mogło zostać opublikowane po dacie stanu kopii, "
                 f"{_LUKI_PLIKU}, a kopia inaczej dopasowuje słowa." + ("" if pamiec is None else " W pamięci podręcznej też nic nie ma.")
                 + "".join(f" {u}" for u in uwagi)
                 + (f" {awaria.porada or 'Powtórz zapytanie, gdy CBOSA wróci.'}" if awaria
                    else " Powtórz zapytanie bez --zrodlo kopia.")
                 + ("\n" + uwaga_o_swiezych if uwaga_o_swiezych else "")
                 + ("\n" + uwaga_o_sprawach if uwaga_o_sprawach else "")
                 + ("\n" + _PORADA_FILTROW if any(form.get(p) for p in _FILTRY_SLOWNIKOWE) else "")
                 + ("\n" + _uwaga_anonimizacja(znak) if znak else ""))
    if a.strict and kopia.starsza_niz(WIEK_STRICT):
        sys.exit(f"BŁĄD (strict): {powod}, a lokalna kopia bazy NSA (trafień: {trafienia}) jest za stara albo w "
                 f"nieustalonym wieku ({kopia.opis}, limit {WIEK_STRICT} dni). Odśwież ją: baza aktualizuj; bez "
                 "--strict dostaniesz wynik z ostrzeżeniem. To NIE jest brak wyników.")
    if trafienia and not pozycje:
        sys.exit(f"BŁĄD: strona {strona} jest poza wynikami z lokalnej kopii (trafień {trafienia}, stron po 10: "
                 f"{-(-trafienia // 10)}). To NIE jest brak wyników.")
    if porownanie:
        glowna = (f"UWAGA: CBOSA zwróciła 0 trafień. Poniżej trafienia z lokalnej kopii bazy NSA ({kopia.opis}) dla "
                  "tych samych kryteriów — kopia inaczej dopasowuje słowa albo ma orzeczenia nieobecne dziś w "
                  "wyszukiwarce. Sprawdź pisownię i format filtrów. Prawomocności kopia nie zawiera.")
    else:
        glowna = (f"UWAGA: {powod}. Wynik z lokalnej kopii bazy NSA, {kopia.opis}: nie obejmuje orzeczeń "
                  f"opublikowanych później, a {_LUKI_PLIKU}; kopia dopasowuje słowa w przybliżeniu, a prawomocności nie zawiera. Kompletność "
                  "listy jest NIEPOTWIERDZONA — powtórz zapytanie "
                  + ("w CBOSA, gdy wróci." if awaria else "bez --zrodlo kopia."))
    ostrzezenia = [glowna, kopia.uwaga_o_wieku(), *(f"UWAGA (kopia): {u}" for u in uwagi), uwaga_o_swiezych]
    if sygnatura is None:
        ostrzezenia.append(_uwaga_o_filtrach(form))
    elif pozycje:
        ostrzezenia += _uwagi_sygnatury(sygnatura, trafienia, pozycje, z_kopii=True)
    ostrzezenia.append(uwaga_o_sprawach)
    if pamiec:
        ostrzezenia.append("UWAGA: pozycji oznaczonych jako pochodzące z pamięci podręcznej nie ma w kopii; to "
                           "orzeczenia pobrane wcześniej z CBOSA, według stanu z dnia pobrania.")
    if znak:
        ostrzezenia.append(f"UWAGA: {znak!r} wygląda na znak sprawy organu, a CBOSA anonimizuje numery decyzji — "
                           "trafienia mogą dotyczyć innych spraw.")
    uwaga, wszystkie = "\n".join(u for u in ostrzezenia if u), pozycje + (pamiec or [])
    pokrycie = "cbosa+kopia" if porownanie else "kopia"
    if a.json:
        if sygnatura is not None:  # `sygnatura --json` powtarza uwagi na stderr
            print(uwaga, file=sys.stderr)
        print(json.dumps(_dane_z_transportem(  # total = licznik CBOSA (None, gdy nie odpowiedziała)
                         {"pokrycie": pokrycie, "trafienia_cbosa": 0 if porownanie else None,
                          "trafienia_kopia": trafienia, "stan_kopii": kopia.stan, "total": 0 if porownanie else None,
                          **({"strona": strona} if sygnatura is None else {}), "komunikat": "", "uwaga": uwaga,
                          **({"sprawy_bez_orzeczen": sprawy} if form.get("sygnatura") else {}),
                          "wyniki": wszystkie}), ensure_ascii=False, indent=2))
        return
    print(_wiersz_pokrycia(pokrycie, stan=kopia.opis, powod="CBOSA niedostępna" if awaria else _POWOD_KOPII))
    _drukuj_uwage_o_transporcie()
    print(uwaga + "\n")
    print(f"Znaleziono w kopii: {trafienia}  (strona {strona}, po 10 na stronę)\n")
    _drukuj_pozycje_z_kopii(wszystkie)
    print("\nPełna treść: orzeczenie <identyfikator z nawiasu>  (np. orzeczenie "
          f"{pozycje[0]['numer'] if pozycje else pamiec[0]['doc_id']})")
    if trafienia > strona * 10:
        print("Kolejna strona: " + (f"--strona {strona + 1}" if sygnatura is None
                                    else f'szukaj --sygnatura "{sygnatura}" --strona 2'))


# ── Komendy ──────────────────────────────────────────────────────────────────────────────
DO_OTWARTE = "2099-12-31"  # patrz _formularz: CBOSA nie umie zakresu dat otwartego od góry
# Filtry tekstowe dopasowywane do danych słownikowych orzeczenia: pole formularza → opcja. Wartość, której
# w bazie nie ma (literówka, zły format), CBOSA kwituje zwykłym „Nie znaleziono” — patrz _nierozpoznane_filtry.
_FILTRY_SLOWNIKOWE = {"hasla": "--haslo", "akty": "--akt", "przepisy": "--przepis"}
_FILTRY_TAK = {"takPrawomocne": "prawomocne", "niePrawomocne": "nieprawomocne",
               "takUzasadnienie": "z_uzasadnieniem"}
_PORADA_FILTROW = (
    "Formaty: --haslo \"Podatek od towarów i usług\" (hasło tematyczne ze strony orzeczenia); "
    "--akt \"Dz.U. 2004 nr 54 poz 535\" albo słowa z tytułu aktu; --przepis \"art. 15 ust. 1\". "
    "Wzór weź z pól „Hasła tematyczne” i „Powołane przepisy” znanego orzeczenia (orzeczenie <doc_id>).")
_PUBLIKATOR = re.compile(r"\b(?:Dz\.?\s*U|M\.?\s*P)\b", re.I)


def _formularz(a):
    od = _data(getattr(a, "od", None))
    do = _data(getattr(a, "do", None), koniec=True)
    # PUŁAPKA CBOSA: samo `odDaty` (bez `doDaty`) daje ZERO wyników — puste `doDaty` jest czytane
    # jako górna granica sprzed początku zakresu. Odwrotnie (samo `doDaty`) działa poprawnie.
    if od and not do:
        do = DO_OTWARTE
    form = {
        "wszystkieSlowa": getattr(a, "fraza", None) or "",
        "wystepowanie": "gdziekolwiek",
        "odmiana": "on",
        "sygnatura": getattr(a, "sygnatura", None) or "",
        "sad": _sad(getattr(a, "sad", None)),
        "rodzaj": _rodzaj(getattr(a, "rodzaj", None)),
        "symbole": getattr(a, "symbol", None) or "",
        "rodzaj_organu": _organ(getattr(a, "organ", None)),
        "odDaty": od,
        "doDaty": do,
        "sedziowie": getattr(a, "sedzia", None) or "",
        "funkcja": "",
        "hasla": (getattr(a, "haslo", None) or "").strip(),
        "akty": (getattr(a, "akt", None) or "").strip(),
        "przepisy": (getattr(a, "przepis", None) or "").strip(),
        "submit": "Szukaj",
    }
    # pole wyboru niezaznaczone = pola nie ma w żądaniu (tak wysyła je przeglądarka)
    form.update({pole: "on" for pole, opcja in _FILTRY_TAK.items() if getattr(a, opcja, False)})
    return form


def _nierozpoznane_filtry(form):
    """Po zerze: opcje (--haslo/--akt/--przepis), których wartość nie występuje w CBOSA w ogóle.

    CBOSA nie odróżnia „nic nie spełnia warunków” od „nie ma takiego hasła / aktu / przepisu”, więc
    każdą wartość sprawdzamy osobnym zapytaniem bez pozostałych kryteriów. Zero także wtedy = wartość
    nierozpoznana, a całe zero nie jest zweryfikowanym brakiem."""
    zle = []
    for pole, opcja in _FILTRY_SLOWNIKOWE.items():
        if not form[pole]:
            continue
        samo = {**_formularz(argparse.Namespace()), pole: form[pole]}
        if samo == form or _szukaj(samo)[0] == 0:  # jedyne kryterium: wynik (zero) już znamy
            zle.append((opcja, form[pole]))
    return zle


def _uwaga_o_filtrach(form):
    """Ograniczenia użytych filtrów, których nie widać w wyniku, a które zawężają pokrycie (pomiary
    2026-12-27: „kpa” 2169 trafień, „Kodeks postępowania administracyjnego” 261 676; ogłoszenie ustawy
    o VAT 22 951, jej tytuł 73 841; postanowienie bez oznaczenia prawomocności łapie „nieprawomocne”)."""
    uwagi = []
    akt = form["akty"]
    if _PUBLIKATOR.search(akt):
        uwagi.append(f"UWAGA: --akt {akt!r} obejmuje tylko orzeczenia, w których CBOSA wpisała dokładnie to "
                     "ogłoszenie aktu; powołujące inny tekst jednolity tej samej ustawy są pominięte. "
                     "Pełniejszy wynik daje tytuł aktu, np. --akt '\"o podatku od towarów i usług\"'.")
    elif akt and len(re.sub(r"[\W\d]", "", akt)) <= 4:
        uwagi.append(f"UWAGA: --akt {akt!r} wygląda na skrót, a CBOSA szuka słów z tytułu aktu — większość "
                     "orzeczeń może być pominięta. Podaj tytuł, np. --akt "
                     "'\"Kodeks postępowania administracyjnego\"'.")
    if form.get("takPrawomocne"):
        uwagi.append("UWAGA: --prawomocne pomija też orzeczenia, przy których CBOSA nie podaje prawomocności "
                     "(puste pole — m.in. postanowienia wpadkowe i świeże orzeczenia).")
    if form.get("niePrawomocne"):
        uwagi.append("UWAGA: --nieprawomocne obejmuje też orzeczenia, przy których CBOSA nie podaje "
                     "prawomocności (puste pole); stan sprawdź przez orzeczenie <doc_id>.")
    return "\n".join(uwagi)


def _szukaj(form, strona=1):
    """POST wyszukiwania (strona 1, zakłada sesję) + ew. GET kolejnej strony (/cbo/find?p=N).

    Przy --strona > 1 pierwsza strona też jest parsowana: rozpoznane zero (albo odrzucone zapytanie)
    rozstrzyga od razu, a pusta dalsza strona przy liczniku > 0 nie udaje „zweryfikowanego zera”."""
    h = _fetch("/cbo/search", data=form)
    if strona == 1:
        return _wyniki(h)
    total1, pozycje1, komunikat1 = _wyniki(h)
    if total1 == 0 or (total1 is None and not pozycje1):
        return total1, pozycje1, komunikat1
    total, pozycje, komunikat = _wyniki(_fetch(f"/cbo/find?p={strona}"))
    if not [p for p in pozycje if not p["powiazane"]]:
        # strona za końcem wyników: licznik z pierwszej strony (> 0), żeby `cmd_szukaj` nie wziął
        # ewentualnego „Nie znaleziono orzeczeń” z dalszej strony za zweryfikowane zero
        return total1, pozycje, komunikat
    return total, pozycje, komunikat


def _drukuj_liste(total, pozycje, strona, porownanie):
    glowne = [p for p in pozycje if not p["powiazane"]]
    print(f"Znaleziono: {total if total is not None else '?'}  "
          f"(strona {strona}, po 10 na stronę)\n")
    for p in pozycje:
        if p["powiazane"]:
            print(f"      ↳ powiązane: [{p['doc_id']}]  {p['opis']}")
            continue
        print(f"  [{p['doc_id']}]  {p['opis']}{_dopisek_konczace(p)}")
        if p["snippet"]:
            print(f"    …{p['snippet'][:220].strip()}…")
        if porownanie.wiersz_pozycji(p):
            print("    " + porownanie.wiersz_pozycji(p))
    if glowne:
        print(f"\nPełna treść: orzeczenie <doc_id>  (np. orzeczenie {glowne[0]['doc_id']})")
    if total and total > strona * 10:
        print(f"Kolejna strona: --strona {strona + 1}")


def cmd_szukaj(a):
    kryteria = any([a.fraza, a.sygnatura, a.sad, a.rodzaj, a.symbol, getattr(a, "organ", None),
                    a.sedzia, a.od, a.do, a.haslo, a.akt, a.przepis, a.prawomocne, a.nieprawomocne,
                    a.z_uzasadnieniem])
    if not kryteria:
        sys.exit("Podaj kryterium: frazę albo --sad / --sygnatura / --rodzaj / --symbol / --organ / "
                 "--sedzia / --haslo / --akt / --przepis / --prawomocne / --nieprawomocne / "
                 "--z-uzasadnieniem / zakres dat.")
    with _kopia_lokalna(a) as kopia:
        _wykonaj_szukaj(a, _formularz(a), max(1, a.strona), kopia)


def _wykonaj_szukaj(a, form, strona, kopia):
    if a.zrodlo == "kopia":
        _wynik_z_kopii(a, form, strona, kopia)
        return
    try:
        total, pozycje, komunikat = _szukaj(form, strona)
    except VerificationUnknown as e:
        if kopia is not None:
            _wynik_z_kopii(a, form, strona, kopia, awaria=e)
            return
        raise _z_dopiskiem(e, "Pamięć podręczna nie obsługuje wyszukiwania (są w niej tylko orzeczenia pobrane "
                              "wcześniej). " + ("Lokalnej kopii bazy NSA nie sprawdzono (--zrodlo siec)."
                                                if a.zrodlo == "siec" else _PORADA_KOPII)) from e
    uwaga = _uwaga_o_filtrach(form)
    _sprawdz_transport_strict(a)
    if total is None and not pozycje:
        if komunikat:  # formularz odrzucił zapytanie (np. zła data) — to błąd wejścia, nie serwera
            sys.exit(f"CBOSA odrzuciło zapytanie: {komunikat}\nPopraw parametry i ponów "
                     "(daty w formacie RRRR-MM-DD).")
    porownanie = _Porownanie(kopia, form, strona, total, pozycje)
    if total == 0 and not pozycje:
        if porownanie.trafienia:
            _wynik_z_kopii(a, form, strona, kopia, porownanie=porownanie)
            return
        znak = _znak_organu(a.fraza, a.sygnatura)
        if znak:  # zero dla numeru decyzji organu to skutek anonimizacji, nie dowód braku wyroku → kod 2
            sys.exit(_z_uwaga_o_transporcie(_uwaga_anonimizacja(znak, _data(a.od) or None)))
        zle = _nierozpoznane_filtry(form)
        _sprawdz_transport_strict(a)  # zapytania kontrolne też muszą iść zweryfikowanym połączeniem
        if zle:
            sys.exit(_z_uwaga_o_transporcie(
                "BŁĄD: zero trafień, ale to NIE jest zweryfikowany brak orzeczeń: CBOSA nie ma ani jednego "
                "orzeczenia z wartością " + " i ".join(f"{opcja} {wartosc!r}" for opcja, wartosc in zle)
                + " — prawdopodobnie zły format albo inna nazwa.\n" + _PORADA_FILTROW))
        # Rozpoznana strona wyników z zerem (i zero w kopii, jeśli jest) — jedyna droga `szukaj` do kodu 1 (przy
        # CBOSA_INSECURE_TLS=1 z adnotacją o transporcie, tak jak wynik; --strict zablokował to już wyżej kodem 2)
        raise BrakWynikow(_z_uwaga_o_transporcie(
            "Brak wyników (zweryfikowane zero). Uwaga: wyszukiwarka CBOSA wymaga dokładnych "
            "wartości — spróbuj prostszej frazy, bez --sad, albo sprawdź sygnaturę/symbol."
            + porownanie.dopisek_do_zera() + ("\n" + uwaga if uwaga else "")))
    if not [p for p in pozycje if not p["powiazane"]]:
        # licznik > 0 (albo nieczytelny), a na stronie żadnego trafienia: np. --strona za końcem
        # wyników albo zmiana układu listy — to NIE jest zweryfikowany brak → kod 2
        sys.exit(_z_uwaga_o_transporcie(
            f"BŁĄD: strona {strona} wyników CBOSA nie zawiera żadnego orzeczenia, choć licznik podaje "
            f"{total if total is not None else '?'} trafień — to NIE jest zweryfikowany brak. "
            + (f"Wyników jest {total} (liczba stron po 10: {-(-total // 10)}); " if total else "")
            + "sprawdź numer --strona albo ponów zapytanie bez niego."))
    uwaga = "\n".join(u for u in (*porownanie.ostrzezenia(), uwaga) if u)
    if a.json:
        print(json.dumps(_dane_z_transportem(
                         {**porownanie.klucze(), "total": total, "strona": strona, "komunikat": komunikat,
                          **({"uwaga": uwaga} if uwaga else {}), "wyniki": pozycje}),
                         ensure_ascii=False, indent=2)); return
    print(porownanie.wiersz_pokrycia())
    _drukuj_uwage_o_transporcie()
    if uwaga:
        print(uwaga + "\n")
    if porownanie.opis_trafien():
        print(porownanie.opis_trafien())
    _drukuj_liste(total, pozycje, strona, porownanie)


def cmd_orzeczenie(a):
    podany = a.doc_id.strip()
    with _kopia_lokalna(a) as kopia:
        if _to_numer(podany, kopia):
            _orzeczenie_po_numerze(a, podany, kopia)
        elif a.zrodlo == "kopia":
            sys.exit(f"BŁĄD: {podany!r} to doc_id strony CBOSA, a archiwum NSA nie zawiera doc_id. Z --zrodlo kopia "
                     "podaj `numer` rekordu (np. lu66323-87817) z komendy szukaj albo sygnatura.")
        else:
            _orzeczenie_po_doc_id(a, podany.upper(), kopia)


def _to_numer(podany, kopia):
    """Czy argument to `numer` rekordu (lu66323-87817), a nie doc_id (8889489BE0)? Numer w rodzaju „bd12345”
    wygląda jak doc_id pisany małymi literami — rozstrzyga obecność w kopii w podanej pisowni."""
    if not re.fullmatch(r"[A-F0-9]{6,}", podany.upper()):
        return True
    try:
        return kopia is not None and bool(_uzasadnienia_w_kopii(kopia, [podany]))
    except sqlite3.Error:  # uszkodzona kopia nie może odciąć dostępu do strony CBOSA
        return False


class _StronaOdrzucona(VerificationUnknown):
    """Strona /doc/{id} przyszła, ale nie wolno jej użyć. To nie awaria CBOSA, więc bez odczytu z pamięci."""


def _pobierz_orzeczenie(a, doc_id):
    """Strona /doc/{id} → sparsowane orzeczenie (zapisane w pamięci podręcznej) albo VerificationUnknown."""
    d = _orzeczenie(_fetch(f"/doc/{doc_id}"), doc_id)
    try:
        _sprawdz_transport_strict(a)
    except VerificationUnknown as e:
        raise _StronaOdrzucona(*e.args) from e
    if not d.get("tytul") and not d.get("metadane"):
        # strona pobrana, ale nierozpoznana (przebudowa HTML? strona błędu z HTTP 200?) —
        # UNKNOWN z podpowiedzią; także --json nie może emitować pozornie poprawnego wyniku
        raise _StronaOdrzucona(f"nie udało się rozpoznać strony orzeczenia {doc_id} — "
                               f"sprawdź w przeglądarce: {d['url']}")
    _pamiec_zapisz(d)
    return d


_PORADA_DOC_ID_W_KOPII = (
    " Treść może być w lokalnej kopii bazy NSA, ale plik NSA nie zawiera doc_id, więc poszukaj orzeczenia po "
    "sygnaturze: sygnatura \"<sygnatura>\" albo szukaj --sygnatura \"<sygnatura>\"; wynik poda `numer` rekordu, a "
    "treść pokaże: orzeczenie <numer>.")


def _orzeczenie_po_doc_id(a, doc_id, kopia=None):
    ostrzezenie = pobrano = None  # ustawione tylko przy treści z pamięci podręcznej
    try:
        d = _pobierz_orzeczenie(a, doc_id)
    except _StronaOdrzucona:
        raise
    except VerificationUnknown as e:
        d, pobrano = _awaryjnie_z_pamieci(a, "doc_id", doc_id, e,
                                           "" if kopia is None else _PORADA_DOC_ID_W_KOPII)[0]
        ostrzezenie = (f"UWAGA: CBOSA niedostępna ({e}). Poniżej treść z pamięci podręcznej, pobrana "
                       f"{pobrano[:10]}; prawomocność według stanu z tego dnia — przed zacytowaniem "
                       "potwierdź w CBOSA.")
    _pokaz_orzeczenie(a, d, "pamiec" if pobrano else "cbosa", [ostrzezenie], pobrano=pobrano)


def _orzeczenie_po_numerze(a, numer, kopia):
    """Treść z kopii; z --potwierdz albo --strict zastępuje ją strona CBOSA o tym samym numerze rekordu."""
    global _transport_tls_verified
    if kopia is None:
        sys.exit(f"Nieprawidłowy doc_id: {numer!r} (identyfikator ze strony wyników, np. 8889489BE0). Jeśli to `numer` "
                 "rekordu (np. lu66323-87817), to jest on identyfikatorem orzeczenia w lokalnej kopii bazy NSA, "
                 + ("której nie sprawdzono (--zrodlo siec). Podaj doc_id z komendy szukaj albo sygnatura."
                    if a.zrodlo == "siec" else "a gotowej kopii nie ma. Podaj doc_id z komendy szukaj albo sygnatura. "
                                               + _PORADA_KOPII))
    if a.zrodlo == "kopia" and (a.potwierdz or a.strict):
        sys.exit("BŁĄD: --potwierdz i --strict wymagają potwierdzenia prawomocności w CBOSA, a --zrodlo kopia "
                 "zabrania pytać sieć. Usuń jedną z tych opcji.")
    try:
        d = baza_orzeczenie(kopia.con, numer)
    except (sqlite3.Error, ValueError, LookupError) as e:
        raise VerificationUnknown(f"lokalna kopia bazy NSA jest uszkodzona ({e})",
                                  porada="Zbuduj ją ponownie (baza usun, potem baza zbuduj) albo podaj doc_id "
                                         "strony CBOSA.") from e
    if d is None:
        sys.exit(f"BŁĄD: orzeczenia {numer!r} nie ma w lokalnej kopii bazy NSA, {kopia.opis}. To nie znaczy, że "
                 "orzeczenie nie istnieje: mogło zostać opublikowane później, plik NSA mógł je pominąć albo identyfikator "
                 "jest błędny. Numery (np. lu66323-87817) i doc_id (np. 8889489BE0) bierz z komendy szukaj albo sygnatura.")
    nieudane = None
    if a.potwierdz or a.strict:
        try:
            strona = _potwierdz_w_sieci(a, d)
        except VerificationUnknown as e:
            if a.strict:
                raise _z_dopiskiem(e, f"Orzeczenie {numer} jest w lokalnej kopii ({kopia.opis}), ale tryb strict nie "
                                      "zwraca treści bez potwierdzonej prawomocności; bez --strict dostaniesz ją z "
                                      "ostrzeżeniem.") from e
            nieudane = e
        else:
            _pokaz_orzeczenie(a, strona, "cbosa+kopia", [kopia.uwaga_o_wieku()], kopia=kopia)
            return
    _transport_tls_verified = True  # nieudane potwierdzenie w sieci nie dotyczy treści z kopii
    ostrzezenia = [
        f"UWAGA: treść z lokalnej kopii bazy NSA, {kopia.opis}; prawomocność NIEPOTWIERDZONA (archiwum NSA jej nie "
        "zawiera) — " + (f"potwierdzenie w CBOSA nie powiodło się: {nieudane}. Przed zacytowaniem powtórz: "
                         if nieudane else "przed zacytowaniem potwierdź: ") + f"orzeczenie {numer} --potwierdz"]
    for wpis, pobrano in (_pamiec_czytaj("numer", numer) or [])[:1]:
        d["prawomocnosc_z_pamieci"] = {"prawomocne": wpis.get("prawomocne"), "pobrano": pobrano}
        ostrzezenia.append(f"UWAGA: strona CBOSA pobrana {pobrano[:10]} miała oznaczenie: "
                           + (wpis.get("prawomocnosc") or "brak oznaczenia prawomocności")
                           + " — to informacja z tamtego dnia, nie potwierdzenie.")
    nsa = _wyroki_nsa_w_sprawie_wsa(d)
    if nsa:
        ostrzezenia.append("UWAGA: z tym orzeczeniem WSA powiązany jest wyrok NSA (" + "; ".join(map(_wskazanie, nsa))
                           + ") — NSA mógł je uchylić; sprawdź „Treść wyniku” wyroku NSA.")
    if not d["uzasadnienie"]:
        ostrzezenia.append(f"UWAGA: w kopii orzeczenie nie ma uzasadnienia — mogło zostać opublikowane po {kopia.data}; "
                           f"aktualną treść daje: orzeczenie {numer} --potwierdz")
    _pokaz_orzeczenie(a, d, "kopia", [*ostrzezenia, kopia.uwaga_o_wieku()], kopia=kopia)


def _potwierdz_w_sieci(a, d):
    """Orzeczenie z kopii → strona CBOSA o tym samym `numer`; VerificationUnknown mówi, czemu się nie udało.

    Droga: wyszukanie po sygnaturze → pozycja listy o tym numerze → jej doc_id → strona, która sama musi nieść
    ten numer. Zgodność sygnatury nie wystarcza: jedna sprawa miewa kilka orzeczeń."""
    numer = d["numer"]
    if not d.get("sygnatura"):
        raise VerificationUnknown("kopia nie zna sygnatury tego orzeczenia, więc nie da się go wyszukać w CBOSA")
    total, pozycje, _ = _szukaj(_formularz(argparse.Namespace(sygnatura=d["sygnatura"])))
    stron, strona = min(-(-(total or 0) // 10), MAX_STRON_POTWIERDZENIA), 1
    while not any(p["numer"] == numer for p in pozycje) and strona < stron:
        strona += 1
        pozycje = _wyniki(_fetch(f"/cbo/find?p={strona}"))[1]
    doc_id = next((p["doc_id"] for p in pozycje if p["numer"] == numer), None)
    if not doc_id:
        raise VerificationUnknown(f"wśród trafień CBOSA dla sygnatury {d['sygnatura']} nie ma rekordu {numer} (trafień: "
                                  f"{total if total is not None else '?'}, sprawdzonych stron: {strona})",
                                  porada=f"Obejrzyj trafienia: sygnatura \"{d['sygnatura']}\".")
    try:
        strona_cbosa = _pobierz_orzeczenie(a, doc_id)
    except SystemExit as e:  # HTTP 404/410
        raise VerificationUnknown(str(e.code)) from e
    if strona_cbosa["numer"] != numer:
        raise VerificationUnknown(f"strona CBOSA {doc_id} ma numer rekordu {strona_cbosa['numer']}, a nie {numer}")
    return strona_cbosa


def _pokaz_orzeczenie(a, d, pokrycie, ostrzezenia, pobrano=None, kopia=None):
    """Wspólne zakończenie `orzeczenie`: kontrola --strict, --fragment, JSON albo wydruk. `pokrycie` mówi, skąd
    jest treść: „cbosa” i „cbosa+kopia” = strona CBOSA, „pamiec” = zapis z dnia `pobrano`, „kopia” = archiwum NSA."""
    z_kopii = pokrycie == "kopia"
    identyfikator = d.get("doc_id") or d["numer"]
    for klucz in ("numer", "prawomocne", "prawomocnosc"):
        d.setdefault(klucz, None)
    uwaga = "\n".join(u for u in (*ostrzezenia, "" if z_kopii else _uwaga_o_prawomocnosci(d)) if u)
    if uwaga:
        d["uwaga"] = uwaga
    if not z_kopii:
        _sprawdz_prawomocnosc_strict(a, d)  # cała weryfikacja PRZED emisją wyniku (także --json)
    if a.json:
        potwierdzona = pokrycie in ("cbosa", "cbosa+kopia") and d["prawomocne"] is not None and _transport_tls_verified
        print(json.dumps(_dane_z_transportem(
                         {"pokrycie": pokrycie, **({"pamiec_pobrano": pobrano} if pobrano else {}),
                          **({"stan_kopii": kopia.stan} if kopia else {}),
                          "prawomocnosc_potwierdzona": potwierdzona, **d}),
                         ensure_ascii=False, indent=2)); return
    txt = d.get("uzasadnienie") or ""
    spans = None
    if a.fragment:  # rozstrzygnięcie --fragment PRZED wydrukiem: przy kodzie ≠ 0 stdout zostaje pusty
        if not txt and z_kopii:
            sys.exit(f"BŁĄD: nie można sprawdzić frazy {a.fragment!r} — w lokalnej kopii ({kopia.opis}) orzeczenie "
                     f"{_kto(d)} nie ma uzasadnienia; mogło zostać opublikowane później. To NIE jest brak frazy w "
                     f"orzeczeniu. Aktualna treść: orzeczenie {identyfikator} --potwierdz")
        if not txt:
            # bez uzasadnienia nie da się sprawdzić frazy — to nie „frazy nie ma” (kod 2, jak w saos.py)
            sys.exit(_z_uwaga_o_transporcie(
                f"BŁĄD: nie można sprawdzić frazy {a.fragment!r} — strona CBOSA {_kto(d)} "
                "nie ma sekcji „Uzasadnienie” (orzeczenie bez uzasadnienia albo uzasadnienie jeszcze "
                "nieopublikowane). To NIE jest brak frazy w orzeczeniu. Metadane i sentencja: "
                f"orzeczenie {identyfikator} bez --fragment; źródło: {d['url']}"))
        spans = _fragmenty(txt, a.fragment)
        if not spans and z_kopii:  # dane lokalne nigdy nie dają kodu 1
            sys.exit(f"BŁĄD: frazy {a.fragment!r} nie ma w uzasadnieniu z lokalnej kopii bazy NSA, {kopia.opis} — to NIE "
                     "jest brak zweryfikowany w CBOSA. Spróbuj inną frazą albo sprawdź aktualną treść: "
                     f"orzeczenie {identyfikator} --potwierdz")
        if not spans and pobrano:
            sys.exit(f"BŁĄD: frazy {a.fragment!r} nie ma w uzasadnieniu z pamięci podręcznej (pobranym "
                     f"{pobrano[:10]}), a CBOSA jest niedostępna — to NIE jest zweryfikowany brak. "
                     "Spróbuj inną frazą albo ponów, gdy CBOSA wróci.")
        if not spans:
            raise BrakWynikow(_z_uwaga_o_transporcie(
                f"Nie znaleziono frazy {a.fragment!r} w uzasadnieniu ({len(txt)} znaków). "
                "Spróbuj inną frazą."))
    print(_wiersz_pokrycia(pokrycie, co="strona orzeczenia", stan=kopia.opis if kopia else "",
                           powod="prawomocność niepotwierdzona"))
    _drukuj_uwage_o_transporcie()
    if uwaga:
        print(uwaga + "\n")
    print(f"# {d.get('tytul', identyfikator)}   [{identyfikator}]")
    for k in ("Data orzeczenia", "Sąd", "Sędziowie", "Symbol z opisem", "Hasła tematyczne",
              "Skarżony organ", "Treść wyniku", "Powołane przepisy", "Sygn. powiązane"):
        v = d["metadane"].get(k)
        if v:
            v1 = re.sub(r"\s*\n\s*", " | ", v.strip())
            print(f"  {k}: {v1[:500]}")
        if k == "Data orzeczenia":
            print(f"  Prawomocność: {_etykieta_prawomocnosci(d)}"
                  + (f" — stan z {pobrano[:10]}" if pobrano else ""))
    # warunki NSA: przy treści z archiwum podaje się źródło i dzień, z którego pochodzi plik
    print(f"  Źródło: CBOSA (NSA), plik bazy z dnia {kopia.data} ({d['plik']})" if z_kopii
          else f"  Źródło: {d['url']}")
    for p in d.get("powiazane") or []:
        ident = p.get("doc_id") or p.get("numer")
        print("  ↳ powiązane: " + (f"[{ident}]  " if ident else "") + p["opis"])
    if d.get("tezy"):
        print(f"\n## Tezy\n{d['tezy']}")
    if d.get("sentencja"):
        print(f"\n## Sentencja\n{d['sentencja']}")
    print(f"\n## Uzasadnienie ({len(txt)} znaków)")
    if not txt:
        print(f"(brak uzasadnienia w kopii ze stanem na {kopia.data} — mogło zostać opublikowane później)" if z_kopii
              else "(brak opublikowanego uzasadnienia — zob. stronę źródłową wyżej)")
        _drukuj_zdanie_odrebne(d)
        return
    if spans:
        for i, (s, e) in enumerate(spans):
            if i:
                print("\n[...]\n")
            # „…" na brzegu = w tym miejscu okno ucina tekst (brzeg dopasowany do granicy
            # zdania/wyrazu, więc wycinek nie zaczyna się ani nie kończy w środku słowa)
            print(("…" if s > 0 else "") + txt[s:e].strip() + (" …" if e < len(txt) else ""))
        print(f"\n(okna: {len(spans)} — „…” oznacza ucięcie; pominięto resztę; pełna treść: bez --fragment)")
        if d.get("odrebne"):
            print(f"(orzeczenie ma też zdanie odrębne, {len(d['odrebne'])} znaków — pełna treść: bez --fragment)")
        return
    if len(txt) > 40000:
        print(f"(UWAGA: długie uzasadnienie {len(txt)} znaków — do wycinka użyj --fragment \"<fraza>\")\n")
    print(txt)
    _drukuj_zdanie_odrebne(d)


def _drukuj_zdanie_odrebne(d):
    if d.get("odrebne"):  # osobna sekcja strony CBOSA i osobne pole archiwum NSA
        print(f"\n## Zdanie odrębne\n{d['odrebne']}")


def _drukuj_sygnature_z_pamieci(a, sig, wpisy, e):
    """`sygnatura` przy niedostępnej wyszukiwarce: orzeczenia o tej samej pełnej sygnaturze z pamięci."""
    uwaga = (f"UWAGA: CBOSA niedostępna ({e}). Poniżej wyłącznie orzeczenia pobrane wcześniej; to NIE jest "
             f"wyszukiwanie — inne orzeczenia o sygnaturze {sig!r} mogą istnieć. Przed zacytowaniem "
             "potwierdź w CBOSA.")
    if a.json:
        print(uwaga, file=sys.stderr)
        wyniki = [{"doc_id": d["doc_id"], "numer": d.get("numer"), "opis": d.get("tytul") or d["doc_id"],
                   "snippet": "", "powiazane": False, "konczace": None, "w_kopii": None,
                   "ma_uzasadnienie_w_kopii": None, "pamiec_pobrano": pobrano} for d, pobrano in wpisy]
        print(json.dumps(_dane_z_transportem(  # total = licznik CBOSA, a tego teraz nie znamy
                         {"pokrycie": "pamiec", "trafienia_cbosa": None, "trafienia_kopia": None,
                          "stan_kopii": None, "total": None, "komunikat": "", "uwaga": uwaga,
                          "wyniki": wyniki}),
                         ensure_ascii=False, indent=2)); return
    print(_wiersz_pokrycia("pamiec"))
    print(uwaga + "\n")
    for d, pobrano in wpisy:
        print(f"  [{d['doc_id']}]  {d.get('tytul') or d['doc_id']}  (pobrano {pobrano[:10]})")
    print("\nPełna treść z pamięci: orzeczenie <doc_id>")


def cmd_sygnatura(a):
    sig = " ".join(a.sygnatura).strip()
    with _kopia_lokalna(a) as kopia:
        _wykonaj_sygnature(a, sig, kopia)


def _wykonaj_sygnature(a, sig, kopia):
    form = {"wszystkieSlowa": "", "wystepowanie": "gdziekolwiek", "odmiana": "on",
            "sygnatura": sig, "sad": "dowolny", "rodzaj": "dowolny", "symbole": "",
            "odDaty": "", "doDaty": "", "sedziowie": "", "funkcja": "", "submit": "Szukaj"}
    if kopia is not None and not sig:  # puste kryterium pasowałoby w kopii do każdego orzeczenia
        sys.exit('BŁĄD: podaj sygnaturę, np. sygnatura "II FSK 2870/18".')
    if a.zrodlo == "kopia":
        _wynik_z_kopii(a, form, 1, kopia, sygnatura=sig)
        return
    try:
        total, pozycje, komunikat = _szukaj(form)
    except VerificationUnknown as e:
        if kopia is not None:
            _wynik_z_kopii(a, form, 1, kopia, awaria=e, sygnatura=sig)
            return
        _drukuj_sygnature_z_pamieci(a, sig, _awaryjnie_z_pamieci(a, "sygnatura", _norm_sygn(sig), e), e)
        return
    _sprawdz_transport_strict(a)
    if total is None and not pozycje:
        if komunikat:
            sys.exit(f"CBOSA odrzuciło zapytanie: {komunikat}")
    glowne = [p for p in pozycje if not p["powiazane"]]
    porownanie = _Porownanie(kopia, form, 1, total, pozycje)
    if not glowne and total == 0 and porownanie.trafienia:
        _wynik_z_kopii(a, form, 1, kopia, porownanie=porownanie, sygnatura=sig)
        return
    if not glowne and _znak_organu(sig):  # numer decyzji organu: skutek anonimizacji, nie brak → kod 2
        sys.exit(_z_uwaga_o_transporcie(_uwaga_anonimizacja(_znak_organu(sig))))
    if not glowne and total == 0:  # rozpoznana strona „Nie znaleziono orzeczeń…” → kod 1
        raise BrakWynikow(_z_uwaga_o_transporcie(
            f"Nie znaleziono orzeczenia o sygnaturze {sig!r} w CBOSA.\n"
            "Sygnatury sądów administracyjnych mają formę np. \"II FSK 2870/18\" (NSA) "
            "albo \"I SA/Bk 226/18\" (WSA). SN/TK/sądy powszechne/KIO → skill prawo-pl-saos."
            + porownanie.dopisek_do_zera()))
    if not glowne:  # licznik > 0 albo nieczytelny, a pozycji brak — nie da się potwierdzić braku → kod 2
        sys.exit(_z_uwaga_o_transporcie(
            f"BŁĄD: strona wyników CBOSA dla sygnatury {sig!r} nie zawiera żadnego orzeczenia, choć "
            f"licznik podaje {total if total is not None else '?'} trafień — to NIE jest zweryfikowany "
            "brak (zmiana układu strony?). Sprawdź w przeglądarce: " + BASE + "/cbo/query"))
    uwagi = porownanie.ostrzezenia() + _uwagi_sygnatury(sig, total, glowne)
    if a.json:
        for u in uwagi:  # stdout zostaje czystym JSON-em (jak w saos.py)
            print(u, file=sys.stderr)
        print(json.dumps(_dane_z_transportem(
                         {**porownanie.klucze(), "total": total, "komunikat": komunikat,
                          **({"uwaga": "\n".join(uwagi)} if uwagi else {}), "wyniki": pozycje}),
                         ensure_ascii=False, indent=2)); return
    print(porownanie.wiersz_pokrycia())
    _drukuj_uwage_o_transporcie()
    if porownanie.opis_trafien():
        print(porownanie.opis_trafien())
    print(f"Sygnatura {sig!r}: dopasowań {total}\n")
    for u in uwagi:
        print(u + "\n")
    for p in pozycje:
        prefiks = "  ↳ powiązane: " if p["powiazane"] else "  "
        print(f"{prefiks}[{p['doc_id']}]  {p['opis']}{_dopisek_konczace(p)}")
        if porownanie.wiersz_pozycji(p):
            print("    " + porownanie.wiersz_pozycji(p))
    if len(glowne) == 1:
        print(f"\nPełna treść: orzeczenie {glowne[0]['doc_id']}")
    else:
        print(f"\nPełna treść: orzeczenie <doc_id> — wybierz z listy po sygnaturze, rodzaju i dacie "
              f"(np. orzeczenie {glowne[0]['doc_id']})")


def _norm_sygn(s):
    return re.sub(r"\s+", " ", s or "").strip().upper()


def _uwagi_sygnatury(sig, total, glowne, z_kopii=False):
    """Ostrzeżenia przy wielu dopasowaniach `sygnatura` (audyt 13.11.2026, punkt „kolizje sygnatur”).

    CBOSA dopasowuje pole sygnatury po CAŁYCH członach, nie po całości: „SA/Wa 1/20” (bez numeru
    wydziału) zwraca 8 różnych spraw z wydziałów I–VIII WSA w Warszawie, a „II SA/Wa 2559/19” —
    wyrok i postanowienie tej samej sprawy. Dotąd silnik wskazywał wtedy pierwsze trafienie jako
    „Pełna treść”, a przy ponad 10 trafieniach po cichu pokazywał tylko pierwszą stronę. Lokalna
    kopia (`z_kopii`) dopasowuje sygnaturę tak samo."""
    kto, gdzie = ("lokalna kopia", "w kopii") if z_kopii else ("CBOSA", "w CBOSA")
    uwagi = []
    sygnatury = {}  # znormalizowana → pierwsza postać z CBOSA (kolejność trafień)
    for p in glowne:
        s = p["opis"].split(" - ")[0].strip()
        sygnatury.setdefault(_norm_sygn(s), s)
    if len(sygnatury) > 1:
        uwagi.append(f"UWAGA: {kto} dopasowuje sygnaturę po fragmencie — trafienia mają różne sygnatury "
                     f"({len(sygnatury)}), czyli dotyczą różnych spraw: {', '.join(sygnatury.values())}. Podaj "
                     "pełną sygnaturę (z numerem wydziału, np. „II SA/Wa 1/20”, i skrótem miasta WSA) albo "
                     "wybierz sprawę z listy — nie cytuj pierwszego trafienia w ciemno.")
    else:
        jedyna = next(iter(sygnatury.values()))
        if _norm_sygn(jedyna) != _norm_sygn(sig):  # np. „FSK 2870/18” → tylko „II FSK 2870/18”
            uwagi.append(f"UWAGA: {kto} dopasowała zapytanie {sig!r} do sygnatury {jedyna!r} — sprawdź, czy "
                         f"to ta sprawa ({kto} dopasowuje sygnaturę po fragmencie).")
        if len(glowne) > 1:
            ile = max(total or 0, len(glowne))
            if ile > len(glowne) and _norm_sygn(jedyna) != _norm_sygn(sig):
                ile = f"co najmniej {len(glowne)}"  # niepełna sygnatura: na dalszych stronach mogą być inne sprawy
            uwagi.append(f"UWAGA: sygnatura {jedyna!r} ma {gdzie} kilka orzeczeń ({ile}), np. wyrok i "
                         "postanowienie w tej samej sprawie — wybierz właściwe po rodzaju i dacie.")
    if total and total > len(glowne):
        uwagi.append(f"UWAGA: pokazano {len(glowne)} z {total} trafień (pierwsza strona wyników {'z kopii' if z_kopii else 'CBOSA'}). "
                     f"Kolejne: szukaj --sygnatura \"{sig}\" --strona 2")
    return uwagi


# ── Lokalna kopia bazy NSA ───────────────────────────────────────────────────────────────
# NSA udostępnia całą CBOSA jako jeden plik tar.gz (baza-orzeczenia.nsa.gov.pl). Komendy `baza …` budują
# z niego JEDNĄ kopię: cały plik (bez zakresów i wycinków). Kopia w budowie leży w osobnym pliku i nigdy
# nie służy do zapytań: częściowe dane wyglądałyby jak „nie ma takiego orzeczenia”.
BAZA_URL = "https://baza-orzeczenia.nsa.gov.pl/"
SCHEMAT_BAZY = 1
PLIK_BAZY, PLIK_ROBOCZY = "baza.sqlite", "baza.robocza.sqlite"
GB = 10 ** 9
MIN_WOLNE_BAJTY = 18 * GB          # gotowa kopia pełnej bazy (13,3 GB) + zapas na scalanie indeksów
MAX_WPIS = 64 * 1024 * 1024        # paczka .jsonl.gz w archiwum (typowo 0,6 MB)
MAX_PACZKA = 512 * 1024 * 1024     # paczka po dekompresji (typowo 2 MB)
PACZEK_W_TRANSAKCJI = 200          # paczek z orzeczeniami; przerwanie procesu traci najwyżej tyle pracy
OPCJA_DO = "--do"
LIMIT_KANDYDATOW = 3000            # orzeczeń czytanych w całości przy sprawdzaniu frazy w cudzysłowie
ODSTEPY_SIECI = (2, 4, 8, 15, 30, 60, 60, 60)  # kolejne ponowienia bez postępu
MAX_WZNOWIEN = 100                 # łącznie na jedną budowę
_WZOR_PELNEJ = re.compile(r"(\d{4}-\d{2}-\d{2})_pełna_baza\.tgz")
_WZOR_PACZKI = re.compile(r"data-[^/]*\.jsonl\.gz")
_SEKCJE = ("sentencja", "tezy", "uzasadnienie", "odrebne")
_PORADA_PLIK = ("Możesz pobrać archiwum ręcznie (np. przeglądarką) z " + BAZA_URL + " i zbudować kopię "
                "poleceniem: cbosa.py baza zbuduj --plik <archiwum.tgz>.")

# Certyfikat pośredni „Certum OV TLS G2 R39 CA” (ważny do 2039-06-05). Serwer plików NSA go nie wysyła, więc
# bez niego weryfikacja się nie udaje. To uzupełnienie łańcucha, nie obejście weryfikacji: certyfikat
# serwera i nazwa hosta są nadal sprawdzane.
# SHA-256: F54CE21EA0F79548F1201A619049CA15F065E49A69F26FB9CF1282C7EECF9C4C
_CERTUM_POSREDNI = """\
-----BEGIN CERTIFICATE-----
MIIGnDCCBISgAwIBAgIQL3siWJoN/OIwfCzWQQ2l0TANBgkqhkiG9w0BAQ0FADB6
MQswCQYDVQQGEwJQTDEhMB8GA1UEChMYQXNzZWNvIERhdGEgU3lzdGVtcyBTLkEu
MScwJQYDVQQLEx5DZXJ0dW0gQ2VydGlmaWNhdGlvbiBBdXRob3JpdHkxHzAdBgNV
BAMTFkNlcnR1bSBUcnVzdGVkIFJvb3QgQ0EwHhcNMjQwNjE4MDc0MzM5WhcNMzkw
NjA1MDc0MzM5WjBSMQswCQYDVQQGEwJQTDEhMB8GA1UECgwYQXNzZWNvIERhdGEg
U3lzdGVtcyBTLkEuMSAwHgYDVQQDDBdDZXJ0dW0gT1YgVExTIEcyIFIzOSBDQTCC
AiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBANw24OpN/0bzx97YiBg/ZGtr
3irXh0sSNLGtbWywvzN2Pudp3aC78R7PW9e5fiM3g5ILQkoovatl28TMSiI7fjWx
DueeOo6lYuVql3CdHEjqjHTpY9yqWZZuHiW126PBJj+X/JdLsX121QiQWaKTUlSk
FEnop4DvbixhxPZ/hUehXGbyWB1lRZeFtpqHWVxDRFiIrMlH8cYCmKVKZ/5xCKkJ
f0T5D09xEUkSMB6Zk+D3rxdOCBUhNgr0UvJKUBVMw9USwGtTjGT2AUsABZfi46ih
1OqCZHVUljo4zQz29NXC6RVolYLJnaTVIg1RE+AgxFyFo44r2RqxU6nOzgliV6DL
Edj1LERytVE2TmTOO1nHJAPUeIh6kYz2jdNbYg+8tvkPU4LvWCfJqUEpZbivbpzU
zqg0OyoKHKzG85ddzYr0Cwy81oLC73QIZPlU2A1bAFkrvipIfsoqoP2L56K5qHMv
dB6SAYw88xy8ka15yCXb+mAHXe5F0Eezpmc9f7uM81dUz1+9au/1uLv+plq/FUPw
eyegw9He7GDD5J37q4Qqymyq8GVlYWvyovmPLjr1maeXcjxeHp2WKfJ4a0skw9+Q
iHJ0t7r6v5XOPSA19o2R9DGNYgyLdtnOiqmEkNb2jHtyiCdwRaxBr0g7I6Yus2K+
NTCHTrwAUXtCYruItav7AgMBAAGjggFEMIIBQDBxBggrBgEFBQcBAQRlMGMwNwYI
KwYBBQUHMAKGK2h0dHA6Ly9zdWJjYS5yZXBvc2l0b3J5LmNlcnR1bS5wbC9jdHJj
YS5jZXIwKAYIKwYBBQUHMAGGHGh0dHA6Ly9zdWJjYS5vY3NwLWNlcnR1bS5jb20w
HwYDVR0jBBgwFoAUjPscdbwC059OLkjZ+WBUqsSzT/owEgYDVR0TAQH/BAgwBgEB
/wIBADA1BgNVHR8ELjAsMCqgKKAmhiRodHRwOi8vc3ViY2EuY3JsLmNlcnR1bS5w
bC9jdHJjYS5jcmwwHQYDVR0lBBYwFAYIKwYBBQUHAwIGCCsGAQUFBwMBMA4GA1Ud
DwEB/wQEAwIBBjARBgNVHSAECjAIMAYGBFUdIAAwHQYDVR0OBBYEFOh5B22Ng/ua
eWNjvKUyY7MFQXKpMA0GCSqGSIb3DQEBDQUAA4ICAQCSG/4LEdJwHfsoNZtS5eqx
dEQa9+KOlv7ILnSWvoweaxyfUDlFGZA1O5A/SEAF1LWvZaYGdmUbCi1l0yajYiYu
97TtcETWOTWK+X2KKPO51XREGRJH/BVKSdJKVXZpXrSmOK+7r3VdcrZHrrf4G67t
h9sQUpwfNS0sBXcrhkhDDutqt6bbDC4bmfZr39PD7eYKhGPFvhWGf3JhP406nZLG
QO19lOJZJpaxFNJY2SjyWW0ro0dEET0OOHTAIIw6pgVS6kpi881gYPwyf3IXvgVY
2+q5lcbAc/AsK2AaR7qJSa4q8gMNFSFY03M2exLXhDWj0EQmkWuAX6ouf9uQ+q6D
C7PrdMviSlZOK5fnEWKj69OS2CZC8kBPedUAEOMZsUDfPiII3I8MLLG+hy6823cE
RJtYUJ6dUgVHINgtZqB1bSDiw7/rDQapxi3w7ehSPOkgpS8v1wJqx1eDl+afNqll
1c69gNgqGavuwVeulyDEBoJeeW5UmHRPpIbZ6t9yf2xK5c9YY31L5jpBQZukejtF
EtWit9azygO+HsT6xJL7nRjNX40+ksKvTZVvxr5LDJpjntIVckyt2XXnoq9nwvuF
Dnb+Csc4S+9ppsgDFp6Mj4+5SI8AKa0oMmsUBH2n3s2f76uxeSuEURwuxTMFJ7Ui
el23wRxXFIL7DPC9VE11xA==
-----END CERTIFICATE-----
"""


class BudowaNiekompletna(Exception):
    """Archiwum nieczytelne albo niepełne: kopii z niego nie wolno użyć."""


class KopiaUszkodzona(Exception):
    """Zbudowany plik nie przeszedł kontroli spójności: nie ma czego wznawiać, trzeba budować od nowa."""


def _dzis():
    return datetime.date.today()


def _ustawienia():
    """Zawartość ustawienia.json; nieczytelny plik nie blokuje pracy, ale jest zgłaszany."""
    sciezka = os.path.join(_katalog_danych(), "ustawienia.json")
    try:
        with open(sciezka, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError("oczekiwano obiektu JSON")
        return d
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        print(f"UWAGA: nie da się odczytać {sciezka} ({e}) — używam ustawień domyślnych.", file=sys.stderr)
        return {}


def _zapisz_ustawienie(klucz, wartosc):
    katalog = _katalog_danych()
    os.makedirs(katalog, exist_ok=True)
    d = _ustawienia()
    d[klucz] = wartosc
    sciezka = os.path.join(katalog, "ustawienia.json")
    with open(sciezka + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(sciezka + ".tmp", sciezka)


def _katalog_bazy():
    """Katalog lokalnej kopii: CBOSA_BAZA, potem ustawienia.json („baza”), potem <katalog danych>/baza."""
    if os.environ.get("CBOSA_BAZA"):
        return os.environ["CBOSA_BAZA"]
    zapisany = _ustawienia().get("baza")
    if isinstance(zapisany, str) and zapisany:
        return zapisany
    return os.path.join(_katalog_danych(), "baza")


# Źródło archiwum: serwer NSA albo plik lokalny. Oba mają read(n), pozycja, rozmiar, etag, last_modified.
class _BezPrzekierowan(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"nieoczekiwane przekierowanie na {newurl}",
                                     headers, fp)


def _kontekst_tls_plikow():
    """Zwykła weryfikacja TLS plus brakujące ogniwo łańcucha. CBOSA_INSECURE_TLS celowo tu nie działa."""
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cadata=_CERTUM_POSREDNI)
    return ctx


def _otworz_plik_nsa(url, naglowki=None):
    opener = urllib.request.build_opener(_BezPrzekierowan(),
                                         urllib.request.HTTPSHandler(context=_kontekst_tls_plikow()))
    req = urllib.request.Request(url, headers={
        "User-Agent": f"Mozilla/5.0 (compatible; prawo-pl-cbosa/{__version__}; "
                      f"+https://github.com/jamarpl21/prawo-pl-eli)",
        "Accept-Encoding": "identity", **(naglowki or {})})
    return opener.open(req, timeout=60)


def _czy_ponowic_plik(e):
    """Błąd serwera plików: True = przejściowy; trwały od razu kończy się VerificationUnknown."""
    if isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError) \
            or isinstance(e, ssl.SSLCertVerificationError):
        raise VerificationUnknown(
            f"błąd weryfikacji certyfikatu TLS serwera plików NSA ({getattr(e, 'reason', e)})",
            porada="Zaktualizuj certyfikaty systemowe (magazyn CA Pythona). " + _PORADA_PLIK) from e
    if isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code not in (408, 429):
        raise VerificationUnknown(f"serwer plików NSA odpowiedział HTTP {e.code} ({e.reason})",
                                  porada="Sprawdź w przeglądarce, czy plik jest dostępny: " + BAZA_URL) from e
    if _diagnoza(e) == PROXY:
        raise VerificationUnknown(
            f"blokada środowiska: proxy/zapora odrzuca połączenie z baza-orzeczenia.nsa.gov.pl ({e})",
            porada="Ponawianie nic nie da. " + _PORADA_PLIK) from e
    return True


def _lista_plikow_nsa():
    """Autoindex serwera plików → [{nazwa, url, rozmiar, data}] (data = z nazwy pełnej bazy albo None)."""
    for odstep in (2, 4, 8, None):
        try:
            with _otworz_plik_nsa(BAZA_URL) as r:
                strona = r.read(4 * 1024 * 1024).decode("utf-8", "replace")
            break
        except (OSError, http.client.HTTPException) as e:
            _czy_ponowic_plik(e)
            if odstep is None:
                raise VerificationUnknown(f"serwer plików NSA nie odpowiada ({e})",
                                          porada="Ponów za kilkanaście minut. " + _PORADA_PLIK) from e
            time.sleep(odstep)
    pliki = []
    for m in re.finditer(r'<a href="([^"]+)">[^<]*</a>([^\n<]*)', strona):
        href = html_mod.unescape(m.group(1))
        nazwa = unicodedata.normalize("NFC", urllib.parse.unquote(href))
        if "/" in nazwa or nazwa.startswith(("?", ".")):  # katalogi, sortowanie, „../”
            continue
        rozmiar = re.search(r"\s(\d+)\s*$", m.group(2))
        pelna = _WZOR_PELNEJ.fullmatch(nazwa)
        pliki.append({"nazwa": nazwa, "url": urllib.parse.urljoin(BAZA_URL, href),
                      "rozmiar": int(rozmiar.group(1)) if rozmiar else None,
                      "data": pelna.group(1) if pelna else None})
    if not pliki:
        raise VerificationUnknown("nie rozpoznano listy plików na serwerze NSA (zmiana układu strony?)",
                                  porada=_PORADA_PLIK)
    return pliki


def _najnowsza_pelna(pliki):
    pelne = [p for p in pliki if p["data"]]
    if not pelne:
        raise VerificationUnknown("na serwerze NSA nie ma pliku RRRR-MM-DD_pełna_baza.tgz; są: "
                                  + ", ".join(p["nazwa"] for p in pliki), porada=_PORADA_PLIK)
    return max(pelne, key=lambda p: p["data"])


class _ZrodloSieciowe:
    """Strumień HTTP, który po zerwaniu wznawia się od bieżącej pozycji (Range + If-Range)."""
    rodzaj = "siec"

    def __init__(self, url, nazwa):
        self.url, self.nazwa = url, nazwa
        self.pozycja, self.rozmiar, self.etag, self.last_modified = 0, None, "", ""
        self._r, self._bez_postepu, self._wznowien = None, 0, 0
        while self._r is None:
            self._sprobuj_polaczyc()

    def _sprobuj_polaczyc(self):
        try:
            self._polacz()
        except (OSError, http.client.HTTPException) as e:
            self.close()
            _czy_ponowic_plik(e)
            self._odczekaj(e)

    def _polacz(self):
        naglowki = {}
        if self.pozycja:
            naglowki["Range"] = f"bytes={self.pozycja}-"
            walidator = self.etag if self.etag and not self.etag.startswith("W/") else self.last_modified
            if walidator:
                naglowki["If-Range"] = walidator
        r = _otworz_plik_nsa(self.url, naglowki)
        if self.rozmiar is None:
            dlugosc = r.headers.get("Content-Length") or ""
            if not dlugosc.isdigit():
                r.close()
                raise VerificationUnknown("serwer NSA nie podał rozmiaru pliku — nie da się potwierdzić, że "
                                          "pobrano całość", porada=_PORADA_PLIK)
            self.rozmiar = int(dlugosc)
            self.etag = r.headers.get("ETag") or ""
            self.last_modified = r.headers.get("Last-Modified") or ""
        elif self.pozycja:
            zakres = re.fullmatch(r"bytes (\d+)-\d+/(\d+)", (r.headers.get("Content-Range") or "").strip())
            if r.status != 206 or not zakres \
                    or (int(zakres.group(1)), int(zakres.group(2))) != (self.pozycja, self.rozmiar):
                r.close()
                raise VerificationUnknown("plik na serwerze NSA zmienił się w trakcie pobierania albo serwer "
                                          "nie wznowił go od właściwego miejsca",
                                          porada="Uruchom ponownie: cbosa.py baza zbuduj.")
        self._r = r

    def _odczekaj(self, e):
        if self._bez_postepu >= len(ODSTEPY_SIECI) or self._wznowien >= MAX_WZNOWIEN:
            raise VerificationUnknown(
                f"połączenie z serwerem plików NSA zrywa się mimo ponawiania ({e}; pobrano "
                f"{self.pozycja / GB:.2f} GB)",
                porada="Uruchom ponownie to samo polecenie: wczytane paczki zostaną pominięte. " + _PORADA_PLIK)
        odstep = ODSTEPY_SIECI[self._bez_postepu]
        self._bez_postepu += 1
        self._wznowien += 1
        print(f"Połączenie przerwane ({e}) — wznowienie za {odstep} s od {self.pozycja / GB:.2f} GB.",
              file=sys.stderr)
        time.sleep(odstep)

    def read(self, n):
        while self.pozycja < self.rozmiar:
            if self._r is None:
                self._sprobuj_polaczyc()
                continue
            try:
                dane = self._r.read(min(n, self.rozmiar - self.pozycja))
                if not dane:
                    raise ConnectionResetError("serwer zakończył transmisję przed końcem pliku")
            except (OSError, http.client.HTTPException) as e:
                self.close()
                self._odczekaj(e)
                continue
            self.pozycja += len(dane)
            self._bez_postepu = 0
            return dane
        return b""

    def close(self):
        if self._r is not None:
            self._r.close()
            self._r = None


class _ZrodloLokalne:
    rodzaj = "plik lokalny"

    def __init__(self, sciezka):
        try:
            self._f = open(sciezka, "rb")
        except OSError as e:
            sys.exit(f"BŁĄD: nie można otworzyć archiwum {sciezka}: {e.strerror or e}.")
        st = os.fstat(self._f.fileno())
        self.nazwa = unicodedata.normalize("NFC", os.path.basename(sciezka))
        self.pozycja, self.rozmiar, self.etag = 0, st.st_size, ""
        self.last_modified = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(st.st_mtime))

    def read(self, n):
        dane = self._f.read(n)
        self.pozycja += len(dane)
        return dane

    def close(self):
        self._f.close()


# Czytnik archiwum. Własny, bo tarfile w trybie strumieniowym nie sprawdza sumy kontrolnej gzip i przyjmuje
# archiwum bez znacznika końca, a od obu zależy rozstrzygnięcie „kopia kompletna”.
class _Gunzip:
    """Dekompresja strumienia gzip porcjami; read(n) oddaje dokładnie n bajtów albo zgłasza ucięcie."""

    def __init__(self, zrodlo):
        self._zrodlo, self._d = zrodlo, zlib.decompressobj(31)
        self._bufor, self._koniec = bytearray(), False

    def _dolej(self):
        if self._d.eof:  # kolejny człon gzip albo koniec strumienia
            reszta = self._d.unused_data or self._zrodlo.read(1 << 20)
            if not reszta:
                self._koniec = True
                return
            self._d = zlib.decompressobj(31)
        else:
            reszta = self._d.unconsumed_tail or self._zrodlo.read(1 << 20)
            if not reszta:
                raise BudowaNiekompletna("archiwum jest ucięte (brak końca strumienia gzip)")
        try:
            self._bufor += self._d.decompress(reszta, 4 << 20)
        except zlib.error as e:
            raise BudowaNiekompletna(f"archiwum jest uszkodzone (gzip: {e})") from e

    def read(self, n):
        while len(self._bufor) < n:
            self._dolej()
            if self._koniec:
                raise BudowaNiekompletna("archiwum jest ucięte (brak znacznika końca tar)")
        wynik = bytes(self._bufor[:n])
        del self._bufor[:n]
        return wynik

    def pomin(self, n):
        while n > 0:
            n -= len(self.read(min(n, 1 << 20)))

    def do_konca(self):
        """Po znaczniku końca tar wolno wystąpić tylko dopełnieniu zerami; czyta też sumę kontrolną gzip."""
        while True:
            if self._bufor.strip(b"\0"):
                raise BudowaNiekompletna("po znaczniku końca archiwum są dodatkowe dane")
            self._bufor.clear()
            if self._koniec:
                return
            self._dolej()


def _pax(dane):
    """Nagłówek rozszerzony pax → dict (potrzebne tylko path i size)."""
    pola = {}
    while dane.strip(b"\0"):
        dlugosc, _, _ = dane.partition(b" ")
        if not dlugosc.isdigit() or not int(dlugosc):
            raise BudowaNiekompletna("uszkodzony nagłówek pax w archiwum")
        klucz, _, wartosc = dane[len(dlugosc) + 1:int(dlugosc)].partition(b"=")
        pola[klucz.decode("utf-8", "replace")] = wartosc.rstrip(b"\n").decode("utf-8", "replace")
        dane = dane[int(dlugosc):]
    return pola


def _wpisy_archiwum(zrodlo, pominiete):
    """Paczki z archiwum tar.gz: (nazwa, bajty .jsonl.gz). Nic nie trafia na dysk.

    Zwraca sterowanie bez wyjątku tylko po przeczytaniu całego, poprawnie zakończonego archiwum. Nazwy
    plików spoza wzorca paczki dopisuje do `pominiete`."""
    s = _Gunzip(zrodlo)
    nadpisane = {}
    while True:
        naglowek = s.read(512)
        if not naglowek.strip(b"\0"):
            if s.read(512).strip(b"\0"):
                raise BudowaNiekompletna("uszkodzony znacznik końca archiwum tar")
            s.do_konca()
            break
        try:
            t = tarfile.TarInfo.frombuf(naglowek, "utf-8", "replace")
        except tarfile.HeaderError as e:
            raise BudowaNiekompletna(f"uszkodzony nagłówek w archiwum tar ({e})") from e
        if t.size < 0:
            raise BudowaNiekompletna("ujemny rozmiar wpisu w archiwum tar")
        dopelnienie = -t.size % 512
        if t.type in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):  # opisują NASTĘPNY wpis
            if t.size > 1 << 20:
                raise BudowaNiekompletna("za duży nagłówek rozszerzony w archiwum tar")
            dane = s.read(t.size)
            s.pomin(dopelnienie)
            nadpisane.update(_pax(dane) if t.type == tarfile.XHDTYPE
                             else {"path": dane.rstrip(b"\0").decode("utf-8", "replace")})
            continue
        nazwa = re.sub(r"^(?:\./)+", "", nadpisane.get("path", t.name))
        if "size" in nadpisane:
            if not nadpisane["size"].isdigit():
                raise BudowaNiekompletna("uszkodzony rozmiar wpisu w nagłówku pax")
            t.size = int(nadpisane["size"])
            dopelnienie = -t.size % 512
        nadpisane = {}
        zwykly = t.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and not nazwa.endswith("/")
        if zwykly and _WZOR_PACZKI.fullmatch(nazwa.rsplit("/", 1)[-1]):
            if t.size > MAX_WPIS:
                raise BudowaNiekompletna(f"paczka {nazwa} jest za duża ({t.size} B, limit {MAX_WPIS} B)")
            dane = s.read(t.size)
            s.pomin(dopelnienie)
            yield nazwa, dane
            continue
        if t.type not in (tarfile.DIRTYPE, tarfile.XGLTYPE):
            pominiete.append(nazwa)
        if t.type not in (tarfile.LNKTYPE, tarfile.SYMTYPE, tarfile.DIRTYPE):  # te nie mają treści
            s.pomin(t.size + dopelnienie)
    if zrodlo.pozycja != zrodlo.rozmiar:
        raise BudowaNiekompletna(f"przeczytano {zrodlo.pozycja} z {zrodlo.rozmiar} bajtów archiwum")


def _rozpakuj_paczke(dane, nazwa):
    """Bajty .jsonl.gz → lista wierszy (bytes); limit rozmiaru chroni przed bombą dekompresyjną."""
    czesci, zostalo = [], MAX_PACZKA
    try:
        while dane:
            d = zlib.decompressobj(31)
            czesc = d.decompress(dane, zostalo + 1)
            zostalo -= len(czesc)
            if zostalo < 0:
                raise BudowaNiekompletna(f"paczka {nazwa} po dekompresji przekracza {MAX_PACZKA} B")
            if not d.eof:
                raise BudowaNiekompletna(f"paczka {nazwa} jest ucięta")
            czesci.append(czesc)
            dane = d.unused_data.lstrip(b"\0")
    except zlib.error as e:
        raise BudowaNiekompletna(f"paczka {nazwa} jest nieczytelna ({e})") from e
    return b"".join(czesci).split(b"\n")


def _pole(v):
    """Pole rekordu → tekst; null → "", lista → elementy rozdzielone „~” (jak w pozostałych polach)."""
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "~".join(_pole(x) for x in v)
    # NFC: część orzeczeń ma litery złożone ze znaków łączonych („a” + ogonek), których szukanie by nie znalazło
    return unicodedata.normalize("NFC", v if isinstance(v, str) else str(v))


_POLA_SPRAWY = ("sad", "data_wplywu", "symbole", "przedmioty", "rodzaj_organu", "sygn_powiazane")
_POLA_ORZECZENIA = ("data_orzeczenia", "rodzaj_orzeczenia", "sad", "sedziowie", "tresc_wyniku", "hasla",
                    "przepisy", "publikacje", "glosy", "konczace", "posiedzenie", "opublikowane")


def _rekordy_paczki(dane, nazwa):
    """Paczka → (wiersze tabeli sprawy, [(numer, sprawa, metadane, sekcje, pozycja)])."""
    sprawy, orzeczenia = [], []
    for pozycja, wiersz in enumerate(_rozpakuj_paczke(dane, nazwa)):
        if not wiersz.strip():
            continue
        try:
            r = json.loads(wiersz)
        except ValueError as e:
            raise BudowaNiekompletna(f"paczka {nazwa}, wiersz {pozycja + 1}: błędny JSON ({e})") from e
        if isinstance(r, dict) and isinstance(r.get("metadata"), dict) and isinstance(r.get("sections"), dict):
            m, s = r["metadata"], r["sections"]
            numer = _pole(m.get("numer")) or _pole(r.get("id")).split(":")[-1]
            if numer:
                orzeczenia.append((numer, _pole(m.get("sprawa")), [_pole(m.get(k)) for k in _POLA_ORZECZENIA],
                                   [_pole(s.get(k)) for k in _SEKCJE], pozycja))
                continue
        elif isinstance(r, dict) and r.get("sprawa") and "sygnatura" in r:
            sygn = re.sub(r"\s+", " ", _pole(r["sygnatura"])).strip()
            sprawy.append((_pole(r["sprawa"]), sygn, _norm_sygn(sygn), *(_pole(r.get(k)) for k in _POLA_SPRAWY)))
            continue
        raise BudowaNiekompletna(f"paczka {nazwa}, wiersz {pozycja + 1}: nieznany rodzaj rekordu")
    return sprawy, orzeczenia


# Budowa kopii
_TABELE_BAZY = """
CREATE TABLE stan(klucz TEXT PRIMARY KEY, wartosc TEXT);
CREATE TABLE paczki(id INTEGER PRIMARY KEY, nazwa TEXT UNIQUE, dane BLOB);
CREATE TABLE wczytane(nazwa TEXT PRIMARY KEY);
CREATE TABLE sprawy(sprawa TEXT PRIMARY KEY, sygnatura TEXT, sygnatura_norm TEXT, sad TEXT, data_wplywu TEXT,
  symbole TEXT, przedmioty TEXT, rodzaj_organu TEXT, sygn_powiazane TEXT);
CREATE TABLE orzeczenia(id INTEGER PRIMARY KEY, numer TEXT UNIQUE, sprawa TEXT, data TEXT, rodzaj TEXT,
  sad TEXT, sedziowie TEXT, tresc_wyniku TEXT, hasla TEXT, przepisy TEXT, publikacje TEXT, glosy TEXT,
  konczace TEXT, posiedzenie TEXT, opublikowane TEXT, dl_sentencja INTEGER, dl_tezy INTEGER,
  dl_uzasadnienie INTEGER, dl_odrebne INTEGER, paczka INTEGER, pozycja INTEGER);
"""
# Bez treści (content='') i bez rozmiarów kolumn (columnsize=0; potrzebne tylko rankingowi, a wyniki są po
# dacie). detail=none dla uzasadnień: indeks 14% tekstu zamiast 60%, kosztem fraz (te sprawdza _sprawdz_tresc).
_TABELE_FTS = """
CREATE VIRTUAL TABLE fts_krotkie USING fts5(sentencja, tezy, odrebne, content='', columnsize=0,
  detail=column, tokenize="unicode61 remove_diacritics 0");
CREATE VIRTUAL TABLE fts_uzasadnienie USING fts5(uzasadnienie, content='', columnsize=0,
  detail=none, tokenize="unicode61 remove_diacritics 0");
"""
# ix_orzeczenia_data ma też sąd, rodzaj i sprawę: filtry po nich nie muszą wtedy czytać tabeli, której wiersze
# leżą w pliku rozproszone między paczkami.
_INDEKSY_BAZY = """
CREATE INDEX IF NOT EXISTS ix_sprawy_sygnatura ON sprawy(sygnatura_norm, sprawa);
CREATE INDEX IF NOT EXISTS ix_orzeczenia_sprawa ON orzeczenia(sprawa);
CREATE INDEX IF NOT EXISTS ix_orzeczenia_data ON orzeczenia(data, sad, rodzaj, sprawa);
"""


def _utworz_powiazania(con):
    """Tabela powiazania(cel, sprawa): `sprawa` ma w polu sygn_powiazane sygnaturę `cel` (postać _norm_sygn).
    Całość w jednej transakcji i zawsze od zera, więc krok można bezpiecznie powtórzyć po przerwaniu budowy."""
    con.execute("BEGIN")
    con.execute("DROP TABLE IF EXISTS powiazania")
    con.execute("CREATE TABLE powiazania(cel TEXT NOT NULL, sprawa TEXT NOT NULL)")
    con.executemany("INSERT INTO powiazania VALUES (?, ?)", (
        (cel, sprawa) for sprawa, pole in con.execute("SELECT sprawa, sygn_powiazane FROM sprawy WHERE sygn_powiazane <> ''")
        for cel in sorted({_norm_sygn(s) for s in pole.split("~")} - {""})))
    con.execute("CREATE INDEX ix_powiazania ON powiazania(cel, sprawa)")
    con.execute("COMMIT")


def _uri_sqlite(sciezka, tryb):
    return pathlib.Path(os.path.abspath(sciezka)).as_uri() + "?mode=" + tryb


def _czytaj_stan(con):
    return dict(con.execute("SELECT klucz, wartosc FROM stan"))


def _zapisz_stan(con, dane):
    con.executemany("INSERT OR REPLACE INTO stan VALUES (?, ?)", [(k, str(v)) for k, v in dane.items()])


def _usun_plik_bazy(sciezka):
    """Usuwa plik SQLite z plikami pomocniczymi; zwraca listę [(ścieżka, rozmiar)] usuniętych."""
    usuniete = []
    for koncowka in ("", "-journal", "-wal", "-shm"):
        p = sciezka + koncowka
        if os.path.exists(p):
            rozmiar = os.path.getsize(p)
            os.remove(p)
            usuniete.append((p, rozmiar))
    return usuniete


def _otworz_robocza(sciezka, odcisk):
    """Plik roboczy gotowy do (dalszego) zapisu. Inny plik źródłowy albo schemat = budowa od nowa."""
    for _ in range(2):
        istnieje = os.path.exists(sciezka)
        con = sqlite3.connect(sciezka, timeout=1, isolation_level=None)
        try:
            # Blokada na wyłączność: druga równoległa budowa dostaje błąd zamiast psuć plik. synchronous=OFF
            # jest bezpieczne przy zabiciu procesu; przed podmianą gotowego pliku robimy fsync.
            con.execute("PRAGMA locking_mode=EXCLUSIVE")
            con.execute("PRAGMA synchronous=OFF")
            con.execute("PRAGMA cache_size=-262144")
            con.execute("BEGIN IMMEDIATE")
            if istnieje:
                try:
                    stan = _czytaj_stan(con)
                except sqlite3.DatabaseError:
                    stan = {}
                if all(stan.get(k) == str(v) for k, v in odcisk.items()):
                    con.execute("COMMIT")
                    return con
                con.close()
                _usun_plik_bazy(sciezka)
                print("Plik roboczy pochodzi z innego archiwum albo wersji — zaczynam budowę od nowa.",
                      file=sys.stderr)
                continue
            for polecenie in _TABELE_BAZY.split(";\n"):
                con.execute(polecenie)
            fts = 1
            try:
                for polecenie in _TABELE_FTS.split(";\n"):
                    con.execute(polecenie)
                for tabela in ("fts_krotkie", "fts_uzasadnienie"):
                    # duży bufor i brak scalania w tle: jedno scalenie na końcu zamiast wielu po drodze
                    con.execute(f"INSERT INTO {tabela}({tabela}, rank) VALUES('hashsize', {128 << 20})")
                    con.execute(f"INSERT INTO {tabela}({tabela}, rank) VALUES('automerge', 0)")
            except sqlite3.OperationalError as e:
                if "fts5" not in str(e).lower():
                    raise
                fts = 0
                print("UWAGA: ten Python nie ma modułu FTS5 — kopia powstanie bez indeksu pełnotekstowego "
                      "i szukanie frazy będzie bardzo wolne.", file=sys.stderr)
            _zapisz_stan(con, {**odcisk, "fts": fts})
            con.execute("COMMIT")
            return con
        except sqlite3.DatabaseError as e:
            con.close()
            if "locked" in str(e):
                sys.exit(f"BŁĄD: plik roboczy {sciezka} jest zajęty — trwa już inna budowa kopii.")
            if istnieje and not isinstance(e, sqlite3.OperationalError):  # to nie jest plik SQLite
                _usun_plik_bazy(sciezka)
                continue
            raise
        except BaseException:
            con.close()
            raise
    raise sqlite3.OperationalError(f"nie można utworzyć pliku roboczego {sciezka}")


class _Postep:
    """Postęp na stderr: w terminalu jeden odświeżany wiersz, poza nim wiersz na minutę."""

    def __init__(self, zrodlo):
        self._zrodlo, self._start = zrodlo, time.monotonic()
        self._ostatni = self._start
        self._tty = sys.stderr.isatty()

    def pokaz(self, paczek, orzeczen):
        teraz = time.monotonic()
        if teraz - self._ostatni < (2 if self._tty else 60):
            return
        self._ostatni = teraz
        poz, rozm = self._zrodlo.pozycja, self._zrodlo.rozmiar
        tempo = poz / max(teraz - self._start, 0.001)
        opis = (f"{100 * poz / max(rozm, 1):5.1f}%  {poz / GB:.2f}/{rozm / GB:.2f} GB, paczek {paczek}, "
                f"orzeczeń {orzeczen}, {tempo / 1e6:.1f} MB/s, zostało ok. {(rozm - poz) / tempo / 60:.0f} min"
                if tempo else "czekam na dane")
        print(("\r\033[K" if self._tty else "") + opis, end="" if self._tty else "\n", file=sys.stderr,
              flush=True)

    def koniec(self):
        if self._tty:
            print(file=sys.stderr)


def _paczki_w_tle(zrodlo, pominac, pominiete, stop):
    """Czyta i parsuje archiwum w osobnym wątku (dekompresja i SQLite zwalniają GIL, więc idą równolegle).

    Daje (nazwa, dane, rekordy); dla paczek już wczytanych (nazwa, None, None). Kolejka ma stałą
    długość, więc pamięć nie rośnie, gdy zapis jest wolniejszy od odczytu."""
    kolejka = queue.Queue(maxsize=8)
    koniec = object()

    def wstaw(x):
        while not stop.is_set():
            try:
                kolejka.put(x, timeout=0.5)
                return True
            except queue.Full:
                pass
        return False

    def czytaj():
        try:
            for nazwa, dane in _wpisy_archiwum(zrodlo, pominiete):
                element = (nazwa, None, None) if nazwa in pominac else (nazwa, dane, _rekordy_paczki(dane, nazwa))
                if not wstaw(element):
                    return
            wstaw(koniec)
        except BaseException as e:  # noqa: BLE001 — także SystemExit; zgłasza go wątek główny
            wstaw(e)

    threading.Thread(target=czytaj, daemon=True).start()
    while True:
        x = kolejka.get()
        if x is koniec:
            return
        if isinstance(x, BaseException):
            raise x
        yield x


def _zapisz_paczke(con, nazwa, dane, rekordy, nastepne_id, fts):
    """Zapisuje jedną paczkę; zwraca kolejne wolne id orzeczenia."""
    sprawy, orzeczenia = rekordy
    con.executemany("INSERT OR REPLACE INTO sprawy VALUES (?,?,?,?,?,?,?,?,?)", sprawy)
    if orzeczenia:
        paczka = con.execute("INSERT INTO paczki(nazwa, dane) VALUES (?, ?)", (nazwa, dane)).lastrowid
        for numer, sprawa, meta, sekcje, pozycja in orzeczenia:
            k = con.execute("INSERT OR IGNORE INTO orzeczenia VALUES (" + ",".join("?" * 21) + ")",
                            (nastepne_id, numer, sprawa, *meta, *map(len, sekcje), paczka, pozycja))
            if not k.rowcount:
                raise BudowaNiekompletna(f"orzeczenie {numer} występuje w archiwum więcej niż raz (paczka {nazwa})")
            if fts:
                sentencja, tezy, uzasadnienie, odrebne = sekcje
                con.execute("INSERT INTO fts_krotkie(rowid, sentencja, tezy, odrebne) VALUES (?,?,?,?)",
                            (nastepne_id, sentencja, tezy, odrebne))
                if uzasadnienie:
                    con.execute("INSERT INTO fts_uzasadnienie(rowid, uzasadnienie) VALUES (?,?)",
                                (nastepne_id, uzasadnienie))
            nastepne_id += 1
    con.execute("INSERT INTO wczytane VALUES (?)", (nazwa,))
    return nastepne_id


def _wczytaj_archiwum(con, zrodlo, fts):
    wczytane = {r[0] for r in con.execute("SELECT nazwa FROM wczytane")}
    if wczytane:
        print(f"Wznawiam przerwaną budowę: {len(wczytane)} paczek już wczytanych.", file=sys.stderr)
    nastepne_id = con.execute("SELECT coalesce(max(id), 0) + 1 FROM orzeczenia").fetchone()[0]
    postep, pominiete, stop, w_transakcji = _Postep(zrodlo), [], threading.Event(), 0
    paczek = 0
    try:
        for nazwa, dane, rekordy in _paczki_w_tle(zrodlo, wczytane, pominiete, stop):
            paczek += 1
            postep.pokaz(paczek, nastepne_id - 1)
            if rekordy is None:
                continue
            if not con.in_transaction:
                con.execute("BEGIN")
            nastepne_id = _zapisz_paczke(con, nazwa, dane, rekordy, nastepne_id, fts)
            w_transakcji += 1 if rekordy[1] else 0.05  # paczki spraw są małe
            if w_transakcji >= PACZEK_W_TRANSAKCJI:
                _zapisz_stan(con, {"pozycja": zrodlo.pozycja})
                con.execute("COMMIT")
                w_transakcji = 0
        if not con.in_transaction:
            con.execute("BEGIN")
        _zapisz_stan(con, {"pozycja": zrodlo.pozycja, "strumien_kompletny": 1,
                           "pominiete_wpisy": len(pominiete)})
        con.execute("COMMIT")
    finally:
        stop.set()
        postep.koniec()
    if pominiete:
        print(f"UWAGA: w archiwum są pliki o nieznanych nazwach ({len(pominiete)}), pominięte: "
              + ", ".join(pominiete[:5]), file=sys.stderr)


def _sprawdz_spojnosc(con):
    print("Sprawdzam spójność kopii (przy pełnej bazie ok. 1–2 min)…", file=sys.stderr)
    try:
        wynik = [str(w[0]) for w in con.execute("PRAGMA quick_check(5)")]
    except sqlite3.DatabaseError as e:
        if isinstance(e, sqlite3.OperationalError):  # brak miejsca, błąd odczytu: plik może być dobry
            raise
        wynik = [str(e)]
    if wynik != ["ok"]:
        raise KopiaUszkodzona("; ".join(wynik)[:500])


def _dokoncz_baze(con, fts, zrodlo):
    """Scalenie indeksów, kontrola spójności i podsumowanie; dopiero to nadaje znacznik kompletna=1."""
    if fts:
        print("Scalam indeks pełnotekstowy…", file=sys.stderr)
        for tabela in ("fts_krotkie", "fts_uzasadnienie"):
            con.execute(f"INSERT INTO {tabela}({tabela}) VALUES('optimize')")
    print("Tworzę indeksy…", file=sys.stderr)
    for polecenie in _INDEKSY_BAZY.split(";\n"):
        con.execute(polecenie)
    _utworz_powiazania(con)
    ile = {k: con.execute(sql).fetchone()[0] for k, sql in (
        ("paczek", "SELECT count(*) FROM wczytane"), ("spraw", "SELECT count(*) FROM sprawy"),
        ("orzeczen", "SELECT count(*) FROM orzeczenia"),
        ("sieroty", "SELECT count(*) FROM orzeczenia WHERE sprawa NOT IN (SELECT sprawa FROM sprawy)"),
        ("sprawy_bez_orzeczen", "SELECT count(*) FROM sprawy s WHERE NOT EXISTS (SELECT 1 FROM orzeczenia o WHERE "
                                "o.sprawa = s.sprawa)"))}
    if not ile["orzeczen"]:
        raise BudowaNiekompletna("archiwum nie zawiera żadnego orzeczenia")
    data_stanu, data_stanu_z = _data_stanu((w[0] for w in con.execute("SELECT nazwa FROM wczytane")), zrodlo)
    # nie późniejsze niż dziś: pojedyncze orzeczenia miewają w archiwum omyłkową datę z przyszłości
    najnowsze = con.execute("SELECT max(data) FROM orzeczenia WHERE data <= ?", (_dzis().isoformat(),)).fetchone()[0]
    _sprawdz_spojnosc(con)
    con.execute("BEGIN")
    con.execute("DELETE FROM stan WHERE klucz IN ('pozycja', 'strumien_kompletny')")
    _zapisz_stan(con, {**ile, "data_stanu": data_stanu, "data_stanu_z": data_stanu_z,
                       "najnowsze_orzeczenie": najnowsze or "", "zbudowano": time.strftime("%Y-%m-%dT%H:%M:%S"), "kompletna": 1})
    con.execute("COMMIT")


def _czy_data(tekst):
    try:
        datetime.date(*map(int, tekst.split("-")))
        return True
    except (TypeError, ValueError):
        return False


def _data_stanu(nazwy_paczek, zrodlo):
    """Dzień, na który NSA przygotował archiwum → (data, skąd: „archiwum” | „nazwa pliku” | „data pliku”).

    Pewny jest tylko katalog RRRR-MM-DD wewnątrz archiwum. Data pliku to zwykle dzień pobrania, więc zawyża
    świeżość kopii. Ścieżki paczek są w tabeli `wczytane`, dlatego wznowiona budowa daje tę samą datę."""
    daty = {d for n in nazwy_paczek for d in re.findall(r"(?:^|/)(\d{4}-\d{2}-\d{2})(?=/)", n) if _czy_data(d)}
    if daty:
        return max(daty), "archiwum"
    for d in re.findall(r"\d{4}-\d{2}-\d{2}", zrodlo.nazwa):
        if _czy_data(d):
            return d, "nazwa pliku"
    t = email.utils.parsedate(zrodlo.last_modified)
    return time.strftime("%Y-%m-%d", t) if t else "", "data pliku"


def _sprawdz_miejsce(katalog):
    robocza = os.path.join(katalog, PLIK_ROBOCZY)
    zajete = os.path.getsize(robocza) if os.path.exists(robocza) else 0
    potrzeba, wolne = MIN_WOLNE_BAJTY - zajete, shutil.disk_usage(katalog).free
    if wolne < potrzeba:
        sys.exit(f"BŁĄD: za mało miejsca na dysku w {katalog}: wolne {wolne / GB:.1f} GB, potrzeba "
                 f"{potrzeba / GB:.0f} GB. Zwolnij miejsce albo wskaż inny dysk: "
                 "baza zbuduj --katalog <katalog>.")


def _zbuduj_baze(zrodlo, katalog):
    """Buduje kopię w pliku roboczym i dopiero kompletną podmienia za baza.sqlite."""
    robocza, gotowa = os.path.join(katalog, PLIK_ROBOCZY), os.path.join(katalog, PLIK_BAZY)
    odcisk = {"schemat": SCHEMAT_BAZY, "plik": zrodlo.nazwa, "etag": zrodlo.etag, "zrodlo": zrodlo.rodzaj,
              "last_modified": zrodlo.last_modified, "rozmiar_archiwum": zrodlo.rozmiar}
    con = None
    try:
        con = _otworz_robocza(robocza, odcisk)
        stan = _czytaj_stan(con)
        fts = stan.get("fts") == "1"
        if stan.get("kompletna") != "1":  # inaczej zabrakło tylko podmiany pliku
            if stan.get("strumien_kompletny") != "1":
                _wczytaj_archiwum(con, zrodlo, fts)
            _dokoncz_baze(con, fts, zrodlo)
        con.close()
        con = None
        with open(robocza, "r+b") as f:
            os.fsync(f.fileno())
        os.replace(robocza, gotowa)
    except BudowaNiekompletna as e:
        sys.exit(f"BŁĄD: budowa niekompletna — {e}. Kopia NIE powstała, a dotychczasowa (jeśli była) została "
                 "bez zmian. Pobierz archiwum ponownie i powtórz budowę.")
    except KopiaUszkodzona as e:
        con.close()
        con = None
        dopisek = ""
        try:
            _usun_plik_bazy(robocza)
        except OSError as blad:
            dopisek = f" Pliku roboczego {robocza} nie udało się usunąć ({blad}) — usuń go: baza usun."
        sys.exit(f"BŁĄD: zbudowany plik nie przeszedł kontroli spójności SQLite ({e}). Kopia NIE powstała, a "
                 "dotychczasowa (jeśli była) została bez zmian. Sprawdź dysk i zbuduj kopię od nowa: baza zbuduj."
                 + dopisek)
    except KeyboardInterrupt:
        sys.exit("Budowa przerwana. Kopia w budowie nie jest używana do zapytań. Uruchom ponownie to samo "
                 "polecenie, aby dokończyć; usunięcie: baza usun.")
    except (sqlite3.Error, OSError) as e:
        sys.exit(f"BŁĄD: zapis kopii w {katalog} nie powiódł się ({e}). Dotychczasowa kopia (jeśli była) została "
                 "bez zmian. Sprawdź wolne miejsce i uprawnienia, potem uruchom to samo polecenie.")
    finally:
        if con is not None:
            con.close()


# Odczyt gotowej kopii
_STAN_LICZBY = ("schemat", "rozmiar_archiwum", "paczek", "spraw", "orzeczen", "sieroty", "kompletna", "fts",
                "pominiete_wpisy", "sprawy_bez_orzeczen")


def _zawiera(pole, fragment):
    return fragment in (pole or "").lower()


def _czlony(tekst):
    """Zapis przepisu do porównań po całych członach: „Art. 14b § 1” → „ art 14b par 1 ”. Archiwum pisze
    „Dz.U. 2017 nr 0 poz 1875”, strona CBOSA „Dz.U. 2017 poz 1875” — „nr 0” nie ma znaczenia."""
    czlony = " " + " ".join(re.findall(r"[^\W_]+", tekst.lower().replace("§", " par "))) + " "
    return czlony.replace(" nr 0 ", " ")


@functools.lru_cache(maxsize=64)
def _wzorce_slow(zapytanie):
    """Zapytanie o słowa → wyrażenia, z których każde musi wystąpić w tekście (małymi literami): słowo z
    przybliżoną odmianą (_rdzen), a tekst w cudzysłowie jako kolejne słowa, każde z odmianą."""
    return _wyrazenia_slow(*_rozbierz_fraze(zapytanie))


def _wzorzec_slowa(slowo):
    """Słowo z _rdzen → fragment wyrażenia regularnego (bez granic słowa)."""
    poczatek, prefiks = slowo
    if isinstance(poczatek, tuple):
        return "(?:" + "|".join(map(re.escape, poczatek)) + ")"
    return re.escape(poczatek) + (r"[^\W_]*" if prefiks else "")


def _wyrazenia_slow(slowa, frazy):
    """Wynik _rozbierz_fraze → wyrażenia regularne: po jednym na słowo i na frazę (słowa bezpośrednio po sobie)."""
    return [re.compile(r"(?<![^\W_])" + r"[\W_]+".join(map(_wzorzec_slowa, f)) + r"(?![^\W_])")
        for f in [[s] for s in slowa] + frazy]


def _slowa_pasuja(pole, zapytanie):
    tekst = (pole or "").lower()
    return all(w.search(tekst) for w in _wzorce_slow(zapytanie))


@functools.lru_cache(maxsize=1 << 16)  # te same akty powtarzają się w setkach tysięcy orzeczeń
def _akt_pasuje(ogloszenie, tytul, akt):
    """Filtr --akt dla jednego powołanego aktu, jak w CBOSA (pomiar 2026-12-27): ogłoszenie („Dz.U. 2004 nr 54
    poz 535”; bez „nr 54” ten sam wynik) albo słowa z tytułu."""
    if not _PUBLIKATOR.search(akt):
        return _slowa_pasuja(tytul, akt)
    szukane, wpis = _czlony(akt), _czlony(ogloszenie + " " + tytul)
    if " nr " not in szukane:
        wpis = re.sub(r" nr [^ ]+(?= poz )", "", wpis)
    return szukane in wpis


def _przepis_pasuje(przepisy, akt, przepis):
    """Czy KTÓRYŚ powołany przepis spełnia naraz oba warunki: akt (_akt_pasuje) i jednostkę (całe człony)."""
    male = (przepisy or "").lower()
    if not all(c in male for c in przepis.split() if c != "par"):  # tani odsiew przed podziałem na człony
        return False
    for wpis in male.split("~"):
        p = wpis.split("^") + ["", "", ""]
        if (not akt or _akt_pasuje(p[0], p[2], akt)) and (not przepis or przepis in _czlony(p[1])):
            return True
    return False


def _symbol_pasuje(symbole, symbol):
    """Symbol = pierwszy człon wpisu („6391 Skargi na uchwały…”); tekst nieliczbowy = fragment opisu."""
    if symbol.isdigit():
        return any(w.split()[:1] == [symbol] for w in (symbole or "").split("~"))
    return _zawiera(symbole, symbol)


def baza_otworz():
    """Połączenie tylko do odczytu z gotową, kompletną kopią w zgodnym schemacie; inaczej None."""
    if sqlite3 is None:
        return None
    sciezka = os.path.join(_katalog_bazy(), PLIK_BAZY)
    if not os.path.isfile(sciezka):
        return None
    con = None
    try:
        con = sqlite3.connect(_uri_sqlite(sciezka, "ro"), uri=True)
        stan = _czytaj_stan(con)
        if stan.get("kompletna") != "1" or stan.get("schemat") != str(SCHEMAT_BAZY):
            con.close()
            return None
        con.execute("PRAGMA temp_store=MEMORY")
        for nazwa, f in (("zawiera", _zawiera), ("symbol_pasuje", _symbol_pasuje),
                         ("slowa_pasuja", _slowa_pasuja)):
            con.create_function(nazwa, 2, f, deterministic=True)
        con.create_function("przepis_pasuje", 3, _przepis_pasuje, deterministic=True)
        return con
    except sqlite3.Error:
        if con is not None:
            con.close()
        return None


def _sciezka_polaczenia(con):
    return next(r[2] for r in con.execute("PRAGMA database_list") if r[1] == "main")


def baza_stan(con):
    """Tabela `stan` (liczby jako int) + wiek_dni, sciezka, rozmiar_pliku."""
    d = _czytaj_stan(con)
    for k in _STAN_LICZBY:
        if k in d:
            d[k] = int(d[k])
    d["sciezka"] = _sciezka_polaczenia(con)
    d["rozmiar_pliku"] = os.path.getsize(d["sciezka"])
    try:
        d["wiek_dni"] = (_dzis() - datetime.date(*map(int, d.get("data_stanu", "").split("-")))).days
    except (TypeError, ValueError):
        d["wiek_dni"] = None
    return d


def _opis_wieku(dni):
    return "wiek nieznany" if dni is None else "1 dzień" if dni == 1 else f"{dni} dni"


def _skrot_sadu(sad):
    """Nazwa sądu jak na liście CBOSA: „NSA”, „WSA w Lublinie”, „NSA oz. w Szczecinie”. Sprawdzone na
    180 pozycjach żywych list (27.12.2026); wyjątek: dopełniacz „Trybunału Konstytucyjnego” przyjęty przez
    analogię do „Postanowienie Sądu Najwyższego”, niepotwierdzony."""
    skroty = {"Naczelny Sąd Administracyjny": "NSA", "NSA w Warszawie (przed reformą)": "NSA",
              "Sąd Najwyższy": "Sądu Najwyższego", "Trybunał Konstytucyjny": "Trybunału Konstytucyjnego"}
    if sad in skroty:
        return skroty[sad]
    return re.sub(r"^Wojewódzki Sąd Administracyjny\b", "WSA", sad or "")


def _opis_orzeczenia(numer, sygnatura, rodzaj, sad, data):
    opis = f"{sygnatura or f'[brak sygnatury, {numer}]'} - {rodzaj or ''} {_skrot_sadu(sad)}"
    return re.sub(r"\s+", " ", opis + (f" z {data}" if data else "")).strip()


def _tekst_z_bazy(t):
    """Tekst z archiwum w postaci, jaką _text() daje dla strony CBOSA (akapit „~” → nowy wiersz)."""
    t = re.sub(r"[ \t\r\n\xa0]+", " ", t or "").replace("~", "\n")
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _przepisy_z_bazy(przepisy):
    """„Dz.U. 2017 nr 0 poz 1875^art. 18^Ustawa…^data^Z” → dwa wiersze, jak na stronie orzeczenia."""
    wiersze = []
    for wpis in (przepisy or "").split("~"):
        p = [_tekst_z_bazy(x) for x in wpis.split("^")] + ["", "", ""]
        wiersze += [f"{p[0].replace(' nr 0 ', ' ')} {p[1]}".strip(), p[2]]
    return "\n".join(w for w in wiersze if w)


def _wiersze_paczki(con, paczka):
    w = con.execute("SELECT nazwa, dane FROM paczki WHERE id = ?", (paczka,)).fetchone()
    if not w:
        raise VerificationUnknown("lokalna kopia bazy NSA jest uszkodzona (brak paczki z treścią)",
                                  porada="Zbuduj ją ponownie: baza usun, potem baza zbuduj.")
    try:
        return _rozpakuj_paczke(w[1], w[0])
    except BudowaNiekompletna as e:
        raise VerificationUnknown(f"lokalna kopia bazy NSA jest uszkodzona ({e})",
                                  porada="Zbuduj ją ponownie: baza usun, potem baza zbuduj.") from e


MAX_POWIAZANYCH = 40  # pozycji na liście powiązanych, razem z ostatnią „… i N dalszych”


def _sprawy_wskazujace(con, sygnatura):
    """[(sprawa, sygnatura sprawy)] — sprawy, które mają tę znormalizowaną sygnaturę w polu sygn_powiazane."""
    return con.execute("SELECT p.sprawa, s.sygnatura FROM powiazania p JOIN sprawy s ON s.sprawa = p.sprawa "
                       "WHERE p.cel = ? ORDER BY s.sygnatura_norm, p.sprawa", (sygnatura,)).fetchall()


def _powiazane_z_bazy(con, sprawa, sygnatura, sygnatury):
    """Orzeczenia powiązane ze sprawą (`sprawa`, `sygnatura`) → pozycje z `opis`: najpierw z jej pola
    sygn_powiazane (`sygnatury`), potem ze spraw wskazujących ją, na końcu ze spraw wskazujących to samo co ona.

    Powiązanie bywa zapisane tylko po jednej stronie (pomiar: w 16% spraw NSA sprawa WSA nie wskazuje z
    powrotem), a strona CBOSA pokazuje je po obu. Orzeczenia obecne w kopii dostają pełny opis i `numer` (na tym
    opiera się ostrzeżenie o wyroku NSA, _wyroki_nsa_w_sprawie_wsa); pozostałe samą sygnaturę."""
    wlasna = _norm_sygn(sygnatura)
    wskazane = {_norm_sygn(s): s.strip() for s in (sygnatury or "").split("~")}
    wskazane = {n: s for n, s in wskazane.items() if n and n != wlasna}
    pozycje = {}  # numer albo znormalizowana sygnatura → pozycja

    def dodaj(sygn, id_sprawy):
        opisy = [] if id_sprawy is None else [
            {"numer": w[0], "opis": _opis_orzeczenia(w[0], sygn, *w[1:])} for w in con.execute(
                "SELECT numer, rodzaj, sad, data FROM orzeczenia WHERE sprawa = ? ORDER BY data, id", (id_sprawy,))]
        for p in opisy:
            pozycje.setdefault(("numer", p["numer"]), p)
        if opisy:
            z_orzeczeniami.add(_norm_sygn(sygn))
        elif _norm_sygn(sygn):
            pozycje.setdefault(("sygnatura", _norm_sygn(sygn)), {"opis": sygn})

    # tę samą sygnaturę miewają różne (stare) sprawy: wtedy nie zgadujemy, o którą chodzi, i zostaje sama sygnatura
    z_orzeczeniami, jednoznaczne = set(), set()
    for norm in dict.fromkeys([wlasna, *wskazane]):
        sprawy = con.execute("SELECT sprawa FROM sprawy WHERE sygnatura_norm = ?", (norm,)).fetchall()
        if len(sprawy) == 1:
            jednoznaczne.add(norm)
        if norm in wskazane:
            dodaj(wskazane[norm], sprawy[0][0] if len(sprawy) == 1 else None)
    odwrotne = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'powiazania'").fetchone()  # brak w kopii sprzed tej tabeli
    for norm in [n for n in (wlasna, *wskazane) if n] if odwrotne else []:
        for id_sprawy, sygn in _sprawy_wskazujace(con, norm):
            if id_sprawy != sprawa:
                dodaj(sygn, id_sprawy if norm in jednoznaczne else None)
    # sama sygnatura jest zbędna, gdy inną drogą ustalono orzeczenia tej sprawy
    wynik = [p for (rodzaj, klucz), p in pozycje.items() if rodzaj == "numer" or klucz not in z_orzeczeniami]
    if len(wynik) > MAX_POWIAZANYCH:
        zostaje = MAX_POWIAZANYCH - 1
        wynik[zostaje:] = [{"opis": f"… i {len(wynik) - zostaje} dalszych"}]
    return wynik


def baza_orzeczenie(con, numer):
    """Orzeczenie z kopii w kształcie wyniku _orzeczenie() albo None. Archiwum NSA nie zawiera
    prawomocności ani adresu strony, więc prawomocne, prawomocnosc, url i doc_id są None. `data_stanu` i
    `plik` mówią, z którego archiwum pochodzi tekst: NSA wymaga podawania źródła z datą pobrania."""
    w = con.execute(
        "SELECT o.paczka, o.pozycja, o.numer, s.sygnatura, o.rodzaj, o.sad, o.data, s.data_wplywu, o.sedziowie, "
        "s.symbole, o.hasla, s.sygn_powiazane, s.rodzaj_organu, o.tresc_wyniku, o.przepisy, o.publikacje, "
        "o.glosy, o.sprawa FROM orzeczenia o LEFT JOIN sprawy s ON s.sprawa = o.sprawa WHERE o.numer = ?",
        (numer.strip(),)).fetchone()
    if not w:
        return None
    (paczka, pozycja, numer, sygnatura, rodzaj, sad, data, data_wplywu, sedziowie, symbole, hasla, powiazane,
     organ, wynik, przepisy, publikacje, glosy, sprawa) = w
    sekcje = json.loads(_wiersze_paczki(con, paczka)[pozycja])["sections"]
    stan = _czytaj_stan(con)
    metadane = {
        "Data orzeczenia": data, "Data wpływu": data_wplywu, "Sąd": sad, "Sędziowie": sedziowie,
        "Symbol z opisem": symbole, "Hasła tematyczne": hasla, "Sygn. powiązane": powiazane,
        "Skarżony organ": organ, "Treść wyniku": wynik, "Powołane przepisy": przepisy,
        "Publikacja w u.z.o.": publikacje, "Info. o glosach": glosy}
    metadane = {k: _przepisy_z_bazy(v) if k == "Powołane przepisy" else _tekst_z_bazy(v)
                for k, v in metadane.items() if v}  # strona CBOSA też nie ma wierszy pustych
    lista = _powiazane_z_bazy(con, sprawa, sygnatura, powiazane)
    if lista:
        metadane["Sygn. powiązane"] = "\n".join(p["opis"] for p in lista)
    d = {"doc_id": None, "url": None, "numer": numer, "sygnatura": sygnatura or None,
         "tytul": _opis_orzeczenia(numer, sygnatura, rodzaj, sad, data), "metadane": metadane,
         "powiazane": lista, "prawomocne": None, "prawomocnosc": None,
         "data_stanu": stan.get("data_stanu"), "plik": stan.get("plik")}
    d.update((k, _tekst_z_bazy(_pole(sekcje.get(k)))) for k in _SEKCJE)
    return d


_KOLUMNY_POZYCJI = ("o.numer, s.sygnatura, o.rodzaj, o.sad, o.data, o.tresc_wyniku, s.symbole, o.hasla, "
                    "o.przepisy, o.dl_uzasadnienie, o.konczace")


def _pozycja_z_bazy(w):
    numer, sygnatura, rodzaj, sad, data, wynik, symbole, hasla, przepisy, dl, konczace = w
    return {"numer": numer, "opis": _opis_orzeczenia(numer, sygnatura, rodzaj, sad, data),
            "sygnatura": sygnatura or None, "rodzaj": (rodzaj or "").strip(), "sad": sad,
            "data": data,
            "tresc_wyniku": _tekst_z_bazy(wynik), "symbole": _tekst_z_bazy(symbole),
            "hasla": _tekst_z_bazy(hasla), "przepisy": _przepisy_z_bazy(przepisy), "ma_uzasadnienie": bool(dl),
            "konczace": {"T": True, "N": False}.get(konczace)}


_SPRAWY_PO_SYGNATURZE = ("SELECT sprawa FROM sprawy INDEXED BY ix_sprawy_sygnatura "
                         "WHERE instr(' ' || sygnatura_norm || ' ', ?) > 0")


_SAMOGLOSKI = "aąeęioóuy"
_SLOWA_FUNKCYJNE = frozenset(
    "a i o u w z na do od po za ze we się nie dla pod nad bez przy przez przed oraz lub albo czy jak że to ten ta te "
    "tego tej tym tych jest są być co ich jej jego art ust pkt lit tak też już gdy aby by ani ale lecz nr poz".split())
_KONCOWKI_ODSLOWNE = ("eniem", "aniem", "enie", "anie", "enia", "ania", "eniu", "aniu", "eń", "ań")
_KONCOWKI = sorted("ami ach ego emu ymi imi owi iem ych ich ów om em ie ej ym im ia ią ię iu io ja ją ję ji je "
                   "a ą e ę i o u y".split(), key=len, reverse=True)


def _formy(slowo):
    """Słowo 3-literowe zakończone samogłoską → posortowane dokładne formy: „złe” → zła, zły, złych…, „gry” → gra,
    grach, gier… Dwuliterowy początek pasowałby do zbyt wielu słów (złożył, grunt), a całe słowo do żadnej odmiany."""
    rdzen = slowo[:2]
    formy = {slowo, *(rdzen + k for k in _KONCOWKI)}
    if not set(rdzen) & set(_SAMOGLOSKI):  # ruchome „e”: gry → gier, cło → ceł
        formy |= {rdzen[0] + "e" + rdzen[1], rdzen[0] + "ie" + rdzen[1]}
    return tuple(sorted(formy))


def _rdzen(slowo):
    """Słowo → (początek, czy_prefiks) albo (krotka dokładnych form, False): przybliżenie odmiany słownikowej CBOSA
    przez obcięcie końcówki fleksyjnej, a przy słowach 3-literowych na samogłoskę przez wyliczenie form (_formy).

    Dokładnie szukane są tylko słowa funkcyjne, do 2 liter i zawierające cyfry („14b”, „2018”).
    Pomiary zgodności z CBOSA: CHANGELOG, wydanie 2.8.0."""
    s = slowo.lower()
    if any(z.isdigit() for z in s) or len(s) <= 2 or s in _SLOWA_FUNKCYJNE:
        return s, False
    m = re.match(r"(.{3,}oś)(?:ć|ci|cią|ciom|ciami|ciach)$", s)
    if m:
        return m.group(1), True  # bezczynność, bezczynności → bezczynnoś*
    for k in _KONCOWKI_ODSLOWNE:  # pozwolenie → pozwol* (CBOSA łączy je z „pozwolił”)
        if s.endswith(k) and len(s) - len(k) >= 4:
            return s[:-len(k)], True
    if s.endswith("iec") and len(s) >= 7:
        return s[:-3], True  # cudzoziemiec → cudzoziem* (cudzoziemca)
    if s.endswith("ek") and len(s) >= 5:
        return s[:-2], True  # podatek → podat* (podatku), członek → człon*
    for k in _KONCOWKI:  # sama końcówka fleksyjna, rdzeń co najmniej 3 litery
        if s.endswith(k) and len(s) - len(k) >= 3:
            s = s[:-len(k)]
            if len(s) >= 5 and s[-1] == "k" and s[-2] not in _SAMOGLOSKI:  # ruchome „e”: podatku → podat*, jak podatek
                s = s[:-1]
            return s, True
    if len(s) == 3 and s[-1] in _SAMOGLOSKI:
        return _formy(s), False
    return s, True  # całe słowo jako początek: pas → pas*, sprzeciw*


def _slowa(tekst):
    """Podział na słowa taki jak tokenizer unicode61 (same litery i cyfry), więc bez znaków składni FTS5."""
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", tekst).lower())


def _rozbierz_fraze(fraza):
    """Zapytanie → ([słowo], [[słowo frazy w cudzysłowie]]) bez powtórzeń; słowo = wynik _rdzen.

    Pojedyncze słowo w cudzysłowie jest dokładne. Słowa funkcyjne poza cudzysłowem są pomijane, jeśli zostaje
    cokolwiek innego do szukania: występują prawie w każdym orzeczeniu, a ich wyszukanie trwa najdłużej."""
    luzem, frazy = [], []

    def z_cudzyslowu(m):
        s = _slowa(m.group(1))
        if len(s) > 1:
            f = [_rdzen(x) for x in s]
            if f not in frazy:
                frazy.append(f)
        elif s:
            luzem.append((s[0], False))
        return " "

    reszta = _slowa(re.sub(r'["„”“]([^"„”“]*)["„”“]', z_cudzyslowu, fraza))
    znaczace = [s for s in reszta if s not in _SLOWA_FUNKCYJNE]
    luzem += map(_rdzen, znaczace if znaczace or luzem or frazy else reszta)
    return list(dict.fromkeys(luzem)), frazy


def _slowa_zawezajace(fraza):
    """Słowa frazy, po których indeks wybiera kandydatów. Słowa funkcyjne pasują do zbyt wielu
    orzeczeń: rozstrzyga je dopiero wzorzec w treści, chyba że fraza nie ma innych słów."""
    return [(s, prefiks) for s, prefiks in fraza if prefiks or s not in _SLOWA_FUNKCYJNE] or fraza


def _wyrazenie_fts(slowo, kolumna=""):
    """Słowo z _rdzen → wyrażenie FTS5; formy jako grupa OR, `kolumna` przy każdej z nich."""
    poczatek, prefiks = slowo
    przed = f"{kolumna} : " if kolumna else ""
    if isinstance(poczatek, tuple):
        return "(" + " OR ".join(f'{przed}"{f}"' for f in poczatek) + ")"
    return f'{przed}"{poczatek}"' + ("*" if prefiks else "")


_SEKCJE_WYSTEPOWANIA = {"gdziekolwiek": _SEKCJE, "w sentencji": ("sentencja",), "w tezach": ("tezy",),
                        "w uzasadnieniu": ("uzasadnienie",)}


def _fts_dostepny(con):
    if _czytaj_stan(con).get("fts") != "1":
        return False
    try:
        con.execute("SELECT rowid FROM fts_krotkie LIMIT 0")
        return True
    except sqlite3.OperationalError:  # kopia zbudowana innym Pythonem, a ten nie ma modułu FTS5
        return False


def _trafienia_fts(con, slowa, wystepowanie):
    """Zbiór id orzeczeń zawierających wszystkie słowa. Słowa pochodzą z _slowa(), więc są bez cudzysłowów.

    Przecięcie liczone jest tutaj, a nie warunkami `id IN (…)` w jednym zapytaniu, bo SQLite czytałby wtedy
    z tabeli każde orzeczenie trafione pierwszym słowem (na pełnej bazie kilkakrotnie wolniej)."""
    if wystepowanie == "gdziekolwiek":  # każde słowo może być w innej części orzeczenia; najpierw najdłuższe, bo rzadsze
        kolejno = sorted(slowa, key=lambda s: 3 if isinstance(s[0], tuple) else len(s[0]), reverse=True)
        kroki = [[("fts_uzasadnienie", w), ("fts_krotkie", w)] for w in map(_wyrazenie_fts, kolejno)]
    elif wystepowanie == "w uzasadnieniu":
        kroki = [[("fts_uzasadnienie", " AND ".join(map(_wyrazenie_fts, slowa)))]]
    else:
        kolumna = _SEKCJE_WYSTEPOWANIA[wystepowanie][0]
        kroki = [[("fts_krotkie", " AND ".join(_wyrazenie_fts(s, kolumna) for s in slowa))]]
    wynik = None
    for krok in kroki:
        nowe = set()
        for tabela, w in krok:
            for (id_,) in con.execute(f"SELECT rowid FROM {tabela} WHERE {tabela} MATCH ?", (w,)):
                if wynik is None or id_ in wynik:
                    nowe.add(id_)
        wynik = nowe
        if not wynik:
            break
    return wynik


def _sprawdz_tresc(con, slowa, frazy, wystepowanie):
    """Usuwa z temp.trafienia orzeczenia, których treść nie zawiera wszystkich słów i fraz."""
    wzorce = _wyrazenia_slow(slowa, frazy)
    sekcje, odrzucone, biezaca, wiersze = _SEKCJE_WYSTEPOWANIA[wystepowanie], [], None, []
    for id_, paczka, pozycja in con.execute("SELECT o.id, o.paczka, o.pozycja FROM temp.trafienia t JOIN "
                                            "orzeczenia o ON o.id = t.id ORDER BY o.paczka, o.pozycja").fetchall():
        if paczka != biezaca:
            biezaca, wiersze = paczka, _wiersze_paczki(con, paczka)
        r = json.loads(wiersze[pozycja])["sections"]
        teksty = [_pole(r.get(k)).lower() for k in sekcje]
        if not all(any(w.search(t) for t in teksty) for w in wzorce):
            odrzucone.append((id_,))
    con.executemany("DELETE FROM temp.trafienia WHERE id = ?", odrzucone)


def _warunki_metadanych(kryteria):
    """Kryteria poza frazą → ([warunek SQL], [parametry])."""
    warunki, parametry = [], []

    def dodaj(warunek, *wartosci):
        warunki.append(warunek)
        parametry.extend(wartosci)

    k = {n: _pole(v).strip() for n, v in kryteria.items()}
    if k.get("sygnatura"):
        dodaj(f"o.sprawa IN ({_SPRAWY_PO_SYGNATURZE})", f" {_norm_sygn(k['sygnatura'])} ")
    if k.get("od"):
        dodaj("o.data >= ?", k["od"])
    if k.get("do"):
        dodaj("o.data <= ? AND o.data <> ''", k["do"])
    if k.get("sad") and k["sad"] != "dowolny":
        dodaj("o.sad = ?", k["sad"])
    if k.get("rodzaj") and k["rodzaj"] != "dowolny":  # też „Uchwała Składu Siedmiu Sędziów”, „Wyrok ” ze spacją
        dodaj("substr(ltrim(o.rodzaj), 1, length(?)) = ?", k["rodzaj"], k["rodzaj"])
    if k.get("symbol"):
        dodaj("o.sprawa IN (SELECT sprawa FROM sprawy WHERE symbol_pasuje(symbole, ?))", k["symbol"].lower())
    if k.get("organ"):
        dodaj("o.sprawa IN (SELECT sprawa FROM sprawy WHERE zawiera(rodzaj_organu, ?))", k["organ"].lower())
    if k.get("sedzia"):
        dodaj("zawiera(o.sedziowie, ?)", k["sedzia"].lower())
    if k.get("haslo"):
        dodaj("slowa_pasuja(o.hasla, ?)", k["haslo"])
    if k.get("akt") or k.get("przepis"):
        dodaj("przepis_pasuje(o.przepisy, ?, ?)", k.get("akt") or "",
              _czlony(k["przepis"]) if k.get("przepis") else "")
    if k.get("z_uzasadnieniem"):
        dodaj("o.dl_uzasadnienie > 0")
    return warunki, parametry


def _strona_trafien(con, total, limit, offset):
    """Strona wyników z temp.trafienia: data malejąco, potem sygnatura."""
    if offset >= total or limit <= 0:
        return []
    zrodlo, parametry = "temp.trafienia t JOIN orzeczenia o ON o.id = t.id", []
    if total > 5000:
        # Sortowanie setek tysięcy trafień wymagałoby odczytu ich wszystkich z tabeli. Indeks po dacie daje
        # datę ostatniej pozycji strony, więc czytamy tylko orzeczenia z tego dnia i późniejsze.
        granica = con.execute("SELECT o.data FROM orzeczenia o INDEXED BY ix_orzeczenia_data WHERE o.id IN (SELECT id "
                              "FROM temp.trafienia) ORDER BY o.data DESC LIMIT 1 OFFSET ?",
                              (min(offset + limit, total) - 1,)).fetchone()[0]
        zrodlo = ("(SELECT * FROM orzeczenia INDEXED BY ix_orzeczenia_data WHERE data >= ? "
                  "AND id IN (SELECT id FROM temp.trafienia)) o")
        parametry = [granica]
    return [_pozycja_z_bazy(w) for w in con.execute(
        f"SELECT {_KOLUMNY_POZYCJI} FROM {zrodlo} LEFT JOIN sprawy s ON s.sprawa = o.sprawa "
        "ORDER BY o.data DESC, s.sygnatura_norm, o.id LIMIT ? OFFSET ?", (*parametry, limit, offset))]


def baza_szukaj(con, kryteria, limit=10, offset=0):
    """Wyszukiwanie w kopii → (liczba trafień, pozycje, uwagi); od najnowszych, potem po sygnaturze.

    Kryteria: fraza, wystepowanie, sygnatura, sad, rodzaj, symbol, organ, sedzia, od, do, haslo, akt,
    przepis, z_uzasadnieniem. Słowa łączy AND, z przybliżoną odmianą (_rdzen);
    tekst w cudzysłowie to te same słowa bezpośrednio po sobie, też z odmianą, a pojedyncze słowo w cudzysłowie
    jest dokładne."""
    uwagi = []
    fraza, wystepowanie = kryteria.get("fraza") or "", kryteria.get("wystepowanie") or "gdziekolwiek"
    if wystepowanie not in _SEKCJE_WYSTEPOWANIA:
        sys.exit(f"Nieznane miejsce występowania: {wystepowanie!r}. Użyj: {', '.join(_SEKCJE_WYSTEPOWANIA)}.")
    slowa, frazy = _rozbierz_fraze(fraza)
    if fraza.strip() and not slowa and not frazy:
        sys.exit(f"Fraza {fraza!r} nie zawiera żadnego słowa do wyszukania.")
    for nazwa in ("haslo", "akt", "przepis"):  # samo „-” pasowałoby do każdego orzeczenia
        if (kryteria.get(nazwa) or "").strip() and not _slowa(kryteria[nazwa].replace("§", " par ")):
            sys.exit(f"Filtr --{nazwa} {kryteria[nazwa]!r} nie zawiera żadnego słowa do wyszukania.")
    warunki, parametry = _warunki_metadanych(kryteria)
    przeglad = bool(slowa or frazy) and not _fts_dostepny(con)
    if przeglad:
        uwagi.append("Kopia działa bez indeksu pełnotekstowego (ten Python nie ma FTS5 albo nie miał go przy "
                     "budowie) — fraza szukana przez przegląd treści, co trwa długo.")
    for tabela in ("trafienia", "z_fts"):
        con.execute(f"DROP TABLE IF EXISTS temp.{tabela}")
        con.execute(f"CREATE TEMP TABLE {tabela}(id INTEGER PRIMARY KEY)")
    cel, ile_z_fts = "trafienia", None
    if (slowa or frazy) and not przeglad:
        cel = "z_fts" if warunki else "trafienia"
        wszystkie = dict.fromkeys(slowa + [s for f in frazy for s in _slowa_zawezajace(f)])
        z_fts = _trafienia_fts(con, list(wszystkie), wystepowanie)
        ile_z_fts = len(z_fts)
        con.executemany(f"INSERT INTO temp.{cel} VALUES (?)", ((i,) for i in sorted(z_fts)))
    if cel == "z_fts":
        warunki.insert(0, "o.id IN (SELECT id FROM temp.z_fts)")
    if warunki or not (slowa or frazy) or przeglad:
        # Bez wymuszenia planista SQLite wybiera tu odczyt tabeli, kilkakrotnie wolniejszy.
        tylko_indeks = not any(kryteria.get(k) for k in ("sygnatura", "sedzia", "haslo", "akt", "przepis",
                                                                 "z_uzasadnieniem")) \
            and (ile_z_fts is None or ile_z_fts > 20000)
        con.execute("INSERT INTO temp.trafienia SELECT o.id FROM orzeczenia o"
                    + (" INDEXED BY ix_orzeczenia_data" if tylko_indeks else "")
                    + (" WHERE " + " AND ".join(warunki) if warunki else ""), parametry)
    if przeglad:
        _sprawdz_tresc(con, slowa, frazy, wystepowanie)
    elif frazy:
        kandydatow = con.execute("SELECT count(*) FROM temp.trafienia").fetchone()[0]
        if kandydatow > LIMIT_KANDYDATOW:
            con.execute("DELETE FROM temp.trafienia WHERE id NOT IN (SELECT o.id FROM orzeczenia o INDEXED BY "
                        "ix_orzeczenia_data WHERE o.id IN (SELECT id FROM temp.trafienia) ORDER BY o.data DESC LIMIT ?)",
                        (LIMIT_KANDYDATOW,))
            od = con.execute("SELECT min(coalesce(data, '')) FROM orzeczenia WHERE id IN (SELECT id FROM "
                             "temp.trafienia)").fetchone()[0]
            uwagi.append(f"Frazę w cudzysłowie sprawdzono w {LIMIT_KANDYDATOW} najnowszych z {kandydatow} orzeczeń "
                         "zawierających jej słowa, "
                         + (f"czyli w orzeczeniach od {od}. Starszych nie sprawdzono — liczba trafień jest NIEPEŁNA; "
                            f"kolejne obejmiesz tym samym zapytaniem z {OPCJA_DO} {od}." if od else
                            # sprawdzone są już wszystkie orzeczenia z datą, a zakres dat reszty nie obejmie
                            "w tym we wszystkich z datą. Liczba trafień jest NIEPEŁNA; zawęź zapytanie (sąd, rodzaj)."))
        _sprawdz_tresc(con, [], frazy, wystepowanie)
    total = con.execute("SELECT count(*) FROM temp.trafienia").fetchone()[0]
    pozycje = _strona_trafien(con, total, limit, offset)
    con.execute("DROP TABLE temp.trafienia")
    con.execute("DROP TABLE temp.z_fts")
    return total, pozycje, uwagi


# Komendy `baza …`
def _opis_stanu():
    """Stan kopii dla `baza stan` i podsumowania budowy: {stan, sciezka, …, budowa}."""
    katalog = _katalog_bazy()
    d = {"stan": "brak", "sciezka": os.path.join(katalog, PLIK_BAZY), "budowa": None}
    con = baza_otworz()
    if con is not None:
        try:
            d.update(baza_stan(con), stan="gotowa")
            if d.get("data_stanu_z") == "data pliku":
                d["uwaga"] = ("UWAGA: data stanu pochodzi z daty pliku archiwum (zwykle dzień pobrania), bo ani "
                              "archiwum, ani jego nazwa nie zawierają daty — kopia może być starsza, niż wynika "
                              "z tej daty.")
        finally:
            con.close()
    elif os.path.exists(d["sciezka"]):
        d["stan"] = ("niedostępna: ten Python nie ma modułu sqlite3" if sqlite3 is None
                     else "nieczytelna albo w niezgodnym schemacie")
    robocza = os.path.join(katalog, PLIK_ROBOCZY)
    if os.path.exists(robocza):
        d["budowa"] = {"sciezka": robocza, "rozmiar_pliku": os.path.getsize(robocza), **_stan_budowy(robocza)}
    return d


def _stan_budowy(robocza):
    """Plik roboczy → {stan: przerwana|w toku|nieczytelna, procent, …}. Blokada pliku = budowa trwa."""
    if sqlite3 is None:
        return {"stan": "nieczytelna"}
    con = None
    try:
        # rw, nie ro: po zabiciu procesu SQLite musi najpierw cofnąć niedokończoną transakcję
        con = sqlite3.connect(_uri_sqlite(robocza, "rw"), uri=True, timeout=0)
        s = _czytaj_stan(con)
        paczek = con.execute("SELECT count(*) FROM wczytane").fetchone()[0]
        rozmiar = int(s.get("rozmiar_archiwum") or 0)
        return {"stan": "przerwana", "plik": s.get("plik"), "paczek": paczek,
                "procent": round(100 * int(s.get("pozycja") or 0) / rozmiar, 1) if rozmiar else None}
    except sqlite3.OperationalError as e:
        return {"stan": "w toku" if "locked" in str(e) else "nieczytelna"}
    except (sqlite3.DatabaseError, ValueError):
        return {"stan": "nieczytelna"}
    finally:
        if con is not None:
            con.close()


def _drukuj_stan(d):
    if d["stan"] == "gotowa":
        print(f"Lokalna kopia bazy NSA: gotowa, stan na {d['data_stanu']} ({_opis_wieku(d['wiek_dni'])}"
              + (")" if d["wiek_dni"] is None else " temu)"))
        if d.get("uwaga"):
            print("  " + d["uwaga"])
        print(f"  Plik: {d['sciezka']} ({d['rozmiar_pliku'] / GB:.2f} GB)")
        print(f"  Orzeczeń: {d['orzeczen']}, spraw: {d['spraw']}, orzeczeń bez rekordu sprawy: {d['sieroty']}"
              + (f", najnowsze z {d['najnowsze_orzeczenie']}" if d.get("najnowsze_orzeczenie") else ""))
        if d.get("sprawy_bez_orzeczen"):
            print(f"  Spraw bez ani jednego orzeczenia: {d['sprawy_bez_orzeczen']} — plik NSA zwykle pomija "
                  "ich orzeczenia (w próbie 48 takich spraw CBOSA miała orzeczenie w 47); szukaj ich w CBOSA.")
        print(f"  Źródło: {d['plik']} ({d['zrodlo']}), zbudowano {d['zbudowano']}")
        print("  Indeks pełnotekstowy: " + ("tak" if d["fts"] else "nie (szukanie frazy będzie bardzo wolne)"))
        print("  Orzeczeń późniejszych niż data stanu w kopii nie ma; archiwum NSA nie zawiera prawomocności.")
    else:
        print(f"Lokalna kopia bazy NSA: {d['stan']} ({d['sciezka']})")
        if not d["budowa"]:
            print("  Budowa: baza zbuduj")
    b = d["budowa"]
    if b:
        procent = f", wczytano ok. {b['procent']}% archiwum" if b.get("procent") is not None else ""
        print(f"  Budowa {b['stan']}{procent}: {b['sciezka']} ({b['rozmiar_pliku'] / GB:.2f} GB) — nie służy do "
              "zapytań" + ("; dokończ: baza zbuduj" if b["stan"] == "przerwana" else ""))


def _pokaz_stan(a, dodatki=None):
    d = {**_opis_stanu(), **(dodatki or {})}
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
    else:
        _drukuj_stan(d)


def _wymagaj_sqlite():
    if sqlite3 is None:
        sys.exit("BŁĄD: ten Python nie ma modułu sqlite3, więc lokalna kopia bazy NSA nie może powstać ani działać. "
                 "Uruchom skrypt innym Pythonem (np. z python.org); wyszukiwanie w sieci działa bez tego modułu.")


def _buduj_i_podsumuj(a, otworz_zrodlo, katalog):
    """Wspólny przebieg `zbuduj` i `aktualizuj`; `otworz_zrodlo` wywoływane po kontroli miejsca."""
    try:
        os.makedirs(katalog, exist_ok=True)
    except OSError as e:
        sys.exit(f"BŁĄD: nie można utworzyć katalogu {katalog} ({e.strerror or e}).")
    _sprawdz_miejsce(katalog)
    start = time.monotonic()
    zrodlo = otworz_zrodlo()
    try:
        print(f"Buduję kopię z {zrodlo.nazwa} ({zrodlo.rozmiar / GB:.2f} GB) w {katalog}. "
              "Pełna baza zajmie ok. 13 GB; budowa z pliku trwa zwykle 10–30 min, z sieci dłużej (pobranie 9 GB).",
              file=sys.stderr)
        _zbuduj_baze(zrodlo, katalog)
    finally:
        zrodlo.close()
    return round(time.monotonic() - start)


def _zrodlo_z_sieci():
    p = _najnowsza_pelna(_lista_plikow_nsa())
    return _ZrodloSieciowe(p["url"], p["nazwa"])


def cmd_baza_zbuduj(a):
    _wymagaj_sqlite()
    dotychczasowy = _katalog_bazy()
    katalog = os.path.abspath(os.path.expanduser(a.katalog)) if a.katalog else dotychczasowy
    przeniesienie = a.katalog and os.path.abspath(dotychczasowy) != katalog
    if przeniesienie and os.environ.get("CBOSA_BAZA"):
        sys.exit(f"BŁĄD: --katalog {katalog} jest sprzeczny ze zmienną CBOSA_BAZA={dotychczasowy}. Usuń jedno z nich.")
    stara = os.path.join(dotychczasowy, PLIK_BAZY)
    # Gdy pod dotychczasowym adresem jest gotowa kopia, zostaje w użyciu do końca budowy nowej.
    if przeniesienie and not os.path.exists(stara):
        _zapisz_ustawienie("baza", katalog)
    sekund = _buduj_i_podsumuj(a, (lambda: _ZrodloLokalne(a.plik)) if a.plik else _zrodlo_z_sieci, katalog)
    if przeniesienie:
        _zapisz_ustawienie("baza", katalog)
        if os.path.exists(stara):
            print(f"Poprzednia kopia nie jest już używana; możesz ją usunąć: {stara}", file=sys.stderr)
    print(f"Budowa zakończona w {sekund // 60} min {sekund % 60} s.", file=sys.stderr)
    _pokaz_stan(a, {"czas_budowy_s": sekund})


def cmd_baza_stan(a):
    _pokaz_stan(a)


def cmd_baza_aktualizuj(a):
    _wymagaj_sqlite()
    con = baza_otworz()
    if con is None:
        sys.exit("BŁĄD: nie ma gotowej kopii do zaktualizowania. Zbuduj ją: baza zbuduj.")
    try:
        stan = baza_stan(con)
    finally:
        con.close()
    pliki = _lista_plikow_nsa()
    inne = [p["nazwa"] for p in pliki if not p["data"]]
    if inne:
        print("UWAGA: na serwerze NSA są też pliki, których ta wersja skilla jeszcze nie obsługuje (możliwe "
              "przyrosty bazy): " + ", ".join(inne), file=sys.stderr)
    p = _najnowsza_pelna(pliki)
    # Nazwę pliku z serwera porównujemy z nazwą, z której powstała kopia; data z wnętrza archiwum mogłaby się od
    # niej różnić i każda aktualizacja budowałaby wtedy tę samą kopię od nowa.
    ta_sama_nazwa = _WZOR_PELNEJ.fullmatch(stan["plik"])
    data_kopii = ta_sama_nazwa.group(1) if ta_sama_nazwa else stan["data_stanu"]
    starsza = p["data"] < data_kopii and stan.get("data_stanu_z") != "data pliku"  # data pobrania nic tu nie mówi
    ten_sam_rozmiar = p["rozmiar"] == stan["rozmiar_archiwum"]
    if starsza or (p["data"] == data_kopii and (p["rozmiar"] is None or ten_sam_rozmiar)) \
            or (stan.get("data_stanu_z") == "data pliku" and ten_sam_rozmiar):
        print(f"Kopia aktualna: na serwerze NSA nie ma pełnej bazy nowszej niż {data_kopii}.", file=sys.stderr)
        _pokaz_stan(a, {"zaktualizowano": False, "nieobslugiwane_pliki": inne})
        return
    print(f"Nowsza pełna baza: {p['nazwa']} (kopia: {stan['data_stanu']}).", file=sys.stderr)
    sekund = _buduj_i_podsumuj(a, lambda: _ZrodloSieciowe(p["url"], p["nazwa"]), _katalog_bazy())
    _pokaz_stan(a, {"zaktualizowano": True, "nieobslugiwane_pliki": inne, "czas_budowy_s": sekund})


def cmd_baza_usun(a):
    katalog = _katalog_bazy()
    robocza = os.path.join(katalog, PLIK_ROBOCZY)
    if os.path.exists(robocza) and _stan_budowy(robocza)["stan"] == "w toku":
        sys.exit("BŁĄD: trwa budowa kopii — przerwij ją najpierw (Ctrl-C w jej oknie), potem powtórz baza usun.")
    try:
        usuniete = _usun_plik_bazy(os.path.join(katalog, PLIK_BAZY)) + _usun_plik_bazy(robocza)
    except OSError as e:
        sys.exit(f"BŁĄD: nie można usunąć kopii ({e}).")
    if a.json:
        print(json.dumps({"usuniete": [{"sciezka": p, "rozmiar_pliku": r} for p, r in usuniete]},
                         ensure_ascii=False, indent=2))
        return
    for p, r in usuniete:
        print(f"Usunięto: {p} ({r / GB:.2f} GB)")
    if not usuniete:
        print(f"Nie ma czego usuwać: w {katalog} nie ma lokalnej kopii bazy.")


def main():
    global _transport_tls_verified
    _transport_tls_verified = True
    ap = argparse.ArgumentParser(
        description="CBOSA (read-only, scraping — brak oficjalnego API). "
                    "Orzecznictwo sądów administracyjnych: NSA + 16 WSA.")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--json", action="store_true", help="zrzut sparsowanych danych jako JSON")
    ap.add_argument("--strict", action="store_true",
                    help="zakończ błędem, gdy nie udało się zweryfikować aktualności lub kompletności "
                         "(TLS, rozpoznana strona, prawomocność orzeczenia)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("szukaj", help="wyszukiwanie orzeczeń: fraza i filtry (sąd, sygnatura, symbol, hasło, akt, "
                                      "przepis, daty)")
    s.add_argument("fraza", nargs="?", default=None,
                   help='szukane słowa: łączy je „i”, wyrazy są odmieniane, a tekst w cudzysłowie to kolejne słowa '
                        '(też odmieniane), np. \'"dobre sąsiedztwo" zabudowa\'')
    s.add_argument("--sad", help='NSA | "WSA <miasto>" (np. "WSA Warszawa") | pełna nazwa z CBOSA')
    s.add_argument("--sygnatura", help='sygnatura sprawy, np. "II FSK 2870/18"')
    s.add_argument("--rodzaj", help="wyrok | postanowienie | uchwala")
    s.add_argument("--symbol", help="symbol sprawy, np. 6119 (podatki), 6320 (pomoc społeczna)")
    s.add_argument("--organ", help='rodzaj skarżonego organu (fragment nazwy ze słownika CBOSA); '
                                   'alias UODO = sprawy Prezesa UODO/GIODO')
    s.add_argument("--sedzia", help="nazwisko sędziego")
    s.add_argument("--haslo", help='hasło tematyczne CBOSA, np. "Podatek od towarów i usług"')
    s.add_argument("--akt", help='powołany akt: słowa z tytułu, np. "podatek od towarów i usług", albo '
                                 'ogłoszenie, np. "Dz.U. 2004 nr 54 poz 535"')
    s.add_argument("--przepis", help='powołany przepis, np. "art. 15 ust. 1" (zwykle razem z --akt)')
    stan = s.add_mutually_exclusive_group()  # w formularzu CBOSA zaznaczenie jednego odznacza drugie
    stan.add_argument("--prawomocne", action="store_true", help="tylko orzeczenia prawomocne")
    stan.add_argument("--nieprawomocne", action="store_true", help="tylko orzeczenia nieprawomocne")
    s.add_argument("--z-uzasadnieniem", action="store_true", help="tylko orzeczenia z uzasadnieniem")
    s.add_argument("--od", help="data orzeczenia od (RRRR-MM-DD)")
    s.add_argument(OPCJA_DO, help="data orzeczenia do (RRRR-MM-DD)")
    s.add_argument("--strona", type=int, default=1, help="numer strony wyników (od 1, po 10 wyników)")
    s.set_defaults(func=cmd_szukaj)

    o = sub.add_parser("orzeczenie", help="pełna treść orzeczenia po doc_id strony CBOSA albo numerze rekordu z "
                                          "lokalnej kopii")
    o.add_argument("doc_id", metavar="identyfikator",
                   help="doc_id strony CBOSA (np. 8889489BE0) albo numer rekordu w lokalnej kopii (np. lu66323-87817)")
    o.add_argument("--fragment", help='wytnij okna wokół frazy w uzasadnieniu (np. "interpretacja")')
    o.add_argument("--potwierdz", action="store_true",
                   help="przy numerze rekordu: pobierz stronę z CBOSA i potwierdź prawomocność")
    o.set_defaults(func=cmd_orzeczenie)

    sy = sub.add_parser("sygnatura", help="orzeczenia o podanej sygnaturze")
    sy.add_argument("sygnatura", nargs="+")
    sy.set_defaults(func=cmd_sygnatura)

    for p in (s, o, sy):
        p.add_argument("--zrodlo", choices=("auto", "siec", "kopia"), default="auto",
                       help="auto = CBOSA uzupełniona lokalną kopią (sama kopia tylko przy awarii); siec = bez kopii; "
                            "kopia = bez żadnego żądania do sieci")

    b = sub.add_parser("baza", help="lokalna kopia bazy NSA (urzędowy plik archiwum)")
    bsub = b.add_subparsers(dest="baza_cmd", required=True)
    bz = bsub.add_parser("zbuduj", help="zbuduj kopię z serwera NSA albo z pobranego archiwum")
    bz.add_argument("--katalog", help="gdzie trzymać kopię (zapamiętywane na przyszłość)")
    bz.add_argument("--plik", help="archiwum RRRR-MM-DD_pełna_baza.tgz pobrane ręcznie")
    bz.set_defaults(func=cmd_baza_zbuduj)
    bsub.add_parser("stan", help="czy kopia jest gotowa, z jakiego dnia i ile zajmuje").set_defaults(
        func=cmd_baza_stan)
    bsub.add_parser("aktualizuj", help="zbuduj kopię od nowa, jeśli NSA wydał nowszą pełną bazę").set_defaults(
        func=cmd_baza_aktualizuj)
    bsub.add_parser("usun", help="usuń kopię i plik roboczy").set_defaults(func=cmd_baza_usun)

    # Flagi globalne działają też PO komendzie (modele piszą je właśnie tam); SUPPRESS sprawia,
    # że brak flagi w subparserze nie kasuje wartości podanej przed komendą
    for p in (*sub.choices.values(), *bsub.choices.values()):
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="zrzut sparsowanych danych jako JSON")
        p.add_argument("--strict", action="store_true", default=argparse.SUPPRESS,
                       help="zakończ błędem, gdy nie udało się zweryfikować aktualności lub kompletności "
                         "(TLS, rozpoznana strona, prawomocność orzeczenia)")

    a = ap.parse_args()  # zły argument wiersza poleceń: argparse sam kończy kodem 2
    # Kody wyjścia jak w saos.py i uodo.py: 0 = wynik, 1 = ZWERYFIKOWANY brak (BrakWynikow),
    # 2 = wszystko inne (sieć/HTTP, strona błędu wyszukiwarki, odrzucone zapytanie, zły argument,
    # nieistniejący doc_id, zero dla numeru decyzji organu, --fragment bez uzasadnienia, blokada
    # --strict, VerificationUnknown, nieprzewidziany wyjątek). Komunikat zawsze na stderr.
    try:
        a.func(a)
    except BrakWynikow as e:
        print(e.code, file=sys.stderr)
        sys.exit(1)
    except SystemExit as e:
        if e.code is None or isinstance(e.code, int):
            raise
        print(e.code, file=sys.stderr)
        sys.exit(2)
    except VerificationUnknown as e:
        print(f"BŁĄD: nie udało się zweryfikować danych w CBOSA ({e}). "
              + (e.porada or "Spróbuj ponownie za chwilę.") + " To NIE jest brak wyników.",
              file=sys.stderr)
        sys.exit(2)
    except Exception as e:  # noqa: BLE001 — nieprzewidziany błąd nigdy nie może dać kodu 1 („brak wyników”)
        print(f"BŁĄD: nieoczekiwany błąd helpera cbosa.py ({e!r}). To NIE jest brak wyników — ponów "
              "albo zgłoś błąd.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
