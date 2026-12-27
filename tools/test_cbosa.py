#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline unit tests for cbosa.py pure functions (no network). Run: python3 tools/test_cbosa.py"""
import os
import gzip
import hashlib
import io
import json
import sqlite3
import sys
import tarfile
import tempfile
import unicodedata
import importlib.util
import http.client
import pathlib
import socket
import ssl
import unittest
import contextlib
import datetime
import urllib.error
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "cbosa", ROOT / "plugins/prawo-pl-cbosa/skills/prawo-pl-cbosa/scripts/cbosa.py")
cbosa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cbosa)

_DANE_TESTOW = tempfile.TemporaryDirectory()


def setUpModule():
    """Testy nie dotykają katalogu domowego: pamięć podręczna trafia do katalogu tymczasowego."""
    os.environ["CBOSA_DANE"] = _DANE_TESTOW.name
    for zmienna in ("CBOSA_BEZ_PAMIECI", "CBOSA_PAMIEC_MB", "CBOSA_INSECURE_TLS"):
        os.environ.pop(zmienna, None)


def tearDownModule():
    os.environ.pop("CBOSA_DANE", None)
    _DANE_TESTOW.cleanup()


class TestSad(unittest.TestCase):
    def test_nsa(self):
        self.assertEqual(cbosa._sad("NSA"), "Naczelny Sąd Administracyjny")
        self.assertEqual(cbosa._sad("nsa"), "Naczelny Sąd Administracyjny")

    def test_wsa_miasta(self):
        cases = [
            ("WSA Warszawa", "Wojewódzki Sąd Administracyjny w Warszawie"),
            ("wsa warszawa", "Wojewódzki Sąd Administracyjny w Warszawie"),
            ("WSA Wrocław", "Wojewódzki Sąd Administracyjny we Wrocławiu"),
            ("wsa wroclaw", "Wojewódzki Sąd Administracyjny we Wrocławiu"),
            ("WSA w Krakowie", "Wojewódzki Sąd Administracyjny w Krakowie"),  # forma z „w"
            ("Łódź", "Wojewódzki Sąd Administracyjny w Łodzi"),
            ("gorzów wlkp.", "Wojewódzki Sąd Administracyjny w Gorzowie Wlkp."),
        ]
        for inp, want in cases:
            self.assertEqual(cbosa._sad(inp), want, f"sąd: {inp!r}")

    def test_pelna_nazwa_przechodzi(self):
        # pełna nazwa z formularza CBOSA (też historyczne ośrodki zamiejscowe) idzie bez zmian
        for nazwa in ("Naczelny Sąd Administracyjny",
                      "Wojewódzki Sąd Administracyjny w Gliwicach",
                      "NSA oz. w Katowicach"):
            self.assertEqual(cbosa._sad(nazwa), nazwa)

    def test_domyslny(self):
        self.assertEqual(cbosa._sad(None), "dowolny")
        self.assertEqual(cbosa._sad("dowolny"), "dowolny")

    def test_nieznany_exits(self):
        with self.assertRaises(SystemExit):
            cbosa._sad("WSA Pcim")


class TestRodzaj(unittest.TestCase):
    def test_aliasy(self):
        for inp, want in [("wyrok", "Wyrok"), ("POSTANOWIENIE", "Postanowienie"),
                          ("uchwala", "Uchwała"), ("uchwała", "Uchwała")]:
            self.assertEqual(cbosa._rodzaj(inp), want)

    def test_domyslny(self):
        self.assertEqual(cbosa._rodzaj(None), "dowolny")

    def test_nieznany_exits(self):
        with self.assertRaises(SystemExit):
            cbosa._rodzaj("apelacja")


class TestData(unittest.TestCase):
    def test_pelna_data_bez_zmian(self):
        self.assertEqual(cbosa._data("2024-01-31"), "2024-01-31")

    def test_pusta(self):
        self.assertEqual(cbosa._data(None), "")
        self.assertEqual(cbosa._data(""), "")

    def test_skroty_uzupelniane_zaleznie_od_konca(self):
        self.assertEqual(cbosa._data("2024"), "2024-01-01")
        self.assertEqual(cbosa._data("2024", koniec=True), "2024-12-31")
        self.assertEqual(cbosa._data("2024-02"), "2024-02-01")
        self.assertEqual(cbosa._data("2024-02", koniec=True), "2024-02-29")  # rok przestępny
        self.assertEqual(cbosa._data("2023-02", koniec=True), "2023-02-28")

    def test_separatory_i_zera(self):
        self.assertEqual(cbosa._data("2024.1.5"), "2024-01-05")

    def test_zly_format_exits(self):
        # regresja: CBOSA odpowiada wtedy stroną błędu, nie do odróżnienia od przeciążenia
        for zla in ("31-12-2024", "2024-13-01", "2024-02-30", "wczoraj", "01/2024"):
            with self.assertRaises(SystemExit, msg=f"data: {zla!r}"):
                cbosa._data(zla)


class TestFormularz(unittest.TestCase):
    """Mapowanie argumentów CLI na pola formularza CBOSA."""

    class _Args:
        fraza = sygnatura = sad = rodzaj = symbol = sedzia = od = do = None

    def _form(self, **kw):
        a = self._Args()
        for k, v in kw.items():
            setattr(a, k, v)
        return cbosa._formularz(a)

    def test_samo_od_dostaje_gorna_granice(self):
        # regresja: CBOSA na samo `odDaty` (puste `doDaty`) zwraca ZERO wyników
        f = self._form(od="2024-01-01")
        self.assertEqual(f["odDaty"], "2024-01-01")
        self.assertEqual(f["doDaty"], cbosa.DO_OTWARTE)

    def test_samo_do_bez_zmian(self):
        f = self._form(do="2020-12-31")  # ta strona zakresu działa w CBOSA otwarta
        self.assertEqual(f["odDaty"], "")
        self.assertEqual(f["doDaty"], "2020-12-31")

    def test_oba_konce_zachowane(self):
        f = self._form(od="2024", do="2025")
        self.assertEqual((f["odDaty"], f["doDaty"]), ("2024-01-01", "2025-12-31"))

    def test_bez_dat_puste(self):
        f = self._form(fraza="RODO")
        self.assertEqual((f["odDaty"], f["doDaty"]), ("", ""))
        self.assertEqual(f["wszystkieSlowa"], "RODO")


class TestWyniki(unittest.TestCase):
    # zminiaturyzowana struktura żywej strony wyników CBOSA (2026-07)
    HTML = """
    <table class="top-linki"><tr><td>Znaleziono 1878 orzeczeń, Str. 1 z 188</td></tr></table>
    <table class="info-list">
      <tr class="niezaznaczona"><td class="info-list-value " style="font-size: 12pt; border: none;">
        <a href="/doc/8889489BE0"  >\n II FSK 2870/18 - Wyrok NSA z 2021-02-10 </a>
        <a href="/cbo/pow/8889489BE0"><img src="/img/copy.png"/></a></td></tr>
      <tr class="niezaznaczona"><td class="info-list-value " style="font-size: 10pt; border: none;">
        uchylono zaskarżony wyrok... 6112 Podatek dochodowy<BR/></td></tr>
      <tr><td><span class="powiazane"><a href="/doc/109C7D1883"  >
        I SA/Bk 226/18 - Wyrok WSA w Białymstoku z 2018-06-06<br/></a></span></td></tr>
    </table>"""

    # strona CBOSA bez trafień: formularz z komunikatem, bez licznika „Znaleziono N"
    HTML_ZERO = """<form name="QueryForm" method="post" action="/cbo/search">
      <div class="warning"> Nie znaleziono orzeczeń spełniających podany warunek! </div>
      <div class="forma"><TABLE id="qt"></TABLE></div></form>"""
    HTML_ZLA_DATA = """<form name="QueryForm" method="post" action="/cbo/search">
      <div class="warning"> Niepoprawny format daty, podaj RRRR-MM-DD! </div>
      <div class="forma"><TABLE id="qt"></TABLE></div></form>"""

    def test_total_i_pozycje(self):
        total, poz, _ = cbosa._wyniki(self.HTML)
        self.assertEqual(total, 1878)
        self.assertEqual(len(poz), 2)

    def test_glowny_wynik(self):
        _, poz, _ = cbosa._wyniki(self.HTML)
        glowny = poz[0]
        self.assertEqual(glowny["doc_id"], "8889489BE0")
        self.assertFalse(glowny["powiazane"])
        self.assertIn("II FSK 2870/18", glowny["opis"])
        self.assertIn("6112", glowny["snippet"])

    def test_powiazane_oznaczone(self):
        _, poz, _ = cbosa._wyniki(self.HTML)
        self.assertTrue(poz[1]["powiazane"])
        self.assertEqual(poz[1]["doc_id"], "109C7D1883")

    def test_brak_trafien_to_zweryfikowane_zero(self):
        # regresja: bez tego każde puste wyszukiwanie wyglądało jak awaria serwera
        total, poz, komunikat = cbosa._wyniki(self.HTML_ZERO)
        self.assertEqual(total, 0)
        self.assertEqual(poz, [])
        self.assertIn("Nie znaleziono orzeczeń", komunikat)

    def test_blad_formularza_zwraca_komunikat(self):
        total, poz, komunikat = cbosa._wyniki(self.HTML_ZLA_DATA)
        self.assertIsNone(total)  # to nie zero — zapytanie w ogóle nie zostało wykonane
        self.assertEqual(poz, [])
        self.assertIn("Niepoprawny format daty", komunikat)

    def test_strona_z_wynikami_bez_komunikatu(self):
        self.assertEqual(cbosa._wyniki(self.HTML)[2], "")

    def test_pusty_html(self):
        # Strona bez rozpoznanego licznika/listy jest teraz UNKNOWN, nie cichym
        # sentinelem (None, [], "") - patch found/verified_absent/unknown.
        with self.assertRaises(cbosa.VerificationUnknown):
            cbosa._wyniki("<html><body>Brak wyników</body></html>")


class TestOrzeczenie(unittest.TestCase):
    HTML = """
    <TITLE>II FSK 2870/18 - Wyrok NSA z 2021-02-10</TITLE>
    <table><tr><td class="lista-label"><td class="info-list-label">Data orzeczenia</td>
      <td class="info-list-value">2021-02-10</td></tr>
    <tr><td class="info-list-label">Sąd</td><td class="info-list-value">Naczelny Sąd Administracyjny</td></tr>
    <tr><td class="info-list-label">Sygn. powiązane</td>
      <td class="info-list-value"><a href="/doc/109C7D1883">I SA/Bk 226/18 - Wyrok WSA</a></td></tr></table>
    <td class="info-list-label-uzasadnienie"><div class="lista-label">Sentencja</div>
      <span class="info-list-value-uzasadnienie"><P>Naczelny Sąd Administracyjny uchyla wyrok.</P></span></td>
    <td class="info-list-label-uzasadnienie"><div class="lista-label">Uzasadnienie</div>
      <span class="info-list-value-uzasadnienie"><P>1. Wyrokiem z 6 czerwca 2018 r.&nbsp;sąd oddalił skargę.</P></span></td>
    """

    def test_tytul_i_sygnatura(self):
        d = cbosa._orzeczenie(self.HTML, "8889489BE0")
        self.assertEqual(d["sygnatura"], "II FSK 2870/18")
        self.assertEqual(d["doc_id"], "8889489BE0")

    def test_metadane(self):
        d = cbosa._orzeczenie(self.HTML, "X")
        self.assertEqual(d["metadane"]["Data orzeczenia"], "2021-02-10")
        self.assertEqual(d["metadane"]["Sąd"], "Naczelny Sąd Administracyjny")

    def test_powiazane_doc_id(self):
        d = cbosa._orzeczenie(self.HTML, "X")
        self.assertEqual(d["powiazane"][0]["doc_id"], "109C7D1883")

    def test_sekcje(self):
        d = cbosa._orzeczenie(self.HTML, "X")
        self.assertIn("uchyla wyrok", d["sentencja"])
        self.assertIn("oddalił skargę", d["uzasadnienie"])
        self.assertNotIn("<P>", d["uzasadnienie"])
        self.assertNotIn("\xa0", d["uzasadnienie"])  # NBSP znormalizowany


class TestFetchPonowienia(unittest.TestCase):
    """Krótkie okna, w których CBOSA ucina połączenia, muszą przeżyć kilka ponowień."""

    def _bez_sieci(self, awarie):
        """Podmienia opener: pierwsze `awarie` prób pada, kolejna zwraca stronę. Zwraca licznik."""
        licznik = {"proby": 0, "spanie": []}

        class _Odpowiedz:
            def __enter__(self_inner):
                return self_inner

            def __exit__(self_inner, *a):
                return False

            def read(self_inner):
                return b"<html>OK</html>"

        class _Opener:
            def open(self_inner, req, timeout=None):
                licznik["proby"] += 1
                if licznik["proby"] <= awarie:
                    raise OSError("Remote end closed connection without response")
                return _Odpowiedz()

        return licznik, _Opener()

    def _uruchom(self, awarie):
        licznik, opener = self._bez_sieci(awarie)
        oryg_opener, oryg_sleep = cbosa.urllib.request.build_opener, cbosa.time.sleep
        cbosa.urllib.request.build_opener = lambda *a, **k: opener
        cbosa.time.sleep = lambda s: licznik["spanie"].append(s)
        try:
            return licznik, cbosa._fetch("/cbo/search", data={"submit": "Szukaj"})
        finally:
            cbosa.urllib.request.build_opener, cbosa.time.sleep = oryg_opener, oryg_sleep

    def test_przezywa_kilkunastosekundowe_okno(self):
        licznik, html = self._uruchom(awarie=4)  # cztery zerwane połączenia z rzędu
        self.assertIn("OK", html)
        self.assertEqual(licznik["proby"], 5)
        self.assertGreaterEqual(sum(s for s in licznik["spanie"] if s > 0.5), 26)

    def test_trwala_awaria_konczy_bledem(self):
        # Trwala awaria transportu to teraz UNKNOWN (nie SystemExit) na poziomie
        # _fetch - main() dopiero mapuje to na polski komunikat i exit (patch
        # found/verified_absent/unknown, patrz VerificationUnknown ponizej).
        with self.assertRaises(cbosa.VerificationUnknown):
            self._uruchom(awarie=99)


class TestText(unittest.TestCase):
    def test_akapity_i_encje(self):
        t = cbosa._text("<P>art.&nbsp;116</P><BR/>dalej &amp; koniec")
        self.assertIn("art. 116", t)
        self.assertIn("dalej & koniec", t)
        self.assertNotIn("<", t)


class TestFragmenty(unittest.TestCase):
    def test_okno_wokol_frazy(self):
        txt = ("X" * 50) + "FRAZA" + ("Y" * 50)
        spans = cbosa._fragmenty(txt, "fraza")
        self.assertEqual(len(spans), 1)
        self.assertIn("FRAZA", txt[spans[0][0]:spans[0][1]])

    def test_brak_trafien(self):
        self.assertEqual(cbosa._fragmenty("dowolny tekst", "nie ma"), [])

    # audyt D3: okna cięte w środku słowa („kupno i sprz", „aluty tradycyjne") bez znacznika

    @staticmethod
    def _tekst(przed=40, po=120):
        slowa_przed = " ".join(f"wyraz{i:03d}" for i in range(przed))
        slowa_po = " ".join(f"slowo{i:03d}" for i in range(po))
        return f"{slowa_przed} INTERPRETACJA indywidualna {slowa_po}."

    def test_brzegi_na_granicy_wyrazu(self):
        txt = self._tekst()
        (s, e), = cbosa._fragmenty(txt, "interpretacja")
        self.assertGreater(s, 0)
        self.assertLess(e, len(txt))
        self.assertTrue(txt[s - 1].isspace(), f"początek w środku słowa: {txt[s - 5:s + 5]!r}")
        self.assertTrue(txt[e].isspace(), f"koniec w środku słowa: {txt[e - 5:e + 5]!r}")
        self.assertIn("INTERPRETACJA", txt[s:e])

    def test_brzegi_wola_granice_zdania(self):
        zdania = " ".join(f"Zdanie numer {i} ma kilka wyrazów i kończy się kropką." for i in range(6))
        txt = zdania + " Tu pada fraza KRYPTOWALUTA i dalej tekst. " + \
            " ".join(f"Dalsze zdanie {i} o niczym w szczególności." for i in range(30))
        (s, e), = cbosa._fragmenty(txt, "kryptowaluta")
        self.assertTrue(txt[s].isupper(), f"okno nie zaczyna się od zdania: {txt[s:s + 20]!r}")
        self.assertEqual(txt[e - 2], ".", f"okno nie kończy się zdaniem: {txt[e - 20:e]!r}")

    def test_skrot_nie_konczy_zdania(self):
        # „art.", „2018 r." — kropka po skrócie nie jest granicą zdania
        txt = "Wyrokiem z 6 czerwca 2018 r. sąd oddalił skargę na podstawie art. 151 p.p.s.a. Skarżący wniósł skargę.\nNaczelny Sąd"
        granice = cbosa._granice_zdan(txt, 0, len(txt))
        self.assertEqual([txt[g:g + 8] for g in granice], ["Skarżący", "Naczelny"])

    def test_fraza_zostaje_w_oknie_po_scaleniu(self):
        txt = self._tekst(po=5) + " " + self._tekst(przed=5, po=200)
        spans = cbosa._fragmenty(txt, "interpretacja")
        self.assertEqual(len(spans), 1)  # dwa bliskie trafienia → jedno okno
        s, e = spans[0]
        self.assertEqual(txt[s:e].upper().count("INTERPRETACJA"), 2)

    def test_wydruk_ma_znaczniki_uciecia(self):
        html = TestOrzeczenie.HTML.replace(
            "<P>1. Wyrokiem z 6 czerwca 2018 r.&nbsp;sąd oddalił skargę.</P>",
            "<P>" + self._tekst(przed=60, po=200) + "</P>")
        args = mock.Mock(doc_id="8889489BE0", json=False, strict=False, fragment="interpretacja")
        out = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", return_value=html), redirect_stdout(out):
            cbosa.cmd_orzeczenie(args)
        okno = out.getvalue().split("## Uzasadnienie", 1)[1].split("\n")[1]
        self.assertTrue(okno.startswith("…"), okno[:40])
        self.assertTrue(okno.endswith(" …"), okno[-40:])
        self.assertRegex(okno, r"^…wyraz\d{3} ")  # pełne słowo tuż za znacznikiem
        self.assertRegex(okno, r" slowo\d{3} …$")
        self.assertIn("„…” oznacza ucięcie", out.getvalue())

    def test_okno_od_poczatku_bez_znacznika(self):
        html = TestOrzeczenie.HTML.replace("6 czerwca 2018 r.", "6 czerwca 2018 r. interpretacja")
        args = mock.Mock(doc_id="8889489BE0", json=False, strict=False, fragment="interpretacja")
        out = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", return_value=html), redirect_stdout(out):
            cbosa.cmd_orzeczenie(args)
        okno = out.getvalue().split("## Uzasadnienie", 1)[1].split("\n")[1]
        self.assertFalse(okno.startswith("…"), okno)  # okno zaczyna się na początku tekstu
        self.assertFalse(okno.endswith("…"), okno)    # i sięga jego końca — nic nie ucięto


class TestPrawomocnosc(unittest.TestCase):
    """Audyt D1/D2: CBOSA oznacza każde orzeczenie „orzeczenie prawomocne / nieprawomocne" w komórce
    „Data orzeczenia" (zagnieżdżona tabela) — silnik gubił flagę, a --strict przepuszczał wyrok WSA
    uchylony przez NSA. Fragmenty HTML = żywe strony /doc/109C7D1883, /doc/8889489BE0 (2026-08)."""

    @staticmethod
    def _html(data, kursywa, sygnatura="I SA/Bk 226/18 - Wyrok WSA w Białymstoku z 2018-06-06",
              powiazane=True):
        pow_ = ('<tr class="niezaznaczona"><td class="info-list-label"><table class="noborder-tab"><tr>'
                '<td class="lista-label">Sygn. powiązane</td></tr></table></td><td class="info-list-value">'
                '<a href="/doc/8889489BE0">II FSK 2870/18 - Wyrok NSA z 2021-02-10</a></td></tr>'
                if powiazane else "")
        return f"""<TITLE>{sygnatura}</TITLE>
        <table class="info-list">
        <tr class="niezaznaczona"><td class="info-list-label"><table class="noborder-tab"><tr>
          <td class="lista-label">Data orzeczenia</td></tr></table></td>
          <td class="info-list-value"><table cellspacing=0 cellpadding=0 style="width: 100%">
            <tr><td>{data}</td>
            <td style="width: 50%; text-align: right; padding-right: 5px; font-style: italic;">{kursywa}</td>
            </tr></table></td></tr>
        <tr class="niezaznaczona"><td class="info-list-label"><table class="noborder-tab"><tr>
          <td class="lista-label">Sąd</td></tr></table></td>
          <td class="info-list-value">Wojewódzki Sąd Administracyjny w Białymstoku</td></tr>
        {pow_}
        <tr class="niezaznaczona"><td class="info-list-label"><table class="noborder-tab"><tr>
          <td class="lista-label">Treść wyniku</td></tr></table></td>
          <td class="info-list-value">Oddalono skargę</td></tr></table>
        <td class="info-list-label-uzasadnienie"><div class="lista-label">Uzasadnienie</div>
          <span class="info-list-value-uzasadnienie"><P>Sąd uznał, że skarga jest nieprawomocna
          w ocenie strony, ale to tekst uzasadnienia, nie oznaczenie.</P></span></td>"""

    NIEPRAWOMOCNE = _html.__func__("2018-06-06", "orzeczenie nieprawomocne")
    PRAWOMOCNE = _html.__func__("2021-02-10", "orzeczenie prawomocne",
                                sygnatura="II FSK 2870/18 - Wyrok NSA z 2021-02-10")
    # żywa strona /doc/1A8B8B8130 (postanowienie o wstrzymaniu wykonania, 2026-08-19): pole jest, ale puste
    PUSTE_POLE = _html.__func__("2026-08-19", "&nbsp;",
                                sygnatura="VI SA/Wa 707/26 - Postanowienie WSA w Warszawie z 2026-08-19",
                                powiazane=False)

    def _uruchom(self, html, argv):
        """→ (stdout, kod wyjścia); stderr (tam idą komunikaty, odkąd kody wyjścia są wspólne z saos.py) w self.err."""
        out, err = io.StringIO(), io.StringIO()
        kod = 0
        with mock.patch.object(cbosa, "_fetch", return_value=html), \
                mock.patch.object(sys, "argv", ["cbosa.py"] + argv), redirect_stdout(out), \
                redirect_stderr(err):
            try:
                cbosa.main()
            except SystemExit as e:
                kod = e.code
        self.err = err.getvalue()
        return out.getvalue(), kod

    def test_parser_nieprawomocne_i_czysta_data(self):
        d = cbosa._orzeczenie(self.NIEPRAWOMOCNE, "109C7D1883")
        self.assertIs(d["prawomocne"], False)
        self.assertEqual(d["prawomocnosc"], "orzeczenie nieprawomocne")
        self.assertEqual(d["metadane"]["Data orzeczenia"], "2018-06-06")  # data bez śmieci z kursywy
        self.assertEqual(d["metadane"]["Treść wyniku"], "Oddalono skargę")

    def test_parser_prawomocne(self):
        d = cbosa._orzeczenie(self.PRAWOMOCNE, "8889489BE0")
        self.assertIs(d["prawomocne"], True)
        self.assertEqual(d["prawomocnosc"], "orzeczenie prawomocne")

    def test_parser_puste_pole_to_none_nie_prawomocne(self):
        d = cbosa._orzeczenie(self.PUSTE_POLE, "1A8B8B8130")
        self.assertIsNone(d["prawomocne"])
        self.assertEqual(d["prawomocnosc"], "")  # pole jest, CBOSA nic nie wpisała

    def test_parser_brak_pola_to_none(self):
        d = cbosa._orzeczenie(TestOrzeczenie.HTML, "X")  # stary płaski układ bez kursywy
        self.assertIsNone(d["prawomocne"])
        self.assertIsNone(d["prawomocnosc"])

    def test_slowo_w_uzasadnieniu_nie_jest_oznaczeniem(self):
        html = self.PUSTE_POLE.replace("skarga jest nieprawomocna", "orzeczenie nieprawomocne w ocenie")
        self.assertIsNone(cbosa._orzeczenie(html, "X")["prawomocne"])

    def test_tekst_nieprawomocne_linia_po_dacie_i_glosna_uwaga(self):
        out, kod = self._uruchom(self.NIEPRAWOMOCNE, ["orzeczenie", "109C7D1883"])
        self.assertEqual(kod, 0)
        linie = out.splitlines()
        i = next(n for n, l in enumerate(linie) if l.startswith("  Data orzeczenia: 2018-06-06"))
        self.assertEqual(linie[i + 1], "  Prawomocność: NIEPRAWOMOCNE (oznaczenie CBOSA „orzeczenie nieprawomocne”) — zob. UWAGA wyżej")
        self.assertTrue(out.startswith("Pokrycie: CBOSA — strona orzeczenia w sieci\nUWAGA: I SA/Bk 226/18 jest oznaczone w CBOSA jako ORZECZENIE NIEPRAWOMOCNE"))
        self.assertIn("uchylone", out)
        self.assertIn("II FSK 2870/18 - Wyrok NSA z 2021-02-10 → orzeczenie 8889489BE0", out)  # dokąd skoczyć

    def test_tekst_prawomocne_bez_uwagi(self):
        out, kod = self._uruchom(self.PRAWOMOCNE, ["orzeczenie", "8889489BE0"])
        self.assertEqual(kod, 0)
        self.assertIn("  Data orzeczenia: 2021-02-10\n  Prawomocność: prawomocne (oznaczenie CBOSA „orzeczenie prawomocne”)\n", out)
        self.assertNotIn("UWAGA", out)

    def test_tekst_puste_pole_ma_adnotacje(self):
        out, kod = self._uruchom(self.PUSTE_POLE, ["orzeczenie", "1A8B8B8130"])
        self.assertEqual(kod, 0)
        self.assertIn("Prawomocność: nieznana — CBOSA nie podaje", out)
        self.assertIn("UWAGA: VI SA/Wa 707/26 — CBOSA nie podaje prawomocności", out)

    def test_json_ma_pole_prawomocne(self):
        out, _ = self._uruchom(self.NIEPRAWOMOCNE, ["orzeczenie", "109C7D1883", "--json"])
        d = json.loads(out)
        self.assertIs(d["prawomocne"], False)
        self.assertEqual(d["prawomocnosc"], "orzeczenie nieprawomocne")
        self.assertIn("NIEPRAWOMOCNE", d["uwaga"])
        self.assertTrue(d["transport_tls_verified"])
        out, _ = self._uruchom(self.PRAWOMOCNE, ["--json", "orzeczenie", "8889489BE0"])
        d = json.loads(out)
        self.assertIs(d["prawomocne"], True)
        self.assertNotIn("uwaga", d)
        out, _ = self._uruchom(self.PUSTE_POLE, ["orzeczenie", "1A8B8B8130", "--json"])
        self.assertIsNone(json.loads(out)["prawomocne"])

    def test_strict_blokuje_nieprawomocne_przed_emisja(self):
        for argv in (["orzeczenie", "109C7D1883", "--strict"],
                     ["--strict", "orzeczenie", "109C7D1883"],
                     ["orzeczenie", "109C7D1883", "--json", "--strict"]):
            out, kod = self._uruchom(self.NIEPRAWOMOCNE, argv)
            self.assertEqual(out, "", argv)  # nic na stdout — także z --json
            self.assertEqual(kod, 2)
            self.assertIn("orzeczenie nieprawomocne — tryb strict nie zwraca treści, której aktualność "
                          "nie jest potwierdzona; bez --strict dostaniesz tekst z ostrzeżeniem", self.err)
            self.assertIn("[8889489BE0]", self.err)  # odsyła do wyroku NSA w tej sprawie
            self.assertNotIn("ponownie", self.err)   # to nie awaria przejściowa

    def test_strict_przepuszcza_prawomocne(self):
        out, kod = self._uruchom(self.PRAWOMOCNE, ["orzeczenie", "8889489BE0", "--strict"])
        self.assertEqual(kod, 0)
        self.assertIn("Prawomocność: prawomocne", out)
        out, kod = self._uruchom(self.PRAWOMOCNE, ["orzeczenie", "8889489BE0", "--strict", "--json"])
        self.assertEqual(kod, 0)
        self.assertIs(json.loads(out)["prawomocne"], True)

    def test_strict_blokuje_brak_oznaczenia(self):
        out, kod = self._uruchom(self.PUSTE_POLE, ["orzeczenie", "1A8B8B8130", "--strict"])
        self.assertEqual(out, "")
        self.assertEqual(kod, 2)
        self.assertIn("CBOSA nie podaje prawomocności", self.err)
        self.assertIn("bez --strict", self.err)
        out, kod = self._uruchom(TestOrzeczenie.HTML, ["orzeczenie", "8889489BE0", "--strict"])
        self.assertEqual(out, "")
        self.assertEqual(kod, 2)
        self.assertIn("nie znaleziono oznaczenia", self.err)

    def test_strict_nadal_sprawdza_tls(self):
        def fake_fetch(path, data=None):
            cbosa._transport_tls_verified = False
            return self.PRAWOMOCNE

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cbosa, "_fetch", side_effect=fake_fetch), \
                mock.patch.object(sys, "argv", ["cbosa.py", "orzeczenie", "8889489BE0", "--strict"]), \
                redirect_stdout(out), redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        cbosa._transport_tls_verified = True
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("TLS", err.getvalue())


class TestFlagaJson(unittest.TestCase):
    """--json musi działać także PO komendzie — modele piszą flagi właśnie tam."""

    ARGV = ["szukaj", "fraza"]

    def _parsuj(self, argv):
        """Uruchamia main() z podmienionym cmd_szukaj — parsowanie bez wykonania (bez sieci)."""
        zlapane = {}
        oryg_argv, oryg_cmd = sys.argv, cbosa.cmd_szukaj
        cbosa.cmd_szukaj = lambda a: zlapane.update(vars(a))
        sys.argv = ["silnik.py"] + argv
        try:
            cbosa.main()
        finally:
            sys.argv, cbosa.cmd_szukaj = oryg_argv, oryg_cmd
        return zlapane

    def test_flaga_po_komendzie(self):
        self.assertTrue(self._parsuj(self.ARGV + ["--json"])["json"])

    def test_flaga_przed_komenda(self):
        self.assertTrue(self._parsuj(["--json"] + self.ARGV)["json"])

    def test_bez_flagi(self):
        self.assertFalse(self._parsuj(self.ARGV)["json"])

    def test_strict_po_komendzie(self):
        self.assertTrue(self._parsuj(self.ARGV + ["--strict"])["strict"])

    def test_strict_przed_komenda(self):
        self.assertTrue(self._parsuj(["--strict"] + self.ARGV)["strict"])

    def test_bez_strict(self):
        self.assertFalse(self._parsuj(self.ARGV)["strict"])


class CbosaVerificationContractTests(unittest.TestCase):
    """found/verified_absent/unknown - blad transportu nie moze wygladac jak potwierdzony brak."""

    def test_transport_error_is_unknown(self):
        opener = mock.Mock()
        opener.open.side_effect = urllib.error.URLError("offline")
        cbosa._ostatnie[0] = 0.0
        with mock.patch.object(cbosa.urllib.request, "build_opener", return_value=opener), \
                mock.patch.object(cbosa.time, "sleep"):
            with self.assertRaises(cbosa.VerificationUnknown):
                cbosa._fetch("/cbo/search")

    def test_no_results_warning_is_verified_absent(self):
        html = '<div class="warning">Nie znaleziono orzeczeń spełniających kryteria</div>'
        total, results, message = cbosa._wyniki(html)
        self.assertEqual(total, 0)
        self.assertEqual(results, [])
        self.assertIn("Nie znaleziono", message)

    def test_unrecognized_error_page_is_unknown(self):
        with self.assertRaises(cbosa.VerificationUnknown):
            cbosa._wyniki("<html><title>Service unavailable</title></html>")

    def test_http_410_na_doc_to_blad_identyfikatora(self):
        # CBOSA odpowiada 410 (Gone) dla nieistniejącego doc_id — to zły identyfikator, nie awaria;
        # komunikat nie może odsyłać w pętlę "spróbuj ponownie" (kod wyjścia 2: TestKodyWyjscia)
        err = urllib.error.HTTPError("https://orzeczenia.nsa.gov.pl/doc/DEADBEEF",
                                     410, "Gone", {}, None)
        opener = mock.Mock()
        opener.open.side_effect = err
        cbosa._ostatnie[0] = 0.0
        with mock.patch.object(cbosa.urllib.request, "build_opener", return_value=opener), \
                mock.patch.object(cbosa.time, "sleep"):
            with self.assertRaisesRegex(SystemExit, "nie ma orzeczenia o id 'DEADBEEF'") as caught:
                cbosa._fetch("/doc/DEADBEEF")
        self.assertNotIsInstance(caught.exception, cbosa.BrakWynikow)
        self.assertNotIn("ponownie", str(caught.exception))

    def test_http_410_na_wyszukiwarce_to_nadal_unknown(self):
        # 410/404 ma sens "brak dokumentu" tylko na /doc/{id}; na wyszukiwarce to awaria
        err = urllib.error.HTTPError("https://orzeczenia.nsa.gov.pl/cbo/search",
                                     410, "Gone", {}, None)
        opener = mock.Mock()
        opener.open.side_effect = err
        cbosa._ostatnie[0] = 0.0
        with mock.patch.object(cbosa.urllib.request, "build_opener", return_value=opener), \
                mock.patch.object(cbosa.time, "sleep"):
            with self.assertRaises(cbosa.VerificationUnknown):
                cbosa._fetch("/cbo/search")

    def test_t11_strict_blokuje_niezweryfikowany_transport_i_stdout_jest_pusty(self):
        def fake_fetch(path, data=None):
            cbosa._transport_tls_verified = False
            return TestOrzeczenie.HTML

        out = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", side_effect=fake_fetch), \
                mock.patch.object(sys, "argv", ["cbosa.py", "orzeczenie", "8889489BE0", "--strict"]), \
                redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(out.getvalue(), "")

    def test_t12_json_strict_nie_emituje_wyniku_gdy_kontrola_nie_przeszla(self):
        out = io.StringIO()
        with mock.patch.object(cbosa, "_szukaj", side_effect=cbosa.VerificationUnknown("timeout")), \
                mock.patch.object(sys, "argv", ["cbosa.py", "szukaj", "RODO", "--json", "--strict"]), \
                redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(caught.exception.code, 2)

        out = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", return_value="<html><body>Błąd</body></html>"), \
                mock.patch.object(sys, "argv", ["cbosa.py", "orzeczenie", "DEADBEEF", "--json", "--strict"]), \
                redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(caught.exception.code, 2)

        out = io.StringIO()
        with mock.patch.object(cbosa, "_szukaj", return_value=(0, [], "Nie znaleziono")), \
                mock.patch.object(sys, "argv", ["cbosa.py", "sygnatura", "II", "FSK", "1/24",
                                                       "--json", "--strict"]), \
                redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(caught.exception.code, 1)  # rozpoznane zero przy zweryfikowanym TLS


class TestT13PrzekierowaniaHttps(unittest.TestCase):
    def test_host_tresci_jest_podnoszony_a_obcy_host_odrzucany(self):
        req = cbosa.urllib.request.Request("https://orzeczenia.nsa.gov.pl/doc/8889489BE0")
        handler = cbosa._PrzekierowaniaHttps()
        nowy = handler.redirect_request(
            req, None, 302, "Found", {}, "http://orzeczenia.nsa.gov.pl/doc/8889489BE0")
        self.assertEqual(nowy.full_url, "https://orzeczenia.nsa.gov.pl/doc/8889489BE0")
        with self.assertRaisesRegex(urllib.error.URLError, "niezaufany host"):
            handler.redirect_request(req, None, 302, "Found", {}, "http://example.test/doc/1")


class TestZgodaNaObnizenieTls(unittest.TestCase):
    """Downgrade TLS wymaga jawnej zgody: tresc CBOSA trafia do cytatow w pismach."""

    def setUp(self):
        cbosa._ostatnie[0] = 0.0
        cbosa._transport_tls_verified = True

    def tearDown(self):
        cbosa._transport_tls_verified = True

    class _Odpowiedz:
        def __init__(self, body=b"<html>OK</html>"):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self.body

    def _transport(self, zachowanie):
        """Buduje opener zależny od kontekstu HTTPS i zapisuje kontekst każdej próby."""
        proby = []

        def build_opener(*handlers):
            https = next(h for h in handlers if isinstance(h, cbosa.urllib.request.HTTPSHandler))
            context = https._context

            class _Opener:
                def open(self, req, timeout=None):
                    proby.append(context)
                    return zachowanie(len(proby), context)

            return _Opener()

        return proby, mock.patch.object(cbosa.urllib.request, "build_opener",
                                        side_effect=build_opener)

    @staticmethod
    def _blad_certyfikatu():
        return urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed"))

    def test_bez_zgody_konczy_sie_unknown(self):
        srodowisko = {k: v for k, v in os.environ.items() if k != "CBOSA_INSECURE_TLS"}
        proby, transport = self._transport(lambda nr, ctx: (_ for _ in ()).throw(
            self._blad_certyfikatu()))
        with mock.patch.dict(os.environ, srodowisko, clear=True), transport:
            with self.assertRaises(cbosa.VerificationUnknown) as ctx:
                cbosa._fetch("/doc/testowy")
        komunikat = str(ctx.exception)
        self.assertIn("certyfikat", komunikat.lower())
        self.assertIn("CBOSA_INSECURE_TLS", komunikat)
        self.assertEqual(len(proby), 1)

    def test_bez_zgody_nie_dotyka_kontekstu_ssl(self):
        srodowisko = {k: v for k, v in os.environ.items() if k != "CBOSA_INSECURE_TLS"}
        proby, transport = self._transport(lambda nr, ctx: (_ for _ in ()).throw(
            self._blad_certyfikatu()))
        with mock.patch.dict(os.environ, srodowisko, clear=True), transport:
            with self.assertRaises(cbosa.VerificationUnknown):
                cbosa._fetch("/doc/testowy")
        self.assertTrue(proby)
        self.assertTrue(all(ctx.verify_mode != ssl.CERT_NONE for ctx in proby))

    def test_opt_in_przelacza_kontekst_i_realnie_ponawia(self):
        def zachowanie(nr, context):
            if context.verify_mode != ssl.CERT_NONE:
                raise self._blad_certyfikatu()
            return self._Odpowiedz()

        proby, transport = self._transport(zachowanie)
        with mock.patch.dict(os.environ, {"CBOSA_INSECURE_TLS": "1"}, clear=True), \
                transport, mock.patch.object(cbosa.time, "sleep"), redirect_stderr(io.StringIO()):
            html = cbosa._fetch("/doc/testowy")
        self.assertIn("OK", html)
        self.assertEqual(len(proby), 2)
        self.assertNotEqual(proby[0].verify_mode, ssl.CERT_NONE)
        self.assertEqual(proby[1].verify_mode, ssl.CERT_NONE)
        self.assertIsNot(proby[0], proby[1])
        self.assertFalse(cbosa._transport_tls_verified)

    def test_blad_certyfikatu_w_ostatnim_obiegu_ma_dodatkowa_probe(self):
        def zachowanie(nr, context):
            if nr < 5:
                raise OSError("Remote end closed connection without response")
            if nr == 5:
                raise self._blad_certyfikatu()
            return self._Odpowiedz()

        proby, transport = self._transport(zachowanie)
        with mock.patch.dict(os.environ, {"CBOSA_INSECURE_TLS": "1"}, clear=True), \
                transport, mock.patch.object(cbosa.time, "sleep"), redirect_stderr(io.StringIO()):
            html = cbosa._fetch("/doc/testowy")
        self.assertIn("OK", html)
        self.assertEqual(len(proby), 6)
        self.assertTrue(all(ctx.verify_mode != ssl.CERT_NONE for ctx in proby[:5]))
        self.assertEqual(proby[5].verify_mode, ssl.CERT_NONE)

    def test_json_niesie_znacznik_nieuwierzytelnionego_transportu(self):
        body = TestOrzeczenie.HTML.encode("utf-8")

        def zachowanie(nr, context):
            if context.verify_mode != ssl.CERT_NONE:
                raise self._blad_certyfikatu()
            return self._Odpowiedz(body)

        proby, transport = self._transport(zachowanie)
        args = mock.Mock(doc_id="8889489BE0", json=True, strict=False, fragment=None)
        stdout = io.StringIO()
        with mock.patch.dict(os.environ, {"CBOSA_INSECURE_TLS": "1"}, clear=True), \
                transport, mock.patch.object(cbosa.time, "sleep"), \
                redirect_stderr(io.StringIO()), redirect_stdout(stdout):
            cbosa.cmd_orzeczenie(args)
        wynik = json.loads(stdout.getvalue())
        self.assertFalse(wynik["transport_tls_verified"])
        self.assertEqual(len(proby), 2)

    def test_tekst_ma_adnotacje_przy_tresci(self):
        cbosa._transport_tls_verified = False
        args = mock.Mock(doc_id="8889489BE0", json=False, strict=False, fragment=None)
        stdout = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", return_value=TestOrzeczenie.HTML), \
                redirect_stdout(stdout):
            cbosa.cmd_orzeczenie(args)
        wynik = stdout.getvalue()
        self.assertIn("transport TLS nie został zweryfikowany", wynik)
        self.assertLess(wynik.index("transport TLS"), wynik.index("# II FSK"))


class TestOrganIAnonimizacja(unittest.TestCase):
    """Regresja 2.1.1 (łańcuch UODO → CBOSA): `szukaj "DKN.5131.1.2025"` dawało „Brak wyników
    (zweryfikowane zero)”, choć WSA (II SA/Wa 837/25) uchylił pkt 2 tej decyzji — CBOSA anonimizuje
    numer decyzji („z dnia [...] marca 2025 r. nr [...]”). Wyrok znajduje dopiero --organ."""

    # strona CBOSA bez trafień — kształt z żywej odpowiedzi 2026-10-05
    HTML_ZERO = TestWyniki.HTML_ZERO

    def _uruchom(self, argv, html):
        """→ (stdout, stderr, atrapa _fetch); kod wyjścia w self.kod (komunikat idzie na stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cbosa, "_fetch", return_value=html) as f, \
                mock.patch.object(sys, "argv", ["cbosa.py"] + argv), redirect_stdout(out), \
                redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.kod = caught.exception.code
        return out.getvalue(), err.getvalue(), f

    def test_znak_organu(self):
        for znak in ("DKN.5131.1.2025", "ZSPR.421.2.2019", "DS.523.1.2024", "ZSOŚS.421.25.2019"):
            self.assertEqual(cbosa._znak_organu(znak), znak)
        self.assertEqual(cbosa._znak_organu(None, "decyzja DKN.5131.1.2025 kara"), "DKN.5131.1.2025")
        for nie in ("II SA/Wa 837/25", "III OSK 377/23", "administracyjnej kary", "Dz.U. 2019", ""):
            self.assertIsNone(cbosa._znak_organu(nie), nie)

    def test_zero_dla_znaku_organu_to_nie_zweryfikowane_zero(self):
        out, msg, _ = self._uruchom(["szukaj", "DKN.5131.1.2025"], self.HTML_ZERO)
        self.assertEqual(out, "")
        self.assertEqual(self.kod, 2)  # CHANGELOG 2.2.0: to celowo NIE jest zweryfikowane zero
        self.assertNotIn("zweryfikowane zero", msg)
        self.assertIn("NIE dowodzi braku wyroku", msg)
        self.assertIn("nr [...]", msg)
        self.assertIn('--organ UODO --symbol 647 --sad "WSA Warszawa"', msg)
        self.assertIn("--od 2025-01-01", msg)

    def test_zero_dla_sygnatury_ze_znakiem_organu(self):
        _, msg, _ = self._uruchom(["sygnatura", "ZSPR.421.2.2019"], self.HTML_ZERO)
        self.assertEqual(self.kod, 2)
        self.assertIn("anonimizuje", msg)
        self.assertNotIn("Sygnatury sądów administracyjnych mają formę", msg)

    def test_zwykla_fraza_nadal_zweryfikowane_zero(self):
        _, msg, _ = self._uruchom(["szukaj", "jakaś fraza"], self.HTML_ZERO)
        self.assertEqual(self.kod, 1)
        self.assertIn("zweryfikowane zero", msg)

    def test_organ_trafia_do_formularza(self):
        _, _, f = self._uruchom(["szukaj", "--organ", "UODO", "--od", "2025-03-17"], self.HTML_ZERO)
        form = f.call_args.kwargs["data"]
        self.assertEqual(form["rodzaj_organu"], "Ochrony Danych Osobowych")
        self.assertEqual(form["odDaty"], "2025-03-17")

    def test_alias_i_pelna_nazwa(self):
        self.assertEqual(cbosa._organ("uodo"), "Ochrony Danych Osobowych")
        self.assertEqual(cbosa._organ("GIODO"), "Ochrony Danych Osobowych")
        self.assertEqual(cbosa._organ(" Prezes  Urzędu Ochrony Konkurencji i Konsumentów "),
                         "Prezes Urzędu Ochrony Konkurencji i Konsumentów")
        self.assertEqual(cbosa._organ(None), "")
        self.assertEqual(TestFormularz()._form(fraza="RODO")["rodzaj_organu"], "")

    def test_samo_organ_jest_kryterium(self):
        _, msg, _ = self._uruchom(["szukaj", "--organ", "UODO"], self.HTML_ZERO)
        self.assertNotIn("Podaj kryterium", msg)


class TestDiagnozaBleduSieci(unittest.TestCase):
    """Błąd sieci ≠ „serwer CBOSA ucina połączenia": proxy piaskownicy, brak DNS/sieci, awaria
    serwera i timeout dostają osobną diagnozę i poradę (dawniej każdy był „winą CBOSA")."""

    def _fetch(self, blad, proxy=None):
        opener = mock.Mock()
        opener.open.side_effect = blad
        spanie = []
        cbosa._ostatnie[0] = 0.0
        with mock.patch.object(cbosa.urllib.request, "build_opener", return_value=opener), \
                mock.patch.object(cbosa.urllib.request, "getproxies", return_value=proxy or {}), \
                mock.patch.object(cbosa.time, "sleep", side_effect=spanie.append):
            with self.assertRaises(cbosa.VerificationUnknown) as caught:
                cbosa._fetch("/cbo/search", data={"submit": "Szukaj"})
        return caught.exception, opener.open.call_count, sum(s for s in spanie if s > 0.5)

    def test_proxy_odrzuca_tunel_to_blokada_srodowiska_bez_ponawiania(self):
        e, proby, czekanie = self._fetch(urllib.error.URLError(
            OSError("Tunnel connection failed: 403 Forbidden")))
        self.assertIn("blokada środowiska", str(e))
        self.assertNotIn("ucina", str(e))
        self.assertIn("Ponawianie nic nie da", e.porada)
        self.assertEqual(proby, 1)
        self.assertEqual(czekanie, 0)

    def test_brak_dns_to_brak_sieci_z_jedna_krotka_proba(self):
        e, proby, czekanie = self._fetch(urllib.error.URLError(
            socket.gaierror(8, "nodename nor servname provided, or not known")))
        self.assertIn("brak sieci w tym środowisku", str(e))
        self.assertNotIn("ucina", str(e))
        self.assertIn("nie serwera CBOSA", e.porada)
        self.assertEqual(proby, 2)
        self.assertLess(czekanie, 5)

    def test_polaczenie_odrzucone_bez_proxy_to_brak_sieci(self):
        e, _, _ = self._fetch(urllib.error.URLError(ConnectionRefusedError(61, "Connection refused")))
        self.assertIn("brak sieci", str(e))

    def test_polaczenie_odrzucone_przy_proxy_to_srodowisko(self):
        # przy ustawionym HTTPS_PROXY łączymy się z proxy, nie z CBOSA
        e, proby, _ = self._fetch(urllib.error.URLError(ConnectionRefusedError(61, "Connection refused")),
                                  proxy={"https": "http://127.0.0.1:9"})
        self.assertIn("blokada środowiska", str(e))
        self.assertEqual(proby, 1)

    def test_zerwane_polaczenie_to_awaria_serwera_po_26_s(self):
        for blad in (http.client.RemoteDisconnected("Remote end closed connection without response"),
                     urllib.error.URLError(ConnectionResetError(54, "Connection reset by peer")),
                     urllib.error.URLError(BrokenPipeError(32, "Broken pipe")),
                     urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol"))):
            with self.subTest(blad=repr(blad)):
                e, proby, czekanie = self._fetch(blad)
                self.assertIn("awaria po stronie serwera CBOSA", str(e))
                self.assertIn("kilka–kilkanaście minut", e.porada)
                self.assertRegex(e.porada, r"sprawdzono o \d\d:\d\d")
                self.assertEqual(proby, 5)
                self.assertGreaterEqual(czekanie, 26)

    def test_http_5xx_to_awaria_serwera(self):
        err = urllib.error.HTTPError("https://orzeczenia.nsa.gov.pl/cbo/search", 503,
                                     "Service Unavailable", {}, None)
        e, proby, czekanie = self._fetch(err)
        self.assertIn("awaria po stronie serwera CBOSA", str(e))
        self.assertIn("HTTP 503", str(e))
        self.assertIn("21:00", e.porada)
        self.assertEqual(proby, 5)
        self.assertGreaterEqual(czekanie, 26)

    def test_timeout_opisany_uczciwie(self):
        e, proby, _ = self._fetch(urllib.error.URLError(socket.timeout("timed out")))
        self.assertIn("serwer CBOSA odpowiada wolno albo łącze jest niestabilne", str(e))
        self.assertEqual(proby, 5)

    def test_main_podaje_porade_zamiast_ogolnika(self):
        blad = cbosa.VerificationUnknown("blokada środowiska", porada="PORADA-X")
        err = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", side_effect=blad), \
                mock.patch.object(sys, "argv", ["cbosa.py", "szukaj", "RODO"]), redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("PORADA-X", err.getvalue())
        self.assertNotIn("za chwilę", err.getvalue())

    def test_main_bez_porady_zostaje_ogolnik(self):
        err = io.StringIO()
        with mock.patch.object(cbosa, "_fetch", side_effect=cbosa.VerificationUnknown("x")), \
                mock.patch.object(sys, "argv", ["cbosa.py", "szukaj", "RODO"]), redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                cbosa.main()
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("Spróbuj ponownie za chwilę", err.getvalue())


class TestBladWyszukiwarki(unittest.TestCase):
    """2026-10-05: w czasie awarii CBOSA wyszukiwarka zwraca „Błąd przy szukaniu orzeczeń" — to błąd
    serwera (UNKNOWN z poradą ponowienia), nie „CBOSA odrzuciło zapytanie"."""

    def test_blad_przy_szukaniu_to_awaria_serwera(self):
        strona = '<html><body><div class="warning">Błąd przy szukaniu orzeczeń</div></body></html>'
        with self.assertRaises(cbosa.VerificationUnknown) as ctx:
            cbosa._wyniki(strona)
        self.assertIn("Błąd przy szukaniu orzeczeń", str(ctx.exception))
        self.assertIn("ponów to samo zapytanie", ctx.exception.porada)

    def test_niepoprawna_data_nadal_odrzucona(self):
        strona = '<html><body><div class="warning">Niepoprawny format daty</div></body></html>'
        self.assertEqual(cbosa._wyniki(strona), (None, [], "Niepoprawny format daty"))


def _uruchom_main(argv, fetch=None, opener_blad=None, env=None, dane=None):
    """cbosa.main() offline → (kod wyjścia, stdout, stderr); kod 0, gdy main() wrócił normalnie.

    fetch: atrapa _fetch — str (stała strona), lista stron / funkcja (side_effect) albo wyjątek.
    opener_blad: zamiast atrapy _fetch prawdziwy _fetch z openerem rzucającym ten wyjątek (ścieżka
    przez _ponow / _blad_transportu); sleep i proxy podmienione, więc bez czekania i bez sieci.
    dane: katalog danych (pamięć podręczna, lokalna kopia); domyślnie nowy, pusty katalog dla każdego
    wywołania, chyba że test sam ustawił CBOSA_DANE (np. _TestBazy) — wtedy ten katalog zostaje."""
    if dane is None:
        wlasny = os.environ.get("CBOSA_DANE")
        if wlasny and wlasny != _DANE_TESTOW.name:
            return _uruchom_main(argv, fetch, opener_blad, env, wlasny)
        with tempfile.TemporaryDirectory() as pusty:
            return _uruchom_main(argv, fetch, opener_blad, env, pusty)
    out, err = io.StringIO(), io.StringIO()
    latki = [mock.patch.object(sys, "argv", ["cbosa.py", *argv]), mock.patch.object(cbosa.time, "sleep"),
             redirect_stdout(out), redirect_stderr(err)]
    if fetch is not None:
        kw = {"return_value": fetch} if isinstance(fetch, str) else {"side_effect": fetch}
        latki.append(mock.patch.object(cbosa, "_fetch", **kw))
    if opener_blad is not None:
        opener = mock.Mock()
        opener.open.side_effect = opener_blad
        latki += [mock.patch.object(cbosa.urllib.request, "build_opener", return_value=opener),
                  mock.patch.object(cbosa.urllib.request, "getproxies", return_value={})]
    if env is not None:
        latki.append(mock.patch.dict(os.environ, env, clear=True))
    latki.append(mock.patch.dict(os.environ, {"CBOSA_DANE": dane}))
    cbosa._ostatnie[0] = 0.0
    kod = 0
    with contextlib.ExitStack() as stos:
        for latka in latki:
            stos.enter_context(latka)
        try:
            cbosa.main()
        except SystemExit as e:
            kod = e.code
    cbosa._transport_tls_verified = True
    return kod, out.getvalue(), err.getvalue()


class TestKodyWyjscia(unittest.TestCase):
    """0 = wynik, 1 = ZWERYFIKOWANY brak, 2 = wszystko inne (jak saos.py i uodo.py). Do 2.4.0 włącznie każde
    sys.exit("tekst") w cbosa.py dawało 1 — awaria serwera („Błąd przy szukaniu orzeczeń”), zły
    argument, nieistniejący doc_id i blokada --strict wyglądały jak „nie ma takiego orzeczenia”."""

    WYNIKI = TestWyniki.HTML
    ZERO = TestWyniki.HTML_ZERO
    ZLA_DATA = TestWyniki.HTML_ZLA_DATA
    PRAWOMOCNE = TestPrawomocnosc.PRAWOMOCNE
    NIEPRAWOMOCNE = TestPrawomocnosc.NIEPRAWOMOCNE
    PUSTE_POLE = TestPrawomocnosc.PUSTE_POLE
    # strona wyników z licznikiem, ale bez żadnej pozycji (np. --strona za końcem, zmiana układu listy)
    LICZNIK_BEZ_POZYCJI = '<table class="top-linki"><tr><td>Znaleziono 2 orzeczeń, Str. 3 z 1</td></tr></table>'
    # strona /doc/{id} bez sekcji „Uzasadnienie" (prawomocne, sama sentencja)
    BEZ_UZASADNIENIA = PRAWOMOCNE[:PRAWOMOCNE.index('<td class="info-list-label-uzasadnienie">')] + \
        '<td class="info-list-label-uzasadnienie"><div class="lista-label">Sentencja</div>' \
        '<span class="info-list-value-uzasadnienie"><P>NSA oddala skargę kasacyjną.</P></span></td>'

    def _kod(self, oczekiwany, argv, **kw):
        kod, out, err = _uruchom_main(argv, **kw)
        self.assertEqual(kod, oczekiwany, f"{argv}: stderr={err!r}")
        if oczekiwany != 0:
            self.assertEqual(out, "", f"{argv}: przy kodzie {kod} stdout musi być pusty")
            self.assertTrue(err.strip(), f"{argv}: komunikat musi trafić na stderr")
        return out, err

    # ── 0: jest wynik ──
    def test_wynik_to_0(self):
        for argv, strona in ((["szukaj", "RODO"], self.WYNIKI), (["szukaj", "RODO", "--json"], self.WYNIKI),
                             (["sygnatura", "II", "FSK", "2870/18"], self.WYNIKI),
                             (["--json", "sygnatura", "II FSK 2870/18"], self.WYNIKI),
                             (["orzeczenie", "8889489BE0"], self.PRAWOMOCNE),
                             (["orzeczenie", "8889489BE0", "--json"], self.PRAWOMOCNE),
                             (["orzeczenie", "8889489BE0", "--fragment", "tekst uzasadnienia"], self.PRAWOMOCNE),
                             (["orzeczenie", "8889489BE0"], self.BEZ_UZASADNIENIA)):
            with self.subTest(argv=argv):
                out, _ = self._kod(0, argv, fetch=strona)
                self.assertTrue(out.strip())
        out, _ = self._kod(0, ["sygnatura", "II FSK 2870/18", "--json"], fetch=self.WYNIKI)
        self.assertEqual(json.loads(out)["wyniki"][0]["doc_id"], "8889489BE0")

    # ── 1: zweryfikowany brak ──
    def test_zero_szukaj_i_sygnatura_to_1_takze_z_json(self):
        for argv in (["szukaj", "zzz-nie-ma"], ["szukaj", "zzz-nie-ma", "--json"],
                     ["--json", "szukaj", "--sad", "NSA", "--od", "2025-01-01"],
                     ["szukaj", "zzz-nie-ma", "--strona", "2"],
                     ["sygnatura", "II", "FSK", "99999/18"], ["sygnatura", "II FSK 99999/18", "--json"],
                     ["sygnatura", "II FSK 99999/18", "--strict"]):
            with self.subTest(argv=argv):
                _, err = self._kod(1, argv, fetch=self.ZERO)
                self.assertRegex(err, r"Brak wyników \(zweryfikowane zero\)|Nie znaleziono orzeczenia o sygnaturze")

    def test_brak_frazy_w_uzasadnieniu_to_1(self):
        _, err = self._kod(1, ["orzeczenie", "109C7D1883", "--fragment", "zzz-nie-ma"], fetch=self.NIEPRAWOMOCNE)
        self.assertIn("Nie znaleziono frazy 'zzz-nie-ma' w uzasadnieniu", err)

    def test_json_z_fragmentem_zwraca_pelny_json_jak_saos(self):
        # --json ignoruje --fragment (tak samo w saos.py): pełny zrzut, kod 0
        out, _ = self._kod(0, ["orzeczenie", "8889489BE0", "--json", "--fragment", "zzz-nie-ma"],
                           fetch=self.PRAWOMOCNE)
        self.assertIn("uzasadnienie", json.loads(out))

    def test_zero_przy_niezweryfikowanym_tls_to_1_z_adnotacja_a_strict_2(self):
        def strona_bez_tls(path, data=None):
            cbosa._transport_tls_verified = False
            return self.ZERO
        _, err = self._kod(1, ["szukaj", "zzz-nie-ma"], fetch=strona_bez_tls)
        self.assertIn("transport TLS nie został zweryfikowany", err)
        _, err = self._kod(2, ["szukaj", "zzz-nie-ma", "--strict"], fetch=strona_bez_tls)
        self.assertIn("tryb strict odrzuca wynik pobrany bez weryfikacji certyfikatu TLS", err)

    # ── 2: błędy wejścia ──
    def test_zle_argumenty_to_2(self):
        for argv, fraza in ((["szukaj", "--sad", "kosmos"], "Nieznany sąd"),
                            (["szukaj", "--rodzaj", "apelacja"], "Nieznany rodzaj"),
                            (["szukaj", "--od", "2024-13-01"], "Nieprawidłowa data"),
                            (["szukaj", "--od", "1.1.24"], "Nieprawidłowa data"),
                            (["szukaj"], "Podaj kryterium"),
                            (["orzeczenie", "nie-hex!"], "Nieprawidłowy doc_id")):
            with self.subTest(argv=argv):
                _, err = self._kod(2, argv, fetch=self.WYNIKI)
                self.assertIn(fraza, err)

    def test_argparse_to_2_a_version_0(self):
        self._kod(2, ["szukaj", "x", "--strona", "dwa"])
        self._kod(2, ["nieznana-komenda"])
        out, _ = self._kod(0, ["--version"])
        self.assertIn(cbosa.__version__, out)

    # ── 2: strona CBOSA, która nie potwierdza braku ──
    def test_odrzucone_zapytanie_to_2(self):
        for argv in (["szukaj", "x"], ["sygnatura", "II FSK 1/18"]):
            with self.subTest(argv=argv):
                _, err = self._kod(2, argv, fetch=self.ZLA_DATA)
                self.assertIn("CBOSA odrzuciło zapytanie", err)

    def test_blad_przy_szukaniu_i_strona_bez_licznika_to_2(self):
        blad = '<html><body><div class="warning">Błąd przy szukaniu orzeczeń</div></body></html>'
        for argv in (["szukaj", "x"], ["sygnatura", "II FSK 1/18"], ["szukaj", "x", "--strona", "2"]):
            with self.subTest(argv=argv):
                _, err = self._kod(2, argv, fetch=blad)
                self.assertIn("ponów to samo zapytanie", err)
                self.assertIn("To NIE jest brak wyników", err)
                _, err = self._kod(2, argv, fetch="<html><body>Service unavailable</body></html>")
                self.assertIn("bez licznika i listy wyników", err)

    def test_licznik_bez_pozycji_to_2(self):
        # --strona za końcem wyników: dalsza strona pusta albo z „Nie znaleziono” — licznik z pierwszej
        for dalsza in (self.LICZNIK_BEZ_POZYCJI, self.ZERO):
            with self.subTest(dalsza=dalsza[:40]):
                _, err = self._kod(2, ["szukaj", "RODO", "--strona", "500"], fetch=[self.WYNIKI, dalsza])
                self.assertIn("NIE jest zweryfikowany brak", err)
                self.assertIn("1878", err)
        _, err = self._kod(2, ["szukaj", "RODO"], fetch=self.LICZNIK_BEZ_POZYCJI)
        self.assertIn("NIE jest zweryfikowany brak", err)
        _, err = self._kod(2, ["sygnatura", "II FSK 1/18"], fetch=self.LICZNIK_BEZ_POZYCJI)
        self.assertIn("NIE jest zweryfikowany brak", err)

    def test_numer_decyzji_organu_to_2_nie_zweryfikowane_zero(self):
        for argv in (["szukaj", "DKN.5131.1.2025"], ["szukaj", "kara DKN.5131.1.2025", "--json"],
                     ["sygnatura", "ZSPR.421.2.2019"]):
            with self.subTest(argv=argv):
                _, err = self._kod(2, argv, fetch=self.ZERO)
                self.assertIn("NIE dowodzi braku wyroku", err)

    def test_orzeczenie_bledy_to_2(self):
        _, err = self._kod(2, ["orzeczenie", "DEADBEEF"], fetch="<html><body>Błąd</body></html>")
        self.assertIn("nie udało się rozpoznać strony orzeczenia", err)
        _, err = self._kod(2, ["orzeczenie", "8889489BE0", "--fragment", "skarga"], fetch=self.BEZ_UZASADNIENIA)
        self.assertIn("To NIE jest brak frazy", err)

    def test_strict_to_2(self):
        for argv, strona, fraza in ((["orzeczenie", "109C7D1883", "--strict"], self.NIEPRAWOMOCNE, "nieprawomocne"),
                                    (["orzeczenie", "109C7D1883", "--strict", "--json"], self.NIEPRAWOMOCNE, "nieprawomocne"),
                                    (["orzeczenie", "1A8B8B8130", "--strict"], self.PUSTE_POLE, "nie podaje prawomocności")):
            with self.subTest(argv=argv):
                _, err = self._kod(2, argv, fetch=strona)
                self.assertIn(fraza, err)

        def bez_tls(path, data=None):
            cbosa._transport_tls_verified = False
            return self.WYNIKI
        for argv in (["szukaj", "RODO", "--strict"], ["sygnatura", "II FSK 2870/18", "--strict", "--json"]):
            with self.subTest(argv=argv):
                _, err = self._kod(2, argv, fetch=bez_tls)
                self.assertIn("bez weryfikacji certyfikatu TLS", err)

    def test_nieprzewidziany_wyjatek_to_2(self):
        _, err = self._kod(2, ["szukaj", "RODO"], fetch=KeyError("opis"))
        self.assertIn("nieoczekiwany błąd helpera cbosa.py (KeyError('opis'))", err)
        self.assertIn("To NIE jest brak wyników", err)

    # ── 2: transport — prawdziwy _fetch, każda diagnoza _blad_transportu ──
    def test_bledy_transportu_to_2(self):
        przypadki = [
            (urllib.error.URLError(OSError("Tunnel connection failed: 403 Forbidden")), "blokada środowiska"),
            (urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided")), "brak sieci"),
            (http.client.RemoteDisconnected("Remote end closed connection without response"), "awaria po stronie serwera"),
            (urllib.error.URLError(socket.timeout("timed out")), "przekroczony czas oczekiwania"),
            (urllib.error.URLError(ValueError("coś innego")), "błąd sieci"),
            (urllib.error.HTTPError(cbosa.BASE + "/cbo/search", 503, "Service Unavailable", {}, None), "HTTP 503"),
            (urllib.error.HTTPError(cbosa.BASE + "/cbo/search", 403, "Forbidden", {}, None), "HTTP 403"),
        ]
        for blad, fraza in przypadki:
            for argv in (["szukaj", "RODO"], ["sygnatura", "II FSK 2870/18", "--json"], ["orzeczenie", "8889489BE0"]):
                with self.subTest(blad=repr(blad), argv=argv):
                    _, err = self._kod(2, argv, opener_blad=blad)
                    self.assertIn(fraza, err)
                    self.assertIn("To NIE jest brak wyników", err)

    def test_nieistniejacy_doc_id_to_2(self):
        gone = urllib.error.HTTPError(cbosa.BASE + "/doc/DEADBEEF", 410, "Gone", {}, None)
        _, err = self._kod(2, ["orzeczenie", "DEADBEEF"], opener_blad=gone)
        self.assertIn("nie ma orzeczenia o id 'DEADBEEF'", err)
        self.assertNotIn("ponownie", err)

    def test_blad_certyfikatu_bez_zgody_to_2(self):
        blad = urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed"))
        bez_zgody = {k: v for k, v in os.environ.items() if k != "CBOSA_INSECURE_TLS"}
        _, err = self._kod(2, ["szukaj", "RODO"], opener_blad=blad, env=bez_zgody)
        self.assertIn("CBOSA_INSECURE_TLS=1", err)


def _lista(total, opisy):
    """Strona wyników CBOSA w kształcie TestWyniki.HTML: licznik + pozycje (doc_id, opis)."""
    wiersze = "".join(
        f'<tr class="niezaznaczona"><td class="info-list-value " style="font-size: 12pt; border: none;">'
        f'<a href="/doc/{doc}"  >{opis}</a></td></tr>'
        f'<tr class="niezaznaczona"><td class="info-list-value " style="font-size: 10pt; border: none;">'
        f'Oddalono skargę...</td></tr>' for doc, opis in opisy)
    return (f'<table class="top-linki"><tr><td>Znaleziono {total} orzeczeń, Str. 1 z {-(-total // 10)}</td></tr>'
            f'</table><table class="info-list">{wiersze}</table>')


class TestKolizjeSygnatur(unittest.TestCase):
    """Audyt 13.11.2026 (raport, „signature collisions”): CBOSA dopasowuje pole sygnatury po członach —
    `sygnatura "SA/Wa 1/20"` dało na żywo 8 różnych spraw z wydziałów I–VIII WSA w Warszawie, a
    „II SA/Wa 2559/19” i „OSK 150/04” — po dwa orzeczenia tej samej sprawy. Silnik pokazywał
    wszystkie, ale wskazywał pierwsze jako „Pełna treść” bez słowa, że to różne sprawy."""

    OSIEM = _lista(8, [("216497BE0A", "VII SA/Wa 1/20 - Wyrok WSA w Warszawie z 2020-10-06"),
                       ("35CDBFABDE", "II SA/Wa 1/20 - Postanowienie WSA w Warszawie z 2020-10-01"),
                       ("809FA03771", "V SA/Wa 1/20 - Wyrok WSA w Warszawie z 2020-02-05")])
    DWA = _lista(2, [("2F881CED73", "II SA/Wa 2559/19 - Wyrok WSA w Warszawie z 2020-09-03"),
                     ("6E19266905", "II SA/Wa 2559/19 - Postanowienie WSA w Warszawie z 2020-02-13")])
    JEDEN = _lista(1, [("30EDD316DA", "II SA/Wa 1030/19 - Wyrok WSA w Warszawie z 2019-12-11")])
    DUZO = _lista(37, [(f"ABCDEF{i:04d}", f"I OSK {i}/20 - Wyrok NSA z 2021-01-01") for i in range(1, 11)])

    def test_rozne_sprawy_ostrzezenie_i_bez_wskazania_pierwszej(self):
        kod, out, _ = _uruchom_main(["sygnatura", "SA/Wa", "1/20"], fetch=self.OSIEM)
        self.assertEqual(kod, 0)
        self.assertIn("trafienia mają różne sygnatury (3), czyli dotyczą różnych spraw: VII SA/Wa 1/20, "
                      "II SA/Wa 1/20, V SA/Wa 1/20", out)
        self.assertIn("pokazano 3 z 8 trafień", out)
        self.assertNotIn("Pełna treść: orzeczenie 216497BE0A", out)
        self.assertIn("Pełna treść: orzeczenie <doc_id> — wybierz z listy", out)

    def test_ta_sama_sygnatura_kilka_orzeczen(self):
        kod, out, _ = _uruchom_main(["sygnatura", "II SA/Wa 2559/19"], fetch=self.DWA)
        self.assertEqual(kod, 0)
        self.assertIn("ma w CBOSA kilka orzeczeń (2), np. wyrok i postanowienie", out)
        self.assertNotIn("różne sygnatury", out)
        self.assertIn("[6E19266905]  II SA/Wa 2559/19 - Postanowienie", out)  # oba widoczne

    def test_kilka_orzeczen_liczy_wszystkie_trafienia(self):
        lista = _lista(12, [(f"ABCDEF{i:04d}", "II SA/Wa 1/20 - Wyrok WSA w Warszawie z 2021-01-01") for i in range(10)])
        for sygn, ile in (("II SA/Wa 1/20", "12"), ("SA/Wa 1/20", "co najmniej 10")):  # przy niepełnej reszta może być inna
            _, out, _ = _uruchom_main(["sygnatura", sygn], fetch=lista)
            self.assertIn(f"kilka orzeczeń ({ile})", out)
            self.assertIn("pokazano 10 z 12 trafień", out)

    def test_jedno_trafienie_bez_uwag(self):
        kod, out, _ = _uruchom_main(["sygnatura", "ii  sa/wa 1030/19"], fetch=self.JEDEN)  # wielkość liter, spacje
        self.assertEqual(kod, 0)
        self.assertNotIn("UWAGA", out)
        self.assertIn("Pełna treść: orzeczenie 30EDD316DA", out)

    def test_ponad_dziesiec_trafien_podaje_kolejna_strone(self):
        kod, out, _ = _uruchom_main(["sygnatura", "OSK"], fetch=self.DUZO)
        self.assertEqual(kod, 0)
        self.assertIn('pokazano 10 z 37 trafień (pierwsza strona wyników CBOSA). Kolejne: szukaj --sygnatura "OSK" --strona 2', out)

    def test_fragment_sygnatury_z_jednym_trafieniem_nie_udaje_roznych_spraw(self):
        jedno = _lista(1, [("8889489BE0", "II FSK 2870/18 - Wyrok NSA z 2021-02-10")])
        kod, out, _ = _uruchom_main(["sygnatura", "FSK 2870/18"], fetch=jedno)
        self.assertEqual(kod, 0)
        self.assertNotIn("różne sygnatury", out)
        self.assertIn("CBOSA dopasowała zapytanie 'FSK 2870/18' do sygnatury 'II FSK 2870/18'", out)
        self.assertIn("Pełna treść: orzeczenie 8889489BE0", out)

    def test_json_uwagi_na_stderr_stdout_czysty(self):
        kod, out, err = _uruchom_main(["sygnatura", "SA/Wa 1/20", "--json"], fetch=self.OSIEM)
        self.assertEqual(kod, 0)
        self.assertEqual(len(json.loads(out)["wyniki"]), 3)
        self.assertIn("różne sygnatury", err)


class TestPrawomocnyWyrokWsaZWyrokiemNsa(unittest.TestCase):
    """Audyt 13.11.2026: II SA/Wa 1341/22 ma w CBOSA „orzeczenie prawomocne”, choć NSA (III OSK 3311/23)
    uchylił ten wyrok i decyzję; II SA/Wa 2559/19 i II SA/Wa 863/23 w tej samej sytuacji są
    „nieprawomocne”. Wyrok WSA z powiązanym wyrokiem NSA dostaje więc uwagę także przy „prawomocne”."""

    WSA = TestPrawomocnosc._html("2022-10-28", "orzeczenie prawomocne",
                                 sygnatura="II SA/Wa 1341/22 - Wyrok WSA w Warszawie z 2022-10-28")

    def test_tekst_i_json_maja_uwage(self):
        kod, out, _ = _uruchom_main(["orzeczenie", "AE3EE2C6FD"], fetch=self.WSA)
        self.assertEqual(kod, 0)
        self.assertTrue(out.startswith("Pokrycie: CBOSA — strona orzeczenia w sieci\nUWAGA: CBOSA wiąże z orzeczeniem II SA/Wa 1341/22 wyrok NSA "
                                       "(II FSK 2870/18 - Wyrok NSA z 2021-02-10 → orzeczenie 8889489BE0)"))
        self.assertIn("NIE wyklucza, że NSA je uchylił", out)
        self.assertIn("Prawomocność: prawomocne (oznaczenie CBOSA „orzeczenie prawomocne”) — zob. UWAGA wyżej", out)
        kod, out, _ = _uruchom_main(["orzeczenie", "AE3EE2C6FD", "--json"], fetch=self.WSA)
        d = json.loads(out)
        self.assertIs(d["prawomocne"], True)
        self.assertIn("NIE wyklucza", d["uwaga"])

    def test_strict_nadal_przepuszcza(self):
        # --strict blokuje tylko „nieprawomocne” i brak oznaczenia; tę uwagę opisuje SKILL.md
        kod, out, _ = _uruchom_main(["orzeczenie", "AE3EE2C6FD", "--strict"], fetch=self.WSA)
        self.assertEqual(kod, 0)
        self.assertIn("Tryb --strict tego nie sprawdza", out)

    def test_bez_uwagi_dla_nsa_oz_sprzed_2004(self):
        # „SA/Sz 833/03” to sygnatura NSA oz. w Szczecinie (sprzed reformy), nie WSA
        nsa_oz = TestPrawomocnosc._html("2003-12-17", "orzeczenie prawomocne",
                                        sygnatura="SA/Sz 833/03 - Wyrok NSA oz. w Szczecinie z 2003-12-17")
        _, out, _ = _uruchom_main(["orzeczenie", "2D8D134608"], fetch=nsa_oz)
        self.assertNotIn("UWAGA", out)

    def test_bez_uwagi_dla_nsa_i_wsa_bez_wyroku_nsa(self):
        _, out, _ = _uruchom_main(["orzeczenie", "8889489BE0"], fetch=TestPrawomocnosc.PRAWOMOCNE)
        self.assertNotIn("UWAGA", out)  # sam wyrok NSA
        bez = TestPrawomocnosc._html("2022-10-28", "orzeczenie prawomocne", powiazane=False,
                                     sygnatura="II SA/Wa 1341/22 - Wyrok WSA w Warszawie z 2022-10-28")
        _, out, _ = _uruchom_main(["orzeczenie", "AE3EE2C6FD"], fetch=bez)
        self.assertNotIn("UWAGA", out)


# ── Lokalna kopia bazy NSA ───────────────────────────────────────────────────────────────
WSA_LU, WSA_WA = "Wojewódzki Sąd Administracyjny w Lublinie", "Wojewódzki Sąd Administracyjny w Warszawie"
NSA = "Naczelny Sąd Administracyjny"
NAZWA_ARCHIWUM = "2026-12-23_pełna_baza.tgz"


def _sprawa(sprawa, sygnatura, sad=WSA_WA, **pola):
    return {"sprawa": sprawa, "sygnatura": sygnatura, "sad": sad, "data_wplywu": "2018-02-02",
            "symbole": "6110 Podatek od towarów i usług", "przedmioty": "", "rodzaj_organu": "Inne",
            "sygn_powiazane": "", **pola}


def _orzecz(numer, data="2018-04-24", sad=WSA_WA, rodzaj="Wyrok", sentencja="Oddala skargę.", tezy="",
            uzasadnienie="", odrebne="", **pola):
    return {"id": "orzeczenie:" + numer,
            "sections": {"sentencja": sentencja, "tezy": tezy, "uzasadnienie": uzasadnienie, "odrebne": odrebne},
            "metadata": {"numer": numer, "sprawa": numer.split("-")[0], "data_orzeczenia": data,
                         "rodzaj_orzeczenia": rodzaj, "sad": sad,
                         "sedziowie": "Ewa Ibrom /sprawozdawca/~Robert Hałabis", "tresc_wyniku": "Oddalono skargę",
                         "posiedzenie": "Rozprawa", "konczace": "T", "hasla": "Prawo miejscowe", "przepisy": "",
                         "opublikowane": "N", "publikacje": "", "glosy": "", "section_count": 4,
                         "paragraph_separator": "~", **pola}}


PRZEPISY = ("Dz.U. 2017 nr 0 poz 1875^art. 18 ust. 2 pkt 15^Ustawa z dnia 8 marca 1990 r. o samorządzie gminnym^^Z~"
            "Dz.U. 2018 nr 0 poz 1302^art. 147 par. 1^Ustawa z dnia 30 sierpnia 2002 r.  Prawo o postępowaniu przed "
            "sądami administracyjnymi^2018-07-05^Z")
PACZKI = {
    "data-00000002.jsonl.gz": [
        _sprawa("lu1", "III SA/Lu 76/18", WSA_LU, symbole="602  ceny~6391 Skargi na uchwały rady gminy",
                rodzaj_organu="Rada Gminy", sygn_powiazane="II FSK 5/19~I OZ 9/19"),
        _sprawa("wa1", "I SA/Wa 1/20", data_wplywu=None, sad=None),
        _sprawa("wa2", "II SA/Wa 1/20"), _sprawa("wa8", "VIII  SA/Wa 1/20"), _sprawa("wa9", "II SA/Wa 11/20")],
    "data-00000001.jsonl.gz": [  # paczka mieszana: orzeczenia i sprawa
        _orzecz("lu1-1", sad=WSA_LU, przepisy=PRZEPISY, sentencja="Stwierdza nieważność uchwały.",
                tezy="Opłata targowa ma podstawę ustawową.", publikacje="ONSAiWSA 2020 r., Nr 4, poz.46",
                uzasadnienie="III SA/Lu 76/18~UZASADNIENIE~Interpretacji  indywidualnej nie wydano.~Art. 14b § 1 "
                             "stosuje się wprost."),
        _sprawa("nsa5", "II FSK 5/19", NSA, symbole="6391 Skargi na uchwały", rodzaj_organu="Dyrektor Izby Skarbowej"),
        _orzecz("nsa5-1", "2021-02-10", NSA, sentencja="Uchyla zaskarżony wyrok.", hasla="Podatek akcyzowy",
                uzasadnienie="Interpretacja była indywidualna, a skarga zasadna.", sedziowie="Anna Robotowska")],
    "data-00000003.jsonl.gz": [
        _orzecz("wa1-1", "2020-05-05", uzasadnienie="Opłata targowa."),
        _orzecz("wa2-1", "2020-05-05", rodzaj="Postanowienie", odrebne="Zdanie odrębne sędziego.", konczace="N"),
        _orzecz("wa8-1", "2020-06-01", przepisy="Dz.U. 2004 nr 54 poz 535^art. 86 ust. 1^Ustawa z dnia 11 marca 2004 r. o "
                                                "podatku od towarów i usług^2004-04-05^Z"),
        _orzecz("sierota9", "2019-01-01", rodzaj="Uchwała Składu Siedmiu Sędziów ", sad="NSA oz. w Łodzi", uzasadnienie=None, tezy=None,
                hasla=None, przepisy=None, posiedzenie=None)],
}


def _gz(rekordy):
    return gzip.compress("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rekordy).encode("utf-8"))


def _archiwum(paczki=None, dodatkowe=(), data="2026-12-23"):
    """Bajty tar.gz o układzie archiwum NSA (katalog `data`; None = bez katalogu z datą). `dodatkowe`: [(TarInfo, bajty)]."""
    katalog_daty = "./" + (data or "baza")
    bufor = io.BytesIO()
    with tarfile.open(fileobj=bufor, mode="w:gz", format=tarfile.USTAR_FORMAT) as t:
        for katalog in (katalog_daty, katalog_daty + "/00000000"):
            ti = tarfile.TarInfo(katalog)
            ti.type = tarfile.DIRTYPE
            t.addfile(ti)
        for nazwa, tresc in (PACZKI if paczki is None else paczki).items():
            dane = tresc if isinstance(tresc, bytes) else _gz(tresc)
            ti = tarfile.TarInfo(katalog_daty + "/00000000/" + nazwa)
            ti.size = len(dane)
            t.addfile(ti, io.BytesIO(dane))
        for ti, dane in dodatkowe:
            ti.size = len(dane)
            t.addfile(ti, io.BytesIO(dane))
    return bufor.getvalue()


class _Pamiec(io.BytesIO):
    """Źródło archiwum z pamięci: read(n) + pozycja/rozmiar."""

    def __init__(self, dane):
        super().__init__(dane)
        self.rozmiar = len(dane)

    @property
    def pozycja(self):
        return self.tell()


class _TestBazy(unittest.TestCase):
    """Katalog tymczasowy zamiast domowego; próg wolnego miejsca wyłączony; „dziś” = 2026-12-27 (kopia ma 4 dni)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.katalog = tmp.name
        self.dane = os.path.join(tmp.name, "dane")
        self.gotowa = os.path.join(self.dane, "baza", "baza.sqlite")
        self.robocza = os.path.join(self.dane, "baza", "baza.robocza.sqlite")
        for latka in (mock.patch.dict(os.environ, {"CBOSA_DANE": self.dane}),
                      mock.patch.object(cbosa, "MIN_WOLNE_BAJTY", 0), self._dzis(27)):
            latka.start()
            self.addCleanup(latka.stop)
        os.environ.pop("CBOSA_BAZA", None)

    @staticmethod
    def _dzis(dzien, miesiac=12, rok=2026):
        return mock.patch.object(cbosa, "_dzis", return_value=datetime.date(rok, miesiac, dzien))

    def _plik(self, dane, nazwa=NAZWA_ARCHIWUM):
        sciezka = os.path.join(self.katalog, nazwa)
        with open(sciezka, "wb") as f:
            f.write(dane)
        return sciezka

    def _zbuduj(self, dane=None, nazwa=NAZWA_ARCHIWUM):
        return _uruchom_main(["baza", "zbuduj", "--plik", self._plik(_archiwum() if dane is None else dane, nazwa)])

    def _con(self):
        con = cbosa.baza_otworz()
        self.assertIsNotNone(con)
        self.addCleanup(con.close)
        return con

    def _nie_powstala(self, dane, fragment):
        kod, out, err = self._zbuduj(dane)
        self.assertEqual((kod, out), (2, ""), err)
        self.assertIn(fragment, err)
        self.assertIsNone(cbosa.baza_otworz())
        self.assertFalse(os.path.exists(self.gotowa))


class TestArchiwumNsa(_TestBazy):
    def _czytaj(self, dane):
        pominiete = []
        return dict(cbosa._wpisy_archiwum(_Pamiec(dane), pominiete)), pominiete

    def test_paczki_bez_katalogow(self):
        wpisy, pominiete = self._czytaj(_archiwum())
        self.assertEqual([n.rsplit("/", 1)[-1] for n in wpisy], list(PACZKI))
        self.assertEqual(pominiete, [])
        sprawy = gzip.decompress(wpisy["2026-12-23/00000000/data-00000002.jsonl.gz"]).splitlines()
        self.assertEqual([json.loads(w) for w in sprawy], PACZKI["data-00000002.jsonl.gz"])

    def test_obce_wpisy_pominiete_i_zgloszone(self):
        dowiazanie = tarfile.TarInfo("./data-1.jsonl.gz")
        dowiazanie.type, dowiazanie.linkname = tarfile.SYMTYPE, "/etc/passwd"
        wpisy, pominiete = self._czytaj(_archiwum(dodatkowe=[
            (tarfile.TarInfo("../../ucieczka.txt"), b"x" * 700), (dowiazanie, b"")]))
        self.assertEqual(len(wpisy), len(PACZKI))
        self.assertEqual(pominiete, ["../../ucieczka.txt", "data-1.jsonl.gz"])

    def test_dluga_nazwa_pax_i_gnu(self):
        dlugi = "k" * 150 + "/data-7.jsonl.gz"
        for format_ in (tarfile.PAX_FORMAT, tarfile.GNU_FORMAT):
            bufor = io.BytesIO()
            with tarfile.open(fileobj=bufor, mode="w:gz", format=format_) as t:
                ti = tarfile.TarInfo(dlugi)
                ti.size = 3
                t.addfile(ti, io.BytesIO(b"abc"))
            self.assertEqual(self._czytaj(bufor.getvalue()), ({dlugi: b"abc"}, []))

    def test_za_duzy_wpis(self):
        with mock.patch.object(cbosa, "MAX_WPIS", 10):
            self._nie_powstala(None, "za duża")

    def test_za_duza_paczka_po_dekompresji(self):
        with mock.patch.object(cbosa, "MAX_PACZKA", 100):
            self._nie_powstala(None, "po dekompresji przekracza")

    def test_bledny_json_i_nieznany_rekord(self):
        self._nie_powstala(_archiwum({**PACZKI, "data-9.jsonl.gz": gzip.compress(b'{"id": \n')}), "błędny JSON")
        self._nie_powstala(_archiwum({**PACZKI, "data-9.jsonl.gz": [{"cos": 1}]}), "nieznany rodzaj rekordu")

    def test_nieczytelna_paczka(self):
        dobra = _gz(PACZKI["data-00000003.jsonl.gz"])
        for zla in (b"to nie gzip", dobra[:-20], dobra[:-8] + b"\0" * 8):
            self._nie_powstala(_archiwum({**PACZKI, "data-9.jsonl.gz": zla}), "data-9.jsonl.gz")

    def test_uciety_strumien(self):
        dane = _archiwum()
        for ile in (len(dane) // 2, len(dane) - 9, len(dane) - 4):
            self._nie_powstala(dane[:ile], "ucięte")

    def test_brak_znacznika_konca_tar(self):
        tar = gzip.decompress(_archiwum()).rstrip(b"\0")
        tar += b"\0" * (-len(tar) % 512)  # poprawny gzip, ale tar urwany na granicy wpisu
        self._nie_powstala(gzip.compress(tar), "znacznika końca tar")

    def test_zla_suma_gzip_i_dane_po_koncu(self):
        dane = _archiwum()
        self._nie_powstala(dane[:-8] + b"\1\2\3\4" + dane[-4:], "uszkodzone")
        self._nie_powstala(gzip.compress(gzip.decompress(dane) + b"reszta"), "dodatkowe dane")

    def test_archiwum_bez_orzeczen(self):
        self._nie_powstala(_archiwum({"data-1.jsonl.gz": [_sprawa("a", "I OSK 1/20")]}), "żadnego orzeczenia")

    def test_powtorzony_numer(self):
        self._nie_powstala(_archiwum({**PACZKI, "data-9.jsonl.gz": [_orzecz("wa1-1")]}), "więcej niż raz")


class TestBudowaBazy(_TestBazy):
    def test_budowa_i_stan(self):
        kod, out, err = self._zbuduj()
        self.assertEqual(kod, 0, err)
        self.assertIn("gotowa, stan na 2026-12-23", out)
        self.assertFalse(os.path.exists(self.robocza))
        kod, out, _ = _uruchom_main(["baza", "stan", "--json"])
        d = json.loads(out)
        self.assertEqual((kod, d["stan"], d["budowa"]), (0, "gotowa", None))
        self.assertEqual((d["paczek"], d["spraw"], d["orzeczen"], d["sieroty"]), (3, 6, 6, 1))
        self.assertEqual(d["sprawy_bez_orzeczen"], 1)
        self.assertIn("Spraw bez ani jednego orzeczenia: 1 — plik NSA zwykle pomija ich orzeczenia (w próbie 48 takich spraw CBOSA miała orzeczenie w 47); szukaj ich w CBOSA.", _uruchom_main(["baza", "stan"])[1])
        self.assertEqual((d["plik"], d["zrodlo"], d["data_stanu"], d["kompletna"], d["schemat"]),
                         (NAZWA_ARCHIWUM, "plik lokalny", "2026-12-23", 1, 1))
        self.assertTrue(os.path.samefile(d["sciezka"], self.gotowa))
        self.assertIsInstance(d["wiek_dni"], int)
        self.assertGreater(d["rozmiar_pliku"], 0)

    POWIAZANIA = [("I OZ 9/19", "lu1"), ("II FSK 5/19", "lu1")]

    def _powiazania(self):
        return self._con().execute("SELECT cel, sprawa FROM powiazania ORDER BY cel, sprawa").fetchall()

    def test_tabela_powiazan(self):
        self._zbuduj()
        self.assertEqual(self._powiazania(), self.POWIAZANIA)
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [
            _sprawa("a", "I OSK 1/20", sygn_powiazane="ii  sa/wa 1/19~II SA/Wa 1/19~ ~"), _sprawa("b", "I OSK 2/20", sygn_powiazane="~"),
            _sprawa("c", "I OSK 3/20", sygn_powiazane="II SA/Wa 1/19"), _sprawa("d", "I OSK 4/20", sygn_powiazane=None),
            _orzecz("a-1")]}), "2027-01-03_pełna_baza.tgz")
        self.assertEqual(self._powiazania(), [("II SA/WA 1/19", "a"), ("II SA/WA 1/19", "c")])
        plan = self._con().execute("EXPLAIN QUERY PLAN SELECT sprawa FROM powiazania WHERE cel = 'x'").fetchall()
        self.assertIn("ix_powiazania", plan[0][3])

    def test_tabela_powiazan_po_wznowieniu(self):
        """Przerwanie w trakcie wypełniania tabeli i tuż po nim: ponowne wykonanie kroku nie dubluje wierszy."""
        plik = self._plik(_archiwum())
        prawdziwa, licznik = cbosa._norm_sygn, []

        def w_trakcie(s):
            if s == "I OZ 9/19":
                licznik.append(s)
                raise KeyboardInterrupt
            return prawdziwa(s)
        for latka in (mock.patch.object(cbosa, "_norm_sygn", side_effect=w_trakcie),
                      mock.patch.object(cbosa, "_sprawdz_spojnosc", side_effect=KeyboardInterrupt)):
            with latka:
                self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 2)
            self.assertIsNone(cbosa.baza_otworz())
        self.assertEqual(len(licznik), 1)
        self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 0)
        self.assertEqual(self._powiazania(), self.POWIAZANIA)

    def test_tylko_paczki_z_orzeczeniami_maja_bloki(self):
        self._zbuduj()
        self.assertEqual({w[0].rsplit("/", 1)[-1] for w in self._con().execute("SELECT nazwa FROM paczki")},
                         {"data-00000001.jsonl.gz", "data-00000003.jsonl.gz"})

    def test_polaczenie_tylko_do_odczytu(self):
        self._zbuduj()
        with self.assertRaises(sqlite3.OperationalError):
            self._con().execute("DELETE FROM orzeczenia")

    def test_nieudana_budowa_zostawia_gotowa_kopie(self):
        self._zbuduj()
        kod, out, _ = self._zbuduj(_archiwum()[:-50], "2027-01-01_pełna_baza.tgz")
        self.assertEqual((kod, out), (2, ""))
        self.assertEqual(cbosa.baza_stan(self._con())["data_stanu"], "2026-12-23")

    def test_niekompletna_albo_inny_schemat_nie_jest_uzywana(self):
        self.assertIsNone(cbosa.baza_otworz())
        self._zbuduj()
        for klucz, wartosc in (("kompletna", "0"), ("schemat", "99")):
            with contextlib.closing(sqlite3.connect(self.gotowa)) as con:
                stare = con.execute("SELECT wartosc FROM stan WHERE klucz=?", (klucz,)).fetchone()[0]
                con.execute("UPDATE stan SET wartosc=? WHERE klucz=?", (wartosc, klucz))
                con.commit()
                self.assertIsNone(cbosa.baza_otworz())
                con.execute("UPDATE stan SET wartosc=? WHERE klucz=?", (stare, klucz))
                con.commit()
        with open(self.gotowa, "wb") as f:
            f.write(b"to nie jest SQLite" * 100)
        self.assertIsNone(cbosa.baza_otworz())
        self.assertIn("nieczytelna", _uruchom_main(["baza", "stan"])[1])

    def _przerwij(self, plik, wyjatek=KeyboardInterrupt, po=2):
        """Budowa przerwana po zapisaniu `po` paczek (każda w osobnej transakcji)."""
        prawdziwa, licznik = cbosa._zapisz_paczke, []

        def zapisz(*a):
            if len(licznik) == po:
                raise wyjatek
            licznik.append(1)
            return prawdziwa(*a)
        with mock.patch.object(cbosa, "_zapisz_paczke", side_effect=zapisz), \
                mock.patch.object(cbosa, "PACZEK_W_TRANSAKCJI", 0):
            return _uruchom_main(["baza", "zbuduj", "--plik", plik])

    def test_wznowienie_bez_duplikatow(self):
        plik = self._plik(_archiwum())
        kod, out, err = self._przerwij(plik)
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("Budowa przerwana", err)
        self.assertIsNone(cbosa.baza_otworz())
        self.assertTrue(os.path.exists(self.robocza))
        kod, out, _ = _uruchom_main(["baza", "stan"])
        self.assertIn("przerwana", out)
        self.assertIn("nie służy do zapytań", out)
        wczytywane = []
        prawdziwa = cbosa._zapisz_paczke
        with mock.patch.object(cbosa, "_zapisz_paczke",
                               side_effect=lambda *a: wczytywane.append(a[1]) or prawdziwa(*a)):
            kod, _, err = _uruchom_main(["baza", "zbuduj", "--plik", plik])
        self.assertEqual(kod, 0, err)
        self.assertIn("Wznawiam", err)
        self.assertEqual(len(wczytywane), 1)
        stan = cbosa.baza_stan(self._con())
        self.assertEqual((stan["paczek"], stan["orzeczen"], stan["spraw"]), (3, 6, 6))
        self.assertEqual(cbosa.baza_szukaj(self._con(), {"fraza": "opłata targowa"})[0], 2)

    def test_po_wczytaniu_calosci_wznowienie_nie_czyta_archiwum(self):
        plik = self._plik(_archiwum())
        with mock.patch.object(cbosa, "_dokoncz_baze", side_effect=KeyboardInterrupt):
            self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 2)
        with mock.patch.object(cbosa, "_wczytaj_archiwum", side_effect=AssertionError):
            self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 0)
        self.assertEqual(cbosa.baza_stan(self._con())["orzeczen"], 6)

    def test_zmiana_pliku_zrodlowego_zaczyna_od_nowa(self):
        self._przerwij(self._plik(_archiwum()))
        nowe = _archiwum({"data-5.jsonl.gz": [_sprawa("x1", "I OSK 1/27", NSA), _orzecz("x1-1", "2027-01-02", NSA)]},
                         data="2027-01-03")
        kod, _, err = self._zbuduj(nowe, "2027-01-03_pełna_baza.tgz")
        self.assertEqual(kod, 0, err)
        self.assertIn("od nowa", err)
        stan = cbosa.baza_stan(self._con())
        self.assertEqual((stan["orzeczen"], stan["spraw"], stan["data_stanu"]), (1, 1, "2027-01-03"))

    def test_uszkodzony_plik_roboczy_zaczyna_od_nowa(self):
        os.makedirs(os.path.dirname(self.robocza))
        with open(self.robocza, "wb") as f:
            f.write(b"smieci" * 1000)
        self.assertEqual(self._zbuduj()[0], 0)

    def test_druga_budowa_naraz(self):
        os.makedirs(os.path.dirname(self.robocza))
        with contextlib.closing(sqlite3.connect(self.robocza, isolation_level=None)) as con:
            con.execute("PRAGMA locking_mode=EXCLUSIVE")
            con.execute("CREATE TABLE stan(klucz, wartosc)")
            kod, out, err = self._zbuduj()
            self.assertEqual((kod, out), (2, ""))
            self.assertIn("trwa już inna budowa", err)
            self.assertIn("w toku", _uruchom_main(["baza", "stan"])[1])
            self.assertEqual(_uruchom_main(["baza", "usun"])[0], 2)
        self.assertTrue(os.path.exists(self.robocza))

    # ── data stanu ──
    def _stan(self, **kw):
        kod, _, err = self._zbuduj(**kw)
        self.assertEqual(kod, 0, err)
        d = cbosa.baza_stan(self._con())
        return d["data_stanu"], d["data_stanu_z"]

    def test_data_stanu(self):
        z_data, bez_daty = _archiwum(), _archiwum(data=None)
        self.assertEqual(self._stan(dane=z_data, nazwa="baza.tgz"), ("2026-12-23", "archiwum"))
        self.assertEqual(self._stan(dane=z_data, nazwa="2027-01-05.tgz"), ("2026-12-23", "archiwum"))
        self.assertEqual(self._stan(dane=bez_daty, nazwa="2026-11-05.tgz"), ("2026-11-05", "nazwa pliku"))
        self.assertEqual(cbosa.baza_stan(self._con())["najnowsze_orzeczenie"], "2021-02-10")
        kod, out, _ = _uruchom_main(["baza", "stan"])
        self.assertNotIn("UWAGA", out)
        self.assertIn("najnowsze z 2021-02-10", out)
        data, skad = self._stan(dane=bez_daty, nazwa="baza2.tgz")
        self.assertRegex(data, r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(skad, "data pliku")
        self.assertIn("data stanu pochodzi z daty pliku archiwum", _uruchom_main(["baza", "stan"])[1])
        self.assertIn("uwaga", json.loads(_uruchom_main(["baza", "stan", "--json"])[1]))

    def test_data_stanu_z_kilku_katalogow_i_niepoprawna(self):
        zrodlo = mock.Mock(nazwa="2026-99-99.tgz", last_modified="Sun, 27 Dec 2026 19:06:41 GMT")
        self.assertEqual(cbosa._data_stanu(["2026-12-20/a/data-1.jsonl.gz", "x/2026-12-23/data-2.jsonl.gz",
                                            "2026-13-40/data-3.jsonl.gz"], zrodlo), ("2026-12-23", "archiwum"))
        self.assertEqual(cbosa._data_stanu(["data-2027-01-01.jsonl.gz"], zrodlo), ("2026-12-27", "data pliku"))

    def test_data_stanu_przy_wznowieniu(self):
        plik = self._plik(_archiwum(), "baza.tgz")
        self._przerwij(plik)
        self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 0)
        self.assertEqual(cbosa.baza_stan(self._con())["data_stanu"], "2026-12-23")
        plik = self._plik(_archiwum(data="2026-12-24"), "baza2.tgz")  # strumień wczytany, zabrakło zakończenia
        with mock.patch.object(cbosa, "_dokoncz_baze", side_effect=KeyboardInterrupt):
            self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 2)
        with mock.patch.object(cbosa, "_wczytaj_archiwum", side_effect=AssertionError):
            self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 0)
        self.assertEqual(cbosa.baza_stan(self._con())["data_stanu"], "2026-12-24")

    def test_najnowsze_orzeczenie_bez_dat_z_przyszlosci(self):
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [_orzecz("a-1", "2026-12-20"), _orzecz("b-1", "2062-12-20")]}))
        self.assertEqual(cbosa.baza_stan(self._con())["najnowsze_orzeczenie"], "2026-12-20")

    def test_nieudana_kontrola_spojnosci(self):
        with mock.patch.object(cbosa, "_sprawdz_spojnosc", side_effect=cbosa.KopiaUszkodzona("zła strona 5")):
            self._nie_powstala(None, "nie przeszedł kontroli spójności SQLite (zła strona 5)")
        self.assertFalse(os.path.exists(self.robocza))  # nie ma czego wznawiać
        self.assertIn("Sprawdzam spójność", self._zbuduj()[2])

    def test_quick_check(self):
        for wiersze in ([("*** in database main ***",)], []):
            with self.assertRaises(cbosa.KopiaUszkodzona), redirect_stderr(io.StringIO()):
                cbosa._sprawdz_spojnosc(mock.Mock(execute=mock.Mock(return_value=wiersze)))
        # prawdziwe uszkodzenie: nadpisana strona w środku pliku
        self._zbuduj()
        with open(self.gotowa, "r+b") as f:
            f.seek(4096 * 6)
            f.write(b"\xff" * 4096 * 4)
        with contextlib.closing(sqlite3.connect(self.gotowa)) as con, redirect_stderr(io.StringIO()), \
                self.assertRaises(cbosa.KopiaUszkodzona):
            cbosa._sprawdz_spojnosc(con)

    def test_brak_modulu_sqlite3(self):
        self._zbuduj()
        spec = importlib.util.spec_from_file_location("cbosa_bez_sqlite", cbosa.__file__)
        modul = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"sqlite3": None}):
            spec.loader.exec_module(modul)  # sam import nie może się wywrócić
        self.assertIsNone(modul.sqlite3)
        with mock.patch.object(cbosa, "sqlite3", None):
            self.assertIsNone(cbosa.baza_otworz())
            for komenda in ("zbuduj", "aktualizuj"):
                kod, out, err = _uruchom_main(["baza", komenda])
                self.assertEqual((kod, out), (2, ""))
                self.assertIn("nie ma modułu sqlite3", err)
            self.assertIn("nie ma modułu sqlite3", _uruchom_main(["baza", "stan"])[1])
            for argv, strona in ((["szukaj", "RODO"], TestWyniki.HTML), (["sygnatura", "II FSK 2870/18"], TestWyniki.HTML),
                                 (["orzeczenie", "8889489BE0"], TestPrawomocnosc.PRAWOMOCNE)):
                kod, out, err = _uruchom_main(argv, fetch=strona)
                self.assertEqual((kod, out.splitlines()[0][:18]), (0, "Pokrycie: CBOSA — "), err)
            self.assertEqual(_uruchom_main(["orzeczenie", "lu1-1"], fetch="")[0], 2)
        self.assertEqual(_uruchom_main(["baza", "usun"])[0], 0)

    def test_brak_miejsca(self):
        with mock.patch.object(cbosa, "MIN_WOLNE_BAJTY", 25 * 10 ** 9), \
                mock.patch.object(cbosa.shutil, "disk_usage", return_value=mock.Mock(free=3 * 10 ** 9)):
            kod, out, err = self._zbuduj()
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("za mało miejsca", err)
        self.assertIn("3.0 GB", err)

    def test_brak_pliku(self):
        kod, out, err = _uruchom_main(["baza", "zbuduj", "--plik", os.path.join(self.katalog, "nie-ma.tgz")])
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("nie można otworzyć archiwum", err)

    def test_katalog_zapamietany(self):
        inny = os.path.join(self.katalog, "inny dysk #1")  # znaki specjalne URI SQLite
        kod, _, err = _uruchom_main(["baza", "zbuduj", "--katalog", inny, "--plik", self._plik(_archiwum())])
        self.assertEqual(kod, 0, err)
        self.assertEqual(cbosa._katalog_bazy(), inny)
        self.assertEqual(cbosa.baza_stan(self._con())["orzeczen"], 6)
        with mock.patch.dict(os.environ, {"CBOSA_BAZA": self.katalog}):  # zmienna ma pierwszeństwo
            self.assertEqual(cbosa._katalog_bazy(), self.katalog)
            kod, _, err = _uruchom_main(["baza", "zbuduj", "--katalog", inny])
            self.assertEqual(kod, 2)
            self.assertIn("sprzeczny", err)

    def test_nieudana_przeprowadzka_nie_zmienia_katalogu(self):
        self._zbuduj()
        inny = os.path.join(self.katalog, "inny")
        zly = self._plik(_archiwum()[:-30], "zly.tgz")
        self.assertEqual(_uruchom_main(["baza", "zbuduj", "--katalog", inny, "--plik", zly])[0], 2)
        self.assertEqual(cbosa.baza_stan(self._con())["orzeczen"], 6)

    def test_uszkodzone_ustawienia(self):
        os.makedirs(self.dane)
        with open(os.path.join(self.dane, "ustawienia.json"), "w") as f:
            f.write("{zle")
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(cbosa._katalog_bazy(), os.path.join(self.dane, "baza"))
        self.assertIn("ustawień domyślnych", err.getvalue())

    def test_usun(self):
        self._zbuduj()
        self._przerwij(self._plik(_archiwum(), "2027-01-03_pełna_baza.tgz"))
        kod, out, _ = _uruchom_main(["baza", "usun"])
        self.assertEqual(kod, 0)
        self.assertIn("baza.sqlite", out)
        self.assertIn("baza.robocza.sqlite", out)
        self.assertEqual(os.listdir(os.path.join(self.dane, "baza")), [])
        self.assertIn("Nie ma czego usuwać", _uruchom_main(["baza", "usun"])[1])
        self.assertEqual(json.loads(_uruchom_main(["--json", "baza", "usun"])[1]), {"usuniete": []})
        kod, out, _ = _uruchom_main(["baza", "stan"])
        self.assertEqual(kod, 0)
        self.assertIn("brak", out)


class _Serwer:
    """Atrapa _otworz_plik_nsa: autoindex i plik z obsługą Range; `zrywaj` = po ilu bajtach zrywać kolejne odpowiedzi."""

    def __init__(self, dane, nazwa=NAZWA_ARCHIWUM, inne="", zrywaj=(), etag='"abc"'):
        self.dane, self.nazwa, self.inne, self.zrywaj, self.etag = dane, nazwa, inne, list(zrywaj), etag
        self.zadania = []

    def __call__(self, url, naglowki=None):
        self.zadania.append((url, dict(naglowki or {})))
        if url == cbosa.BAZA_URL:
            q = urllib.parse.quote(self.nazwa)
            return self._odpowiedz((f'<pre><a href="../">../</a>\n<a href="{q}">{self.nazwa}</a>   23-Dec-2026 17:58'
                                    f'      {len(self.dane)}\n{self.inne}</pre>').encode("utf-8"), 200, {})
        start = int((naglowki or {}).get("Range", "bytes=0-")[6:-1])
        status, nagl = 200, {"ETag": self.etag, "Last-Modified": "Wed, 23 Dec 2026 17:58:53 GMT"}
        if start and naglowki.get("If-Range") == self.etag:
            status = 206
            nagl["Content-Range"] = f"bytes {start}-{len(self.dane) - 1}/{len(self.dane)}"
        else:
            start = 0
        nagl["Content-Length"] = str(len(self.dane) - start)
        ile = self.zrywaj.pop(0) if self.zrywaj else None
        return self._odpowiedz(self.dane[start:], status, nagl, ile)

    @staticmethod
    def _odpowiedz(dane, status, naglowki, ile=None):
        r = mock.MagicMock(status=status, headers=naglowki)
        strumien = io.BytesIO(dane if ile is None else dane[:ile])

        def read(n=-1):
            d = strumien.read(n)
            if not d and ile is not None:
                raise ConnectionResetError("reset")
            return d
        r.read.side_effect = read
        r.__enter__.return_value = r
        return r


class TestBazaZSieci(_TestBazy):
    def _main(self, serwer, *argv):
        with mock.patch.object(cbosa, "_otworz_plik_nsa", side_effect=serwer):
            return _uruchom_main(["baza", *argv])

    def test_budowa_z_sieci_bez_archiwum_na_dysku(self):
        serwer = _Serwer(_archiwum())
        kod, out, err = self._main(serwer, "zbuduj", "--json")
        self.assertEqual(kod, 0, err)
        d = json.loads(out)
        self.assertEqual((d["zrodlo"], d["etag"], d["plik"], d["orzeczen"]), ("siec", '"abc"', NAZWA_ARCHIWUM, 6))
        self.assertEqual(os.listdir(os.path.dirname(self.gotowa)), ["baza.sqlite"])
        self.assertEqual(len(serwer.zadania), 2)

    def test_wznawianie_przez_range(self):
        serwer = _Serwer(_archiwum(), zrywaj=[100, 0, 250])
        kod, _, err = self._main(serwer, "zbuduj")
        self.assertEqual(kod, 0, err)
        self.assertEqual([z[1].get("Range") for z in serwer.zadania[1:]],
                         [None, "bytes=100-", "bytes=100-", "bytes=350-"])
        self.assertEqual(serwer.zadania[2][1]["If-Range"], '"abc"')
        self.assertEqual(cbosa.baza_stan(self._con())["orzeczen"], 6)

    def test_plik_zmieniony_w_trakcie(self):
        serwer = _Serwer(_archiwum(), zrywaj=[100])

        def zmienny(url, naglowki=None):
            if naglowki:
                serwer.etag = '"nowy"'
            return serwer(url, naglowki)
        kod, out, err = self._main(zmienny, "zbuduj")
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("zmienił się w trakcie", err)
        self.assertIsNone(cbosa.baza_otworz())

    def test_twardy_limit_ponowien(self):
        serwer = _Serwer(_archiwum(), zrywaj=[100] + [0] * 50)
        kod, out, err = self._main(serwer, "zbuduj")
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("mimo ponawiania", err)
        self.assertEqual(len(serwer.zadania), 2 + len(cbosa.ODSTEPY_SIECI))

    def test_blad_tls_kieruje_do_pliku(self):
        blad = urllib.error.URLError(ssl.SSLCertVerificationError("unable to get issuer certificate"))
        with mock.patch.dict(os.environ, {"CBOSA_INSECURE_TLS": "1"}):  # nie dotyczy serwera plików
            serwer = mock.Mock(side_effect=blad)
            kod, out, err = self._main(serwer, "zbuduj")
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("--plik", err)
        self.assertIn("Zaktualizuj certyfikaty", err)
        self.assertEqual(serwer.call_count, 1)

    def test_kontekst_tls_weryfikuje(self):
        with mock.patch.dict(os.environ, {"CBOSA_INSECURE_TLS": "1"}):
            ctx = cbosa._kontekst_tls_plikow()
        self.assertEqual((ctx.verify_mode, ctx.check_hostname), (ssl.CERT_REQUIRED, True))
        odcisk = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cbosa._CERTUM_POSREDNI)).hexdigest().upper()
        self.assertEqual(odcisk, "F54CE21EA0F79548F1201A619049CA15F065E49A69F26FB9CF1282C7EECF9C4C")

    def test_http_404_bez_ponawiania(self):
        serwer = mock.Mock(side_effect=urllib.error.HTTPError(cbosa.BAZA_URL, 404, "Not Found", {}, None))
        kod, _, err = self._main(serwer, "zbuduj")
        self.assertEqual((kod, serwer.call_count), (2, 1))
        self.assertIn("HTTP 404", err)

    def test_aktualizuj(self):
        kod, out, err = self._main(_Serwer(_archiwum()), "aktualizuj")
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("nie ma gotowej kopii", err)
        self._zbuduj()
        serwer = _Serwer(_archiwum(), inne='<a href="2026-12-24_przyrost.tgz">2026-12-24_przyrost.tgz</a>  24-Dec  55\n')
        kod, out, err = self._main(serwer, "aktualizuj", "--json")
        self.assertEqual(kod, 0, err)
        self.assertIn("Kopia aktualna", err)
        self.assertIn("2026-12-24_przyrost.tgz", err)
        self.assertEqual((json.loads(out)["zaktualizowano"], len(serwer.zadania)), (False, 1))
        nowy = _Serwer(_archiwum({"data-5.jsonl.gz": [_orzecz("x1-1", "2027-01-02")]}, data="2027-01-02"),
                       "2027-01-03_pełna_baza.tgz")
        kod, out, err = self._main(nowy, "aktualizuj")
        self.assertEqual(kod, 0, err)
        self.assertEqual(cbosa.baza_stan(self._con())["data_stanu"], "2027-01-02")
        # data wewnątrz archiwum starsza niż w nazwie pliku nie może wywoływać budowy przy każdej aktualizacji
        kod, out, err = self._main(nowy, "aktualizuj", "--json")
        self.assertEqual((kod, json.loads(out)["zaktualizowano"]), (0, False), err)

    def test_aktualizuj_gdy_data_kopii_to_dzien_pobrania(self):
        bez_dat = _archiwum(data=None)
        plik = self._plik(bez_dat, "pobrane.tgz")
        os.utime(plik, (1798300800,) * 2)  # 2026-12-27: późniejsza niż data pliku na serwerze
        self.assertEqual(_uruchom_main(["baza", "zbuduj", "--plik", plik])[0], 0)
        self.assertFalse(json.loads(self._main(_Serwer(bez_dat), "aktualizuj", "--json")[1])["zaktualizowano"])
        self.assertTrue(json.loads(self._main(_Serwer(_archiwum()), "aktualizuj", "--json")[1])["zaktualizowano"])

    def test_nierozpoznana_lista(self):
        kod, out, err = self._main(lambda url, n=None: _Serwer._odpowiedz(b"<html>przerwa</html>", 200, {}), "zbuduj")
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("nie rozpoznano listy plików", err)


class TestOdczytBazy(_TestBazy):
    def setUp(self):
        super().setUp()
        kod, _, err = self._zbuduj()
        self.assertEqual(kod, 0, err)
        self.con = self._con()

    def _numery(self, **kryteria):
        total, pozycje, _ = cbosa.baza_szukaj(self.con, kryteria, limit=100)
        self.assertEqual(total, len(pozycje))
        return [p["numer"] for p in pozycje]

    def test_orzeczenie(self):
        d = cbosa.baza_orzeczenie(self.con, "lu1-1")
        self.assertEqual(d["tytul"], "III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24")
        self.assertEqual(d["sygnatura"], "III SA/Lu 76/18")
        self.assertEqual(d["sentencja"], "Stwierdza nieważność uchwały.")
        self.assertEqual(d["uzasadnienie"], "III SA/Lu 76/18\nUZASADNIENIE\nInterpretacji indywidualnej nie wydano.\n"
                                            "Art. 14b § 1 stosuje się wprost.")
        self.assertEqual(d["odrebne"], "")
        self.assertEqual((d["data_stanu"], d["plik"]), ("2026-12-23", NAZWA_ARCHIWUM))
        for k in ("prawomocne", "prawomocnosc", "url", "doc_id"):
            self.assertIsNone(d[k])
        m = d["metadane"]
        self.assertEqual(m["Data orzeczenia"], "2018-04-24")
        self.assertEqual(m["Data wpływu"], "2018-02-02")
        self.assertEqual(m["Sędziowie"], "Ewa Ibrom /sprawozdawca/\nRobert Hałabis")
        self.assertEqual(m["Symbol z opisem"], "602 ceny\n6391 Skargi na uchwały rady gminy")
        self.assertEqual(m["Skarżony organ"], "Rada Gminy")
        self.assertEqual(m["Publikacja w u.z.o."], "ONSAiWSA 2020 r., Nr 4, poz.46")
        self.assertEqual(m["Powołane przepisy"],
                         "Dz.U. 2017 poz 1875 art. 18 ust. 2 pkt 15\nUstawa z dnia 8 marca 1990 r. o samorządzie gminnym\n"
                         "Dz.U. 2018 poz 1302 art. 147 par. 1\nUstawa z dnia 30 sierpnia 2002 r. Prawo o postępowaniu "
                         "przed sądami administracyjnymi")
        self.assertNotIn("Info. o glosach", m)  # pustych wierszy strona CBOSA też nie ma

    def test_powiazane_z_opisem_wyroku_nsa(self):
        d = cbosa.baza_orzeczenie(self.con, "lu1-1")
        self.assertEqual(d["powiazane"], [{"numer": "nsa5-1", "opis": "II FSK 5/19 - Wyrok NSA z 2021-02-10"},
                                          {"opis": "I OZ 9/19"}])
        self.assertEqual(len(cbosa._wyroki_nsa_w_sprawie_wsa(d)), 1)

    def _powiazane(self, rekordy, numer):
        self._zbuduj(_archiwum({"data-1.jsonl.gz": rekordy}), "2027-01-03_pełna_baza.tgz")
        return cbosa.baza_orzeczenie(self._con(), numer)["powiazane"]

    def test_powiazane_odwrotne(self):
        self.assertEqual(cbosa.baza_orzeczenie(self.con, "nsa5-1")["powiazane"],
                         [{"numer": "lu1-1", "opis": "III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24"}])
        rekordy = [_sprawa("wsa", "III SA/Łd 1/15"), _orzecz("wsa-1"), _orzecz("wsa-2"),
                   _sprawa("n1", "II GSK 5/16", NSA, sygn_powiazane="III  sa/łd 1/15~III SA/Łd 1/15"),
                   _orzecz("n1-1", "2018-01-01", NSA),
                   _sprawa("n2", "II GZ 6/16", NSA, sygn_powiazane="I OZ 1/11~III SA/Łd 1/15"),
                   _orzecz("n2-1", "2016-01-01", NSA, "Postanowienie"),
                   _sprawa("n3", "II GZ 7/16", NSA, sygn_powiazane="III SA/Łd 1/15"),  # bez orzeczeń
                   _sprawa("n4", "II GZ 8/16", NSA, sygn_powiazane="III SA/Łd 1/151~VIII SA/Łd 1/15"), _orzecz("n4-1")]
        n1, n2 = ({"numer": "n1-1", "opis": "II GSK 5/16 - Wyrok NSA z 2018-01-01"},
                  {"numer": "n2-1", "opis": "II GZ 6/16 - Postanowienie NSA z 2016-01-01"})
        n3 = {"opis": "II GZ 7/16"}
        self.assertEqual(self._powiazane(rekordy, "wsa-1"), [n1, n2, n3])
        # rodzeństwo: najpierw wskazana sprawa WSA, potem inne sprawy NSA, które też ją wskazują
        wsa = [{"numer": f"wsa-{i}", "opis": "III SA/Łd 1/15 - Wyrok WSA w Warszawie z 2018-04-24"} for i in (1, 2)]
        d = cbosa.baza_orzeczenie(self._con(), "n2-1")
        self.assertEqual(d["powiazane"], [{"opis": "I OZ 1/11"}, *wsa, n1, n3])
        self.assertIn("II GSK 5/16 - Wyrok NSA", d["metadane"]["Sygn. powiązane"])

    def test_powiazane_w_kopii_bez_tabeli(self):
        with contextlib.closing(sqlite3.connect(self.gotowa)) as con:
            con.execute("DROP TABLE powiazania")
            con.commit()
        con = self._con()
        self.assertEqual([p.get("numer") for p in cbosa.baza_orzeczenie(con, "lu1-1")["powiazane"]], ["nsa5-1", None])
        self.assertEqual(cbosa.baza_orzeczenie(con, "nsa5-1")["powiazane"], [])

    def test_powiazane_obustronnie_bez_powtorzen(self):
        rekordy = [_sprawa("wsa", "I SA/Wa 1/15", sygn_powiazane="I OSK 1/16~I OSK 1/16~I SA/Wa 1/15"), _orzecz("wsa-1"),
                   _sprawa("nsa", "I OSK 1/16", NSA, sygn_powiazane="I SA/Wa 1/15"), _orzecz("nsa-1", sad=NSA)]
        self.assertEqual([p["numer"] for p in self._powiazane(rekordy, "wsa-1")], ["nsa-1"])
        self.assertEqual([p["numer"] for p in self._powiazane(rekordy, "nsa-1")], ["wsa-1"])

    def test_powiazane_niejednoznaczna_sygnatura(self):
        """Dwie sprawy o tej samej sygnaturze: nie wiadomo, którą wskazuje NSA, więc bez numeru i ostrzeżenia."""
        rekordy = [_sprawa("a", "SA/Wa 1/99"), _orzecz("a-1"), _sprawa("b", "SA/Wa 1/99"), _orzecz("b-1"),
                   _sprawa("n", "I OSK 1/00", NSA, sygn_powiazane="SA/Wa 1/99"), _orzecz("n-1", sad=NSA)]
        self.assertEqual(self._powiazane(rekordy, "a-1"), [{"opis": "I OSK 1/00"}])

    def test_powiazane_limit(self):
        for ile in (40, 45):
            rekordy = [_sprawa("wsa", "I SA/Wa 1/15"), _orzecz("wsa-1")] + [
                r for i in range(ile) for r in (_sprawa(f"n{i}", f"I OZ {i}/16", NSA, sygn_powiazane="I SA/Wa 1/15"),
                                                _orzecz(f"n{i}-1", sad=NSA))]
            lista = self._powiazane(rekordy, "wsa-1")
            self.assertEqual(len(lista), 40)
            if ile == 45:
                self.assertEqual(lista[-1], {"opis": "… i 6 dalszych"})  # 39 pozycji + 6 = 45
            else:
                self.assertIn("numer", lista[-1])

    def test_powiazane_nietypowe_sygnatury(self):
        inne = [_sprawa("x", "I OSK 1/16", NSA, sygn_powiazane="I SA/Wa 1/15~ ~"), _orzecz("x-1", sad=NSA),
                _sprawa("y", "I OSK 2/16", NSA, sygn_powiazane="I SA%WA_1\\5"), _orzecz("y-1", sad=NSA)]
        for sygnatura, oczekiwane in (("", []), ("%", []), ("I SA_Wa 1/15", []), ("I %", []), ("\\", []),
                                      ("I SA%Wa_1\\5", ["y-1"])):
            with self.subTest(sygnatura):
                rekordy = [_sprawa("w", sygnatura, sygn_powiazane="~ ~"), _orzecz("w-1"), *inne]
                self.assertEqual([p.get("numer") for p in self._powiazane(rekordy, "w-1")], oczekiwane)
        self.assertEqual(self._powiazane([_orzecz("sierota-1"), *inne], "sierota-1"), [])

    def test_ksztalt_zgodny_ze_strona(self):
        strona = cbosa._orzeczenie(TestPrawomocnosc.PRAWOMOCNE, "8889489BE0")
        d = cbosa.baza_orzeczenie(self.con, "lu1-1")
        self.assertLessEqual(set(strona), set(d))
        for k in ("tytul", "sygnatura", "uzasadnienie"):
            self.assertIsInstance(d[k], str)

    def test_sierota_i_pola_null(self):
        d = cbosa.baza_orzeczenie(self.con, "sierota9")
        self.assertIsNone(d["sygnatura"])
        self.assertEqual(d["tytul"], "[brak sygnatury, sierota9] - Uchwała Składu Siedmiu Sędziów NSA oz. w Łodzi z 2019-01-01")
        self.assertEqual(d["uzasadnienie"], "")
        self.assertNotIn("Data wpływu", cbosa.baza_orzeczenie(self.con, "wa1-1")["metadane"])
        self.assertIsNone(cbosa.baza_orzeczenie(self.con, "nie-ma"))

    def test_po_sygnaturze_cale_czlony(self):
        def sygn(zapytanie):
            return {p["sygnatura"] for p in cbosa.baza_szukaj(self.con, {"sygnatura": zapytanie})[1]}
        self.assertEqual(sygn("sa/wa  1/20"), {"I SA/Wa 1/20", "II SA/Wa 1/20", "VIII SA/Wa 1/20"})
        self.assertEqual(sygn("II SA/Wa 1/20"), {"II SA/Wa 1/20"})
        self.assertEqual(sygn("SA/Wa 1/2"), set())
        self.assertEqual(sygn("II FSK 5/19"), {"II FSK 5/19"})

    def test_szukaj_kryteria(self):
        for kryteria, oczekiwane in (
                ({"sygnatura": "SA/Wa 1/20"}, ["wa8-1", "wa1-1", "wa2-1"]),
                ({"sad": NSA}, ["nsa5-1"]), ({"sad": "dowolny", "rodzaj": "Uchwała"}, ["sierota9"]),
                ({"rodzaj": "Postanowienie"}, ["wa2-1"]),
                ({"symbol": "6391"}, ["nsa5-1", "lu1-1"]), ({"symbol": "639"}, []),
                ({"symbol": "ceny"}, ["lu1-1"]),
                ({"organ": "rada gminy"}, ["lu1-1"]), ({"organ": "IZBY SKARBOWEJ"}, ["nsa5-1"]),
                ({"sedzia": "robotowska"}, ["nsa5-1"]), ({"haslo": "podatek AKCYZOWY"}, ["nsa5-1"]),
                ({"od": "2020-05-05", "do": "2020-05-31"}, ["wa1-1", "wa2-1"]), ({"od": "2021-01-01"}, ["nsa5-1"]),
                ({"do": "2018-12-31"}, ["lu1-1"]),
                ({"akt": "o samorządzie gminnym"}, ["lu1-1"]), ({"akt": "Dz.U. 2017 poz 1875"}, ["lu1-1"]),
                ({"akt": "Dz.U. 2017 nr 0 poz 1875"}, ["lu1-1"]),
                ({"przepis": "art. 147 § 1"}, ["lu1-1"]), ({"przepis": "art 14"}, []),
                ({"akt": "samorządzie", "przepis": "art. 18"}, ["lu1-1"]),
                ({"akt": "samorządzie", "przepis": "art. 147"}, []),  # artykuł z innej ustawy
                ({"akt": "samorząd gminny"}, ["lu1-1"]), ({"akt": "gminnym samorządzie"}, ["lu1-1"]),  # odmiana, kolejność
                ({"akt": '"samorząd gminny"'}, ["lu1-1"]), ({"akt": '"gminny samorząd"'}, []), ({"akt": '"o samorządzie gminnym"'}, ["lu1-1"]),
                ({"akt": "samorząd administracyjny"}, []),  # słowa z tytułów dwóch różnych aktów
                ({"akt": "1875"}, []),  # liczba to nie ogłoszenie: szukana w tytule
                ({"akt": "Dz.U. 2017"}, ["lu1-1"]), ({"akt": "Dz.U. 2017 poz 187"}, []),  # całe człony
                ({"akt": "Dz.U. 2004 poz 535"}, ["wa8-1"]), ({"akt": "Dz.U. 2004 nr 54 poz 535"}, ["wa8-1"]),
                ({"akt": "Dz.U. 2004 nr 55 poz 535"}, []), ({"akt": "podatek od towarów i usług"}, ["wa8-1"]),
                ({"akt": "podatek od towarów i usług", "przepis": "art. 86"}, ["wa8-1"]),
                ({"haslo": "akcyza"}, ["nsa5-1"]), ({"haslo": "podatki akcyzowe"}, ["nsa5-1"]),
                ({"haslo": '"podatek"'}, ["nsa5-1"]), ({"haslo": '"podatki"'}, []), ({"haslo": "podatek miejscowy"}, []),
                ({"z_uzasadnieniem": "on"}, ["nsa5-1", "wa1-1", "lu1-1"]),
                ({"z_uzasadnieniem": "on", "od": "2020-01-01", "do": "2020-12-31"}, ["wa1-1"]),
                ({"rodzaj": "Wyrok", "sad": WSA_WA, "od": "2020-06-01"}, ["wa8-1"])):
            with self.subTest(kryteria):
                self.assertEqual(self._numery(**kryteria), oczekiwane)

    def test_szukaj_fraza(self):
        for kryteria, oczekiwane in (
                ({"fraza": "interpretacja indywidualna"}, ["nsa5-1", "lu1-1"]),  # odmiana
                ({"fraza": "interpretacji zasadna"}, ["nsa5-1"]),
                ({"fraza": "nieważność interpretacji"}, ["lu1-1"]),  # słowa w różnych częściach
                ({"fraza": '"interpretacji indywidualnej"'}, ["lu1-1"]),
                ({"fraza": '„interpretacja indywidualna”'}, ["lu1-1"]),  # w nsa5-1 te słowa nie sąsiadują
                ({"fraza": '"indywidualna interpretacja"'}, []), ({"fraza": '"opłaty targowe"'}, ["wa1-1", "lu1-1"]),
                ({"fraza": "nie od opłaty"}, ["wa1-1", "lu1-1"]), ({"fraza": '"od" opłata'}, []),
                ({"fraza": '"art. 14b § 1"'}, ["lu1-1"]), ({"fraza": '"14b"'}, ["lu1-1"]),
                ({"fraza": '"opłata targowa" ustawową'}, ["lu1-1"]),
                ({"fraza": "opłata", "wystepowanie": "w tezach"}, ["lu1-1"]),
                ({"fraza": "opłata", "wystepowanie": "w uzasadnieniu"}, ["wa1-1"]),
                ({"fraza": "uchyla", "wystepowanie": "w sentencji"}, ["nsa5-1"]),
                ({"fraza": "zdanie odrębne"}, ["wa2-1"]), ({"fraza": "odrebne"}, []),  # diakrytyki znaczące
                ({"fraza": "opłata targowa", "sad": WSA_LU}, ["lu1-1"])):
            with self.subTest(kryteria):
                self.assertEqual(self._numery(**kryteria), oczekiwane)

    def test_znaki_specjalne_fts(self):
        for fraza in ('skarga AND', 'opłata OR', '"', 'a"b', 'uzasadnienie : x', '(opłata', 'opł*', '^opłata', '-opłata',
                      "opłata'; DROP TABLE stan", 'NEAR(a b)', '{a} : b', '\0opłata', '""""', '+ "a" +'):
            with self.subTest(fraza):
                try:
                    cbosa.baza_szukaj(self.con, {"fraza": fraza})
                except SystemExit as e:  # dozwolone tylko, gdy nie ma ani jednego słowa
                    self.assertIn("żadnego słowa", e.code)
        self.assertEqual(self._numery(fraza="(targowa* ^opłata)"), ["wa1-1", "lu1-1"])

    def test_kolejnosc_i_stronicowanie(self):
        wszystkie = [p["numer"] for p in cbosa.baza_szukaj(self.con, {}, limit=100)[1]]
        self.assertEqual(wszystkie, ["nsa5-1", "wa8-1", "wa1-1", "wa2-1", "sierota9", "lu1-1"])
        strony = []
        for offset in range(0, 8, 2):
            total, pozycje, _ = cbosa.baza_szukaj(self.con, {}, limit=2, offset=offset)
            self.assertEqual(total, 6)
            strony += [p["numer"] for p in pozycje]
        self.assertEqual(strony, wszystkie)

    def test_strona_przy_wielu_trafieniach(self):
        """Powyżej 5000 trafień strona powstaje z indeksu po dacie; kolejność ma być ta sama."""
        paczki = {f"data-{p}.jsonl.gz": [r for i in range(p * 2000, (p + 1) * 2000) for r in (
            _sprawa(f"s{i}", f"I OSK {(i * 7919) % 6000}/20", NSA),
            _orzecz(f"s{i}-1", f"2020-01-{i % 28 + 1:02d}", NSA))] for p in range(3)}
        self.assertEqual(self._zbuduj(_archiwum(paczki), "2027-01-03_pełna_baza.tgz")[0], 0)
        con = self._con()
        oczekiwane = [w[0] for w in con.execute("SELECT o.numer FROM orzeczenia o JOIN sprawy s USING (sprawa) "
                                                "ORDER BY o.data DESC, s.sygnatura_norm, o.id")]
        for kryteria in ({}, {"fraza": "oddala"}, {"fraza": "oddala", "sad": NSA}):
            for offset in (0, 10, 210, 5995, 6000):
                total, pozycje, _ = cbosa.baza_szukaj(con, kryteria, offset=offset)
                self.assertEqual((total, [p["numer"] for p in pozycje]), (6000, oczekiwane[offset:offset + 10]))

    def test_litery_zlozone_ze_znakow_laczonych(self):
        tekst = unicodedata.normalize("NFD", "Opłata za żeglugę")
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [_orzecz("a-1", uzasadnienie=tekst)]}), "2027-01-03_pełna_baza.tgz")
        for fraza in ("żegluga", '"za żeglugę"', unicodedata.normalize("NFD", "żeglugę")):
            self.assertEqual(cbosa.baza_szukaj(self._con(), {"fraza": fraza})[0], 1)

    def test_ksztalt_pozycji(self):
        p = cbosa.baza_szukaj(self.con, {"sygnatura": "III SA/Lu 76/18"})[1][0]
        self.assertEqual(p["opis"], "III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24")
        self.assertEqual(set(p), {"numer", "opis", "sygnatura", "rodzaj", "sad", "data", "tresc_wyniku", "symbole",
                                  "hasla", "przepisy", "ma_uzasadnienie", "konczace"})
        self.assertIs(p["konczace"], True)
        self.assertIs(p["ma_uzasadnienie"], True)
        self.assertIs(cbosa.baza_szukaj(self.con, {"sygnatura": "II SA/Wa 1/20"})[1][0]["ma_uzasadnienie"], False)

    def test_limit_kandydatow_frazy(self):
        with mock.patch.object(cbosa, "LIMIT_KANDYDATOW", 1):
            total, pozycje, uwagi = cbosa.baza_szukaj(self.con, {"fraza": '"opłata targowa"'})
        self.assertEqual((total, pozycje[0]["numer"]), (1, "wa1-1"))  # sprawdzono najnowsze
        self.assertEqual(uwagi, [
            "Frazę w cudzysłowie sprawdzono w 1 najnowszych z 2 orzeczeń zawierających jej słowa, czyli w orzeczeniach od "
            "2020-05-05. Starszych nie sprawdzono — liczba trafień jest NIEPEŁNA; kolejne obejmiesz tym samym zapytaniem "
            "z --do 2020-05-05."])

    def test_limit_kandydatow_bez_daty(self):
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [
            _orzecz(f"a{i}-1", data, uzasadnienie="Opłata targowa.") for i, data in enumerate(("2020-01-01", None, None))]}),
            "2027-01-03_pełna_baza.tgz")
        with mock.patch.object(cbosa, "LIMIT_KANDYDATOW", 2):
            total, _, uwagi = cbosa.baza_szukaj(self._con(), {"fraza": '"opłata targowa"'})
        self.assertEqual(total, 2)
        self.assertIn("NIEPEŁNA; zawęź zapytanie", uwagi[0])
        self.assertNotIn("--do", uwagi[0])

    def test_filtr_bez_slow(self):
        for nazwa in ("haslo", "akt", "przepis"):
            with self.assertRaises(SystemExit):
                cbosa.baza_szukaj(self.con, {nazwa: "—"})

    def test_nieznane_wystepowanie(self):
        with self.assertRaises(SystemExit):
            cbosa.baza_szukaj(self.con, {"fraza": "x", "wystepowanie": "w tytule"})

    def test_rdzen(self):
        for slowo, oczekiwane in (
                ("Interpretacja", ("interpretac", True)), ("świetlna", ("świetln", True)), ("Vat", ("vat", True)),
                ("sygnalizacja", ("sygnalizac", True)), ("ulga", ("ulg", True)), ("pas", ("pas", True)),
                ("akt", ("akt", True)), ("na", ("na", False)), ("do", ("do", False)), ("art", ("art", False)),
                ("przez", ("przez", False)), ("14b", ("14b", False)), ("2018", ("2018", False)),
                ("pozwolenie", ("pozwol", True)), ("postępowania", ("postępow", True)), ("zdanie", ("zdan", True)),
                ("cudzoziemiec", ("cudzoziem", True)), ("podatek", ("podat", True)), ("bezczynność", ("bezczynnoś", True)),
                ("bezczynności", ("bezczynnoś", True)), ("drogowego", ("drogow", True)), ("osobowych", ("osobow", True)),
                ("decyzji", ("decyz", True)), ("sprzeciw", ("sprzeciw", True)), ("dach", ("dach", True)),
                # ruchome „e”: odmieniona forma ma ten sam początek co mianownik na -ek
                ("podatki", ("podat", True)), ("podatku", ("podat", True)), ("podatków", ("podat", True)),
                ("wniosek", ("wnios", True)), ("wniosku", ("wnios", True)), ("członka", ("człon", True)),
                ("zasiłku", ("zasił", True)), ("środki", ("środ", True)), ("wyroki", ("wyrok", True)),
                ("rolnika", ("rolnik", True)), ("banku", ("bank", True))):
            with self.subTest(slowo):
                self.assertEqual(cbosa._rdzen(slowo), oczekiwane)

    def test_formy_slow_trzyliterowych(self):
        for slowo, sa, nie_ma in (
                ("złe", "zły zła złą złe złego złej złym złych złymi", "złożył złoty zł"),
                ("gry", "gra grę grą gry grach grami gier", "grunt granica gr"), ("cło", "cło cła cłu cłem ceł", "cłowy")):
            formy, prefiks = cbosa._rdzen(slowo)
            with self.subTest(slowo):
                self.assertIs(prefiks, False)
                self.assertLessEqual(set(sa.split()), set(formy))
                self.assertFalse(set(nie_ma.split()) & set(formy))
        self.assertEqual(cbosa._rdzen("Zła"), cbosa._rdzen("złe"))
        self.assertNotIn("uel", cbosa._rdzen("ule")[0])  # ruchome „e” tylko między spółgłoskami

    def _sprawdz_formy(self, bez_fts):
        teksty = ("Panowały złych warunków skutki.", "Złożył wniosek o warunki.", "Nie ma złych długów.", "Obciążony złym długiem.",
                  "Złoty dług.", "Urządzanie gier hazardowych.", "Grunt hazardowy.")
        rekordy = [_orzecz(f"a{i}-1", uzasadnienie=u, sentencja="") for i, u in enumerate(teksty)] + [
            _orzecz("a7-1", sentencja="Zakazuje gier hazardowych.", hasla="Gry losowe", przepisy="Dz.U. 2009 nr 201 poz 1540^art. 1^"
                    "Ustawa z dnia 19 listopada 2009 r. o grach hazardowych^^Z"),
            _orzecz("a8-1", sentencja="Hazardowe.", tezy="Gra.", hasla="Grunty")]
        self._zbuduj(_archiwum({"data-1.jsonl.gz": rekordy}), "2027-01-03_pełna_baza.tgz")
        latka = mock.patch.object(cbosa, "_fts_dostepny", return_value=False) if bez_fts else contextlib.nullcontext()
        with latka:
            for kryteria, oczekiwane in (
                    ({"fraza": "złe warunki"}, {0}), ({"fraza": '"złe długi"'}, {2, 3}), ({"fraza": '"nie ma złe długi"'}, {2}),
                    ({"fraza": "gry hazardowe"}, {5, 7, 8}), ({"fraza": '"gry hazardowe"'}, {5, 7}),
                    ({"fraza": "gry hazardowe", "wystepowanie": "w sentencji"}, {7}),
                    ({"fraza": '"gry hazardowe"', "wystepowanie": "w sentencji"}, {7}),
                    ({"fraza": "gry", "wystepowanie": "w tezach"}, {8}),
                    ({"fraza": "hazardowe gry", "wystepowanie": "w uzasadnieniu"}, {5}),
                    ({"fraza": "zły złe"}, {0, 2, 3}), ({"haslo": "gra"}, {7}), ({"akt": "gry hazardowe"}, {7})):
                with self.subTest(kryteria):
                    pozycje = cbosa.baza_szukaj(self._con(), kryteria)[1]
                    self.assertEqual({int(p["numer"][1:-2]) for p in pozycje}, oczekiwane)

    def test_formy_w_szukaniu(self):
        self._sprawdz_formy(bez_fts=False)

    def test_formy_w_przegladzie_tresci(self):
        self._sprawdz_formy(bez_fts=True)

    def test_rozbierz_fraze(self):
        for fraza, oczekiwane in (
                ("ulga na dach", ([("ulg", True), ("dach", True)], [])),
                ("na do", ([("na", False), ("do", False)], [])),  # same słowa funkcyjne: szukane jak podano
                ('od "złe długi"', ([], [[cbosa._rdzen("złe"), ("dług", True)]])),
                ("zły złe", ([cbosa._rdzen("złe")], [])),  # te same formy
                ('"VAT"', ([("vat", False)], [])), ('na "VAT"', ([("vat", False)], [])),
                ('"puste faktury" "pustych faktur"', ([], [[("pust", True), ("faktur", True)]]))):  # bez powtórzeń
            with self.subTest(fraza):
                self.assertEqual(cbosa._rozbierz_fraze(fraza), oczekiwane)

    def test_slowa_zawezajace(self):
        for fraza, oczekiwane in (("prawo do bycia zapomnianym", ["praw", "byc", "zapomnian"]), ("złe długi", [cbosa._formy("złe"), "dług"]),
                                  ("art. 14b § 1", ["14b", "1"]), ("na do", ["na", "do"])):
            f = cbosa._rozbierz_fraze(f'"{fraza}"')[1][0]
            self.assertEqual([s for s, _ in cbosa._slowa_zawezajace(f)], oczekiwane)

    def test_fraza_z_odmiana(self):
        teksty = ("Zasada dobrego sąsiedztwa.", "Dobre są sąsiedztwa.", "Wystawiał puste, a te faktury ukrył.",
                  "Obrót pustych~faktur.", "Prawa do bycia zapomnianym nie naruszono.", "Prawo bycia zapomnianym.",
                  "Ulga na złe długi.", "Złych długów nie ma.", "Niezłe długi.", "Podatek VAT-owy.")
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [_orzecz(f"a{i}-1", uzasadnienie=u) for i, u in enumerate(teksty)]}),
                     "2027-01-03_pełna_baza.tgz")
        con = self._con()
        for bez_fts in (False, True):  # przegląd treści stosuje te same reguły
            latka = mock.patch.object(cbosa, "_fts_dostepny", return_value=False) if bez_fts else contextlib.nullcontext()
            with latka:
                for fraza, oczekiwane in (('"dobre sąsiedztwo"', {0}), ("dobre sąsiedztwo", {0, 1}),
                                          ('"puste faktury"', {3}), ('"prawo do bycia zapomnianym"', {4}),
                                          ('"prawo bycia zapomnianym"', {5}), ('"złe długi"', {6, 7}),
                                          ("ulga na długi", {6}), ('"VAT"', {9}), ('"podatki VAT"', {9})):
                    with self.subTest(fraza=fraza, bez_fts=bez_fts):
                        total, pozycje, _ = cbosa.baza_szukaj(con, {"fraza": fraza})
                        self.assertEqual({int(p["numer"][1:-2]) for p in pozycje}, oczekiwane)
                        self.assertEqual(total, len(oczekiwane))

    def test_tytuly_i_hasla(self):
        for zapytanie, pasuje, nie_pasuje in (
                ("Podatek od towarów i usług", "Podatek od towarów i usług", "Podatek dochodowy od osób fizycznych"),
                ("podatek od towarów i usług", "Ustawa z dnia 11 marca 2004 r. o podatku od towarów i usług",
                 "Ustawa z dnia 26 lipca 1991 r. o podatku dochodowym od osób fizycznych"),
                ("Kodeks postępowania administracyjnego",
                 "Ustawa z dnia 14 czerwca 1960 r. - Kodeks postępowania administracyjnego", "Kodeks postępowania cywilnego")):
            for q in (zapytanie, f'"{zapytanie}"'):
                with self.subTest(q):
                    self.assertTrue(cbosa._slowa_pasuja(pasuje, q))
                    self.assertFalse(cbosa._slowa_pasuja(nie_pasuje, q))
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [
            _orzecz("a-1", hasla="Podatek od towarów i usług", przepisy="Dz.U. 2004 nr 54 poz 535^art. 86^Ustawa z dnia 11 marca "
                                                                      "2004 r. o podatku od towarów i usług^^Z"),
            _orzecz("b-1", hasla="Podatek dochodowy od osób fizycznych",
                    przepisy="Dz.U. 1960 nr 30 poz 168^art. 7^Ustawa z dnia 14 czerwca 1960 r. - Kodeks postępowania "
                             "administracyjnego^^Z"),
            _orzecz("c-1", przepisy="Dz.U. 1964 nr 43 poz 296^art. 7^Kodeks postępowania cywilnego^^Z")]}),
            "2027-01-03_pełna_baza.tgz")
        con = self._con()
        for kryteria, numer in (({"haslo": "Podatek od towarów i usług"}, "a-1"), ({"akt": "podatek od towarów i usług"}, "a-1"),
                                ({"akt": "Kodeks postępowania administracyjnego"}, "b-1")):
            self.assertEqual([p["numer"] for p in cbosa.baza_szukaj(con, kryteria)[1]], [numer])

    def test_skrot_sadu(self):
        for sad, skrot in ((NSA, "NSA"), ("NSA w Warszawie (przed reformą)", "NSA"), ("Wojewódzki Sąd Administracyjny we Wrocławiu", "WSA we Wrocławiu"),
                           ("NSA oz. w Łodzi", "NSA oz. w Łodzi"), ("Sąd Najwyższy", "Sądu Najwyższego"),
                           ("Trybunał Konstytucyjny", "Trybunału Konstytucyjnego"), (None, "")):
            self.assertEqual(cbosa._skrot_sadu(sad), skrot)


class TestBazaBezFts(_TestBazy):
    """Python bez modułu FTS5: kopia powstaje, a fraza jest szukana przez przegląd treści."""

    def _sprawdz(self, con):
        for fraza, oczekiwane in (("interpretacja indywidualna", ["nsa5-1", "lu1-1"]), ('"art. 14b § 1"', ["lu1-1"]),
                                  ("nieważność interpretacji", ["lu1-1"]), ("wyrokami", ["nsa5-1"]), ('"zaskarżone wyroki"', ["nsa5-1"]),
                                  ('"wyrok zaskarżony"', []), ("nie od wyroków", ["nsa5-1"])):
            total, pozycje, uwagi = cbosa.baza_szukaj(con, {"fraza": fraza})
            self.assertEqual([p["numer"] for p in pozycje], oczekiwane)
            self.assertIn("bez indeksu", uwagi[0])

    def test_budowa_bez_fts(self):
        with mock.patch.object(cbosa, "_TABELE_FTS", cbosa._TABELE_FTS.replace("USING fts5", "USING brakfts5")):
            kod, out, err = self._zbuduj()
        self.assertEqual(kod, 0, err)
        self.assertIn("nie ma modułu FTS5", err)
        self.assertEqual(cbosa.baza_stan(self._con())["fts"], 0)
        self._sprawdz(self._con())

    def test_odczyt_bez_fts(self):
        self._zbuduj()
        with mock.patch.object(cbosa, "_fts_dostepny", return_value=False):
            self._sprawdz(self._con())


class TestFiltry(unittest.TestCase):
    """--haslo / --akt / --przepis / --prawomocne / --nieprawomocne / --z-uzasadnieniem. CBOSA na wartość,
    której nie zna („ustawa kosmiczna zzz”), odpowiada zwykłym „Nie znaleziono” — to nie dowód braku."""

    POLA = ("hasla", "akty", "przepisy", "takPrawomocne", "niePrawomocne", "takUzasadnienie")

    def _szukaj(self, argv, odpowiedz=lambda form: TestWyniki.HTML):
        """→ (kod, stdout, stderr, wysłane formularze); `odpowiedz`: formularz → strona CBOSA."""
        formularze = []

        def fetch(path, data=None):
            formularze.append(data)
            return odpowiedz(data)
        return _uruchom_main(["szukaj", *argv], fetch=fetch) + (formularze,)

    def test_pola_formularza(self):
        for argv, pole, wartosc in ((["--haslo", " Ochrona danych osobowych "], "hasla", "Ochrona danych osobowych"),
                                    (["--akt", "prawo budowlane"], "akty", "prawo budowlane"),
                                    (["--przepis", "art. 15 ust. 1"], "przepisy", "art. 15 ust. 1"),
                                    (["--prawomocne"], "takPrawomocne", "on"),
                                    (["--nieprawomocne"], "niePrawomocne", "on"),
                                    (["--z-uzasadnieniem"], "takUzasadnienie", "on")):
            with self.subTest(argv=argv):  # każda opcja sama wystarcza jako kryterium
                kod, _, err, (form,) = self._szukaj(argv)
                self.assertEqual(kod, 0, err)
                self.assertEqual({p: form[p] for p in self.POLA if form.get(p)}, {pole: wartosc})

    def test_filtry_lacza_sie_z_fraza_i_datami(self):
        _, _, _, (form,) = self._szukaj(["monitoring", "--haslo", "H", "--akt", "A", "--przepis", "P",
                                         "--prawomocne", "--od", "2024"])
        self.assertEqual((form["wszystkieSlowa"], form["hasla"], form["akty"], form["przepisy"],
                          form["takPrawomocne"], form["odDaty"]), ("monitoring", "H", "A", "P", "on", "2024-01-01"))

    def test_bez_filtrow_pola_wyboru_nie_ida_w_zadaniu(self):
        _, _, _, (form,) = self._szukaj(["RODO"])
        self.assertFalse(set(form) & {"takPrawomocne", "niePrawomocne", "takUzasadnienie"})

    def test_brak_kryterium_wymienia_nowe_opcje(self):
        kod, _, err, formularze = self._szukaj([])
        self.assertEqual((kod, formularze), (2, []))
        for opcja in ("--haslo", "--akt", "--przepis", "--prawomocne", "--z-uzasadnieniem"):
            self.assertIn(opcja, err)

    def test_prawomocne_i_nieprawomocne_wykluczaja_sie(self):
        kod, _, _, formularze = self._szukaj(["--prawomocne", "--nieprawomocne"])
        self.assertEqual((kod, formularze), (2, []))

    def test_wartosc_nieznana_cbosa_to_2(self):
        for argv, zapytan in ((["--akt", "ustawa kosmiczna"], 1),  # jedyne kryterium: bez drugiego zapytania
                              (["fraza", "--akt", "ustawa kosmiczna"], 2)):
            with self.subTest(argv=argv):
                kod, out, err, formularze = self._szukaj(argv, lambda form: TestWyniki.HTML_ZERO)
                self.assertEqual((kod, out, len(formularze)), (2, "", zapytan))
                self.assertIn("NIE jest zweryfikowany brak", err)
                self.assertIn("--akt 'ustawa kosmiczna'", err)
                self.assertIn("Dz.U. 2004 nr 54 poz 535", err)  # wzór formatu

    def test_wskazuje_tylko_zla_wartosc(self):
        def odpowiedz(form):
            return TestWyniki.HTML if form["akty"] == "vat" and not form["przepisy"] else TestWyniki.HTML_ZERO
        kod, _, err, formularze = self._szukaj(["--akt", "vat", "--przepis", "zzz"], odpowiedz)
        self.assertEqual((kod, len(formularze)), (2, 3))
        self.assertIn("z wartością --przepis 'zzz' — ", err)

    def test_zero_przy_znanych_wartosciach_to_nadal_1(self):
        def odpowiedz(form):
            return TestWyniki.HTML_ZERO if form["wszystkieSlowa"] else TestWyniki.HTML
        kod, _, err, formularze = self._szukaj(["zzz", "--haslo", "Podatek", "--od", "2024"], odpowiedz)
        self.assertEqual((kod, len(formularze)), (1, 2))
        self.assertEqual((formularze[1]["hasla"], formularze[1]["odDaty"]), ("Podatek", ""))
        self.assertIn("zweryfikowane zero", err)

    def test_awaria_przy_sprawdzaniu_wartosci_to_2(self):
        def odpowiedz(form):
            if form["wszystkieSlowa"]:
                return TestWyniki.HTML_ZERO
            raise cbosa.VerificationUnknown("awaria")
        self.assertEqual(self._szukaj(["zzz", "--haslo", "Podatek"], odpowiedz)[0], 2)

    def test_ogloszenie_aktu_ostrzega_o_innych_tekstach_jednolitych(self):
        argv = ["--akt", "Dz.U. 2004 nr 54 poz 535"]
        _, out, _, _ = self._szukaj(argv)
        self.assertIn("powołujące inny tekst jednolity tej samej ustawy są pominięte", out)
        _, out, _, _ = self._szukaj(argv + ["--json"])
        self.assertIn("inny tekst jednolity", json.loads(out)["uwaga"])
        _, out, _, _ = self._szukaj(["--akt", "podatek od towarów i usług", "--json"])
        self.assertNotIn("uwaga", json.loads(out))

    def test_skrot_aktu_ostrzega_o_pominietych(self):
        for skrot in ("kpa", "k.p.a."):  # na żywo „kpa” = 2169 trafień, pełny tytuł = 261 676
            self.assertIn("wygląda na skrót", self._szukaj(["--akt", skrot])[1])
        self.assertNotIn("wygląda na skrót", self._szukaj(["--akt", "budowlane"])[1])

    def test_filtr_prawomocnosci_mowi_o_orzeczeniach_bez_oznaczenia(self):
        # na żywo „VI SA/Wa 707/26” (puste pole): --prawomocne = 0, --nieprawomocne = 2
        kod, _, err, _ = self._szukaj(["--sygnatura", "VI SA/Wa 707/26", "--prawomocne"],
                                      lambda form: TestWyniki.HTML_ZERO)
        self.assertEqual(kod, 1)
        self.assertIn("--prawomocne pomija też orzeczenia, przy których CBOSA nie podaje", err)
        _, out, _, _ = self._szukaj(["--nieprawomocne"])
        self.assertIn("--nieprawomocne obejmuje też orzeczenia", out)


class TestNumer(unittest.TestCase):
    def test_numer_z_id_tabeli(self):
        # trzy postacie z pliku NSA: zwykła, sprzed 2004 r. bez myślnika i nietypowa
        for numer in ("lu66323-87817", "nsa142838-165135", "obo4961", "wa18700-nsa07"):
            html = f'<table id="tab_{numer}" class="info-list">' + TestOrzeczenie.HTML
            self.assertEqual(cbosa._orzeczenie(html, "X")["numer"], numer)
        self.assertIsNone(cbosa._orzeczenie(TestOrzeczenie.HTML, "X")["numer"])


def _pozycja_cbosa(numer, doc, opis, niekonczace=False, powiazane=()):
    """Pozycja listy CBOSA o strukturze żywej strony z 27.12.2026 (numer=None: tabela bez identyfikatora)."""
    pow_ = "".join(f'<a href="/doc/{d}"  >\n {o}<br/>\n </a>' for d, o in powiazane)
    id_ = f'id="tab_{numer}" ' if numer else ""
    return (f'<table {id_}class="info-list pb-none">\n'
            f'<tr class="niezaznaczona">\n <td class="info-list-value {"nk" if niekonczace else ""}" '
            f'style="font-size: 12pt; border: none;">\n <a href="/doc/{doc}"  >\n {opis}\n </a>'
            + (f'<a href="/cbo/pow/{doc}"  title="Wszystkie orzeczenia powiązane"><img src="/img/copy.png"/>'
               '<span style="font-size: 0.7em;">(2)</span></a>' if pow_ else "") + '</td></tr>\n'
            '<tr class="niezaznaczona"><td class="info-list-value " style="font-size: 10pt; border: none;">\n'
            'Oddalono skargę... 647  Sprawy związane z ochroną danych osobowych<BR/>Z\n</td></tr>\n'
            + (f'<tr><td><span class="powiazane">{pow_}</span></td></tr>' if pow_ else "") + '</table>\n')


def _lista_cbosa(total, *pozycje):
    return (f'<table class="top-linki"><tr><td>Znaleziono {total} orzeczeń, Str. 1 z {-(-total // 10)}</td></tr></table>'
            + "".join(pozycje))


class TestNumerINiekonczace(unittest.TestCase):
    HTML = _lista_cbosa(
        4, _pozycja_cbosa("wa714094-820324", "4A90156E86", "II SAB/Wa 650/24 - Postanowienie WSA w Warszawie z 2024-12-30"),
        _pozycja_cbosa("nsa402050-442419", "288047B60B", "III OSK 2672/22 - Wyrok NSA z 2024-12-19",
                       powiazane=[("7537C0FD17", "II SA/Wa 190/22 - Wyrok WSA w Warszawie z 2022-08-05")]),
        _pozycja_cbosa("obo4961", "AAAAAAAAAA", "II SA 1566/94 - Wyrok NSA z 1995-03-20", niekonczace=True),
        _pozycja_cbosa(None, "BBBBBBBBBB", "I OSK 1/20 - Wyrok NSA z 2020-03-20"))

    def test_numer_i_konczace(self):
        _, pozycje, _ = cbosa._wyniki(self.HTML)
        self.assertEqual([(p["doc_id"], p["numer"], p["konczace"], p["powiazane"]) for p in pozycje],
                         [("4A90156E86", "wa714094-820324", True, False), ("288047B60B", "nsa402050-442419", True, False),
                          ("7537C0FD17", None, None, True), ("AAAAAAAAAA", "obo4961", False, False),
                          ("BBBBBBBBBB", None, True, False)])  # brak id nie bierze numeru z poprzedniej tabeli

    def test_dwa_trafienia_w_jednej_tabeli_bez_zgadywania(self):
        html = _lista(2, [("AAAAAA", "I OSK 1/20 - Wyrok NSA"), ("BBBBBB", "I OSK 2/20 - Wyrok NSA")]).replace(
            '<table class="info-list">', '<table id="tab_nsa1-1" class="info-list">')
        self.assertEqual([p["numer"] for p in cbosa._wyniki(html)[1]], ["nsa1-1", None])

    def test_wydruk_niekonczacych(self):
        for argv in (["szukaj", "RODO"], ["sygnatura", "OSK"]):
            _, out, _ = _uruchom_main(argv, fetch=self.HTML)
            self.assertEqual(out.count("(niekończące postępowania)"), 1)
            self.assertIn("z 1995-03-20  (niekończące postępowania)", out)


class TestRouter(_TestBazy):
    """Wyszukiwarka CBOSA + lokalna kopia. Kod 1 tylko po zerze CBOSA i zerze kopii; dane lokalne same dają najwyżej 2."""

    ZERO = TestWyniki.HTML_ZERO
    AWARIA = urllib.error.HTTPError(cbosa.BASE + "/", 503, "Service Unavailable", {}, None)
    # wa1-1 z uzasadnieniem, wa2-1 bez uzasadnienia i niekończące, wa77-7 nowsze niż kopia
    LISTA = _lista_cbosa(
        3, _pozycja_cbosa("wa1-1", "1111AAAA11", "I SA/Wa 1/20 - Wyrok WSA w Warszawie z 2020-05-05",
                          powiazane=[("7537C0FD17", "II FSK 5/19 - Wyrok NSA z 2021-02-10")]),
        _pozycja_cbosa("wa2-1", "2222AAAA22", "II SA/Wa 1/20 - Postanowienie WSA w Warszawie z 2020-05-05", True),
        _pozycja_cbosa("wa77-7", "7777AAAA77", "I SA/Wa 7/26 - Wyrok WSA w Warszawie z 2026-12-26"))
    LUBLIN = _lista_cbosa(2, _pozycja_cbosa("lu1-9", "9999AAAA99", "III SA/Lu 76/18 - Postanowienie WSA w Lublinie z 2018-03-01"),
                          _pozycja_cbosa("lu1-1", "1A1A1A1A1A", "III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24"))

    def setUp(self):
        super().setUp()
        kod, _, err = self._zbuduj()
        self.assertEqual(kod, 0, err)

    def _siec(self, lista=None, **strony):
        """Atrapa _fetch: lista wyników i strony /doc/{id}; żądania w self.zadania."""
        self.zadania = []

        def fetch(path, data=None):
            self.zadania.append(path)
            if path.startswith("/doc/"):
                return strony[path[5:]]
            return lista
        return fetch

    def _awaria(self, *argv, **kw):
        return _uruchom_main(list(argv), opener_blad=self.AWARIA, **kw)

    def _bez_sieci(self, *argv):
        with mock.patch.object(cbosa, "_fetch", side_effect=AssertionError("żądanie do sieci")) as fetch:
            wynik = _uruchom_main(list(argv))
        fetch.assert_not_called()
        return wynik

    def _json(self, wynik):
        self.assertEqual(wynik[0], 0, wynik[2])
        return json.loads(wynik[1])

    def _blad(self, wynik, *fragmenty):
        self.assertEqual(wynik[:2], (2, ""), wynik[2])
        for f in fragmenty:
            self.assertIn(f, wynik[2])

    def _uszkodz(self):
        """Plik otwiera się jako gotowa kopia, ale nie ma tabeli orzeczeń ani indeksu słów."""
        with contextlib.closing(sqlite3.connect(self.gotowa)) as con:
            con.execute("DROP TABLE orzeczenia")
            con.execute("DROP TABLE fts_krotkie")
            con.commit()

    # ── CBOSA działa ──
    def test_cbosa_dziala_tekst(self):
        for argv in (["szukaj", "--sygnatura", "SA/Wa 1/20"], ["sygnatura", "SA/Wa 1/20"]):
            with self.subTest(argv):
                kod, out, _ = _uruchom_main(argv, fetch=self._siec(self.LISTA))
                self.assertEqual((kod, self.zadania), (0, ["/cbo/search"]))  # wciąż jedno żądanie
                self.assertEqual(out.splitlines()[0], "Pokrycie: CBOSA — wyszukiwarka w sieci + LOKALNA KOPIA bazy NSA, "
                                                      "stan na 2026-12-23 (4 dni)")
                self.assertIn("Trafienia: CBOSA 3, lokalna kopia 3. Liczby mogą się różnić", out)
                self.assertIn("w kopii: wa1-1 → pełna treść bez sieci: orzeczenie wa1-1", out)
                self.assertIn("w kopii: wa2-1, ale bez uzasadnienia (mogło zostać opublikowane po 2026-12-23) → aktualna "
                              "treść: orzeczenie 2222AAAA22", out)
                self.assertIn("NIE MA w pliku NSA (nowsze niż stan kopii albo pominięte w pliku) → treść z sieci: orzeczenie 7777AAAA77", out)
                self.assertEqual(out.count("w kopii: "), 2)  # powiązane bez wiersza

    def test_cbosa_dziala_json(self):
        for argv in (["szukaj", "--sygnatura", "SA/Wa 1/20"], ["sygnatura", "SA/Wa 1/20"]):
            with self.subTest(argv):
                d = self._json(_uruchom_main(argv + ["--json"], fetch=self._siec(self.LISTA)))
                self.assertEqual((d["pokrycie"], d["total"], d["trafienia_cbosa"], d["trafienia_kopia"]),
                                 ("cbosa+kopia", 3, 3, 3))
                self.assertEqual(d["stan_kopii"], {"data_stanu": "2026-12-23", "wiek_dni": 4, "orzeczen": 6,
                                                   "plik": NAZWA_ARCHIWUM})
                self.assertEqual([(p["numer"], p["w_kopii"], p["ma_uzasadnienie_w_kopii"]) for p in d["wyniki"]],
                                 [("wa1-1", True, True), (None, None, None), ("wa2-1", True, False), ("wa77-7", False, None)])

    def test_kopia_dostaje_kryteria_z_formularza(self):
        argv = ["szukaj", "skarga", "--sad", "WSA Warszawa", "--rodzaj", "wyrok", "--organ", "UODO", "--od", "2020",
                "--symbol", "6110", "--sedzia", "Ibrom", "--haslo", "Prawo", "--akt", "ustawa", "--przepis", "art. 1",
                "--z-uzasadnieniem", "--sygnatura", "SA/Wa"]
        with mock.patch.object(cbosa, "baza_szukaj", return_value=(0, [], [])) as szukaj:
            _uruchom_main(argv, fetch=self.LISTA)
        self.assertEqual(szukaj.call_args[0][1], {
            "fraza": "skarga", "wystepowanie": "gdziekolwiek", "sygnatura": "SA/Wa", "sad": WSA_WA, "rodzaj": "Wyrok",
            "symbol": "6110", "organ": "Ochrony Danych Osobowych", "od": "2020-01-01", "do": cbosa.DO_OTWARTE,
            "sedzia": "Ibrom", "haslo": "Prawo", "akt": "ustawa", "przepis": "art. 1", "z_uzasadnieniem": "on"})
        # każde pole formularza jest albo znane kopii, albo świadomie pominięte
        form = cbosa._formularz(mock.Mock(od=None, do=None, sad=None, rodzaj=None, organ=None, fraza="", haslo="", akt="",
                                          przepis="", prawomocne=True, nieprawomocne=True, z_uzasadnieniem=True))
        self.assertEqual(set(form) - set(cbosa._POLA_KOPII),
                         {"odmiana", "funkcja", "submit", "takPrawomocne", "niePrawomocne"})

    def test_filtr_prawomocnosci(self):
        for opcja in ("--prawomocne", "--nieprawomocne"):
            d = self._json(_uruchom_main(["szukaj", opcja, "--json"], fetch=self.LISTA))
            self.assertEqual((d["pokrycie"], d["trafienia_kopia"]), ("cbosa+kopia", None))
            self.assertIn("nie zawiera prawomocności", d["trafienia_kopia_powod"])
            self.assertIs(d["wyniki"][0]["w_kopii"], True)
            _, out, _ = _uruchom_main(["szukaj", opcja], fetch=self.LISTA)
            self.assertIn("lokalna kopia: nie policzono — archiwum NSA nie zawiera prawomocności", out)
            self.assertEqual(_uruchom_main(["szukaj", opcja], fetch=self.ZERO)[0], 1)  # kopia nie umie policzyć
            self._blad(self._awaria("szukaj", opcja), "HTTP 503", "nie zawiera prawomocności")
            self._blad(self._bez_sieci("szukaj", opcja, "--zrodlo", "kopia"), "nie zawiera prawomocności")

    def test_limit_kandydatow_widoczny(self):
        with mock.patch.object(cbosa, "LIMIT_KANDYDATOW", 1):
            _, out, _ = _uruchom_main(["szukaj", '"opłata targowa"'], fetch=self.LISTA)
        self.assertIn("UWAGA (kopia): Frazę w cudzysłowie sprawdzono w 1 najnowszych z 2", out)

    def test_kopia_bez_fts_nie_opoznia_wyniku_z_sieci(self):
        with mock.patch.object(cbosa, "_fts_dostepny", return_value=False):
            d = self._json(_uruchom_main(["szukaj", "opłata", "--json"], fetch=self.LISTA))
            self.assertIsNone(d["trafienia_kopia"])
            self.assertIn("indeksu pełnotekstowego", d["trafienia_kopia_powod"])
            self.assertEqual(self._awaria("szukaj", "opłata")[0], 0)  # przy awarii lepiej wolno niż wcale

    # ── CBOSA zwraca zero ──
    def test_zero_w_obu_to_1(self):
        for argv in (["szukaj", "zzzqqqxxx"], ["szukaj", "zzzqqqxxx", "--json"], ["sygnatura", "I GSK 999/99"],
                     ["sygnatura", "I GSK 999/99", "--strict"]):
            with self.subTest(argv):
                kod, out, err = _uruchom_main(argv, fetch=self.ZERO)
                self.assertEqual((kod, out), (1, ""))
                self.assertIn("Lokalna kopia bazy NSA (stan na 2026-12-23 (4 dni)) też nie ma trafień", err)

    def test_zero_cbosa_a_kopia_ma_trafienia(self):
        for argv, numer in ((["szukaj", "opłata targowa"], "wa1-1"), (["sygnatura", "III SA/Lu 76/18"], "lu1-1")):
            with self.subTest(argv):
                kod, out, _ = _uruchom_main(argv, fetch=self.ZERO)
                self.assertEqual(kod, 0)
                self.assertTrue(out.startswith("Pokrycie: CBOSA — wyszukiwarka w sieci + LOKALNA KOPIA"))
                self.assertIn("UWAGA: CBOSA zwróciła 0 trafień", out)
                self.assertIn(f"[{numer}]", out)
                d = self._json(_uruchom_main(argv + ["--json"], fetch=self.ZERO))
                self.assertEqual((d["pokrycie"], d["total"], d["trafienia_cbosa"]), ("cbosa+kopia", 0, 0))
                self.assertEqual((d["wyniki"][0]["doc_id"], d["wyniki"][0]["numer"]), (None, numer))
                self.assertIn("CBOSA zwróciła 0 trafień", d["uwaga"])
                self.assertEqual(_uruchom_main(argv + ["--zrodlo", "siec"], fetch=self.ZERO)[0], 1)

    def test_zero_dla_znaku_organu_to_nadal_2(self):
        for argv in (["szukaj", "DKN.5131.1.2025"], ["sygnatura", "DKN.5131.1.2025"]):
            self._blad(_uruchom_main(argv, fetch=self.ZERO), "NIE dowodzi braku wyroku")
            self._blad(self._awaria(*argv), "NIEPOTWIERDZONY", "NIE dowodzi braku wyroku")

    # ── CBOSA nie odpowiada / --zrodlo kopia ──
    def test_awaria_i_zrodlo_kopia_tekst(self):
        for argv, numery in ((["szukaj", "opłata targowa"], ["wa1-1", "lu1-1"]),
                             (["sygnatura", "SA/Wa 1/20"], ["wa8-1", "wa1-1", "wa2-1"])):
            for wynik, powod in ((self._awaria(*argv), "CBOSA niedostępna"),
                                 (self._bez_sieci(*argv, "--zrodlo", "kopia"), "CBOSA nie pytano (--zrodlo kopia)")):
                with self.subTest(argv=argv, powod=powod):
                    kod, out, _ = wynik
                    self.assertEqual(kod, 0)
                    linie = out.splitlines()
                    self.assertEqual(linie[0], f"Pokrycie: LOKALNA KOPIA bazy NSA, stan na 2026-12-23 (4 dni) — {powod}; "
                                               "bez orzeczeń opublikowanych później; plik pomija ok. 3% pozostałych")
                    self.assertTrue(linie[1].startswith("UWAGA: " + powod))
                    for fragment in ("opublikowanych później", "a plik NSA pomija ok. 3% orzeczeń dostępnych w CBOSA (orzeczeń NSA ok. 7%);",
                                     "w przybliżeniu", "prawomocności nie zawiera", "NIEPOTWIERDZONA", "powtórz zapytanie"):
                        self.assertIn(fragment, linie[1])
                    self.assertEqual([w.split("]")[0][3:] for w in linie if w.startswith("  [")], numery)
                    self.assertIn("wynik: Oddalono skargę", out)

    def test_awaria_json(self):
        d = self._json(self._awaria("szukaj", "opłata targowa", "--json"))
        self.assertEqual((d["pokrycie"], d["total"], d["trafienia_cbosa"], d["trafienia_kopia"], d["strona"]),
                         ("kopia", None, None, 2, 1))
        self.assertIn("HTTP 503", d["uwaga"])
        p = d["wyniki"][0]
        self.assertEqual((p["doc_id"], p["numer"], p["w_kopii"], p["ma_uzasadnienie_w_kopii"], p["konczace"]),
                         (None, "wa1-1", True, True, True))
        d = self._json(self._awaria("sygnatura", "SA/Wa 1/20", "--json"))
        self.assertEqual([p["konczace"] for p in d["wyniki"]], [True, True, False])

    def test_awaria_zero_w_kopii_to_2(self):
        for argv in (["szukaj", "zzzqqqxxx"], ["szukaj", "--haslo", "nieznane", "--json"], ["sygnatura", "I GSK 999/99"]):
            with self.subTest(argv):
                self._blad(self._awaria(*argv), "nie znaleziono", "NIEPOTWIERDZONY", "HTTP 503",
                           "opublikowane po dacie stanu", "plik NSA pomija ok. 3% orzeczeń")
                self._blad(self._bez_sieci(*argv, "--zrodlo", "kopia"), "nie znaleziono", "NIEPOTWIERDZONY")

    def test_uwaga_o_swiezych(self):
        zdanie = "UWAGA: świeże orzeczenia (zwykle z ostatnich 2 miesięcy przed dniem pliku)"
        z_uwaga = (["opłata"], ["--haslo", "akcyza"], ["--akt", "samorządzie"], ["--przepis", "art. 18"], ["--z-uzasadnieniem"],
                   ["opłata", "--od", "2018-01-01"], ["opłata", "--do", "2026-09-25"])  # stan 2026-12-23 minus 89 dni
        bez_uwagi = (["opłata", "--do", "2026-09-24"], ["--z-uzasadnieniem", "--do", "2025"], ["--sad", "NSA"],
                     ["--symbol", "6391", "--od", "2018"])
        for lista, jest in ((z_uwaga, True), (bez_uwagi, False)):
            for argv in lista:
                for wynik in (self._awaria("szukaj", *argv), self._bez_sieci("szukaj", *argv, "--zrodlo", "kopia")):
                    with self.subTest(argv):
                        self.assertEqual(wynik[0], 0, wynik[2])
                        self.assertEqual(zdanie in wynik[1], jest)
                self.assertEqual(zdanie in self._json(self._awaria("szukaj", *argv, "--json"))["uwaga"], jest)
        self._blad(self._awaria("szukaj", "zzzqqqxxx"), "NIEPOTWIERDZONY", zdanie)
        for argv in (["zzzqqqxxx", "--do", "2026-09-24"], ["--sad", "WSA Opole"]):
            wynik = self._awaria("szukaj", *argv)
            self._blad(wynik, "NIEPOTWIERDZONY")
            self.assertNotIn(zdanie, wynik[2])
        for strona in (self.LISTA, self.ZERO):  # cbosa+kopia
            _, out, _ = _uruchom_main(["szukaj", "opłata"], fetch=strona)
            self.assertTrue(out.startswith("Pokrycie: CBOSA"))
            self.assertNotIn(zdanie, out)
        with contextlib.closing(sqlite3.connect(self.gotowa)) as con:  # data stanu nieznana: uwaga na wszelki wypadek
            con.execute("DELETE FROM stan WHERE klucz = 'data_stanu'")
            con.commit()
        self.assertIn(zdanie, self._awaria("szukaj", "opłata", "--do", "2019")[1])

    def test_sprawa_bez_orzeczen_w_pliku(self):
        zdanie = "w pliku NSA jest sprawa, ale nie ma żadnego jej orzeczenia — plik najpewniej je pominął (w próbie 48 takich spraw CBOSA miała orzeczenie w 47); szukaj w CBOSA: II SA/Wa 11/20 " \
                 f"({WSA_WA}, wpływ 2018-02-02)"
        for argv in (["sygnatura", "II SA/Wa 11/20"], ["sygnatura", "II SA/Wa 11/20", "--json"],
                     ["szukaj", "--sygnatura", "II SA/Wa 11/20"]):
            self._blad(self._awaria(*argv), zdanie, "NIEPOTWIERDZONY")
        _, out, _ = self._awaria("sygnatura", "SA/Wa")  # część spraw ma orzeczenia, część nie
        self.assertIn(zdanie, out)
        d = self._json(self._awaria("sygnatura", "SA/Wa", "--json"))
        self.assertEqual((d["trafienia_kopia"], d["sprawy_bez_orzeczen"]), (3, [
            {"sygnatura": "II SA/Wa 11/20", "sad": WSA_WA, "data_wplywu": "2018-02-02"}]))
        d = self._json(self._awaria("sygnatura", "III SA/Lu 76/18", "--json"))
        self.assertEqual(d["sprawy_bez_orzeczen"], [])

    def test_stronicowanie_kopii(self):
        paczki = {"data-1.jsonl.gz": [r for i in range(23) for r in (
            _sprawa(f"s{i}", f"I OSK {i}/20", NSA), _orzecz(f"s{i}-1", f"2020-01-{i + 1:02d}", NSA))]}
        self._zbuduj(_archiwum(paczki), "2027-01-03_pełna_baza.tgz")
        _, out, _ = self._awaria("szukaj", "--sad", "NSA", "--strona", "2")
        self.assertIn("[s12-1]", out)
        self.assertIn("Kolejna strona: --strona 3", out)
        self.assertEqual(len(self._json(self._awaria("szukaj", "--sad", "NSA", "--strona", "3", "--json"))["wyniki"]), 3)
        self._blad(self._awaria("szukaj", "--sad", "NSA", "--strona", "4"), "poza wynikami", "NIE jest brak")
        _, out, _ = self._awaria("sygnatura", "OSK")
        self.assertIn("pokazano 10 z 23 trafień (pierwsza strona wyników z kopii)", out)

    def test_sygnatura_niepelna_ma_te_same_uwagi(self):
        _, out, _ = self._awaria("sygnatura", "SA/Wa 1/20")
        self.assertIn("lokalna kopia dopasowuje sygnaturę po fragmencie — trafienia mają różne sygnatury (3)", out)
        _, out, _ = self._awaria("sygnatura", "SA/Lu 76/18")
        self.assertIn("lokalna kopia dopasowała zapytanie 'SA/Lu 76/18' do sygnatury 'III SA/Lu 76/18'", out)

    def test_pusta_sygnatura(self):
        self._blad(self._awaria("sygnatura", " "), "podaj sygnaturę")

    def test_zrodlo_siec_pomija_kopie(self):
        with mock.patch.object(cbosa, "baza_otworz", side_effect=AssertionError):
            for argv, strona in ((["szukaj", "RODO"], self.LISTA), (["sygnatura", "SA/Wa 1/20"], self.LISTA),
                                 (["orzeczenie", "8889489BE0"], TestPrawomocnosc.PRAWOMOCNE)):
                d = self._json(_uruchom_main(argv + ["--zrodlo", "siec", "--json"], fetch=strona))
                self.assertEqual(d["pokrycie"], "cbosa")
            self._blad(self._awaria("szukaj", "RODO", "--zrodlo", "siec"), "--zrodlo siec")
            self._blad(_uruchom_main(["orzeczenie", "lu1-1", "--zrodlo", "siec"], fetch=""), "--zrodlo siec")

    def test_bez_kopii(self):
        _uruchom_main(["baza", "usun"])
        d = self._json(_uruchom_main(["szukaj", "RODO", "--json"], fetch=self.LISTA))
        self.assertEqual((d["pokrycie"], d["trafienia_cbosa"], d["trafienia_kopia"], d["stan_kopii"]), ("cbosa", 3, None, None))
        self.assertEqual((d["wyniki"][0]["numer"], d["wyniki"][0]["w_kopii"]), ("wa1-1", None))
        _, out, _ = _uruchom_main(["szukaj", "RODO"], fetch=self.LISTA)
        self.assertNotIn("kopi", out)
        self._blad(self._awaria("szukaj", "RODO"), "baza zbuduj", "zapytaj użytkownika o zgodę")
        for argv in (["szukaj", "RODO"], ["sygnatura", "I OSK 1/20"], ["orzeczenie", "lu1-1"], ["orzeczenie", "8889489BE0"]):
            self._blad(self._bez_sieci(*argv, "--zrodlo", "kopia"), "wymaga lokalnej kopii", "zgodę")
        self._blad(self._bez_sieci("orzeczenie", "lu1-1"), "Nieprawidłowy doc_id", "`numer` rekordu", "zgodę")

    # ── wiek kopii i --strict ──
    def test_wiek_kopii(self):
        lista = ["szukaj", "opłata targowa"]
        with self._dzis(31):  # 8 dni: jeszcze bez ostrzeżenia
            self.assertNotIn("baza aktualizuj", self._awaria(*lista)[1])
        for dzien, miesiac, rok, strict in ((1, 1, 2027, 0), (6, 1, 2027, 0), (7, 1, 2027, 2)):  # 9, 14 i 15 dni
            with self.subTest(dzien), self._dzis(dzien, miesiac, rok):
                for wynik in (self._awaria(*lista), self._awaria("sygnatura", "III SA/Lu 76/18"),
                              self._bez_sieci("orzeczenie", "lu1-1"), _uruchom_main(lista, fetch=self.LISTA),
                              _uruchom_main(lista, fetch=self.ZERO)):
                    self.assertEqual(wynik[0], 0)
                    self.assertIn("Odśwież ją: baza aktualizuj", wynik[1])
                for wynik in (self._awaria(*lista, "--strict"), self._awaria("sygnatura", "III SA/Lu 76/18", "--strict"),
                              _uruchom_main(lista + ["--strict"], fetch=self.ZERO)):
                    self.assertEqual(wynik[0], strict, wynik[2])
                # wynik z CBOSA nie zależy od wieku kopii
                self.assertEqual(_uruchom_main(lista + ["--strict"], fetch=self.LISTA)[0], 0)

    def test_wiek_nieustalony_jak_przekroczony(self):
        for klucz, wartosc in (("data_stanu", ""), ("data_stanu_z", "data pliku"), ("data_stanu", "2027-06-01")):
            self._zbuduj()
            with contextlib.closing(sqlite3.connect(self.gotowa)) as con:
                con.execute("INSERT OR REPLACE INTO stan VALUES (?, ?)", (klucz, wartosc))
                con.commit()
            with self.subTest(klucz=klucz, wartosc=wartosc):
                self.assertIn("w nieustalonym wieku", self._awaria("szukaj", "opłata")[1])
                self._blad(self._awaria("szukaj", "opłata", "--strict"), "strict", "NIE jest brak")

    def test_kopia_bez_nowych_kluczy_stanu(self):
        with contextlib.closing(sqlite3.connect(self.gotowa)) as con:
            con.execute("DELETE FROM stan WHERE klucz IN ('data_stanu_z', 'najnowsze_orzeczenie', 'sprawy_bez_orzeczen')")
            con.commit()
        self.assertEqual(_uruchom_main(["baza", "stan"])[0], 0)
        self.assertEqual(self._awaria("szukaj", "opłata", "--strict")[0], 0)
        self.assertEqual(self._bez_sieci("orzeczenie", "lu1-1")[0], 0)

    # ── awaria kopii nie psuje wyniku z sieci ──
    def test_uszkodzona_kopia(self):
        self._uszkodz()
        for argv in (["szukaj", "opłata"], ["sygnatura", "SA/Wa 1/20"]):
            with self.subTest(argv):
                d = self._json(_uruchom_main(argv + ["--json"], fetch=self.LISTA))
                self.assertEqual((d["pokrycie"], d["total"], len(d["wyniki"]), d["stan_kopii"]), ("cbosa", 3, 4, None))
                self.assertIn("lokalnej kopii bazy NSA nie użyto", d["uwaga"])
                self.assertEqual(_uruchom_main(argv, fetch=self.LISTA)[1].splitlines()[0],
                                 "Pokrycie: CBOSA — wyszukiwarka w sieci")
                kod, _, err = _uruchom_main(argv, fetch=self.ZERO)
                self.assertEqual(kod, 1)  # zero potwierdziła CBOSA, a kopia nie umie policzyć
                self.assertIn("Lokalnej kopii bazy NSA nie sprawdzono", err)
                self._blad(self._awaria(*argv), "HTTP 503", "Lokalna kopia też nie odpowie")
        self.assertEqual(_uruchom_main(["orzeczenie", "8889489BE0"], fetch=TestPrawomocnosc.PRAWOMOCNE)[0], 0)
        self._blad(self._bez_sieci("orzeczenie", "lu1-1"), "jest uszkodzona")

    def test_plik_kopii_nie_do_otwarcia(self):
        with open(self.gotowa, "wb") as f:
            f.write(b"to nie jest SQLite" * 100)
        kod, out, err = _uruchom_main(["szukaj", "opłata"], fetch=self.LISTA)
        self.assertEqual((kod, out.splitlines()[0]), (0, "Pokrycie: CBOSA — wyszukiwarka w sieci"))
        self.assertIn("pomijam lokalną kopię", err)
        with mock.patch.object(cbosa, "baza_otworz", side_effect=OSError("dysk odłączony")):
            self.assertEqual(_uruchom_main(["szukaj", "opłata"], fetch=self.LISTA)[0], 0)

    def test_uszkodzona_kopia_a_sygnatura_w_pamieci(self):
        _uruchom_main(["orzeczenie", "8889489BE0"], fetch=TestPrawomocnosc.PRAWOMOCNE)
        self._uszkodz()
        d = self._json(self._awaria("sygnatura", "II FSK 2870/18", "--json"))
        self.assertEqual((d["pokrycie"], d["wyniki"][0]["doc_id"]), ("pamiec", "8889489BE0"))

    # ── pamięć podręczna + kopia ──
    def test_sygnatura_z_kopii_i_pamieci(self):
        for doc, numer in (("1A1A1A1A1A", "lu1-1"), ("9999AAAA99", "lu1-9")):  # pierwsze jest w kopii, drugie nie
            strona = self._strona(numer, "III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24")
            self.assertEqual(_uruchom_main(["orzeczenie", doc], fetch=strona)[0], 0)
        d = self._json(self._awaria("sygnatura", "III SA/Lu 76/18", "--json"))
        self.assertEqual([(p["numer"], p["doc_id"], p["w_kopii"], "pamiec_pobrano" in p) for p in d["wyniki"]],
                         [("lu1-1", None, True, False), ("lu1-9", "9999AAAA99", False, True)])
        self.assertEqual((d["pokrycie"], d["trafienia_kopia"]), ("kopia", 1))
        _, out, _ = self._awaria("sygnatura", "III SA/Lu 76/18")
        self.assertRegex(out, r"\[9999AAAA99\] .*\(z pamięci podręcznej, pobrano \d{4}-\d\d-\d\d\)")
        d = self._json(self._awaria("sygnatura", "III SA/Lu 76/18", "--json", "--strict"))
        self.assertEqual([p["numer"] for p in d["wyniki"]], ["lu1-1"])  # strict nie zwraca treści z pamięci
        _uruchom_main(["orzeczenie", "8889489BE0"], fetch=TestPrawomocnosc.PRAWOMOCNE)  # sygnatury nie ma w kopii
        kod, out, _ = self._awaria("sygnatura", "II FSK 2870/18")
        self.assertEqual(kod, 0)
        self.assertIn("(np. orzeczenie 8889489BE0)", out)
        self._blad(self._awaria("sygnatura", "II FSK 2870/18", "--strict"), "NIEPOTWIERDZONY")

    # ── orzeczenie ──
    @staticmethod
    def _strona(numer, tytul="III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24", oznaczenie="orzeczenie prawomocne"):
        return f'<table id="tab_{numer}">' + TestPrawomocnosc._html("2018-04-24", oznaczenie, sygnatura=tytul, powiazane=False)

    def test_orzeczenie_po_numerze_bez_sieci(self):
        for argv in (["orzeczenie", "lu1-1"], ["orzeczenie", "lu1-1", "--zrodlo", "kopia"]):
            kod, out, _ = self._bez_sieci(*argv)
            self.assertEqual(kod, 0)
            linie = out.splitlines()
            self.assertTrue(linie[0].startswith("Pokrycie: LOKALNA KOPIA bazy NSA, stan na 2026-12-23 (4 dni) — "))
            self.assertIn("prawomocność NIEPOTWIERDZONA", linie[1])
            self.assertIn("orzeczenie lu1-1 --potwierdz", linie[1])
            for fragment in ("# III SA/Lu 76/18 - Wyrok WSA w Lublinie z 2018-04-24   [lu1-1]",
                             "Prawomocność: NIEPOTWIERDZONA — archiwum NSA jej nie zawiera",
                             f"Źródło: CBOSA (NSA), plik bazy z dnia 2026-12-23 ({NAZWA_ARCHIWUM})",
                             "↳ powiązane: [nsa5-1]  II FSK 5/19 - Wyrok NSA z 2021-02-10", "↳ powiązane: I OZ 9/19",
                             "powiązany jest wyrok NSA (II FSK 5/19 - Wyrok NSA z 2021-02-10 → orzeczenie nsa5-1)",
                             "## Tezy\nOpłata targowa", "Interpretacji indywidualnej nie wydano."):
                self.assertIn(fragment, out)
        d = self._json(self._bez_sieci("orzeczenie", "lu1-1", "--json"))
        self.assertEqual((d["pokrycie"], d["numer"], d["doc_id"], d["prawomocne"], d["prawomocnosc_potwierdzona"]),
                         ("kopia", "lu1-1", None, None, False))
        self.assertEqual(d["stan_kopii"]["data_stanu"], "2026-12-23")

    def test_ostrzezenie_o_wyroku_nsa_z_powiazania_odwrotnego(self):
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [
            _sprawa("w", "I SA/Wa 1/15"), _orzecz("w-1"),
            _sprawa("n", "I OSK 1/16", NSA, sygn_powiazane="I SA/Wa 1/15"), _orzecz("n-1", "2018-01-01", NSA)]}),
            "2027-01-03_pełna_baza.tgz")
        kod, out, _ = self._bez_sieci("orzeczenie", "w-1")
        self.assertEqual(kod, 0)
        self.assertIn("powiązany jest wyrok NSA (I OSK 1/16 - Wyrok NSA z 2018-01-01 → orzeczenie n-1)", out)

    def test_doc_id_przy_awarii_podpowiada_kopie(self):
        podpowiedz = "plik NSA nie zawiera doc_id"
        self._blad(self._awaria("orzeczenie", "8889489BE0"), "HTTP 503", podpowiedz, 'sygnatura "<sygnatura>"',
                   "szukaj --sygnatura", "orzeczenie <numer>")
        self._blad(_uruchom_main(["orzeczenie", "8889489BE0"], opener_blad=self.AWARIA, env={"CBOSA_BEZ_PAMIECI": "1"}),
                   podpowiedz)
        _uruchom_main(["baza", "usun"])
        wynik = self._awaria("orzeczenie", "8889489BE0")
        self._blad(wynik, "HTTP 503", "też nie ma tego orzeczenia")
        self.assertNotIn(podpowiedz, wynik[2])

    def test_orzeczenie_z_kopii_bez_uzasadnienia(self):
        _, out, _ = self._bez_sieci("orzeczenie", "wa2-1")
        self.assertIn("w kopii orzeczenie nie ma uzasadnienia — mogło zostać opublikowane po 2026-12-23", out)
        self.assertIn("## Zdanie odrębne\nZdanie odrębne sędziego.", out)
        self._blad(self._bez_sieci("orzeczenie", "wa2-1", "--fragment", "skarga"), "nie ma uzasadnienia", "NIE jest brak")

    def test_fragment_na_kopii(self):
        kod, out, _ = self._bez_sieci("orzeczenie", "lu1-1", "--fragment", "indywidualnej")
        self.assertEqual(kod, 0)
        self.assertIn("(okna: 1", out)
        self._blad(self._bez_sieci("orzeczenie", "lu1-1", "--fragment", "zzz"), "NIE jest brak")

    def test_numeru_nie_ma_w_kopii(self):
        self._blad(self._bez_sieci("orzeczenie", "lu9-9"), "nie ma w lokalnej kopii", "stan na 2026-12-23",
                   "nie znaczy, że orzeczenie nie istnieje")

    def test_doc_id_czy_numer(self):
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [_sprawa("bd12345", "I SA/Bd 1/20"), _orzecz("bd12345")]}))
        self.assertIn("[bd12345]", self._bez_sieci("orzeczenie", "bd12345")[1])
        for podany in ("BD12345", "bd99999", "8889489be0"):  # inna pisownia, brak w kopii, doc_id małymi literami
            kod, out, _ = _uruchom_main(["orzeczenie", podany], fetch=self._siec(
                **{podany.upper(): TestPrawomocnosc.PRAWOMOCNE}))
            self.assertEqual((kod, self.zadania), (0, ["/doc/" + podany.upper()]))
            self.assertTrue(out.startswith("Pokrycie: CBOSA — strona orzeczenia"))
        self._blad(self._bez_sieci("orzeczenie", "8889489BE0", "--zrodlo", "kopia"), "doc_id strony CBOSA")

    def test_potwierdz_udane(self):
        siec = {"1A1A1A1A1A": self._strona("lu1-1")}
        for opcja in ("--potwierdz", "--strict"):
            kod, out, err = _uruchom_main(["orzeczenie", "lu1-1", opcja], fetch=self._siec(self.LUBLIN, **siec))
            self.assertEqual((kod, self.zadania), (0, ["/cbo/search", "/doc/1A1A1A1A1A"]), err)  # nie pierwsza pozycja
            self.assertTrue(out.startswith("Pokrycie: CBOSA — strona orzeczenia w sieci + LOKALNA KOPIA"))
            self.assertIn("Prawomocność: prawomocne", out)
            self.assertIn("/doc/1A1A1A1A1A", out)
        d = self._json(_uruchom_main(["orzeczenie", "lu1-1", "--potwierdz", "--json"], fetch=self._siec(self.LUBLIN, **siec)))
        self.assertEqual((d["pokrycie"], d["prawomocne"], d["prawomocnosc_potwierdzona"], d["numer"], d["doc_id"]),
                         ("cbosa+kopia", True, True, "lu1-1", "1A1A1A1A1A"))
        self.assertEqual(cbosa._pamiec_czytaj("numer", "lu1-1")[0][0]["doc_id"], "1A1A1A1A1A")
        # później, już bez sieci: prawomocność z pamięci tylko jako informacja
        d = self._json(self._bez_sieci("orzeczenie", "lu1-1", "--json"))
        self.assertIs(d["prawomocnosc_z_pamieci"]["prawomocne"], True)
        self.assertEqual((d["prawomocne"], d["prawomocnosc_potwierdzona"]), (None, False))
        self.assertIn("nie potwierdzenie", d["uwaga"])

    def test_potwierdz_na_dalszej_stronie(self):
        puste = _lista_cbosa(12, _pozycja_cbosa("lu1-9", "9999AAAA99", "III SA/Lu 76/18 - Wyrok WSA w Lublinie"))
        zadania = []

        def fetch(path, data=None):
            zadania.append(path)
            return {"/cbo/search": puste, "/cbo/find?p=2": self.LUBLIN}.get(path) or self._strona("lu1-1")
        self.assertEqual(_uruchom_main(["orzeczenie", "lu1-1", "--potwierdz"], fetch=fetch)[0], 0)
        self.assertEqual(zadania, ["/cbo/search", "/cbo/find?p=2", "/doc/1A1A1A1A1A"])

    def test_potwierdz_nieudane(self):
        inny = _lista_cbosa(1, _pozycja_cbosa("lu1-9", "9999AAAA99", "III SA/Lu 76/18 - Wyrok WSA w Lublinie"))

        def gone(path, data=None):
            if path.startswith("/doc/"):
                raise SystemExit("BŁĄD: nie ma orzeczenia o id")
            return self.LUBLIN
        przypadki = {"nie ma rekordu lu1-1": {"fetch": inny}, "trafień: 0": {"fetch": self.ZERO},
                     "HTTP 503": {"opener_blad": self.AWARIA}, "nie ma orzeczenia o id": {"fetch": gone},
                     "ma numer rekordu lu1-9, a nie lu1-1": {
                         "fetch": self._siec(self.LUBLIN, **{"1A1A1A1A1A": self._strona("lu1-9")})},
                     "nie udało się rozpoznać strony": {"fetch": self._siec(self.LUBLIN, **{"1A1A1A1A1A": "<html/>"})}}
        for powod, kw in przypadki.items():
            with self.subTest(powod):
                kod, out, _ = _uruchom_main(["orzeczenie", "lu1-1", "--potwierdz"], **kw)
                self.assertEqual(kod, 0)
                self.assertTrue(out.startswith("Pokrycie: LOKALNA KOPIA"))
                self.assertIn("potwierdzenie w CBOSA nie powiodło się", out)
                self.assertIn(powod, out)
                d = self._json(_uruchom_main(["orzeczenie", "lu1-1", "--potwierdz", "--json"], **kw))
                self.assertIs(d["prawomocnosc_potwierdzona"], False)
                self._blad(_uruchom_main(["orzeczenie", "lu1-1", "--strict"], **kw), powod, "bez --strict")

    def test_potwierdz_nieprawomocne_i_bez_oznaczenia(self):
        for oznaczenie, prawomocne in (("orzeczenie nieprawomocne", False), ("&nbsp;", None)):
            siec = self._siec(self.LUBLIN, **{"1A1A1A1A1A": self._strona("lu1-1", oznaczenie=oznaczenie)})
            d = self._json(_uruchom_main(["orzeczenie", "lu1-1", "--potwierdz", "--json"], fetch=siec))
            self.assertEqual((d["prawomocne"], d["prawomocnosc_potwierdzona"]), (prawomocne, prawomocne is not None))
            self._blad(_uruchom_main(["orzeczenie", "lu1-1", "--strict"], fetch=siec), "strict")

    def test_potwierdz_bez_sygnatury_i_sprzeczne_opcje(self):
        _, out, _ = self._bez_sieci("orzeczenie", "sierota9", "--potwierdz")
        self.assertIn("nie zna sygnatury", out)
        for opcja in ("--potwierdz", "--strict"):
            self._blad(self._bez_sieci("orzeczenie", "lu1-1", opcja, "--zrodlo", "kopia"), "zabrania pytać sieć")

    def test_orzeczenie_po_doc_id_bez_zmian(self):
        d = self._json(_uruchom_main(["orzeczenie", "8889489BE0", "--json"], fetch=TestPrawomocnosc.PRAWOMOCNE))
        self.assertEqual((d["pokrycie"], d["prawomocnosc_potwierdzona"], "stan_kopii" in d), ("cbosa", True, False))
        d = self._json(self._awaria("orzeczenie", "8889489BE0", "--json"))
        self.assertEqual((d["pokrycie"], d["prawomocnosc_potwierdzona"]), ("pamiec", False))

    def test_powiazane_bez_doc_id_w_uwagach_i_strict(self):
        d = {"sygnatura": None, "numer": "x1-1", "doc_id": None, "url": None, "tytul": "I SA/Wa 1/20 - Wyrok WSA",
             "powiazane": [{"opis": "II FSK 5/19 - Wyrok NSA", "numer": "nsa5-1"}, {"opis": "I OZ 9/19"}]}
        self.assertIn("→ orzeczenie nsa5-1; I OZ 9/19", cbosa._uwaga_o_prawomocnosci({**d, "prawomocne": False}))
        self.assertIn("→ orzeczenie nsa5-1", cbosa._uwaga_o_prawomocnosci({**d, "prawomocne": True}))
        for prawomocne in (False, None):
            with self.assertRaises(SystemExit):
                cbosa._sprawdz_prawomocnosc_strict(mock.Mock(strict=True), {**d, "prawomocne": prawomocne})

    def test_nieudany_tls_nie_oznacza_tresci_z_kopii(self):
        def bez_tls(path, data=None):
            cbosa._transport_tls_verified = False
            raise cbosa.VerificationUnknown("zerwane")
        for argv in (["szukaj", "opłata"], ["orzeczenie", "lu1-1", "--potwierdz"]):
            self.assertIs(self._json(_uruchom_main(argv + ["--json"], fetch=bez_tls))["transport_tls_verified"], True)


class TestZdanieOdrebne(_TestBazy):
    """Budowa sekcji jak na żywej stronie /doc/068227B7CA (FSK 1107/04, 28.12.2026): czwarta sekcja obok trzech znanych."""

    ZDANIE = "Zdanie odrębne Sędziego do wyroku w sprawie FSK 1107/04.\nNie podzielam poglądu większości."

    @staticmethod
    def _strona(*sekcje, organ="Dyrektor Izby Skarbowej"):
        wiersze = "".join(f'''<tr class="niezaznaczona"><td class="info-list-label-uzasadnienie" colspan="2">
            <div class="lista-label">{nazwa}</div>
            <span class="info-list-value-uzasadnienie"> <P>{tresc}</P></span></td></tr>''' for nazwa, tresc in sekcje)
        return f'''<TITLE>FSK 1107/04 - Wyrok NSA z 2005-01-11</TITLE><table class="info-list"><tr class="niezaznaczona">
            <td class="info-list-label"><table class="noborder-tab"><tr><td class="lista-label">Skarżony organ</td></tr></table></td>
            <td class="info-list-value">{organ}</td></tr>{wiersze}</table>'''

    TRZY = (("Tezy", "Teza pierwsza."), ("Sentencja", "Oddala skargę."), ("Uzasadnienie", "Skarga jest niezasadna."))
    CZTERY = (*TRZY, ("Zdanie odrębne", "Zdanie odrębne Sędziego do wyroku w sprawie FSK 1107/04.</P><P>Nie podzielam poglądu większości."))
    AWARIA = urllib.error.HTTPError(cbosa.BASE + "/", 503, "Service Unavailable", {}, None)

    def test_strona_z_czterema_sekcjami(self):
        strona = self._strona(*self.CZTERY)
        d = cbosa._orzeczenie(strona, "068227B7CA")
        self.assertEqual((d["tezy"], d["sentencja"], d["uzasadnienie"], d["odrebne"]),
                         ("Teza pierwsza.", "Oddala skargę.", "Skarga jest niezasadna.", self.ZDANIE))
        for kw in ({"fetch": strona}, {"opener_blad": self.AWARIA}):  # z sieci, potem z pamięci podręcznej
            kod, out, err = _uruchom_main(["orzeczenie", "068227B7CA"], **kw)
            self.assertEqual(kod, 0, err)
            self.assertTrue(out.endswith(f"Skarga jest niezasadna.\n\n## Zdanie odrębne\n{self.ZDANIE}\n"), out)
            d = json.loads(_uruchom_main(["orzeczenie", "068227B7CA", "--json"], **kw)[1])
            self.assertEqual(d["odrebne"], self.ZDANIE)

    def test_strona_bez_zdania_odrebnego(self):
        strona = self._strona(*self.TRZY)
        self.assertFalse(cbosa._orzeczenie(strona, "068227B7CA").get("odrebne"))
        for argv in ([], ["--fragment", "skarga"]):
            kod, out, _ = _uruchom_main(["orzeczenie", "068227B7CA", *argv], fetch=strona)
            self.assertEqual(kod, 0)
            self.assertNotIn("danie odrębne", out)

    def test_fragment_mowi_o_zdaniu_odrebnym(self):
        wiersz = f"(orzeczenie ma też zdanie odrębne, {len(self.ZDANIE)} znaków — pełna treść: bez --fragment)"
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [
            _sprawa("a", "FSK 1107/04", NSA), _orzecz("a-1", sad=NSA, uzasadnienie="Skarga jest niezasadna.",
                                                      odrebne=self.ZDANIE.replace("\n", "~"))]}))
        for ident, kw in (("068227B7CA", {"fetch": self._strona(*self.CZTERY)}), ("a-1", {"fetch": ""})):
            with self.subTest(ident):
                kod, out, err = _uruchom_main(["orzeczenie", ident, "--fragment", "niezasadna"], **kw)
                self.assertEqual(kod, 0, err)
                self.assertTrue(out.endswith(wiersz + "\n"), out)
                self.assertNotIn("## Zdanie odrębne", out)
        # fraza tylko ze zdania odrębnego: --fragment szuka wyłącznie w uzasadnieniu
        kod, out, _ = _uruchom_main(["orzeczenie", "068227B7CA", "--fragment", "większości"], fetch=self._strona(*self.CZTERY))
        self.assertEqual((kod, out), (1, ""))

    def test_dwa_organy_w_osobnych_wierszach(self):
        """II FPS 1/19 (doc DE31CB9A88): strona drukuje „~” z bazy; kopia ma to samo pole w dwóch wierszach."""
        organy = "Dyrektor Izby Skarbowej~Dyrektor Izby Administracji Skarbowej"
        strona = self._strona(("Uzasadnienie", "Kwota ~5 zł."), organ=organy)
        d = cbosa._orzeczenie(strona, "DE31CB9A88")
        self.assertEqual(d["metadane"]["Skarżony organ"], organy.replace("~", "\n"))
        self.assertEqual(d["uzasadnienie"], "Kwota ~5 zł.")  # poza tym polem znak zostaje
        self._zbuduj(_archiwum({"data-1.jsonl.gz": [_sprawa("a", "II FPS 1/19", NSA, rodzaj_organu=organy), _orzecz("a-1")]}))
        self.assertEqual(cbosa.baza_orzeczenie(self._con(), "a-1")["metadane"]["Skarżony organ"], d["metadane"]["Skarżony organ"])
        self.assertIn("Skarżony organ: Dyrektor Izby Skarbowej | Dyrektor Izby Administracji Skarbowej",
                      _uruchom_main(["orzeczenie", "DE31CB9A88"], fetch=strona)[1])


class TestPomoc(unittest.TestCase):
    def _pomoc(self, *argv):
        bufor = io.StringIO()
        with mock.patch.object(sys, "argv", ["cbosa.py", *argv]), contextlib.redirect_stdout(bufor), \
                self.assertRaises(SystemExit) as e:
            cbosa.main()
        self.assertEqual(e.exception.code, 0)
        return " ".join(bufor.getvalue().split())

    def test_opisy_podkomend(self):
        pomoc = self._pomoc("--help")
        for opis in ("wyszukiwanie orzeczeń: fraza i filtry", "pełna treść orzeczenia po doc_id", "orzeczenia o podanej sygnaturze"):
            self.assertIn(opis, pomoc)
        self.assertIn("tekst w cudzysłowie to kolejne słowa", self._pomoc("szukaj", "--help"))


class TestPokrycie(unittest.TestCase):
    """Każdy wynik mówi, skąd pochodzi: pierwszy wiersz wydruku i klucz JSON `pokrycie`."""

    PRZYPADKI = ((["szukaj", "RODO"], TestWyniki.HTML, "Pokrycie: CBOSA — wyszukiwarka w sieci"),
                 (["sygnatura", "II FSK 2870/18"], TestWyniki.HTML, "Pokrycie: CBOSA — wyszukiwarka w sieci"),
                 (["orzeczenie", "8889489BE0"], TestPrawomocnosc.PRAWOMOCNE,
                  "Pokrycie: CBOSA — strona orzeczenia w sieci"))

    def test_tekst_i_json(self):
        for argv, strona, wiersz in self.PRZYPADKI:
            with self.subTest(argv=argv):
                kod, out, _ = _uruchom_main(argv, fetch=strona)
                self.assertEqual((kod, out.splitlines()[0]), (0, wiersz))
                kod, out, _ = _uruchom_main(argv + ["--json"], fetch=strona)
                self.assertEqual((kod, json.loads(out)["pokrycie"]), (0, "cbosa"))

    def test_pokrycie_przed_uwaga_o_transporcie(self):
        for argv, strona, wiersz in self.PRZYPADKI:
            def bez_tls(path, data=None, strona=strona):
                cbosa._transport_tls_verified = False
                return strona
            with self.subTest(argv=argv):
                _, out, _ = _uruchom_main(argv, fetch=bez_tls)
                self.assertTrue(out.startswith(wiersz + "\nUWAGA: transport TLS nie został"), out[:200])


class TestPamiec(unittest.TestCase):
    """Pamięć podręczna: zapas na awarię CBOSA, nigdy wyszukiwanie i nigdy dowód braku (kod 1)."""

    DOC, SYGN = "8889489BE0", "II FSK 2870/18"
    AWARIA = urllib.error.HTTPError(cbosa.BASE + "/", 503, "Service Unavailable", {}, None)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dane = os.path.join(tmp.name, "dane")  # nie istnieje: tworzy go dopiero zapis
        self.plik = os.path.join(self.dane, "pamiec.sqlite")

    def _pobierz(self, doc=DOC, strona=TestPrawomocnosc.PRAWOMOCNE, env=None, dane=None):
        kod, out, err = _uruchom_main(["orzeczenie", doc], fetch=strona, env=env, dane=dane or self.dane)
        self.assertEqual(kod, 0, err)
        return out

    def _awaria(self, argv, env=None, dane=None):
        return _uruchom_main(argv, opener_blad=self.AWARIA, env=env, dane=dane or self.dane)

    def _sql(self, zapytanie, *parametry):
        baza = sqlite3.connect(self.plik)
        try:
            with baza:
                return baza.execute(zapytanie, parametry).fetchall()
        finally:
            baza.close()

    # ── zapis ──
    def test_zapis_po_pobraniu(self):
        self._pobierz(strona='<table id="tab_lu1-2">' + TestPrawomocnosc.PRAWOMOCNE)
        (doc, sygn, numer, pobrano), = self._sql("SELECT doc_id, sygnatura, numer, pobrano FROM orzeczenia")
        self.assertEqual((doc, sygn, numer), (self.DOC, self.SYGN, "lu1-2"))
        self.assertRegex(pobrano, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_wpis_powstaje_takze_gdy_strict_blokuje_nieprawomocne(self):
        kod, _, _ = _uruchom_main(["orzeczenie", "109C7D1883", "--strict"],
                                  fetch=TestPrawomocnosc.NIEPRAWOMOCNE, dane=self.dane)
        self.assertEqual(kod, 2)
        self.assertEqual(self._sql("SELECT COUNT(*) FROM orzeczenia"), [(1,)])

    def test_bez_zapisu_przy_niezweryfikowanym_tls(self):
        def bez_tls(path, data=None):
            cbosa._transport_tls_verified = False
            return TestPrawomocnosc.PRAWOMOCNE
        self._pobierz(strona=bez_tls)
        self._pobierz(env={"CBOSA_INSECURE_TLS": "1"})  # sama zgoda na obniżenie też wystarcza
        self.assertFalse(os.path.exists(self.dane))

    def test_bez_zapisu_strony_nierozpoznanej_i_przy_wylaczniku(self):
        kod, _, _ = _uruchom_main(["orzeczenie", self.DOC], fetch="<html>Błąd</html>", dane=self.dane)
        self.assertEqual(kod, 2)
        self._pobierz(env={"CBOSA_BEZ_PAMIECI": "1"})
        self._pobierz(env={"CBOSA_PAMIEC_MB": "0"})
        self.assertFalse(os.path.exists(self.dane))

    def test_wyszukiwanie_niczego_nie_zapisuje(self):
        _uruchom_main(["szukaj", "RODO"], fetch=TestWyniki.HTML, dane=self.dane)
        _uruchom_main(["sygnatura", self.SYGN], fetch=TestWyniki.HTML, dane=self.dane)
        self.assertFalse(os.path.exists(self.dane))

    def test_limit_usuwa_najstarsze(self):
        for i, doc in enumerate(("AAAAAA", "BBBBBB", "CCCCCC")):
            self._pobierz(doc)
            self._sql("UPDATE orzeczenia SET pobrano = ? WHERE doc_id = ?", f"2026-01-0{3 - i}T00:00:00Z", doc)
        rozmiar, = self._sql("SELECT MAX(rozmiar) FROM orzeczenia")[0]
        mb = str(rozmiar * 2.5 / 1024 / 1024)  # mieszczą się dwa wpisy
        self._pobierz("DDDDDD", env={"CBOSA_PAMIEC_MB": mb})
        self.assertEqual(self._sql("SELECT doc_id FROM orzeczenia ORDER BY doc_id"), [("AAAAAA",), ("DDDDDD",)])

    def test_nieczytelny_limit_to_domyslny(self):
        for wartosc in ("dużo", "nan", "inf", ""):
            with mock.patch.dict(os.environ, {"CBOSA_PAMIEC_MB": wartosc}):
                self.assertEqual(cbosa._limit_pamieci(), 200 * 1024 * 1024, wartosc)

    def test_ponowne_pobranie_zastepuje_wpis(self):
        self._pobierz()
        self._sql("UPDATE orzeczenia SET pobrano = '2020-01-01T00:00:00Z'")
        self._pobierz()
        (pobrano,), = self._sql("SELECT pobrano FROM orzeczenia")
        self.assertGreater(pobrano, "2026")

    # ── odczyt awaryjny: orzeczenie ──
    def _z_data(self, **kw):
        self._pobierz(**kw)
        self._sql("UPDATE orzeczenia SET pobrano = '2026-03-04T05:06:07Z'")

    def test_orzeczenie_z_pamieci_tekst(self):
        self._z_data()
        kod, out, _ = self._awaria(["orzeczenie", self.DOC])
        self.assertEqual(kod, 0)
        linie = out.splitlines()
        self.assertEqual(linie[0], "Pokrycie: PAMIĘĆ PODRĘCZNA — tylko orzeczenia pobrane wcześniej; "
                                   "to nie jest wyszukiwanie")
        self.assertTrue(linie[1].startswith("UWAGA: CBOSA niedostępna (awaria po stronie serwera"), linie[1])
        self.assertIn("pobrana 2026-03-04; prawomocność według stanu z tego dnia", linie[1])
        self.assertIn("potwierdź w CBOSA", linie[1])
        self.assertIn("„orzeczenie prawomocne”) — stan z 2026-03-04", out)
        self.assertIn("tekst uzasadnienia", out)

    def test_orzeczenie_z_pamieci_json(self):
        self._z_data(strona=TestPrawomocnosc.NIEPRAWOMOCNE)
        kod, out, _ = self._awaria(["orzeczenie", self.DOC, "--json"])
        d = json.loads(out)
        self.assertEqual((kod, d["pokrycie"], d["pamiec_pobrano"]), (0, "pamiec", "2026-03-04T05:06:07Z"))
        self.assertIn("CBOSA niedostępna", d["uwaga"])
        self.assertIn("ORZECZENIE NIEPRAWOMOCNE", d["uwaga"])  # obie uwagi, żadna nie ginie
        self.assertIn("uzasadnienie", d)

    def test_fragment_z_pamieci_nigdy_nie_daje_kodu_1(self):
        self._pobierz()
        kod, out, _ = self._awaria(["orzeczenie", self.DOC, "--fragment", "tekst uzasadnienia"])
        self.assertEqual(kod, 0)
        kod, out, err = self._awaria(["orzeczenie", self.DOC, "--fragment", "zzz-nie-ma"])
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("NIE jest zweryfikowany brak", err)

    def test_nieistniejacy_doc_id_nie_siega_do_pamieci(self):
        self._pobierz()
        gone = urllib.error.HTTPError(cbosa.BASE + "/doc/" + self.DOC, 410, "Gone", {}, None)
        kod, out, err = _uruchom_main(["orzeczenie", self.DOC], opener_blad=gone, dane=self.dane)
        self.assertEqual((kod, out), (2, ""))
        self.assertIn("nie ma orzeczenia o id", err)

    # ── odczyt awaryjny: sygnatura ──
    def test_sygnatura_z_pamieci(self):
        self._z_data()
        kod, out, _ = self._awaria(["sygnatura", "ii  fsk", "2870/18"])  # wielkość liter i spacje jak w CBOSA
        self.assertEqual(kod, 0)
        self.assertTrue(out.startswith("Pokrycie: PAMIĘĆ PODRĘCZNA"))
        self.assertIn("wyłącznie orzeczenia pobrane wcześniej; to NIE jest wyszukiwanie — inne orzeczenia", out)
        self.assertIn("[8889489BE0]  II FSK 2870/18 - Wyrok NSA z 2021-02-10  (pobrano 2026-03-04)", out)
        kod, out, err = self._awaria(["sygnatura", self.SYGN, "--json"])
        d = json.loads(out)
        self.assertEqual((kod, d["pokrycie"], d["total"]), (0, "pamiec", None))
        self.assertEqual((d["wyniki"][0]["doc_id"], d["wyniki"][0]["pamiec_pobrano"]),
                         (self.DOC, "2026-03-04T05:06:07Z"))
        self.assertIn("NIE jest wyszukiwanie", d["uwaga"])
        self.assertIn("NIE jest wyszukiwanie", err)

    def test_sygnatura_z_pamieci_tylko_pelna(self):
        self._pobierz()
        for niepelna in ("FSK 2870/18", "II FSK 2870", ""):
            kod, out, _ = self._awaria(["sygnatura", niepelna])
            self.assertEqual((kod, out), (2, ""), niepelna)

    # ── strict, brak wpisu, szukaj ──
    def test_strict_blokuje_tresc_z_pamieci(self):
        self._z_data()
        for argv in (["orzeczenie", self.DOC], ["sygnatura", self.SYGN], ["orzeczenie", self.DOC, "--json"]):
            with self.subTest(argv=argv):
                kod, out, err = self._awaria(argv + ["--strict"])
                self.assertEqual((kod, out), (2, ""))
                self.assertIn("treść pobrana 2026-03-04, ale tryb strict jej nie zwraca", err)

    def test_brak_wpisu_to_2_z_dopiskiem(self):
        for istnieje in (False, True):  # brak pliku pamięci i pamięć z innym orzeczeniem
            if istnieje:
                self._pobierz("AAAAAA", strona=TestPrawomocnosc.NIEPRAWOMOCNE)
            for argv in (["orzeczenie", self.DOC], ["sygnatura", self.SYGN]):
                with self.subTest(argv=argv, istnieje=istnieje):
                    kod, out, err = self._awaria(argv)
                    self.assertEqual((kod, out), (2, ""))
                    self.assertIn("HTTP 503", err)
                    self.assertIn("też nie ma tego orzeczenia — to nie oznacza, że ono nie istnieje", err)
                    self.assertIn("To NIE jest brak wyników", err)

    def test_wylacznik_blokuje_tez_odczyt(self):
        self._pobierz()
        kod, _, err = self._awaria(["orzeczenie", self.DOC], env={"CBOSA_BEZ_PAMIECI": "1"})
        self.assertEqual(kod, 2)
        self.assertIn("Pamięci podręcznej nie sprawdzono", err)

    def test_szukaj_nigdy_z_pamieci(self):
        self._pobierz()
        for argv in (["szukaj", "skarga"], ["szukaj", "--sygnatura", self.SYGN, "--json"]):
            with mock.patch.object(cbosa, "_pamiec_czytaj") as czytaj:
                kod, out, err = self._awaria(argv)
            self.assertEqual((kod, out), (2, ""))
            self.assertIn("Pamięć podręczna nie obsługuje wyszukiwania", err)
            czytaj.assert_not_called()

    def test_zero_z_cbosa_nie_siega_do_pamieci(self):
        self._pobierz()
        kod, _, err = _uruchom_main(["sygnatura", self.SYGN], fetch=TestWyniki.HTML_ZERO, dane=self.dane)
        self.assertEqual(kod, 1)
        self.assertNotIn("pamięci", err)

    # ── awarie samej pamięci nie zmieniają wyniku ani kodu ──
    def _sprawdz_odpornosc(self, dane=None):
        oczekiwany = _uruchom_main(["orzeczenie", self.DOC], fetch=TestPrawomocnosc.PRAWOMOCNE)
        wynik = _uruchom_main(["orzeczenie", self.DOC], fetch=TestPrawomocnosc.PRAWOMOCNE, dane=dane or self.dane)
        # bez stderr: Python 3.15 dopisuje tam ResourceWarning po cudzych atrapach HTTPError
        self.assertEqual(wynik[:2], oczekiwany[:2])
        self.assertEqual(oczekiwany[0], 0)

    def test_katalog_niezapisywalny(self):
        os.makedirs(self.dane)
        przeszkoda = os.path.join(self.dane, "plik")
        with open(przeszkoda, "w") as f:
            f.write("x")
        pod_plikiem = os.path.join(przeszkoda, "dane")  # działa też dla roota, w odróżnieniu od chmod
        self._sprawdz_odpornosc(pod_plikiem)
        self.assertEqual(self._awaria(["orzeczenie", self.DOC], dane=pod_plikiem)[0], 2)

    def test_odczyt_z_katalogu_tylko_do_odczytu(self):
        self._pobierz()
        os.chmod(self.plik, 0o400)
        os.chmod(self.dane, 0o500)
        self.addCleanup(os.chmod, self.dane, 0o700)
        self._sprawdz_odpornosc()
        self.assertEqual(self._awaria(["orzeczenie", self.DOC])[0], 0)

    def test_uszkodzony_plik_jest_odtwarzany(self):
        os.makedirs(self.dane)
        with open(self.plik, "wb") as f:
            f.write(b"to nie jest baza sqlite" * 100)
        kod, _, err = self._awaria(["orzeczenie", self.DOC])
        self.assertEqual(kod, 2)
        self.assertIn("nieczytelna", err)
        self._sprawdz_odpornosc()
        self.assertEqual(self._awaria(["orzeczenie", self.DOC])[0], 0)

    def test_zablokowana_baza_nie_jest_kasowana(self):
        self._pobierz("AAAAAA")
        blokada = sqlite3.connect(self.plik, isolation_level=None)
        self.addCleanup(blokada.close)
        blokada.execute("BEGIN EXCLUSIVE")
        self._sprawdz_odpornosc()
        self.assertEqual(self._awaria(["orzeczenie", "AAAAAA"])[0], 2)
        blokada.execute("ROLLBACK")
        self.assertEqual(self._sql("SELECT doc_id FROM orzeczenia"), [("AAAAAA",)])

    def test_brak_sqlite3_i_brak_katalogu_domowego(self):
        with mock.patch.dict(sys.modules, {"sqlite3": None}):
            self._sprawdz_odpornosc()
        with mock.patch.object(cbosa, "_katalog_danych", return_value="~/.prawo-pl-cbosa"), \
                mock.patch.object(cbosa.os, "makedirs") as makedirs:
            self._sprawdz_odpornosc()
            makedirs.assert_not_called()

    def test_katalog_danych(self):
        with mock.patch.dict(os.environ, {"CBOSA_DANE": "/x/y"}):
            self.assertEqual(cbosa._katalog_danych(), "/x/y")
        with mock.patch.dict(os.environ, {"HOME": "/dom", "USERPROFILE": "/dom"}):
            os.environ.pop("CBOSA_DANE")
            self.assertEqual(cbosa._katalog_danych(), "/dom/.prawo-pl-cbosa")


if __name__ == "__main__":
    unittest.main(verbosity=2)
