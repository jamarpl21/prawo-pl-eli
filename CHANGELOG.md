# Historia zmian

## Niewydane

## 2.8.1 — 2026-12-28

### CBOSA — budowa lokalnej kopii w tle

- `SKILL.md` każe agentowi uruchamiać `baza zbuduj` i `baza aktualizuj` w tle, a nie na pierwszym planie.
  Budowa z sieci trwa co najmniej kilkanaście minut, a jedno polecenie agenta ma limit czasu (w Claude Code
  najwyżej 10 minut na pierwszym planie). Polecenie zabite przez limit zostawiało budowę przerwaną, a ponowione
  pobierało archiwum od początku, więc budowa zlecona agentowi mogła się nie skończyć. Instrukcja mówi też, jak
  czytać `baza stan` („Budowa w toku”, „Budowa przerwana”, „gotowa”), zakazuje drugiej równoległej budowy
  i każe podać użytkownikowi polecenie do jego terminala, gdy agent nie może zostawić procesu w tle.
- Sprawdzone 28.12.2026 na silniku: budowa uruchomiona w tle daje w `baza stan` wiersz „Budowa w toku”; druga
  równoległa budowa kończy się kodem 2 („plik roboczy … jest zajęty — trwa już inna budowa kopii”); po zabiciu
  procesu sygnałem `baza stan` pokazuje „Budowa przerwana, wczytano ok. 4,1% archiwum”.
- Sprawdzone w jednej próbie z agentem (Claude Code, model Sonnet, bez dostępu do powłoki): po zmianie agent
  planuje `baza zbuduj` z `run_in_background` i kontrolę `baza stan` przed startem i po nim; przed zmianą plan
  nie wspominał o tle. Budowy uruchomionej rzeczywiście przez agenta nie sprawdzano.

### Dokumentacja

- README ma dwie nowe części. „Aktualizacja z wersji 2.7.x lub starszej” mówi, że po aktualizacji nie trzeba
  nic robić, i wylicza trzy zmiany w skillu CBOSA, które zachodzą same (wiersz `Pokrycie:`, pamięć podręczna,
  nowe filtry i zdanie odrębne). „Budowa lokalnej kopii bazy NSA” opisuje krok po kroku, jak wydać polecenie
  `baza zbuduj`: w terminalu (silnik z zainstalowanego pluginu Claude Code, ze sklonowanego repo albo pobrany
  z tagu wydania; budowa; sprawdzenie `baza stan`) albo zwykłym zdaniem w rozmowie z agentem. Dotąd README
  podawało samą nazwę polecenia, bez wskazania, gdzie je wpisać.
- Polecenia w tej części mają krótkie wiersze (najdłuższy 63 znaki). Jednowierszowe polecenie z pełnym
  adresem pliku miało 137 znaków i łamało się przy kopiowaniu z terminala, a ucięty adres dawał błąd 404.
- Oba sposoby sprawdzone 28.12.2026: silnik z katalogu pluginów Claude Code i silnik pobrany z tagu `v2.8.0`
  mają sumę zgodną z `SKILL.md` i widzą kopię w `~/.prawo-pl-cbosa`; w jednej próbie agent (Claude Code, model
  Sonnet) po zdaniu „Zbuduj lokalną kopię bazy NSA dla skilla CBOSA” wskazał polecenie `cbosa.py baza zbuduj`
  i pytania o zgodę.

## 2.8.0 — 2026-12-28

### CBOSA — lokalna kopia całej bazy NSA jako zaplecze wyszukiwarki

23.12.2026 NSA ogłosił, że udostępnia całą CBOSA jako plik do pobrania (`baza-orzeczenia.nsa.gov.pl`; plik
pełny co miesiąc, przyrostowy co tydzień). Wyszukiwarka CBOSA bywa niedostępna (27.12.2026 przez ponad dwie
godziny większość żądań kończyła się błędem 500 lub 503 albo zerwanym połączeniem), a skill czytał dotąd
tylko ją. Od tej wersji silnik potrafi zbudować z pliku NSA lokalną kopię z pełną treścią orzeczeń i używać jej razem z wyszukiwarką.
Kopia jest opcjonalna: bez niej skill działa jak dotąd.

- Nowa komenda `baza` z poleceniami `zbuduj`, `stan`, `aktualizuj` i `usun`. `baza zbuduj` pobiera plik NSA
  (9,1 GB) i zapisuje jeden plik SQLite (13,4 GB) z 2 363 394 orzeczeniami, 1 991 023 sprawami i indeksem
  pełnotekstowym; archiwum nie trafia na dysk. Wymaga 18 GB wolnego miejsca. `--katalog` wskazuje inny dysk
  (wybór jest zapamiętywany), `--plik` buduje z archiwum pobranego ręcznie.
- Kopia jest zawsze całą bazą. Budowa idzie do pliku roboczego, który nie służy do zapytań; dopiero po końcu
  archiwum, policzeniu rekordów i kontroli spójności SQLite plik zastępuje gotową kopię. Ucięte albo
  uszkodzone archiwum kończy się kodem 2 i nie zmienia dotychczasowej kopii. Przerwaną budowę to samo
  polecenie dokańcza, pomijając wczytane paczki.
- Gdy CBOSA odpowiada, `szukaj` i `sygnatura` zawsze biorą listę z CBOSA. Kopia dopisuje pod każdą pozycją,
  czy jej pełna treść jest dostępna bez sieci (`orzeczenie <numer>`) i czy ma uzasadnienie, oraz podaje
  drugą liczbę trafień. Gdy CBOSA zwraca zero, a kopia ma trafienia dla tych samych kryteriów, silnik pokazuje
  je z ostrzeżeniem (kod 0) zamiast „zweryfikowanego zera”.
- Gdy CBOSA nie odpowiada, `szukaj` i `sygnatura` oddają listę z kopii zamiast błędu. Wynik zaczyna się od
  ostrzeżenia: stan na dzień pliku, bez orzeczeń opublikowanych później i bez ok. 3% pozostałych, których
  plik NSA nie zawiera; kompletność niepotwierdzona.
- Każdy wynik `szukaj`, `sygnatura` i `orzeczenie` zaczyna się wierszem `Pokrycie:`, a w `--json` ma pole
  `pokrycie`: `cbosa`, `cbosa+kopia`, `kopia` albo `pamiec`. Uwaga dla skryptów czytających wynik tekstowy:
  to nowy pierwszy wiersz także wtedy, gdy kopii nie ma. Nowe pola JSON: `trafienia_cbosa`,
  `trafienia_kopia`, `stan_kopii`, przy pozycjach `numer`, `w_kopii`, `ma_uzasadnienie_w_kopii`, `konczace`,
  w `orzeczenie` `numer` i `prawomocnosc_potwierdzona`. Dotychczasowe pola zostały bez zmian.
- Kod wyjścia 1 („nie ma orzeczenia”) pada tylko po zerze potwierdzonym przez CBOSA. Zero w kopii, numer
  rekordu spoza kopii i brak frazy `--fragment` w treści z kopii dają kod 2 z komunikatem „brak
  NIEPOTWIERDZONY”.
- `orzeczenie` przyjmuje oprócz `doc_id` także `numer` rekordu z kopii (np. `lu66323-87817`) i oddaje pełną
  treść bez sieci. Plik NSA nie ma prawomocności, więc taka treść ma „Prawomocność: NIEPOTWIERDZONA”.
  `--potwierdz` odszukuje w CBOSA stronę tego samego rekordu (po sygnaturze i numerze rekordu) i pokazuje ją
  z prawomocnością. `--strict` robi to zawsze i bez udanego potwierdzenia blokuje wynik.
- Treść orzeczenia z kopii pokazuje orzeczenia powiązane w obie strony, z numerami do `orzeczenie <numer>`:
  orzeczenia spraw wskazanych przez tę sprawę, spraw wskazujących na nią i spraw wskazujących to samo co
  ona. Plik NSA zapisuje część powiązań tylko przy jednej sprawie, więc bez tego orzeczenie WSA nie
  pokazywałoby orzeczeń NSA w swojej sprawie. Przy orzeczeniu WSA z powiązanym wyrokiem NSA jest ta sama
  UWAGA co dla strony CBOSA („NSA mógł je uchylić”).
- Fraza w kopii: wszystkie słowa naraz, z odmianą przybliżoną regułą końcówek (`pozwolenie` → „pozwol…”,
  `podatku` → „podat…”, `złe` → zły, złych…). Tekst w cudzysłowie to te same słowa bezpośrednio po sobie,
  każde z odmianą — tak działa też CBOSA. Frazę w cudzysłowie silnik sprawdza w 3000 najnowszych orzeczeń
  zawierających jej słowa; gdy jest ich więcej, wynik mówi, od której daty sprawdzono, i podaje `--do` na
  starsze. Te same reguły odmiany stosują w kopii filtry `--haslo` i `--akt`.
- Wynik z samej kopii dla frazy i filtrów `--haslo`, `--akt`, `--przepis`, `--z-uzasadnieniem` ma UWAGA
  o świeżych orzeczeniach: w pliku NSA ponad połowa orzeczeń z ostatnich dwóch miesięcy nie ma jeszcze
  uzasadnienia, haseł ani powołanych przepisów, więc takie zapytanie ich nie znajdzie.
- `--zrodlo auto|siec|kopia` wybiera źródło dla jednego zapytania; domyślne `auto` opisują punkty wyżej.
- Wiek kopii: powyżej 8 dni każdy wynik z kopii ma ostrzeżenie, powyżej 14 dni `--strict` blokuje listę
  z samej kopii. `baza aktualizuj` buduje kopię od nowa, gdy NSA wyda nowszy plik pełny. Aktualizacji
  z plików przyrostowych jeszcze nie ma — NSA żadnego nie opublikował, więc ich format jest nieznany.
- Sygnatura, którą plik NSA zna jako sprawę bez żadnego orzeczenia, daje osobny komunikat („w pliku NSA jest
  sprawa, ale nie ma żadnego jej orzeczenia — plik najpewniej je pominął”) i kod 2. `baza stan` podaje
  liczbę takich spraw (65 330).
- Gdy CBOSA nie odpowiada, a `orzeczenie <doc_id>` nie ma wpisu w pamięci podręcznej, komunikat podpowiada
  wyszukanie po sygnaturze w kopii (plik NSA nie zawiera `doc_id`).
- Treść z kopii ma wiersz `Źródło: CBOSA (NSA), plik bazy z dnia …` — tego wymagają warunki ponownego
  wykorzystywania ogłoszone przez NSA.
- Serwer plików NSA wysyła niepełny łańcuch certyfikatów TLS. Silnik ma brakujący certyfikat pośredni
  wbudowany i weryfikuje połączenie; `CBOSA_INSECURE_TLS=1` serwera plików nie dotyczy.
- Pamięć podręczna: każde orzeczenie pobrane z CBOSA zweryfikowanym połączeniem jest zapisywane lokalnie
  (limit 200 MB, `CBOSA_PAMIEC_MB`; wyłącznik `CBOSA_BEZ_PAMIECI=1`). Gdy CBOSA nie odpowiada,
  `orzeczenie <doc_id>` i `sygnatura` oddają zapis z datą pobrania i ostrzeżeniem. Pamięć nie odpowiada na
  `szukaj`, a `--strict` jej nie zwraca.
- Dane lokalne leżą w `~/.prawo-pl-cbosa` (zmienne `CBOSA_DANE`, `CBOSA_BAZA`). Silnik nie tworzy tego
  katalogu, dopóki nie pobierze pierwszego orzeczenia albo nie zacznie budowy kopii.
- `--help` opisuje każdą komendę i argument `fraza`.

### CBOSA — poprawki odczytu strony orzeczenia

- `orzeczenie <doc_id>` oddaje sekcję „Zdanie odrębne” (`## Zdanie odrębne`, w JSON `odrebne`). Do wersji
  2.7.2 silnik czytał ze strony tylko tezy, sentencję i uzasadnienie, a zdanie odrębne pomijał bez
  ostrzeżenia. Wykryło to porównanie stron CBOSA z plikiem NSA, w którym zdanie odrębne ma 1 836 orzeczeń
  (np. `FSK 1107/04`, uchwała `II FPS 1/19`). Z `--fragment` pod oknami stoi wiersz, że orzeczenie ma też
  zdanie odrębne.
- Pole „Skarżony organ” z dwoma organami: strona CBOSA drukuje je ze znakiem `~` pośrodku; silnik podaje
  teraz dwa organy osobno, tak samo jak przy treści z kopii.

### CBOSA — filtry `szukaj` po haśle, akcie, przepisie, prawomocności i uzasadnieniu

- Nowe opcje `--haslo`, `--akt`, `--przepis`, `--prawomocne` albo `--nieprawomocne` i `--z-uzasadnieniem`
  korzystają z pól formularza CBOSA, których silnik dotąd nie wysyłał. Te same kryteria (poza prawomocnością)
  działają w lokalnej kopii.
- CBOSA odpowiada „Nie znaleziono orzeczeń” także wtedy, gdy nie zna podanej wartości. Po zerze silnik pyta
  więc o każdą wartość `--haslo`, `--akt` i `--przepis` osobno; gdy CBOSA nie zna jej wcale, wynik to kod 2
  z podpowiedzią formatu, a nie „zweryfikowane zero”.
- Silnik ostrzega przy filtrach, które po cichu zawężają wynik: `--akt` z ogłoszeniem (ustawa o VAT jako
  `Dz.U. 2004 nr 54 poz 535` — 22 951 trafień, po tytule — 74 361), `--akt` ze skrótem (`kpa` — 2 169,
  `"Kodeks postępowania administracyjnego"` — 261 676) i filtry prawomocności (`--nieprawomocne` obejmuje
  orzeczenia bez oznaczenia, `--prawomocne` je pomija). Liczby z pomiaru na żywej CBOSA 27.12.2026.

### CBOSA — lista wyników

- Pozycje listy mają `numer` rekordu (z `<table id="tab_…">`), ten sam co na stronie orzeczenia i w pliku
  NSA. Po nim silnik paruje listę z kopią.
- Pozycje mają `konczace` i dopisek „(niekończące postępowania)”. CBOSA wyświetla takie orzeczenia bledszym
  kolorem; jej instrukcja podaje, że to orzeczenia nieprawomocne, ale pomiar tego nie potwierdził (10 z 10
  bledszych pozycji ma w pliku NSA `konczace=N`, 26 z 26 pozostałych `T`; lista z filtrem „nieprawomocne”
  wygląda jak lista prawomocnych). Lista nadal nie niesie prawomocności.

### Pomiary (nowa ścieżka odczytu: plik bazy NSA)

Wszystkie pomiary z 27–28.12.2026, na pliku NSA z 23.12.2026 i żywej CBOSA.

- **Kopia a archiwum.** Niezależny skrypt porównał z archiwum wszystkie 2 363 394 orzeczenia i 1 991 023
  sprawy kopii zbudowanej kodem tego wydania: 0 braków, 0 różnic metadanych, 23 635 paczek z treścią
  zgodnych bajt w bajt, 801 371 par w tabeli powiązań zgodnych z polami spraw. 21 zapytań (11 o frazę, 10 po
  polach) dało w kopii te same zbiory co przegląd całego archiwum metodą siłową (od 34 do 200 238 trafień).
- **Plik a CBOSA — liczba orzeczeń** (33 zapytania o liczbę według sądu i roku, daty do 22.12.2026): CBOSA
  2 437 064, plik 2 363 394 — brak 73 670 (3,0%). NSA 7,1% (w rocznikach 2004–2026 od 3,7 do 10,7%), WSA
  w Warszawie 3,2%, WSA w Lublinie 0,2%, orzeczenia sprzed 2004 r. 5,6%.
- **Sprawy bez orzeczeń.** Z 48 spraw, które plik zna bez żadnego orzeczenia (6 warstw według sądu i roku
  wpływu), CBOSA miała orzeczenie w 47.
- **Strony orzeczeń CBOSA a kopia** (180 stron z 18 list: po 40 z okresów „przed 2004” i 2004–2010, po 50
  z 2011–2019 i od 2020 r.; NSA, ośrodki zamiejscowe NSA, WSA; wyroki, postanowienia, uchwały). Numer rekordu
  z listy jest numerem na stronie w 180 ze 180. Plik zawiera 175 z tych orzeczeń (brak 4 z lat 2004–2010
  i 1 z 2011–2019). Dla tych 175: tytuł zgodny w 175, sentencja w 159 ze 159, uzasadnienie w 137 ze 137, tezy
  w 49 z 50 (różnica: jeden zbędny znak „^” w tekście pliku, `OPS 4/03`). Daty, sąd, sędziowie, symbole,
  hasła, treść wyniku, powołane przepisy, publikacje i glosy są zgodne we wszystkich porównanych polach (od
  3 do 175 na pole). „Skarżony organ” różni się w 2 ze 130: strona CBOSA drukuje dwa organy ze znakiem „~”.
  Zdanie odrębne miały 3 strony i silnik go nie czytał; po poprawce treść dwóch stron pobranych ponownie
  zgadza się z plikiem co do znaku.
- **Pole „Sygn. powiązane”** (80 ze 175 orzeczeń ma powiązanie na stronie albo w pliku): te same sygnatury
  w 55; w 20 strona CBOSA nie pokazuje nic, a plik podaje sygnaturę (orzeczenia sprzed 2011 r.); w 5 kopia
  podaje dodatkowo inne sprawy wskazujące tę samą sprawę. Nie było orzeczenia, przy którym strona CBOSA
  podaje sygnaturę nieobecną w kopii. Kopia wymienia wszystkie orzeczenia wskazanej sprawy, strona CBOSA
  bywa, że tylko jedno.
- **Potwierdzanie prawomocności** (`orzeczenie <numer> --potwierdz`; 18 orzeczeń, po 4–5 z każdego z czterech
  okresów): w 18 z 18 silnik odszukał w CBOSA stronę tego samego rekordu i odczytał oznaczenie — 16
  prawomocnych, 1 nieprawomocne, 1 bez oznaczenia.
- **Zapytania po polach** (31: sąd, rodzaj, symbol, organ, sędzia, sygnatura, hasło, akt, przepis,
  uzasadnienie): liczba trafień w kopii nigdy nie przekroczyła liczby CBOSA. Z 275 pozycji pierwszych stron
  CBOSA plik zawiera 261, a wynik kopii 256; pięciu brakujących nie znalazły dwa zapytania po akcie
  i przepisie o orzeczenia z drugiej połowy 2026 r. (6 z 9 i 8 z 10), którym plik nie nadał jeszcze
  powołanych przepisów.
- **Frazy** (pozycje pierwszych stron CBOSA obecne w pliku razem z uzasadnieniem): 30 fraz, na których
  regułę odmiany dobierano — 183 ze 183; 24 frazy kontrolne — 191 z 201 (95%), a po dodaniu form słów
  3-literowych, dobranym już na tej próbie, 199 z 201 (99%). Pierwsza wersja reguły (cudzysłów dosłownie,
  słowa bez dwóch ostatnich liter) znajdowała 72% i 48%. Liczba trafień w kopii: od 0,83 do 2,79 liczby
  CBOSA, mediana 0,97; przy 9 z 54 fraz zadziałał limit 3000 sprawdzanych orzeczeń.
- **Świeże orzeczenia w pliku:** bez haseł i powołanych przepisów jest 74% orzeczeń z grudnia 2026 r., 43%
  z listopada i 26% z października (starsze miesiące ok. 20%); bez uzasadnienia 77%, 51% i 30%.
- **Powiązania:** w próbie 3000 spraw NSA sprawa WSA wskazywała z powrotem w 84%. Odczyt orzeczenia z kopii
  razem z powiązaniami trwa poniżej 0,1 s.
- **Budowa:** z archiwum na dysku 10 min 23 s, szczyt pamięci 0,6 GB. Prosto z serwera NSA (9–14 MB/s)
  budowę przerwano po 4 min i wznowiono: `baza stan` pokazał kopię jako niegotową, zapytania działały jak
  bez kopii, a wznowiony przebieg trwał 19 min 57 s. Kopia z sieci miała te same rekordy i paczki z treścią
  co kopia z pliku (porównanie wykonane przed dodaniem tabeli powiązań).
- **Awaria CBOSA** (odcięty dostęp do `orzeczenia.nsa.gov.pl`): `szukaj`, `sygnatura` i `orzeczenie <numer>`
  oddają wynik z kopii z ostrzeżeniem, zero daje kod 2, `--strict orzeczenie` blokuje.
- **Testy:** 170 nowych testów bez sieci (117 → 287), na Pythonie 3.8, 3.9 i 3.15.

### Znane problemy

- Do `docs/znane-problemy.md` doszły: luki pliku NSA względem CBOSA, sprawy bez orzeczeń, niepełne świeże
  orzeczenia, brak prawomocności i części uzasadnień w pliku, opóźnienie kopii, przybliżona odmiana wyrazów
  w kopii, różnice pola „Sygn. powiązane” między plikiem a stroną CBOSA, pominięte dotąd zdanie odrębne
  (naprawione), pułapki filtrów formularza CBOSA, nieścisła instrukcja CBOSA o bledszym kolorze, niepełny
  łańcuch certyfikatów serwera plików i awaria CBOSA z 27.12.2026.

### Dokumentacja i zasady projektu

- `SKILL.md` skilla CBOSA opisuje wiersz `Pokrycie:` i zasady dla modelu: „nie ma orzeczenia” tylko po
  kodzie 1, wynik z kopii z zastrzeżeniem, prawomocność do potwierdzenia przed zacytowaniem, kopia tylko za
  zgodą użytkownika. `references/api.md` opisuje plik NSA, kopię, regułę odmiany z pomiarami i nowe pola
  formularza; zdanie, że NSA nie udostępnia zrzutów danych, jest usunięte. README ma opis kopii i host
  `baza-orzeczenia.nsa.gov.pl` w wymaganiach.
- `AGENTS.md`: nowa sekcja „Podział pracy” — analiza, pomiary, przegląd, dokumentacja i wydanie w sesji
  głównej, implementacja kodu i testów przez agentów uruchamianych przez sesję główną.

## 2.7.2 — 2026-12-14

### ELI — wyszukiwanie, gdy zapora Sejmu odrzuca wyszukiwarkę (zgłoszenie #26)

Zgłosił mwatola-glitch (#26): 8.12.2026 przez około dwie godziny `szukaj` kończyło się dla każdej frazy
komunikatem zapory „Request Rejected”, choć `tj`, `tekst` i `meta` działały. 14.12.2026 blokady nie udało się
odtworzyć (dwie niezależne sieci, pięć różnych nagłówków User-Agent), więc jej przyczyna pozostaje nieustalona.
Limit żądań API (60 na sekundę) jest wspólny dla wszystkich adresów i tej blokady nie tłumaczy. Poprawione
jest to, jak narzędzie na nią reaguje.

- Komunikat po odrzuceniu przez zaporę nie radzi już „Spróbuj ponownie; do pojedynczego artykułu użyj: tekst
  <syg> --fragment”. Ta wskazówka dotyczyła tylko pobierania tekstu, a pojawiała się przy każdej komendzie.
  Teraz komunikat mówi, że to blokada po stronie serwera, a nie brak danych, i że natychmiastowe ponowienie
  zwykle nic nie zmienia. Kod wyjścia 2 bez zmian.
- `szukaj` z `--rok RRRR` działa także wtedy, gdy wyszukiwarka jest odrzucana albo nie odpowiada: narzędzie
  pobiera listę aktów rocznika (Dz.U. i M.P. albo tylko `--wyd`) i filtruje tytuły tą samą regułą co
  wyszukiwarka. Wynik zaczyna się od `UWAGA: … WYNIK ZASTĘPCZY`, a w `--json` ma klucz `trybZastepczy`
  z przyczyną i użytymi listami. `--typ`, `--limit` i `--offset` działają jak zwykle, podpowiedź o akcie
  bazowym dalej na liście też. `--strict` takiego wyniku nie blokuje — jest oznaczony, a lista rocznika jest
  sprawdzana pod kątem kompletności.
- `--haslo` i `--obowiazujace` wykluczają tryb zastępczy, bo lista rocznika nie ma haseł ani informacji
  o obowiązywaniu. Wtedy, tak jak bez `--rok`, narzędzie kończy się kodem 2 i mówi, co zrobić: podać `--rok`
  bez tych opcji albo ustalić sygnaturę w wyszukiwarce ISAP i użyć `tj <sygnatura>`.
- Zero trafień w trybie zastępczym daje kod 1 z dopiskiem, że to wynik z listy rocznika. Gdy nie uda się
  pobrać także listy rocznika, kod 2 z oboma błędami — bez wyniku częściowego.
- Pomiar reguły (nowa ścieżka odczytu): wyszukiwarka dopasowuje każdy wyraz frazy jako fragment tytułu,
  w dowolnej kolejności, bez względu na wielkość liter, z polskimi znakami; znaki `*` `,` `.` `;` usuwa.
  Tryb zastępczy porównano z wyszukiwarką na 198 zapytaniach z 15 roczników: 1918–1999 — 66 (Dz.U. 1925, 1964,
  1994; M.P. 1936, 1975, 1997), 2000–2011 — 66 (Dz.U. 2003, 2009; M.P. 2005, 2011), od 2012 r. — 66 (Dz.U. 2014,
  2021, 2026; M.P. 2016, 2024). Zbiór trafień, kolejność i strona z `--offset` były zgodne w 198 z 198 zapytań
  (przy ponad 500 trafieniach, 39 zapytań, porównano liczbę i pierwsze 500 pozycji).
- 19 nowych testów bez sieci.

### ELI — `meta`: ostrzeżenie, gdy pole „Adres” nie zgadza się z identyfikatorem aktu

- W 21 aktach (17 z innym numerem zeszytu, 4 z inną pozycją; wszystkie sprzed 1998 r.) pole `displayAddress`
  z API podaje inne liczby niż adres ISAP i ELI tego samego aktu — np. `WMP19960650599` ma „M.P. 1996 nr 65
  poz. 655”. `meta` wypisywała to pole w wierszu „Adres:” bez komentarza, a w wierszu „Cytat:” podawała tę
  samą wątpliwą liczbę jako „urzędową formę w piśmie”. Teraz pod wierszem „Adres:” jest `UWAGA` z numerem
  i pozycją z adresu ISAP oraz informacją, że akt wskazano po ELI, a wiersz „Cytat:” ma dopisek „NIEPEWNY”
  zamiast „urzędowa forma w piśmie”. Kod wyjścia i `--json` bez zmian.
- Sprawdzone na żywym API na wszystkich 67 aktach z nietypowym polem: 21 ostrzeżeń, 46 aktów z samym
  nietypowym zapisem („poz.115”, „nr n86”) bez ostrzeżenia, 8 zwykłych aktów bez ostrzeżenia.

### ELI — tekst z PDF: ukośny znak wodny „www.rcl.gov.pl” (akty ogłoszone 2012–2016)

PDF aktów ogłoszonych w Dz.U. i M.P. od 2012 r. do około 20.10.2016 ma na każdej stronie ukośny napis
„www.rcl.gov.pl” (Dz.U. 2016 poz. 1733 jeszcze go ma, poz. 1734 już nie; M.P. 2016 poz. 994 ma, poz. 995 nie).
Dotyczy to aktów bez HTML w API, które `tekst` czyta z PDF (np. M.P. 2013 poz. 200). Lista znanych problemów
opisywała tylko okruchy napisu. Przy naprawie wyszło, że znak przestawia też wiersze strony.

- Okruchy napisu („ww”, „w.”, „rcl”, „l.g”, „ov”, „.pl”) nie trafiają już do tekstu. Dotąd stały jako osobne
  akapity, wklejały się w wyrazy („duszpasterw. skie”, „przeznaczorcl nego”) i zasłaniały treść przypisów.
- Wiersze strony ze znakiem stoją w swojej kolejności. Dotąd numery punktów odrywały się od treści („2) 3) 4) 5)”
  nad listą w Dz.U. 2016 poz. 1), a w Dz.U. 2013 poz. 872 treść pkt 3 trafiała do przypisu 1 — bez ostrzeżenia.
  Teraz strona ze znakiem jest czytana z pominięciem tekstu ukośnego (`pdftotext -nodiag`), a wynik przechodzi
  kontrolę znak po znaku: poza napisem znaku wodnego i jednym–dwoma pierwszymi słowami pieczęci podpisu
  elektronicznego nie może ubyć ani przybyć żaden znak.
- Strona, której tak odczytać się nie da (obrócona, przycięta do notek marginesu, różnica w kontroli znaków,
  `pdftotext` bez opcji `-nodiag`), dostaje `UWAGA: … strona ze znakiem wodnym „www.rcl.gov.pl”, którego nie
  dało się wyłączyć z odczytu … wiersze strony mogą być przestawione` z powodem, a `--strict` blokuje taki wynik
  (kod 2). Okruchy są na niej usuwane z tekstu zwykłego.
- Skutek uboczny: z pieczęci podpisu elektronicznego na początku tekstu („Dokument podpisany przez … Data: …”)
  znika pierwsze słowo albo dwa. Pieczęć nie jest treścią aktu.
- Pomiar (zmiana ścieżki odczytu):
  - zasięg — 90 PDF, po 3 na rok i wydawcę z lat 2012–2026: znak jest w latach 2012–2016 u obu wydawców, od
    2017 r. w żadnym;
  - 29 PDF ze znakiem (153 strony): wszystkie strony przeszły kontrolę znaków; okruchów w wyniku było 870, jest 0;
    wiersze były przestawione w 14 PDF (75 miejsc), po zmianie w żadnym — wynik jest identyczny z odczytem
    wzorcowym bez tekstu ukośnego w 29 z 29 PDF; odsyłaczy z dopiskiem „treści przypisu nie odnaleziono” było 62
    w 11 PDF, po wszystkich zmianach tego wydania nie ma żadnego (56 usunęła naprawa znaku wodnego, 6 — naprawa
    dopisku „Ostatnia pozycja”, opisana niżej);
  - PDF bez znaku — 93 (1990–1999: 10, 2000–2011: 11, od 2012 r.: 72): sama naprawa znaku wodnego nie zmieniła
    ich wyniku ani o bajt względem wersji 2.7.1 (poprawki przypisów z następnej sekcji mierzono osobno);
  - niezależne źródło urzędowe — 34 akty Dz.U. z lat 2012–2016, które mają także HTML w API (2012: 4, 2013: 12,
    2014: 2, 2015: 8, 2016: 8; 45 435 słów): odsetek słów HTML odnalezionych w tekście z PDF w tej samej kolejności
    wzrósł z 95,94% do 96,35%, liczba ciągłych zgodnych fragmentów spadła z 734 do 209 (mniej fragmentów to mniej
    przestawień), wierszy-okruchów było 1366, jest 0. W żadnym akcie odsetek nie spadł. Reszty do 100% (nagłówki
    stron, tabele, załączniki podawane inaczej w HTML i w PDF) nie analizowano słowo po słowie. W 2 z 34 aktów
    (Dz.U. 2013 poz. 250, Dz.U. 2016 poz. 1277) 5 stron obróconych dostało opisane wyżej ostrzeżenie.
- Nie sprawdzono innej wersji `pdftotext` niż poppler 26.10; gdyby pomijała inne słowa, kontrola znaków odrzuci
  stronę i narzędzie ostrzeże.
- 12 nowych testów bez sieci.

### ELI — tekst z PDF: przypisy na pierwszej i ostatniej stronie aktu

- Ostatnia strona aktu zmieniającego bywa zbudowana tak: ostatni punkt wyliczenia („6) pkt 9.1. otrzymuje
  brzmienie: …”), potem „§ 2. Rozporządzenie wchodzi w życie…” i podpis. Narzędzie brało całą taką stronę za
  przypis 6 „bez odsyłacza”, więc przepis o wejściu w życie znikał z treści aktu (Dz.U. 2012 poz. 1, s. 2 PDF).
  Ostrzeżenie było, ale mówiło o przypisie. Teraz taka strona jest treścią. Warunki są trzy naraz: pierwszy
  punkt zaczyna się małą literą albo znakiem „§”, żaden numer nie ma na stronie odsyłacza, a w bloku stoi nagłówek
  nowej jednostki („§ N.” albo „Art. N.”, nie w cudzysłowie). W próbie 102 PDF od 2012 r. był to 1 akt.
- Sprawdzone: 122 PDF (93 bez znaku wodnego i 29 ze znakiem) — wynik identyczny co do bajta poza Dz.U. 2012 poz. 1;
  13 tekstów jednolitych i obwieszczeń z 476 przypisami (m.in. k.p. Dz.U. 2026 poz. 1245, k.p.c. Dz.U. 2026
  poz. 468) — bez zmian. 4 nowe testy bez sieci.
- Nie obejmuje strony, na której po ostatnim punkcie stoi tylko podpis (bez „§ N.”/„Art. N.”), ani punktu
  zaczynającego się wielką literą — to zostaje w „przypisie bez odsyłacza” z ostrzeżeniem.
- Ostatni akt rocznika ma pod przypisami pierwszej strony dopisek wydawcy „*) Ostatnia pozycja w RRRR r.”.
  Narzędzie brało ten dopisek za blok przypisów, więc właściwych przypisów nie rozpoznawało: przy odsyłaczach
  stało „treści przypisu nie odnaleziono”, a treść przypisów zostawała w ostatnim przepisie strony („2) sprzęt
  agrolotniczy. 1) Minister Rolnictwa…” — Dz.U. 2013 poz. 1742). Narzędzie przy tym ostrzegało. Teraz dopisek
  nie bierze udziału w rozpoznawaniu przypisów i stoi w tekście jako osobny akapit.
- Sprawdzone na 26 aktach z tym dopiskiem (ostatnie pozycje Dz.U. 2013–2024 i M.P. 2012–2025): w 7 przypisy są
  teraz rozpoznane (13 odsyłaczy bez treści → 0), w 13 dopisek nie dokleja się już do przypisu ani do podpisu
  („Prezes Rady Ministrów: B. Szydło *) Ostatnia pozycja w 2015 r.”), 6 bez zmian. 114 pozostałych PDF z próby —
  wynik identyczny co do bajta. 5 nowych testów bez sieci.
- Zostaje M.P. 2025 poz. 1317, s. 2 PDF: nagłówek strony załącznika jest nałożony na inny tekst i przypisy 1–2
  nie są rozpoznawane (narzędzie ostrzega). W próbie 112 PDF od 2012 r. przypisy bez treści zostały w 5 aktach —
  lista w `docs/znane-problemy.md`, sekcja 2.

### Dokumentacja

- `docs/znane-problemy.md`: nowy punkt o zaporze odrzucającej wyszukiwarkę aktów (sekcja 5), znak wodny
  „www.rcl.gov.pl” przeniesiony do naprawionych, nowy punkt o stronach ze znakiem, których nie da się odczytać bez
  niego, i lista aktów z przypisami bez treści (sekcja 2), reakcja `meta` na rozbieżne pole „Adres” (sekcja 3),
  zakres niesprawdzony przy znaku wodnym (sekcja 4).
- `references/api.md`: zmierzona reguła, według której wyszukiwarka dopasowuje tytuł; limit żądań API (60 na
  sekundę, wspólny dla wszystkich adresów); adres `/text.html/{tree}` zwracał 14.12.2026 pustą treść z kodem 200
  (wcześniej opisany jako blokowany przez zaporę) — nadal nie nadaje się do użytku, pojedynczy przepis daje
  `tekst --fragment`; opis odczytu stron z ukośnym znakiem wodnym.
- `SKILL.md` i README: co zrobić, gdy `szukaj` kończy się „Request Rejected”; strona ze znakiem wodnym
  niewyłączonym z odczytu na liście miejsc, które blokuje `--strict`.

## 2.7.1 — 2026-12-05

### ELI — sygnatury aktów (zgłoszenie #24)

Błędy zgłosił TomMajo (#24); przy ich sprawdzaniu wyszły dwa dalsze, opisane niżej.

- Sygnatura, w której numer pozycji jest równy rokowi, jest rozpoznawana: `tj DU 2019 2019` i `tj DU/2019/2019`
  (Prawo zamówień publicznych) dawały „Nie rozpoznano sygnatury”, działała tylko forma z „poz.”. Dotyczyło
  13 aktów Dz.U. z lat 2002–2005 i 2015–2023, m.in. tekstu jednolitego Dz.U. 2021 poz. 2021. Samo `DU 2019`
  jest nadal odrzucane.
- Adres ISAP (`WDU20190002019`) działa we wszystkich komendach. API przyjmuje go tylko przy metadanych aktu,
  a tekst, odniesienia i struktura pod tym adresem dają 404, choć akt istnieje. Dotąd:
  - `tj`, `odniesienia` i `tekst` kończyły się „BŁĄD HTTP 404”;
  - `meta` kończyła się kodem 0, także z `--strict`, ale bez orzeczeń TK (k.s.h., `WDU20240000018`: brakowało
    4 wyroków), z niedziałającym linkiem „Tekst HTML” i podpowiedzią `tj WDU…`, która kończyła się 404;
  - `struktura` podawała „Brak struktury” z kodem 1 (sprawdzony brak) dla aktu, który strukturę ma.

  Teraz narzędzie jednym zapytaniem odczytuje z metadanych identyfikator ELI aktu i dalej używa jego.
  Wynik `meta WDU20240000018` jest identyczny z `meta DU 2024 18`. Nieistniejący adres ISAP daje kod 2
  z opisem budowy adresu.
- Numer zeszytu dziennika („nr”) jest uwzględniany. Dotąd był pomijany, a 21 aktów M.P. (1946: 19, 2000: 2)
  ma ten sam numer pozycji co akt z innego zeszytu: `meta "M.P. 2000 nr 22 poz. 469"` zwracała uchwałę Sejmu
  z nr 23 zamiast komunikatu Prezesa GUS z nr 22 (kod 0, bez ostrzeżenia). Teraz:
  - `"M.P. 2000 nr 22 poz. 469"`, `WMP20000220469` i `MP/2000/0220469` wskazują właściwy akt;
  - sama pozycja, która należy do kilku aktów (`"M.P. 2000 poz. 469"`, `MP 1946 90` — trzy akty), daje kod 2
    z listą kandydatów i gotowymi sygnaturami zamiast jednego aktu wybranego po cichu przez API;
  - numer zeszytu, którego nie ma w API (literówka, „nr” przy roczniku od 2012 r.), nie blokuje wyniku,
    gdy pozycja w roczniku jest jedna — narzędzie wypisuje `UWAGA` z adresem pokazanego aktu;
  - przy sygnaturze sprzed 2012 r. bez numeru zeszytu narzędzie wykonuje jedno dodatkowe zapytanie, żeby
    sprawdzić, czy pozycja jest jedna; gdy się to nie uda, wypisuje `UWAGA`, a `--strict` przerywa (kod 2).
    Sygnatury od 2012 r. nie wymagają dodatkowego zapytania.
- Pomiar: wszystkie roczniki Dz.U. i M.P. 1918–2026 z list API (218 list, 165 135 aktów) — w Dz.U. żadna
  pozycja się nie powtarza, w M.P. powtarza się u 21 aktów. Po poprawce: 344 losowe akty z trzech epok
  (1918–1999: 152, 2000–2011: 96, od 2012 r.: 96) podane jako adres ISAP, jako „nr … poz. …” (248 aktów
  sprzed 2012 r.) i jako sama pozycja — we wszystkich 936 próbach narzędzie wskazało akt o tym samym ELI co
  lista rocznika w API; 21 aktów z powtórzoną pozycją: adres ISAP, „nr … poz. …” i ELI wskazują właściwy akt
  (63/63), sama pozycja daje odmowę z kandydatami (21/21).
- Testy offline: 18 nowych w `tools/test_eli.py` (302), m.in. brak zapytań pod `/acts/W…/` z podzasobem
  i brak zapytań sieciowych dla sygnatur od 2012 r.

### UODO

- Sygnatura decyzji, w której numer sprawy jest równy rokowi (np. `DKN.5130.2025.2025`), daje poprawny
  identyfikator. Dotąd numer sprawy wypadał z niego razem z rokiem (`…:2025:dkn_5130`), więc decyzja nie
  zostałaby znaleziona. W portalu UODO nie ma dziś takiej sygnatury (sprawdzone 4.12.2026), błąd nie dotknął
  żadnej istniejącej decyzji.

### Znane problemy

- `docs/znane-problemy.md`: dopisane dwa błędy w danych API ELI — pole z adresem do wyświetlenia
  (`displayAddress`) podaje w 21 aktach inny numer zeszytu (17) albo pozycję (4) niż adres ISAP i ELI, a 21 innych aktów
  M.P. dzieli numer pozycji z innym aktem — oraz wiersz o błędach sygnatur w wersjach do 2.7.0.

### Dokumentacja

- `docs/instalacja-claude-desktop.html`: kontrast tekstu spełnia WCAG AA (4,5:1) w obu motywach. W ciemnym
  motywie biały napis na przycisku „Install” miał 2,96:1 (teraz ciemny napis, 6,24:1), a tekst w tabeli
  „Objaw / Przyczyna” zostawał ciemny na ciemnym tle (1,17:1; zmierzone przy pliku otwartym wprost, bez
  doctype, z ciemnym motywem ustawionym atrybutem `data-theme`).
  W jasnym motywie znacznik „✓ Installed” miał 4,21:1 (teraz 4,96:1); szary tekst pomocniczy i komentarze
  w blokach kodu dostały zapas (4,61 → 4,96). Pomiar w przeglądarce: 157 węzłów tekstu, w obu motywach żaden
  poniżej 4,5:1.

## 2.7.0 — 2026-11-20

### Nowy skill: prawo-pl-eureka — interpretacje podatkowe z bazy EUREKA (MF)

Plugin zgłosił i napisał matt08 (PR #22); poprawki po recenzji są już w opisie niżej.

- Nowy, dziewiąty plugin `prawo-pl-eureka` (silnik `eureka.py`, tylko biblioteka standardowa). Czyta bazę
  EUREKA Ministerstwa Finansów (eureka.mf.gov.pl): interpretacje indywidualne od 2007 r., interpretacje ogólne,
  zmiany interpretacji, interpretacje JST, objaśnienia podatkowe, WIS, WIA, pisma i wytyczne MF. Komendy:
  - `szukaj` — fraza (z odmianą słów), `--dokladnie`, `--kategoria` (aliasy; domyślnie wszystkie rodzaje
    interpretacji), `--od/--do` (data wydania), `--sygnatura` (fragment), `--aktualne`, `--sort data|najstarsze|trafnosc`;
  - `sygnatura` — dokładne dopasowanie, a przy braku trafienia częściowe;
  - `tresc` — po ID albo sygnaturze: metadane z etykietami (organ, przepisy, słowa kluczowe), blok „Stan”,
    pełna treść, `--fragment`, `--pdf` (urzędowy eksport);
  - `kategorie` — słownik kategorii na żywo.
- API EUREKA nie ma publicznej dokumentacji MF. Silnik korzysta z backendu strony (`/api/public/v1`), sprawdza
  kształt każdej odpowiedzi i przy niezgodności kończy się kodem 2. Kody wyjścia 0/1/2 jak w pozostałych
  silnikach; HTTP 500 wyszukiwarki (zły filtr, głęboka strona) to kod 2, nie „brak wyników”. Z `--json` uwagi
  idą na stderr, stdout zostaje czystym JSON-em (jak w `cbosa.py`).
- Status „Aktualna” w EUREKA nie wyklucza uchylenia: 0112-KDIL2-2.4011.893.2025.2.AA ma status „Aktualna”,
  a komentarz BIP mówi o uchyleniu wyrokiem WSA w Poznaniu (I SA/Po 763/26). `tresc` zaczyna taką informację
  od „!!! INFORMACJA PODWAŻONA”, podaje sygnaturę wyroku z zapytaniem `cbosa.py sygnatura`, dokument
  zmieniający (`INFORMACJA_ZMIENIAJACA`) i dokumenty, które wskazują ją jako zmienianą (wyszukiwanie odwrotne).
  Listy wyników mają znacznik „!!!”.
- Stan prawny w `tresc` pochodzi z dwóch miejsc: z etykiet wyszukiwarki i z identyfikatorów w samym dokumencie
  (komentarz BIP spoza dwóch neutralnych, status inny niż „Aktualna”). Gdy wyszukiwarka nie zwróci wiersza
  metadanych dokumentu albo zwróci wiersz innego ID, wynik to kod 2 — silnik nie pokazuje treści bez stanu.
- `--strict` w `tresc` blokuje informację uchyloną, zmienioną, wygaszoną, nieaktualną, bez treści albo bez
  statusu (ani w wyszukiwarce, ani w dokumencie); „potwierdzona prawomocnym wyrokiem” przechodzi. Przechodzi
  też komentarz „WIS nie wygasł 1 stycznia 2023 r. …” — w obu brzmieniach, w jakich zwraca go wyszukiwarka
  („nie wygasł” i „nie wygasła”); ma go 1563 WIS ze statusem „Aktualna” (2026-11-19).
- Sygnatury: filtr EUREKA dopasowuje fragment i rozróżnia wielkość liter, a sygnatury interpretacji JST mają
  litery mieszane (`Fn-II-2.310.1.2026.AB` → 1 trafienie, `FN-II-2.310.1.2026.AB` → 0). `sygnatura` i `tresc`
  pytają o zapis podany, zapis wielkimi literami i fragment bez liter, a wynik porównują bez rozróżniania
  wielkości liter — także wtedy, gdy wcześniejsze zapytanie trafiło częściowo w inny dokument. Pole sygnatury
  z kilkoma sygnaturami po średniku jest porównywane po każdej. Brak dokładnego trafienia to kod 1 tylko
  wtedy, gdy jest zweryfikowany; kod 2 (nie „brak”), gdy trafień jest więcej niż pobrane 100 albo gdy sygnatura
  z literami nie ma fragmentu bez liter z co najmniej 4 cyframi. `szukaj --sygnatura` przekazuje fragment bez
  zmian — tam wielkość liter nadal ma znaczenie (`docs/znane-problemy.md`).
- Kategorie: aliasy `zmiana-wis`, `uchylenie-wis`, `zmiana-wia`, `uchylenie-wia` i grupy `wis-wszystkie`,
  `wia-wszystkie`; przy zerze wyników z filtrem kategorii silnik podpowiada `--kategoria wszystko`.
- Daty z `/informacje/{ID}` są znacznikami UTC (`2026-03-08T23:00:00Z` = 9 marca w Polsce). Silnik przelicza
  je na czas polski (CET/CEST, bez tzdata); obcięcie do daty przesuwałoby ją o dzień.
- Przypisy z edytora Word (`<sup>[1]</sup><sup>)</sup>`) są oddawane jako „[1]”; zwykły indeks górny („m2”)
  zostaje bez nawiasów.
- Wyszukiwarka zwraca najwyżej 10 000 pierwszych pozycji (`page × size ≥ 10 000` → HTTP 500). Silnik odrzuca
  takie zapytanie przed wysłaniem i każe zawęzić je datami.
- Porównanie z urzędowym eksportem PDF tego samego dokumentu (`pdftotext -layout`): 33 dokumenty z lat 2008–2026: 26 interpretacji indywidualnych (co najmniej jedna z każdego okresu 2008, 2011–2012, 2014–2016, 2018, 2021–2026), 2 zmiany interpretacji, 2 interpretacje JST, interpretacja ogólna, objaśnienia podatkowe, WIS. Miara: odsetek słów treści z API, które występują w tej samej kolejności w tekście PDF (difflib). Minimum 99,95%, mediana 100%, średnia 99,99%. Nadmiar słów w PDF to metryka eksportu (nagłówki, stopki). Sygnatura i data wydania (po przeliczeniu UTC na czas polski) są w PDF w 33 z 33 przypadków. Eksport PDF nie odpowiedział w 120–400 s w 9 z 42 prób — te próbki pominięto, nie dobierano nowych.
- Ograniczenie tego pomiaru: eksport PDF pochodzi z tego samego systemu MF, więc potwierdza zamianę HTML na
  tekst, a nie dane źródła. Próba porównania z załącznikami PDF starszych interpretacji nie dała niezależnego
  źródła: w 6 z 6 pobranych dokumentów z lat 2007–2016 (ITPP1/443-28/07/AW, IBPBI/2/423-1176/08/PC,
  IPPP1-443-1835/08-6/S/JF, ITPP1/443-790/12/IK, ILPB2/436-27/13-2/MK, IBPB-2-1/4515-165/15/MCZ) załącznik to
  skan wniosku ORD-IN, a nie interpretacji (OCR `tesseract -l pol`, 300 dpi: nagłówek formularza w każdym,
  sygnatury interpretacji w żadnym; wspólne słowa z treścią 6–53% — to stan faktyczny przepisany z wniosku).
  Siódmy dokument (IPPP1/4512-1158/15-2/RK) pominięto: nie miał załącznika PDF albo treści HTML. Treści interpretacji nie porównano więc
  z niezależnym źródłem urzędowym; punkt pozostaje w `docs/znane-problemy.md`. Dokumentacja skilla nie nazywa
  już załączników „skanem interpretacji”.
- Kontrola na żywym API (2026-11-19 i 2026-11-20): `tresc --strict` przepuszcza dokument bez komentarzy
  (ID 718641), z komentarzem „potwierdzona prawomocnym wyrokiem” (640493, 367854) i WIS z komentarzem „nie
  wygasł” (524854), blokuje uchylony wyrokiem (682533) i zmieniony przez Szefa KAS (669739);
  `sygnatura FN-II-2.310.1.2026.AB` i `sygnatura fn-ii-2.310.1.2026.ab` zwracają dokument 715247,
  a `sygnatura COP-13/31101/1360/GWA/26` — dokument 719482 z dwiema sygnaturami w polu. Ta kontrola wykryła
  drugie brzmienie etykiety „WIS nie wygasł” — testy offline go nie zawierały.
- `SKILL.md` opisuje ochronę z interpretacji brzmieniem art. 14k § 1 Ordynacji podatkowej („nie może szkodzić
  wnioskodawcy”). `docs/instalacja-claude-desktop.html`: dziewięć skilli i odznaka `prawo-pl-eureka`.
- Testy offline: `tools/test_eureka.py` (59 testów, także na Pythonie 3.8). README, `docs/znane-problemy.md`,
  walidator i oba katalogi marketplace uwzględniają nowy plugin.

## 2.6.0 — 2026-11-13

### ELI — tekst z PDF

- Przypisy spod tekstu strony nie zostają już w treści przepisu, gdy odsyłacz stoi za kropką po indeksie górnym. Przykład: k.p., Dz.U. 2026 poz. 1245, art. 302¹ („Art. 302¹.⁶²⁾”). Dotąd § 7 kończył się wierszami „60) Zmiany tekstu jednolitego…” i „61) W brzmieniu ustalonym… 62) Dodany przez…”. Przy art. 301 § 1, 302, 302¹ i 302² stało „treści przypisu nie odnaleziono”. Opis w wydaniu 2.4.0 („odsyłacz stoi za indeksem górnym”) był nieścisły. Rzeczywista przyczyna: pdftotext zaczyna nowe słowo przy każdej zmianie wielkości czcionki, więc kropka za „[1]” jest osobnym słowem, a w `-layout` stoi bez spacji przed sobą („302[1].62)”). Odsyłacz 62 nie był przez to potwierdzony współrzędnymi, a reguła bloku przypisów wymaga potwierdzenia każdego numeru, więc odrzucała cały blok 60–62. Odsyłaczy rozpoznanych tylko po kształcie, bez potwierdzenia współrzędnymi, było:
  - na 21 tekstach korpusu kontrolnego z lat po 2011 r. — 26, są 3 (wszystkie w DU 2025/615 ze stronami z podwójną warstwą tekstu);
  - na 43 tekstach dodatkowych — 15, nie ma żadnego.

  Przy tej samej poprawce silnik rozpoznaje przypisy, które dotąd szły do treści:
  - przypis z numerem arabskim i rzymskim „1)I)” — k.k.s., DU 1999/930, tekst ujednolicony; dotąd jego punkty 1) i 2) udawały punkty art. 1 § 3;
  - blok przypisów bez pustego wiersza nad nim, także z kilkoma przypisami — DU 2013/714; objaśnienia 1 i 2 pod tabelą załącznika VAT (DU 2026/1263, s. 414);
  - numer przypisu rozbity na dwa wiersze „1” ⏎ „ )” — DU 2014/900 i inne PDF z lat 2012–2016; dotąd w DU 2014/900 wszystkie 8 przypisów szły do treści, a „koncesjo- … nowanej” było rozcięte przypisem;
  - dokończenie przypisu na następnej stronie, gdy ta strona nie ma żadnego odsyłacza albo dokończenie zaczyna się od liczby („1566, 1909…”) — DU 2019/1500 art. 4 ust. 4b, k.k. DU 2017/2204 art. 275 § 1, k.p.c. DU 2016/1822, k.p. DU 2018/917.

  Pomiar na 73 tekstach z PDF bez powtórzeń: korpus kontrolny 31, 25 tekstów ujednoliconych typu U z lat 2016–2026 i 18 losowych ustaw z lat 2012–2024. Zaślepek „treści przypisu nie odnaleziono” było 30, po tej poprawce 4, a po naprawie ukrytej warstwy tekstu (niżej) — 2 (DU 2010/1128, DU 2017/1221). Wierszy treści z frazą przypisu („N) Zmiany tekstu jednolitego…”, „N) Dodany przez…”) było 46, po tej poprawce 28, wszystkie w DU 2025/615; po naprawie ukrytej warstwy został 1 (DU 2010/1128), z ostrzeżeniem. Wszystkie 171 nowo dopasowanych treści przypisów porównano z niezależnym `pdftotext -layout` całego PDF: początek i koniec treści są w PDF w 171 z 171 przypadków. Obraz strony k.p. s. 95 zgodny. W objaśnieniu 1 pod tabelą DU 2026/1263 zostały wtrącone słowa notki z marginesu („poz. … 1270).”). Dotąd te same słowa stały w treści załącznika.
- Odsyłacz, który w PDF stoi tuż za słowem, a `-layout` oddziela go spacją, nie zostaje już w tekście jako „N)”. Przykład: DU 2026/1473, tytuł rozdziału 8 „…Państwowej Straży Pożarnej 15)” — w PDF „15)” zaczyna się 0,33 pt za słowem, a przypis 15 był „bez odsyłacza”. Tak samo para odsyłaczy z przecinkiem: k.p.c. DU 2021/1805 „Art. 1., 2) Kodeks…” jest teraz „Art. 1. Kodeks…”, z przypisami 1 i 2 (o wyrokach TK) przy art. 1. Odsyłacz za nawiasem sklejonym z poprzednim odsyłaczem („zm.¹⁾)²⁾”, DU 2026/55) jest teraz potwierdzony. Spacja jest usuwana tylko wtedy, gdy spełnione są trzy warunki:
  - współrzędne pokazują, że „N)” jest mniejsze i podniesione;
  - niżej na stronie stoi numer przypisu N mniejszą czcionką;
  - w tekście strony jest wiersz zaczynający się od „N)”.

  Punkt wyliczenia zwykłą czcionką tych warunków nie spełnia. Na 73 tekstach przypisów z etykietą „bez odsyłacza w treści tej strony” było 80, po tej poprawce 2 (DU 2025/615), a po naprawie stron obróconych (niżej) nie ma żadnego. W ustawie DU 2016/615 było 64 takich przypisów, teraz nie ma żadnego. W korpusie kontrolnym był tylko 1 z 6 przypadków opisanych w wydaniu 2.4.0 (DU 2026/1473); pozostałych 5 nie sprawdzono ponownie. Liczba punktów wyliczeń („N) ” na początku wiersza) zmieniła się tylko tam, gdzie znikł przypis udający punkt:
  - k.p. DU 2026/1245: 594 → 592;
  - k.k.s. DU 1999/930: 198 → 196;
  - VAT DU 2020/106: 1432 → 1431;
  - VAT DU 2026/1263: 1999 → 1998.

  Nagłówki artykułów są identyczne we wszystkich 73 tekstach. Kwoty i kody bez zmian: testy „152,61 zł” i „PKWiU 20.42.1” przechodzą. Umiejscowienie przypisu przy akapicie z odsyłaczem sprawdzone w 18 miejscach: 15 losowych w DU 2016/615 (wobec wiersza `-layout` z odsyłaczem) i 3 obrazy strony (DU 2026/1473 s. 51, DU 2021/1805 s. 1, DU 2014/900 s. 1). Zgodność: 18 z 18.
- Data wydruku ze stopki tekstu ujednoliconego w starym zapisie („18.01.2021”) nie wchodzi już w treść. Opis w `docs/znane-problemy.md` („data z marginesu doklejona do przypisu”) był niedokładny. To data ze stopki KAŻDEJ strony, którą silnik rozpoznawał tylko w zapisie ISO („2026-09-25”). Pozostawała w tekście na trzy sposoby:
  - jako osobny wiersz rozcinający zdanie (DU 2019/1500: „…sposób współpracy sądów rejestrowych ⏎ 18.01.2021 ⏎ w szczególności…”);
  - doklejona do ostatniego przypisu strony;
  - zasłaniała blok przypisów — przypis 1 DU 2019/1500 był „nie odnaleziony”.

  Spośród 25 PDF typu U z lat 2016–2026 stary zapis ma 11, wygenerowanych od 04.2018 do 01.2022. W każdym z nich data stała na niemal każdej stronie. Takie same stopki mają też 4 z 18 losowych ustaw z lat 2018–2021. Stopką jest tylko data, która stoi sama w ostatnim wierszu co najmniej połowy stron (i co najmniej dwóch). Wyniki pomiaru:
  - w 15 PDF data ze stopki występuje 2303 razy; w wyniku było jej 2322 wystąpień (część powielona z przypisami), zostało 1 — w jednostronicowej ustawie DU 2020/2374, gdzie nie ma powtórzenia; daje ona ostrzeżenie;
  - innych dat w zapisie DD.MM.RRRR w treści tych aktów było 131, jest 131;
  - data wydruku trafia teraz do opisu źródła („wydruk z 2021-01-18”).

  Kiedy użytkownik trafia na tę ścieżkę: `tekst` czyta PDF tylko przy pustym `text.html`. Wszystkie 17 sprawdzonych t.j. kodeksów i ustaw z lat 2016–2023 z PDF typu U mają HTML, więc `tekst` czyta HTML. W wykazach Dz.U. z lat 2018–2024 bez HTML jest 15 t.j. i 2 ustawy. Metadane sprawdzono dla 9 z nich (t.j. Marszałka Sejmu i obie ustawy): PDF typu U ma 7, a stary zapis stopki — 1: DU 2020/920, 56 stron z „09.11.2021”.
- Nowe ostrzeżenie dla tekstu z PDF. W tekście (z `--fragment` — w wypisanym fragmencie) mogą być cztery rodzaje miejsc odczytanych niepewnie:
  - przypis bez treści — „(treści przypisu nie odnaleziono…)”;
  - przypis „bez odsyłacza w treści tej strony”;
  - akapit, który jest samą datą;
  - wiersz treści „N) ” z początkiem typowym dla przypisu, pisanym wielką literą („Zmiany tekstu jednolitego…”, „Dodany przez…”, „Z dniem …”, „Utracił moc…”). Ten rodzaj wskazuje artykuł, w który wkleiła się treść przypisu, a zaślepka „nie odnaleziono” stoi zwykle przy innym artykule.

  `tekst` wypisuje wtedy „UWAGA: w tym tekście są miejsca odczytane z PDF niepewnie (N)” ze stroną PDF i artykułem każdego miejsca, np. „„9) …” w treści przepisu (s. 10 PDF, załącznik)” (DU 2025/615) albo „samodzielna data „04.01.2021” (s. 1 PDF)”. `--strict` blokuje taki wynik kodem 2. Dotąd były tylko etykiety w tekście, bez ostrzeżenia, a `--strict` je przepuszczał. Po wszystkich zmianach tego wydania ostrzeżenie o przypisach i dacie wskazuje na 73 tekstach 4 miejsca w 3 aktach: DU 2010/1128 (2), DU 2017/1221 (1), DU 2020/2374 (1). Przed naprawą ukrytej warstwy tekstu i dat z urwaną notką (obie niżej) wskazywało 38 miejsc w 6 aktach. Każde porównano z PDF; fałszywych alarmów: 0 z 38. Podział tych 38:
  - DU 2025/615 — 32 (28 przypisów wklejonych w treść, 2 bez treści, 2 bez odsyłacza); po naprawie ukrytej warstwy — 0;
  - DU 2010/1128 — 2 (przypis 4 pod podpisem w zeszycie: bez treści przy odsyłaczu i wklejony w treść);
  - DU 2017/1221 — 1 (przypis 7 przy załączniku nr 3 ma treść tylko na s. 77);
  - po 1 samodzielnej dacie w DU 2026/1263 s. 25, DU 2022/1138 s. 47 (pod datą stoi tam jeszcze notka marginesowa) i DU 2020/2374; dwie pierwsze daty są teraz usuwane, została trzecia.

  W DU 2025/615 wskazane miejsce „3.4” + odsyłacz 21 dało „3.” i przypis „421”. Dla 2 przypisów bez odsyłacza w DU 2025/615 sprawdzono tylko, że strona ma podwójną warstwę tekstu.
- **Zmiana zachowania:** `--strict tekst` z `--fragment` blokuje fragment zawierający przypis bez ustalonego odsyłacza. Wydanie 2.4.0 go przepuszczało. Zmieniony test: `TestPrzypisBezOdsylacza202611b.test_strict_nie_blokuje_przypisu_nieprzypisanego` → `test_przypis_nieprzypisany_ostrzega_a_strict_blokuje`.
- Akty z lat 1993–2010 w korpusie kontrolnym bez zmian w tekście (9 z 9; DU 1999/930 to tekst ujednolicony z 2026 r., opisany wyżej). DU 2010/1128 dostaje ostrzeżenie: przypis 4 jest w zeszycie pod podpisem ministra, a jego treść stoi w treści aktu — tak było też w wersji 2.5.0. Zmienione są 29 z 73 tekstów; wszystkie różnice to poprawki opisane wyżej. Czas `_tekst_z_pdf` z wycięciem fragmentu i ostrzeżeniami (najlepszy z 3 przebiegów; bez pobierania z sieci):
  - k.p.c. DU 2026/468 — 3,30 → 3,47 s;
  - VAT DU 2026/1263 — 2,67 → 2,66 s.
- Testy `test_eli.py`: 244 → 263. Nowe klasy: `TestPrzypisyStronyPdf202611c`, `TestOdsylaczZeSpacja202611c`, `TestStopkaZData202611c`, `TestNiepewneMiejscaPdf202611c`. Każda wada ma test naprawy i test „nie psuj”: punkt wyliczenia, prawdziwa data w treści, strona bez przypisów, ustęp pod odstępem, numer przypisu zwykłą czcionką. `docs/znane-problemy.md`: trzy punkty przeniesione z sekcji „bez ostrzeżenia” do nowej sekcji „Wykrywane — narzędzie ostrzega”, z poprawionymi opisami przyczyn.
- „Podwójna warstwa tekstu” w DU 2025/615 to osadzony PDF. Strona tabeli to PDF osadzony w składzie InDesign (na s. 10 są fonty Verdana i Times New Roman), który ma własne przypisy i nagłówki załączników. Ramka go przycina, a przypis i nagłówek złożono od nowa, inną czcionką. Na s. 10 ścieżka przycinająca kończy się na y ≈ 748 pt, a ukryty przypis „9) Ze zmianą…” stoi na y = 757 pt; na obrazie strony go nie ma. `pdftotext` nie uwzględnia przycięcia i daje obie kopie, więc blok przypisów nie był rozpoznawany. Ustalono to na współrzędnych `-bbox`, w strumieniu strony i na obrazach s. 6, 10, 31, 40, 63 i 117. Wynik:
  - przypis, który stoi na stronie dwa razy z tą samą treścią w innej wielkości czcionki, zostaje raz — w ostatniej kopii. Ta sama treść jest w obu kopiach, więc nic nie ginie. Punkt „3) sprawdzenie toru oddychania;” powtórzony w dwóch wierszach tabeli tej samej wielkości zostaje dwa razy;
  - na 24 stronach z tabelą obróconą o 90° (s. 31–40, 103–116) współrzędne słów są teraz przeliczane na kierunek czytania. Dotąd odsyłacz nie był tam potwierdzany: „3.4” z odsyłaczem 21 dawało „3.” i „przypis 421)”, a „5720)” (poz. 57 z odsyłaczem 20) udawało punkt wyliczenia. Poziomy nagłówek takiej strony („Dziennik Ustaw – 40 – Poz. 615”) jest pomijany przy odczycie; dotąd jego słowa trafiały między wiersze tabeli i do przypisów („[przypis 19)] Poz. 615 Ze zmianą…”);
  - miejsca odczytane niepewnie w DU 2025/615: 32 → 0 (28 przypisów w treści, 2 bez treści, 2 bez odsyłacza);
  - nagłówków załączników nie da się odfiltrować, bo obie kopie są złamane inaczej, a `-layout` przeplata je („WYKAZ ŚWIADCZEŃ WYKAZ ŚWIADCZEŃ OGÓLNOSTOMATOLOGICZNYCH…”). Taka strona daje teraz ostrzeżenie „strona z ukrytą warstwą tekstu (s. N PDF…)”. Warunek: ten sam wiersz (≥ 2 słowa) stoi na stronie dwa razy, w innej wielkości czcionki i od innego miejsca. Takie strony ma 3 z 88 tekstów próby: DU 2025/615 (11 stron), DU 2021/1960 i M.P. 2023/1279 (po 1 stronie — ten sam sposób składu). Na obrazie sprawdzono 6 z 13 alarmów (DU 2025/615 s. 6, 31, 63, 117; DU 2021/1960 s. 5; M.P. 2023/1279 s. 2); fałszywych: 0. Strony obrócone ma tylko DU 2025/615.
- Tabele w PDF: obszar odczytany niepewnie. Gdy w jednym wierszu tabeli zawija się kilka komórek, `-layout` czyta wiersz po wierszu strony i przeplata słowa kolumn: „13 bez względu Wyroby medyczne w rozumieniu… na CN medycznych…” (VAT DU 2026/1263 s. 414) albo „Ścierka do wycierania na- szt. 4 2 1 czyń” (DU 1998/1012). Silnik oznacza teraz takie tabele i `tekst` ostrzega: „tabela (s. 414–418 PDF, załącznik) — komórki zawinięte na kilka wierszy są czytane wiersz po wierszu strony…”. `--strict` blokuje pełny tekst, a z `--fragment` tylko fragment, który zachodzi na tabelę — artykuł poza tabelą przechodzi. Reguła: blok ≥ 3 wierszy z kolumnami wyrównanymi w ≥ 3 wierszach, w którym dalszy ciąg komórki stoi pod pustą pierwszą kolumną, a wiersz wyżej ma tekst w kolumnie bardziej na prawo. Nie są alarmem: zawinięta tylko ostatnia kolumna (zwykła pozycja VAT), objaśnienia symboli wzoru („R – liczbę dni…”), rozstrzelona proza justowana, wyliczenia.
  - Próba: 88 tekstów — dotychczasowe 73 i 15 nowych. Do pomiaru tabel dodano 8 rozporządzeń i obwieszczeń z tabelami stawek i wykazów: DU 1995/607 (OCR), DU 2004/2306, 2004/1453, 2009/398 (zeszyty), DU 2015/2213, 2021/1960, M.P. 2023/1260 i 1279. Do pomiaru składu wielołamowego dodano 7 aktów z lat 1992–1998 w składzie dwułamowym: DU 1992/331, 1996/78, 1996/285, 1996/376, 1998/725, 1998/895, 1998/1012.
  - Alarmy: 44 obszary tabel w 13 aktach. Porównanie wiersz po wierszu z PDF: linie tabeli wzięto z obrazu strony (`pdftoppm`), słowa ze współrzędnych. Wiersz jest zgodny, gdy komórki wiersza PDF stoją w wyniku kolejno, jedna za drugą. Metodę dało się zastosować do 41 obszarów. W 39 jest co najmniej jeden wiersz niezgodny; razem zgodnych wierszy jest 1663 z 2904. Pozostałe 2 obszary: M.P. 2023/1279 s. 11 (36 z 36 wierszy zgodnych) to fałszywy alarm, a VAT DU 2017/1221 s. 338 ma przemieszany tylko nagłówek nad liniami tabeli. Trzech obszarów nie dało się zmierzyć tą metodą, bo tabele nie mają pionowych linii. Ich wiersze `-layout` obejrzano. VAT DU 2020/106 s. 316–320 i 327–329 to prawdziwe alarmy. DU 2004/1453 s. 1 nie jest tabelą: to nierozdzielone łamy zeszytu, ostrzeżenie jest słuszne, ale ma mylącą nazwę. Fałszywych alarmów: 1 z 44.
  - Tabele bez alarmu: tą samą metodą porównano 35 stron z 6 aktów (VAT DU 2017/1221 — 16, M.P. 2023/1279 — 7, VAT DU 2020/106 — 7, DU 2021/1960 — 2, DU 2025/615 — 2, DU 2026/1252 — 1). 21 stron jest zgodnych w całości. Na 11 stronach różnica wynika z metody pomiaru: numer „1)” w komórce, dzielenie wyrazu przy końcu akapitu, pozycje z kodem w każdym wierszu. Na 3 stronach jest prawdziwe przemieszanie bez ostrzeżenia:
    - DU 2021/1960 s. 11 — nagłówek tabeli z tekstem wyśrodkowanym;
    - DU 2021/1960 s. 40 — wartości wyśrodkowane w pionie w wierszu z trzema wierszami tekstu;
    - DU 2026/1252 s. 37 — tabela na dole strony, komórki wyśrodkowane w pionie.

    Wszystkie trzy akty mają też inne alarmy, więc `--strict` przy pełnym tekście je blokuje. Fragment z takiej strony przechodzi bez ostrzeżenia. Opis w `docs/znane-problemy.md`.
  - Liczone na stronach: w 44 obszarach metoda objęła 256 stron, na 243 jest co najmniej jeden wiersz niezgodny. 13 stron nie ma niezgodnego wiersza: DU 2025/615 s. 23, 30, 62, 73, 77, 82, 102; DU 2026/1263 s. 418, 423, 429; DU 1996/285 s. 4; M.P. 2023/1279 s. 11; DU 2017/1221 s. 338. Nie badano, czy przemieszanie jest na nich poza wierszami tabeli (np. w nagłówku). Obszar obejmuje kolejne strony z tabelą, więc `--fragment` z tekstem stojącym między dwiema tabelami na sąsiednich stronach też jest blokowany.
  - Reguły poprawiającej kolejność komórek nie wdrożono. Na wierszach `-layout` nie da się odróżnić dalszego ciągu komórki od nowego wiersza tabeli bez linii tabeli z grafiki PDF. Tekst przestawiony błędnie byłby gorszy niż ostrzeżenie.
  - Samodzielna data w komórce tabeli (termin w wykazie) nie daje już alarmu „samodzielna data”, gdy pod nią na tej samej stronie stoją jeszcze co najmniej 3 wiersze treści — stopka stoi na dole strony. W próbie takiej komórki nie było; sprawdza to test syntetyczny, w którym tabela dostaje alarm tabeli. Data na dole strony nadal daje alarm.
- Notka marginesu, której nie dało się odciąć od treści. Strona tekstu ujednoliconego z notką jest czytana bez przycinania, gdy obok kolumny notek stoi inna treść, np. szeroki przypis. Wtedy słowa notki i treści mogą się przemieszać. Przykład: objaśnienie 1 pod tabelą VAT DU 2026/1263 s. 414, „Dz. Urz. poz. UE1270). L 48”. Taka strona daje teraz ostrzeżenie „strona z notką na marginesie, której nie dało się odciąć od treści”. W próbie są 3 takie strony, wszystkie w DU 2026/1263: s. 414, 429, 442. Na s. 429 i 442 jest odwrotnie: nagłówki tekstu („Załącznik nr 13 (uchylony) Załącznik nr 14 (uchylony) Załącznik nr 15”, „<Załącznik nr 16”) trafiły do linii „[margines: …]”. Wszystkie 3 alarmy sprawdzono na wierszach `-layout` i w wyniku. Samego przemieszania nie naprawiono.
- Data wydruku ze stopki (ISO) z urwaną notką marginesu pod nią nie rozcina już zdania. Notka na samym dole strony bywa w PDF urwana na krawędzi strony. Stan na obrazach stron:
  - DU 2026/1263 s. 25: „Zmiana (skreślenie wyrazów) w pkt 9”; pełna notka stoi dopiero przy art. 13 na s. 28;
  - DU 2022/1138 s. 47: „Nowe brzmienie § 1 i przepis”; dalsze „uchylający § 1a w” wystaje poza stronę, a na s. 48 go nie ma.

  Dotąd data i początek notki stały w treści: „…import takich towarów ⏎ 2026-11-12 ⏎ Zmiana ⏎ (skreślenie ⏎ wyrazów) w pkt 9 ⏎ z terytorium państwa trzeciego…”. W DU 2022/1138 wiersz „§ 1 i przepis” udawał nagłówek paragrafu. Teraz data, równa dacie wydruku potwierdzonej na innych stronach, znika, a zdanie jest sklejone. Notka wychodzi jako „[margines: … (notka urwana na dole strony N PDF…)]”, a strona dostaje ostrzeżenie o notce. Gdy data jest inna niż data wydruku, wszystko zostaje jak dotąd (alarm „samodzielna data”).
- OCR, skład wielołamowy (DU 1994/73). Przyczyny ustalono na surowym tekście `-layout` i obrazach stron 1, 4 i 7:
  - okruch OCR „'. :” w lewym łamie, daleko od marginesu, uchodził za wyśrodkowany tytuł i zamykał blok łamów. Dlatego § 46–48 (prawy łam) stały przed § 39 pkt 3 i § 40–45. W odczycie OCR wiersz z samej drobnej interpunkcji jest teraz pustym wierszem. Kolejność jest zgodna z obrazem s. 4;
  - nagłówek strony-skanu, którą odczytał tesseract (s. 7), był rozbity na trzy wiersze: „Dziennik Ustaw Nr 21 —” ⏎ „274 —” ⏎ „Poz. 73”. Wchodził w treść § 85 ust. 2; teraz jest usuwany. To samo dotyczyło DU 1993/58, 1996/78, 1998/875 i 1996/386. Nagłówki sprawdzono na obrazie stron: 1993/58 s. 2, 1996/78 s. 3, 1998/875 s. 2;
  - „586. 1. Kwas siarkowy” (tesseract: „§” jako „5”) między § 85 a § 87 to teraz „§ 86. 1.”. Sklejony wariant z „3”/„5” jest przyjmowany tylko przy numerze dwucyfrowym, gdy potwierdzają go oba sąsiednie nagłówki;
  - „§ '0.” zostaje wklejone w § 9 ust. 2. Na obrazie s. 1 cyfra „1” w „§ 10.” jest w druku uszkodzona. Tego nie naprawiono, jest alarm (niżej);
  - usunięte okruchy „.”, „..” i „:” (DU 1993/58, 1996/285, 1998/1012) nie były sprawdzane na obrazie strony.

  Wcześniejsza lista braków („§§ 10, 11, 40, 41, 61, 71, 81, 86”) była po części artefaktem liczenia: § 11, 41, 61, 71 i 81 są w wyniku jako „§ 11 .”, a § 40 jako „§ 40:”. Naprawdę brakowało § 10 i § 86.
- Nowe ostrzeżenie: luka albo odwrócenie numeracji art./§ w tekście z zeszytu 1990–2011 i z PDF odczytanego przez OCR co najmniej w połowie, np. „§ 10 brak w odczycie (między § 9 a § 11)”, „§ 40 po § 47 — kolejność jednostek w odczycie”, „§ 3 jako pierwszy paragraf — § 1–2 brak w odczycie”. Zasięg ostrzeżenia sięga od nagłówka przed luką do nagłówka za nią. Dlatego `--fragment "§ 9"` w DU 1994/73 też je dostaje, bo treść § 10 jest wklejona w § 9. Nagłówki z OCR („§ 11 .”, „§ 40:”, „§9.”, „§ 39.1.”) są rozpoznawane. Paragrafy są liczone osobno w każdym artykule i od nowa od „§ 1” (załącznik). Pomijane są jednostki w cudzysłowie (akt zmieniający), litery („§ 5a”) i zakresy uchylonych („Art. 139–144.”). Na 18 zeszytach z próby są 3 alarmy, sprawdzone z PDF, fałszywych 0:
  - DU 1994/73 § 10;
  - DU 1996/78 § 34 — znak „§” przesunięty w warstwie OCR („34. 1. Pryzmy … §”);
  - DU 2004/1453 — łamy przemieszane: „…z dnia 11 wrze- § 2. Ustala się…”.

  Pierwsze wersje reguły dawały fałszywe alarmy. W VAT (teksty ujednolicone z 1 stroną-skanem) uchylone „Art. 139–144.” dawały lukę, więc reguła działa tylko dla zeszytów i PDF czytanych przez OCR w co najmniej połowie stron. W akcie zmieniającym z OCR (DU 1995/504) było 6 fałszywych luk: cudzysłów odczytany jako „,,” albo `"`, więc „Art. 34b.” z cytatu stał na początku wiersza. Akt zmieniający (co najmniej dwa „otrzymuje brzmienie” / „dodaje się”) nie jest więc sprawdzany. Zakres w nagłówku jest uznawany tylko z nawiasem za nim („Art. 4–6. (uchylone)”), bo „§ 11—14.” na początku wiersza to dalszy ciąg odesłania (DU 1998/875). Fałszywe alarmy sprawdzono dodatkowo na 6 tekstach czytanych z PDF zeszytu: 4 akty zmieniające (DU 1995/504, 1995/703, 2005/1478, 2005/1479) i 2 obwieszczenia tekstu jednolitego (DU 1996/386, 2005/1992). Wynik: 0 alarmów numeracji.
- Ostrzeżenia w zeszytach Dz.U./M.P. 1990–2011 podają teraz numer strony PDF, licząc od strony, na której zaczyna się akt. Dotąd numer pomijano jako mylący. DU 2010/1128: przypis 4 na s. 4 PDF — zgodne z PDF.
- Artykuł z indeksem górnym w ostrzeżeniu jest zapisany jak w nagłówku: „art. 302¹” (dotąd „art. 302 1”).
- Trzy odsyłacze z rzędu „1), 2), 3)” są rozpoznawane: środkowe „2),” (z przecinkiem) jest teraz odsyłaczem, więc „3)” nie zostaje w tekście („Art. 1. 3) Kodeks…”), a przypis 3 ma odsyłacz. W próbie takiego miejsca nie było; sprawdza to test syntetyczny. Zmiana nie zmieniła żadnego tekstu próby.
- Pomiar całej próby przed/po na 88 tekstach. Porównanie: korpus kontrolny 31, 25 tekstów typu U, 18 ustaw i 15 nowych aktów — wobec wyniku silnika po poprawkach przypisów, odsyłaczy i stopki opisanych wyżej. Tekst zmienił się w 10 aktach, wszystkie zmiany to poprawki opisane wyżej:
  - DU 2025/615 — usunięte ukryte kopie przypisów i 24 nagłówki stron obróconych, przywrócone „3.4”, „57”, „58”, „59”;
  - DU 2026/1263 i DU 2022/1138 — data i urwana notka;
  - DU 1994/73 — kolejność łamów, nagłówek, „§ 86”, okruchy;
  - DU 1993/58, 1996/78, 1998/875 — nagłówek strony-skanu;
  - DU 1996/285, 1998/1012 — okruch OCR („..”, „:”).

  Liczba punktów wyliczeń zmieniła się tylko w DU 2025/615: 239 → 223. Ubyło 12 wierszy ukrytych kopii przypisów („9) 9) Ze zmianą…”) i 4 numery pozycji tabeli sklejone z odsyłaczem („5720)”, „3819)”). Lista nagłówków jednostek zmieniła się w 2 aktach:
  - DU 1994/73 — doszedł „§ 86.”;
  - DU 2022/1138 — ubył fałszywy „§ 1 i przepis” z notki.

  Pozostałe zeszyty z lat 1990–2011 (12 z 18) i wszystkie teksty od 2012 r. poza opisanymi mają tekst identyczny. Multizbiór słów: znikły tylko słowa nagłówków stron, ukrytych kopii i okruchów OCR; doszły „3.4” (2×), „57”, „58”, „59” i etykiety przypisów. Żadna liczba z tabel nie znikła ani nie doszła poza tymi.
- `--strict` przy pełnym tekście nowo blokuje 10 z 88 tekstów. 4 z nich (DU 1994/73, 1996/78, 1996/285, 2004/1453) były już blokowane, bo mają strony odczytane przez tesseract. Nowo blokowanych bez innej przyczyny jest 6: DU 2026/1252, VAT DU 2020/106, DU 1998/1012, DU 2004/2306, M.P. 2023/1260 i 1279 — wszystkie z powodu tabel. W aktach bez tabel ostrzeżenia o tabeli nie ma: k.c., k.p., k.p.c., k.k. i żadna z 18 losowych ustaw z lat 2012–2024.
- Kontrola niezależna od autora zmian. Przed zmianami zamrożono wynik dla 32 aktów, których autor poprawek nie znał: 17 przed poprawkami przypisów, odsyłaczy i stopki, (teksty jednolite i ujednolicone z lat 2018–2026, obwieszczenia, zeszyty z lat 1992–2007) i 15 przed poprawkami tabel, ukrytej warstwy i OCR (6 rozporządzeń z lat 1991–1999, 3 z zeszytów 2004–2009, 6 z lat 2015–2024 z tabelami stawek i wykazów). Wynik końcowego silnika wobec wersji 2.5.0:
  - tekst zmienił się w 10 z 32 aktów, wszystkie zmiany to poprawki opisane wyżej: k.p.c. DU 2021/1805 („Art. 1., 2) Kodeks…” → „Art. 1. Kodeks…”, przypisy 2 i 5 o wyrokach TK przy art. 1 i art. 49), DU 2018/1025 i DU 2020/1740 (po 242 i 243 daty ze stopki; poza nimi nie ubyło żadne słowo), DU 1997/348, DU 2021/2416, DU 2023/2683, DU 2026/881, DU 2022/274 (przypisy przy swoich odsyłaczach), DU 2015/813 (przypis 1 znaleziony; dotąd jego treść stała na końcu aktu) i DU 1996/392 (cztery nagłówki stron w środku zdań);
  - liczba punktów wyliczeń zmieniła się w 1 akcie (DU 2026/881: 520 → 519, wiersz „28) Ustawa została ogłoszona…” był przypisem), lista nagłówków jednostek — w żadnym;
  - ostrzeżenie o tabeli dostało 6 z 32 aktów. Trzy porównano z tekstem wyniku: DU 2004/1664 s. 4 i DU 2022/274 s. 2 to tabele z przemieszanymi komórkami, a DU 2002/1000 s. 1 to nie tabela, tylko dwa łamy zeszytu, których silnik nie rozdzielił („…ustawy z dnia nych z zagranicy, stanowiące załącznik do rozporządze- 28 czerwca 1995 r.…”). Tekst jest tam naprawdę przemieszany, więc ostrzeżenie jest zasadne, ale nazywa przyczynę nieściśle; komunikat wspomina teraz także o łamach. Wpis w `docs/znane-problemy.md`. Pozostałych 3 nie porównano. Ostrzeżenie o przypisach dostały 4 z 32 aktów (7 miejsc: DU 2004/1664, 2009/1173, 2009/1672, 2022/2495); tych miejsc nie porównano z PDF. Nowe ostrzeżenia ma więc 8 z 32 aktów i przy pełnym tekście `--strict` je blokuje (nie sprawdzano, które były blokowane już wcześniej z innego powodu, np. OCR).
- Testy `test_eli.py`: 263 → 284. Nowe klasy: `TestUkrytaWarstwa202611d`, `TestTabeleNiepewne202611d`, `TestNumeracjaOcr202611d`, `TestDrobne202611d` — każda wada ma test naprawy albo wykrycia i test „nie psuj”. Zmieniony test: `TestNiepewneMiejscaPdf202611c.test_przypis_wklejony_w_inny_artykul` oczekuje „art. 302¹”.

## 2.5.0 — 2026-11-13

### CBOSA

- Kody wyjścia jak w pozostałych siedmiu silnikach. Kod 1 oznacza już tylko zweryfikowany brak: CBOSA zwróciła stronę „Nie znaleziono orzeczeń…” dla `szukaj` albo `sygnatura` albo frazy `--fragment` nie ma w pobranym uzasadnieniu. Kod 2 dają: błąd sieci i awaria serwera (także strona „Błąd przy szukaniu orzeczeń”), strona bez licznika i listy, „CBOSA odrzuciło zapytanie”, zły argument (sąd, rodzaj, data, doc_id, brak kryterium), nieistniejący doc_id (HTTP 410), zero dla numeru decyzji organu, blokada `--strict` i nieprzewidziany błąd. Dotąd każde zakończenie z komunikatem dawało kod 1, więc skrypt nie odróżniał „nie ma takiego orzeczenia” od awarii. Sprawdzone 13.11.2026: wersja 2.4.0 przy odrzuconym połączeniu kończyła `sygnatura "II SA/Wa 2465/21"` kodem 1, tak samo jak przy nieistniejącej sygnaturze; nowa wersja przy rzeczywiście zerwanych połączeniach z serwerem CBOSA (godz. 19:42) zakończyła to samo zapytanie kodem 2.
- Przy kodzie innym niż 0 komunikat idzie na stderr, a stdout jest pusty, także z `--json`. Dotąd `orzeczenie <doc_id> --fragment` z frazą, której nie ma w uzasadnieniu, drukowało najpierw całą metrykę orzeczenia, a dopiero potem komunikat.
- `--fragment` przy orzeczeniu bez sekcji „Uzasadnienie” kończy się kodem 2 z komunikatem, że frazy nie da się sprawdzić (np. postanowienie o wyłączeniu sędziego w sprawie II SA/Wa 2559/19, doc 6E19266905, albo wyrok II SA/Wa 622/26 — na stronie jest tylko sentencja). Dotąd narzędzie drukowało metrykę i „brak opublikowanego uzasadnienia” z kodem 0, a `--fragment` po cichu pomijało.
- `szukaj --strona N` za końcem wyników kończy się kodem 2 i podaje liczbę trafień ze strony 1 (`szukaj --sygnatura "SA/Wa 1/20" --strona 5` → „licznik podaje 8 trafień”). Dotąd pusta dalsza strona dawała „Brak wyników (zweryfikowane zero)”. Zero trafień narzędzie rozstrzyga teraz na stronie 1, bez pobierania strony N.
- `sygnatura` ostrzega, gdy trafienia to różne sprawy. CBOSA dopasowuje sygnaturę po członach, nie w całości: `sygnatura "SA/Wa 1/20"` (bez numeru wydziału) zwraca 8 spraw z wydziałów I–VIII WSA w Warszawie. Narzędzie wymienia wtedy różne sygnatury i nie wskazuje pierwszego trafienia jako „Pełna treść”. Przy kilku orzeczeniach jednej sprawy (II SA/Wa 2559/19 — wyrok i postanowienie; OSK 150/04 — dwa postanowienia) radzi wybrać po rodzaju i dacie, a przy ponad 10 trafieniach podaje komendę kolejnej strony. Z `--json` te ostrzeżenia idą na stderr. Dotąd narzędzie pokazywało listę bez ostrzeżenia i kierowało do pierwszego trafienia, a powyżej 10 trafień po cichu pokazywało tylko pierwszą stronę.
- `orzeczenie` ostrzega także przy orzeczeniu WSA oznaczonym jako prawomocne, gdy CBOSA wiąże z nim wyrok NSA (tekst: UWAGA i dopisek przy „Prawomocność”; JSON: pole `uwaga`). CBOSA oznacza takie wyroki niekonsekwentnie: II SA/Wa 1341/22 ma „orzeczenie prawomocne”, choć NSA w III OSK 3311/23 uchylił ten wyrok i decyzję, a 4 inne wyroki WSA uchylone przez NSA w próbie są „nieprawomocne”. W próbie 39 stron uwaga pojawia się przy 7 wyrokach WSA: przy 3 NSA oddalił skargę kasacyjną (wyrok WSA się ostał), przy 1 uchylił wyrok (II SA/Wa 1341/22), przy 1 CBOSA podpina wyrok NSA z innej sprawy (niżej), a przy 2 (III SA/Gd 190/10, IV SA/Wr 315/15) wyniku NSA nie sprawdzono. `--strict` takiego wyroku nie blokuje — sprawdzenie wyniku NSA wymagałoby dodatkowego zapytania. Dotąd przy „prawomocne” nie było żadnej uwagi.
- Audyt, punkt „UODO → CBOSA” — wykonany, bez zmiany w `uodo.py`. 15 decyzji UODO wydanych w latach 2019–2025 (uchylone, utrzymane, częściowo prawomocne, nieprawomocne, NIEUSTALONE) i 19 wpisów bloku „Kontrola sądowa” porównano z surowymi stronami CBOSA (curl, osobny parser HTML). Wyniki: sygnatura istnieje 19/19, sąd 16/16 (w 3 wpisach sądu nie ma, bo API portalu UODO nie ma rekordu tych orzeczeń — HTTP 404 dla II SA/Wa 285/24, II SA/Wa 774/24 i III OSK 251/24; sygnaturę `uodo.py` odczytuje z identyfikatora URN), data orzeczenia 17/19, wynik („uchylona”/„utrzymana” wobec „Treść wyniku”) 12/12 tam, gdzie portal go podaje; przy pozostałych 7 wpisach portal podaje tylko „rozpatrzenie” lub „uprawomocnienie”, a wynik zna dopiero CBOSA. Obie różnice dat to postanowienia WSA, których CBOSA nie publikuje: II SA/Wa 285/24 z 23.10.2024 (zawieszenie postępowania) i II SA/Wa 774/24 z 8.07.2024 (odmowa wstrzymania wykonania), oba przywołane w postanowieniach NSA III OZ 542/24 i III OZ 432/24. Sygnatura z portalu prowadzi wtedy do późniejszego wyroku w tej sprawie. Status decyzji w `uodo.py` nie przeczy CBOSA w żadnej z 15 decyzji: 9 zgodnych; 3 „NIEUSTALONY”, choć CBOSA zna już wynik (np. ZSOŚS.440.8.2018: NSA w III OSK 2986/21 uchylił wyrok WSA i decyzję); 3 nie do rozstrzygnięcia w CBOSA. Luki leżą w portalu UODO: brak wyroku NSA III OSK 1251/22 (oddalona skarga kasacyjna) przy DKN.5130.3114.2020 i wyroku WSA II SA/Wa 1728/24 (uchylenie kary 4 053 173 zł) przy DKN.5131.1.2024. Podpowiadane przez `uodo.py` zapytania znalazły właściwy wyrok w 3 z 3 przypadków, w których jest on w CBOSA: DKN.5131.1.2025 → II SA/Wa 837/25 (3. z 6 trafień), DKN.5131.1.2024 → II SA/Wa 1728/24 (2. z 3), ZSOŚS.440.8.2018 → II SA/Wa 1050/19 (3. z 6). Zapytania `sygnatura` z bloku „Kontrola sądowa” trafiły 19/19. Otwarte zostają 3 decyzje. DKN.5131.3.2021: NSA 1.10.2025 przekazał sprawę WSA do ponownego rozpoznania, portal podaje uprawomocnienie 11.12.2025, a CBOSA nie ma późniejszego orzeczenia; `uodo.py` ostrzega i odsyła do CBOSA. DKN.5131.5.2024 (kara dla Komendanta Miejskiego Policji): pierwsze zapytanie dało zero, drugie 2 trafienia dotyczące innych skarżących (E. S., spółka akcyjna). DKN.5130.4179.2020: pierwsze zapytanie dało 2 trafienia, oba w innych sprawach (II SA/Wa 1393/25 dotyczy upomnienia); drugie 22 trafienia, z których sprawdzono 1 (II SA/Wa 1521/25 — bez uzasadnienia, nie da się go przypisać). Nieznalezienie wyroku nie potwierdza, że go nie ma.
- Audyt, zero dla numeru decyzji organu — potwierdzone, że to nie jest zweryfikowany brak, więc kod 2. Wyrok NSA III OSK 1251/22 cytuje w sentencji pełny numer decyzji DKN.5130.3114.2020.121220, a `szukaj "DKN.5130.3114.2020"` (także z pełnym numerem) daje zero.
- Audyt, punkt „data orzeczenia a data publikacji w CBOSA” — zamknięty bez zmiany działania. Strona `/doc/<id>` ma tylko dwie daty: „Data orzeczenia” i „Data wpływu”. Lista wyników ma tylko datę orzeczenia w opisie trafienia; daty w snippecie należą do powołanych przepisów. Daty publikacji, uprawomocnienia ani sporządzenia uzasadnienia CBOSA nie podaje, więc nie ma czego porównywać. Próba: 8 orzeczeń z lat 2003–2021 (NSA, NSA oz. w Szczecinie, WSA w Białymstoku, Gdańsku, Krakowie i we Wrocławiu; wyroki, postanowienia, uchwała) i 31 stron z punktu UODO → CBOSA (2019–2026). Data orzeczenia w wydruku narzędzia zgodna z surową stroną 39/39, żadna data nie jest opisana inaczej niż na stronie. „Data wpływu” jest tylko w JSON.
- Audyt, punkt „kolizje sygnatur i flaga prawomocności” (część CBOSA) — wykonany z naprawą (ostrzeżenia `sygnatura` i `orzeczenie` opisane wyżej). Lista `sygnatura "SA/Wa 1/20"` w narzędziu i na surowej stronie wyników: te same 9 doc_id (8 trafień i 1 powiązane). Flaga prawomocności zgodna z surową stroną 8/8 w próbie z punktu o datach i 39/39 na wszystkich stronach, także pole puste przy postanowieniu II SA/Wa 2559/19. Pozostałe pola metryki (sygnatura, sąd, „Treść wyniku”, sygnatury powiązane) i obecność sekcji Tezy, Sentencja, Uzasadnienie też 39/39; 5 stron nie ma sekcji „Uzasadnienie”. Stare sygnatury: `szukaj --sygnatura "SA/Sz" --do 2003-12-31` daje 622 trafienia (na 1. stronie same wyroki NSA oz. w Szczecinie), `sygnatura "SA/Sz 833/03"` — 1 trafienie, bez kolizji z WSA w Szczecinie, a `II SA 1/03` — zero (kod 1). `OSK 150/04` (NSA, 2004) to dwa postanowienia tej samej sprawy. Błąd w danych CBOSA (narzędzie go nie poprawia): pole „Sygn. powiązane” łączy II SA/Wa 546/22 (skarga na decyzję UODO, NSA III OSK 377/23) z II SA/Wa 546/21 — wyrokiem w innej sprawie, dotyczącej Policji.
- Testy `test_cbosa.py`: 90 → 117 (nowe klasy `TestKodyWyjscia`, `TestKolizjeSygnatur`, `TestPrawomocnyWyrokWsaZWyrokiemNsa`).

### Dokumentacja

- Nowy plik `docs/znane-problemy.md`: lista znanych problemów wpływających na rzetelność danych — wady odczytu, które nie dają ostrzeżenia (przypisy i tabele w tekstach z PDF, OCR starych aktów, kwoty bez waluty w rejestrze umów), błędy w samych źródłach (niekonsekwentna flaga prawomocności i błędne powiązania w CBOSA, brakujące wyroki w portalu UODO, błędy struktury w API Sejmu), obszary niesprawdzone i kłopoty z dostępnością źródeł. README odsyła do niej w sekcji „Ważne zastrzeżenia”. Lista zawiera też przypadek dotąd nieopisany: w Dz.U. 2019 poz. 1500 data z marginesu strony („18.01.2021”) dokleja się do treści przypisu.
- `AGENTS.md`: lista ma być aktualizowana przy każdym wydaniu — nowy znany problem trafia do niej w tym samym wydaniu, a punkt znika dopiero po naprawie z testem.

## 2.4.0 — 2026-11-13

### Portal Orzeczeń MS

- `--wszystkie` nie kończy się już po stałych 3 rundach: powtarza pobieranie, dopóki mieści się w limicie 60 zapytań na wywołanie, i przerywa po 3 rundach z rzędu bez nowej pozycji. Małe zapytania z wieloma orzeczeniami z tej samej daty (np. jeden dzień w apelacji, 3 strony) mają więc więcej prób zebrania kompletu — w wydaniu 2.3.0 takie zapytanie kończyło się błędem w 1 z 3 przebiegów. Dla 200 trafień nadal wychodzą 3 rundy; limity 200 trafień i 60 zapytań się nie zmieniły.
- `--wszystkie` ponawia raz, po 5 s, stronę, której pobranie przerwał błąd sieci (przekroczony czas, zerwane połączenie, urwana odpowiedź) — pojedynczy błąd połączenia nie przerywa już całego pobierania. Ponowienia liczą się do limitu 60 zapytań. Odmowa filtra F5/TSPD i strony błędów portalu nie są ponawiane; bez `--wszystkie` narzędzie nie ponawia niczego.
- Komunikat o braku kompletu podaje faktycznie wykonane rundy i zapytania oraz powód (3 rundy bez nowej pozycji albo wyczerpany limit); wynik JSON ma nowe pole `ponowienia`.
- Pomiar 13.11.2026: 4 przebiegi (2 × jeden dzień apelacji warszawskiej, 28 trafień; 2 × SR w Giżycku, 72 trafienia) — komplet w 4 z 4, w 1–3 rundach i 8–11 zapytaniach. W tych przebiegach nie wystąpił błąd sieci ani czwarta runda, więc ponawianie i rundy ponad trzecią sprawdzają tylko testy offline.

### ELI — aktualność przepisów

- `tekst --fragment` mówi wprost, czy TEN artykuł zmieniono po stanie tekstu jednolitego: czyta treść aktów zmieniających i podaje „TEN PRZEPIS ZMIENIONO … zmienia Dz.U. 2026 poz. 731 (art. 1), wejście w życie zmiany 2026-06-18” albo że zmiany tego artykułu w nowelizacjach nie znalazł. `--strict` blokuje stare brzmienie zmienionego artykułu. Dotąd `--strict tekst DU 2024 499 --fragment "art. 5b"` kończył się kodem 0 i podawał art. 5b ustawy o radcach prawnych sprzed zmiany; podobnie prawo autorskie art. 35¹ (tekst „5 %”, od 10.11.2026 „10 %”).
- Pomiar 13.11.2026 na 15 artykułach z 12 aktów: w 6 artykułach z nieaktualnym tekstem wszystkie 7 ostrzeżeń imiennych zgodnych z treścią aktu zmieniającego; w 9 artykułach z tekstu ujednoliconego nowe brzmienie obecne 9 z 9, w tym k.p.c. po DU 2026/830 i 2026/1003 (punkt audytu „przepis znowelizowany w ostatnich 90 dniach” — wykonany). Odczyt poleceń zmian sprawdzony na 26 parach aktów z lat 1995–2026: 124 z 124 artykułów zgodnie z ręcznym odczytem. Analiza obejmuje do 8 aktów zmieniających; gdy to za mało, narzędzie pisze „nie ustaliłem”, a `--strict` blokuje.
- Akt bez tekstu jednolitego (np. DU 2006/550, zmieniany 4 razy) ma w `tekst` listę wszystkich swoich zmian i analizę imienną. Dotąd wychodził w brzmieniu pierwotnym bez żadnego ostrzeżenia, także z `--strict`. Artykuł dodany po stanie tekstu kończy się błędem ze wskazaniem aktu, który go dodał, zamiast „Nie znaleziono frazy”.
- Wyroki Trybunału Konstytucyjnego (punkt audytu „przepis utracił moc po wyroku TK” — wykonany): `tekst` wymienia wyroki ogłoszone po stanie tekstu, a `--fragment` czyta sentencję — „PRZEPIS UTRACIŁ MOC” blokuje `--strict` (np. ustawa o KSSiP art. 24 po K 3/22; dotąd kod 0 bez słowa), a wyrok zakresowy, interpretacyjny i odroczona utrata mocy dają ostrzeżenie (k.s.h. art. 459 po K 29/23). Przypis tekstu jednolitego o wyroku TK i jednostka „(utracił moc)” mają osobne ostrzeżenie; `meta` wypisuje wyroki TK z datą skutku. Sprawdzone na 12 przepisach z 10 aktów (wyroki 1997–2024), odczyt sentencji na 26 wyrokach. Gdy z sentencji nie da się ustalić, którego przepisu dotyczy wyrok, narzędzie pisze „nie ustaliłem”, a `--strict` blokuje.
- Lista zmian po tekście jednolitym obejmuje akty ogłoszone w dniu stanu prawnego, a tekst jednolity bez daty stanu prawnego w API ma listę liczoną od poprzedniego tekstu jednolitego (dotąd nie miał jej wcale). `tekst` ostrzega, gdy obwieszczenie podaje inną datę stanu prawnego niż API (punkt audytu „Stan prawny na” — wykonany: na 15 tekstach jednolitych data była w 9 PDF, zgodna w 8; w k.p.c. DU 2026/468 API podaje dzień później niż obwieszczenie). W tekstach ujednoliconych Kancelarii Sejmu obwieszczenia nie ma, więc tam porównania nie da się zrobić.
- Puste „wejście w życie” przy ustawie lub rozporządzeniu daje ostrzeżenie: przy terminie zależnym od komunikatu albo decyzji Komisji Europejskiej — że API nie wie, czy zdarzenie nastąpiło; inaczej — gdzie odczytać datę (sprawdzone na 10 aktach).
- `szukaj` przyjmuje sam filtr (`--wyd MP --rok 2026`), hasło spoza słownika API zgłasza jako błąd z podpowiedzią (dotąd „Brak wyników” dla „sygnalisci” bez polskich znaków), a akt o tytule równym frazie, który nie zmieścił się na stronie, wskazuje z pozycją (`szukaj "Kodeks karny" --typ Ustawa`: k.k. był 92. ze 101). Punkt audytu „zerowe wyniki i `--haslo`” — wykonany.
- Kody wyjścia jak w Portalu Orzeczeń MS: 1 oznacza tylko zweryfikowany brak (zero trafień, frazy nie ma w tekście — z zastrzeżeniem, że to nie dowodzi braku przepisu), 2 — błąd, blokadę `--strict` albo nieustaloną aktualność; nieprzewidziany błąd daje kod 2 z komunikatem zamiast śladu stosu. `struktura --filtr` bez trafień kończy się kodem 1 (dotąd 0).
- **Zmiana zachowania:** `--strict tekst` bez `--fragment` blokuje tekst, w którym nie ma obowiązującej zmiany; `--fragment` może pobrać do 8 aktów zmieniających (ok. 2–6 s dłużej).
- Audyt — sprawdzone bez zmian: data „Ogłoszono” w M.P. przy różnej dacie aktu i ogłoszenia zgodna z PDF w 8 z 8 sprawdzalnych pozycji z lat 2003–2026 (3 nie do sprawdzenia: PDF bez nagłówka z datą albo brak daty w API dla lat 90.); lista nowelizacji k.c., k.p.c. i k.p.k. wobec 130 ustaw ogłoszonych od 16.03.2026 zgodna w 10 z 10 pozycji (obie listy pochodzą z bazy Sejmu, więc to kontrola spójności).

### ELI — tekst z PDF, przypisy i indeksy

- `tekst` z PDF (wszystkie teksty jednolite z lat 2025–2026 — żaden nie ma HTML) nie zabiera już cyfr liczby jako odsyłacza do przypisu: odsyłacz jest rozpoznawany ze współrzędnych słów (`pdftotext -bbox`). Dotąd stawka opłaty paliwowej (DU 2026/218 art. 37m) wychodziła jako „152, zł” zamiast „152,61 zł”, kody PKWiU w ustawie o VAT jako „(PKWiU 20.42.,” zamiast „(PKWiU 20.42.1)”, „art. 92” z odsyłaczem jako „art. 9210)”, a „SpO2)” jako „SpO,”. W 25 przepisach z kwotami z 11 aktów liczby zgodne z PDF w 25 z 25; „m²” w ustawie o podatkach i opłatach lokalnych w 8 z 8. Na 58 tekstach z PDF podejrzanych numerów przypisów (cyfry zabrane liczbie) było 41, jest 2. Punkt audytu „kwoty obok cyfr przypisów” — wykonany.
- Przypis nie trafia już do sąsiedniego przepisu: k.c. art. 182 § 2 nie kończy się przypisem o wyroku TK K 9/04 (należy do art. 179), k.p.c. art. 50 § 2 — przypisami o wyrokach P 13/19 i P 10/19 (należą do art. 49), a art. 1 k.p.c. to „Art. 1. Kodeks postępowania cywilnego…” z przypisami 2) i 3), nie „Art. 1. 3) Kodeks…”. Ostrzeżenie o wyroku TK w przypisie pojawia się więc przy właściwym artykule. Przypisów wklejonych w treść przepisu było 50, jest 35 na 58 tekstach (29 z nich to DU 2025/615 z podwójną warstwą tekstu); przypis formularza albo tabeli w załączniku nie jest już brany z początku aktu (67 takich przypisań → 0).
- Przypis spod tekstu strony, którego odsyłacza nie udało się ustalić, nie znika i nie udaje przypisu sąsiedniej jednostki: ma etykietę „[przypis N) — bez odsyłacza w treści tej strony; nie przypisuj go do sąsiedniego przepisu]”, stoi przed najbliższym artykułem, paragrafem lub ustępem, a ostrzeżenia o wyroku TK i o przepisach, które jeszcze nie obowiązują, podają go osobno jako nieprzypisany; `--strict` go nie blokuje. Osobne ostrzeżenia dla takiego przypisu sprawdzają tylko testy offline — po poprawce art. 1 k.p.c. w próbie nie został żaden przypis o wyroku TK bez odsyłacza. Na 23 tekstach z PDF takich przypisów jest 6 — wszystkie tam, gdzie PDF ma spację między słowem a odsyłaczem (nagłówki rozdziałów, formularze).
- Punkt wyliczenia w obwieszczeniu Marszałka Sejmu na dole strony („5) art. 48 ustawy … który stanowi: …”) nie jest już brany za przypis. Dotąd ginął bez śladu, a w DU 2026/1473 dałby fałszywą pozycję na liście „PRZEPISY, KTÓRE JESZCZE NIE OBOWIĄZUJĄ”. Na 23 tekstach z PDF poprawionych punktów jest 8 (w k.p. DU 2026/1245 punkt 6 obwieszczenia i podpis dotąd znikały).
- Gdy `pdftotext -bbox` nie zwróci współrzędnych słów, `tekst` ostrzega, że odsyłacze i indeksy górne nie są potwierdzone i liczba tuż przed przypisem może być obcięta, a `--strict` taki tekst blokuje (kod 2); wtedy także analiza zmian pojedynczego artykułu jest oznaczana jako niepewna. Sprawdzone na żywo z `pdftotext`, który odmawia `-bbox`: bez ostrzeżenia wychodziło „152, zł”. Nie dotyczy zeszytów z lat 1990–1999, gdzie współrzędnych się nie używa.
- `--fragment` przyjmuje literę indeksu górnego w zapisie unicode (`"art. 130¹ᵃ"`, `"art. 18³ᵉ"`). Granice artykułów sprawdzone na 58 artykułach z 7 aktów w trzech zapisach indeksu (k.k. 178a, 190a, 115 § 2; k.p.c. 139 i 139¹, 4 i 4¹, 505³⁷; k.p., k.c., k.s.h., Ordynacja podatkowa, ustawa o radcach prawnych): 108 z 108 zapytań trafia we właściwy artykuł (przed poprawką 102), treść 64 fragmentów zgodna z PDF. Punkt audytu „indeksy w k.k. i k.p.c.” — wykonany.
- `tekst` ostrzega, gdy HTML z API ma zamiast tabeli, wzoru albo rysunku tylko „patrz oryginał” (6 z 30 losowych aktów Dz.U. 2024, np. diety zagraniczne w DU 2023/2190), a `--strict` taki pełny tekst blokuje; fragment bez takiego miejsca przechodzi. Gdy nagłówka artykułu brakuje, bo w danych API ma zły numer, narzędzie go wskazuje (k.p.c. DU 2024/1568: art. 15 ma w API nagłówek „Art. 1522.”).
- OCR: nagłówki paragrafów ze śmieciem przed numerem albo z „3”/„5” zamiast „§” są poprawiane, gdy potwierdzają je oba sąsiednie paragrafy — 4 zamiany na 92 kandydatów z 83 stron-skanów, wszystkie sprawdzone na obrazie strony. `--fragment "§ 12"` w DU 1998/875 teraz trafia.
- `tekst … --pdf plik` nie nadpisuje istniejącego pliku: kończy się błędem z kodem 2, zanim cokolwiek pobierze. Nagłówek strony poprzedzony znakiem U+FEFF nie wchodzi już w treść (9 z 58 tekstów; w DU 2026/1391 — 111 razy).
- Próba kontrolna nowej ścieżki odczytu według epok formatu, wynik porównany z wynikiem wersji 2.3.0. Przed ostatnią rundą poprawek: 24 akty z zeszytów 1990–1999 i 2000–2011 — identyczne w 24 z 24; 16 aktów M.P. z lat 2012–2024 — 11 bez zmian, w 5 tylko zmiany zamierzone (usunięty nagłówek strony, wydzielony punkt z odsyłaczem, przypis, który dotąd ginął). Na ostatecznej wersji powtórzona na mniejszej próbie: 7 aktów Dz.U. z lat 1993–2010 — identyczne w 7 z 7; 5 aktów M.P. z lat 2013–2024 — 4 identyczne, w jednym tylko usunięty nagłówek strony; 3 akty z PDF z lat 2014–2022 i 10 tekstów jednolitych Dz.U. 2026 porównane wiersz po wierszu — wszystkie różnice to poprawki opisane wyżej (np. „art. 3866)” → „art. 386” z przypisem 6). Liczby 41 → 2, 50 → 35 i 67 → 0 z punktów wyżej pochodzą z pomiaru przed ostatnią rundą poprawek.
- **Zmiany zachowania:** `--strict tekst` blokuje pełny tekst HTML z „patrz oryginał” oraz tekst z PDF bez współrzędnych słów; przypis bez ustalonego odsyłacza jest drukowany (dotąd ginął); w załącznikach przypis z odległej strony nie jest już dobierany — wynik pisze wtedy, że treści przypisu nie odnaleziono.
- Znane ograniczenia: w k.p. DU 2026/1245 art. 302¹ § 7 przypisy 60–62 zostają w treści przepisu (odsyłacz stoi za indeksem górnym); DU 2025/615 ma strony z podwójną warstwą tekstu i bywa przemieszany; objaśnienia pod tabelą nie są łączone z odsyłaczami w komórkach, a wielowierszowe komórki bywają przemieszane; w DU 1994/73 (OCR) kilka paragrafów ginie przez kolejność łamów; odsyłacz oddzielony w PDF spacją od słowa zostaje w tekście jako „N)”.
- Audyt, „`struktura` a spis treści PDF” — wykonane, bez zmian: 7 aktów, w tym 4 kodeksy — liczba ksiąg, tytułów, rozdziałów, oddziałów i artykułów zgodna w 7 z 7, działów w 6 z 7. Różnice leżą w danych API (k.p.c. DU 2024/1568: brak „DZIAŁ IIda” w `/struct`, art. 15 jako „Art. 1522.”). Teksty jednolite bez HTML nie mają `/struct`, więc tam porównania nie da się zrobić.
- Audyt, „treść załączników i tabel” — wykonane: 13 aktów z załącznikami z lat 1994–2026, z HTML i z PDF — załącznik obecny i we właściwym miejscu w 13 z 13; pełny `tekst` ma ostatni paragraf w 11 z 11 aktów i podpis w 8 z 8 tekstów z PDF (HTML z API podpisu nie zawiera). Zgodność wartości z wierszami tabeli sprawdzona tylko w 3 tabelach (17 z 17 wartości).

### EUR-Lex

- `skonsolidowany` wskazuje jako AKTUALNĄ najnowszą wersję skonsolidowaną, która już obowiązuje, a wersje z datą przyszłą oznacza „PRZYSZŁA — jeszcze NIE obowiązuje”. Dotąd dla CRR (`02013R0575-20270101`) i Wypłacalności II (`02009L0138-20270130`) narzędzie wskazywało jako aktualną wersję stosowaną dopiero od 2027 r., a `--strict` blokował obowiązującą `02013R0575-20260626` jako „starszą”. Na 16 często zmienianych aktach właściwa wersja była wskazana w 14, po poprawce w 16. `--strict` blokuje teraz tekst wersji przyszłej.
- `skonsolidowany` i `tekst` obowiązującej wersji ostrzegają, gdy akt zmieniający przyjęty po jej dacie nie figuruje w żadnej wersji skonsolidowanej albo tylko w przyszłej. Np. rozporządzenie 883/2004 ma najnowszą konsolidację z 31.07.2019, a nowelizacja 2026/2359 stosuje się częściowo od 1.11.2026. Na 16 aktach dotyczy to 5; dotąd narzędzie milczało. To ostrzeżenie, nie blokada `--strict`: CELLAR nie podaje, od kiedy zmiana się stosuje.
- `tekst --fragment` wycina po polsku i po angielsku tę samą jednostkę. Na 1824 artykułach z 10 aktów (1995–2024), w obu językach: 197 fragmentów miało doklejony nagłówek następnej sekcji lub rozdziału (np. angielski art. 12 RODO kończył się „Section 2”), wszystkie 898 fragmentów dyrektywy VAT było oznaczonych „[w załączniku: ZAŁĄCZNIK XII – TABELA KORELACJI]” przez pozycję spisu treści, a angielski art. 519e CRR nie był znajdowany. Po poprawce każda z tych grup ma 0 przypadków, a koniec fragmentu jest ten sam w obu językach w 1823 z 1824 artykułów — jedyna różnica leży w źródle (polska wersja skonsolidowana CRR nie ma art. 338, także w PDF).
- `meta` podaje publikację w Dz.U. UE (np. „Dz.U. L 119 z 4.5.2016”) obok daty aktu, opisanej jako data przyjęcia, nie publikacji; numer wydania i data zgodne z urzędowym PDF w 9 z 9 aktów. Numeru strony narzędzie nie podaje, bo metadane CELLAR nie są tu wiarygodne. `meta` pisze „data nieokreślona” zamiast zastępczej daty 1001-01-01 i przy sprostowaniu aktu zmieniającego nie wskazuje już wersji skonsolidowanej innego aktu.
- Kody wyjścia jak w Portalu Orzeczeń MS: 1 oznacza tylko zweryfikowany brak (`szukaj` bez trafień, frazy nie ma w tekście HTML, akt nie ma wersji skonsolidowanych lub powiązań), 2 — każdy błąd (sieć, zły lub nieistniejący CELEX, blokada `--strict`, brak frazy w tekście z PDF). Dotąd błąd też dawał 1, a `odniesienia` dla nieistniejącego CELEX — 0.
- **Zmiana formatu:** `skonsolidowany --json` zwraca obiekt (`aktualna`, `przyszle`, `wersje`, `zmiany_nieujete`) zamiast listy.
- `tekst --pdf` nie nadpisuje istniejącego pliku; `szukaj` bez trafień w języku innym niż polski podaje wskazówki dla tego języka.
- Audyt, „wybór wersji skonsolidowanej”, „rozbieżność PL/EN” i daty w EUR-Lex — wykonane, z naprawami wyżej. Wejście w życie, daty stosowania i terminy transpozycji zgodne z przepisami końcowymi w 8 z 8 aktów. Źródłem porównania były urzędowe PDF z CELLAR i nagłówki dokumentów skonsolidowanych; porównania ze stroną eur-lex.europa.eu nie wykonano, bo odpowiada automatom wyzwaniem antybotowym.

### E-dzienniki urzędowe województw

- Stawki z prawej kolumny listy stawek stoją przy swojej literze. Dotąd w uchwale podatkowej SK 2026/3601 kwota wchodziła w środek zdania („1,20 zł zakwalifikowania w ewidencji…”), a litera rozpadała się na dwa akapity. Na 27 aktach z 15 hostów zmienił się tylko ten przypadek; kwoty zgodne z PDF w 22 z 22 aktów z kwotami.
- `tekst` ostrzega o stronach PDF bez warstwy tekstowej (rysunek planu, zeskanowany załącznik) i podaje ich numery, a brak frazy przy takich stronach nie jest już „zweryfikowanym brakiem”. Dotąd w planie miejscowym WP 2026/8451 strony 9–15, w tym skan rozstrzygnięcia o uwagach, znikały z tekstu bez słowa.
- Błąd 5xx serwera dziennika jest opisany jako awaria po stronie serwera, a nie brak aktu, z radą ponowienia i linkiem do strony dziennika. Dotąd `akt MZ 2026 100` kończył się samym „BŁĄD HTTP 503: <adres>”.
- `tekst … --pdf plik` nie nadpisuje istniejącego pliku (dotąd nadpisywał bez słowa).
- Kody wyjścia jak w Portalu Orzeczeń MS: 1 oznacza tylko zweryfikowany brak (pełny rocznik bez trafień albo frazy nie ma w pełnym tekście z PDF), 2 — wszystko inne (awaria serwera, TLS, zły argument, nieistniejąca pozycja, blokada `--strict`). Dotąd wszystko kończyło się kodem 1.
- Bezpieczeństwo TLS: certyfikat pośredni dociągnięty z sieci nie może stać się kotwicą zaufania także na Pythonie 3.8 i 3.9 — dotąd zabezpieczenie działało tylko od 3.10.
- `LB` to lubelskie; narzędzie przypomina, że dawny kod ISO PL-LB oznaczał lubuskie (`LS`), a dawne kody ISO LU, MA, PD i WN dostają podpowiedź właściwego kodu. Przegląd 931 skrótów potwierdził, że niejednoznaczny skrót zawsze kończy się błędem z listą kandydatów.
- Audyt, „hosty” — wykonane: 27 aktów z 15 z 16 dzienników porównanych z urzędowym PDF — tytuł, data aktu, data ogłoszenia i liczba stron zgodne 27 z 27, treść kompletna. Zachodniopomorski działa. Mazowiecki w dniu kontroli zwracał 503 (awaria serwera) — niesprawdzony. Dolnośląski odpowiadał wolno (66 s na rekord), przez co `akt DS` przekraczał limit czasu.
- Audyt, „AIA dla LS i LD” — wykonane: lubuski i łódzki działają bez ręcznego pakietu certyfikatów, z pełną weryfikacją TLS.
- Audyt, „treść załączników i tabel” — wykonane: 10 aktów z załącznikami na 9 hostach i 4 tabele porównane z obrazem strony; zgodne poza dwoma błędami naprawionymi wyżej. Zapis „m²” zgodny z PDF w 15 z 15 aktów. Znane ograniczenie: pusta komórka tabeli znika bez śladu, a wielowierszowe nagłówki tabel bywają przemieszane (wartości i ich kolejność są poprawne).
- Audyt, „przestarzała lista rocznika `limit=100000`” — wykonane: narzędzie nie używa tego parametru; lista bez limitu była pełna na trzech sprawdzonych hostach. Kopia serwera pod tym limitem nadal bywa kilka dni nieaktualna (PM: brak 123 aktów i 8 nieaktualnych statusów).

### Rejestr umów

- `umowa` ostrzega, gdy status to „Aktywna”, a wśród zmian jest rozwiązanie, wypowiedzenie, odstąpienie albo wygaśnięcie umowy (np. 392 z 7 805 umów ze zmianą „rozwiązanie” ma w rejestrze status „Aktywna”), oraz gdy aneks dotyczy wartości: rejestr ma jedną kwotę, czasem zaktualizowaną po aneksie, a czasem nie, i nie podaje wartości pierwotnej.
- `umowa` drukuje strony umowy w stałej kolejności: pierwsza to jednostka, która wpisała umowę, pozostałe są porządkowane. API zmieniało kolejność pozostałych stron między odczytami (3 z 3 umów z trzema stronami), więc numeracja „2./3.” była przypadkowa.
- „Brak wyników” podpowiada przyczynę według użytych filtrów: brak polskich znaków lub skrót w nazwie (np. „COMPENSA TOWARZYSTWO UBEZPIECZEŃ” 1342 trafienia, bez „Ń” 0, „Compensa S.A.” 0), błędna suma kontrolna NIP/REGON, rola strony, daty sprzed 1.07.2026 — i przypomina, że zero trafień nie dowodzi braku umowy. Dotąd komunikat był stały i mówił o przedmiocie umowy także przy szukaniu po wykonawcy.
- `najnowsze` wyjaśnia, że data publikacji ma dokładność dnia, a `szukaj` przy kolejnych stronach radzi zamrozić zbiór filtrem `--pub-do`: rejestr rośnie w ciągu dnia (16 nowych umów w pierwszych 150 pozycjach między dwoma odczytami), więc strony pobierane po kolei mogą się przesuwać. Przy równych kluczach sortowania stronicowanie jest stabilne (150 wierszy na 3 stronach bez powtórzeń i luk).
- Odpowiedź HTML zamiast danych (po serii zapytań) daje komunikat „odczekaj i ponów” zamiast mylącego „sprawdź endpoint”.
- Kody wyjścia: 1 oznacza tylko zweryfikowany brak wyników, 2 — błąd sieci lub HTTP, limit, zły argument, nieistniejącą umowę albo nieprzewidziany błąd. Dotąd wszystko kończyło się kodem 1.
- Audyt, „NIP/REGON i daty wobec interfejsu rejestru oraz kompletność `najnowsze`” — wykonane: 13 umów z 11 województw (aneks, rozwiązanie, wykonawcy zagraniczni, konsorcjum, kwoty od 0,01 do 73 mln) porównanych z interfejsem rejestrumow.gov.pl i surowym API. Interfejs korzysta z tego samego API; zgodnych 446 z 446 pól szczegółów umowy i 91 z 91 pól wiersza wyszukiwania; licznik „wszystkich umów” równy licznikowi interfejsu.
- Audyt, „waluta” — bez zmiany zachowania: API nie ma pola waluty, więc narzędzie nadal drukuje kwotę bez „zł”; dokumentacja odnotowuje, że interfejs rejestru pokazuje „zł” przy każdej kwocie (13 z 13 umów, także z wykonawcą zagranicznym). Limit zapytań (HTTP 429) sprawdzony tylko w testach offline: na żywo blokada przyszła jako odpowiedź HTML, nie jako 429.

### SAOS

- Dokument typu „uzasadnienie” nie jest już zawsze opisywany jako „data sporządzenia UZASADNIENIA, NIE data wyroku” — to bywało nieprawdą. Na 22 uzasadnieniach porównanych z portalem MS 12 miało w SAOS datę uzasadnienia, 6 datę wyroku, a 4 były nie do ustalenia (np. VI Ka 468/21: 22.10.2021 w SAOS to data wyroku, uzasadnienie jest z 9.11.2021). Narzędzie rozstrzyga to datą dokumentu z identyfikatora portalu MS i nagłówkiem treści, a na liście wyników pisze „data uzasadnienia albo wyroku”.
- `szukaj --haslo` nie udaje już braku orzeczeń. SAOS ma hasła tematyczne tylko dla sądów powszechnych (0 haseł w 300 orzeczeniach SN, TK i KIO), więc `--haslo` z `--sad SN|TK|KIO|admin` przy zerze kończy się błędem (kod 2) z gotowym zapytaniem frazą. Hasło spoza słownika SAOS daje błąd z podobnymi hasłami (np. „przestępstwo przeciwko zdrowia” → „przestępstwo przeciwko zdrowiu”), a przy wynikach narzędzie wymienia inne odmiany hasła (1882 i 256 trafień dla liczby pojedynczej i mnogiej). Słownik pochodzi z podpowiadacza wyszukiwarki SAOS, spoza udokumentowanego API; gdy nie odpowie, narzędzie kończy się kodem 2 i niczego o haśle nie twierdzi.
- `szukaj` i `sygnatura` przy zerze trafień dla sądów powszechnych podają gotową komendę Portalu Orzeczeń MS. Dla sygnatury sądu powszechnego `sygnatura` nie wypisuje już nieistotnych uwag o zbiorach SN, TK i KIO.
- Z `--json` ostrzeżenia trafiają na stderr, a stdout pozostaje surowym JSON-em. Dotąd ginęły: data z przyszłości, typ „uzasadnienie”, spłaszczone indeksy SN/TK/KIO, brak treści z komendą do portalu MS, sądy administracyjne, luźne `--przepis`, ta sama sygnatura w różnych sądach.
- Kody wyjścia jak w Portalu Orzeczeń MS: 1 oznacza tylko zweryfikowany brak (zero trafień, frazy nie ma w treści), 2 — wszystko inne (sieć, przerwa techniczna, zły argument, nieistniejące id, blokada `--strict`, hasło spoza słownika). Dotąd np. `orzeczenie 999999999` (HTTP 404) kończyło się kodem 1 jak „brak wyników”, a `--fragment` przy orzeczeniu bez treści — kodem 0.
- Audyt, „luki pokrycia SAOS” — wykonane: z 40 orzeczeń portalu MS (po 10 z publikacji z 11.2021, 11.2024, 05.2026 i 12.11.2026) w SAOS było 39, także wszystkie 10 opublikowanych dzień wcześniej; daty publikacji zgodne 39/39. Brakujące (XXVIII C 22637/22) pochodzi z wydziału SO w Warszawie, którego nie ma w słowniku sądów SAOS. To próba, nie wskaźnik pokrycia.
- Audyt, „data orzeczenia a data publikacji” — wykonane dla sądów powszechnych (poza uzasadnieniami 22 z 23 dat orzeczenia zgodnych z portalem MS, w jednym przypadku to SAOS ma właściwą datę) i KIO (8 z 8 zgodnych z wyszukiwarką UZP). Otwarte: daty SN (sn.pl za filtrem antybotowym — świadomie bez zapytań), daty TK i oznaczenie prawomocności w SAOS.

### UODO

- `szukaj` i `szukaj --tytul` nie dają już fałszywego zera ani odwróconych wyników przy konstrukcjach wyrażeń regularnych, które API rozumie inaczej niż Python. Pomiar 13.11.2026 (ok. 90 zapytań): `\b`, `\B`, `\A`, `\M` oraz `^` i `$` w treści dawały 0 trafień, choć pasujące decyzje istnieją; `\D`, `\S`, `\W` działały odwrotnie; `\Z`/`\z` kończyły się HTTP 500. Narzędzie zamienia je na równoważnik rozumiany przez API (`\b` → `\y`, `\S` → `[^[:space:]]`) albo usuwa kotwicę — i pisze, co wysłało oraz że po usunięciu kotwicy wynik może być szerszy. Surowy `--warunek` idzie bez zmian; z taką konstrukcją i pustym wynikiem podaje poprawioną postać i kończy się kodem 2.
- Kod wyjścia 1 oznacza już tylko zweryfikowany brak wyników (zero trafień poprawnego zapytania albo brak frazy `--fragment` w treści decyzji). Błąd sieci lub HTTP, nieoczekiwana odpowiedź API, zły argument, nieznana sygnatura, blokada `--strict`, pusty wynik filtra daty publikacji w obrębie strony i nieprzewidziany wyjątek dają kod 2. Dotąd wszystko kończyło się kodem 1, więc skrypt nie odróżniał awarii od „nie ma takiej decyzji”.
- `decyzja` pokazuje w bloku „Kontrola sądowa” i w zapytaniach CBOSA także orzeczenie podpięte pod wpis „Uprawomocnienie” (3 decyzje w portalu, np. ZSOŚS.440.8.2018 → NSA III OSK 2986/21); dotąd było pomijane.
- Przy decyzji uchylonej wiersz statusu mówi „UCHYLONA wg historii portalu” z sygnaturą wyroku. Dotąd pod nagłówkiem „DECYZJA UCHYLONA” stało „nonfinal (NIEPRAWOMOCNA)” albo „final (prawomocna wg portalu)”, gdy pole API nie odzwierciedlało uchylenia — 9 decyzji w portalu.
- Audyt, punkt „uodo → cbosa” — wykonany w części: 15 decyzji z lat 2019–2026 (wszystkie statusy) porównanych ze stroną portalu. Daty zgodne 15/15; wpisy kontroli sądowej 14/15 (brakujący wyrok NSA — naprawione); status zgodny z etykietą portalu 12/15, a 3 różnice to świadomie ostrożniejszy stan „NIEUSTALONY”, gdy sąd rozpatrywał sprawę, a portal nie podaje rozstrzygnięcia. Porównanie z CBOSA pozostaje otwarte — serwer CBOSA w dniu kontroli nie odpowiadał.

## 2.3.0 — 2026-11-13

### ELI — strony-skany odczytane przez OCR

- `tekst --fragment "§ N"` znajduje paragrafy na stronach-skanach, na których OCR odczytał „§” jako „8” (zgłoszenie #15). Dotąd np. w Dz.U. 1998 poz. 875 tylko 1 z 21 paragrafów zaczynał się od „§”, a `--fragment "§ 11"` kończył się „Nie znaleziono frazy”; teraz `"§ 11"`, `"§ 20"` i `"§ 2"` trafiają. Narzędzie zamienia „8 11.” i sklejone „85.” na początku wiersza tylko wtedy, gdy potwierdza to ciąg numeracji paragrafów aktu, więc wiersze tabel i punkty wyliczeń 80–89 zostają bez zmian. Poprawiane są też jednoznaczne odesłania w zdaniu („o których mowa w § 1 ust. 2”, „określone w § 7—13”).
- Pomiar na 58 stronach-skanach (37 z lat 1990–1999, 21 z lat 2000–2011, 26 aktów; 7 stron odłożonych do sprawdzenia po zamrożeniu reguł): paragrafów zaczynających się od „§” 85 → 156, odesłań poprawionych 6, fałszywych zamian 0. Każdą zamianę potwierdza ciąg § 1…N aktu, a wszystkie sklejone i odesłania także obraz strony PDF. Niepoprawionych zostaje 10 nagłówków (ok. 6%): z dodatkowym znakiem przed numerem („„8 12,”), z dwoma łamami sklejonymi przez OCR albo z inną cyfrą zamiast „§” („586.”) — tekst z OCR nadal ma ostrzeżenie o niepewności.
- Poprawki tekstu z OCR działają także na stronach odczytanych wcześniej: pamięć podręczna trzyma surowy wynik OCR, a poprawki idą po odczycie. Dotąd strona zapisana przed poprawką zostawała z błędem na stałe (np. Dz.U. 1992 poz. 413 pokazywała „$ 2” zamiast „§ 2”).

### Portal Orzeczeń MS

- Nowa opcja `--wszystkie` w `szukaj` i `sygnatura` zwraca pełną listę trafień zapytania (zgłoszenie #17). Portal zmienia między zapytaniami kolejność pozycji o równym kluczu sortowania, więc strony pobierane po kolei powtarzały jedne orzeczenia, a innych nie pokazywały wcale — przy każdym sortowaniu, także po dacie. `--wszystkie` pobiera wszystkie strony, łączy pozycje po `id` i w razie braków powtarza pobieranie (najwyżej 3 rundy); wynik ma pole `kompletna`, liczbę rund i zapytań oraz kolejność ustaloną lokalnie (data orzeczenia, potem ID). Gdy kompletu nie uda się zebrać, narzędzie kończy się kodem 2 i nie wypisuje niepełnej listy.
- `--wszystkie` ma stały limit 200 trafień: przy większej liczbie kończy się błędem po jednym zapytaniu i każe zawęzić zapytanie (sąd, wydział, krótszy zakres dat). Pobiera tylko pozycje listy, bez metryk i treści orzeczeń, z dotychczasowym odstępem 0,6 s między zapytaniami — najwyżej 60 zapytań.
- Bez `--wszystkie` `szukaj` i `sygnatura` działają jak dotąd (jedna strona, domyślne sortowanie bez zmian), ale przy ponad 10 trafieniach ostrzegają, że lista złożona ręcznie ze stron może być niepełna, i odsyłają do `--wszystkie`.
- Pomiar `--wszystkie` 13.11.2026: SR w Giżycku (72 trafienia) — komplet w 3 z 3 przebiegów, w 1–3 rundach (8–18 zapytań); apelacja warszawska, jeden dzień (28 trafień z tą samą datą) — komplet w 2 z 3 przebiegów, trzeci po 3 rundach zebrał 26 z 28 i skończył się błędem. Przy wielu orzeczeniach z tą samą datą 3 rundy bywają więc za mało; narzędzie zgłasza wtedy błąd, a dokumentacja każe zawęzić zapytanie. W tym pomiarze pięć dalszych przebiegów przerwał błąd połączenia z portalem (przekroczony czas, zerwane połączenie): `--wszystkie` nie ponawia po takim błędzie, tylko kończy się kodem 2 bez listy.
- Pomiar stronicowania bez `--wszystkie` 13.11.2026, unikalne pozycje na wszystkich stronach: SR w Giżycku, wydział 06, 2024 r. (72 trafienia) — `score` 48–60, `istotnosc` 51–55, `datapublikacji` 60, `data` malejąco 71–72, `data` rosnąco 72; apelacja warszawska, jeden dzień (28 trafień z tą samą datą) — `data` 18–26, `score` 20. Suma dwóch przebiegów dała w tym drugim zapytaniu komplet 28.
- Komunikaty i dokumentacja nie twierdzą już, że portal nie wydaje treści orzeczeń opublikowanych od 24.09.2026. Sprawdzone 13.11.2026 na 59 dokumentach (34 opublikowane 24.09–9.10, 21 opublikowanych 12.10–12.11, 4 kontrolne sprzed awarii): wszystkie mają treść, żaden nie zwraca „Błąd danych”. Gdy portal zwróci tę stronę, narzędzie nadal kończy się kodem 2 i mówi, co robić, ale bez wskazywania trwającej awarii.
- `metryka` nie ostrzega już o braku zakładek „Powołane przepisy”/„Orzeczenia podobne”: 7 z 59 dokumentów ich nie ma i wszystkie 7 mają treść, więc uwaga byłaby fałszywym alarmem.

### SAOS

- `orzeczenie` nie twierdzi już, że treść orzeczenia sądu powszechnego „jest niedostępna u źródła”. Wydanie 2.2.0 wpisało tak na stałe dla publikacji od 24.09.2026 (awaria Portalu Orzeczeń MS), a portal od dawna wydaje te treści — np. `orzeczenie 553102` (II K 295/25, SR w Kętrzynie) dalej nie ma tekstu w SAOS, ale portal MS podaje 16 331 znaków. Teraz każde orzeczenie sądu powszechnego bez treści w SAOS dostaje gotową komendę do portalu MS (`orzeczenia_ms.py orzeczenie <ID>`, identyfikator z linku źródłowego SAOS). Próba 13.11.2026: 200 z 578 orzeczeń z 1.09–10.10.2026 — bez treści 36, wszystkie z publikacją 24.09–9.10 i wszystkie z identyfikatorem portalu; 3 z 3 sprawdzonych portal MS wydaje z treścią.
- Orzeczenia z datą z przyszłości (błąd w danych SAOS, np. I ACa 772/13 z datą 3013-12-04) są oznaczane na liście wyników, w `sygnatura` i w `orzeczenie`; dotąd wychodziły na początek listy bez słowa. Taka data nie przesuwa już granicy zamkniętych zbiorów SN, TK i KIO, więc nie może wyłączyć ostrzeżenia „zbiór kończy się na…” ani blokady `--strict` (dziś żaden z tych trzech zbiorów nie ma takiego rekordu).
- Link do orzeczenia SN: od października 2026 sn.pl odpowiada skryptom stroną filtra antybotowego, więc bezpośredni link z wydania 2.2.0 zwykle się nie pojawia — narzędzie podaje wtedy wyszukiwarkę SN z instrukcją „wpisz sygnaturę”. Dokumentacja mówi to wprost, a próba ustalenia linku trwa najwyżej 7 s (było 20). Filtra narzędzie nie obchodzi.
- Komunikat o przerwie technicznej SAOS wskazuje, gdzie szukać w tym czasie (sądy powszechne — prawo-pl-orzeczenia-ms, sądy administracyjne — prawo-pl-cbosa, SN — wyszukiwarka sn.pl). Z dokumentacji zniknęło niezweryfikowane twierdzenie, że przerwy są tylko nocą.
- Odrzucone (zgłoszenie #16): kanał orzeczeń SN przez API wyszukiwarki sn.pl wywoływane z karty przeglądarki (Chrome DevTools Protocol). To obejście filtra antybotowego, wymaga sterowania przeglądarką użytkownika i łamie zasadę „tylko biblioteka standardowa”.

### UODO

- `szukaj` i `szukaj --tytul` działają dla fraz z nawiasem lub plusem, np. `szukaj "lit. f)"` (art. 6 ust. 1 lit. f) RODO), `"(monitoring"`, `"C++"`. Dotąd taka fraza kończyła się gołym „BŁĄD HTTP 500”, bo API traktuje frazę jako wyrażenie regularne. Teraz fraza, która nie jest poprawnym wyrażeniem, jest szukana dosłownie, a narzędzie pisze, w jakiej postaci ją wysłało (`lit\. f\)`). Świadome wyrażenia (`monitoring|biometr`) działają jak dotąd; `--warunek` idzie bez zmian.
- Gdy API mimo to odpowie błędem 5xx na wyrażenie regularne ze znakiem specjalnym, komunikat podpowiada, że przyczyną może być składnia wyrażenia (API odrzuca m.in. grupy nazwane), i jak zapisać frazę dosłownie.
- Pomiar na żywo 13.11.2026, ok. 60 zapytań: każdy z 14 znaków specjalnych poprzedzony ukośnikiem odwrotnym API przyjmuje; trafienia dla `(monitoring` sprawdzone w treści dwóch decyzji (DKN.5131.4.2024, DKN.5131.51.2021).

### Testy i CI

- CI uruchamia walidator i testy silników na Pythonie 3.8, 3.9 i 3.15 — dotąd tylko na jednej wersji, choć README obiecuje „Python 3.8+”. Wersje 3.8 i 3.9 biegną na Ubuntu 24.04, bo nowsze obrazy ich nie mają.
- `tools/release_notes.py` działa na Pythonie 3.8 (dotąd kończył się błędem na `str.removeprefix`), a dwa testy `tools/test_edzienniki.py` przechodzą na 3.8 i 3.9. Sam silnik e-dzienników działał na tych wersjach poprawnie — błąd był w testach (sprawdzone na lokalnym serwerze z przekierowaniem na `404_notfound`).
- Workflow ma najmniejsze potrzebne uprawnienia: zapis do repozytorium dostaje tylko zadanie publikujące wydanie, a nie zadanie, które uruchamia testy z pull requestów. Akcja publikująca wydanie jest przypięta do pełnego SHA commita (v3.0.4) zamiast do ruchomego tagu.

## 2.2.0 — 2026-10-05

### Modele i dokumentacja

- Skille są optymalizowane i testowane pod modele Claude Fable 5.1 i Claude Opus 5.5: oba przeszły ten sam zestaw 10 zadań z pułapkami wykrytymi w tym wydaniu z wynikiem 10/10 (wybór skilla, ostrzeżenia, brak cytowania z pamięci, poprawność) — opis w `docs/test-modeli-2026-10.md` i w README.
- README, instrukcja Claude Desktop (osiem skilli), opisy pluginów i AGENTS.md zaktualizowane do stanu 2.2.0; raport audytu z sierpnia ma notę o stanie punktów z „Luk”.

### ELI — tekst ujednolicony i przepisy, które jeszcze nie obowiązują

- `tekst` dla kodeksów czytanych z PDF tekstu ujednoliconego Kancelarii Sejmu (m.in. k.p.c., k.k., u.k.s.c., Konstytucja) nie wkleja już notek z marginesu w treść przepisów. Dotąd `tekst DU 2026 468 --fragment "art. 461"` zwracał zdanie przetykane notką „…stosunku § 1 1 w art. 461 wejdzie w życie z pracy…". Notka wychodzi teraz osobno jako `[margines: Nowe brzmienie … wejdzie w życie z dn. 5.11.2026 r. (Dz. U. … poz. 1046).]`, a brzmienie obecne `[ … ]` i przyszłe `< … >` są osobnymi akapitami.
- Nagłówek takiego tekstu mówi, że to nieurzędowy tekst ujednolicony z datą wydruku i listą „Opracowano na podstawie”. Dotąd był podpisany samą datą stanu prawnego t.j., a lista „zmian po t.j.” kazała nanosić ręcznie zmiany, które w tekście już są. Pozycje tej listy są teraz oznaczone jako uwzględnione albo spoza podstawy tekstu.
- Przed tekstem i fragmentem pojawia się ostrzeżenie „PRZEPISY, KTÓRE JESZCZE NIE OBOWIĄZUJĄ” z datami — z notek tekstu ujednoliconego i z przypisów t.j. „wejdzie w życie z dniem …” (np. k.c. art. 860 § 3–4 od 1.11.2028), także gdy fragment leży wewnątrz dodanego działu (k.p.c. dział IVFA od 28.10.2026). `--fragment` znajduje artykuły dodane lub zmienione w nawiasach (`<Art. 477⁶ᵃ.`).
- `meta` i `tekst` ostrzegają, gdy akt jeszcze nie wszedł w życie (np. DU 2026/1046 — status API „obowiązujący”, wejście w życie 5.11.2026) albo gdy część przepisów wchodzi w życie później według „Uwag”. `meta` podaje urzędową formę cytatu („Dz. U. z 2001 r. Nr 112, poz. 1198”) i, przy akcie uchylonym, akt uchylający.

- Notki o przyszłym brzmieniu są oddawane w całości także w liczbie mnogiej („wejdą w życie”, „utracą moc”), na dole strony, przy tabelach i gdy dwie notki na siebie nachodzą, i przypinane do artykułu, którego dotyczą. W przeglądzie wszystkich 186 obowiązujących tekstów ujednoliconych bez HTML poprawnie oddanych jest 1119 z 1120 notek (pierwsza wersja poprawki: 814), a w żadnym akcie notka nie wpada w treść przepisu (było 47 aktów, m.in. Ordynacja podatkowa, k.p.k., k.k.s., p.p.s.a.).
- Notka „wejdzie w życie z dniem określonym w komunikacie” daje ostrzeżenie „termin wejścia w życie nieznany”; przypis przy nagłówku rozdziału (np. k.wyb. rozdział 11b) ostrzega przy każdym artykule tego rozdziału.
- Indeks górny sklejony w PDF jest rozpoznawany (art. 13¹ nie udaje już „Art. 131.”), a zapis z `struktura` („art. 7_1”) działa w `--fragment`; `struktura` podaje gotową postać „art. 7(1)”. Lista „Opracowano na podstawie” nie gubi pozycji po kropce w środku, a rozstrzelony tytuł („M IN I S TR A F IN AN SÓ W”) jest sklejany.

- `--fragment "§ N"` i `--fragment "art. N § M"` wycinają dokładnie jeden paragraf. Dotąd w rozporządzeniach fragment zaczynał się w środku wyrazu albo od końca poprzedniego paragrafu (np. `tekst DU 2017 1692 --fragment "§ 4"` dawał 1609 słów zamiast 301); w aktach z artykułami narzędzie pokazuje wszystkie trafienia z artykułem, w którym leżą.
- Na tekście jednolitym z obwieszczeniem Marszałka lista nowelizacji jest porównywana z obwieszczeniem: zmiany ujęte w t.j. są oznaczone „UWZGLĘDNIONA”, a nieobjęte — „NIE objęta t.j.”. Dotąd np. k.p. (DU 2026/1245) podawał nowelizację DU 2026/1046 jako zmianę „po tekście jednolitym”, choć t.j. ją już obejmuje. Przypisy odsyłające do innych przypisów są rozwijane, więc przy dwóch brzmieniach przepisu (art. 94³ k.p.) widać, które obowiązuje dziś.
- `--strict` blokuje tekst, w którym brakuje treści stron PDF bez warstwy tekstowej; w ścieżce HTML tytuł aktu nie jest sklejany („Ministra Zdrowiaz dnia”), znika artefakt „Pokaż całość” i podwójne przypisy.

### ELI — akty Dz.U. i M.P. 2000–2011 z PDF (PR #14, PolskiAgentW)

- `tekst` dla aktów Dz.U. i M.P. 2000–2011 bez HTML (M.P. z tych lat nie ma HTML wcale) zwraca tekst samego aktu, łam po łamie, z poprawnymi polskimi literami. Dotąd łamy się mieszały („ustawy z dnia § 4. 1. Minimalna norma”), litery były zniekształcone („Za∏àcznik”), więc `--fragment` nie znajdował fraz z polskimi znakami, a tekst zawierał sąsiednie akty z tych samych stron zeszytu (`tekst DU 2003 991` zaczynał się od załącznika do poz. 990).
- Po recenzji: tabele nie są rozrywane na łamy (stawki zostają przy pozycjach), koniec aktu jest rozpoznawany po tytule następnego aktu (komórka tabeli z liczbą nie ucina już aktu), zniekształcone litery są rozpoznawane po treści strony (także DU 2010 poz. 1), ze znaku wodnego www.rcl.gov.pl nie zostają resztki, a ostatni akt zeszytu nie zawiera stopki wydawniczej z ceną i ISSN.
- `tekst` dla ogłoszonych aktów Dz.U. i M.P. z lat 1990–1999 bez HTML zwraca sam akt, łam po łamie, bez nagłówków stron, spisu treści zeszytu, sąsiednich aktów i ogłoszeń wydawcy; wynik ostrzega, że warstwa tekstowa tych PDF to OCR, więc liczby, daty i kwoty trzeba sprawdzić w PDF. Na 24 aktach z lat 90. porównanych z HTML odsetek słów we właściwej kolejności wzrósł z 0,58 do 0,90, bez pogorszenia w żadnym akcie.
- W zeszytach 2000–2011 spis treści pierwszej strony nie psuje już podziału na łamy, a akt zaczynający się od sygnatury („Sygn. akt”) jest poprawnie wycinany.
- Strony-skany bez warstwy tekstowej są odczytywane przez OCR, gdy w systemie jest `tesseract` z językiem polskim: do 10 stron samodzielnie, dłuższe skany z `tekst … --ocr` (ok. 7 s na stronę; wynik zapamiętywany na dysku), `--bez-ocr` wyłącza OCR. Tekst z OCR ma wyraźne ostrzeżenie, że litery, cyfry, daty i kwoty mogą być przekłamane, a `--strict` go blokuje. Np. DU 1992 poz. 413 (sam skan) dotąd kończyło się błędem „pdftotext nie zwrócił tekstu”.
- Zeszyty 2000–2011: strony z reklamą wydawcy nie są doklejane do ostatniego przepisu aktu (DU 2010/1128, 2010/20), indeks górny jest odczytywany (art. 222¹ zamiast „art. 2221”), a wyraz łamany z powtórzonym dywizem jest scalany („Środkowo-Wschodniej”).
- Przypisy z dołu łamu w zeszytach 1990–2011 trafiają pod akapit, którego dotyczą, zamiast w środek tekstu (na 109 losowych zeszytach przypisy bez treści: 372 → 135), a podpis dosunięty do krawędzi lewego łamu nie przestawia już kolejności łamów.
- `tekst` ostrzega, ile stron PDF nie ma warstwy tekstowej (np. DU 2010 poz. 1: 563 z 565 stron to skany) — tej treści w wyniku nie ma.
- Na 25 losowych aktach Dz.U. 2000–2011, porównanych z ich wersją HTML, średni odsetek słów we właściwej kolejności wzrósł z ok. 0,49 do ok. 0,80, bez pogorszenia w żadnym akcie.

### Rejestr umów

- Gdy API ogranicza liczbę zapytań (HTTP 429), narzędzie samo czeka i ponawia zapytanie (do 60 s) zamiast od razu kończyć błędem.
- Kwoty są pokazywane bez „zł”, a `umowa` mówi wprost, że rejestr nie podaje waluty ani tego, czy kwota jest netto czy brutto — dotąd dopisek „zł” sugerował złotówki także przy umowach zagranicznych.

### E-dzienniki urzędowe województw

- `tekst` ostrzega o stwierdzonej nieważności aktu (z tytułem rozstrzygnięcia nadzorczego lub uchwały RIO i unieważnionym paragrafem), o sprostowaniach, uchyleniach i zmianach. Dotąd `tekst DS 2026 584 --fragment "wyniki pracy placówki"` podawał unieważniony § 6 ust. 4 bez słowa, także z `--strict`. Teraz `--strict` blokuje akt nieważny w całości, fragment z unieważnionej jednostki i sytuację, gdy nie da się pobrać powiązań; nieważność w części i sprostowanie dają głośne ostrzeżenie.
- `akt` podaje zakres nieważności z tytułu rozstrzygnięcia (np. „§ 6 ust. 4”), urzędową formę cytatu („Dz. Urz. Woj. Dolnośląskiego z 2026 r. poz. 584”) i datę wejścia w życie ze źródłem, gdy rejestr ją podaje.
- Dziennik mazowiecki znów działa z helpera — przyczyną był filtr antybotowy serwera, nie blokada ruchu spoza Polski, jak twierdził komunikat.
- Błędy TLS są nazywane trafnie: dla dziennika pomorskiego „certyfikat WYGASŁ (ważny do 2026-10-01)” zamiast mylącej porady o brakującym certyfikacie pośrednim.
- `tekst --fragment "§ N"` nie łapie wiersza numeracji kolumn tabeli w załączniku („§ 1. 2. 3. 4.”), a paragraf z załącznika jest oznaczony jako trafienie w załączniku.
- Nagłówki dzienników lubuskiego i warmińsko-mazurskiego z PDF są odczytywane poprawnie („Gorzów Wielkopolski, dnia …”), a pozycje techniczne dziennika śląskiego nie trafiają już do wyników jako puste wiersze.

### EUR-Lex

- `tekst` i `--pdf` aktu bazowego wymieniają sprostowania w danym języku (CELEX, data, poprawione artykuły) i wskazują wersję skonsolidowaną z poprawnym brzmieniem; `--fragment` na sprostowanym artykule ostrzega, że brzmienie jest niesprostowane, a `--strict` blokuje taki tekst. Dotąd `tekst 32016R0679 --fragment "art. 4"` podawał bez ostrzeżenia brzmienie RODO sprzed sprostowania („informacje” zamiast „wszelkie informacje”; podobnie art. 10 i art. 82 ust. 2).
- `tekst` i `--pdf` działają dla starszych aktów, np. dyrektywy 95/46/WE i obowiązującej dyrektywy e-Privacy 2002/58/WE, oraz dla PDF wersji skonsolidowanych. Dotąd kończyły się błędem 404 z sugestią złego numeru CELEX; teraz komunikat mówi, czego brakuje (wersji językowej albo HTML).
- Wskazówka do urzędowego cytatu obejmuje sprostowania, nie tylko „akt bazowy + zmiany”.
- `meta` odróżnia koniec obowiązywania aktu od częściowego upływu ważności (np. rozporządzenie 470/2009: dotąd „Koniec obowiązywania: 2022-01-27” przy statusie „OBOWIĄZUJE”, teraz brak daty końca i częściowy upływ ważności art. 30), opisuje rodzaj dat (wejście w życie / stosowanie) i podaje termin transpozycji także wtedy, gdy CELLAR zapisuje go jako ogólny termin (dyrektywa 2002/12: 20.09.2003, art. 3.1).
- `odniesienia` nie podaje już każdej pozycji dwa razy (rozporządzenie 470/2009: sprostowania 2 zamiast 4, uchylenia dorozumiane 134 zamiast 268), a `--fragment` oznacza trafienie w umowie dołączonej do aktu albo w załączniku, zamiast doklejać je jak kolejny artykuł aktu.
- Akty, które w danym języku są tylko w PDF (np. polskie wydanie specjalne, rozporządzenie 883/2004), `tekst` i `--fragment` czytają z urzędowego PDF przez pdftotext, z rozdzielonymi łamami i przypisami na końcu; dotąd narzędzie odsyłało tylko do `--pdf`.

### Orzecznictwo — SAOS, CBOSA, UODO, Portal Orzeczeń MS

- SAOS: `sygnatura` podaje nazwę sądu i wydział przy każdym trafieniu i ostrzega, gdy ta sama sygnatura dotyczy różnych spraw w różnych sądach. Dotąd `sygnatura "I ACa 100/13"` pokazywała cztery wyroki czterech sądów apelacyjnych jako „sąd powszechny” i wskazywała jeden z nich jako „Pełna treść”.
- Portal Orzeczeń MS i SAOS: od 24.09.2026 portal MS (także portale poszczególnych sądów) nie wydaje treści żadnego nowo opublikowanego orzeczenia — zwraca stronę „Błąd danych”, a SAOS, który importuje z tego samego zaplecza, ma te orzeczenia bez tekstu (sprawdzone 5.10.2026 na ok. 45 dokumentach). Oba silniki mówią to wprost: treść jest niedostępna u źródła i nie wolno jej odtwarzać z fragmentu wyszukiwarki; dotąd komunikat sugerował jedynie „ponów później”.
- SAOS: przy dokumencie typu „uzasadnienie” narzędzie ostrzega, że podana data to data uzasadnienia, nie wyroku (np. VI Ka 1622/25: 8.06 zamiast 20.05.2026), wskazuje prawdopodobną datę wyroku z nagłówka treści i datę publikacji.
- UODO → CBOSA: przy decyzji nieprawomocnej `decyzja` podaje gotowe zapytania CBOSA, które znajdują wyrok sądu administracyjnego (DKN.5131.1.2025 → WSA II SA/Wa 837/25, uchylenie kary 27 mln zł), pokazuje częściową prawomocność („w zakresie punktu 1)”) i zastrzeżenie przy polu „inforce”. Dotąd zalecane wyszukiwanie po numerze decyzji dawało „zweryfikowane zero”, bo CBOSA anonimizuje numery decyzji.
- UODO: decyzja uchylona przez WSA, a potem — po wyroku NSA — podana przez portal jako prawomocna w całości, nie jest już opisywana jako „UCHYLONA”, tylko z ostrzeżeniem o przebiegu sprawy (np. DKN.5131.49.2021: NSA III OSK 251/24 uchylił wyrok WSA i oddalił skargę); częściowe uprawomocnienie po uchyleniu samej kary uchylenia nie znosi.
- UODO: prawomocność jest ustalana z historii portalu („Uprawomocnienie”), a nie z pola API, którego portal nie aktualizuje — dotąd np. DS.523.5648.2023 była podawana jako nieprawomocna, choć portal pokazuje ją jako prawomocną od 31.07.2025. Gdy sąd rozpatrywał sprawę, a portal nie zna wyniku, status to „NIEUSTALONY” z ostrzeżeniem, że decyzja mogła zostać uchylona, a `--strict` ją blokuje — dotąd DKN.5131.32.2023 była „prawomocna”, choć WSA (II SA/Wa 285/24) uchylił ją 2.03.2026. Jako pierwsze zapytanie narzędzie podaje sygnaturę sprawy WSA, a zapytania po treści znajdują wyrok na pierwszej stronie wyników.
- SAOS: link „Źródło urzędowe” dla orzeczeń SN prowadzi do orzeczenia w nowej wyszukiwarce sn.pl zamiast do strony błędu 404.
- CBOSA: błąd połączenia jest diagnozowany trafnie — blokada środowiska (proxy, np. w piaskownicy), brak sieci albo awaria serwera CBOSA (z godziną sprawdzenia i poradą, kiedy ponowić). Dotąd każdy błąd był opisywany jako „serwer CBOSA ucina połączenia”, przez co modele zgłaszały, że „CBOSA nie działa”, także gdy winne było środowisko. Dokumentacja zabrania równoległych zapytań i obchodzenia helpera własnym pobieraniem stron.
- CBOSA: strona „Błąd przy szukaniu orzeczeń”, którą wyszukiwarka zwraca w czasie awarii serwera, jest zgłaszana jako awaria z radą ponowienia tego samego zapytania, a nie jako „CBOSA odrzuciło zapytanie” (model uznawał wtedy poprawne zapytanie za błędne).
- CBOSA: nowa opcja `--organ` (np. `--organ UODO`); zapytanie o numer decyzji organu nie kończy się już „zweryfikowanym zerem”, tylko ostrzeżeniem o anonimizacji i podpowiedzią skutecznego zapytania.
- Portal Orzeczeń MS: pole metryki „Data uprawomocnienia” jest odczytywane, więc `--strict` nie blokuje już orzeczeń, które portal podaje jako prawomocne.
- Portal Orzeczeń MS (pierwszy audyt merytoryczny, 14 orzeczeń SA/SO/SR porównanych z portalem i PDF): `rss --sad <kod sądu>` znów działa dla sądów, których kanały prowadzą do podportali; przerwane połączenie, strona błędu portalu ani nieprzewidziany błąd nie udają już „braku wyników” (kod 2 zamiast 1), a strona spoza zakresu wyników i puste zapytanie dają jasny komunikat.
- Portal Orzeczeń MS: gdy portal nie udostępnia treści świeżego orzeczenia („Błąd danych”), dla nieznanego ID albo przy pustej liście przepisów narzędzie mówi wprost, co się stało. Treść i metryka nie mają sztucznych łamań linii, indeksy górne są w jednej linii, metryka podaje typ dokumentu i istotność oraz ostrzega, gdy „data orzeczenia” to data uzasadnienia lub zarządzenia; wyniki wyszukiwania pokazują oznaczenie „nieprawomocne” i ostrzegają przed tą samą sygnaturą w różnych sądach.

## 2.1.0 — 2026-09-20

- Dodano ósmy plugin `prawo-pl-orzeczenia-ms`: wyszukiwanie orzeczeń SA/SO/SR bezpośrednio w Portalu Orzeczeń MS, metryki, pełne uzasadnienia, powołane przepisy, eksport PDF i kanały RSS.
- Dostęp do portalu MS działa przez standardową bibliotekę Pythona z przetestowanym User-Agentem, bez `agent-browser`, JavaScriptu i dodatkowych bibliotek. Blokada F5/TSPD lub niekompletna odpowiedź jest zgłaszana jako błąd, a nie brak orzeczeń.
- Nowy silnik oddziela datę wyroku od daty publikacji, zachowuje indeksy górne i rozpoznaje tekstowe oraz graficzne oznaczenie nieprawomocności i sygnalizuje nieustalony status; `--strict` blokuje pobieranie dokumentu bez potwierdzenia prawomocności.
- Udokumentowano filtry wyszukiwarki, ograniczony zakres RSS oraz dobór źródła MS/SAOS/CBOSA; dodano plugin do obu marketplace’ów i walidacji wydania.
- Dodano 29 testów nowego silnika, opartych na odpowiedziach portalu i przypadkach błędnych; przed wydaniem zweryfikowano także wyszukiwanie, pobieranie treści, PDF i RSS na żywo.

## 2.0.3 — 2026-09-20

- Dodano kontakt przez LinkedIn w polu `author.url` wszystkich siedmiu pluginów, w manifestach Claude i Codex oraz wpisach autorów w marketplace Claude.
- Dodano ten changelog i stałe instrukcje jego prowadzenia w `AGENTS.md`.
- Opisy kolejnych wydań GitHub Release są pobierane z changelogu. Brak wpisu dla wydawanej wersji blokuje publikację.

## 2.0.2 — 2026-09-20

- ELI: tryb `--strict` blokuje wynik, gdy odpowiedź endpointu odniesień ma nieprawidłową strukturę. W zwykłym trybie tekstowi towarzyszy ostrzeżenie o niezweryfikowanej aktualności.
- ELI: odpowiedzi JSON i inne dane niebędące tekstem z endpointu HTML nie są już wyświetlane jako treść aktu.
- EUR-Lex: brak znalezionych konsolidacji nie jest już przedstawiany jako dowód, że akt nie był zmieniany; komunikat kieruje do sprawdzenia zmian i sprostowań.
- Rejestr umów: komendy `najnowsze` i `szukaj` sprawdzają strukturę odpowiedzi. Obiekt błędu ani pusta pierwsza strona przy dodatniej liczbie trafień nie są traktowane jako poprawny wynik, także w trybie JSON.
- Dodano testy regresyjne powyższych przypadków.
- Dodano kontakt z Krzysztofem Gibkiem przez LinkedIn w README.
