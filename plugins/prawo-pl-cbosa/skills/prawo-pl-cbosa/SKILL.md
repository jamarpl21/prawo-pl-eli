---
name: prawo-pl-cbosa
version: 2.8.1
description: >-
  Przeszukuje CBOSA — Centralną Bazę Orzeczeń Sądów Administracyjnych (orzeczenia.nsa.gov.pl):
  wyroki, postanowienia i uchwały NSA oraz 16 WSA (~2,4 mln orzeczeń od 2004 r.). Używaj przy
  KAŻDYM pytaniu o orzecznictwo sądów administracyjnych: skargi na decyzje organów, interpretacje
  podatkowe, „jak NSA/WSA interpretuje…", „wyrok NSA sygn. …", linia orzecznicza w sprawach
  administracyjnych i podatkowych (k.p.a., Ordynacja podatkowa, p.p.s.a., RODO/UODO, prawo
  budowlane, samorządowe, cudzoziemcy). CBOSA NIE MA oficjalnego API — skill czyta publiczne
  strony HTML (read-only, z throttlingiem), a przy awarii wyszukiwarki lokalną kopię urzędowego
  pliku bazy NSA, jeśli użytkownik ją zbudował. Orzecznictwo SN/TK/sądów powszechnych/KIO → skill
  prawo-pl-saos; treść przepisów → prawo-pl-eli; decyzje UODO → prawo-pl-uodo. Polish
  administrative courts (NSA/WSA) case-law from the public CBOSA database.
---

# Orzecznictwo sądów administracyjnych (NSA/WSA) z CBOSA

Skill do **orzecznictwa sądów administracyjnych**: Naczelnego Sądu Administracyjnego (NSA)
i 16 wojewódzkich sądów administracyjnych (WSA). Sięga do **CBOSA** — Centralnej Bazy Orzeczeń
Sądów Administracyjnych (`https://orzeczenia.nsa.gov.pl`, ~2,4 mln orzeczeń od 2004 r., wybrane
starsze). Używaj go zawsze, gdy pytanie dotyczy **skarg na decyzje administracyjne, interpretacji
podatkowych, postępowania przed organami** — czyli tam, gdzie właściwe są sądy administracyjne.

**CBOSA nie ma oficjalnego API** — silnik czyta publiczne strony HTML wyszukiwarki (read-only,
bez logowania, z throttlingiem ≥0,5 s). To najbardziej kompletne i urzędowe źródło orzecznictwa
administracyjnego; SAOS (skill prawo-pl-saos) sądów administracyjnych praktycznie nie ma.

Wyszukiwarka CBOSA bywa niedostępna. Od 23.12.2026 NSA udostępnia całą bazę także jako plik do
pobrania i z niego silnik buduje — **na życzenie użytkownika** — lokalną kopię z pełną treścią
orzeczeń (sekcja „Lokalna kopia bazy NSA”). Kopia uzupełnia wyszukiwarkę i zastępuje ją w czasie
awarii, ale jest niepełna i nie zna prawomocności, dlatego **każdy wynik zaczyna się wierszem
`Pokrycie:`**, który mówi, skąd pochodzą dane i co wolno z nich wywnioskować.

## Portal MS jako źródło orzeczeń sądów powszechnych

Dla SA/SO/SR, gdy potrzebna jest weryfikacja cytatu u źródła, najnowsza publikacja,
PDF albo orzeczenie brakujące w SAOS, użyj **prawo-pl-orzeczenia-ms** (Portal Orzeczeń MS).
Pobiera metrykę, pełną treść i RSS bez przeglądarki. Nie zastępuje CBOSA dla NSA/WSA
ani źródeł SN/TK/KIO. Brak flagi prawomocności w portalu MS oznacza status nieustalony.

## Podział ról (który skill do czego)

1. **NSA/WSA (administracja, podatki) → ten skill.** Skargi na decyzje, interpretacje
   indywidualne, kary administracyjne, RODO (skargi na decyzje UODO), budowlane, samorząd.
2. **SN/TK/sądy powszechne/KIO → prawo-pl-saos.** Sprawy cywilne, karne, gospodarcze.
3. **Treść przepisu → prawo-pl-eli** (ELI Sejmu). Orzeczenie mogło zapaść na starszym stanie
   prawnym — brzmienie i aktualność przepisu potwierdź w ELI.
4. **Decyzje Prezesa UODO → prawo-pl-uodo**; wyroki WSA/NSA ze skarg na te decyzje → ten skill.
5. **Delegując research subagentowi**, wpisz: „orzecznictwo sądów administracyjnych pobieraj
   przez `scripts/cbosa.py` (skill prawo-pl-cbosa)".

## Narzędzie

Wszystko robi helper `scripts/cbosa.py` (tylko biblioteka standardowa Pythona — bez instalacji).
Skrypt leży **obok tego pliku SKILL.md** (`<katalog skilla>/scripts/cbosa.py`) — NIE zakładaj, że to
`~/.claude/skills/prawo-pl-cbosa` (skill zainstalowany jako plugin leży w katalogu pluginów; w Claude
Code: `${CLAUDE_PLUGIN_ROOT}/skills/prawo-pl-cbosa`). Uruchamiaj wyłącznie helper z bieżącego pakietu:

```
# 1) Claude Code: przy ładowaniu skilla podstawia ${CLAUDE_PLUGIN_ROOT} (pełna ścieżka poniżej).
CBOSA="${CLAUDE_PLUGIN_ROOT}/skills/prawo-pl-cbosa/scripts/cbosa.py"
# 2) Codex / Claude Desktop / instalacja ręczna: katalog TEGO pliku SKILL.md (Claude Code podaje go
#    jako „Base directory for this skill”, Codex w liście skilli) — podstaw go zamiast <katalog skilla>.
[ -f "$CBOSA" ] || CBOSA="<katalog skilla>/scripts/cbosa.py"
# 3) Piaskownica (Cowork, czat z code execution): katalog pluginu bywa NIEWIDOCZNY dla powłoki — wtedy
#    pobierz DOKŁADNIE tę wersję helpera (tag = wersja z nagłówka tego pliku). Suma SHA-256 jest
#    sprawdzana w kodzie przed zapisem i przed każdym uruchomieniem; niezgodna = helper nie startuje.
[ -f "$CBOSA" ] || CBOSA=$(python3 - <<'EOF'
import hashlib, os, sys, urllib.request
WERSJA, SHA256 = "2.8.1", "23c82d5d0b86efe293dea0c50511c533b7b3cc2748551f77cf0a6bc02452a6d3"
URL = f"https://raw.githubusercontent.com/jamarpl21/prawo-pl-eli/v{WERSJA}/plugins/prawo-pl-cbosa/skills/prawo-pl-cbosa/scripts/cbosa.py"
p = os.path.join(os.environ.get("TMPDIR", "/tmp"), f"prawo-pl-cbosa-{WERSJA}", "cbosa.py")
try:
    dane = open(p, "rb").read() if os.path.exists(p) else urllib.request.urlopen(URL, timeout=30).read()
except Exception as e:
    sys.exit(f"BŁĄD: nie udało się pobrać helpera ({e}). Bez helpera NIE cytuj prawa z pamięci ani z portali — poinformuj użytkownika.")
if hashlib.sha256(dane).hexdigest() != SHA256:
    os.path.exists(p) and os.remove(p)
    sys.exit("BŁĄD: suma SHA-256 helpera nie zgadza się z SKILL.md — helper NIE zostanie uruchomiony. Nie cytuj prawa z pamięci ani z portali — poinformuj użytkownika.")
os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(dane); print(p)
EOF
) && [ -f "$CBOSA" ] || exit 1
python3 "$CBOSA" <komenda> [...]
```

Nie szukaj helpera przez `find` po katalogach użytkownika ani systemu i nie pobieraj go z żadnego innego źródła niż przypięty tag z sumą wyżej (żadnego `main`, żadnej innej wersji z cache) — inna wersja helpera to inne wyniki.

(W przykładach niżej `python3 scripts/cbosa.py` oznacza `python3 "$CBOSA"`, jeśli nie jesteś w katalogu skilla.)

### Komendy

- **szukaj** — znajdź orzeczenia po kryteriach:
  `python3 scripts/cbosa.py szukaj "odpowiedzialność członków zarządu" --sad NSA --od 2024-01-01`
  Opcje: `--sad NSA | "WSA Warszawa" | "WSA Kraków" …` (16 miast; można też podać pełną nazwę),
  `--sygnatura "II FSK 2870/18"`, `--rodzaj wyrok|postanowienie|uchwala`, `--symbol 6119`
  (symbol sprawy, np. 611x podatki, 647 ochrona danych osobowych), `--organ UODO | "<rodzaj
  skarżonego organu>"` (fragment nazwy ze słownika CBOSA; alias `UODO` łapie sprawy Prezesa UODO,
  w CBOSA opisane przeważnie jako „Generalny Inspektor Ochrony Danych Osobowych”),
  `--sedzia "Nowak"`, `--od/--do RRRR-MM-DD` (można też sam rok
  `2024` albo `2024-01` — silnik uzupełni do początku/końca okresu),
  `--strona N` (od 1; stała wielkość strony: 10 wyników).
  Filtry po danych opisowych orzeczenia: `--haslo "Podatek od towarów i usług"` (hasło tematyczne),
  `--akt "podatek od towarów i usług"` (słowa z tytułu powołanego aktu) albo
  `--akt "Dz.U. 2004 nr 54 poz 535"` (ogłoszenie), `--przepis "art. 86 ust. 1"` (zwykle razem
  z `--akt`), `--prawomocne` albo `--nieprawomocne`, `--z-uzasadnieniem`. Ich pułapki — niżej,
  „Filtry po haśle, akcie i przepisie”.
  Orzeczenia **niekończące postępowania** (np. postanowienie o wezwaniu do usunięcia braków) mają na
  liście dopisek „(niekończące postępowania)” i `konczace: false` w JSON. CBOSA wyświetla je bledszym
  kolorem; to nie jest oznaczenie prawomocności.
- **orzeczenie** — pełne orzeczenie po `doc_id` (z listy `szukaj`) albo po `numer` rekordu
  z lokalnej kopii (np. `lu66323-87817`; z `--potwierdz` silnik pobiera stronę CBOSA tego orzeczenia
  i podaje prawomocność):
  `python3 scripts/cbosa.py orzeczenie 8889489BE0`
  Pokazuje metadane (sąd, sędziowie, symbol, hasła, skarżony organ, **powołane przepisy**,
  sygnatury powiązane z doc_id do skoku), **prawomocność** (linia `Prawomocność:` zaraz po dacie;
  w JSON `prawomocne: true/false/null` + `prawomocnosc` = tekst oznaczenia CBOSA), tezy, sentencję,
  uzasadnienie i **zdanie odrębne**, jeśli orzeczenie je ma (JSON: `odrebne`). Do długich uzasadnień: `--fragment "interpretacja"` (wycina okna wokół frazy;
  brzegi okien dopasowane do granic zdań/wyrazów, `…` na brzegu oznacza ucięcie, `[...]` między oknami;
  fraza jest szukana w uzasadnieniu, a o zdaniu odrębnym przypomina wiersz pod oknami).
  Część orzeczeń nie ma sekcji „Uzasadnienie” (np. postanowienie o wyłączeniu sędziego
  `II SA/Wa 2559/19`, doc 6E19266905, albo wyrok `II SA/Wa 622/26` z 5.10.2026 — tylko sentencja) —
  `--fragment` kończy się wtedy kodem 2 („nie można sprawdzić frazy”), nie „brakiem frazy”.
- **sygnatura** — szybkie odszukanie po sygnaturze:
  `python3 scripts/cbosa.py sygnatura II FSK 2870/18`
  CBOSA dopasowuje sygnaturę **po członach, nie w całości**: `SA/Wa 1/20` (bez numeru wydziału)
  zwraca 8 RÓŻNYCH spraw z wydziałów I–VIII WSA w Warszawie. Silnik pokazuje wtedy wszystkie trafienia,
  ostrzega, że to różne sprawy, i nie wskazuje żadnego jako „pełnej treści” — podaj pełną sygnaturę
  albo wybierz trafienie z listy. Ta sama pełna sygnatura bywa też przy kilku orzeczeniach tej samej
  sprawy (`II SA/Wa 2559/19` — wyrok i postanowienie; `OSK 150/04` — dwa postanowienia): wybierz po
  rodzaju i dacie. Przy ponad 10 trafieniach silnik podaje komendę kolejnej strony
  (`szukaj --sygnatura "…" --strona 2`).
- **baza** — lokalna kopia całej bazy: `baza zbuduj | stan | aktualizuj | usun` (sekcja „Lokalna
  kopia bazy NSA”).
- `szukaj`, `sygnatura` i `orzeczenie` przyjmują `--zrodlo auto|siec|kopia`: `auto` (domyślnie) pyta
  CBOSA i uzupełnia wynik kopią, a samej kopii używa tylko wtedy, gdy CBOSA nie odpowiada; `siec` pomija
  kopię; `kopia` nie wysyła żadnego żądania do sieci.
- każda komenda przyjmuje `--json` oraz `--strict`; obie flagi działają przed komendą i po niej.
  Zero trafień / nierozpoznana odpowiedź kończą się komunikatem na **stderr** i kodem wyjścia ≠ 0 — także
  z `--json` (nie dostaniesz pustego JSON-a, który wyglądałby jak „sprawdzone, nic nie ma”); przy kodzie
  ≠ 0 stdout jest pusty. Z `--json` ostrzeżenia `sygnatura` (różne sprawy, kolejna strona) idą na stderr,
  a stdout zostaje czystym JSON-em.
  **Kody wyjścia:** 0 = jest wynik (skąd — mówi wiersz `Pokrycie:`); 1 = brak zweryfikowany **w CBOSA**
  (CBOSA zwróciła rozpoznaną stronę „Nie znaleziono orzeczeń…” dla `szukaj` albo `sygnatura`, albo frazy
  `--fragment` nie ma w uzasadnieniu pobranym ze strony CBOSA); 2 = wszystko inne — błąd sieci/HTTP
  i awaria serwera (także strona „Błąd przy szukaniu orzeczeń”), strona bez licznika i listy, „CBOSA
  odrzuciło zapytanie”, pusta dalsza strona (`--strona` za końcem wyników), zły argument (sąd, rodzaj,
  data, doc_id, brak kryterium), nieistniejący doc_id (HTTP 410), zero dla numeru decyzji organu
  (anonimizacja), zero przy nierozpoznanej wartości `--haslo`/`--akt`/`--przepis`, `--fragment` przy
  orzeczeniu bez uzasadnienia, blokada `--strict`, nieprzewidziany błąd, a także **każdy brak stwierdzony
  tylko w danych lokalnych** (zero w kopii, brak frazy w treści z kopii albo z pamięci podręcznej, numer
  rekordu spoza kopii). Kod 2 nigdy nie znaczy „nie ma orzeczeń”.
  Zero przy `CBOSA_INSECURE_TLS=1` to nadal kod 1, z adnotacją o niezweryfikowanym transporcie;
  z `--strict` — kod 2. `--json` pomija `--fragment` (pełny zrzut, jak w prawo-pl-saos).

### Skąd pochodzi wynik — wiersz `Pokrycie:`

Każdy wynik `szukaj`, `sygnatura` i `orzeczenie` zaczyna się wierszem `Pokrycie:` (JSON: `pokrycie`).
Przeczytaj go, zanim cokolwiek wywnioskujesz:

| `pokrycie` | Skąd są dane | Co wolno wywnioskować |
|---|---|---|
| `cbosa` | wyszukiwarka albo strona orzeczenia CBOSA w sieci | pełny wynik; zero trafień to brak zweryfikowany (kod 1) |
| `cbosa+kopia` | CBOSA w sieci, uzupełniona lokalną kopią | jak wyżej; pod pozycją wiersz „w kopii: <numer> → pełna treść bez sieci”, obok siebie liczba trafień CBOSA i kopii |
| `kopia` | sama lokalna kopia — CBOSA nie odpowiedziała albo użyto `--zrodlo kopia` | lista **może być niepełna**: nie ma orzeczeń opublikowanych po dacie stanu kopii ani ok. 3% pozostałych, których plik NSA nie zawiera (orzeczeń NSA ok. 7%); odmiana wyrazów jest przybliżona; prawomocność nieznana |
| `pamiec` | pamięć podręczna — orzeczenia pobrane wcześniej z CBOSA | to nie jest wyszukiwanie; treść i prawomocność według dnia pobrania |

Zasady, które z tego wynikają:

1. **„Nie ma takiego orzeczenia” wolno powiedzieć tylko po kodzie 1**, czyli po zerze potwierdzonym przez
   CBOSA. Zero w lokalnej kopii albo w pamięci podręcznej kończy się kodem 2 („brak NIEPOTWIERDZONY”) —
   przekaż to użytkownikowi jako „nie wiem, CBOSA była niedostępna” i powtórz zapytanie później.
2. **Wynik z `Pokrycie: LOKALNA KOPIA` przekaż z zastrzeżeniem**: podaj datę stanu kopii i to, że lista
   może być niepełna. Gdy od kompletności zależy wniosek („to jedyne orzeczenie w tej sprawie”, „linia
   orzecznicza jest jednolita”), powtórz zapytanie, gdy CBOSA wróci.
3. **Zanim zacytujesz orzeczenie przeczytane z kopii, potwierdź prawomocność**: `orzeczenie <numer>
   --potwierdz` (silnik odszuka stronę CBOSA tego samego rekordu). Gdy CBOSA nie odpowiada, napisz wprost:
   „prawomocność niepotwierdzona — treść według pliku NSA z dnia …”.
4. **Sprawa bez orzeczeń w pliku:** gdy plik NSA zna sygnaturę jako sprawę, ale nie ma żadnego jej
   orzeczenia, silnik pisze „w pliku NSA jest sprawa, ale nie ma żadnego jej orzeczenia” (kod 2).
   Plik najpewniej je pominął: w próbie 48 takich spraw CBOSA miała orzeczenie w 47. Szukaj w CBOSA.
5. Treść z kopii cytuj tak jak z CBOSA (sygnatura + sąd + data) i dodaj źródło z wiersza `Źródło:`
   („CBOSA (NSA), plik bazy z dnia …”) — tego wymagają warunki udostępnienia pliku przez NSA.

### Filtry po haśle, akcie i przepisie

CBOSA nie odróżnia „nic nie spełnia warunków” od „nie znam takiej wartości” — w obu przypadkach pokazuje
„Nie znaleziono orzeczeń”. Silnik po zerze sprawdza więc każdą wartość `--haslo`, `--akt` i `--przepis`
osobnym zapytaniem; gdy CBOSA nie zna jej wcale, kończy się kodem 2 z podpowiedzią formatu. Mimo to
(liczby trafień z 27.12.2026):

- `--akt` szuka **słów z tytułu aktu** (z odmianą) albo **ogłoszenia**. Skrót nie zadziała: `--akt kpa`
  daje 2 169 trafień, `--akt '"Kodeks postępowania administracyjnego"'` — 261 676.
- `--akt` z ogłoszeniem obejmuje tylko orzeczenia powołujące dokładnie to ogłoszenie: ustawa o VAT jako
  `Dz.U. 2004 nr 54 poz 535` — 22 951, jako tekst jednolity `Dz.U. 2022 poz 902` — 8 267, a po tytule —
  74 361. Do przeglądu orzecznictwa używaj tytułu; silnik przypomina o tym w UWAGA.
- `--przepis` wymaga zapisu CBOSA: `art. 15 ust. 1` (wzór weź z pola „Powołane przepisy” znanego
  orzeczenia; `artykuł 15 ustęp 1` daje zero). Bez `--akt` łapie ten artykuł w dowolnym akcie.
- `--nieprawomocne` obejmuje też orzeczenia, przy których CBOSA nie podaje prawomocności, a `--prawomocne`
  je pomija. Oba filtry działają tylko w sieci — plik NSA nie ma prawomocności.

### Prawomocność i tryb `--strict`

CBOSA oznacza każde orzeczenie na stronie `/doc/<id>` kursywą **„orzeczenie prawomocne” /
„orzeczenie nieprawomocne”** (w wierszu „Data orzeczenia”); przy części orzeczeń (np. postanowienia
wpadkowe, świeże orzeczenia) pole jest **puste** — CBOSA nic nie twierdzi. Silnik czyta to oznaczenie
i w `orzeczenie` zawsze je pokazuje:

- `Prawomocność: prawomocne` — bez uwag, z jednym wyjątkiem: **orzeczenie WSA, z którym CBOSA wiąże
  wyrok NSA** (`↳ powiązane: … Wyrok NSA`), dostaje UWAGA. CBOSA bywa tu niekonsekwentna: `II SA/Wa 1341/22`
  ma „orzeczenie prawomocne”, choć NSA (`III OSK 3311/23`) uchylił ten wyrok i decyzję, a inne wyroki
  WSA uchylone przez NSA są „nieprawomocne”. Przed cytowaniem sprawdź „Treść wyniku” wyroku NSA.
- `Prawomocność: NIEPRAWOMOCNE` + głośne **UWAGA** na początku wyniku: orzeczenie mogło zostać
  **uchylone lub zmienione w wyższej instancji** (typowo: wyrok WSA uchylony przez NSA). Zanim je
  zacytujesz, skocz do orzeczenia powiązanego (`Sygn. powiązane` / `↳ powiązane`, WSA ↔ NSA) i sprawdź
  jego „Treść wyniku”. Przykład: `I SA/Bk 226/18` (doc 109C7D1883) jest nieprawomocny — NSA w
  `II FSK 2870/18` (doc 8889489BE0) „uchylił zaskarżony wyrok”.
- `Prawomocność: nieznana` + UWAGA — CBOSA nie podaje (puste pole) albo oznaczenia nie znaleziono
  (zmiana układu strony). Nie traktuj tego jak „prawomocne”.

**Lista wyników `szukaj`/`sygnatura` NIE ma tego oznaczenia** (strona wyników CBOSA go nie niesie) —
flaga jest dostępna wyłącznie przez `orzeczenie <doc_id>`. Bledszy kolor pozycji na liście CBOSA oznacza
orzeczenie niekończące postępowania, a nie nieprawomocne (instrukcja CBOSA opisuje to nieściśle;
sprawdzone 27.12.2026). **Plik bazy NSA też nie ma prawomocności** — treść z lokalnej kopii ma zawsze
`Prawomocność: NIEPOTWIERDZONA`, dopóki nie potwierdzi jej strona CBOSA (`--potwierdz`).

`--strict` blokuje wynik (komunikat na stderr + kod 2, nic na stdout także z `--json`), gdy: (1) transport TLS
nie został zweryfikowany, (2) strona orzeczenia nie została rozpoznana / wyszukiwarka nie odpowiedziała
poprawną stroną, (3) orzeczenie jest oznaczone jako **nieprawomocne**, (4) prawomocności na stronie
brak (puste pole / oznaczenie nieznalezione), (5) treść pochodziłaby z lokalnej kopii bez potwierdzenia
prawomocności w CBOSA (`orzeczenie <numer> --strict` samo próbuje ją potwierdzić) albo z pamięci
podręcznej, (6) lista pochodziłaby z samej lokalnej kopii starszej niż 14 dni. Bez `--strict` dostaniesz
w przypadkach 3–6 wynik z ostrzeżeniem. Lista z samej kopii nie starszej niż 14 dni przechodzi także
z `--strict` — z wierszem `Pokrycie: LOKALNA KOPIA` i ostrzeżeniem. `--strict` **nie sprawdza**: czy wyrok NSA jest ostateczny
w sensie wznowienia/skargi nadzwyczajnej, czy przepisy powołane w orzeczeniu nadal obowiązują (→ ELI),
ani prawomocności wyników `szukaj` (brak danych na liście), ani tego, czy NSA uchylił wyrok WSA
oznaczony jako prawomocny (zob. wyjątek wyżej — to tylko UWAGA, nie blokada).

Typowy przepływ: `szukaj` (zawęź `--sad`/`--od`/`--symbol`) → wybierz doc_id → `orzeczenie <doc_id>`
(spójrz na `Prawomocność:`) → w razie potrzeby skacz po sygnaturach powiązanych (WSA ↔ NSA w tej samej
sprawie). Z lokalną kopią: pod pozycją listy stoi `numer` — `orzeczenie <numer>` daje pełną treść bez
sieci, a `orzeczenie <numer> --potwierdz` (albo `orzeczenie <doc_id>`) prawomocność przed zacytowaniem.

## Lokalna kopia bazy NSA

NSA udostępnia całą CBOSA jako plik (`https://baza-orzeczenia.nsa.gov.pl/`, pełny plik co miesiąc).
`baza zbuduj` robi z niego jeden plik na dysku użytkownika: pełną treść 2,36 mln orzeczeń z indeksem do
wyszukiwania. Dzięki temu `szukaj`, `sygnatura` i `orzeczenie` działają także wtedy, gdy wyszukiwarka CBOSA
nie odpowiada, a pełną treść orzeczenia z listy można przeczytać bez kolejnego żądania do sieci.

**Nie buduj kopii bez wyraźnej zgody użytkownika.** To pobranie 9,1 GB i plik 13,4 GB (silnik wymaga
18 GB wolnego miejsca); sama budowa trwa ok. 10 minut, do tego czas pobierania. Zaproponuj ją, gdy CBOSA
jest niedostępna albo użytkownik pracuje z orzecznictwem administracyjnym regularnie — podaj te liczby
i zapytaj. W piaskownicy bez trwałego dysku (Cowork, czat z code execution) kopia nie przetrwa sesji —
tam jej nie proponuj.

**Budowę uruchamiaj w tle, nigdy na pierwszym planie.** `baza zbuduj` z sieci trwa co najmniej kilkanaście
minut (pomiar: 20 minut przy 9–14 MB/s; wolniejsze łącze — dłużej), a z pliku ok. 10 minut. To więcej niż
limit czasu jednego polecenia w narzędziach agentów (w Claude Code najwyżej 10 minut na pierwszym planie).
Polecenie zabite przez limit zostawia budowę przerwaną, a ponowione pobiera archiwum od początku i pomija
tylko wczytane paczki, więc na pierwszym planie budowa może nie skończyć się nigdy. To samo dotyczy
`baza aktualizuj`, gdy NSA wydał nowszy plik.

1. Uruchom polecenie w tle środkami swojego narzędzia (w Claude Code: narzędzie Bash z `run_in_background`).
   Gdy narzędzie nie ma trybu tła:
   `nohup python3 "$CBOSA" baza zbuduj > "${TMPDIR:-/tmp}/cbosa-budowa.log" 2>&1 &`
2. Zaraz po starcie sprawdź `baza stan`. Wiersz `Budowa w toku` znaczy, że proces działa. Powiedz
   użytkownikowi, że budowa trwa w tle, i wróć do jego zadania — do końca budowy zapytania działają tak, jakby
   kopii nie było.
3. Nie uruchamiaj drugiego `baza zbuduj`, żeby sprawdzić postęp: druga budowa kończy się błędem „plik roboczy
   … jest zajęty — trwa już inna budowa kopii”. Postęp i wynik czytaj z `baza stan` — gdy narzędzie zgłosi
   koniec polecenia albo gdy użytkownik zapyta, nie w pętli.
4. Odczyt `baza stan`: pierwszy wiersz `gotowa` — kopia działa, powiedz to użytkownikowi; `Budowa przerwana,
   wczytano ok. N% archiwum` — proces nie żyje, uruchom `baza zbuduj` jeszcze raz, znowu w tle; wiersz `BŁĄD`
   w wyjściu budowy — przekaż użytkownikowi jego treść.
5. Gdy nie możesz zostawić procesu w tle (narzędzie tego nie umie, sesja zaraz się kończy), nie zaczynaj
   budowy. Podaj użytkownikowi gotowe polecenie do jego terminala — `python3 <pełna ścieżka cbosa.py> baza
   zbuduj` — i poproś o znak, gdy zobaczy wiersz `Budowa zakończona`.

- `baza zbuduj [--katalog K] [--plik ARCHIWUM.tgz]` — buduje kopię z serwera NSA; `--plik` z archiwum
  pobranego ręcznie (np. gdy środowisko blokuje serwer plików); `--katalog` wskazuje inny dysk i jest
  zapamiętywany. Przerwaną budowę wznawia to samo polecenie. Kopia w budowie nie jest używana do zapytań.
- `baza stan` — czy kopia jest gotowa, z jakiego dnia, ile zajmuje.
- `baza aktualizuj` — gdy NSA wydał nowszy pełny plik, buduje kopię od nowa, więc także w tle (plików
  przyrostowych ta wersja jeszcze nie obsługuje).
- `baza usun` — usuwa kopię i plik roboczy.

Domyślne miejsce: `~/.prawo-pl-cbosa/baza/` (zmienne `CBOSA_BAZA`, `CBOSA_DANE`).

Gdy CBOSA działa (`Pokrycie: CBOSA … + LOKALNA KOPIA`), lista jest z CBOSA, a pod każdą pozycją stoi, czy
jej pełna treść jest w kopii i czy kopia ma uzasadnienie. Gdy CBOSA zwraca zero, a kopia ma trafienia dla
tych samych kryteriów, silnik pokazuje je z ostrzeżeniem zamiast „zweryfikowanego zera”.

Treść orzeczenia z kopii (`orzeczenie <numer>`) pokazuje **orzeczenia powiązane w obie strony**: orzeczenia
spraw, które wskazuje ta sprawa, spraw, które wskazują na nią, i spraw wskazujących to samo co ona — każde
z numerem do `orzeczenie <numer>`. Plik zapisuje część powiązań tylko przy jednej ze spraw (w próbie 3000
spraw NSA sprawa WSA nie wskazywała z powrotem w 16%). Przy orzeczeniu WSA z powiązanym wyrokiem NSA silnik
dopisuje UWAGA, tak jak dla strony CBOSA. Lista bywa inna niż pole „Sygn. powiązane” na stronie CBOSA (zob.
`references/api.md`).

Ograniczenia kopii — silnik przypomina o nich w wyniku:

1. **Stan na dzień pliku.** Orzeczeń opublikowanych później w kopii nie ma. Powyżej 8 dni każdy wynik ma
   UWAGA o wieku, powyżej 14 dni `--strict` blokuje listę z samej kopii.
2. **Plik jest niepełny.** Ma o 3,0% mniej orzeczeń niż CBOSA (2 363 394 wobec 2 437 064), a orzeczeń NSA
   o 7,1% mniej (pomiar 27.12.2026). 65 330 spraw ma w pliku rekord sprawy bez żadnego orzeczenia; w próbie
   48 takich spraw CBOSA miała orzeczenie w 47. Zero w kopii i „sprawa bez orzeczeń” to więc „nie wiem”
   (kod 2), nigdy „nie ma”.
3. **Świeże orzeczenia są w pliku niepełne.** Orzeczenia z ostatniego miesiąca przed dniem pliku w 74% nie
   mają jeszcze haseł ani powołanych przepisów, a w 77% uzasadnienia; z poprzedniego miesiąca odpowiednio
   w 43% i 51% (w starszych miesiącach ok. 20%). Fraza i filtry `--haslo`, `--akt`, `--przepis`, `--z-uzasadnieniem` ich w kopii nie znajdują; silnik
   dopisuje wtedy UWAGA. Najnowszego orzecznictwa szukaj w CBOSA.
4. **Brak prawomocności.** Plik jej nie zawiera; `--strict` zwraca treść z kopii dopiero po potwierdzeniu
   w CBOSA.
5. **Brak uzasadnienia w 14% orzeczeń**, m.in. w świeżych wyrokach, do których CBOSA dopisuje uzasadnienie
   później. Silnik pisze wtedy „w kopii bez uzasadnienia” i podaje komendę po aktualną treść.
6. **Odmiana wyrazów jest przybliżona.** CBOSA odmienia słowa słownikowo, także w cudzysłowie. Kopia odcina
   końcówki i szuka początku wyrazu (`pozwolenie` → „pozwol…”, `podatku` → „podat…”), a tekst w cudzysłowie
   to te same słowa bezpośrednio po sobie, każde z odmianą; dokładne są tylko słowa do 2 liter, słowa z cyfrą
   i pojedyncze słowo w cudzysłowie. W dwóch próbach (30 i 24 frazy) kopia znalazła 183 ze 183 i 199 z 201
   pozycji pierwszych stron CBOSA obecnych w pliku, ale liczba trafień wynosiła od 0,83 do 2,79 liczby CBOSA
   (mediana 0,97) — kopia częściej podaje za dużo niż za mało. Nie łączy form z przedrostkiem
   (`przedawnienie` nie znajdzie „nieprzedawnionych”) ani form nieregularnych.
7. **Fraza w cudzysłowie jest sprawdzana w 3000 najnowszych orzeczeń** zawierających jej słowa. Gdy jest ich
   więcej, wynik ma UWAGA „liczba trafień jest NIEPEŁNA” z datą, od której sprawdzono, i gotowym `--do` na
   starsze. Zawęź zapytanie (`--sad`, `--od`) albo powtórz je z podanym `--do`.

### Pamięć podręczna

Każde orzeczenie pobrane z CBOSA silnik zapisuje lokalnie (`~/.prawo-pl-cbosa/pamiec.sqlite`, limit
200 MB; wyłącznik `CBOSA_BEZ_PAMIECI=1`). Gdy CBOSA nie odpowiada, `orzeczenie <doc_id>` i `sygnatura`
oddają taki zapis z datą pobrania (`Pokrycie: PAMIĘĆ PODRĘCZNA`). Pamięć nigdy nie odpowiada na `szukaj`
i nie dowodzi, że orzeczenia nie ma; `--strict` jej nie zwraca.

## Zasady (ważne — dlaczego)

1. **To scraping, nie API.** CBOSA nie udostępnia API; wyszukiwarkę i strony orzeczeń silnik parsuje
   z publicznego HTML. Zmiana układu stron może zepsuć parsowanie — gdy wynik wygląda na obcięty/pusty, zajrzyj
   pod podany link „Źródło" i zgłoś problem. **Nie uruchamiaj równolegle wielu zapytań do CBOSA**
   (np. z kilku agentów naraz) — serwer zrywa połączenia przy serii zapytań; wbudowany throttling
   (≥0,5 s) działa tylko w obrębie jednego wywołania. Zapytania wykonuj po kolei.
2. **Rozróżniaj trzy komunikaty — tylko jeden znaczy „awaria".**
   „Brak wyników (zweryfikowane zero)" (kod 1) = CBOSA wyszukało i nic nie ma → **zmień zapytanie**
   (krótsza fraza, bez `--sad`, szerszy zakres dat), nie ponawiaj tego samego.
   **Wyjątek — znak sprawy organu** (numer decyzji, np. `DKN.5131.1.2025`, `ZSPR.421.2.2019`): CBOSA
   anonimizuje numery i dni decyzji („decyzja z dnia [...] marca 2025 r. nr [...]”), więc takie
   zapytanie nic nie znajdzie — nawet gdy numer stoi w treści wyroku (NSA `III OSK 1251/22` cytuje
   „DKN.5130.3114.2020.121220”, a `szukaj "DKN.5130.3114.2020"` daje zero). Silnik NIE pisze wtedy
   „zweryfikowane zero” (kod 2, nie 1), tylko podaje zapytanie
   po organie: `szukaj '"marca 2025" kary' --organ UODO --symbol 647 --sad "WSA Warszawa" --od 2025-03-17`
   (skargi na Prezesa UODO rozpoznaje WSA w Warszawie; gotowe zapytania dla decyzji UODO podaje
   `prawo-pl-uodo decyzja <sygnatura>`).
   „CBOSA odrzuciło zapytanie: …" (kod 2) = błąd parametrów (np. formatu daty) → popraw i ponów.
   „BŁĄD: … strona bez listy wyników" albo „Błąd przy szukaniu orzeczeń" (kod 2) = serwer → ponów
   za chwilę.
   Błąd sieci silnik diagnozuje — **raportuj zgodnie z komunikatem, nie zgaduj**:
   - „blokada środowiska, nie awaria CBOSA" (proxy/zapora piaskownicy, np. „Tunnel connection
     failed: 403 Forbidden") → ponawianie nic nie da; zgłoś blokadę środowiska;
   - „brak sieci w tym środowisku" (DNS, połączenie odrzucone) → problem łączności, nie CBOSA;
   - „awaria po stronie serwera CBOSA" (połączenie zrywane zaraz po nawiązaniu albo HTTP 5xx mimo
     ~26 s ponawiania) → ponów za kilka–kilkanaście minut;
   - „przekroczony czas oczekiwania" → wolny serwer albo niestabilne łącze; ponów za kilka minut.
   **Gdy helper zgłasza błąd, NIE obchodź go własnym pobieraniem stron (WebFetch/curl)** —
   raportuj: „CBOSA niedostępne (sprawdzono o GG:MM)” albo „blokada środowiska”, zgodnie
   z komunikatem helpera (podaje godzinę sprawdzenia). To nie jest błąd skilla.
   **Gdy jest lokalna kopia**, awaria CBOSA nie kończy `szukaj` ani `sygnatura` błędem: dostajesz wynik
   z kopii z wierszem `Pokrycie: LOKALNA KOPIA` — stosuj zasady z sekcji „Skąd pochodzi wynik”. Gdy kopii
   nie ma, komunikat błędu podaje, jak ją zbudować; zapytaj użytkownika, nie buduj jej sam.
3. **Baza ma charakter informacyjno-edukacyjny** (nie jest urzędowym publikatorem, orzeczenia są
   zanonimizowane). Zawsze podawaj **sygnaturę + sąd + datę** (np. „wyrok NSA z 10.02.2021,
   II FSK 2870/18"); do dosłownego cytatu w piśmie podaj też link do strony orzeczenia.
4. **Dwuinstancyjność:** sprawy WSA i NSA łącz przez pole „Sygn. powiązane" (skarga kasacyjna od
   wyroku WSA → wyrok NSA). Sygnatury: NSA np. `II FSK 2870/18`, WSA np. `I SA/Bk 226/18`.
   Wyrok WSA oznaczony `NIEPRAWOMOCNE` może już nie obowiązywać — najpierw sprawdź wyrok NSA.
5. **Nie myl orzeczenia z przepisem.** Brzmienie i aktualność powołanych przepisów potwierdź w ELI
   (skill prawo-pl-eli) — orzeczenie mogło zapaść na starszym stanie prawnym.
6. **Okno serwisowe:** CBOSA ma codzienną krótką przerwę ok. 21:00 — błędy o tej porze są normalne.
7. **Błąd certyfikatu TLS nie obniża zabezpieczeń automatycznie.** Domyślnie daje `UNKNOWN`.
   Jeżeli operator świadomie akceptuje ryzyko, może dla jednego uruchomienia ustawić
   `CBOSA_INSECURE_TLS=1`. Wynik JSON ma wtedy `transport_tls_verified: false`, a wynik tekstowy
   ostrzeżenie przy treści. Takiej treści nie cytuj bez sprawdzenia w innym źródle.
8. Szczegóły kontraktu HTML (pola formularza, struktura stron): `references/api.md`.

## Czego ten skill NIE obejmuje

- **treści przepisów** (ustawy/kodeksy → skill **prawo-pl-eli**),
- **orzecznictwa SN, TK, sądów powszechnych i KIO** (→ skill **prawo-pl-saos**),
- **prawa UE i orzecznictwa TSUE** (→ skill **prawo-eu-eurlex**),
- **decyzji Prezesa UODO** (→ skill **prawo-pl-uodo**; tu są tylko WYROKI ze skarg na nie),
- pism stron, akt sprawy (dostępne tylko dla stron postępowania w portalach sądów).
Jeśli zagadnienie wymaga tych źródeł — powiedz to wprost, nie udawaj, że CBOSA je pokryje.

## Przykładowy przepływ

Pytanie: „jak NSA podchodzi do odpowiedzialności członka zarządu za zaległości podatkowe spółki
(art. 116 Ordynacji podatkowej)?"
1. (opcjonalnie) ELI: `tekst <t.j. Ordynacji> --fragment "art. 116"` → brzmienie przepisu
   (skill prawo-pl-eli).
2. `szukaj "odpowiedzialność członka zarządu" --sad NSA --od 2024-01-01 --symbol 6116`
   → lista wyroków NSA z sygnaturami i doc_id.
3. `orzeczenie <doc_id> --fragment "art. 116"` → wycinki uzasadnienia wokół przepisu
   + powołane przepisy + sygnatury powiązane (wyrok WSA I instancji).
4. W odpowiedzi: zacytuj tezę, podaj sygnaturę + sąd + datę + link, zaznacz „baza CBOSA
   (informacyjna) — do dosłownego cytatu zweryfikuj na stronie orzeczenia".
