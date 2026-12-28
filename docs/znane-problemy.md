# Znane problemy wpływające na rzetelność danych

Stan na wydanie **2.8.1** (28.12.2026). Lista obejmuje tylko to, co może sprawić, że wynik narzędzia
jest niepełny, mylący albo niesprawdzony. Nie znamy przypadku, w którym silnik zmyśla dane — każdy
punkt niżej to albo wada odczytu, albo błąd w samym źródle urzędowym, albo obszar, którego nie dało się
porównać z niezależnym źródłem.

Zasady prowadzenia listy: punkt znika dopiero po naprawie potwierdzonej testem i wpisem w `CHANGELOG.md`;
nowy znany problem trafia tu w tym samym wydaniu, w którym go wykryto. Historia napraw jest w
`CHANGELOG.md`, pełny stan punktów audytu — w nocie na początku `docs/audyt-merytoryczny-2026-08.md`.
Ogólne zastrzeżenia co do źródeł (baza wtórna SAOS, brak API CBOSA, zakres rejestru umów) opisuje
README, sekcja „Ważne zastrzeżenia”.

## 1. Wynik może być błędny bez ostrzeżenia

Tu narzędzie nie sygnalizuje problemu — przed zacytowaniem porównaj wynik z urzędowym PDF.

| Silnik | Problem | Przykład | Co zrobić |
|---|---|---|---|
| `eli.py` (tabele w PDF) | Część tabel z przemieszanymi komórkami nie daje ostrzeżenia (wykrywanie — sekcja 2). Chodzi o nagłówek tabeli z tekstem wyśrodkowanym w kilku kolumnach, komórki wyśrodkowane w pionie (wartość w środkowym wierszu nazwy) i tabelę bez kolumny „Lp.”, w której zawija się pierwsza kolumna. Na 35 stronach tabel bez alarmu, porównanych wiersz po wierszu z obrazem strony, takie przemieszanie było na 3. Objaśnienia pod tabelą nie są łączone z odsyłaczami w komórkach — przy odsyłaczu stoi „treści przypisu nie odnaleziono” (DU 2021/1960: 379 takich odsyłaczy). | Dz.U. 2021 poz. 1960, s. 11 i 40 PDF; Dz.U. 2026 poz. 1252, s. 37 PDF. | Dane liczbowe z tabel zawsze sprawdź w PDF. |
| `eli.py` (OCR, zeszyty z lat 1990–2011) | Zła kolejność łamów albo przemieszane łamy bez luki w numeracji jednostek (np. wewnątrz jednego paragrafu, w tekście bez „§”/„Art.”) nie dają ostrzeżenia. Luki i odwrócenia numeracji są wykrywane (sekcja 2). | Dz.U. 1994 poz. 73 (kolejność łamów na s. 4 naprawiona). | Skany sprzed 2000 r. cytuj po porównaniu z obrazem strony. |
| `eli.py` (tabele w PDF) | Wcięty wiersz komórki tabeli bywa osobnym akapitem, a wyraz przeniesiony na granicy wierszy zostaje rozcięty („– wy- ⏎ łącznie wywar”, „nie- ⏎ sklasyfikowane”). Wyliczenie w komórce bywa bez spacji po numerze („1)arachidów”). Kolejność słów jest zachowana. | VAT, Dz.U. 2017 poz. 1221, s. 307 i 309 PDF; Dz.U. 2020 poz. 106, s. 321 PDF. | Szukając słowa w tabeli, uwzględnij podział wyrazu. |
| `edzienniki.py` (tabele) | Pusta komórka tabeli znika bez śladu; wielowierszowe nagłówki bywają przemieszane (wartości i ich kolejność są poprawne). | — | Przy tabelach stawek sprawdź nagłówki w PDF. |
| `rejestrumow.py` | Kwoty są bez waluty i bez informacji netto/brutto — API rejestru ich nie podaje (interfejs rejestru dopisuje „zł” do każdej kwoty). | — | Nie zakładaj, że kwota jest brutto. |
| `eli.py` do wersji 2.5.0 | Tekst z PDF nie ostrzegał o żadnym z miejsc opisanych w sekcji 2; w k.p. (Dz.U. 2026 poz. 1245) treść przypisów 60–62 stała w art. 302¹ § 7, a w tekstach ujednoliconych z lat 2018–2022 data ze stopki rozcinała zdania. Naprawione w 2.6.0. | Dz.U. 2026 poz. 1245, art. 302¹; Dz.U. 2019 poz. 1500. | Zaktualizuj do 2.6.0. |
| `eli.py` do wersji 2.7.0 | Adres ISAP (`WDU…`): `meta` gubiła orzeczenia TK (kod 0, także z `--strict`), a `struktura` podawała „Brak struktury” z kodem 1 dla aktu, który ją ma. Numer zeszytu („nr”) był pomijany: przy 21 aktach M.P. z 1946 i 2000 r., które dzielą pozycję z innym aktem, narzędzie pokazywało akt z innego zeszytu. Naprawione w 2.7.1. | `meta WDU20240000018` — brak 4 wyroków TK; `meta "M.P. 2000 nr 22 poz. 469"` — akt z nr 23. | Zaktualizuj do 2.7.1. |
| `eli.py` do wersji 2.7.1 | Ukośny znak wodny „www.rcl.gov.pl” w PDF aktów ogłoszonych od 2012 r. do ok. 20.10.2016 (dotyczy aktów bez HTML w API, czytanych z PDF). Okruchy napisu stały w tekście jako osobne akapity („l.g”, „ov”, „w.”), wklejały się w wyrazy („duszpasterw. skie”) i zasłaniały przypisy, a wiersze strony bywały przestawione: numery punktów oderwane od treści, treść punktu w przypisie (14 z 29 PDF w próbie, 75 miejsc). Bez ostrzeżenia. Naprawione w 2.7.2: strona jest czytana z pominięciem tekstu ukośnego i sprawdzana znak po znaku; stronę, której tak odczytać się nie da, narzędzie oznacza (sekcja 2). Pozostałość: z pieczęci podpisu elektronicznego na początku tekstu („Dokument podpisany przez…”) znika pierwsze słowo albo dwa — to nie jest treść aktu. | M.P. 2013 poz. 200; Dz.U. 2013 poz. 872 (treść pkt 3 w przypisie 1); Dz.U. 2016 poz. 1 („2) 3) 4) 5)” nad listą). | Zaktualizuj do 2.7.2. |
| `cbosa.py` (lokalna kopia bazy NSA, od 2.8.0) | Frazę kopia dopasowuje z przybliżoną odmianą, inaczej niż wyszukiwarka CBOSA, która odmienia słowa słownikowo (także w cudzysłowie). Kopia odcina końcówki i szuka początku wyrazu, a słowo 3-literowe zakończone samogłoską zamienia na listę form. Lista z samej kopii może pominąć orzeczenie, które CBOSA by znalazła, a częściej zawiera zbędne. Ostrzeżenie jest ogólne (każdy wynik z kopii mówi, że słowa dopasowuje w przybliżeniu) i nie wskazuje brakujących orzeczeń. Pomiar 27–28.12.2026 na pierwszych stronach CBOSA: 30 fraz, na których regułę dobierano — 183 ze 183 pozycji obecnych w pliku; 24 frazy kontrolne — 191 z 201, a po poprawce słów 3-literowych (dobranej na tej próbie) 199 z 201. Liczba trafień w kopii: od 0,83 do 2,79 liczby CBOSA, mediana 0,97. | `przedawnienie zobowiązania podatkowego`: CBOSA znajduje `I SA/Op 455/26` (wyrok z 30.09.2026) po słowie „nieprzedawnionych”, kopia nie. `opłata adiacencka` od 2026 r.: CBOSA 70 trafień, kopia 195. | Wynik z samej kopii traktuj jako niepełny i powtórz zapytanie, gdy CBOSA odpowiada. Gdy CBOSA działa, lista zawsze pochodzi z CBOSA. |
| `cbosa.py` do wersji 2.7.2 | `orzeczenie` pomijało sekcję „Zdanie odrębne” strony CBOSA — bez ostrzeżenia (w pliku NSA zdanie odrębne ma 1 836 orzeczeń). Wykryte przy porównaniu stron CBOSA z plikiem NSA. Naprawione w 2.8.0: sekcja jest w wydruku (`## Zdanie odrębne`) i w JSON (`odrebne`); na dwóch stronach pobranych 28.12.2026 treść zgadza się z plikiem NSA co do znaku. | `FSK 1107/04` (wyrok NSA z 10.11.2004, zdanie odrębne 19 495 znaków); `II FPS 1/19` (uchwała NSA z 3.06.2019, 8 343 znaki). | Zaktualizuj do 2.8.0. |
| `cbosa.py` do wersji 2.4.0 | `sygnatura` bez numeru wydziału wskazywała pierwszą z kilku różnych spraw jako „pełną treść”; `--strona` za końcem wyników dawała „zweryfikowane zero”. Naprawione w 2.5.0. | `sygnatura "SA/Wa 1/20"` — 8 różnych spraw. | Zaktualizuj do 2.5.0. |

## 2. Wykrywane — narzędzie ostrzega

Tu wynik bywa błędny, ale narzędzie to wykrywa: wypisuje `UWAGA: … miejsca odczytane z PDF niepewnie` ze stroną PDF
i artykułem, a `--strict` blokuje wynik (kod 2). Z `--fragment` ostrzeżenie i blokada dotyczą tylko miejsc w wypisanym
fragmencie (obszar — tabela, strona, luka w numeracji — liczy się, gdy zachodzi na fragment). Na 73 tekstach z PDF
ostrzeżenie o przypisach i dacie wskazuje 4 miejsca w 3 aktach (przed naprawą ukrytej warstwy tekstu i dat z urwaną notką: 38 w 6 aktach, wszystkie prawdziwe). Na 88 tekstach (73 i 15 nowych z
tabelami i z lat 1992–1998) ostrzeżenia o obszarach wskazały 65 obszarów w 16 aktach: 44 tabele, 13 stron z ukrytą
warstwą, 5 notek marginesu, 3 luki w numeracji; fałszywy alarm: 1 (tabela M.P. 2023/1279 s. 11).

| Silnik | Problem | Przykład | Jak reaguje narzędzie |
|---|---|---|---|
| `eli.py` (tekst z PDF) | Treść przypisu w treści przepisu albo przypis bez treści. Do wersji 2.5.0 tak było w k.p. (Dz.U. 2026 poz. 1245, art. 302¹ § 7: przypisy 60–62 w § 7). Przyczyna: kropka za indeksem górnym („Art. 302¹.⁶²⁾”) jest w PDF osobnym słowem, więc odsyłacz 62 nie był potwierdzony współrzędnymi, a bez tego blok przypisów 60–62 nie był rozpoznawany. Naprawione razem z kilkoma innymi układami bloku przypisów. W Dz.U. 2025 poz. 615 (28 przypisów w treści) przyczyną była ukryta druga kopia przypisu (osadzony PDF) i tabele obrócone o 90° — naprawione (32 → 0 miejsc). W 2.7.2 naprawione dwa dalsze układy: dopisek wydawcy „*) Ostatnia pozycja w RRRR r.” pod przypisami pierwszej strony ostatniego aktu rocznika (przypisy nie były rozpoznawane — 7 aktów w próbie) i ostatnia strona aktu zmieniającego brana w całości za przypis (Dz.U. 2012 poz. 1, s. 2 PDF: przepis o wejściu w życie w „przypisie 6”). Zostały: przypis powtórzony z dalekiej strony, zeszyty z lat 2000–2011, odsyłacze w komórkach tabel do objaśnień pod tabelą, strona, na której nagłówek jest nałożony na inny tekst (M.P. 2025 poz. 1317, s. 2 PDF), i koniec wyliczenia, po którym stoi tylko podpis. W próbie 112 PDF od 2012 r. (14.12.2026) przypisy bez treści zostały w 5 aktach; przyczyny w czterech pierwszych nie badano. | VAT, Dz.U. 2017 poz. 1221, s. 302 PDF (przypis 7 przy załączniku nr 3, treść na s. 77); Dz.U. 2010 poz. 1128 (przypis 4 pod podpisem); Dz.U. 2023 poz. 1 (2 przypisy), Dz.U. 2024 poz. 993 (8), Dz.U. 2025 poz. 1016 (52), Dz.U. 2026 poz. 1391 (1), M.P. 2025 poz. 1317 (2). | „„N) …” w treści przepisu (s. … PDF, art. …)” — przy wierszu „N) Zmiany tekstu…”, „N) Dodany przez…” itp.; „przypis N) bez treści (s. … PDF, art. …)” — przy odsyłaczu. |
| `eli.py` (tekst z PDF) | Przypis bez ustalonego odsyłacza: odsyłacz mógł zostać w treści jako „N)” i udawać punkt wyliczenia. Do wersji 2.5.0 dotyczyło to też odsyłacza oddzielonego w `-layout` spacją, której w PDF nie ma (DU 2026/1473: „…Straży Pożarnej 15)”), i pary „1), 2)”. Naprawione: na 73 tekstach takich przypisów było 80, są 2, a po naprawie stron obróconych w Dz.U. 2025 poz. 615 — 0. Trzeci odsyłacz z rzędu („1), 2), 3)”) też jest rozpoznawany (test syntetyczny; w próbie nie wystąpił). | W próbie 88 tekstów: 0; w 32 aktach kontroli niezależnej: 1 (Dz.U. 2022 poz. 2495, przypis 1, s. 1 PDF — nieporównany z PDF). | „przypis N) bez odsyłacza (s. … PDF, art. …)”. |
| `eli.py` (tekst z PDF) | Data ze stopki strony w treści: akapit, który jest samą datą, czasem rozcina zdanie. Do wersji 2.5.0 dotyczyło to każdej strony tekstów ujednoliconych ze stopką w zapisie „18.01.2021”, czyli PDF wygenerowanych od 04.2018 do 01.2022 (np. Dz.U. 2019 poz. 1500, Dz.U. 2020 poz. 920). Data rozcinała zdania, doklejała się do ostatniego przypisu strony albo zasłaniała blok przypisów. Naprawione dla dat, które powtarzają się na końcu stron, i dla daty wydruku z urwaną notką marginesu pod nią (data znika, notka idzie do „[margines: …]” i daje ostrzeżenie — wiersz niżej). Został akt jednostronicowy. Data w komórce tabeli w środku strony nie daje już alarmu (test syntetyczny). | Dz.U. 2020 poz. 2374 (jedna strona). | „samodzielna data „…” (s. … PDF, art. …)”. |
| `eli.py` (tabele w PDF) | Tabela, w której w jednym wierszu zawija się kilka komórek: `-layout` czyta wiersz po wierszu strony i przeplata słowa kolumn („13 bez względu Wyroby medyczne… na CN medycznych…”). Kolejności nie naprawiono — bez linii tabeli z grafiki PDF nie da się odróżnić dalszego ciągu komórki od nowego wiersza. Na 41 obszarach porównanych z obrazem strony zgodnych wierszy było 1663 z 2904. Część przemieszań nie jest wykrywana (sekcja 1). | VAT, Dz.U. 2026 poz. 1263, s. 414–418 PDF; Dz.U. 2025 poz. 615, s. 6–50 PDF; Dz.U. 1998 poz. 1012. To samo ostrzeżenie dostaje strona zeszytu z dwoma łamami, których silnik nie rozdzielił — zdania obu łamów są wtedy przeplecione (Dz.U. 2002 poz. 1000, s. 1 PDF). | „tabela (s. … PDF, załącznik) — komórki zawinięte na kilka wierszy są czytane wiersz po wierszu strony…”. |
| `eli.py` (tekst z PDF) | Ukryta warstwa tekstu: strona to osadzony PDF z własnymi nagłówkami i przypisami, przycięty ramką; `pdftotext` daje obie kopie. Zdublowane przypisy są usuwane (naprawione), zdublowane nagłówki — nie: `-layout` przeplata je („WYKAZ ŚWIADCZEŃ WYKAZ ŚWIADCZEŃ…”). | Dz.U. 2025 poz. 615 (11 stron); Dz.U. 2021 poz. 1960, s. 5 PDF; M.P. 2023 poz. 1279, s. 2 PDF. | „strona z ukrytą warstwą tekstu (s. … PDF) — wiersz „…” jest w PDF dwa razy…”. |
| `eli.py` (tekst z PDF) | Notka marginesu tekstu ujednoliconego, której nie dało się odciąć od treści (obok kolumny notek stoi szeroki przypis): słowa notki są wtrącone w tekst. Także notka urwana na dole strony pod datą wydruku. | Objaśnienie 1 pod tabelą VAT, Dz.U. 2026 poz. 1263, s. 414 PDF („Dz. Urz. poz. UE1270). L 48”); s. 429, 442; s. 25 i Dz.U. 2022 poz. 1138, s. 47 (notki urwane). | „strona z notką na marginesie, której nie dało się odciąć od treści (s. … PDF)”. |
| `eli.py` (tekst z PDF) | Strona ze znakiem wodnym „www.rcl.gov.pl” (akty ogłoszone 2012–2016), której nie dało się odczytać z pominięciem znaku: strona obrócona albo przycięta do notek marginesu, `pdftotext` bez opcji `-nodiag` albo kontrola znaków wykazała różnicę. Okruchy napisu są wtedy usuwane z tekstu, ale wiersze strony mogą być przestawione. W próbie 34 aktów porównanych z HTML: 5 stron obróconych w 2 aktach. | Dz.U. 2013 poz. 250, s. 10–12 PDF; Dz.U. 2016 poz. 1277, s. 4–5 PDF. | „strona ze znakiem wodnym „www.rcl.gov.pl”, którego nie dało się wyłączyć z odczytu (s. … PDF) — wiersze strony mogą być przestawione…” i powód. |
| `eli.py` (OCR, zeszyty z lat 1990–2011) | Luka albo odwrócenie w numeracji art./§: OCR zgubił albo przekręcił nagłówek („§ '0.”), przesunął znak „§”, łamy są przemieszane. | Dz.U. 1994 poz. 73 (§ 10 wklejony w § 9 ust. 2); Dz.U. 1996 poz. 78 (§ 34); Dz.U. 2004 poz. 1453 (łamy). | „§ 10 brak w odczycie (między § 9 a § 11)”, „§ 40 po § 47 — kolejność jednostek…”. |

## 3. Błąd leży w źródle urzędowym

Narzędzie pokazuje dane zgodnie ze źródłem; tam, gdzie to możliwe, dodaje ostrzeżenie.

| Źródło | Problem | Przykład | Jak reaguje narzędzie |
|---|---|---|---|
| CBOSA | Oznaczenie prawomocności jest niekonsekwentne: 1 z 5 sprawdzonych wyroków WSA uchylonych przez NSA ma „orzeczenie prawomocne”. | II SA/Wa 1341/22 (uchylony wyrokiem NSA III OSK 3311/23). | Od 2.5.0 UWAGA przy każdym orzeczeniu WSA oznaczonym jako prawomocne, z którym CBOSA wiąże wyrok NSA. Ostrzeżenie pojawia się też wtedy, gdy NSA oddalił skargę kasacyjną — wynik NSA trzeba sprawdzić samemu. `--strict` tego nie blokuje. |
| CBOSA | Pole „Sygn. powiązane” bywa błędne. | II SA/Wa 546/22 (skarga na decyzję UODO) jest powiązany z II SA/Wa 546/21 — inną sprawą. | Brak osobnego ostrzeżenia; historię sprawy sprawdzaj po stronie skarżącej i przedmiocie. |
| CBOSA | Nie publikuje części postanowień WSA (np. o zawieszeniu postępowania, o odmowie wstrzymania wykonania); sygnatura prowadzi wtedy do późniejszego wyroku w tej sprawie. | II SA/Wa 285/24, II SA/Wa 774/24. | Brak ostrzeżenia. |
| CBOSA | Numery i dni decyzji organów są zanonimizowane; wyszukiwanie po numerze decyzji daje zero także wtedy, gdy wyrok istnieje. | `szukaj "DKN.5130.3114.2020"` → zero, choć NSA III OSK 1251/22 cytuje ten numer. | Komunikat o anonimizacji i kod 2 (nie „zweryfikowany brak”). |
| CBOSA | Instrukcja wyszukiwarki podaje, że bladszym kolorem wyświetlane są orzeczenia nieprawomocne. W rzeczywistości bledsze są orzeczenia niekończące postępowania (klasa `nk`): 10 z 10 takich pozycji ma w pliku NSA `konczace=N`, 26 z 26 pozostałych `T`, a lista z filtrem „nieprawomocne” wygląda tak samo jak lista prawomocnych. | Listy dla symbolu 647 i roku 2024 (27.12.2026). | Od 2.8.0 silnik podaje `konczace` i dopisek „(niekończące postępowania)”; prawomocność czyta tylko ze strony orzeczenia. |
| CBOSA | Filtry formularza po haśle, akcie i przepisie: wartość, której baza nie zna, daje zwykłe „Nie znaleziono orzeczeń”; skrót aktu i ogłoszenie zamiast tytułu po cichu zawężają wynik; filtr „nieprawomocne” obejmuje też orzeczenia bez oznaczenia prawomocności. | `kpa` — 2 169 trafień, `"Kodeks postępowania administracyjnego"` — 261 676; ustawa o VAT: ogłoszenie `Dz.U. 2004 nr 54 poz 535` — 22 951, tytuł — 74 361; `artykuł 15 ustęp 1` — 0 (27.12.2026). | Po zerze silnik pyta o każdą wartość osobno i przy nierozpoznanej kończy kodem 2; przy ogłoszeniu, skrócie i filtrach prawomocności dopisuje UWAGA. Zawężenia przez ogłoszenie innego tekstu jednolitego nie da się wykryć — do przeglądu orzecznictwa używaj tytułu aktu. |
| Plik bazy NSA (lokalna kopia) | Plik nie zawiera części orzeczeń, które wyszukiwarka CBOSA zwraca. Pomiar 27.12.2026 (33 zapytania o liczbę orzeczeń według sądu i roku): CBOSA 2 437 064, plik 2 363 394 — brak 73 670 (3,0%); NSA 7,1% (w rocznikach od 3,7 do 10,7%), WSA w Warszawie 3,2%, WSA w Lublinie 0,2%, orzeczenia sprzed 2004 r. 5,6%. 65 330 spraw ma w pliku rekord sprawy bez żadnego orzeczenia; w próbie 48 takich spraw CBOSA miała orzeczenie w 47. | `OSK 597/04` (wyrok NSA z 10.11.2004), `I FZ 122/09` (postanowienie NSA z 19.05.2009), `II GSK 172/17` (wyrok NSA z 21.06.2017): plik ma rekord sprawy bez orzeczenia. | Gdy CBOSA odpowiada, lista zawsze pochodzi z CBOSA, a pozycja spoza pliku ma dopisek „NIE MA w pliku NSA”. Wynik z samej kopii ostrzega o luce; zero i sygnatura sprawy bez orzeczeń dają kod 2 („brak NIEPOTWIERDZONY”), nigdy 1. |
| Plik bazy NSA (lokalna kopia) | Powiązania spraw są w pliku zapisane inaczej niż na stronie CBOSA: jako sama sygnatura, często tylko przy jednej ze spraw (w próbie 3000 spraw NSA sprawa WSA wskazywała z powrotem w 84%). Kopia zbiera powiązania z obu stron, ale wymienia wszystkie orzeczenia wskazanej sprawy (strona CBOSA bywa, że jedno) i podaje też sygnatury, których strona CBOSA nie pokazuje. Na 80 porównanych orzeczeniach z powiązaniem: te same sygnatury w 55, w 20 tylko kopia podaje sygnaturę, w 5 kopia podaje dodatkowe sprawy; strona CBOSA nie miała sygnatury nieobecnej w kopii. | `I OZ 213/18`: strona CBOSA wiąże z `I SA/Rz 476/17`, kopia także z `I OZ 214/18`. `FSK 885/04`: strona CBOSA bez powiązań, kopia podaje `I SA/Po 2307/01`. | Historię sprawy złożoną z kopii sprawdź na stronie CBOSA (`orzeczenie <numer> --potwierdz`), zanim na niej oprzesz wniosek. |
| Plik bazy NSA (lokalna kopia) | W tekście pliku trafia się zbędny znak rozdzielający „^” (1 na 346 porównanych sekcji). | Tezy uchwały `OPS 4/03`: „nie można przyjąć^ z uwagi”. | Brak ostrzeżenia; znak zostaje w treści z kopii. |
| Plik bazy NSA (lokalna kopia) | Nie ma oznaczenia prawomocności ani identyfikatora strony CBOSA (`doc_id`). | — | Treść z kopii ma „Prawomocność: NIEPOTWIERDZONA”; `orzeczenie <numer> --potwierdz` pobiera stronę CBOSA o tym samym numerze rekordu; `--strict` bez potwierdzenia blokuje. Filtry `--prawomocne` i `--nieprawomocne` bez sieci kończą się kodem 2. |
| Plik bazy NSA (lokalna kopia) | 331 314 orzeczeń (14%) nie ma uzasadnienia — także świeże wyroki, do których CBOSA dopisuje uzasadnienie później. | `I OSK 658/25` (wyrok NSA z 21.12.2026): w pliku z 23.12.2026 sama sentencja. | Na liście dopisek „w kopii …, ale bez uzasadnienia” z komendą po aktualną treść; `--fragment` na takiej treści kończy się kodem 2, nie „brakiem frazy”. |
| Plik bazy NSA (lokalna kopia) | Świeże orzeczenia są w pliku niepełne: bez haseł i powołanych przepisów jest 74% orzeczeń z grudnia 2026 r. (3 825 z 5 195), 43% z listopada i 26% z października (w starszych miesiącach ok. 20%), a bez uzasadnienia odpowiednio 77%, 51% i 30%. Fraza i filtry `--haslo`, `--akt`, `--przepis`, `--z-uzasadnieniem` takich orzeczeń w kopii nie znajdują. | `--akt "podatek od towarów i usług" --od 2026-06`: z 9 pozycji pierwszej strony CBOSA obecnych w pliku kopia znajduje 6. | Wynik z samej kopii dla frazy i tych filtrów ma UWAGA o świeżych orzeczeniach; najnowszego orzecznictwa szukaj w CBOSA. |
| Plik bazy NSA (lokalna kopia) | Kopia jest zawsze starsza od wyszukiwarki. NSA zapowiada plik pełny co miesiąc i przyrostowy co tydzień; do 27.12.2026 opublikował jeden plik pełny. Aktualizacji przyrostowej silnik jeszcze nie ma. | Plik z 23.12.2026: najnowsze orzeczenie z 22.12.2026. | Data stanu w każdym wyniku z kopii; powyżej 8 dni UWAGA, powyżej 14 dni `--strict` blokuje listę z samej kopii. `baza aktualizuj` buduje kopię od nowa z nowszego pliku pełnego. |
| Portal orzeczeń UODO | Nie ma części wyroków sądów administracyjnych: w 2 z 15 sprawdzonych decyzji brakuje orzeczenia, które jest w CBOSA. | DKN.5131.1.2024 — brak wyroku WSA II SA/Wa 1728/24 uchylającego karę 4 053 173 zł; DKN.5130.3114.2020 — brak wyroku NSA III OSK 1251/22. | `decyzja` pokazuje decyzję jako nieprawomocną, ostrzega, że brak wpisu nie oznacza braku wyroku, i podaje gotowe zapytania CBOSA. |
| Portal orzeczeń UODO | Przy części wpisów podaje tylko „rozpatrzenie” albo „uprawomocnienie”, bez rozstrzygnięcia. | ZSOŚS.440.8.2018 (wynik zna CBOSA: NSA III OSK 2986/21). | Status „NIEUSTALONY” zamiast zgadywania. |
| API ELI Sejmu | Błędy w danych struktury aktu. | k.p.c., Dz.U. 2024 poz. 1568: art. 15 zapisany jako „Art. 1522.”, brak „DZIAŁ IIda”. | Podpowiedź przy art. 15; brakującego działu narzędzie nie odtwarza. |
| EUREKA (MF) | Status „Aktualna” przy interpretacji uchylonej wyrokiem: o uchyleniu mówi tylko komentarz BIP. | 0112-KDIL2-2.4011.893.2025.2.AA (ID 682533): status „Aktualna”, komentarz „Interpretacja uchylona wyrokiem WSA” (I SA/Po 763/26). | `tresc`: nagłówek „!!! INFORMACJA PODWAŻONA”, komentarz z sygnaturą wyroku i zapytaniem CBOSA; `--strict` blokuje; na listach znacznik „!!!”. Filtr `--aktualne` takich nie odsiewa (silnik to mówi). |
| EUREKA (MF) | Komentarze o uchyleniu lub zmianie są dopisywane z opóźnieniem — interpretacja bez wpisu mogła już zostać zaskarżona albo uchylona. | — | `tresc` pisze, że brak wpisu nie jest gwarancją, i odsyła do CBOSA; silnik szuka też dokumentów zmieniających po odwrotnym powiązaniu (`INFORMACJA_ZMIENIANA`). |
| EUREKA (MF) | Filtr sygnatury rozróżnia wielkość liter, a sygnatury interpretacji JST mają litery mieszane; zapis inny niż w bazie daje zero trafień. | `Fn-II-2.310.1.2026.AB` (ID 715247) → 1 trafienie, `FN-II-2.310.1.2026.AB` → 0. | `sygnatura` i `tresc` pytają dodatkowo o fragment bez liter i porównują bez rozróżniania wielkości liter. Kod 2 zamiast „brak”, gdy trafień jest ponad 100 albo sygnatura z literami nie ma fragmentu bez liter (co najmniej 4 cyfry). `szukaj --sygnatura` przekazuje fragment bez zmian — tam wielkość liter nadal ma znaczenie, a zero trafień nie dowodzi braku dokumentu. |
| EUREKA (MF) | Pojedyncze rekordy mają datę wydania, która nie może być prawdziwa: późniejszą niż dzień odczytu albo niezgodną z rokiem w sygnaturze. | 0114-KDIP1-1.4012.578.2026.2.ESZ: data wydania 2026-11-30 przy odczycie 2026-11-17. ITPP1/443-790/12/IK (ID 159895): sygnatura z rokiem 2012, data wydania 2011-10-03. | Brak ostrzeżenia; data podawana bez korekty. Filtr `--od/--do` działa na dacie ze źródła, więc taki dokument trafia do innego okresu. |
| API ELI Sejmu | Pole `displayAddress` (wiersz „Adres:” w `meta`) podaje w 21 aktach inny numer zeszytu (17) albo pozycję (4) niż adres ISAP i ELI tego samego aktu; w 46 dalszych liczby są te same, ale zapis jest nietypowy albo niepełny („poz.115”, „nr n86”, „nr poz. 114”). Nie sprawdzano, która wartość jest poprawna. Stan: wszystkie roczniki Dz.U. i M.P. 1918–2026, 165 135 aktów. | ELI `MP/1996/599` (adres ISAP `WMP19960650599`): „M.P. 1996 nr 65 poz. 655”; `WDU19230920728`: „Dz.U. 1923 nr 23 poz. 728”. | Akt jest wskazywany po ELI. Od 2.7.2 `meta` wypisuje pod wierszem „Adres:” `UWAGA` z numerem zeszytu i pozycją z adresu ISAP, a wiersz „Cytat:” oznacza jako niepewny (21 aktów; sprawdzone na żywym API). Akty z samym nietypowym zapisem (46) nie dostają ostrzeżenia. Numer zeszytu, którego nie ma w API, daje `UWAGA` z adresem pokazanego aktu. |
| API ELI Sejmu (M.P. 1946 i 2000) | 21 aktów M.P. (1946: 19, 2000: 2) ma ten sam numer pozycji co akt z innego zeszytu; zapytanie po samej pozycji zwraca jeden z nich. Przy M.P. 2000 nr 22 poz. 469 API ma adnotację „błąd wydawcy”, a jako podstawę prawną komunikatu Prezesa GUS podaje niezwiązane rozporządzenie (Dz.U. 1997 nr 5 poz. 25). | M.P. 2000 poz. 469: nr 22 (komunikat Prezesa GUS) i nr 23 (uchwała Sejmu); M.P. 1946 poz. 90: nr 47, 48 i 51. | Od 2.7.1 sama pozycja daje kod 2 z listą kandydatów; odniesień podanych przez API narzędzie nie koryguje. |
| API ELI Sejmu | Brak `/struct` dla tekstów jednolitych bez wersji HTML (wszystkie z lat 2025–2026). | — | `struktura` dla tych aktów nie jest porównywalna z niezależnym źródłem. |

## 4. Niesprawdzone — rzetelność nieznana

Dla tych obszarów nie udało się wykonać porównania z niezależnym źródłem urzędowym.

- **SAOS:** daty orzeczeń Sądu Najwyższego (strona sn.pl stoi za filtrem antybotowym — świadomie bez
  zapytań) i Trybunału Konstytucyjnego oraz oznaczenie prawomocności.
- **E-dzienniki:** dziennik mazowiecki — jedyny z 16 bez porównania z PDF (w dniu kontroli HTTP 503).
- **EUR-Lex:** brak porównania ze stroną eur-lex.europa.eu (odpowiada automatom wyzwaniem antybotowym);
  źródłem porównania były urzędowe PDF z CELLAR.
- **ELI:** „Stan prawny na” w nieurzędowych tekstach ujednoliconych Kancelarii Sejmu (nie mają
  obwieszczenia, z którym można by je porównać).
- **ELI:** osobne ostrzeżenia dla przypisu bez ustalonego odsyłacza (wyrok TK, zmiana, brzmienie przyszłe)
  sprawdzają tylko testy offline — w próbie na żywo nie było takiego przypisu o wyroku TK.
- **ELI:** próg odstępu, po którym dwa sąsiednie odsyłacze do przypisów są rozdzielane (12 pt), opiera się
  na dwóch zmierzonych parach, obu w k.p.c.
- **ELI:** reguła dokończenia przypisu z poprzedniej strony (wcięty blok małą literą na dole strony bez odsyłaczy) może
  przenieść do przypisu wcięty blok treści z dołu strony — poza próbą 73 tekstów nie sprawdzono.
- **ELI:** z 6 przypadków „odsyłacz po spacji” opisanych w wydaniu 2.4.0 ponownie sprawdzono tylko 1 (DU 2026/1473).
- **ELI (tabele):** zgodności wierszy nie zmierzono dla tabel bez pionowych linii (metoda porównania z obrazem strony
  ich nie dzieli na komórki) — m.in. tabele załączników VAT w tekstach ujednoliconych z 2026 r.
- **ELI (strony obrócone):** przeliczanie współrzędnych strony obróconej o 90° sprawdzono tylko na jednym PDF
  (Dz.U. 2025 poz. 615, 24 strony, tekst czytany od dołu do góry); obrót w drugą stronę ma tylko test syntetyczny.
- **ELI (ukryta warstwa):** wykrywanie sprawdzono na 3 PDF z lat 2021–2025 składanych w ten sam sposób (InDesign z
  osadzonym PDF); inne sposoby ukrywania tekstu (biały tekst, warstwy opcjonalne) nie były w próbie.
- **ELI (znak wodny 2012–2016):** odczyt stron ze znakiem sprawdzono na jednej wersji `pdftotext` (poppler 26.10).
  Inna wersja może pomijać inne słowa; kontrola znaków odrzuci wtedy stronę i da ostrzeżenie (ta droga ma tylko
  symulację i testy syntetyczne). Koniec okresu znaku (ok. 20.10.2016) ustalono na sąsiednich pozycjach Dz.U. i M.P.
  z 2016 r., a zasięg na 90 PDF (po 3 na rok i wydawcę), nie na wszystkich aktach.
- **ELI (numeracja):** luki w numeracji sprawdzane są tylko w zeszytach 1990–2011 i w PDF odczytanych przez OCR w co
  najmniej połowie stron, z pominięciem aktów zmieniających; w tekstach jednolitych i ujednoliconych oraz w aktach
  zmieniających — nie.
- **ELI (tabele):** obszar tabeli obejmuje kolejne strony z tabelą, więc fragment tekstu między dwiema tabelami na
  sąsiednich stronach też dostaje ostrzeżenie (i blokadę `--strict`); na 13 z 256 zmierzonych stron w obszarach tabel
  nie było niezgodnego wiersza — nie badano, czy przemieszanie jest tam poza wierszami tabeli.
- **EUREKA:** kompletność komentarzy BIP (jak często uchylenie wyrokiem nie ma wpisu) — nie porównano z CBOSA.
- **EUREKA:** treść interpretacji porównano tylko z urzędowym eksportem PDF z tego samego systemu MF —
  niezależnego źródła urzędowego nie znaleziono. Załączniki PDF starszych interpretacji (2007–2016) to skany
  wniosków ORD-IN, nie interpretacji (6 z 6 sprawdzonych), więc nie nadają się do takiego porównania. Tabele
  w treści nie były porównywane z obrazem strony.
- **EUREKA:** WIS i WIA mają w treści dane zastrzeżone („(…)”) — silnik pokazuje je bez zmian; zakres zastrzeżeń
  nie był badany.
- **CBOSA (lokalna kopia):** format plików przyrostowych NSA jest nieznany — do 27.12.2026 żaden nie został
  opublikowany. Nie wiadomo, czy niosą zmiany i usunięcia orzeczeń.
- **CBOSA (lokalna kopia):** tytuły orzeczeń Trybunału Konstytucyjnego z kopii („… Trybunału Konstytucyjnego
  z …”) przyjęto przez analogię do Sądu Najwyższego; nie było ich na porównanych listach CBOSA.
- **CBOSA (lokalna kopia):** działania w Cowork i w czacie z code execution nie sprawdzono; dokumentacja nie
  potwierdza tam trwałego dysku poza folderem udostępnionym przez użytkownika, więc kopia może nie przetrwać sesji.
- **CBOSA (lokalna kopia):** limit 3000 orzeczeń sprawdzanych przy frazie w cudzysłowie dobrano na jednym
  komputerze z dyskiem SSD (3000 orzeczeń to 3–5 s); na wolniejszym dysku czas nie był mierzony.
- **CBOSA (lokalna kopia):** przyczyny luk pliku NSA (dlaczego brakuje 3% orzeczeń i dlaczego 65 330 spraw
  nie ma w pliku orzeczenia) nie są znane; NSA nie opublikował opisu pliku.
- **UODO → CBOSA:** stanu trzech decyzji nie dało się rozstrzygnąć w CBOSA — DKN.5131.3.2021,
  DKN.5130.4179.2020, DKN.5131.5.2024.

## 5. Dostępność źródeł

Te sytuacje nie dają fałszywych danych — narzędzie kończy się błędem (kod wyjścia 2), nie „brakiem
wyników” — ale mogą uniemożliwić sprawdzenie.

- **API ELI Sejmu (api.sejm.gov.pl)** — zapora potrafi odrzucać samą wyszukiwarkę aktów („Request Rejected”),
  gdy pozostałe adresy działają: 8.12.2026 przez ok. 2 godziny każda fraza `szukaj` była odrzucana u zgłaszającego
  (#26), a `tj`, `tekst` i `meta` działały. 14.12.2026 blokady nie udało się odtworzyć z dwóch sieci; przyczyna
  jest nieustalona. Od 2.7.2 `szukaj --rok RRRR` (bez `--haslo` i `--obowiazujace`) przeszukuje wtedy listę rocznika
  i oznacza wynik jako zastępczy; bez `--rok` narzędzie kończy się kodem 2 i odsyła do wyszukiwarki ISAP —
  wyszukiwanie po samym tytule, bez roku, jest wtedy niedostępne.
- **CBOSA (orzeczenia.nsa.gov.pl)** bywa niestabilna: 13.11.2026 serwer po kilkudniowej awarii
  dwukrotnie w ciągu godziny zrywał połączenia na kilkanaście sekund. 27.12.2026 od ok. 19:50 do ok. 22:00
  większość żądań kończyła się błędem HTTP 500 lub 503 albo zerwanym połączeniem; w następnych godzinach
  i 28.12 po północy część żądań nadal wracała ze stroną „Błąd przy szukaniu orzeczeń”, stroną bez listy
  wyników albo zerwanym połączeniem, a przy żądaniach co 3 s serwer zrywał połączenia. Zdarza się też
  odpowiedź HTTP 200 ze stroną, której nie da się rozpoznać jako orzeczenia (silnik kończy wtedy kodem 2).
  Od 2.8.0 przy awarii działają lokalna kopia bazy NSA (jeśli użytkownik ją zbudował) i pamięć podręczna pobranych orzeczeń;
  bez nich `szukaj` kończy się kodem 2.
- **Serwer plików NSA (baza-orzeczenia.nsa.gov.pl)** wysyła niepełny łańcuch certyfikatów TLS (brakuje
  pośredniego „Certum OV TLS G2 R39 CA”). Silnik ma ten certyfikat wbudowany i weryfikuje połączenie; ze
  starym magazynem certyfikatów głównych albo za proxy `baza zbuduj` kończy się kodem 2 i odsyła do
  `baza zbuduj --plik` z archiwum pobranym przeglądarką.
- **Lokalna kopia bazy NSA** wymaga 18 GB wolnego miejsca i trwałego dysku. Kto jej nie ma, przy awarii
  CBOSA dostaje błąd (kod 2) i najwyżej orzeczenia z pamięci podręcznej.
- **Dziennik dolnośląski** odpowiadał po 66 s na rekord, przy limicie 25 s w narzędziu — `akt DS` kończy
  się wtedy błędem przekroczenia czasu.
- **EUREKA (eureka.mf.gov.pl)** zwalnia przy serii zapytań: 17.11.2026 po kilkudziesięciu zapytaniach z rzędu
  wyszukiwarka nie odpowiadała w 45 s, a eksport PDF nie odpowiadał w 120–400 s w 9 z 42 prób. API nie ma publicznej
  dokumentacji MF, więc zmiana backendu strony może wyłączyć skill do czasu aktualizacji.
- **`pdftotext` bez współrzędnych słów** (stara wersja albo błąd narzędzia): `eli.py` ostrzega, że
  odsyłacze do przypisów nie zostały rozpoznane, a `--strict` blokuje wynik.
