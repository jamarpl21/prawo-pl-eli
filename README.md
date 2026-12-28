# gibek-skills: prawo polskie i unijne + orzecznictwo + interpretacje podatkowe (9 skilli)

[![CI](https://github.com/jamarpl21/prawo-pl-eli/actions/workflows/release.yml/badge.svg)](https://github.com/jamarpl21/prawo-pl-eli/actions/workflows/release.yml)
[![Release](https://img.shields.io/github/v/release/jamarpl21/prawo-pl-eli)](https://github.com/jamarpl21/prawo-pl-eli/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Kontakt: [Krzysztof Gibek na LinkedIn](https://www.linkedin.com/in/kgibek/).

Zmiany w kolejnych wydaniach: [CHANGELOG.md](CHANGELOG.md).

**Prawo polskie i unijne oraz orzecznictwo z OFICJALNYCH źródeł — zamiast cytowania z pamięci.**
*Cross-tool agent skills (Claude Code + OpenAI Codex): Polish primary law (Sejm ELI API), local law
(voivodeship journals), EU law (CELLAR/EUR-Lex), Polish case-law (SAOS), administrative courts
case-law (CBOSA), primary common-court judgments (MS), Polish DPA decisions (UODO), Polish tax rulings (EUREKA, Ministry of Finance) and the public contracts register of Polish public
finance sector entities (Centralny Rejestr Umów).*

**Modele.** Skille są optymalizowane i testowane pod modele **Claude Fable 5.1** i **Claude Opus 5.5** — przy wydaniu 2.2.0
oba przeszły ten sam zestaw 10 zadań z pułapkami (brzmienie przyszłe, sprostowania, nieważność aktu, brak treści u źródła,
kolizje sygnatur, blokada sieci) z wynikiem 10/10: [docs/test-modeli-2026-10.md](docs/test-modeli-2026-10.md). Działają też
z innymi agentami (OpenAI Codex), ale tam nie są w ten sposób testowane.

Repo zawiera dziewięć bliźniaczych pluginów/skilli (wspólny marketplace `gibek-skills`, wersjonowane razem):

| Plugin / skill | Źródło | Zakres |
|---|---|---|
| **prawo-pl-eli** | [API ELI Sejmu](https://api.sejm.gov.pl/eli) | prawo polskie: Dz.U./M.P., teksty jednolite, kodeksy |
| **prawo-pl-edzienniki** | API ELI 16 dzienników wojewódzkich (np. [edzienniki.duw.pl](https://edzienniki.duw.pl)) | prawo miejscowe: uchwały gmin/powiatów/sejmików, akty wojewody |
| **prawo-eu-eurlex** | [CELLAR/EUR-Lex](https://publications.europa.eu/webapi/rdf/sparql) | prawo UE: rozporządzenia, dyrektywy, wersje skonsolidowane (CELEX) |
| **prawo-pl-saos** | [API SAOS](https://www.saos.org.pl/api) | polskie orzecznictwo: SN, TK, sądy powszechne, KIO |
| **prawo-pl-orzeczenia-ms** | [Portal Orzeczeń MS](https://orzeczenia.ms.gov.pl) (HTML/RSS) | orzeczenia SA/SO/SR u źródła, metryka, pełna treść, PDF i RSS |
| **prawo-pl-cbosa** | [CBOSA](https://orzeczenia.nsa.gov.pl) (brak API — scraping) i urzędowy plik bazy NSA (opcjonalna lokalna kopia) | orzecznictwo sądów administracyjnych: NSA + 16 WSA |
| **prawo-pl-uodo** | [API Portalu Orzeczeń UODO](https://orzeczenia.uodo.gov.pl/api-doc/) | decyzje Prezesa UODO (RODO): kary, upomnienia, nakazy |
| **prawo-pl-eureka** | [EUREKA Ministerstwa Finansów](https://eureka.mf.gov.pl) (API strony, bez dokumentacji MF) | interpretacje podatkowe (indywidualne, ogólne, JST, zmiany), objaśnienia podatkowe, WIS, WIA |
| **prawo-pl-rejestr-umow** | [API Centralnego Rejestru Umów](https://rejestrumow.gov.pl) | umowy jednostek sektora finansów publicznych (JSFP) od 1.07.2026 |

## prawo-pl-eli

Cytowanie polskich przepisów „z głowy" jest zawodne: ustawy są nowelizowane, sygnatury się mylą, a model
potrafi podać brzmienie sprzed kilku zmian. Ten skill sięga do **źródła pierwotnego** — oficjalnego
[API ELI Sejmu](https://api.sejm.gov.pl/eli) (Dziennik Ustaw i Monitor Polski) — i pozwala:

- wyszukać akt po tytule / typie / roku / haśle przedmiotowym,
- pobrać metadane (w tym **datę wejścia w życie**), pełny tekst i **TEKST JEDNOLITY**,
- wyciąć **pojedynczy artykuł** (`tekst --fragment "art. 299"`) — pod cytat w umowie lub piśmie procesowym,
- sprawdzić **nowelizacje**, podstawę prawną i czy akt **nadal obowiązuje** (narzędzie samo ostrzega
  przed cytowaniem nieaktualnej wersji, przed aktem, który jeszcze nie wszedł w życie, i przed
  przepisami w brzmieniu przyszłym — „PRZEPISY, KTÓRE JESZCZE NIE OBOWIĄZUJĄ”),
- zacytować przepis z poprawną sygnaturą `Dz.U.`/`M.P.` i identyfikatorem ELI (`meta` podaje urzędową
  formę cytatu, np. „Dz. U. z 2001 r. Nr 112, poz. 1198”).

Teksty bez HTML czyta z plików PDF w API ELI: kodeksy z nieurzędowego tekstu ujednoliconego Kancelarii Sejmu
(notki z marginesu osobno, nie w treści przepisu), akty Dz.U. i M.P. z lat 2000–2011 łam po łamie
oraz zeszyty z lat 1990–1999, których warstwa tekstowa to OCR — liczby, daty i kwoty z tych lat
sprawdź w PDF (narzędzie o tym ostrzega). Od 2.6.0 `tekst` wypisuje też „UWAGA: … miejsca odczytane z PDF
niepewnie” ze stroną PDF i artykułem: przypis bez treści albo bez odsyłacza, przypis wklejony w przepis,
tabela z przemieszanymi komórkami, strona z ukrytą warstwą tekstu, strona ze znakiem wodnym, którego nie
dało się wyłączyć z odczytu (akty ogłoszone 2012–2016), luka w numeracji paragrafów skanu.
Tabel narzędzie nie naprawia — dane z tabel zawsze sprawdź w PDF.

Pomyślany jako wsparcie pracy nad **umowami i pismami procesowymi** (tworzenie i analiza) — wszędzie tam,
gdzie trzeba odwołać się do przepisów i procedur prawa polskiego.

## prawo-pl-edzienniki

Ten sam wzorzec dla **prawa miejscowego**: uchwały rad gmin/powiatów/sejmików (podatki i opłaty
lokalne, plany miejscowe MPZP, statuty, organizacja szkół), rozporządzenia i zarządzenia wojewody.
Tych aktów nie ma w Dz.U./M.P. — publikuje je 16 **wojewódzkich dzienników urzędowych**, każdy
z własnym API zgodnym z ELI. Silnik `edzienniki.py` zna tabelę hostów i pozwala:

- listować dzienniki i roczniki: `dzienniki --woj DS`,
- szukać aktów po tytule (nazwa gminy, przedmiot uchwały): `szukaj --woj DS "planu zagospodarowania" --rok 2026`
  (API dzienników ignoruje filtry serwerowe — silnik pobiera rocznik i filtruje lokalnie; fraza musi
  pasować do odmiany w tytule),
- pobrać metadane i treść: `akt DS 2026 3299`, `tekst DS 2026 3299 --fragment "§ 2"`, `--pdf plan.pdf`,
- zobaczyć **stwierdzoną nieważność** (także częściową, z unieważnioną jednostką), sprostowania,
  uchylenia i zmiany aktu oraz urzędową formę cytatu („Dz. Urz. Woj. Dolnośląskiego z 2026 r. poz. 584”).

## prawo-eu-eurlex

Ten sam wzorzec dla **prawa Unii Europejskiej**: silnik `eurlex.py` odpytuje **CELLAR** — wspólne
repozytorium Urzędu Publikacji UE zasilające EUR-Lex (SPARQL + REST, bez rejestracji i klucza) — i pozwala:

- wyszukać akt po polskim (lub innym) tytule: `szukaj "sztucznej inteligencji" --typ REG`,
- pobrać metadane z **datami wejścia w życie i stosowania** (`meta 32016R0679` — RODO pokaże obie!),
- znaleźć **WERSJE SKONSOLIDOWANE** (odpowiednik tekstu jednolitego): `skonsolidowany 32006L0112`,
- wyciąć **pojedynczy artykuł po polsku** (lub w 23 innych językach):
  `tekst 02016R0679-20160504 --fragment "art. 28"`, `--pdf` zapisuje urzędowy PDF,
- sprawdzić **nowelizacje, sprostowania i podstawę traktatową**: `odniesienia 32016R0679`.

`tekst` aktu bazowego wymienia sprostowania w danym języku i ostrzega, gdy wycięty artykuł ma brzmienie
sprzed sprostowania (np. RODO art. 4). `tekst` i `--pdf` działają dla starszych aktów (dyrektywa
95/46/WE, e-Privacy 2002/58/WE), a akty dostępne w danym języku tylko w PDF są czytane z urzędowego
PDF przez `pdftotext`.

Identyfikatorem jest numer **CELEX** (`32016R0679`), akceptowana też forma ELI (`reg/2016/679`).
Skille odsyłają do siebie nawzajem: dyrektywa UE → transpozycja → polska ustawa (prawo-pl-eli);
polski przepis wdrażający → akt źródłowy UE (prawo-eu-eurlex).

## prawo-pl-saos

Trzeci skill domyka komplet: **orzecznictwo** (judykatura). Silnik `saos.py` odpytuje publiczne
[API SAOS](https://www.saos.org.pl/api) (System Analizy Orzeczeń Sądowych) — agregat orzeczeń jawnych:
**SN, TK, sądy powszechne (SA/SO/SR), KIO** — i pozwala:

- znaleźć orzeczenia po frazie, **sygnaturze**, sądzie, sędzim, **powołanym przepisie** i dacie:
  `szukaj "odpowiedzialność członka zarządu" --przepis "Kodeks spółek handlowych" --sad SN`,
- pobrać **pełne orzeczenie** po ID: teza/uzasadnienie, **powołane przepisy** i **powołane orzeczenia**
  (z ID do dalszego skoku po linii orzeczniczej): `orzeczenie 76341`,
- odszukać wyrok po numerze sprawy: `sygnatura III CSK 203/09` (z nazwą sądu i wydziałem przy każdym
  trafieniu i ostrzeżeniem, gdy ta sama sygnatura dotyczy różnych spraw w różnych sądach),
- wyciąć fragment długiego uzasadnienia wokół frazy: `orzeczenie 76341 --fragment "rękojmia"`.

Przy dokumencie typu „uzasadnienie” data w SAOS bywa datą uzasadnienia albo datą wyroku (na 22 sprawdzonych:
12 i 6, 4 nie do ustalenia). Silnik rozstrzyga to datą dokumentu z identyfikatora portalu MS i nagłówkiem
treści, a gdy się nie da, pisze „data uzasadnienia albo wyroku” — terminów od niej nie licz.
`--haslo` działa tylko dla sądów powszechnych (SN, TK i KIO nie mają w SAOS haseł); hasło spoza słownika
SAOS kończy się błędem z podobnymi hasłami, a nie „brakiem wyników”.

Podział ról: **treść przepisu → prawo-pl-eli (ELI)**, **jak sądy go stosują → prawo-pl-saos (SAOS)**.
Most między nimi: ustal akt w ELI, potem `szukaj --przepis "<akt>"` w SAOS. **Uwaga:** SAOS to baza
**wtórna** (agregat) — sądy administracyjne (NSA/WSA) są w niej praktycznie nieobecne (dla nich:
**prawo-pl-cbosa** niżej), a do dosłownego cytatu warto zajrzeć do portalu sądu.

## prawo-pl-orzeczenia-ms

Bezpośredni dostęp do **Portalu Orzeczeń Sądów Powszechnych MS**: wybrane orzeczenia
SA/SO/SR, także publikacje nieobecne jeszcze w SAOS. Helper `orzeczenia_ms.py` obsługuje
`szukaj`, `sygnatura`, `metryka`, `orzeczenie`, `przepisy`, `pdf` i `rss`.

```bash
python3 plugins/prawo-pl-orzeczenia-ms/skills/prawo-pl-orzeczenia-ms/scripts/orzeczenia_ms.py sygnatura I ACa 1410/23 --json
python3 plugins/prawo-pl-orzeczenia-ms/skills/prawo-pl-orzeczenia-ms/scripts/orzeczenia_ms.py rss --limit 5
```

Wymaga tylko standardowej biblioteki Pythona; dostęp HTTPS z przetestowanym User-Agentem
`curl/8.7.1` działał 20.09.2026 bez przeglądarki. F5/TSPD nadal może odmówić dostępu;
taka odpowiedź to błąd, nie zero trafień. Metryka rozdziela datę wyroku i publikacji.
Brak oznaczenia prawomocności to `null`; `--strict` blokuje wtedy pobranie dokumentu.
RSS to ograniczone okno publikacji, nie kompletne archiwum.

**Stan źródła (sprawdzone 13.11.2026):** portal wydaje treść orzeczeń, także tych opublikowanych
podczas awarii z przełomu września i października 2026 (59 z 59 sprawdzonych dokumentów ma treść).
SAOS zaimportował orzeczenia z tamtego okresu bez tekstu — `saos.py` podaje wtedy gotową komendę
do portalu MS. Gdy portal zwróci dla treści stronę „Błąd danych”, silnik kończy się kodem 2;
treści nie wolno odtwarzać z fragmentu wyszukiwarki.

**Stronicowanie:** portal nie ma stabilnej kolejności pozycji o równym kluczu sortowania, więc
przy wynikach dłuższych niż jedna strona (10 pozycji) kolejne strony mogą powtarzać i gubić
pozycje — przy każdym `--sort`, także `data`. Pełną listę (statystyka, przegląd orzeczeń sądu
z danego okresu) zwraca opcja `--wszystkie`: łączy strony po `id`, sprawdza komplet i ma limit
200 trafień na zapytanie oraz 60 zapytań na wywołanie (po 3 rundach z rzędu bez nowej pozycji kończy się
błędem, a nie niepełną listą; stronę przerwaną błędem sieci ponawia raz); bez niej silnik ostrzega
o tym w `uwagi`. Szczegóły i filtry:
[SKILL.md](plugins/prawo-pl-orzeczenia-ms/skills/prawo-pl-orzeczenia-ms/SKILL.md).

## prawo-pl-cbosa

Czwarty skill wypełnia największą lukę: **orzecznictwo sądów administracyjnych** (NSA + 16 WSA) —
podatki, skargi na decyzje organów, interpretacje, k.p.a., prawo budowlane. Źródłem jest **CBOSA**
([orzeczenia.nsa.gov.pl](https://orzeczenia.nsa.gov.pl), ~2,4 mln orzeczeń od 2004 r.). CBOSA **nie ma
oficjalnego API**, więc silnik `cbosa.py` czyta publiczne strony HTML (read-only, z throttlingiem
≥0,5 s; błąd certyfikatu TLS daje wynik nieustalony — bez weryfikacji tylko po jawnym
`CBOSA_INSECURE_TLS=1`) — i pozwala:

- szukać po frazie, **sygnaturze**, sądzie, **symbolu sprawy**, rodzaju skarżonego organu
  (`--organ UODO`), sędzim i dacie: `szukaj "odpowiedzialność członków zarządu" --sad NSA --od 2024-01-01`,
- pobrać **pełne orzeczenie** (sentencja + uzasadnienie + powołane przepisy): `orzeczenie 8889489BE0`,
- skakać między instancjami po **sygnaturach powiązanych** (WSA ↔ NSA tej samej sprawy),
- wyciąć fragment długiego uzasadnienia: `orzeczenie <doc_id> --fragment "art. 116"`,
- odszukać orzeczenie po **sygnaturze** — z ostrzeżeniem, gdy CBOSA dopasuje kilka różnych spraw
  (`sygnatura SA/Wa 1/20` bez numeru wydziału to 8 spraw z wydziałów I–VIII WSA w Warszawie),
- zawęzić wyszukiwanie po **haśle tematycznym, powołanym akcie i przepisie**, prawomocności i tym, czy
  orzeczenie ma uzasadnienie: `szukaj --akt "podatek od towarów i usług" --przepis "art. 86 ust. 1" --od 2026`.

**Lokalna kopia bazy (od 2.8.0).** Wyszukiwarka CBOSA bywa niedostępna, a od 23.12.2026 NSA udostępnia całą
bazę jako plik do pobrania. `baza zbuduj` robi z niego jeden plik na dysku (pobranie 9,1 GB, plik 13,4 GB,
budowa ok. 10 minut plus czas pobierania) z pełną treścią 2,36 mln orzeczeń i indeksem do wyszukiwania.
Kopia jest opcjonalna i nigdy nie powstaje bez polecenia użytkownika. Zasada działania:

- gdy CBOSA odpowiada, lista wyników zawsze pochodzi z CBOSA; kopia dopisuje przy każdej pozycji, czy jej
  pełną treść można przeczytać bez sieci (`orzeczenie <numer>`), i podaje drugą liczbę trafień;
- gdy CBOSA nie odpowiada, `szukaj`, `sygnatura` i `orzeczenie` oddają wynik z kopii — z datą stanu
  i ostrzeżeniem, że lista może być niepełna; treść orzeczenia z kopii pokazuje orzeczenia powiązane
  w obie strony (WSA ↔ NSA), także wtedy, gdy plik zapisał powiązanie tylko przy jednej ze spraw;
- każdy wynik zaczyna się wierszem `Pokrycie:` (w JSON pole `pokrycie`: `cbosa`, `cbosa+kopia`, `kopia`,
  `pamiec`), a „nie ma orzeczenia” (kod 1) pada tylko po zerze potwierdzonym przez CBOSA — zero w kopii to
  kod 2;
- plik NSA nie ma prawomocności, więc treść z kopii jest oznaczona „prawomocność NIEPOTWIERDZONA”, dopóki
  `orzeczenie <numer> --potwierdz` nie pobierze strony CBOSA; `--strict` bez potwierdzenia blokuje.

Plik NSA jest niepełny: ma o 3,0% mniej orzeczeń niż wyszukiwarka CBOSA (2 363 394 wobec 2 437 064; orzeczeń
NSA o 7,1% mniej — pomiar 27.12.2026), a orzeczenia z ostatnich dwóch miesięcy przed dniem pliku w większości
nie mają jeszcze uzasadnienia, haseł ani powołanych przepisów. Odmianę wyrazów kopia tylko przybliża: w dwóch
próbach (30 i 24 frazy) znalazła 183 ze 183 i 199 z 201 pozycji pierwszych stron CBOSA obecnych w pliku, ale
liczba trafień wynosiła od 0,83 do 2,79 liczby CBOSA. Dlatego wynik z samej kopii nigdy nie jest
dowodem, że orzeczenia nie ma. Orzeczenia pobrane z CBOSA silnik zapisuje też w małej pamięci podręcznej
(limit 200 MB), z której przy awarii odda orzeczenie o znanym `doc_id` albo sygnaturze — nigdy wynik
wyszukiwania.

### Budowa lokalnej kopii bazy NSA

`baza zbuduj` to polecenie silnika `cbosa.py`, a nie tekst do wpisania w rozmowie z agentem. Kopię możesz
zbudować na dwa sposoby. W obu trafia do `~/.prawo-pl-cbosa/baza/` i zainstalowany plugin znajduje ją tam
sam, bez żadnych ustawień.

Zanim zaczniesz, sprawdź trzy rzeczy:

- na dysku jest 18 GB wolnego miejsca (pobranie 9,1 GB, gotowy plik 13,4 GB),
- masz `python3` i dostęp do hosta `baza-orzeczenia.nsa.gov.pl`,
- nie pracujesz w piaskownicy (Cowork, czat z code execution) — tam kopia nie przetrwa sesji.

**Sposób 1: terminal (zalecany).** Pobieranie trwa od kilkunastu minut wzwyż, a terminal pokazuje postęp
i nie przerywa długiego polecenia.

1. Ustaw zmienną `C` na ścieżkę silnika `cbosa.py` w wersji 2.8.1. Wybierz jeden wariant:

   - **Plugin zainstalowany w Claude Code.** Silnik jest już na dysku, w katalogu pluginów Claude Code, więc
     nic nie pobierasz:

     ```bash
     C=~/.claude/plugins/cache/gibek-skills/prawo-pl-cbosa
     C=$C/2.8.1/skills/prawo-pl-cbosa/scripts/cbosa.py
     ```

   - **Sklonowane repo.** W głównym katalogu repo:

     ```bash
     C=plugins/prawo-pl-cbosa/skills/prawo-pl-cbosa/scripts/cbosa.py
     ```

   - **Inne narzędzie albo brak pliku.** Pobierz ten sam plik z tagu wydania do bieżącego katalogu. Adres
     jest podzielony na krótkie wiersze, bo wiersz dłuższy niż okno terminala łamie się przy kopiowaniu,
     a ucięty adres daje błąd 404:

     ```bash
     R=https://raw.githubusercontent.com/jamarpl21
     R=$R/prawo-pl-eli/v2.8.1/plugins/prawo-pl-cbosa
     curl -fsSLO $R/skills/prawo-pl-cbosa/scripts/cbosa.py
     C=cbosa.py
     ```

   Sprawdź, że silnik odpowiada:

   ```bash
   python3 "$C" --version
   ```

   Polecenie ma wypisać `cbosa.py 2.8.1`. Jeśli zgłasza brak pliku, użyj wariantu z pobraniem. Kolejne kroki
   wykonaj w tym samym oknie terminala, bo zmienna `C` istnieje tylko w nim.

2. Zbuduj kopię:

   ```bash
   python3 "$C" baza zbuduj
   ```

   Silnik drukuje postęp (procent, pobrane GB, szacowany czas) i kończy wierszem `Budowa zakończona w …`.
   Żeby kopia leżała na innym dysku, dodaj `--katalog KATALOG`, gdzie `KATALOG` to ścieżka katalogu na tym
   dysku; silnik zapamiętuje ten wybór.

3. Sprawdź wynik:

   ```bash
   python3 "$C" baza stan
   ```

   Pierwszy wiersz ma brzmieć `Lokalna kopia bazy NSA: gotowa, stan na RRRR-MM-DD`. Jeśli budowa została
   przerwana, powtórz krok 2: silnik pobiera archiwum od początku, ale pomija paczki już wczytane. Dopóki
   budowa nie jest skończona, zapytania działają tak, jakby kopii nie było.

**Sposób 2: rozmowa z agentem.** Napisz zwykłym zdaniem, czego chcesz, na przykład:

> Zbuduj lokalną kopię bazy NSA dla skilla CBOSA.

Agent uruchamia silnik z zainstalowanego pluginu (`cbosa.py baza zbuduj`), a skill każe mu najpierw podać
rozmiar pobrania i zapytać o zgodę. Od 2.8.1 skill każe też uruchomić budowę w tle, bo jedno polecenie
agenta ma limit czasu (w Claude Code najwyżej 10 minut na pierwszym planie), a pobieranie trwa dłużej. Agent
zgłasza start budowy i wraca do pracy; o jej stan zapytaj go w dowolnej chwili (sprawdza `baza stan`). Jeśli
narzędzie agenta nie umie zostawić procesu w tle, agent poda polecenie do wklejenia w terminalu.

Po zbudowaniu kopii te same dwa sposoby służą do pozostałych poleceń:

- `baza aktualizuj` — buduje kopię od nowa, gdy NSA wyda nowszy plik pełny (zapowiedziany raz w miesiącu).
  Kopia starsza niż 8 dni dostaje ostrzeżenie w każdym wyniku, a przy starszej niż 14 dni `--strict` blokuje
  listę wyników z samej kopii.
- `baza stan` — pokazuje, czy kopia jest gotowa, z jakiego dnia i ile zajmuje.
- `baza usun` — usuwa kopię z dysku.

## prawo-pl-uodo

Piąty skill: **decyzje Prezesa UODO** (kary za naruszenia RODO, upomnienia, nakazy) z **oficjalnego
API** Portalu Orzeczeń UODO ([orzeczenia.uodo.gov.pl](https://orzeczenia.uodo.gov.pl), od 2025 r.,
bez klucza). Silnik `uodo.py` pozwala:

- przeglądać najnowsze decyzje: `najnowsze --limit 10`,
- szukać pełnotekstowo (regex, bez rozróżniania wielkości liter): `szukaj "biometr"`,
  po tytule i dacie publikacji: `szukaj --tytul "kara" --od 2026-01-01`. API rozumie wyrażenia regularne
  inaczej niż Python (`\b`, `\S`, `^`/`$` w treści dawały fałszywe zero albo odwrócony wynik) — silnik
  zamienia je na postać rozumianą przez API i pisze, co wysłał,
- pobrać **pełną treść decyzji** po sygnaturze: `decyzja DKN.5131.9.2025 --fragment "art. 6"`.

Przy decyzji nieprawomocnej `decyzja` podaje gotowe zapytania CBOSA, które znajdują wyrok sądu
administracyjnego w tej sprawie (CBOSA anonimizuje numery decyzji, więc wyszukiwanie po samym numerze
daje zero).

Komplet RODO: treść rozporządzenia → **prawo-eu-eurlex**, decyzje organu → **prawo-pl-uodo**,
sądowa kontrola decyzji (WSA/NSA) → **prawo-pl-cbosa**.

## prawo-pl-eureka

**Interpretacje podatkowe** z bazy **EUREKA** Ministerstwa Finansów ([eureka.mf.gov.pl](https://eureka.mf.gov.pl),
ponad 527 tys. interpretacji indywidualnych i ogólnych od 2007 r., bez klucza): interpretacje indywidualne Dyrektora KIS,
interpretacje ogólne, zmiany interpretacji przez Szefa KAS, interpretacje JST, objaśnienia podatkowe, WIS i WIA.
MF nie publikuje dokumentacji API — silnik korzysta z tego samego backendu co strona EUREKA i sprawdza kształt
każdej odpowiedzi. Silnik `eureka.py` pozwala:

- szukać pełnotekstowo (z odmianą polskich słów), po kategorii, dacie wydania i sygnaturze:
  `szukaj "waluta wirtualna koszty" --kategoria indywidualna --od 2024-01-01`,
- odszukać dokument po sygnaturze: `sygnatura 0115-KDIT1.4011.700.2026.1.MR`,
- pobrać **pełną treść** z blokiem **„Stan”**: `tresc 718641 --fragment "art. 22"`, `tresc 718641 --pdf plik.pdf`.

Status „Aktualna” w EUREKA nie oznacza, że interpretacja się ostała: interpretacja uchylona wyrokiem WSA bywa
nadal „Aktualna”, a o uchyleniu mówi tylko komentarz BIP. `tresc` pokazuje komentarze, sygnaturę wyroku
(z gotowym zapytaniem do **prawo-pl-cbosa**) i dokumenty zmieniające w obie strony, a `--strict` blokuje
informację uchyloną, zmienioną, wygaszoną, nieaktualną albo bez statusu.

Komplet podatkowy: treść przepisu → **prawo-pl-eli**, praktyka organu → **prawo-pl-eureka**,
wyroki ze skarg na interpretacje → **prawo-pl-cbosa**, uchwały podatkowe gmin → **prawo-pl-edzienniki**.

## prawo-pl-rejestr-umow

Szósty skill wychodzi poza przepisy i orzecznictwo — do **praktyki wydatkowej sektora publicznego**:
**Centralny Rejestr Umów JSFP** ([rejestrumow.gov.pl](https://rejestrumow.gov.pl), jawny rejestr
z art. 34a ustawy o finansach publicznych, uruchomiony 1.07.2026, publiczne API bez klucza).
Umowy zawierane przez urzędy, gminy, szpitale, uczelnie czy sądy — z danymi stron (NIP/REGON,
adresy), przedmiotem, wartością i zmianami. Silnik `rejestrumow.py` pozwala:

- przeglądać najnowsze umowy: `najnowsze --limit 10`,
- szukać po przedmiocie, stronach i lokalizacji: `szukaj "remont drogi" --woj dolnośląskie --sort priceDesc`,
  `szukaj --jsfp "urząd gminy" --wartosc-od 100000`, `szukaj --wykonawca-nip <NIP>`,
- pobrać **pełne szczegóły umowy** (strony z adresami, wartość słownie, aneksy, wyłączenia
  jawności): `umowa <idUmowy>`.

Rejestr pokazuje **zawarte umowy** (nie przetargi — te są w BZP/TED) i obejmuje wyłącznie umowy
od 1.07.2026; podstawa prawna (art. 34a–34b u.f.p.) → **prawo-pl-eli**. Rejestr nie podaje waluty
ani tego, czy kwota jest netto czy brutto — silnik pokazuje kwotę bez „zł” (interfejs rejestru dopisuje
„zł” przy każdej kwocie, także przy wykonawcy zagranicznym). Rejestr ma jedną kwotę na umowę: po aneksie
bywa zaktualizowana albo nie, a status „Aktywna” zdarza się przy umowie rozwiązanej — `umowa` o tym ostrzega.

Wszystkie skille są w otwartym standardzie **[Agent Skills](https://agentskills.io)** (`SKILL.md`), więc działają w
**Claude Code** i **OpenAI Codex**. Silniki (`scripts/eli.py`, `scripts/edzienniki.py`, `scripts/eurlex.py`,
`scripts/saos.py`, `scripts/cbosa.py`, `scripts/uodo.py`, `scripts/rejestrumow.py`, `scripts/orzeczenia_ms.py`) to czysty Python
(tylko stdlib), wszystko **read-only**.

## Wymagania

- Python 3.8+ (tylko stdlib; brak `pip install`)
- **zalecane: `pdftotext` (poppler)** — `brew install poppler` / `apt install poppler-utils`. Od 2.0 silniki
  ELI i e-dzienników czytają treść aktu z **urzędowego PDF**, gdy API nie ma HTML (k.c. Dz.U. 2026 poz. 795,
  Konstytucja, akty Dz.U. i M.P. z lat 1990–2011) albo gdy HTML jest tylko pierwszą stroną (wszystkie
  dzienniki wojewódzkie); EUR-Lex czyta przez niego akty dostępne w danym języku tylko w PDF. Bez
  pdftotext silnik sięga po tekst zastępczy z głośnym ostrzeżeniem albo odsyła do `--pdf`, a `--strict`
  takiego wyniku nie przepuszcza.
- dostęp do internetu (`api.sejm.gov.pl`, hosty e-dzienników wojewódzkich, `publications.europa.eu`,
  `www.saos.org.pl`, `orzeczenia.ms.gov.pl`, `orzeczenia.nsa.gov.pl`, `orzeczenia.uodo.gov.pl`, `eureka.mf.gov.pl`, `rejestrumow.gov.pl`;
  dla lokalnej kopii bazy NSA dodatkowo `baza-orzeczenia.nsa.gov.pl` i 18 GB wolnego miejsca na dysku)

## Instalacja

### Claude Code

```
/plugin marketplace add jamarpl21/prawo-pl-eli
/plugin install prawo-pl-eli@gibek-skills
/plugin install prawo-pl-edzienniki@gibek-skills
/plugin install prawo-eu-eurlex@gibek-skills
/plugin install prawo-pl-saos@gibek-skills
/plugin install prawo-pl-orzeczenia-ms@gibek-skills
/plugin install prawo-pl-cbosa@gibek-skills
/plugin install prawo-pl-uodo@gibek-skills
/plugin install prawo-pl-eureka@gibek-skills
/plugin install prawo-pl-rejestr-umow@gibek-skills
```

Aktualizacje: `/plugin marketplace update`.

### Claude Desktop (aplikacja)

Bez terminala — przez URL w ustawieniach aplikacji:

1. **Settings → Capabilities** → włącz **Code execution** (wymagane przez skille).
2. **Settings → Customize → Plugins → + Add plugin** → wklej `jamarpl21/prawo-pl-eli` → **Sync**.
3. Kliknij **Install** przy wybranych skillach; włącz auto-aktualizacje marketplace'u.

Wizualna instrukcja krok po kroku (z makietami UI, obejmuje też aplikację ChatGPT Desktop):
[docs/instalacja-claude-desktop.html](docs/instalacja-claude-desktop.html).

### Piaskownice (Cowork, czat z code execution)

W piaskownicy katalog pluginu bywa **niewidoczny dla powłoki**: SKILL.md ładuje się, ale `scripts/*.py`
nie da się uruchomić. Od 2.0.1 każdy SKILL.md ma trzeci krok szukania helpera: gdy nie ma go pod
`${CLAUDE_PLUGIN_ROOT}` ani obok SKILL.md, pobiera **dokładnie swoją wersję** z tagu `v<wersja>` tego repo
i uruchamia ją dopiero po sprawdzeniu w kodzie sumy **SHA-256 zapisanej w SKILL.md** — zła suma albo brak
sieci = helper nie startuje, a skill mówi wprost, żeby nie cytować prawa z pamięci ani z portali. Nic do
konfigurowania: potrzebny jest `python3` oraz dostęp do `raw.githubusercontent.com` i hostów API z sekcji
„Wymagania”. Kopia trafia do `$TMPDIR/<plugin>-<wersja>/` i jest weryfikowana przy każdym uruchomieniu.
Piaskownica bez dostępu do sieci nie uruchomi żadnego z tych skilli — z założenia.

### OpenAI Codex

```
codex plugin marketplace add jamarpl21/prawo-pl-eli
codex plugin add prawo-pl-eli@gibek-skills
codex plugin add prawo-pl-edzienniki@gibek-skills
codex plugin add prawo-eu-eurlex@gibek-skills
codex plugin add prawo-pl-saos@gibek-skills
codex plugin add prawo-pl-orzeczenia-ms@gibek-skills
codex plugin add prawo-pl-cbosa@gibek-skills
codex plugin add prawo-pl-uodo@gibek-skills
codex plugin add prawo-pl-eureka@gibek-skills
codex plugin add prawo-pl-rejestr-umow@gibek-skills
```

Aktualizacje: `codex plugin marketplace upgrade`.

Pluginy zainstalowane przez CLI są widoczne także w aplikacji **ChatGPT Desktop**
(od 9.07.2026, z wbudowanym Codexem): tryb **Work** lub **Codex** → panel **Plugins** →
zakładka **Personal**. Skille aktywują się dopiero w nowej sesji.

### Ręcznie / dev (oba narzędzia)

Sklonuj repo i podlinkuj sam katalog skilla (otwarty standard Agent Skills):

```bash
git clone https://github.com/jamarpl21/prawo-pl-eli
for s in prawo-pl-eli prawo-pl-edzienniki prawo-eu-eurlex prawo-pl-saos prawo-pl-cbosa prawo-pl-uodo prawo-pl-eureka prawo-pl-rejestr-umow prawo-pl-orzeczenia-ms; do
  SKILL="$PWD/prawo-pl-eli/plugins/$s/skills/$s"
  ln -s "$SKILL" ~/.claude/skills/$s    # Claude Code
  ln -s "$SKILL" ~/.agents/skills/$s    # OpenAI Codex
done
```

### Paczka ZIP (offline / pojedyncza sesja)

Każdy tag `v*` publikuje po jednym zipie na plugin w GitHub Releases
(`<plugin>-v<wersja>.zip`, np. `prawo-pl-eli-v<wersja>.zip`, `prawo-pl-saos-v<wersja>.zip` — po jednym
dla każdego z dziewięciu pluginów):

```bash
claude --plugin-dir ./prawo-pl-saos-v2.8.1.zip
# albo zdalnie, bez pobierania:
claude --plugin-url https://github.com/jamarpl21/prawo-pl-eli/releases/download/v2.8.1/prawo-pl-saos-v2.8.1.zip
```

### Aktualizacja z wersji 2.7.x lub starszej

Aktualizację uruchamia `/plugin marketplace update` (Claude Code) albo `codex plugin marketplace upgrade`
(Codex); w Claude Desktop wystarczą włączone auto-aktualizacje marketplace'u. Po aktualizacji nie trzeba nic
robić: wszystkie skille działają jak dotąd. Wersje 2.8.0 i 2.8.1 zmieniają tylko skill `prawo-pl-cbosa`;
pozostałe osiem pluginów dostało sam nowy numer wersji. Jeśli masz już 2.8.0, wersja 2.8.1 zmienia jedynie
instrukcję dla agenta: budowę lokalnej kopii uruchamia on w tle.

W `prawo-pl-cbosa` trzy rzeczy zmieniają się od 2.8.0 bez Twojego udziału:

- Każdy wynik `szukaj`, `sygnatura` i `orzeczenie` zaczyna się wierszem `Pokrycie:`, który mówi, skąd wynik
  pochodzi. Jeśli czytasz wynik tekstowy własnym skryptem, uwzględnij ten nowy pierwszy wiersz; pola `--json`
  sprzed 2.8.0 są bez zmian.
- Orzeczenia pobrane z CBOSA zapisują się w pamięci podręcznej w `~/.prawo-pl-cbosa` (limit 200 MB, zmienna
  `CBOSA_PAMIEC_MB`). Żeby ją wyłączyć, ustaw zmienną środowiska `CBOSA_BEZ_PAMIECI=1` w powłoce, z której
  uruchamiasz agenta, na przykład wierszem `export CBOSA_BEZ_PAMIECI=1` w `~/.zshrc`.
- `orzeczenie` oddaje także zdanie odrębne, a `szukaj` ma nowe filtry: `--haslo`, `--akt`, `--przepis`,
  `--prawomocne`, `--nieprawomocne` i `--z-uzasadnieniem`.

Lokalna kopia bazy NSA jest opcjonalna i nie powstaje sama. Jak ją zbudować:
[Budowa lokalnej kopii bazy NSA](#budowa-lokalnej-kopii-bazy-nsa).

## Użycie jako samodzielne CLI (bez żadnego LLM-a)

```bash
cd plugins/prawo-pl-eli/skills/prawo-pl-eli && python3 scripts/eli.py <komenda> [...]
cd plugins/prawo-pl-edzienniki/skills/prawo-pl-edzienniki && python3 scripts/edzienniki.py <komenda> [...]
cd plugins/prawo-eu-eurlex/skills/prawo-eu-eurlex && python3 scripts/eurlex.py <komenda> [...]
cd plugins/prawo-pl-saos/skills/prawo-pl-saos && python3 scripts/saos.py <komenda> [...]
cd plugins/prawo-pl-cbosa/skills/prawo-pl-cbosa && python3 scripts/cbosa.py <komenda> [...]
cd plugins/prawo-pl-uodo/skills/prawo-pl-uodo && python3 scripts/uodo.py <komenda> [...]
cd plugins/prawo-pl-rejestr-umow/skills/prawo-pl-rejestr-umow && python3 scripts/rejestrumow.py <komenda> [...]
cd plugins/prawo-pl-orzeczenia-ms/skills/prawo-pl-orzeczenia-ms && python3 scripts/orzeczenia_ms.py <komenda> [...]
```

Dwie flagi globalne, w każdym silniku, działają przed komendą i po niej:

- `--json` — surowa odpowiedź API / sparsowane dane do dalszego przetwarzania. Zero trafień i nierozpoznana
  odpowiedź kończą się komunikatem z kodem wyjścia ≠ 0 **także z `--json`** — pusty JSON wyglądałby jak
  „sprawdzone, nic nie ma", a to najgroźniejszy fałszywy negatyw w pracy prawnika.
  **Kody wyjścia** (wspólne dla wszystkich dziewięciu silników; siedem od 2.4.0, `cbosa.py` od 2.5.0, `eureka.py` od początku):
  `0` — jest wynik; `1` — tylko ZWERYFIKOWANY brak (źródło odpowiedziało,
  zero trafień albo frazy nie ma w pełnej treści); `2` — wszystko inne: błąd sieci lub serwera, zły argument,
  nieistniejący dokument, blokada `--strict`, nieustalona aktualność. Skrypt może więc odróżnić „nie ma”
  od „nie udało się sprawdzić”. Zero trafień nadal nie dowodzi, że przepisu, orzeczenia albo umowy nie ma.
- `--strict` — tryb „do pisma procesowego": wynik, którego **aktualności lub kompletności** nie dało się
  zweryfikować, nie jest drukowany z ostrzeżeniem, tylko odrzucany (kod wyjścia 2, pusty stdout,
  komunikat na stderr).
  Domyślny tryb (research) jest bez zmian — te same sytuacje dają głośne `UWAGA:`. Co blokuje strict
  (pełna lista per silnik w każdym SKILL.md, sekcja „Co sprawdza --strict"):
  - **ELI:** awaria kontroli aktualności (`/references`), starszy t.j., gdy istnieje nowszy (także gdy
    podasz sygnaturę starego t.j.), tekst zastępczy ze starszego t.j. (brak pdftotext), nieudana
    ekstrakcja PDF, tekst z PDF bez współrzędnych słów (odsyłacze do przypisów niepotwierdzone), tekst
    z PDF (z `--fragment` — ten fragment) z miejscem odczytanym niepewnie: przypis bez treści, przypis
    bez odsyłacza, przypis wklejony w treść przepisu, samodzielna data ze stopki strony, tabela
    z przemieszanymi komórkami, strona z ukrytą warstwą tekstu albo z notką marginesu nieodciętą od
    treści, strona ze znakiem wodnym niewyłączonym z odczytu, luka lub odwrócenie numeracji art./§ w tekście z zeszytu 1990–2011 albo z OCR,
    niekompletna lista nowelizacji po t.j., `--fragment` z artykułem zmienionym po stanie
    tekstu (stare brzmienie) albo takim, którego zmiany nie dało się ustalić, przepis, który utracił moc
    po wyroku TK, tekst HTML z odsyłaczem „patrz oryginał” zamiast tabeli lub wzoru;
  - **EUR-Lex:** awaria SPARQL, starsza wersja skonsolidowana, wersja skonsolidowana z datą przyszłą
    (jeszcze nie obowiązuje), treść aktu bazowego, gdy istnieje
    konsolidacja albo sprostowanie w danym języku (tekst niesprostowany), `meta` aktu bazowego
    znowelizowanego (daty stosowania w CELLAR są wtedy nieaktualne);
  - **SAOS:** zakres dat poza końcem zbioru SN (22.06.2016) / TK (9.12.2015) / KIO (6.09.2018) —
    granica potwierdzana na żywo; **CBOSA:** treść bez weryfikacji TLS, orzeczenie **nieprawomocne** lub
    bez potwierdzonej prawomocności (także treść z lokalnej kopii, której strona CBOSA nie potwierdziła,
    i treść z pamięci podręcznej), lista z samej lokalnej kopii starszej niż 14 dni; **UODO:** decyzja bez pełnej treści, decyzja **uchylona przez sąd**;
  - **EUREKA:** informacja bez treści, **uchylona** wyrokiem, zmieniona, wygaszona, ze statusem innym niż
    „Aktualna” albo wskazana jako zmieniana przez inny dokument (komentarz BIP, `INFORMACJA_ZMIENIAJACA`,
    wyszukiwanie odwrotne);
  - **Portal Orzeczeń MS:** metryka, treść, przepisy lub PDF orzeczenia, którego prawomocności portal
    nie potwierdza;
  - **e-dzienniki:** pominięty lub niekompletny rocznik, tekst z text.html (tylko 1. strona), tekst
    uszkodzony (U+FFFD, brak §), akt nieważny w całości, fragment z unieważnionej jednostki, brak
    możliwości pobrania powiązań aktu; **rejestr umów:** zbiór większy niż okno API (10 000).

  Wszystkie kontrole wykonują się PRZED emisją wyniku, również dla `--json`. Strict nie zastępuje oceny
  prawnika. W ELI t.j. z późniejszymi nowelizacjami przechodzi tylko wtedy, gdy żadna z nich jeszcze nie
  obowiązuje albo — przy `--fragment` — gdy narzędzie przeczytało akty zmieniające i nie znalazło w nich
  zmiany wypisywanego artykułu; cały tekst bez `--fragment`, w którym brakuje obowiązującej już zmiany,
  jest blokowany. Analiza obejmuje do 8 aktów zmieniających i opiera się na danych API Sejmu: zmiany,
  której API jeszcze nie zna, narzędzie nie zobaczy. Zakres uchylenia decyzji UODO czy wyroku WSA trzeba
  odczytać z sentencji (strict tylko odmawia treści, która może już nie obowiązywać).

### eli.py (prawo polskie)

| Komenda | Opis | Przykład |
|---|---|---|
| `szukaj` | znajdź akt po tytule/typie/roku/haśle; gdy zapora Sejmu odrzuca wyszukiwarkę, z `--rok` przeszukuje listę rocznika i oznacza wynik jako zastępczy | `szukaj "Kodeks spółek handlowych" --typ Ustawa --limit 5` |
| `meta` | metadane aktu: status, **data aktu** („z dnia"), **ogłoszono** (publikacja w Dz.U.), wejście w życie (z ostrzeżeniem, gdy akt jeszcze nie obowiązuje), stan prawny t.j., uwagi o rozłożonym wejściu w życie, urzędowa forma cytatu, akt uchylający | `meta DU 2000 1037` |
| `tj` | znajdź AKTUALNY tekst jednolity (najnowszy oznaczony) | `tj DU 2000 1037` |
| `odniesienia` | nowelizacje, podstawa prawna, tekst jednolity | `odniesienia DU 2024 18` |
| `tekst` | treść aktu; `--fragment` wycina pojedynczy artykuł i mówi, czy TEN artykuł zmieniono po stanie tekstu (czyta akty zmieniające i wyroki TK); `--pdf` zapisuje urzędowy PDF (nie nadpisuje istniejącego pliku) | `tekst DU 2024 18 --fragment "art. 299"` |
| `struktura` | spis jednostek redakcyjnych aktu | `struktura DU 2024 18 --filtr "Art. 299"` |

Komendy `tekst` i `tj` same ostrzegają, gdy cytujesz z nieaktualnej wersji (istnieje nowszy tekst
jednolity / są nowelizacje po t.j. — lista łączy wpisy t.j. z „Aktami zmieniającymi" aktu bazowego po
dacie stanu prawnego). Gdy API nie ma HTML aktu (świeży t.j. k.c., Konstytucja), `tekst` czyta urzędowy
PDF przez `pdftotext` — przypisy z dołu strony trafiają do linii `[przypis N)]`.

Każda komenda przyjmuje `--json` i `--strict` (wyżej). Sygnaturę można podać w wielu formach:
`DU 2000 1037`, `DU/2024/18`, `"Dz.U. 2024 poz. 18"`, `"Dz.U. 1997 nr 78 poz. 483"`, `WDU20240000018`, albo
`DU/2000/1037` (ELI). Numer zeszytu („nr”) jest uwzględniany; dla 21 aktów M.P. z 1946 i 2000 r., które dzielą
pozycję z innym aktem, narzędzie zażąda numeru zeszytu.

### edzienniki.py (prawo miejscowe — dzienniki wojewódzkie)

| Komenda | Opis | Przykład |
|---|---|---|
| `dzienniki` | lista 16 dzienników; z `--woj` roczniki i liczba aktów | `dzienniki --woj DS` |
| `szukaj` | akty województwa po frazie z tytułu (filtr lokalny) | `szukaj --woj DS "planu zagospodarowania" --rok 2026` |
| `akt` | metadane aktu (typ, organ, **data aktu** i **data publikacji** w dzienniku, status, urzędowa forma cytatu, powiązania: sprostowania, uchylenia, rozstrzygnięcia nadzorcze z zakresem nieważności) | `akt DS 2026 3299` |
| `tekst` | treść aktu **z urzędowego PDF** (pdftotext) z ostrzeżeniem o nieważności, sprostowaniach i zmianach; `--fragment "§ N"` zwraca cały §; `--pdf` zapisuje PDF | `tekst DS 2026 3299 --fragment "§ 2"` |

Kody województw = sufiks publishera ELI (`DS`=dolnośląskie, `MZ`=mazowieckie, `SL`=śląskie…);
można też podać nazwę (`--woj lodzkie`). API dzienników ignoruje filtry serwerowe — silnik pobiera
rocznik i filtruje tytuły lokalnie (bez `?limit=…`, bo ten wariant serwer podaje z przestarzałego cache'u —
silnik porównuje liczbę pozycji z `totalCount`). `text.html` dzienników zawiera tylko pierwszą stronę aktu,
dlatego treść pochodzi z PDF. Hosty z niepełnym łańcuchem certyfikatów (MP, LS, LD) obsługiwane przez
dociągnięcie certyfikatu pośredniego (AIA) z pełną weryfikacją; inne błędy TLS (np. wygasły certyfikat)
są nazywane wprost.

### eurlex.py (prawo UE)

| Komenda | Opis | Przykład |
|---|---|---|
| `szukaj` | znajdź akt po frazie z tytułu (domyślnie PL) | `szukaj "sztucznej inteligencji" --typ REG` |
| `meta` | metadane (typ, wejście w życie / stosowanie, **termin transpozycji** dyrektywy, status, ELI); na wersji skonsolidowanej: „stan na" + daty **aktu bazowego**; ostrzeżenie, gdy akt był zmieniany (daty stosowania w CELLAR nie są wtedy aktualizowane) | `meta 32016R0679` |
| `skonsolidowany` | wersje skonsolidowane (odpowiednik t.j.): AKTUALNA to najnowsza już obowiązująca, wersje z datą przyszłą oznaczone „PRZYSZŁA”; ostrzeżenie o nowelizacji nieujętej w żadnej wersji. Z `--json` zwraca obiekt `aktualna` / `przyszle` / `wersje` / `zmiany_nieujete` (do 2.3.0: lista) | `skonsolidowany 32006L0112` |
| `odniesienia` | nowelizacje, sprostowania, **uchylenia (w obie strony)**, podstawa traktatowa | `odniesienia 32016R0679` |
| `tekst` | treść aktu (domyślnie PL); `--fragment` wycina artykuł; `--jezyk`, `--pdf` | `tekst 02016R0679-20160504 --fragment "art. 28"` |

### saos.py (orzecznictwo polskie)

| Komenda | Opis | Przykład |
|---|---|---|
| `szukaj` | znajdź orzeczenia po frazie/sądzie/sygnaturze/przepisie/dacie | `szukaj "rękojmia" --sad SN --przepis "Kodeks cywilny" --limit 5` |
| `orzeczenie` | pełne orzeczenie po ID (teza, powołane przepisy i orzeczenia, treść); `--fragment` | `orzeczenie 76341 --fragment "rękojmia"` |
| `sygnatura` | szybkie odszukanie po numerze sprawy | `sygnatura III CSK 203/09` |

`--sad`: `SN | TK | powszechne | admin | KIO`. SAOS to baza **wtórna** — `--sad admin` zwykle zwraca 0
(orzecznictwo administracyjne: skill **prawo-pl-cbosa** niżej). Zbiory **SN, TK i KIO są zamknięte** —
kończą się dokładnie na 22.06.2016, 9.12.2015 i 6.09.2018 (silnik potwierdza granicę na żywo i ostrzega
z dokładnością do dnia; w strict `--sad SN/TK/KIO` wymaga `--do` w granicach zbioru). W tekstach SN/TK/KIO
SAOS spłaszcza indeksy górne (art. 417¹ → „4171") — silnik ostrzega; w sądach powszechnych renderuje
`art. 556¹`. „Powołane przepisy" to niepełna lista SAOS; `--przepis` dopasowuje luźno (dopisz nazwę ustawy).

### cbosa.py (orzecznictwo sądów administracyjnych — NSA/WSA)

| Komenda | Opis | Przykład |
|---|---|---|
| `szukaj` | orzeczenia po frazie/sądzie/sygnaturze/symbolu/organie (`--organ`)/sędzim/dacie, haśle (`--haslo`), powołanym akcie i przepisie (`--akt`, `--przepis`), prawomocności (`--prawomocne`/`--nieprawomocne`), `--z-uzasadnieniem` | `szukaj "odpowiedzialność członków zarządu" --sad NSA --od 2024-01-01` |
| `orzeczenie` | pełne orzeczenie po doc_id albo po numerze rekordu z lokalnej kopii (metadane, tezy, sentencja, uzasadnienie, zdanie odrębne, powołane przepisy); `--fragment`, `--potwierdz` | `orzeczenie 8889489BE0 --fragment "art. 116"` |
| `sygnatura` | szybkie odszukanie po sygnaturze | `sygnatura II FSK 2870/18` |
| `baza` | lokalna kopia całej bazy z urzędowego pliku NSA: `zbuduj` (`--katalog`, `--plik`), `stan`, `aktualizuj`, `usun` | `baza zbuduj --katalog /Volumes/Dane/cbosa` |

`--sad`: `NSA` albo `"WSA <miasto>"` (16 miast). CBOSA nie ma API — silnik czyta publiczne strony
HTML z throttlingiem ≥0,5 s (zmiana układu stron może wymagać aktualizacji). Wielkość strony
wyników: stałe 10 (`--strona N`). `orzeczenie` podaje **prawomocność** (flaga ze strony CBOSA) i ostrzega,
gdy orzeczenie jest nieprawomocne (mogło zostać uchylone — zob. orzeczenia powiązane WSA ↔ NSA), a także
przy orzeczeniu WSA oznaczonym jako prawomocne, z którym CBOSA wiąże wyrok NSA (CBOSA oznacza takie
orzeczenia niekonsekwentnie). `sygnatura` ostrzega, gdy trafienia to różne sprawy albo kilka orzeczeń jednej sprawy.
Kod wyjścia 1 tylko przy braku zweryfikowanym w CBOSA; zero dla numeru decyzji organu (CBOSA go anonimizuje),
zero przy nierozpoznanej wartości `--haslo`/`--akt`/`--przepis`, `--fragment` przy orzeczeniu bez uzasadnienia
i każdy brak stwierdzony tylko w danych lokalnych (kopia, pamięć podręczna) to kod 2.
`--zrodlo auto|siec|kopia` wybiera źródło dla jednego zapytania: `auto` (domyślnie) pyta CBOSA i uzupełnia
wynik lokalną kopią, a samej kopii używa tylko przy awarii CBOSA; `siec` pomija kopię; `kopia` nie wysyła
żadnego żądania do sieci. Pierwszy wiersz wyniku (`Pokrycie:`) mówi, skąd są dane. Kopia leży domyślnie
w `~/.prawo-pl-cbosa/baza/` (zmienne `CBOSA_BAZA`, `CBOSA_DANE`), pamięć podręczna pobranych orzeczeń
w `~/.prawo-pl-cbosa/pamiec.sqlite` (`CBOSA_PAMIEC_MB`, wyłącznik `CBOSA_BEZ_PAMIECI=1`).

### uodo.py (decyzje Prezesa UODO — RODO)

| Komenda | Opis | Przykład |
|---|---|---|
| `najnowsze` | ostatnio **wydane** dokumenty (API sortuje po dacie decyzji) | `najnowsze --limit 10` |
| `szukaj` | pełnotekstowo (regex) / po tytule / dacie **decyzji** (`--od/--do`) lub **publikacji** (`--pub-od/--pub-do`) | `szukaj "biometr" --od 2026-01-01` |
| `decyzja` | pełna treść decyzji po sygnaturze albo URN; blok **„Kontrola sądowa"** (uchylenia/utrzymania z sygnaturami WSA/NSA, przy nieprawomocnej — zapytania CBOSA); `--fragment` | `decyzja DKN.5131.9.2025 --fragment "art. 6"` |

API stosuje jeden warunek filtrujący na zapytanie (fraza ALBO tytuł); zaawansowane filtry:
`--warunek "indeks:operator:wartość"`. Decyzja uchylona przez sąd jest oznaczana nagłówkiem „DECYZJA
UCHYLONA PRZEZ SĄD" (zakres uchylenia — w sentencji wyroku: skill prawo-pl-cbosa); pole `inforce` API nie
odzwierciedla uchyleń.

### eureka.py (interpretacje podatkowe — EUREKA MF)

| Komenda | Opis | Przykład |
|---|---|---|
| `szukaj` | pełnotekstowo (odmiana słów) / `--dokladnie` / po kategorii, dacie **wydania** (`--od/--do`), fragmencie sygnatury (wielkość liter ma znaczenie); sort: trafność, data | `szukaj "ulga na złe długi" --dokladnie --od 2024-01-01` |
| `sygnatura` | dokument po sygnaturze (dokładnie, bez rozróżniania wielkości liter; gdy brak — trafienia częściowe; braku niezweryfikowanego nie zgłasza jako kod 1) | `sygnatura 0115-KDIT1.4011.700.2026.1.MR` |
| `tresc` | pełna treść po ID albo sygnaturze; blok **„Stan”** (komentarze BIP, wyrok → CBOSA, zmiany w obie strony); `--fragment`, `--pdf` | `tresc 682533 --fragment "pośrednictw"` |
| `kategorie` | kategorie informacji z ID i aliasami do `--kategoria` | `kategorie` |

Domyślna kategoria to `interpretacje` (indywidualne, ogólne, JST i ich zmiany); `--kategoria wszystko` zdejmuje
filtr. Wyszukiwarka zwraca najwyżej 10 000 pierwszych pozycji (silnik mówi wprost, gdy zapytanie wychodzi poza
okno). Daty są w czasie polskim (API dokumentu podaje UTC).

### rejestrumow.py (umowy sektora finansów publicznych)

| Komenda | Opis | Przykład |
|---|---|---|
| `najnowsze` | ostatnio opublikowane umowy | `najnowsze --limit 10` |
| `szukaj` | po przedmiocie / stronach (nazwa, REGON, NIP) / lokalizacji JSFP / dacie / wartości | `szukaj "remont drogi" --woj dolnośląskie --sort priceDesc` |
| `umowa` | pełne szczegóły umowy po idUmowy (strony z adresami, aneksy, wyłączenia jawności) | `umowa 958e7d59-057b-4eb4-8f55-e664638f393a` |
| `slownik` | słowniki API (kody rodzajów zmian, stron, wyłączeń) | `slownik rodzaje_zmian_umowy` |

Filtry można łączyć (AND): fraza dotyczy przedmiotu umowy, `--jsfp/--regon/--nip` zamawiającego
(`--rola wykonawca|dowolna` zmienia stronę), `--wykonawca(-nip/-regon)` drugiej strony, `--od/--do` daty
zawarcia, `--wartosc-od/-do` kwoty, `--zmiana-rodzaj KOD` / `--zmiana-od/-do` aneksów i zmian; surowe body:
`--zapytanie '<json>'` (API ignoruje nieznane pola — zła nazwa = cały rejestr). Okno wyszukiwania: 10 000
wyników (silnik mówi wprost, gdy jest wyczerpane), strona maks. 50.

### Przykładowe przepływy

> „co dokładnie mówi art. 299 § 1 Kodeksu spółek handlowych i czy to aktualne?"

```bash
python3 scripts/eli.py szukaj "Kodeks spółek handlowych" --typ Ustawa   # → akt bazowy DU/2000/1037
python3 scripts/eli.py tj DU 2000 1037                                  # → AKTUALNY tekst jednolity DU/2024/18
python3 scripts/eli.py tekst DU 2024 18 --fragment "art. 299"           # → sam art. 299 + ostrzeżenie
                                                                        #   o nowelizacjach po t.j.
```

> „czy klauzula powierzenia jest zgodna z art. 28 RODO?"

```bash
python3 scripts/eurlex.py skonsolidowany 32016R0679                     # → 02016R0679-20160504 (AKTUALNA)
python3 scripts/eurlex.py tekst 02016R0679-20160504 --fragment "art. 28"  # → art. 28 po polsku
```

> „jak SN podchodzi do odpowiedzialności członka zarządu z art. 299 k.s.h.?"

```bash
python3 scripts/saos.py szukaj "odpowiedzialność członka zarządu" \
        --przepis "Kodeks spółek handlowych" --sad SN --limit 5         # → lista orzeczeń SN z ID
python3 scripts/saos.py orzeczenie <id>                                 # → teza + powołane przepisy/orzeczenia
```

> „jak NSA podchodzi do odpowiedzialności członka zarządu za zaległości podatkowe (art. 116 o.p.)?"

```bash
python3 scripts/cbosa.py szukaj "odpowiedzialność członka zarządu" \
        --sad NSA --od 2024-01-01                                       # → lista wyroków NSA z doc_id
python3 scripts/cbosa.py orzeczenie <doc_id> --fragment "art. 116"      # → uzasadnienie wokół przepisu
```

> „czy UODO karał za brak zgłoszenia naruszenia i jak to uzasadnia?"

```bash
python3 scripts/uodo.py szukaj "art. 33"                                # → decyzje z sygnaturami
python3 scripts/uodo.py decyzja <sygnatura> --fragment "art. 33"        # → argumentacja organu
```

> „czy przy sprzedaży kryptowalut mogę odliczyć koszty z lat ubiegłych?"

```bash
python3 scripts/eureka.py szukaj "waluta wirtualna koszty" \
        --kategoria indywidualna --sort data                             # → interpretacje z ID i znacznikiem „!!!”
python3 scripts/eureka.py tresc <ID> --fragment "art. 22 ust. 14"        # → stanowisko organu + blok „Stan”
```

> „na co gmina wydaje ostatnio najwięcej i kto jest wykonawcą?"

```bash
python3 scripts/rejestrumow.py szukaj --jsfp "gmina legnickie pole" \
        --sort priceDesc --limit 5                                      # → największe umowy z idUmowy
python3 scripts/rejestrumow.py umowa <idUmowy>                          # → wykonawca (NIP/REGON), wartość, aneksy
```

## Struktura

```
.claude-plugin/marketplace.json          # marketplace dla Claude Code (dziewięć pluginów)
.agents/plugins/marketplace.json         # marketplace dla Codex (Claude czyta .claude-plugin/)
plugins/<plugin>/                        # prawo-pl-eli | prawo-pl-edzienniki | prawo-eu-eurlex | prawo-pl-saos | prawo-pl-cbosa | prawo-pl-uodo | prawo-pl-eureka | prawo-pl-rejestr-umow | prawo-pl-orzeczenia-ms
├── .claude-plugin/plugin.json           # manifest pluginu — Claude
├── .codex-plugin/plugin.json            # manifest pluginu — Codex ("skills": "./skills/")
└── skills/<plugin>/                      # Agent Skills — WSPÓLNE dla obu narzędzi
    ├── SKILL.md
    ├── scripts/<silnik>.py               # eli.py | edzienniki.py | eurlex.py | saos.py | cbosa.py | uodo.py | eureka.py | rejestrumow.py | orzeczenia_ms.py
    └── references/api.md                 # referencja endpointów źródła
tools/validate.py                        # walidator manifestów wszystkich pluginów (używany w CI)
tools/release_notes.py                   # opis wydania z CHANGELOG.md (brak wpisu blokuje wydanie)
tools/test_*.py, tools/fixtures/         # testy jednostkowe silników, offline (używane w CI)
CHANGELOG.md                             # historia zmian; sekcja „Niewydane” do kolejnego wydania
docs/                                    # raport audytu merytorycznego, lista znanych problemów (znane-problemy.md), instrukcja instalacji w aplikacjach
.github/workflows/release.yml            # GitHub Actions: walidacja + testy + ZIP-y release na tagu v*
```

## GitHub Actions (deploy)

- **push / PR** → `tools/validate.py` waliduje manifesty WSZYSTKICH pluginów (Claude + Codex), oba marketplace'y
  i frontmattery `SKILL.md`; `tools/release_notes.py` sprawdza wpis w `CHANGELOG.md` dla bieżącej
  wersji; `tools/test_*.py` testują silniki (offline, bez sieci) — na Pythonie 3.8, 3.9 i 3.15.
- **tag `v*`** → build po jednym zipie na plugin + GitHub Release z paczkami
  (instalowalnymi przez `claude --plugin-dir` / `--plugin-url`) i opisem zmian z sekcji tej wersji
  w `CHANGELOG.md`.

## Wersjonowanie

Wszystkie pluginy są wersjonowane **razem (lockstep)** — jedna wersja (obecnie **2.8.1**) zadeklarowana
we wszystkich miejscach, identyczna; `tools/validate.py` wymusza to w CI:

- `plugins/<plugin>/.claude-plugin/plugin.json` i `.codex-plugin/plugin.json` (pole `version`) — wszystkie pluginy,
- wpisy wszystkich pluginów w obu marketplace'ach (`.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json`),
- frontmattery `SKILL.md` (`metadata.version`, w starszych skillach pole `version`),
- silniki: `eli.py`, `edzienniki.py`, `eurlex.py`, `saos.py`, `cbosa.py`, `uodo.py`, `rejestrumow.py`, `orzeczenia_ms.py`, `eureka.py` (`__version__`; CLI: `--version`),
- blok „3) Piaskownica” w każdym `SKILL.md`: wersja (= tag `v<wersja>`) i **suma SHA-256 silnika** —
  walidator liczy sumę pliku i odrzuca rozjazd (wypisuje oczekiwaną wartość).

Wydanie nowej wersji, w tej kolejności (suma zależy od `__version__` w silniku): bump `__version__`
w silnikach → `sha256` każdego silnika + nowa wersja do bloku „3) Piaskownica” w `SKILL.md` → bump
`version` w pozostałych miejscach → `python3 tools/validate.py && for t in tools/test_*.py; do python3 $t; done`
→ `git tag vX.Y.Z` → **`git push origin main vX.Y.Z`** (commit i tag razem: adres pobierania helpera
istnieje dopiero po wypchnięciu tagu, a marketplace śledzi `main`).

Przed tagowaniem uzupełnij `CHANGELOG.md`: przenieś gotowe wpisy z sekcji `Niewydane` do sekcji
`## X.Y.Z — RRRR-MM-DD`. Sprawdź ją poleceniem `python3 tools/release_notes.py vX.Y.Z`. W README
podbij „obecnie X.Y.Z” (wyżej) i numer wersji w przykładzie paczki ZIP (sekcja „Instalacja”).
GitHub Actions dołącza treść tej sekcji do opisu wydania i blokuje publikację, jeśli wpisu brakuje.
Po publikacji sprawdź opis GitHub Release oraz dostępność wszystkich dziewięciu paczek.

## Audyt merytoryczny (sierpień 2026) i wydanie 2.0

22–23 sierpnia 2026 wersja 1.7.0 wszystkich siedmiu silników przeszła **audyt merytoryczny**: nie jakości
kodu, lecz tego, czy to, co narzędzia zwracają, jest w 100% prawdą w zestawieniu z **niezależnym źródłem
urzędowym** (ISAP i urzędowe PDF-y Dz.U., strony i PDF-y dzienników wojewódzkich, EUR-Lex, sn.pl /
ipo.trybunal.gov.pl / uzp.gov.pl, surowe strony CBOSA, portal UODO i uodo.gov.pl, API rejestru umów
i Biała lista VAT). 15 agentów w trzech fazach — sondy per silnik, adwersaryjna weryfikacja najcięższych
ustaleń, krytyk kompletności — wykonało **129 kontroli**: 73 TRUE, 37 PARTIAL, 18 FALSE, 1 UNVERIFIABLE,
łącznie **56 defektów** (7 potwierdzonych adwersaryjnie, 0 obalonych). Pełny raport z dowodami i krokami
reprodukcji: [`docs/audyt-merytoryczny-2026-08.md`](docs/audyt-merytoryczny-2026-08.md).

**Co się potwierdziło.** Tam, gdzie silnik ma tekst, brzmienie przepisów zgadza się z urzędowym PDF znak
po znaku (k.c. art. 415, 353¹, 449¹, 23; k.p.c. art. 17; k.s.h. art. 299; Konstytucja; RODO art. 6 i 17;
AI Act art. 5; teksty CBOSA, SAOS i UODO); sygnatury, daty orzeczeń, składy, statusy obowiązywania aktów,
mapowanie pól rejestru umów (NIP-y kontrahentów zgodne z Białą listą) — prawdziwe.

**Co było nieprawdą — i co naprawiło wydanie 2.0:**

| Silnik | Defekt (1.7.0) | Naprawa (2.0.0) |
|---|---|---|
| ELI, e-dzienniki | „Ogłoszono" = data uchwalenia aktu, nie publikacji (sygnaliści: 14.06 vs 24.06.2024; DS 3292: 7 tygodni) | `Data aktu` + `Ogłoszono` z pola `promulgation`; `Stan prawny na`; `Uwagi` z rozłożonym wejściem w życie |
| ELI | przy pustym `text.html` (k.c. Dz.U. 2026/795, Konstytucja) cichy tekst ze STARSZEGO t.j. pod nagłówkiem aktualnego — art. 187 k.c. w brzmieniu z 2024 r.; instrukcja nałożenia zmian wskazywała nieistniejącą sekcję | treść z **urzędowego PDF** aktu przez `pdftotext`; bez pdftotext — jawny tekst zastępczy z listą aktów zmieniających, blokowany w strict |
| ELI | „Nowelizacje po t.j." zaniżone (k.p.c. 2 z 4–5); `Znaleziono` = rozmiar strony | lista uzupełniana z aktu bazowego; `Znaleziono` = `totalCount` |
| e-dzienniki | `text.html` = tylko 1. strona PDF; „Nie znaleziono frazy" dla § 2–4 i stawek; listing `?limit=100000` z przestarzałego cache'u (brak najnowszych aktów, unieważniony MPZP jako „obowiązujący"); tekst hosta podlaskiego z dziurami; MP/LS/LD „niedostępne" | tekst z PDF; listing bez magicznego limitu z kontrolą `totalCount`; detekcja uszkodzeń; dociąganie łańcucha TLS (AIA); powiązania (sprostowania, uchylenia, nieważność) z rejestru dziennika |
| UODO | decyzje **uchylone przez sąd** (Bisnode — kara 943 470 zł, Morele) jako „w obrocie: tak"; `--od/--do` filtrowało po dacie decyzji, opisane jako publikacji | blok „Kontrola sądowa" z sygnaturami WSA/NSA, nagłówek „DECYZJA UCHYLONA", strict blokuje; filtry nazwane zgodnie z prawdą + `--pub-od/--pub-do`; tekst z `body.html` (przypisy, numeracja) |
| CBOSA | flaga „orzeczenie nieprawomocne" gubiona — uchylony wyrok WSA wyglądał jak obowiązujący | `Prawomocność:` w tekście i JSON, ostrzeżenie, strict blokuje nieprawomocne |
| SAOS | granice zbiorów roczne (SN kończy się 22.06.2016, KIO 6.09.2018) — „zweryfikowane zero" dla II półrocza 2016; `<sup>` jako łamanie linii; spłaszczone indeksy SN bez ostrzeżenia; martwe linki „Źródło oryginalne" | granice z dokładnością do dnia, potwierdzane na żywo; `art. 556¹`; ostrzeżenie o spłaszczeniu; wzorce adresów sn.pl / ipo.trybunal.gov.pl / uzp |
| EUR-Lex | `meta` na konsolidacji: data „stan na" jako wejście w życie; daty stosowania AI Act sprzed nowelizacji; brak terminów transpozycji i uchyleń; ostatni artykuł z 58 przypisami | daty aktu bazowego, ostrzeżenie o nowelizacjach, `cdm:directive_date_transposition`, uchylenia w obie strony, granice strukturalne XHTML |
| rejestr umów | `--nip/--regon` pasowały do dowolnej strony umowy; strona za oknem 10 000 = fałszywe zero; `api.md` z nieistniejącą sekcją filtrów zmian | `--rola`, komunikaty o oknie, prawdziwa sekcja `zmianyUmowy` + `--zmiana-*` |
| wszystkie | `--strict` dawał fałszywy „pass" tam, gdzie nie było dedykowanej kontroli; obietnica „zero trafień → kod ≠ 0 także z `--json`" fałszywa dla `szukaj` w ELI/EUR-Lex/SAOS | kontrakt strict opisany per silnik i rozszerzony (wyżej); `szukaj` wszędzie kończy zero komunikatem i kodem ≠ 0 |

Testy jednostkowe: 276 → 502. Audyt wskazał też luki do kolejnych testów (przepisy znowelizowane
w ostatnich 90 dniach, t.j. z brzmieniem z datą przyszłą, indeksy literowe w k.p.c., tabele załączników)
— zob. sekcję D raportu. Część z nich sprawdzono i naprawiono w wydaniu 2.2.0 (brzmienie przyszłe
i vacatio legis w ELI, sprostowania w EUR-Lex, nieważność aktów w e-dziennikach, łańcuch UODO → CBOSA,
kolizje sygnatur), pozostałe — w wydaniu 2.4.0 (m.in. przepisy zmienione po stanie tekstu jednolitego
i po wyrokach TK, kwoty obok cyfr przypisów, wybór wersji skonsolidowanej w EUR-Lex, hasła i daty
w SAOS, porównanie rejestru umów z jego interfejsem), a porównanie łańcucha UODO → CBOSA, dat i flagi
prawomocności w CBOSA — w wydaniu 2.5.0, po powrocie serwera CBOSA (13.11.2026). Tabele w PDF porównano z obrazem strony
w wydaniu 2.6.0 — kolejności komórek nie naprawiono, `tekst` o nich ostrzega. Stan każdej luki, także nadal otwartych
(daty SN i TK, host mazowiecki, stan 3 decyzji UODO nierozstrzygnięty w CBOSA), opisuje nota na początku
raportu.

## Ważne zastrzeżenia

- **Znane problemy wpływające na rzetelność danych** — aktualna lista (wady odczytu, błędy w samych
  źródłach urzędowych, obszary niesprawdzone) jest w [`docs/znane-problemy.md`](docs/znane-problemy.md).
  Przeczytaj ją, zanim zacytujesz wynik w piśmie.
- **To nie jest porada prawna.** Narzędzie pomaga dotrzeć do treści i sygnatury aktu / orzeczenia —
  interpretacja należy do prawnika.
- **Akt OGŁOSZONY ≠ OBOWIĄZUJĄCY.** Sprawdzaj `wejście w życie`/vacatio legis i odnoś przepis do **daty
  zdarzenia/sprawy**. Tekst jednolity oddaje stan na `legalStatusDate`; nowsze zmiany trzeba nałożyć ręcznie
  (narzędzie je wymienia). Nieurzędowy tekst ujednolicony Kancelarii Sejmu zawiera już część zmian —
  także brzmienie przyszłe, oznaczone `< … >` i ostrzeżeniem z datą wejścia w życie; do pisma cytuj
  akt urzędowy (t.j. i akty zmieniające).
- **Indeksacja bywa opóźniona** — brak nowelizacji w API ≠ pewność, że jej nie ma. Przy sprawie na
  konkretną datę zweryfikuj dodatkowo (np. `dziennikustaw.gov.pl`, proces legislacyjny).
- **Wersja skonsolidowana EUR-Lex ma charakter dokumentacyjny** (nie jest tekstem autentycznym) —
  w piśmie urzędowym wskaż akt bazowy + akty zmieniające.
- **SAOS to baza wtórna (agregat orzeczeń jawnych)** — nie zawiera sądów administracyjnych (NSA/WSA →
  prawo-pl-cbosa), świeżość bywa opóźniona, a do dosłownego cytatu zweryfikuj orzeczenie w portalu właściwego sądu.
- **CBOSA nie ma API** — skill prawo-pl-cbosa czyta publiczne strony HTML (scraping, read-only, z throttlingiem);
  zmiana układu stron może chwilowo zepsuć parsowanie. Baza ma charakter informacyjno-edukacyjny (anonimizacja).
- **Lokalna kopia bazy NSA nie zastępuje CBOSA** — plik NSA nie ma prawomocności, pomija ok. 3% orzeczeń
  (orzeczeń NSA ok. 7%) i jest zawsze starszy od wyszukiwarki. Wynik z samej kopii to „stan na dzień pliku, kompletność
  niepotwierdzona”; przed zacytowaniem potwierdź orzeczenie w CBOSA.
- **Portal orzeczeń UODO jest młody (2025)** — starsze decyzje pojawiają się sukcesywnie; brak decyzji
  w portalu ≠ jej nieistnienie. Sprawdzaj status (prawomocna/nieprawomocna).
- **API EUREKA nie ma publicznej dokumentacji Ministerstwa Finansów** — to backend strony eureka.mf.gov.pl;
  zmiana po stronie MF może chwilowo zepsuć skill (silnik kończy się wtedy kodem 2, nigdy „brakiem wyników”).
  Status „Aktualna” nie wyklucza uchylenia interpretacji wyrokiem — czytaj blok „Stan”. Interpretacja
  indywidualna chroni tylko wnioskodawcę.
- **Centralny Rejestr Umów obejmuje tylko umowy zawarte od 1.07.2026** — wcześniejszych i poniżej
  ustawowego progu tam nie ma; dane wpisują ręcznie kierownicy JSFP (literówki, skróty nazw — szukaj
  po NIP/REGON), a brak umowy w rejestrze ≠ jej nieistnienie.
- Projekt nieoficjalny; korzysta z publicznych API/stron Kancelarii Sejmu, urzędów wojewódzkich (e-dzienniki),
  Urzędu Publikacji UE, SAOS (ICM UW / Fundacja ePaństwo), NSA (CBOSA), UODO i Ministerstwa Finansów
  (Centralny Rejestr Umów, EUREKA).

## Licencja

MIT — zobacz [`LICENSE`](LICENSE).
