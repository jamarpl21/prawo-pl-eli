# CBOSA — kontrakt HTML i plik bazy NSA (brak oficjalnego API)

Baza: `https://orzeczenia.nsa.gov.pl` — Centralna Baza Orzeczeń Sądów Administracyjnych (NSA + 16 WSA,
~2,4 mln orzeczeń od 2004 r.). **NSA nie udostępnia API.** Wyszukiwarka to publiczne strony HTML, które czyta
`cbosa.py` — poniżej udokumentowany kontrakt de facto. Od 23.12.2026 NSA udostępnia też całą bazę jako plik
do pobrania; opisują go sekcje „Plik bazy NSA” i „Lokalna kopia” na końcu. Baza ma charakter
informacyjno-edukacyjny; orzeczenia są zanonimizowane. Codzienne okno serwisowe ok. 21:00. Pola i regexy
stron zweryfikowane na żywych stronach (2026-07); filtry `hasla`/`akty`/`przepisy`, pola wyboru, identyfikator
`tab_…` i plik bazy — 27.12.2026.

## Wyszukiwanie: `POST /cbo/search`

`Content-Type: application/x-www-form-urlencoded` (UTF-8). Pola formularza (z `/cbo/query`):

| Pole | Wartości / format |
|---|---|
| `wszystkieSlowa` | fraza pełnotekstowa |
| `wystepowanie` | `gdziekolwiek` \| `w sentencji` \| `w tezach` \| `w uzasadnieniu` |
| `odmiana` | `on` (uwzględnij odmianę wyrazów) |
| `sygnatura` | np. `II FSK 2870/18` — dopasowanie **po członach**, nie całości: `SA/Wa 1/20` łapie `I SA/Wa 1/20` … `VIII SA/Wa 1/20` (8 różnych spraw), `SA/Sz` z `doDaty=2003-12-31` — 622 trafienia (na 1. stronie wyroki NSA oz. w Szczecinie); `II SA/Wa 1/20` nie łapie `VIII SA/Wa 1/20`, a `SA/Sz 833/03` — tylko orzeczenie NSA oz. (sprawdzone 13.11.2026) |
| `sad` | `dowolny` \| **PEŁNA nazwa**: `Naczelny Sąd Administracyjny`, `Wojewódzki Sąd Administracyjny w Warszawie`, … (`we Wrocławiu`, `w Gorzowie Wlkp.`); też historyczne `NSA oz. w …` |
| `rodzaj` | `dowolny` \| `Wyrok` \| `Postanowienie` \| `Uchwała` |
| `symbole` | symbol sprawy, np. `6119`; `647` = sprawy związane z ochroną danych osobowych |
| `rodzaj_organu` | rodzaj skarżonego organu — CBOSA dopasowuje **fragment** nazwy ze słownika (`GET /cbo/servlet/slownik?sl=rodzaj_organu&naz=*&sad=dowolny`). Sprawy Prezesa UODO mają przeważnie wartość `Generalny Inspektor Ochrony Danych Osobowych` (nieliczne: `Prezes Urzędu Ochrony Danych Osobowych`) — fragment `Ochrony Danych Osobowych` łapie obie (sprawdzone 2026-10-05) |
| `odDaty`, `doDaty` | `RRRR-MM-DD` — **wyłącznie ten format**; inny (np. `2024`, `31-12-2024`) zwraca formularz z komunikatem „Niepoprawny format daty, podaj RRRR-MM-DD!" i BEZ listy wyników |
| `sedziowie` | nazwisko |
| `funkcja` | `dowolna` \| `przewodniczący` \| `sprawozdawca` \| `autor uzasadnienia` |
| `hasla` | hasło tematyczne — słowa z odmianą: `Podatek od towarów i usług` → 92 760 trafień |
| `akty` | powołany akt: **słowa z tytułu** z odmianą (`podatek od towarów i usług` → 74 361; w cudzysłowie `"o podatku od towarów i usług"` → 73 841) albo **ogłoszenie** (`Dz.U. 2004 nr 54 poz 535` → 22 951, tak samo bez `nr 54` i w innych wariantach zapisu) |
| `przepisy` | powołana jednostka redakcyjna w zapisie CBOSA: `art. 15 ust. 1`; razem z `akty` = ustawa o VAT → 2 254 (`art. 15` → 3 420), bez `akty` → 17 534 (art. 15 ust. 1 dowolnego aktu) |
| `takPrawomocne`, `niePrawomocne` | pola wyboru (`on`); niezaznaczone = pola nie ma w żądaniu. Dla symbolu 647 i roku 2024 (500 orzeczeń): `takPrawomocne` 417, `niePrawomocne` 83, oba naraz 0 |
| `takUzasadnienie`, `nieUzasadnienie` | pola wyboru (`on`): z uzasadnieniem 415, bez 85 (ta sama próba) |
| `submit` | `Szukaj` |

Słowniki pól są pod `GET /cbo/servlet/slownik?sl=…` (akty: `/cbo/sl_akty`) — silnik ich nie odpytuje.

**PUŁAPKA 1:** pole `sad` przyjmuje pełny TEKST opcji — wartość spoza listy (np. `0`) po cichu zwraca
0 wyników zamiast błędu. `cbosa.py` mapuje aliasy (`NSA`, `WSA <miasto>`) na pełne nazwy.

**PUŁAPKA 2 (zakres dat otwarty od góry):** wypełnione `odDaty` przy PUSTYM `doDaty` po cichu zwraca
**0 wyników** — puste `doDaty` działa jak górna granica sprzed początku zakresu (zweryfikowane:
`odDaty=2024-01-01, doDaty=""` → 0; `doDaty=2099-12-31` → 421 trafień na tej samej frazie).
Odwrotnie jest poprawnie: samo `doDaty` (z pustym `odDaty`) filtruje „do dnia". `cbosa.py` przy samym
`--od` dostawia `doDaty=2099-12-31` (stała `DO_OTWARTE`).

**PUŁAPKA 3 (filtry `hasla`, `akty`, `przepisy`, pomiary 27.12.2026):** wartość, której w bazie nie ma
(literówka, inny zapis), daje zwykłe „Nie znaleziono orzeczeń…”, tak samo jak prawdziwy brak. `cbosa.py` po
zerze pyta więc o każdą taką wartość osobno, bez pozostałych kryteriów; zero także wtedy = wartość
nierozpoznana i kod 2 zamiast 1. Znane przypadki:
- `przepisy`: `artykuł 15 ustęp 1` → 0 (CBOSA zna tylko zapis `art. … ust. …`);
- `akty` skrótem: `kpa` → 2 169, `"Kodeks postępowania administracyjnego"` → 261 676;
- `akty` ogłoszeniem obejmuje tylko orzeczenia, w których wpisano dokładnie to ogłoszenie: ustawa o VAT
  `Dz.U. 2004 nr 54 poz 535` → 22 951, tekst jednolity `Dz.U. 2022 poz 902` → 8 267, tytuł → 74 361;
- `niePrawomocne` łapie też orzeczenia z pustym polem prawomocności (`VI SA/Wa 707/26`, doc 1A8B8B8130),
  a `takPrawomocne` je pomija.
`cbosa.py` dopisuje przy takich filtrach UWAGA (ogłoszenie, skrót, prawomocność bez oznaczenia).

## Paginacja

POST zwraca stronę 1 + ciasteczka sesji (`Set-Cookie`). Kolejne strony: `GET /cbo/find?p=N`
**z odesłaniem ciasteczek** (stan wyszukiwania trzymany w sesji). Stała wielkość strony: 10 wyników.

## Strona wyników — struktura HTML

- liczba trafień: `Znaleziono <N> orzeczeń, Str. X z Y`
- pozycja główna: `<td class="info-list-value " style="font-size: 12pt…"> <a href="/doc/{DOC_ID}">II FSK 2870/18 - Wyrok NSA z 2021-02-10</a>`
  (`DOC_ID` = 10 znaków hex); po niej komórka `font-size: 10pt` ze snippetem (treść wyniku, symbole,
  skarżony organ, powołane przepisy)
- **identyfikator rekordu:** każda pozycja główna leży w `<table id="tab_{numer}" class="info-list pb-none">`,
  np. `tab_nsa295718-341063`. `numer` jest ten sam na stronie orzeczenia i w pliku bazy NSA (pole
  `metadata.numer`), więc pozycję listy da się dokładnie sparować z rekordem pliku. Sprawdzone 27–28.12.2026:
  180 pozycji z 18 list (lata 1984–2026), numer z listy = numer ze strony orzeczenia w 180 ze 180.
  Postaci numeru: `<sprawa>-<cyfry>` (`nsa142838-165135`, `lu66323-87817`), bez myślnika dla orzeczeń ze
  starej bazy (`obo26701` — `SA/Sz 833/03`), rzadko `wa18700-nsa07`.
- orzeczenia powiązane (ta sama sprawa w innej instancji): `<span class="powiazane"><a href="/doc/…">…</a></span>`
  — leżą wewnątrz tabeli pozycji głównej i własnego identyfikatora nie mają
- **bledszy kolor pozycji:** komórka tytułu `<td class="info-list-value nk">` (`/css/Master3.css`:
  `.nk { opacity: 0.5 }`) oznacza orzeczenie **niekończące postępowania** — w próbie z 27.12.2026 10 z 10
  pozycji z `nk` ma w pliku NSA `konczace=N`, 26 z 26 bez `nk` ma `T`. To **nie jest prawomocność**, choć
  instrukcja CBOSA (`/instrukcja.html`) pisze, że bladszym kolorem wyświetlane są orzeczenia nieprawomocne:
  lista z filtrem `niePrawomocne` ma te same klasy co lista prawomocnych. Silnik podaje to jako
  `konczace: true|false|null` i dopisek „(niekończące postępowania)”
- **komunikaty formularza:** `<div class="warning">…</div>` na stronie BEZ licznika „Znaleziono N".
  Znane treści: `Nie znaleziono orzeczeń spełniających podany warunek!` (**zweryfikowane zero** —
  zapytanie wykonane, brak trafień) oraz `Niepoprawny format daty, podaj RRRR-MM-DD!` (**błąd
  zapytania** — CBOSA w ogóle nie szukało). `Błąd przy szukaniu orzeczeń` to **awaria serwera**
  (2026-10-05: to samo zapytanie po kilku minutach dało 297 trafień), nie odrzucone zapytanie.
  Strona bez licznika i bez `warning` = przeciążenie serwera/strona błędu; ponawiać warto tylko przy
  awarii serwera i takiej stronie.
- **daty na liście:** jedyna data orzeczenia to ta w tekście linku (`… z 2021-02-10`); daty w snippecie
  stoją przy powołanych przepisach (np. `t.j. 2020-05-25`) i nie dotyczą orzeczenia. Daty publikacji
  lista nie podaje.
- `GET /cbo/find?p=N` za końcem wyników (`N` > liczby stron) nie zawiera żadnej pozycji — silnik zgłasza
  to kodem 2 z licznikiem ze strony 1, nie jako „zweryfikowane zero”.

## Strona orzeczenia: `GET /doc/{DOC_ID}`

- `<TITLE>II FSK 2870/18 - Wyrok NSA z 2021-02-10</TITLE>` (sygnatura = część przed ` - `)
- metadane — pary komórek: `<td class="info-list-label">Etykieta</td><td class="info-list-value">wartość</td>`.
  Etykiety: `Data orzeczenia`, `Data wpływu`, `Sąd`, `Sędziowie` (z funkcją `/przewodniczący sprawozdawca/`),
  `Symbol z opisem`, `Hasła tematyczne`, `Sygn. powiązane` (linki `/doc/…`), `Skarżony organ` (przy dwóch
  organach strona drukuje surowy znak rozdzielający: `Dyrektor Izby Skarbowej~Dyrektor Izby Administracji
  Skarbowej`; silnik zamienia go na osobne wiersze),
  `Treść wyniku`, `Powołane przepisy` (Dz.U. + artykuły + tytuł aktu), rzadziej `Publikacja w u.z.o.`
  (publikacja w urzędowym zbiorze, np. „ONSAiWSA z 2009 r. nr 2, poz.19” — uchwała II FPS 6/08)
  i `Info. o glosach`. `Treść wyniku` bywa pusta (starsze orzeczenia, np. `SA/Sz 833/03`, `OSK 150/04`)
  albo z artefaktami źródła (`*Oddalono skargę`, `Wyłączono sędziego _bezWO`) — silnik ich nie poprawia.
- **daty:** strona ma WYŁĄCZNIE dwie daty — `Data orzeczenia` i `Data wpływu` (wpływ sprawy do sądu).
  Nie ma daty publikacji ani udostępnienia w CBOSA, daty uprawomocnienia ani daty sporządzenia
  uzasadnienia (sprawdzone 13.11.2026 na 39 stronach z lat 2003–2026: NSA, NSA oz., WSA w Warszawie,
  Białymstoku, Gdańsku, Krakowie i we Wrocławiu; wyroki, postanowienia, uchwała). Silnik w tekście
  drukuje tylko `Data orzeczenia`; `Data wpływu` jest w JSON (`metadane`).
- **prawomocność** — JEDYNA komórka z zagnieżdżoną tabelą: wartość `Data orzeczenia` to
  `<table …><tr><td>2018-06-06</td><td style="… font-style: italic;">orzeczenie nieprawomocne</td></tr></table>`
  (albo `orzeczenie prawomocne`; bywa **puste** `&nbsp;` — zweryfikowane 2026-08 na postanowieniu
  o wstrzymaniu wykonania `VI SA/Wa 707/26`, doc 1A8B8B8130). Ogólny regex metadanych czyta z niej tylko
  datę; oznaczenie parsuje osobno `_prawomocnosc()` → JSON `prawomocne: true|false|null` i `prawomocnosc`
  (`"orzeczenie prawomocne"` / `"orzeczenie nieprawomocne"` / `""` = pole puste / `null` = pola nie znaleziono).
  Zweryfikowane na żywo: 109C7D1883 (WSA, nieprawomocne — uchylony przez NSA w II FSK 2870/18),
  8889489BE0 i DC7DA8E6E8 (prawomocne), F438A0BAA7 (uchwała NSA, prawomocne).
  **Strona wyników wyszukiwarki oznaczenia nie ma** (jedyne „prawomocn” w `raw_search` to treść snippetów).
  **Oznaczenie bywa niekonsekwentne:** wyrok WSA `II SA/Wa 1341/22` ma „orzeczenie prawomocne”, choć NSA
  (`III OSK 3311/23`) uchylił go wraz z decyzją; `II SA/Wa 2559/19`, `II SA/Wa 863/23`, `II SA/Wa 1050/19`
  i `II SA/Wa 3024/21` w tej samej sytuacji są „nieprawomocne” (audyt 13.11.2026). Dlatego wyrok WSA
  z powiązanym wyrokiem NSA dostaje UWAGA także przy „prawomocne” (tylko orzeczenia WSA — tytuł strony
  z „WSA”; nie NSA oz. sprzed 2004 r. z sygnaturą `SA/Sz …`).
- **identyfikator rekordu:** `<table … id="tab_{numer}">` — ten sam `numer` co na liście i w pliku bazy NSA;
  JSON `numer`. Po nim silnik potwierdza, że strona pobrana przez `orzeczenie <numer> --potwierdz` jest tym
  samym orzeczeniem co rekord w kopii (zgodność samej sygnatury nie wystarcza — sprawa miewa kilka orzeczeń).
- **nieistniejący doc_id:** `GET /doc/{id}` → HTTP 410 (Gone); silnik: błąd identyfikatora, kod 2.
- sekcje treści: `<div class="lista-label">Sentencja</div><span class="info-list-value-uzasadnienie">…</span>`
  — analogicznie `Tezy` (jeśli są), `Uzasadnienie` i `Zdanie odrębne` (rzadko; w pliku NSA ma je 1 836
  orzeczeń, np. `FSK 1107/04`, doc 068227B7CA, i uchwała `II FPS 1/19`, doc DE31CB9A88). Do wersji 2.7.2 silnik
  pomijał `Zdanie odrębne` bez ostrzeżenia; od 2.8.0 oddaje je jako `## Zdanie odrębne` (JSON `odrebne`).
  Sekcji `Uzasadnienie` **może w ogóle nie być**
  (np. `II SA/Wa 2559/19` — postanowienie o wyłączeniu sędziego, doc 6E19266905; `II SA/Wa 622/26` —
  wyrok z 2026-10-05, tylko sentencja): `--fragment` kończy się wtedy kodem 2, nie „brakiem frazy”.

## Tryb `--strict` — co sprawdza, czego nie

| Kontrola | Efekt w `--strict` | Bez `--strict` |
|---|---|---|
| TLS niezweryfikowany (`CBOSA_INSECURE_TLS=1`) | blokada (`VerificationUnknown`) | wynik + adnotacja, JSON `transport_tls_verified:false` |
| strona `/doc/{id}` nierozpoznana / wyszukiwarka bez licznika i listy | blokada (UNKNOWN, „spróbuj ponownie") | to samo — zawsze |
| `orzeczenie`: oznaczenie **nieprawomocne** | blokada: „orzeczenie nieprawomocne — tryb strict nie zwraca treści, której aktualność nie jest potwierdzona; bez --strict dostaniesz tekst z ostrzeżeniem” + sygnatury powiązane | pełny tekst, `Prawomocność: NIEPRAWOMOCNE`, UWAGA na początku, JSON `prawomocne:false` + `uwaga` |
| `orzeczenie`: pole prawomocności puste / nieznalezione | blokada (aktualność niepotwierdzona) | pełny tekst, `Prawomocność: nieznana`, UWAGA, JSON `prawomocne:null` |
| `orzeczenie`: oznaczenie prawomocne | przechodzi (także wyrok WSA z powiązanym wyrokiem NSA — tylko UWAGA) | `Prawomocność: prawomocne`, JSON `prawomocne:true`; przy wyroku WSA z powiązanym wyrokiem NSA UWAGA i JSON `uwaga` |
| `szukaj` / `sygnatura`: prawomocność pozycji | **nie sprawdza** — lista CBOSA nie niesie flagi | j.w.; sprawdź przez `orzeczenie <doc_id>` |
| `szukaj` / `sygnatura`: lista z samej lokalnej kopii (`pokrycie: kopia`) | blokada, gdy kopia ma ponad 14 dni albo wiek nieustalony; świeższa przechodzi z ostrzeżeniem | lista z ostrzeżeniem (powyżej 8 dni dodatkowa UWAGA o wieku) |
| `orzeczenie <numer>`: treść z lokalnej kopii | wymusza potwierdzenie w CBOSA (jak `--potwierdz`); bez udanego potwierdzenia blokada — plik NSA nie ma prawomocności | treść z kopii z UWAGA „prawomocność NIEPOTWIERDZONA”; z `--potwierdz` strona CBOSA |
| `orzeczenie` / `sygnatura`: treść z pamięci podręcznej (`pokrycie: pamiec`) | blokada (aktualności nie da się potwierdzić) | treść z datą pobrania i ostrzeżeniem |

Wszystkie kontrole wykonują się PRZED emisją wyniku (także `--json`): przy blokadzie stdout jest pusty,
komunikat idzie na stderr, kod wyjścia 2. Strict NIE ocenia: ostateczności wyroku NSA (wznowienie, skarga
nadzwyczajna), aktualności powołanych przepisów (→ ELI), ani tego, czy NSA zmienił linię w innej sprawie.

## Kody wyjścia `cbosa.py`

| Kod | Kiedy |
|---|---|
| 0 | wynik wydrukowany — także lista z lokalnej kopii, gdy CBOSA nie odpowiedziała albo zwróciła zero, a kopia ma trafienia (wiersz `Pokrycie:` mówi, skąd jest wynik) |
| 1 | tylko brak ZWERYFIKOWANY W CBOSA: rozpoznana strona „Nie znaleziono orzeczeń…” dla `szukaj` (strona 1) albo `sygnatura` (i zero w lokalnej kopii, jeśli jest); frazy `--fragment` nie ma w uzasadnieniu pobranym ze strony CBOSA |
| 2 | wszystko inne: błąd sieci/HTTP, awaria serwera, „Błąd przy szukaniu orzeczeń”, strona bez licznika i listy, „CBOSA odrzuciło zapytanie”, licznik > 0 bez pozycji (`--strona` za końcem), zły argument, nieistniejący doc_id (410), zero dla numeru decyzji organu, zero przy nierozpoznanej wartości `--haslo`/`--akt`/`--przepis`, `--fragment` bez sekcji „Uzasadnienie”, blokada `--strict`, nieprzewidziany wyjątek. **Dane lokalne nigdy nie dają kodu 1:** zero w lokalnej kopii, brak frazy `--fragment` w treści z kopii albo z pamięci podręcznej, numer rekordu, którego nie ma w kopii, `--prawomocne`/`--nieprawomocne` bez sieci, `--zrodlo kopia` bez gotowej kopii |

Przy kodzie ≠ 0 stdout jest pusty (także z `--json`), komunikat idzie na stderr. Mechanizm
(`BrakWynikow(SystemExit)` + blok `try/except` w `main()`) jest wspólny z `saos.py` i `uodo.py`.

## Mapowanie komend `cbosa.py` → pola

`szukaj FRAZA`→`wszystkieSlowa`, `--sad`→`sad` (alias→pełna nazwa), `--sygnatura`→`sygnatura`,
`--rodzaj`→`rodzaj`, `--symbol`→`symbole`, `--organ`→`rodzaj_organu` (alias `UODO`/`GIODO`→
`Ochrony Danych Osobowych`), `--sedzia`→`sedziowie`, `--od/--do`→`odDaty/doDaty`
(skróty `RRRR` i `RRRR-MM` silnik uzupełnia do początku okresu dla `--od`, do końca dla `--do`),
`--haslo`→`hasla`, `--akt`→`akty`, `--przepis`→`przepisy`, `--prawomocne`→`takPrawomocne`,
`--nieprawomocne`→`niePrawomocne`, `--z-uzasadnieniem`→`takUzasadnienie`,
`--strona N`→`GET /cbo/find?p=N` (po POST). `sygnatura <S>` = `szukaj` z samym polem `sygnatura`.
Te same kryteria (poza prawomocnością) silnik stosuje do lokalnej kopii — zob. „Lokalna kopia”.

## Wskazówki

- **Throttling ≥0,5 s** między żądaniami (wbudowany, w obrębie jednego wywołania). Serwer bywa
  przeciążony i ucina połączenia bez odpowiedzi — silnik ponawia z rosnącym odstępem (~26 s);
  nie zrównoleglaj zapytań (także z kilku agentów naraz).
- **Diagnoza błędów sieci** (`_diagnoza` w silniku): odrzucenie przez proxy („Tunnel connection
  failed: 403”, albo brak połączenia przy ustawionym proxy) = blokada środowiska, bez ponawiania;
  DNS / połączenie odrzucone / sieć nieosiągalna = brak sieci w środowisku (jedna krótka
  ponowna próba); połączenie zerwane po nawiązaniu (RemoteDisconnected, reset, broken pipe, EOF
  w TLS) albo HTTP 5xx = awaria serwera CBOSA (pełne ponawianie, potem „ponów za kilka–kilkanaście
  minut”); timeout = wolny serwer albo niestabilne łącze.
- **SSL:** gdy system nie potrafi zweryfikować łańcucha certyfikatów CBOSA, domyślnym wynikiem jest
  `UNKNOWN`, bez automatycznego obniżenia zabezpieczeń. Jednorazowy, świadomy opt-in
  `CBOSA_INSECURE_TLS=1 python3 scripts/cbosa.py ...` pozwala ponowić żądanie bez weryfikacji TLS.
  Taki wynik ma w JSON pole `transport_tls_verified: false`, a w formacie tekstowym wyraźną
  adnotację przy treści. Nie cytuj jej bez sprawdzenia w innym źródle.
- **Symbole spraw** (pole `symbole`): 4-cyfrowe oznaczenia repertoriów, np. `611x` podatki
  (6112 PIT, 6110 VAT), `6014` prawo budowlane, `6320` pomoc społeczna, `6480` informacja publiczna.
  Pełny wykaz: zarządzenie Prezesa NSA (dostępne na stronach NSA).
- **Anonimizacja numerów decyzji:** CBOSA zastępuje w sentencji i uzasadnieniu numer i dzień
  zaskarżonej decyzji (`decyzję … z dnia [...] marca 2025 r. nr [...]`) — wyszukiwanie po znaku
  sprawy organu (`DKN.5131.1.2025`) daje zero, które NIE dowodzi braku wyroku. Szukaj po
  `rodzaj_organu` + `symbole` + `sad` + `odDaty` (data decyzji) i frazie `"<miesiąc> <rok>"`
  (np. DKN.5131.1.2025 → II SA/Wa 837/25, 1. strona wyników). Numer bywa jednak w treści — NSA
  `III OSK 1251/22` i `III OSK 3311/23` cytują pełne numery decyzji (`DKN.5130.3114.2020.121220`,
  `DKN.5131.51.2021.172158`) — a wyszukiwarka i tak ich nie znajduje (`szukaj "DKN.5130.3114.2020"`
  i z pełnym numerem: zero, 13.11.2026). Stąd kod 2, nie 1.
- **Powiązane instancje:** wyrok NSA linkuje wyrok WSA tej samej sprawy (i odwrotnie) — pole
  `Sygn. powiązane` z doc_id; tak buduje się pełną historię sprawy. Pole bywa błędne: II SA/Wa 546/22
  (skarga na decyzję UODO) i III OSK 377/23 linkują II SA/Wa 546/21 — wyrok w innej sprawie (Policja);
  przed złożeniem historii sprawdź stronę skarżącą i przedmiot (audyt 13.11.2026).
- Alternatywa dla SN/TK/sądów powszechnych/KIO: API SAOS (skill prawo-pl-saos) — tam CBOSA nie sięga.

## Plik bazy NSA: `https://baza-orzeczenia.nsa.gov.pl/`

Komunikat NSA z 23.12.2026: cała CBOSA jest udostępniana jako plik do pobrania — pełny plik co miesiąc,
plik przyrostowy co tydzień. Stan serwera 27.12.2026: jeden plik, `2026-12-23_pełna_baza.tgz`
(9 139 929 521 B). Pliku przyrostowego ani urzędowego opisu struktury jeszcze nie ma, więc wszystko niżej
pochodzi z pomiaru tego jednego pliku.

- **Serwer:** lista plików to indeks katalogu (HTML z odnośnikami i rozmiarami); obsługuje `Range`, `ETag`
  i `Last-Modified`. Wysyła niepełny łańcuch certyfikatów — brakuje pośredniego „Certum OV TLS G2 R39 CA”,
  więc Python odrzuca połączenie. Silnik ma ten certyfikat wbudowany (`_CERTUM_POSREDNI`, ważny do
  5.06.2039) i weryfikuje TLS normalnie; `CBOSA_INSECURE_TLS=1` serwera plików nie dotyczy. Gdy połączenie
  mimo to się nie uda (stary magazyn certyfikatów głównych, proxy), zostaje `baza zbuduj --plik` z archiwum
  pobranym przeglądarką.
- **Archiwum:** tar.gz z wpisami `./RRRR-MM-DD/00000000/data-NNNNNNNN.jsonl.gz` — 43 546 paczek, zwykle po
  100 rekordów, jeden rekord JSON w wierszu. Paczka zawiera albo sprawy, albo orzeczenia (23 635 paczek
  z orzeczeniami).
- **Rekord sprawy:** `sprawa` (identyfikator, np. `nsa142838`), `sygnatura`, `sad`, `data_wplywu`, `symbole`,
  `przedmioty`, `rodzaj_organu`, `sygn_powiazane`.
- **Rekord orzeczenia:** `id`; `sections` z polami `sentencja`, `tezy`, `uzasadnienie`, `odrebne`; `metadata`
  z polami `numer` (ten sam co `tab_{numer}` na stronach CBOSA), `sprawa`, `data_orzeczenia`,
  `rodzaj_orzeczenia`, `sad`, `sedziowie`, `tresc_wyniku`, `hasla`, `przepisy`, `publikacje`, `glosy`,
  `konczace` (`T`/`N`), `posiedzenie`, `opublikowane` (`T`/`N`). W polach wielowartościowych wpisy rozdziela
  `~`, a części wpisu `^` (`przepisy`: ogłoszenie `^` jednostki `^` tytuł aktu); w treści `~` to koniec akapitu.
- **Liczby (plik z 23.12.2026):** 1 991 023 sprawy i 2 363 394 orzeczenia (wyroki 1 336 814, postanowienia
  1 025 091, uchwały 1 138 w kilku wariantach nazwy), bez powtórzonych numerów i bez orzeczeń bez rekordu
  sprawy. Daty orzeczeń 1933–2026 (masowo od 2004 r.; sprzed 2004 r. ok. 24 tys.), najnowsza 22.12.2026.
  30 sądów: NSA, 16 WSA, „NSA w Warszawie (przed reformą)”, 11 ośrodków zamiejscowych „NSA oz. w …”, a także
  Sąd Najwyższy (2 309) i Trybunał Konstytucyjny (406). Razem 34,7 GB tekstu.
- **Czego w pliku nie ma:**
  - oznaczenia prawomocności i `doc_id` strony CBOSA;
  - części orzeczeń, które wyszukiwarka CBOSA zwraca. Pomiar 27.12.2026 (33 zapytania o liczbę orzeczeń
    z datą do 22.12.2026): CBOSA 2 437 064, plik 2 363 394 — brak 73 670 (3,0%). NSA: 450 792 wobec 418 674
    (7,1%; w rocznikach 2004–2022 od 5 do 11%, 2023–2025 ok. 4%), WSA w Warszawie 3,2%, WSA w Lublinie 0,2%,
    orzeczenia sprzed 2004 r. 5,6%. 65 330 spraw (3,3%) ma rekord sprawy bez żadnego orzeczenia; w próbie
    48 takich spraw (po 6–10 z sześciu warstw: NSA i WSA z wpływem 2004–2012 i 2013–2023, wszystkie sądy
    2025–2026, sprawy sprzed 2004 r.) CBOSA miała orzeczenie w 47;
  - haseł, powołanych przepisów i uzasadnienia świeżych orzeczeń: bez powołanych przepisów jest 74% orzeczeń
    z grudnia 2026 r. i 43% z listopada, a w miesiącach starszych ok. 20%. Sądy dopisują te dane po
    sporządzeniu uzasadnienia, więc trafią dopiero do następnego pliku;
  - uzasadnienia w 331 314 orzeczeniach (14%): to orzeczenia bez uzasadnienia albo takie, których
    uzasadnienie CBOSA dopisuje później (świeże wyroki);
  - jednolitego zapisu: `null` zamiast pustej wartości w kilkudziesięciu rekordach, ponad 20 wariantów
    `rodzaj_orzeczenia` („Uchwała Składu Siedmiu Sędziów”, „Wyrok ” ze spacją na końcu), tekst nie zawsze
    w postaci NFC (2 191 orzeczeń). Silnik zapisuje `null` jako pustą wartość i normalizuje tekst do NFC.
- **Warunki ponownego wykorzystywania** (BIP NSA, odczyt 27.12.2026): bezpłatnie; trzeba podać źródło
  (CBOSA, NSA) i datę pobrania, przy orzeczeniu datę wydania, siedzibę sądu i sygnaturę, a także to, że dane
  przetworzono i czy użyto całości, czy fragmentu. Przy treści z kopii silnik drukuje wiersz
  `Źródło: CBOSA (NSA), plik bazy z dnia …`.

## Lokalna kopia: `baza zbuduj | stan | aktualizuj | usun`

Kopia to jeden plik SQLite z całą zawartością pliku NSA. Kopii częściowych nie ma.

- **Budowa:** strumieniowa — archiwum nie trafia na dysk. Dane idą do pliku roboczego
  `baza.robocza.sqlite`. Dopiero po końcu strumienia (suma kontrolna gzip i znacznik końca tar), policzeniu
  rekordów i `PRAGMA quick_check` plik dostaje znacznik kompletności i zastępuje `baza.sqlite`. Zerwane
  połączenie silnik wznawia od miejsca przerwania (`Range` z `If-Range`). Po przerwaniu procesu to samo
  polecenie czyta archiwum od początku, ale pomija paczki już wczytane. Plik roboczy nigdy nie służy do
  zapytań, a dotychczasowa gotowa kopia działa do chwili podmiany.
- **Pomiar (27.12.2026, komputer z dyskiem SSD, archiwum z dysku):** budowa 10 min 23 s, plik 13,37 GB, szczyt
  pamięci 0,6 GB; liczby rekordów zgodne z archiwum. Przed budową silnik wymaga 18 GB wolnego miejsca.
  Prosto z serwera NSA (9–14 MB/s) budowę przerwano po 4 min i wznowiono; drugi przebieg trwał 19 min 57 s,
  a kopia miała te same rekordy co zbudowana z pliku.
- **Zawartość (schemat 1):** `paczki` — oryginalne bajty paczek `.jsonl.gz` (9,1 GB; pełna treść jest
  czytana z nich), `sprawy`, `orzeczenia` (metadane i wskazanie paczki), dwa indeksy pełnotekstowe FTS5
  (`fts_krotkie`: sentencja, tezy, zdanie odrębne; `fts_uzasadnienie`), `powiazania` (kto wskazuje daną
  sygnaturę w polu `sygn_powiazane` — 801 371 par; służy do powiązań w obie strony), `stan` (plik źródłowy,
  data stanu, liczby, znacznik kompletności). Python bez modułu FTS5 szuka frazy przeglądem treści (wolno, z uwagą).
- **Położenie:** `~/.prawo-pl-cbosa/baza/` (katalog danych zmienia `CBOSA_DANE`). `baza zbuduj --katalog K`
  zapamiętuje inne miejsce w `ustawienia.json`; zmienna `CBOSA_BAZA` ma pierwszeństwo.
- **Data stanu:** dzień z katalogu `RRRR-MM-DD` wewnątrz archiwum (gdy go brak — z nazwy pliku, w ostateczności
  data pliku, która nie liczy się jako znany wiek). Powyżej 8 dni każdy wynik z kopii ma UWAGA o wieku,
  powyżej 14 dni `--strict` blokuje listę z samej kopii.
- **`baza aktualizuj`:** sprawdza listę plików serwera i przy nowszym pliku pełnym buduje kopię od nowa.
  Plików przyrostowych ta wersja nie obsługuje — wymienia je w komunikacie.

### Jak kopia dopasowuje kryteria

| Kryterium | Reguła w kopii |
|---|---|
| fraza | wszystkie słowa naraz (w dowolnej części orzeczenia), z odmianą **przybliżoną** — reguła niżej; tekst w cudzysłowie = te same słowa bezpośrednio po sobie, każde z odmianą (tak jak w CBOSA); pojedyncze słowo w cudzysłowie jest dokładne. Frazę w cudzysłowie silnik sprawdza w treści 3000 najnowszych orzeczeń zawierających jej słowa — przy większej liczbie wynik ma uwagę „liczba trafień jest NIEPEŁNA” z datą, od której sprawdzono, i gotowym `--do` na starsze |
| `--sygnatura` | całe człony, jak w CBOSA (`SA/Wa 1/20` → 8 spraw) |
| `--sad`, `--rodzaj` | pełna nazwa sądu; początek nazwy rodzaju (`Uchwała` łapie też „Uchwała Składu Siedmiu Sędziów”) |
| `--symbol` | pierwszy człon wpisu symbolu |
| `--organ`, `--sedzia` | fragment nazwy |
| `--haslo` | słowa z tą samą przybliżoną odmianą co fraza, w polu haseł (`podatki akcyzowe` znajduje „Podatek akcyzowy”) |
| `--akt` | słowa z tytułu jednego powołanego aktu albo jego ogłoszenie (z numerem zeszytu lub bez) |
| `--przepis` | całe człony (`art. 15 ust. 1`); z `--akt` oba warunki musi spełniać ten sam powołany akt |
| `--od`, `--do` | data orzeczenia |
| `--z-uzasadnieniem` | uzasadnienie w pliku NSA niepuste |
| `--prawomocne`, `--nieprawomocne` | **nieobsługiwane** — plik nie ma prawomocności (kod 2 bez sieci) |

Kolejność wyników: data orzeczenia malejąco, potem sygnatura.

**Odmiana wyrazów w kopii.** CBOSA odmienia słowa słownikowo (pole `odmiana=on`), także wewnątrz cudzysłowu,
i łączy rzeczownik odsłowny z czasownikiem („pozwolenie” ↔ „pozwolił”). Kopia nie ma słownika i przybliża
odmianę regułą:

1. dokładnie szukane są słowa do 2 liter, słowa z cyfrą (`14b`, `2018`) i słowa funkcyjne (`na`, `do`, `art`,
   `ust`…); słowa funkcyjne poza cudzysłowem są pomijane, gdy zapytanie ma inne słowa;
2. `-ość`, `-ości`, `-ością`… → początek `…oś` (`bezczynności` → „bezczynnoś…”);
3. rzeczownik odsłowny (`-enie`, `-anie` i ich formy) → rdzeń czasownika (`pozwolenie` → „pozwol…”);
4. `-iec` (słowa od 7 liter) i `-ek` (od 5 liter) → bez końcówki (`cudzoziemiec` → „cudzoziem…”, `podatek` →
   „podat…”);
5. pozostałe słowa → bez najdłuższej końcówki fleksyjnej, o ile zostają co najmniej 3 litery (`interpretacja`
   → „interpretac…”); gdy rdzeń kończy się spółgłoską i „k”, odpada też „k” (`podatku` → „podat…”);
6. słowo 3-literowe zakończone samogłoską → lista dokładnych form (`złe` → zły, zła, złych…; `gry` → gra, grę,
   grach, gier…), bo początek „zł…” pasowałby do „złożył”;
7. reszta → całe słowo jako początek wyrazu (`pas` → „pas…”).

Pomiar 27–28.12.2026 na pierwszych stronach wyników CBOSA (liczone pozycje, które plik zawiera razem
z uzasadnieniem):

- 30 fraz, na których regułę dobierano: kopia znalazła 183 ze 183 pozycji. Pierwsza wersja reguły (słowa do
  4 liter dokładnie, dłuższe bez 2 liter, cudzysłów dosłownie) znajdowała 131 ze 183 (72%).
- 24 frazy kontrolne, nieużyte przy dobieraniu: 191 z 201 (95%); po dodaniu form słów 3-literowych
  (punkt 6, dobrany już na tej próbie) 199 z 201 (99%). Pierwsza wersja reguły: 96 z 201 (48%).
- Liczba trafień w kopii względem CBOSA (frazy bez limitu 3000): mediana 0,97 i zakres 0,83–2,79 w pierwszej
  próbie, 0,98 i 0,94–1,54 w drugiej; w przedziale 0,9–1,1 mieści się 31 z 45 fraz. Kopia częściej podaje za
  dużo, bo początek wyrazu pasuje też do innych słów (`dług…` → „długotrwały”): `opłata adiacencka` od
  2026 r. — CBOSA 70, kopia 195.
- Limit 3000 sprawdzanych orzeczeń zadziałał przy 9 z 54 fraz (`"informacja o środowisku"` od 2024 r.: słowa
  frazy ma 18 tys. orzeczeń, sprawdzone są orzeczenia od 19.03.2026).
- Czego reguła nie łączy: form z przedrostkiem (`przedawnienie` nie znajduje orzeczenia `I SA/Op 455/26`,
  w którym jest tylko „nieprzedawnionych”) i form nieregularnych.
- 31 zapytań po polach (sąd, rodzaj, symbol, organ, sędzia, sygnatura, hasło, akt, przepis, uzasadnienie):
  liczba trafień w kopii nigdy nie przekroczyła liczby CBOSA, a każda pozycja pierwszej strony CBOSA obecna
  w pliku była też w wyniku kopii — z wyjątkiem zapytań po akcie i przepisie o najświeższe orzeczenia (`--akt
  "podatek od towarów i usług" --od 2026-06`: 6 z 9), którym plik nie nadał jeszcze powołanych przepisów.

Czas zapytania o frazę na pełnej kopii (54 frazy, dysk SSD): mediana 1,6 s, najdłużej 4,9 s.

**Powiązania spraw w kopii.** Plik zapisuje powiązanie jako sygnaturę w polu `sygn_powiazane` sprawy, często
tylko po jednej stronie: w próbie 3000 spraw NSA sprawa WSA wskazywała z powrotem w 84%. Strona CBOSA pokazuje
powiązania po obu stronach, więc `orzeczenie <numer>` z kopii zbiera orzeczenia spraw wskazanych przez tę
sprawę, spraw wskazujących na nią (tabela `powiazania`) i spraw wskazujących to samo co ona; najwyżej 40
pozycji, z dopiskiem o dalszych.

**Porównanie stron CBOSA z kopią** (27–28.12.2026; 180 stron z 18 list: po 40 z okresów „przed 2004”
i 2004–2010, po 50 z 2011–2019 i od 2020 r.):

- plik zawiera 175 z 180 orzeczeń (brak 4 z lat 2004–2010 i 1 z 2011–2019);
- tytuł zgodny w 175 ze 175, sentencja w 159 ze 159, uzasadnienie w 137 ze 137, tezy w 49 z 50 (jeden zbędny
  znak „^” w tekście pliku: `OPS 4/03`);
- pola `Data orzeczenia`, `Data wpływu`, `Sąd`, `Sędziowie`, `Symbol z opisem`, `Hasła tematyczne`, `Treść
  wyniku`, `Powołane przepisy`, `Publikacja w u.z.o.` i `Info. o glosach` zgodne we wszystkich porównanych
  (od 3 do 175 na pole); `Skarżony organ` różnił się w 2 ze 130 (surowy znak „~” na stronie CBOSA);
- zdanie odrębne miały 3 strony (`FSK 1107/04`, `II FPS 1/19`, `I OPS 1/18`); po poprawce silnika treść dwóch
  pobranych ponownie zgadza się z plikiem co do znaku;
- `Sygn. powiązane` (80 orzeczeń z powiązaniem na stronie albo w pliku): te same sygnatury w 55; w 20 strona
  CBOSA nie pokazuje nic, a plik podaje sygnaturę (orzeczenia sprzed 2011 r., np. `FSK 885/04` →
  `I SA/Po 2307/01`); w 5 kopia podaje dodatkowo inne sprawy wskazujące tę samą sprawę (`I OZ 213/18` →
  także `I OZ 214/18`). Nie było orzeczenia, przy którym strona CBOSA podaje sygnaturę nieobecną w kopii.
  Kopia wymienia wszystkie orzeczenia wskazanej sprawy, strona CBOSA bywa, że tylko jedno; gdy plik nie ma
  orzeczeń wskazanej sprawy, kopia podaje samą sygnaturę;
- oznaczenie prawomocności na 180 stronach: 162 prawomocne, 14 nieprawomocnych, 4 bez oznaczenia — pliku to
  nie dotyczy, bo prawomocności w nim nie ma;
- `orzeczenie <numer> --potwierdz` (18 orzeczeń, po 4–5 z każdego okresu): w 18 z 18 silnik odszukał stronę
  tego samego rekordu i odczytał oznaczenie prawomocności.

### Źródło wyniku: `--zrodlo` i pole `pokrycie`

`--zrodlo auto` (domyślnie): gdy CBOSA odpowiada, lista zawsze pochodzi z CBOSA, a kopia ją uzupełnia;
sama kopia odpowiada tylko wtedy, gdy CBOSA nie odpowiada. `--zrodlo siec` pomija kopię, `--zrodlo kopia`
nie wysyła żadnego żądania do sieci.

| `pokrycie` | Kiedy | Co zawiera wynik |
|---|---|---|
| `cbosa` | nie ma kopii albo `--zrodlo siec` | wynik z sieci, jak przed 2.8.0 |
| `cbosa+kopia` | CBOSA odpowiedziała i jest kopia | lista CBOSA; przy każdej pozycji `numer`, `w_kopii`, `ma_uzasadnienie_w_kopii`; `trafienia_cbosa` i `trafienia_kopia`; gdy CBOSA zwróciła zero, a kopia ma trafienia — lista z kopii, kod 0. `orzeczenie <numer> --potwierdz`: strona CBOSA odszukana po sygnaturze i numerze rekordu |
| `kopia` | CBOSA nie odpowiedziała albo `--zrodlo kopia` | lista albo treść z kopii z datą stanu; zero → kod 2; prawomocność niepotwierdzona |
| `pamiec` | CBOSA nie odpowiedziała, a orzeczenie było wcześniej pobrane: `orzeczenie <doc_id>` zawsze, `sygnatura` — gdy nie ma kopii (przy kopii wpisy z pamięci, których kopia nie ma, są dopisywane do listy z kopii) | treść z dnia pobrania (`pamiec_pobrano`); nigdy wynik wyszukiwania |

JSON `szukaj` i `sygnatura`: `pokrycie`, `trafienia_cbosa`, `trafienia_kopia` (oraz `trafienia_kopia_powod`,
gdy kopia nie policzyła), `stan_kopii` (`data_stanu`, `wiek_dni`, `orzeczen`, `plik`) albo `null`, `total`
(licznik CBOSA; `null`, gdy CBOSA nie odpowiedziała), `komunikat`, `uwaga`, `wyniki`,
`transport_tls_verified`; w `szukaj` także `strona`. Pozycja: `doc_id`, `numer`, `opis`, `snippet`,
`powiazane`, `konczace`, `w_kopii`, `ma_uzasadnienie_w_kopii`; pozycja z kopii ma `doc_id: null` oraz
`sygnatura`, `rodzaj`, `sad`, `data`, `tresc_wyniku`, `symbole`, `hasla`, `przepisy`. Lista z kopii po
sygnaturze ma też `sprawy_bez_orzeczen` — sprawy, które plik NSA zna, ale bez żadnego orzeczenia.
JSON `orzeczenie`: dotychczasowe pola oraz `pokrycie`, `numer`, `prawomocnosc_potwierdzona`, przy treści
z kopii `stan_kopii`, `data_stanu`, `plik`, `odrebne` i ewentualnie `prawomocnosc_z_pamieci`.

### Pamięć podręczna pobranych orzeczeń

Każda strona orzeczenia pobrana zweryfikowanym połączeniem TLS trafia do `~/.prawo-pl-cbosa/pamiec.sqlite`
(limit 200 MB — `CBOSA_PAMIEC_MB`; wyłącznik `CBOSA_BEZ_PAMIECI=1`; najstarsze wpisy są usuwane). Pamięć
odpowiada tylko wtedy, gdy CBOSA nie odpowiada, i tylko na `orzeczenie <doc_id>` oraz `sygnatura` (pełna
sygnatura). Nie odpowiada na `szukaj`, a brak wpisu to kod 2, nie „brak orzeczenia”.
