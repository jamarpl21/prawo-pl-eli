#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline unit tests for uodo.py (no network — `_get`/`_szukaj` are mocked). Run: python3 tools/test_uodo.py"""
import contextlib
import io
import json
import sys
import importlib.util
import pathlib
import unittest
import urllib.error
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "uodo", ROOT / "plugins/prawo-pl-uodo/skills/prawo-pl-uodo/scripts/uodo.py")
uodo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(uodo)


# --- fixtures: shapes copied from the live API (2026-08-23) ---------------------------------
META_BISNODE = {  # ZSPR.421.3.2018: status final, but the fine (pkt 2) annulled by WSA; NSA dismissed cassation
    "refid": "urn:ndoc:gov:pl:uodo:2018:zspr_421_3", "refname": "ZSPR.421.3.2018", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr ZSPR.421.3.2018"}, "title": {"pl": "nakaz … oraz nałożenie kary."},
    "publication": {"status": "final", "inforce": True}, "parts": 1,
    "dates": [
        {"date": "2019-03-15", "use": "announcement", "status": "nonfinal"},
        {"date": "2019-03-26", "use": "publication", "status": "nonfinal"},
        {"date": "2019-12-11", "use": "repealed", "status": "nonfinal", "refid": "urn:ndoc:court:pl:sa:2019:ii_sa-wa_1030"},
        {"date": "2023-09-19", "use": "defended", "status": "final", "refid": "urn:ndoc:court:pl:sa:2021:iii_osk_2538"},
    ]}
META_MORELE = {  # ZSPR.421.2.2019: annulled in full by NSA; API still says inforce=True
    "refid": "urn:ndoc:gov:pl:uodo:2019:zspr_421_2", "refname": "ZSPR.421.2.2019", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr ZSPR.421.2.2019"}, "title": {"pl": "nałożenie kary."},
    "publication": {"status": "repealed", "inforce": True}, "parts": 1,
    "dates": [
        {"date": "2019-09-10", "use": "announcement"}, {"date": "2019-09-19", "use": "publication"},
        {"date": "2020-09-03", "use": "defended", "refid": "urn:ndoc:court:pl:sa:2019:ii_sa-wa_2559"},
        {"date": "2023-02-09", "use": "repealed", "status": "repealed", "refid": "urn:ndoc:court:pl:sa:2021:iii_osk_3945"},
    ]}
META_KONTROLNA = {  # DKN.5131.33.2021: both courts dismissed the complaints — final stays final
    "refid": "urn:ndoc:gov:pl:uodo:2021:dkn_5131_33", "refname": "DKN.5131.33.2021", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5131.33.2021"}, "title": {"pl": "kara."},
    "publication": {"status": "final", "inforce": True}, "parts": 1,
    "dates": [
        {"date": "2022-01-19", "use": "announcement"},
        {"date": "2022-11-15", "use": "defended", "refid": "urn:ndoc:court:pl:sa:2022:ii_sa-wa_546"},
        {"date": "2023-01-23", "use": "publication"},
        {"date": "2026-03-06", "use": "defended", "status": "final", "refid": "urn:ndoc:court:pl:sa:2023:iii_osk_377"},
    ]}
META_NONFINAL = {
    "refid": "urn:ndoc:gov:pl:uodo:2023:dkn_5131_34", "refname": "DKN.5131.34.2023", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5131.34.2023"}, "title": {"pl": "kara."},
    "publication": {"status": "nonfinal", "inforce": True}, "parts": 1,
    "dates": [{"date": "2026-06-13", "use": "announcement"}, {"date": "2026-06-25", "use": "publication"}]}
META_WYROK = {  # court ruling record: parts=0, no body in the portal
    "refid": "urn:ndoc:court:pl:sa:2023:iii_osk_377", "refname": "III OSK 377/23", "kind": "Wyrok",
    "name": {"pl": "Wyrok - Naczelny Sąd Administracyjny"},
    "title": {"pl": "Naczelny Sąd Administracyjny w składzie: … oddala skargę kasacyjną"},
    "publication": {"status": "published", "inforce": True}, "parts": 0,
    "dates": [{"date": "2026-03-06", "use": "announcement", "text": {"pl": "Data orzeczenia"}},
              {"date": "2023-02-21", "use": "other", "text": {"pl": "Data wpływu"}}]}
META_SAD_WSA = {"refid": "urn:ndoc:court:pl:sa:2019:ii_sa-wa_1030", "refname": "II SA/Wa 1030/19",
                "kind": "Wyrok", "name": {"pl": "Wyrok - Wojewódzki Sąd Administracyjny w Warszawie"}, "parts": 0}

HTML_DECYZJI = """<h1>
<span>Decyzja</span>
<span>DKN.1.1.2025</span>
</h1>
<dl class="first_level"><dd><h2 id="B1"><div class="num"></div><div> </div></h2>
<dl class="first_level"><dt class="first_level"></dt><dd id="n0">
<div>Na podstawie art. 104 (<a href=urn:ndoc:pro:pl:durp:2025:1691>Dz. U. z 2025 r. poz. 1691</a>), polegające na:</div><dl>
<dt>a)</dt><dd id="n0:la"><div>niewdrożeniu środków,</div></dd></dl>
<dl><dt>b)</dt><dd id="n0:lb"><div>braku testowania.</div></dd></dl>
</dd></dl></dd></dl>
<dl class="first_level"><dd><h2 id="B2"><div class="num">II.</div><div><span>Uzasadnienie</span></div></h2>
<dl class="first_level"><dt class="first_level">1.</dt><dd id="s1">
<div>Zgodnie z art. 34 u.o.d.o.<sup><a href="#g1">[1]</a></sup>, Prezes UODO jest organem &amp; basta.</div></dd></dl>
<dl class="first_level"><dt class="first_level">2.</dt><dd id="s2"><div>Administrator wyjaśnił, że</div><dl>
<dt>„</dt><dd id="s2:c1"><div><i>W celu zabezpieczenia podjęto środki:</i></div><dl>
<dt>1)</dt><dd id="s2:c1:p1"><div><i>(…),</i></div></dd></dl>
<dl><dt>2)</dt><dd id="s2:c1:p2"><div><i>(…)”</i></div></dd></dl></dd></dl></dd></dl>
</dd></dl>

<div class="glosses">
<div id="g1">[1] <span>Ustawa z dnia 10 maja 2018 r. o ochronie danych osobowych, dalej jako „u.o.d.o.”</span></div>
<div id="g2">[2] <span>Tamże, str. 10, pkt 24.</span></div>
</div>
"""


def _fake_get(odpowiedzi):
    """Zastępuje uodo._get: dopasowanie po fragmencie ścieżki; brak dopasowania = HTTP 404."""
    def f(path, params=None, raw=False, brak_ok=False, **_):
        for klucz, wart in odpowiedzi.items():
            if klucz in path:
                if isinstance(wart, BaseException):
                    raise wart
                return wart
        if brak_ok:
            return None
        raise SystemExit(f"BŁĄD HTTP 404 (nie znaleziono): {path}")
    return f


def _uruchom(argv, odpowiedzi=None, szukaj=None):
    """main() z podmienioną siecią; zwraca (stdout, None) albo (stdout, (kod wyjścia, stderr))."""
    out, err = io.StringIO(), io.StringIO()
    patches = [mock.patch.object(sys, "argv", ["uodo.py"] + argv), contextlib.redirect_stdout(out),
               contextlib.redirect_stderr(err)]
    if odpowiedzi is not None:
        patches.append(mock.patch.object(uodo, "_get", side_effect=_fake_get(odpowiedzi)))
    if szukaj is not None:
        patches.append(mock.patch.object(uodo, "_szukaj", return_value=szukaj))
    kod = None
    with contextlib.ExitStack() as stos:
        for p in patches:
            stos.enter_context(p)
        try:
            uodo.main()
        except SystemExit as e:
            kod = (e.code, err.getvalue())
    return out.getvalue(), kod


class TestRefid(unittest.TestCase):
    def test_sygnatura_dkn(self):
        self.assertEqual(uodo._refid("DKN.5131.9.2025"), "urn:ndoc:gov:pl:uodo:2025:dkn_5131_9")

    def test_sygnatura_dke(self):
        self.assertEqual(uodo._refid("DKE.561.1.2026"), "urn:ndoc:gov:pl:uodo:2026:dke_561_1")

    def test_diakrytyki_transliterowane(self):
        # URN-y portalu są w ASCII: ZSOŚS → zsoss (zweryfikowane na żywym API)
        self.assertEqual(uodo._refid("ZSOŚS.440.259.2019"), "urn:ndoc:gov:pl:uodo:2019:zsoss_440_259")

    def test_urn_przechodzi(self):
        urn = "urn:ndoc:gov:pl:uodo:2025:dkn_5131_9"
        self.assertEqual(uodo._refid(urn), urn)
        self.assertEqual(uodo._refid(urn.upper()), urn)

    def test_bez_roku_exits(self):
        with self.assertRaises(SystemExit):
            uodo._refid("DKN")

    def test_numer_sprawy_rowny_rokowi_zostaje(self):
        # rok = OSTATNI 4-cyfrowy człon; pomijany jest tylko on — dotąd znikał każdy człon równy rokowi
        # (DKN.5130.2025.2025 → …:2025:dkn_5130, bez numeru sprawy)
        self.assertEqual(uodo._refid("DKN.5130.2025.2025"), "urn:ndoc:gov:pl:uodo:2025:dkn_5130_2025")
        self.assertEqual(uodo._refid("DKN.5131.9.2025"), "urn:ndoc:gov:pl:uodo:2025:dkn_5131_9")
        self.assertEqual(uodo._refid("DKN.5130.2024.2020"), "urn:ndoc:gov:pl:uodo:2020:dkn_5130_2024")

    def test_sygnatura_sadowa_to_urn_rekordu_powiazanego(self):
        # D6: 'decyzja "III OSK 377/23"' nie może kończyć się 'Nie umiem zbudować URN'
        self.assertEqual(uodo._refid("III OSK 377/23"), "urn:ndoc:court:pl:sa:2023:iii_osk_377")
        self.assertEqual(uodo._refid("II SA/Wa 1030/19"), "urn:ndoc:court:pl:sa:2019:ii_sa-wa_1030")
        self.assertEqual(uodo._refid("III SA/Łd 147/24"), "urn:ndoc:court:pl:sa:2024:iii_sa-łd_147")
        self.assertEqual(uodo._refid("I C 475/19"), "urn:ndoc:court:pl:sp:2019:i_c_475")


class TestSygnaturaZUrn(unittest.TestCase):
    """Odtwarzanie sygnatury sądowej z refid (zweryfikowane na 171/172 parach refid→refname z indeksu;
    jedyna rozbieżność to literówka portalu 'II SA-Wa 609-20')."""

    def test_wsa(self):
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sa:2019:ii_sa-wa_1030"), "II SA/Wa 1030/19")

    def test_nsa(self):
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sa:2021:iii_osk_3945"), "III OSK 3945/21")

    def test_diakrytyk_i_sufiks_p(self):
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sa:2024:iii_sa-łd_147"), "III SA/Łd 147/24")
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sa:2023:i_ops_1_p_20230515"), "I OPS 1/23")
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sa:2021:iii_osk_6508_p"), "III OSK 6508/21")

    def test_sad_powszechny_i_tsue(self):
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sp:2018:vi_aca_397"), "VI ACa 397/18")
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:pl:sp:2021:iv_pa_10"), "IV Pa 10/21")
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:court:eu:tsue:2022:c_621"), "C-621/22")

    def test_nieznany_urn_bez_zmian(self):
        self.assertEqual(uodo._sygnatura_z_urn("urn:ndoc:pro:pl:durp:2023:1368"), "urn:ndoc:pro:pl:durp:2023:1368")
        self.assertEqual(uodo._sygnatura_z_urn(""), "")


class TestTimespan(unittest.TestCase):
    def test_pusty(self):
        self.assertEqual(uodo._timespan(None, None), ",")

    def test_od(self):
        self.assertEqual(uodo._timespan("2026-01-01", None), "2026-01-01,")

    def test_od_do(self):
        self.assertEqual(uodo._timespan("2026-01-01", "2026-06-30"), "2026-01-01,2026-06-30")


class TestPl(unittest.TestCase):
    def test_dict_pl(self):
        self.assertEqual(uodo._pl({"pl": "tytuł"}), "tytuł")

    def test_dict_bez_pl(self):
        self.assertEqual(uodo._pl({"en": "title"}), "title")

    def test_string(self):
        self.assertEqual(uodo._pl("zwykły"), "zwykły")

    def test_none(self):
        self.assertEqual(uodo._pl(None), "")


class TestDaty(unittest.TestCase):
    def test_announcement_publication(self):
        item = {"dates": [
            {"date": "2025-08-07", "use": "announcement"},
            {"date": "2025-08-27", "use": "publication"},
            {"date": "2025-09-11", "use": "validation"},
        ]}
        d = uodo._daty(item)
        self.assertEqual(d["announcement"], "2025-08-07")
        self.assertEqual(d["publication"], "2025-08-27")
        self.assertEqual(d["validation"], "2025-09-11")

    def test_brak_dat(self):
        self.assertEqual(uodo._daty({}), {})


class TestKontrolaSadowa(unittest.TestCase):
    """D1: wpisy dates[] use=repealed/defended/trial z refid wyroku nie mogą ginąć."""

    def test_bisnode_dwa_wpisy_z_sygnaturami(self):
        k = uodo._kontrola_sadowa(META_BISNODE)
        self.assertEqual([(x["use"], x["date"], x["sygnatura"]) for x in k],
                         [("repealed", "2019-12-11", "II SA/Wa 1030/19"),
                          ("defended", "2023-09-19", "III OSK 2538/21")])
        self.assertIn("UCHYLONA", k[0]["znaczenie"])
        self.assertIn("utrzymana", k[1]["znaczenie"])

    def test_uchylona_mimo_statusu_final(self):
        # częściowe uchylenie (sama kara) — portal zostawia status 'final'
        self.assertTrue(uodo._uchylona(META_BISNODE, uodo._kontrola_sadowa(META_BISNODE)))
        self.assertTrue(uodo._uchylona(META_MORELE, uodo._kontrola_sadowa(META_MORELE)))
        self.assertFalse(uodo._uchylona(META_KONTROLNA, uodo._kontrola_sadowa(META_KONTROLNA)))
        self.assertFalse(uodo._uchylona(META_NONFINAL, uodo._kontrola_sadowa(META_NONFINAL)))

    def test_rekord_sadowy_bez_kontroli(self):
        # 'other' = „Data wpływu" bez refid na rekordzie wyroku — to nie kontrola sądowa
        self.assertEqual(uodo._kontrola_sadowa(META_WYROK), [])

    def test_trial_w_toku(self):
        k = uodo._kontrola_sadowa({"dates": [{"date": "2025-04-10", "use": "trial",
                                              "refid": "urn:ndoc:court:pl:sa:2024:ii_sa-wa_1266"}]})
        self.assertEqual(k[0]["sygnatura"], "II SA/Wa 1266/24")
        # „Rozpatrzenie” = orzeczenie sądu bez oznaczonego wyniku (II SA/Wa 1266/24 to wyrok z dnia wpisu)
        self.assertIn("rozpatrzenie przez sąd", k[0]["znaczenie"])
        self.assertNotIn("w toku", k[0]["znaczenie"])


class TestTekstZHtml(unittest.TestCase):
    """D3: tekst z body.html — numeracja list, odnośniki [n], jeden blok przypisów."""

    def setUp(self):
        self.txt = uodo._tekst_z_html(HTML_DECYZJI)
        self.linie = self.txt.split("\n")

    def test_naglowek_i_etykiety_list(self):
        self.assertEqual(self.linie[0], "Decyzja DKN.1.1.2025")
        self.assertIn("  a) niewdrożeniu środków,", self.linie)
        self.assertIn("  b) braku testowania.", self.linie)
        self.assertIn("1. Zgodnie z art. 34 u.o.d.o.[1], Prezes UODO jest organem & basta.", self.linie)
        self.assertIn("2. Administrator wyjaśnił, że", self.linie)
        self.assertIn("  „W celu zabezpieczenia podjęto środki:", self.linie)
        self.assertIn("    1) (…),", self.linie)
        self.assertIn("    2) (…)”", self.linie)

    def test_naglowek_sekcji_z_numerem_w_jednej_linii(self):
        self.assertIn("II. Uzasadnienie", self.linie)

    def test_przypisy_raz_z_numerami(self):
        self.assertEqual(self.txt.count("Ustawa z dnia 10 maja 2018 r."), 1)
        self.assertIn("[1] Ustawa z dnia 10 maja 2018 r. o ochronie danych osobowych, dalej jako „u.o.d.o.”", self.linie)
        self.assertIn("[2] Tamże, str. 10, pkt 24.", self.linie)
        self.assertIn("Przypisy:", self.linie)

    def test_bez_znacznikow_i_pusty(self):
        self.assertNotIn("<", self.txt)
        self.assertEqual(uodo._tekst_z_html(""), "")


class TestTresc(unittest.TestCase):
    def test_html_ma_pierwszenstwo(self):
        with mock.patch.object(uodo, "_get", side_effect=_fake_get({"body.html": HTML_DECYZJI, "body.txt": "txt"})):
            txt, zrodlo = uodo._tresc("urn:ndoc:gov:pl:uodo:2025:dkn_1_1")
        self.assertEqual(zrodlo, "body.html")
        self.assertIn("[1] Ustawa", txt)

    def test_awaryjnie_body_txt(self):
        with mock.patch.object(uodo, "_get", side_effect=_fake_get({"body.txt": "  tekst z txt  "})):
            self.assertEqual(uodo._tresc("urn:ndoc:gov:pl:uodo:2025:dkn_1_1"), ("tekst z txt", "body.txt"))


class TestWiersz(unittest.TestCase):
    def _wiersz(self, item):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            uodo._wiersz(item)
        return out.getvalue()

    def test_orzeczenie_sadu_bez_strzalki_decyzja(self):
        # D6: 200/700 rekordów to wyroki bez treści — nie reklamuj '→ decyzja'
        w = self._wiersz(META_WYROK)
        self.assertNotIn("→ decyzja", w)
        self.assertIn('prawo-pl-cbosa sygnatura "III OSK 377/23"', w)
        self.assertIn("status: published (rekord niebędący decyzją)", w)

    def test_decyzja_uchylona_ma_marker(self):
        w = self._wiersz(META_BISNODE)
        self.assertIn("→ decyzja ZSPR.421.3.2018", w)
        self.assertIn("kontrola sądowa: UCHYLONA (w całości lub w części) — II SA/Wa 1030/19 (2019-12-11)", w)
        w = self._wiersz(META_MORELE)
        self.assertIn("status: repealed (UCHYLONA)", w)

    def test_inne_rekordy_powiazane(self):
        self.assertIn("prawo-pl-eli", self._wiersz({"refid": "urn:ndoc:pro:pl:durp:2023:1368", "refname": "Dz.U. 2023 poz. 1368"}))
        self.assertIn("prawo-eu-eurlex", self._wiersz({"refid": "urn:ndoc:court:eu:tsue:2022:c_621", "refname": "62022CJ0621"}))


class TestFragmenty(unittest.TestCase):
    def test_okno_wokol_frazy(self):
        txt = ("X" * 50) + "KARA" + ("Y" * 50)
        spans = uodo._fragmenty(txt, "kara")
        self.assertEqual(len(spans), 1)
        self.assertIn("KARA", txt[spans[0][0]:spans[0][1]])

    def test_brak_trafien(self):
        self.assertEqual(uodo._fragmenty("dowolny tekst", "nie ma"), [])


class TestFlagaJson(unittest.TestCase):
    """--json musi działać także PO komendzie — modele piszą flagi właśnie tam."""

    ARGV = ["szukaj"]

    def _parsuj(self, argv):
        """Uruchamia main() z podmienionym cmd_szukaj — parsowanie bez wykonania (bez sieci)."""
        zlapane = {}
        oryg_argv, oryg_cmd = sys.argv, uodo.cmd_szukaj
        uodo.cmd_szukaj = lambda a: zlapane.update(vars(a))
        sys.argv = ["silnik.py"] + argv
        try:
            uodo.main()
        finally:
            sys.argv, uodo.cmd_szukaj = oryg_argv, oryg_cmd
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

    def test_pub_od_do(self):
        a = self._parsuj(self.ARGV + ["--pub-od", "2026-01-01", "--pub-do", "2026-03-31"])
        self.assertEqual((a["pub_od"], a["pub_do"]), ("2026-01-01", "2026-03-31"))


class TestDecyzja(unittest.TestCase):
    SIEC_BISNODE = {"zspr_421_3/meta.json": META_BISNODE, "ii_sa-wa_1030/meta.json": META_SAD_WSA,
                    "body.html": HTML_DECYZJI}

    def test_uchylona_naglowek_kontrola_i_inforce_z_zastrzezeniem(self):
        out, kod = _uruchom(["decyzja", "ZSPR.421.3.2018"], self.SIEC_BISNODE)
        self.assertIsNone(kod)
        self.assertTrue(out.startswith("!!! DECYZJA UCHYLONA PRZEZ SĄD (w całości lub w części)"))
        self.assertIn('prawo-pl-cbosa sygnatura "II SA/Wa 1030/19"', out)
        self.assertIn("## Kontrola sądowa", out)
        self.assertIn("2019-12-11  UCHYLONA (w całości lub w części)  Wyrok - Wojewódzki Sąd Administracyjny w Warszawie, II SA/Wa 1030/19", out)
        self.assertIn("2023-09-19  utrzymana (oddalono skargę)  III OSK 2538/21", out)  # bez meta sądu: sygnatura z URN
        self.assertIn("publication.inforce wg API: tak (pole nie odzwierciedla uchylenia)", out)
        self.assertNotIn("w obrocie: tak", out)
        self.assertIn("źródło: body.html", out)
        self.assertIn("[1] Ustawa z dnia 10 maja 2018 r.", out)

    def test_strict_blokuje_uchylona_takze_json(self):
        for argv in (["--strict", "decyzja", "ZSPR.421.3.2018"], ["decyzja", "ZSPR.421.3.2018", "--strict", "--json"]):
            out, kod = _uruchom(argv, self.SIEC_BISNODE)
            self.assertEqual(out, "")
            self.assertEqual(kod[0], 2)
            self.assertIn("UCHYLONA", kod[1])
            self.assertIn('prawo-pl-cbosa sygnatura "II SA/Wa 1030/19"', kod[1])
        out, kod = _uruchom(["decyzja", "ZSPR.421.2.2019", "--strict"],
                            {"zspr_421_2/meta.json": META_MORELE, "body.html": HTML_DECYZJI})
        self.assertEqual(out, "")
        self.assertIn("III OSK 3945/21 z 2023-02-09", kod[1])

    def test_strict_przepuszcza_nonfinal_i_kontrolna(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.34.2023", "--strict"],
                            {"dkn_5131_34/meta.json": META_NONFINAL, "body.html": HTML_DECYZJI})
        self.assertIsNone(kod)
        self.assertIn("UWAGA:      decyzja NIEPRAWOMOCNA (status nonfinal)", out)
        self.assertNotIn("UCHYLONA", out)
        out, kod = _uruchom(["decyzja", "DKN.5131.33.2021", "--strict"],
                            {"dkn_5131_33/meta.json": META_KONTROLNA, "body.txt": "treść"})
        self.assertIsNone(kod)
        self.assertIn("utrzymana (oddalono skargę)  II SA/Wa 546/22", out)
        self.assertNotIn("!!!", out)
        self.assertIn("źródło: body.txt", out)

    def test_json_zawiera_kontrole(self):
        out, kod = _uruchom(["decyzja", "ZSPR.421.3.2018", "--json"], self.SIEC_BISNODE)
        self.assertIsNone(kod)
        d = json.loads(out)
        self.assertTrue(d["_uchylona"])
        self.assertEqual(d["_tresc_zrodlo"], "body.html")
        self.assertEqual([k["sygnatura"] for k in d["_kontrola_sadowa"]], ["II SA/Wa 1030/19", "III OSK 2538/21"])
        self.assertIn("[1] Ustawa", d["_body"])

    def test_rekord_sadowy_wyjasnia_zamiast_literowki(self):
        for ident in ("III OSK 377/23", "urn:ndoc:court:pl:sa:2023:iii_osk_377"):
            out, kod = _uruchom(["decyzja", ident], {"iii_osk_377/meta.json": META_WYROK})
            self.assertEqual(out, "")
            self.assertEqual(kod[0], 2)
            self.assertIn("To NIE jest decyzja Prezesa UODO", kod[1])
            self.assertIn('prawo-pl-cbosa sygnatura "III OSK 377/23"', kod[1])
            self.assertNotIn("Sprawdź sygnaturę", kod[1])

    def test_brak_w_portalu_z_zastrzezeniem(self):
        out, kod = _uruchom(["decyzja", "DKN.9999.99.2025"], {})
        self.assertEqual(out, "")
        self.assertIn("brak w portalu ≠ nieistnienie decyzji", kod[1])
        self.assertIn("https://uodo.gov.pl", kod[1])
        self.assertNotIn("uodo.gov.pl/decyzje", kod[1])
        out, kod = _uruchom(["decyzja", "II SA/Wa 9999/19"], {})
        self.assertIn('prawo-pl-cbosa sygnatura "II SA/Wa 9999/19"', kod[1])

    def test_t14_strict_blokuje_brak_pelnej_tresci_i_stdout_jest_pusty(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.34.2023", "--strict"],
                            {"dkn_5131_34/meta.json": META_NONFINAL, "body.txt": ""})
        self.assertEqual(out, "")
        self.assertEqual(kod[0], 2)
        self.assertIn("bez zweryfikowanej pełnej treści", kod[1])

    def test_awaria_pobrania_tresci_nie_zostawia_czesciowego_stdout(self):
        for argv in (["decyzja", "DKN.5131.34.2023"], ["decyzja", "DKN.5131.34.2023", "--json", "--strict"]):
            out, kod = _uruchom(argv, {"dkn_5131_34/meta.json": META_NONFINAL, "body.txt": SystemExit("awaria body.txt")})
            self.assertEqual(out, "")
            self.assertIsNotNone(kod)


class TestListy(unittest.TestCase):
    WIERSZE = [
        {"refid": "urn:ndoc:gov:pl:uodo:2025:dkn_1_1", "refname": "DKN.1.1.2025", "kind": "decision",
         "publication": {"status": "final"}, "dates": [{"use": "announcement", "date": "2026-02-10"},
                                                       {"use": "publication", "date": "2026-04-22"}]},
        {"refid": "urn:ndoc:gov:pl:uodo:2024:dkn_2_2", "refname": "DKN.2.2.2024", "kind": "decision",
         "publication": {"status": "nonfinal"}, "dates": [{"use": "announcement", "date": "2025-12-29"},
                                                          {"use": "publication", "date": "2026-01-16"}]},
        META_WYROK,
    ]

    def test_najnowsze_naglowek_mowi_po_czym_sortuje(self):
        out, kod = _uruchom(["najnowsze", "--limit", "3"], szukaj=self.WIERSZE)
        self.assertIsNone(kod)
        self.assertIn("Ostatnio WYDANE", out)
        self.assertIn("po dacie decyzji/orzeczenia (announcement), NIE po dacie publikacji", out)
        self.assertNotIn("Ostatnio opublikowane", out)

    def test_szukaj_naglowek_filtr_po_dacie_decyzji(self):
        out, kod = _uruchom(["szukaj", "--od", "2026-01-01", "--do", "2026-03-31"], szukaj=self.WIERSZE)
        self.assertIsNone(kod)
        self.assertIn("filtr po dacie decyzji (announcement): 2026-01-01–2026-03-31", out)
        self.assertIn('prawo-pl-cbosa sygnatura "III OSK 377/23"', out)
        self.assertEqual(out.count("→ decyzja"), 2)

    def test_pub_do_filtruje_po_stronie_klienta(self):
        with mock.patch.object(uodo, "_szukaj", return_value=self.WIERSZE) as sz:
            out, kod = _uruchom(["szukaj", "--pub-od", "2026-01-01", "--pub-do", "2026-03-31", "--json"])
        self.assertIsNone(kod)
        self.assertEqual([r["refname"] for r in json.loads(out)], ["DKN.2.2.2024"])
        # jedyny wolny warunek → filtr 'od' po stronie API; okno announcement zawężone do pub-do
        self.assertEqual(sz.call_args.args[:2], (",2026-03-31", "date_publication:ge:2026-01-01"))

    def test_pub_filtr_z_fraza_jest_klient_side(self):
        with mock.patch.object(uodo, "_szukaj", return_value=self.WIERSZE) as sz:
            out, kod = _uruchom(["szukaj", "biometr", "--pub-od", "2026-04-01"])
        self.assertIsNone(kod)
        self.assertEqual(sz.call_args.args[1], "content_pl:regex:biometr")
        self.assertIn("po stronie klienta, tylko w obrębie 3 pobranych rekordów", out)
        self.assertIn("[DKN.1.1.2025]", out)
        self.assertNotIn("[DKN.2.2.2024]", out)

    def test_pub_filtr_zero_po_filtrze_konczy_bledem_takze_json(self):
        out, kod = _uruchom(["szukaj", "--pub-od", "2027-01-01", "--json"], szukaj=self.WIERSZE)
        self.assertEqual(out, "")
        self.assertEqual(kod[0], 2)
        self.assertIn("To NIE dowód", kod[1])

    def test_t15_json_strict_nie_emituje_wyniku_gdy_kontrola_nie_przeszla(self):
        for argv in (["najnowsze", "--json", "--strict"], ["szukaj", "biometr", "--json", "--strict"]):
            out, kod = _uruchom(argv, szukaj={"error": "maintenance"})
            self.assertEqual(out, "")
            self.assertIsNotNone(kod)


class TestT16PrzekierowaniaHttps(unittest.TestCase):
    def test_host_tresci_jest_podnoszony_a_obcy_host_odrzucany(self):
        req = uodo.urllib.request.Request("https://orzeczenia.uodo.gov.pl/api/documents/public")
        handler = uodo._PrzekierowaniaHttps()
        nowy = handler.redirect_request(
            req, None, 302, "Found", {}, "http://orzeczenia.uodo.gov.pl/api/body.txt")
        self.assertEqual(nowy.full_url, "https://orzeczenia.uodo.gov.pl/api/body.txt")
        with self.assertRaisesRegex(urllib.error.URLError, "niezaufany host"):
            handler.redirect_request(req, None, 302, "Found", {}, "http://example.test/body.txt")


class TestLimitIOffset(unittest.TestCase):
    def test_from_0_nie_jest_gubione_w_url(self):
        with mock.patch.object(uodo, "_get", return_value=[]) as g:
            uodo._szukaj("2026-01-01,2026-12-31", limit=10, strona=0)
        self.assertEqual(g.call_args.args[1]["from"], 0)

    def test_parametr_zero_trafia_do_query(self):
        with mock.patch.object(uodo._opener, "open") as op:
            op.return_value.__enter__.return_value.read.return_value = b"[]"
            uodo._get("/x", {"from": 0, "count": 5, "puste": "", "nic": None, "flaga": False})
        url = op.call_args.args[0].full_url
        self.assertIn("from=0", url)
        self.assertIn("count=5", url)
        self.assertNotIn("puste", url)
        self.assertNotIn("flaga", url)

    def test_limit_ponad_100_obciety_przed_offsetem(self):
        with mock.patch.object(uodo, "_get", return_value=[]) as g:
            uodo._szukaj("2026-01-01,2026-12-31", limit=200, strona=1)
        self.assertEqual(g.call_args.args[1]["from"], 100)
        self.assertEqual(g.call_args.args[1]["count"], 100)

    def test_cmd_szukaj_glosno_obcina_limit(self):
        err = io.StringIO()
        with mock.patch.object(uodo, "_szukaj", return_value=[]) as sz, \
                mock.patch.object(sys, "argv", ["uodo.py", "szukaj", "biometr", "--limit", "200", "--strona", "1"]), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                uodo.main()
        self.assertIn("obcięty do 100", err.getvalue())
        self.assertEqual(sz.call_args.args[2], 100)


class TestFrazaRegexDoslownie(unittest.TestCase):
    """Fraza niepoprawna jako regex → HTTP 500 portalu (pomiar 2026-11-13); silnik ją zabezpiecza."""

    def _szukaj(self, argv):
        """Zwraca (wysłany warunek, wiersze UWAGA ze stderr) — bez końcowego komunikatu o braku."""
        err = io.StringIO()
        with mock.patch.object(uodo, "_szukaj", return_value=[]) as sz, \
                mock.patch.object(sys, "argv", ["uodo.py", "szukaj"] + argv), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                uodo.main()
        uwagi = "".join(w for w in err.getvalue().splitlines(True) if w.startswith("UWAGA"))
        return sz.call_args.args[1], uwagi

    def test_fraza_z_nawiasem_doslownie_z_komunikatem(self):
        warunek, err = self._szukaj(["lit. f)"])
        self.assertEqual(warunek, "content_pl:regex:lit\\. f\\)")
        self.assertIn("UWAGA: fraza 'lit. f)' nie jest poprawnym wyrażeniem regularnym", err)
        self.assertIn("DOSŁOWNIE: 'lit\\. f\\)'", err)   # postać wysłana, bez podwojonych ukośników

    def test_plus_plus_doslownie_na_kazdej_wersji_pythona(self):
        # Python ≥ 3.11 kompiluje „C++” (kwantyfikator zaborczy), API odpowiada 500 — wynik ma być ten sam
        for fraza, oczekiwana in (("C++", "C\\+\\+"), ("(monitoring", "\\(monitoring"),
                                  ("a*+", "a\\*\\+"), ("(?>a)", "\\(\\?>a\\)"),
                                  ("a{2}+", "a\\{2\\}\\+"), ("x\\", "x\\\\")):
            with self.subTest(fraza=fraza):
                warunek, err = self._szukaj([fraza])
                self.assertEqual(warunek, "content_pl:regex:" + oczekiwana)
                self.assertIn("DOSŁOWNIE", err)

    def test_poprawny_regex_bez_zmian_i_bez_komunikatu(self):
        for fraza in ("monitoring|biometr", "art. 6 ust. 1 lit. f\\) RODO", "lit. f[)]",
                      "ust. 1 lit. [af]\\)", "biometr.*", "a{2}", "[+*]+", "C\\+\\+"):
            with self.subTest(fraza=fraza):
                warunek, err = self._szukaj([fraza])
                self.assertEqual(warunek, "content_pl:regex:" + fraza)
                self.assertEqual(err, "")

    def test_tytul_tak_samo(self):
        warunek, err = self._szukaj(["--tytul", "(monitoring"])
        self.assertEqual(warunek, "title_pl:regex:\\(monitoring")
        self.assertIn("UWAGA: fraza --tytul '(monitoring'", err)
        warunek, err = self._szukaj(["--tytul", "pieniężn"])
        self.assertEqual((warunek, err), ("title_pl:regex:pieniężn", ""))

    def test_warunek_surowy_nietkniety(self):
        warunek, err = self._szukaj(["--warunek", "content_pl:regex:lit. f)"])
        self.assertEqual(warunek, "content_pl:regex:lit. f)")
        self.assertEqual(err, "")

    def test_ucieczka_dochodzi_do_url(self):
        with mock.patch.object(uodo, "_get", return_value=[]) as g:
            uodo._szukaj(",", "content_pl:regex:" + uodo._doslownie("lit. f) C++ [a]{1}|^$"))
        self.assertTrue(g.call_args.args[0].endswith(
            "/content_pl:regex:lit%5C.%20f%5C)%20C%5C%2B%5C%2B%20%5C%5Ba%5C%5D%5C%7B1%5C%7D%5C%7C%5C%5E%5C%24"))


class TestPodpowiedzRegex5xx(unittest.TestCase):
    def _blad(self, warunek):
        blad = urllib.error.HTTPError("https://x", 500, "Internal Server Error", {}, None)
        with mock.patch.object(uodo._opener, "open", side_effect=blad) as op, \
                mock.patch.object(uodo.time, "sleep"):
            with self.assertRaises(SystemExit) as cm:
                uodo._szukaj(",", warunek, limit=2)
        self.assertEqual(op.call_count, 2)   # jedno ponowienie jak dotąd
        return str(cm.exception.code)

    def test_5xx_z_warunkiem_regex_podpowiada_skladnie(self):
        msg = self._blad("content_pl:regex:(?P<x>a)")
        self.assertIn("BŁĄD HTTP 500", msg)
        self.assertIn("przyczyną HTTP 5xx może być SKŁADNIA wyrażenia", msg)
        self.assertIn("'lit\\. f\\)'", msg)

    def test_5xx_bez_regex_bez_podpowiedzi(self):
        msg = self._blad("date_publication:ge:2026-01-01")
        self.assertIn("BŁĄD HTTP 500", msg)
        self.assertNotIn("SKŁADNI", msg)
        self.assertNotIn("SKŁADNI", self._blad(None))

    def test_5xx_na_zwyklej_frazie_regex_to_nie_skladnia(self):
        # „monitoring” nie ma znaku specjalnego — 5xx to awaria portalu, nie składnia
        self.assertNotIn("SKŁADNI", self._blad("content_pl:regex:monitoring"))
        self.assertIn("SKŁADNI", self._blad("content_pl:regex:lit. f)"))   # surowy --warunek


META_DKN1 = {  # DKN.5131.1.2025 (live meta.json 2026-10-05): kara 27 124 816 zł; pkt 1 prawomocny,
    # pkt 2 uchylony przez WSA (II SA/Wa 837/25 z 2026-03-05), czego meta.json jeszcze nie ma
    "refid": "urn:ndoc:gov:pl:uodo:2025:dkn_5131_1", "refname": "DKN.5131.1.2025", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5131.1.2025"},
    "title": {"pl": "nałożenie administracyjnej kary pieniężnej za naruszenie przepisów art. 6 ust. 1 "
                    "oraz art. 5 ust. 1 lit. a) rozporządzenia 2016/679."},
    "publication": {"status": "nonfinal", "inforce": True, "version": "1.0.0", "pubid": None}, "parts": 1,
    "dates": [
        {"date": "2025-03-17", "use": "announcement", "type": "direct", "status": "nonfinal"},
        {"date": "2025-03-18", "use": "publication", "type": "direct", "status": "nonfinal"},
        {"date": "2025-04-17", "use": "validation", "type": "direct", "status": "final",
         "text": "w zakresie punktu 1)", "scope": "n0a:p1"},
    ]}


class TestNieprawomocnaZapytaniaCbosa(unittest.TestCase):
    """Regresja 2.1.1: decyzja nieprawomocna odsyłała do `cbosa szukaj "DKN.5131.1.2025"`, które
    przez anonimizację numeru daje zero — zamiast tego silnik podaje skuteczne zapytania CBOSA."""

    SIEC = {"dkn_5131_1/meta.json": META_DKN1, "body.html": HTML_DECYZJI}

    def test_gotowe_zapytania_zamiast_numeru(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.1.2025"], self.SIEC)
        self.assertIsNone(kod)
        self.assertIn("cbosa.py szukaj '\"z dnia [...] marca 2025 r. nr\" kary' --organ UODO --symbol 647 "
                      "--sad \"WSA Warszawa\" --rodzaj wyrok --od 2025-03-17", out)
        self.assertIn("cbosa.py szukaj --organ UODO --sad NSA --od 2025-03-17", out)
        self.assertIn("NIE szukaj w CBOSA po numerze DKN.5131.1.2025", out)
        self.assertIn("anonimizuje", out)
        self.assertNotIn('szukaj "DKN.5131.1.2025"', out)
        self.assertIn("Brak wpisów kontroli sądowej w meta.json NIE oznacza", out)

    def test_inforce_z_zastrzezeniem_i_zakres_walidacji(self):
        out, _ = _uruchom(["decyzja", "DKN.5131.1.2025"], self.SIEC)
        self.assertIn("publication.inforce wg API: tak (pole NIE oznacza prawomocności", out)
        self.assertIn("walidacja 2025-04-17 (final, w zakresie punktu 1))", out)
        self.assertIn("prawomocność CZĘŚCIOWA", out)

    def test_json_ma_zapytania(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.1.2025", "--json"], self.SIEC)
        self.assertIsNone(kod)
        d = json.loads(out)
        self.assertTrue(any("--organ UODO" in z for z in d["_zapytania_cbosa"]))

    def test_fraza_bez_kary_gdy_tytul_nie_mowi_o_karze(self):
        meta = dict(META_DKN1, title={"pl": "nakaz usunięcia danych"})
        zap = uodo._zapytania_cbosa(meta)
        self.assertTrue(zap[0][0].startswith("cbosa.py szukaj '\"z dnia [...] marca 2025 r. nr\"' --organ UODO"))
        self.assertEqual(uodo._zapytania_cbosa({"dates": []}), [])

    def test_walidacja_bez_zakresu_i_brak(self):
        self.assertEqual(uodo._walidacja({"dates": [{"use": "validation", "date": "2024-01-02"}]}),
                         ("2024-01-02", None))
        self.assertEqual(uodo._walidacja(META_KONTROLNA), (None, None))

    def test_prawomocna_bez_bloku_zapytan(self):
        out, _ = _uruchom(["decyzja", "DKN.5131.33.2021"], {"dkn_5131_33/meta.json": META_KONTROLNA, "body.txt": "treść"})
        self.assertNotIn("--organ UODO", out)
        self.assertNotIn("pole NIE oznacza prawomocności", out)


# --- regresja próby B (2026-10-05): stan prawny z historii portalu, nie z publication.status ---
META_DKN32 = {  # DKN.5131.32.2023 (live meta.json 2026-10-05): status final, dwa „Rozpatrzenia”, brak
    # uprawomocnienia; CBOSA: II SA/Wa 285/24 z 2026-03-02 „uchyla zaskarżoną decyzję” (nieprawomocny)
    "refid": "urn:ndoc:gov:pl:uodo:2023:dkn_5131_32", "refname": "DKN.5131.32.2023", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5131.32.2023"},
    "title": {"pl": "nałożenie przez Prezesa Urzędu Ochrony Danych Osobowych administracyjnej kary pieniężnej"},
    "publication": {"status": "final", "inforce": True, "version": "1.0.0", "pubid": None}, "parts": 1,
    "dates": [
        {"date": "2023-12-20", "use": "announcement", "type": "direct", "status": "nonfinal", "scope": "*"},
        {"date": "2023-12-21", "use": "publication", "type": "direct", "status": "nonfinal", "scope": "*"},
        {"date": "2024-10-23", "use": "trial", "type": "direct", "status": "nonfinal", "scope": "*",
         "refid": "urn:ndoc:court:pl:sa:2024:ii_sa-wa_285"},
        {"date": "2025-01-09", "use": "trial", "type": "direct", "status": "final", "scope": "*",
         "refid": "urn:ndoc:court:pl:sa:2024:iii_oz_542"},
    ]}
META_OZ542 = {"refid": "urn:ndoc:court:pl:sa:2024:iii_oz_542", "refname": "III OZ 542/24", "kind": "Postanowienie",
              "name": {"pl": "Postanowienie - Naczelny Sąd Administracyjny"}, "parts": 0}
META_DS5648 = {  # DS.523.5648.2023 (live): API status nonfinal, historia „Uprawomocnienie” 2025-07-31 → PRAWOMOCNA
    "refid": "urn:ndoc:gov:pl:uodo:2023:ds_523_5648", "refname": "DS.523.5648.2023", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DS.523.5648.2023"},
    "title": {"pl": "udzielenie upomnienia za udostępnienie danych osobowych innych niż nazwisko/nazwę płatnika"},
    "publication": {"status": "nonfinal", "inforce": True, "version": "1.0.0", "pubid": None}, "parts": 1,
    "dates": [
        {"date": "2024-09-17", "use": "announcement", "type": "direct", "status": "nonfinal"},
        {"date": "2025-07-31", "use": "validation", "type": "direct", "status": "final"},
        {"date": "2025-10-29", "use": "publication", "type": "direct", "status": "final"},
    ]}
META_4179 = {  # DKN.5130.4179.2020 (live): walidacja ze scope bez tekstu → portal „częściowo prawomocna”
    "refid": "urn:ndoc:gov:pl:uodo:2020:dkn_5130_4179", "refname": "DKN.5130.4179.2020", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5130.4179.2020"},
    "title": {"pl": "nałożenie administracyjnej kary pieniężnej za nieprawidłowe przeprowadzenie weryfikacji"},
    "publication": {"status": "nonfinal", "inforce": True, "version": "1.0.0", "pubid": None}, "parts": 1,
    "dates": [
        {"date": "2025-06-23", "use": "announcement", "type": "direct", "status": "nonfinal"},
        {"date": "2025-07-21", "use": "publication", "type": "direct", "status": "nonfinal"},
        {"date": "2025-08-07", "use": "validation", "type": "direct", "scope": "n0a:bi:p1", "status": "final"},
    ]}
META_DKN59 = {  # DKN.5131.59.2022 (live): nonfinal + „Rozpatrzenie” II SA/Wa 774/24 bez rozstrzygnięcia
    "refid": "urn:ndoc:gov:pl:uodo:2022:dkn_5131_59", "refname": "DKN.5131.59.2022", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5131.59.2022"}, "title": {"pl": "kara."},
    "publication": {"status": "nonfinal", "inforce": True}, "parts": 1,
    "dates": [{"date": "2024-03-12", "use": "announcement", "status": "nonfinal", "scope": "*"},
              {"date": "2024-03-28", "use": "publication", "status": "nonfinal", "scope": "*"},
              {"date": "2024-07-08", "use": "trial", "status": "nonfinal", "scope": "*",
               "refid": "urn:ndoc:court:pl:sa:2024:ii_sa-wa_774"}]}
META_DS7376 = {  # DS.523.7376.2021 (live): „Rozpatrzenie”, potem uprawomocnienie → zamknięte, prawomocna
    "refid": "urn:ndoc:gov:pl:uodo:2021:ds_523_7376", "refname": "DS.523.7376.2021", "kind": "decision",
    "publication": {"status": "final", "inforce": True}, "parts": 1,
    "dates": [{"date": "2022-04-27", "use": "announcement", "status": "nonfinal", "scope": "*"},
              {"date": "2023-06-30", "use": "trial", "status": "nonfinal", "scope": "*",
               "refid": "urn:ndoc:court:pl:sa:2022:ii_sa-wa_1177"},
              {"date": "2023-08-08", "use": "validation", "status": "final", "scope": "*"},
              {"date": "2024-01-17", "use": "publication", "status": "final", "scope": "*"}]}
META_ZSOSS13 = {  # ZSOŚS.440.13.2018 (live): data walidacji ze spacją na końcu ('2019-10-18 ')
    "refid": "urn:ndoc:gov:pl:uodo:2018:zsoss_440_13", "refname": "ZSOŚS.440.13.2018", "kind": "decision",
    "publication": {"status": "nonfinal", "inforce": True}, "parts": 1,
    "dates": [{"date": "2018-07-13", "use": "announcement", "status": "nonfinal", "scope": "*"},
              {"date": "2019-03-29", "use": "publication", "status": "nonfinal", "scope": "*"},
              {"date": "2019-08-27", "use": "defended", "status": "nonfinal", "scope": "*",
               "refid": "urn:ndoc:court:pl:sa:2019:ii_sa-wa_856"},
              {"date": "2019-10-18 ", "use": "validation", "status": "final", "scope": "*"},
              {"date": "2020-02-13", "use": "trial", "status": "nonfinal", "scope": "*",
               "refid": "urn:ndoc:court:pl:sa:2020:i_oz_23"},
              {"date": "2020-07-15", "use": "defended", "status": "nonfinal", "scope": "*",
               "refid": "urn:ndoc:court:pl:sa:2020:ii_sa-wa_431"}]}


class TestStanPrawny(unittest.TestCase):
    """Regresja 2.1.1 (próba B): status z historii portalu (Uprawomocnienie / Rozpatrzenie), nie z
    publication.status; rozpatrzenie sądowe bez rozstrzygnięcia = stan nieustalony (+ --strict blokuje)."""

    SIEC32 = {"dkn_5131_32/meta.json": META_DKN32, "iii_oz_542/meta.json": META_OZ542, "body.html": HTML_DECYZJI}

    def _stan(self, meta):
        return uodo._stan_prawny(meta, uodo._kontrola_sadowa(meta))

    def test_final_z_otwartym_rozpatrzeniem_ostrzega_o_sprzecznosci(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.32.2023"], self.SIEC32)
        self.assertIsNone(kod)
        self.assertTrue(out.startswith("!!! STAN PRAWNY NIEUSTALONY"))
        self.assertIn("Portal UODO może nie znać wyroku — decyzja mogła zostać uchylona", out)
        self.assertIn("status „final” tego nie wyklucza", out)
        self.assertIn("status: NIEUSTALONY", out)
        self.assertNotIn("prawomocna wg portalu", out)
        self.assertIn("Postanowienie - Naczelny Sąd Administracyjny", out)
        # najpierw sygnatura sprawy WSA z portalu — najprostsze i najpewniejsze zapytanie
        pierwsze = out.index('    cbosa.py sygnatura "II SA/Wa 285/24"')
        self.assertLess(pierwsze, out.index("cbosa.py szukaj"))
        self.assertIn("cbosa.py szukaj '\"z dnia [...] grudnia 2023 r. nr\" kary' --organ UODO", out)
        self.assertIn("rozpatrzenie przez sąd (wynik nieoznaczony w portalu)", out)

    def test_strict_blokuje_otwarte_rozpatrzenie_takze_json(self):
        for argv in (["decyzja", "DKN.5131.32.2023", "--strict"],
                     ["--strict", "decyzja", "DKN.5131.32.2023", "--json"]):
            out, kod = _uruchom(argv, self.SIEC32)
            self.assertEqual(out, "")
            self.assertEqual(kod[0], 2)
            self.assertIn("prawomocności nie da się potwierdzić", kod[1])
            self.assertIn("decyzja mogła zostać uchylona", kod[1])
            self.assertIn('cbosa.py sygnatura "II SA/Wa 285/24"', kod[1])

    def test_strict_blokuje_takze_nonfinal_z_otwartym_rozpatrzeniem(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.59.2022", "--strict"],
                            {"dkn_5131_59/meta.json": META_DKN59, "body.html": HTML_DECYZJI})
        self.assertEqual(out, "")
        self.assertIn('cbosa.py sygnatura "II SA/Wa 774/24"', kod[1])

    def test_json_ma_stan_i_zapytania(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.32.2023", "--json"], self.SIEC32)
        self.assertIsNone(kod)
        d = json.loads(out)
        self.assertEqual(d["_stan_prawny"]["status"], "nieustalony")
        self.assertEqual(d["_stan_prawny"]["status_api"], "final")
        self.assertEqual(d["_stan_prawny"]["rozpatrzenie_bez_rozstrzygniecia"], ["II SA/Wa 285/24", "III OZ 542/24"])
        self.assertEqual(d["_zapytania_cbosa"][0], 'cbosa.py sygnatura "II SA/Wa 285/24"')

    def test_uprawomocnienie_ma_pierwszenstwo_przed_statusem_api(self):
        out, kod = _uruchom(["decyzja", "DS.523.5648.2023", "--strict"],
                            {"ds_523_5648/meta.json": META_DS5648, "body.html": HTML_DECYZJI})
        self.assertIsNone(kod)
        self.assertIn("status: final (PRAWOMOCNA od 2025-07-31 wg historii portalu", out)
        self.assertIn("„nonfinal” jest nieaktualne", out)
        self.assertIn("rozstrzyga historia", out)
        self.assertNotIn("NIEPRAWOMOCNA", out)
        self.assertNotIn("przysługuje skarga do WSA", out)
        self.assertNotIn("--organ UODO", out)
        out, _ = _uruchom(["decyzja", "DS.523.5648.2023", "--json"],
                          {"ds_523_5648/meta.json": META_DS5648, "body.html": HTML_DECYZJI})
        d = json.loads(out)
        self.assertEqual((d["_stan_prawny"]["status"], d["_stan_prawny"]["uprawomocnienie"]), ("final", "2025-07-31"))
        self.assertNotIn("_zapytania_cbosa", d)

    def test_czesciowa_walidacja_po_samym_scope(self):
        out, kod = _uruchom(["decyzja", "DKN.5130.4179.2020"],
                            {"dkn_5130_4179/meta.json": META_4179, "body.html": HTML_DECYZJI})
        self.assertIsNone(kod)
        self.assertIn("status: CZĘŚCIOWO prawomocna", out)
        self.assertIn("prawomocność CZĘŚCIOWA wg portalu", out)
        self.assertIn("n0a:bi:p1", out)
        self.assertIn("NIEPRAWOMOCNA w części nieobjętej uprawomocnieniem", out)
        self.assertIn("--organ UODO", out)

    def test_rozpatrzenie_zamkniete_uprawomocnieniem_i_data_ze_spacja(self):
        self.assertEqual(self._stan(META_DS7376)["status"], "final")
        self.assertEqual(self._stan(META_DS7376)["otwarte"], [])
        stan = self._stan(META_ZSOSS13)
        self.assertEqual((stan["status"], stan["uprawomocnienie"], stan["otwarte"]), ("final", "2019-10-18", []))
        self.assertEqual(uodo._walidacja(META_ZSOSS13)[0], "2019-10-18 (final)")

    def test_walidacja_nonfinal_nie_jest_uprawomocnieniem(self):
        meta = {"publication": {"status": "nonfinal"},
                "dates": [{"date": "2019-03-05", "use": "announcement"},
                          {"date": "2021-01-20", "use": "validation", "status": "nonfinal", "scope": "*",
                           "refid": "urn:ndoc:court:pl:sa:2021:iii_osk_2986"}]}
        self.assertEqual(self._stan(meta)["status"], "nonfinal")
        self.assertIsNone(self._stan(meta)["uprawomocnienie"])

    def test_uchylenie_ma_pierwszenstwo(self):
        self.assertEqual(self._stan(META_BISNODE)["status"], "repealed")

    def test_uchylenie_podwazone_pozniejszym_uprawomocnieniem(self):
        # DKN.5131.3.2021 (meta.json z 2026-10-05): WSA uchylił decyzję, NSA uchylił wyrok WSA, potem
        # portal podaje uprawomocnienie — decyzja NIE jest uchylona; ostrzeżenie o przebiegu
        meta = {"publication": {"status": "final", "inforce": True}, "dates": [
            {"date": "2021-06-21", "use": "publication", "status": "nonfinal", "scope": "*"},
            {"date": "2022-04-19", "use": "repealed", "status": "nonfinal", "scope": "*",
             "refid": "urn:ndoc:court:pl:sa:2021:ii_sa-wa_3024"},
            {"date": "2025-10-01", "use": "trial", "status": "nonfinal", "scope": "*",
             "refid": "urn:ndoc:court:pl:sa:2022:iii_osk_1830"},
            {"date": "2025-12-11", "use": "validation", "status": "final", "scope": "*"}]}
        kontrola = uodo._kontrola_sadowa(meta)
        self.assertFalse(uodo._uchylona(meta, kontrola))
        self.assertEqual(self._stan(meta)["status"], "final")
        self.assertEqual(len(uodo._uchylenie_podwazone(meta, kontrola)), 1)
        # bez późniejszego uprawomocnienia: rozpatrzenie po uchyleniu → stan nieustalony
        meta["dates"] = meta["dates"][:3]
        self.assertEqual(self._stan(meta)["status"], "nieustalony")

    def test_czesciowe_uprawomocnienie_po_uchyleniu_kary_nie_podwaza_uchylenia(self):
        # WSA uchylił samą karę (pkt 2), potem portal odnotował uprawomocnienie pozostałej części —
        # uchylenie nadal obowiązuje (wzór z audytu 2026-08)
        meta = {"publication": {"status": "final", "inforce": True}, "dates": [
            {"date": "2024-01-10", "use": "publication", "status": "nonfinal", "scope": "*"},
            {"date": "2024-09-01", "use": "repealed", "status": "nonfinal", "scope": "pkt 2",
             "refid": "urn:ndoc:court:pl:sa:2024:ii_sa-wa_100"},
            {"date": "2025-02-01", "use": "validation", "status": "final", "scope": "pkt 1",
             "text": "w zakresie punktu 1"}]}
        kontrola = uodo._kontrola_sadowa(meta)
        self.assertTrue(uodo._uchylona(meta, kontrola))
        self.assertEqual(self._stan(meta)["status"], "repealed")

    def test_lista_pokazuje_stan_z_historii(self):
        w = TestWiersz._wiersz(None, META_DS5648)
        self.assertIn("status: final (PRAWOMOCNA od 2025-07-31", w)
        w = TestWiersz._wiersz(None, META_DKN32)
        self.assertIn("status: NIEUSTALONY — sąd rozpatrywał sprawę (II SA/Wa 285/24, III OZ 542/24)", w)


class TestPulapkiDialektuApi(unittest.TestCase):
    """Pomiar 2026-11-13: API zamienia wzorzec na małe litery i ma składnię POSIX/Tcl — \\b, \\A, ^ w treści
    dają fałszywe zero, \\D \\S \\W odwracają się po cichu. Fraza ma być przepisana na równoważnik/nadzbiór."""

    def test_zamiany_w_tresci(self):
        for fraza, oczekiwana in (("\\bmonitor", "\\ymonitor"), ("^monitoring", "monitoring"),
                                  ("monitoring$", "monitoring"), ("\\Amonitoring\\Z", "monitoring"),
                                  ("monitoring\\z", "monitoring"), ("monitoring\\M", "monitoring\\y"),
                                  ("\\Bonitor", "onitor"), ("art\\. \\D", "art\\. [^0-9]"),
                                  ("monitoring\\S", "monitoring[^[:space:]]"),
                                  ("\\Wmonitoring", "[^[:alnum:]_]monitoring")):
            with self.subTest(fraza=fraza):
                wzorzec, zmiany = uodo._zamien_pulapki(fraza, "content_pl")
                self.assertEqual(wzorzec, oczekiwana)
                self.assertTrue(zmiany)

    def test_tytul_zachowuje_kotwice_ktore_tam_dzialaja(self):
        # title_pl:regex:^nałożenie → trafienia (pomiar 2026-11-13) — w tytule ^ i $ są sensowne
        self.assertEqual(uodo._zamien_pulapki("^nałożenie", "title_pl"), ("^nałożenie", []))
        self.assertEqual(uodo._zamien_pulapki("2016/679\\.$", "title_pl"), ("2016/679\\.$", []))
        self.assertEqual(uodo._zamien_pulapki("\\Anałożenie", "title_pl")[0], "^nałożenie")
        self.assertEqual(uodo._zamien_pulapki("\\bkar", "title_pl")[0], "\\ykar")

    def test_bez_falszywych_alarmow(self):
        for fraza in ("[^0-9]monitoring", "\\^monitoring", "a\\$", "\\\\b", "[\\b]", "[[:alpha:]^]",
                      "[]^]", "[^]$]", "\\ymonitor", "\\mmonitor", "monitoring|biometr", "lit\\. f\\)"):
            with self.subTest(fraza=fraza):
                self.assertEqual(uodo._zamien_pulapki(fraza, "content_pl"), (fraza, []))

    def test_ucieczki_api_nie_sa_brane_doslownie_na_zadnej_wersji_pythona(self):
        # Python odrzuca \y \m \M \Y, a \z przyjmuje dopiero od 3.14 — bez tego fraza szłaby jako '\\y'
        for fraza in ("\\ymonitor", "\\mmonitor", "monitoring\\M", "\\Ymonitor", "monitoring\\z"):
            with self.subTest(fraza=fraza):
                self.assertTrue(uodo._poprawny_regex(fraza))

    def test_klasy_posix_bez_futurewarning(self):
        # api.md zaleca [^[:space:]] — re.compile emituje na nie FutureWarning „nested set” na stderr
        import warnings
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            self.assertTrue(uodo._poprawny_regex("[^[:space:]]monitoring[[:digit:]]"))
        self.assertEqual(w, [])

    def _szukaj(self, argv, wynik=()):
        out, err = io.StringIO(), io.StringIO()
        kod = None
        with mock.patch.object(uodo, "_szukaj", return_value=list(wynik)) as sz, \
                mock.patch.object(sys, "argv", ["uodo.py", "szukaj"] + argv), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            try:
                uodo.main()
            except SystemExit as e:
                kod = e.code
        return sz.call_args.args[1], kod, out.getvalue(), err.getvalue()

    def test_fraza_z_b_przepisana_a_zero_jest_wiarygodne(self):
        warunek, kod, out, err = self._szukaj(["\\bmonitor"])
        self.assertEqual(warunek, "content_pl:regex:\\ymonitor")
        self.assertEqual(kod, 1)   # zapytanie po zamianie znaczy to samo — zero jest zweryfikowane
        self.assertIn("\\b to w API znak backspace", err)
        self.assertIn("Wysyłam: '\\ymonitor'", err)
        self.assertIn("po zamianie konstrukcji", err)

    def test_kotwica_w_tresci_usunieta_wynik_nadzbiorem(self):
        warunek, kod, out, err = self._szukaj(["^monitoring"], wynik=TestListy.WIERSZE[:1])
        self.assertEqual(warunek, "content_pl:regex:monitoring")
        self.assertIsNone(kod)
        self.assertIn("nadzbiór", err)
        self.assertIn("fraza wysłana do API: 'content_pl:regex:monitoring'", out)
        self.assertIn("NADZBIOREM", out)

    def test_surowy_warunek_z_kotwica_pusty_to_artefakt_kod_2(self):
        warunek, kod, out, err = self._szukaj(["--warunek", "content_pl:regex:\\bmonitor"])
        self.assertEqual(warunek, "content_pl:regex:\\bmonitor")   # --warunek idzie surowo
        self.assertEqual(kod, 2)
        self.assertIn("ARTEFAKT zapytania", err)
        self.assertIn("--warunek 'content_pl:regex:\\ymonitor'", err)

    def test_surowy_warunek_z_odwrocona_klasa_ostrzega_takze_przy_wynikach(self):
        warunek, kod, out, err = self._szukaj(["--warunek", "content_pl:regex:art\\. \\D"],
                                              wynik=TestListy.WIERSZE[:1])
        self.assertIsNone(kod)
        self.assertIn("UWAGA: surowy --warunek", err)
        self.assertIn("\\D zmienia się w API w \\d", err)

    def test_surowy_warunek_bez_pulapek_i_inne_indeksy_bez_komentarza(self):
        for w in ("content_pl:regex:monitoring", "date_publication:ge:2026-01-01", "refname:eq:^x"):
            with self.subTest(w=w):
                _, kod, _, err = self._szukaj(["--warunek", w])
                self.assertEqual(kod, 1)
                self.assertNotIn("UWAGA", err)


class TestKodyWyjscia(unittest.TestCase):
    """0 = wynik; 1 = ZWERYFIKOWANY brak; 2 = wszystko inne (ujednolicone z orzeczenia_ms.py, 2026-11)."""

    def test_zero_trafien_to_kod_1_takze_z_json(self):
        for argv in (["szukaj", "zzz-nie-ma"], ["szukaj", "zzz-nie-ma", "--json"], ["szukaj", "--od", "2030-01-01"]):
            with self.subTest(argv=argv):
                out, kod = _uruchom(argv, szukaj=[])
                self.assertEqual(out, "")
                self.assertEqual(kod[0], 1)
                self.assertIn("Brak wyników.", kod[1])

    def test_pusta_dalsza_strona_i_pusta_lista_najnowszych_to_kod_2(self):
        out, kod = _uruchom(["szukaj", "monitoring", "--strona", "3"], szukaj=[])
        self.assertEqual(kod[0], 2)
        self.assertIn("NIE jest zweryfikowany brak", kod[1])
        out, kod = _uruchom(["najnowsze"], szukaj=[])
        self.assertEqual(kod[0], 2)
        self.assertIn("anomalia portalu", kod[1])

    def test_blad_http_i_zla_odpowiedz_to_kod_2(self):
        with mock.patch.object(uodo, "_szukaj", side_effect=SystemExit("BŁĄD HTTP 503: https://x")):
            out, kod = _uruchom(["szukaj", "monitoring"])
        self.assertEqual(kod, (2, "BŁĄD HTTP 503: https://x\n"))
        out, kod = _uruchom(["szukaj", "monitoring"], szukaj={"error": "maintenance"})
        self.assertEqual(kod[0], 2)
        self.assertIn("nieoczekiwaną odpowiedź", kod[1])

    def test_nieprzewidziany_wyjatek_to_kod_2_z_komunikatem(self):
        with mock.patch.object(uodo, "_szukaj", side_effect=KeyError("dates")):
            out, kod = _uruchom(["szukaj", "monitoring"])
        self.assertEqual(kod[0], 2)
        self.assertIn("BŁĄD: nieoczekiwany błąd helpera uodo.py: KeyError('dates')", kod[1])
        self.assertIn("NIE jest brak wyników", kod[1])

    def test_decyzja_nieznana_sygnatura_i_zly_identyfikator_to_kod_2(self):
        for argv in (["decyzja", "DKN.9999.99.2025"], ["decyzja", "bez-roku"]):
            with self.subTest(argv=argv):
                out, kod = _uruchom(argv, {})
                self.assertEqual(kod[0], 2)

    def test_fragment_bez_trafien_to_kod_1(self):
        out, kod = _uruchom(["decyzja", "DKN.5131.34.2023", "--fragment", "zzz-nie-ma"],
                            {"dkn_5131_34/meta.json": META_NONFINAL, "body.html": HTML_DECYZJI})
        self.assertEqual(kod[0], 1)
        self.assertIn("Nie znaleziono frazy 'zzz-nie-ma'", kod[1])

    def test_argparse_help_i_version_bez_zmian(self):
        out, kod = _uruchom(["--version"])
        self.assertEqual(kod[0], 0)
        out, kod = _uruchom(["szukaj", "--limit", "dużo"])
        self.assertEqual(kod[0], 2)

    def test_get_opcjonalnie_nadal_polyka_awarie(self):
        with mock.patch.object(uodo, "_get", side_effect=SystemExit("BŁĄD HTTP 500: x")):
            self.assertIsNone(uodo._get_opcjonalnie("/x"))


META_ZSOSS8 = {  # ZSOŚS.440.8.2018 — meta.json na żywo 2026-11-13: „Uprawomocnienie” z refid NSA, status nonfinal
    "refid": "urn:ndoc:gov:pl:uodo:2018:zsoss_440_8", "refname": "ZSOŚS.440.8.2018", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr ZSOŚS.440.8.2018"}, "title": {"pl": "nakaz."},
    "publication": {"status": "nonfinal", "inforce": True}, "parts": 1,
    "dates": [
        {"date": "2019-03-05", "use": "announcement", "status": "nonfinal", "scope": "*"},
        {"date": "2019-04-17", "use": "publication", "status": "nonfinal", "scope": "*"},
        {"date": "2019-12-04", "use": "trial", "status": "nonfinal", "scope": "*",
         "refid": "urn:ndoc:court:pl:sa:2019:ii_sa-wa_1050"},
        {"date": "2021-01-20", "use": "validation", "status": "nonfinal", "scope": "*",
         "refid": "urn:ndoc:court:pl:sa:2021:iii_osk_2986"},
    ]}
META_DKN3114 = {  # DKN.5130.3114.2020 — meta.json na żywo 2026-11-13: uchylenie WSA, pole API „nonfinal”
    "refid": "urn:ndoc:gov:pl:uodo:2020:dkn_5130_3114", "refname": "DKN.5130.3114.2020", "kind": "decision",
    "name": {"pl": "Decyzja Prezesa UODO nr DKN.5130.3114.2020"}, "title": {"pl": "nakaz."},
    "publication": {"status": "nonfinal", "inforce": True}, "parts": 1,
    "dates": [
        {"date": "2021-04-22", "use": "announcement", "status": "nonfinal", "scope": "*"},
        {"date": "2021-05-13", "use": "publication", "status": "nonfinal", "scope": "*"},
        {"date": "2021-11-15", "use": "repealed", "status": "nonfinal", "scope": "*",
         "refid": "urn:ndoc:court:pl:sa:2021:ii_sa-wa_2465"},
    ]}


class TestKontrolaProby2026_11(unittest.TestCase):
    """Kontrola 15 decyzji z portalem (2026-11-13): dwie rozbieżności silnika."""

    def test_uprawomocnienie_z_orzeczeniem_jest_w_kontroli_sadowej(self):
        kontrola = uodo._kontrola_sadowa(META_ZSOSS8)
        self.assertEqual([k["sygnatura"] for k in kontrola], ["II SA/Wa 1050/19", "III OSK 2986/21"])
        self.assertIn("NIE potwierdza prawomocności", kontrola[1]["znaczenie"])
        # stan bez zmian: wpis nonfinal nie zamyka „Rozpatrzenia”
        self.assertEqual(uodo._stan_prawny(META_ZSOSS8, kontrola)["status"], "nieustalony")
        self.assertIn('cbosa.py sygnatura "III OSK 2986/21"',
                      [k for k, _ in uodo._zapytania_cbosa(META_ZSOSS8, kontrola)])
        out, kod = _uruchom(["decyzja", "ZSOŚS.440.8.2018"],
                            {"zsoss_440_8/meta.json": META_ZSOSS8, "body.html": HTML_DECYZJI})
        self.assertIsNone(kod)
        self.assertIn("2021-01-20  wpis „Uprawomocnienie” ze statusem nonfinal — NIE potwierdza prawomocności  "
                      "III OSK 2986/21", out)

    def test_uprawomocnienie_final_z_orzeczeniem(self):
        meta = dict(META_ZSOSS8, dates=META_ZSOSS8["dates"][:3] + [
            {"date": "2026-08-26", "use": "validation", "status": "final", "scope": "*",
             "refid": "urn:ndoc:court:pl:sa:2024:iii_osk_251"}])
        kontrola = uodo._kontrola_sadowa(meta)
        self.assertEqual(kontrola[-1]["znaczenie"], "uprawomocnienie (wpis z orzeczeniem sądu)")
        self.assertEqual(uodo._stan_prawny(meta, kontrola)["status"], "final")

    def test_wiersz_statusu_uchylonej_nie_mowi_nieprawomocna(self):
        out, kod = _uruchom(["decyzja", "DKN.5130.3114.2020"],
                            {"dkn_5130_3114/meta.json": META_DKN3114, "body.html": HTML_DECYZJI})
        self.assertIsNone(kod)
        self.assertTrue(out.startswith("!!! DECYZJA UCHYLONA PRZEZ SĄD"))
        self.assertIn("status: UCHYLONA wg historii portalu (w całości lub w części: II SA/Wa 2465/21 z "
                      "2021-11-15); pole API status: „nonfinal” nie odzwierciedla uchylenia", out)
        self.assertNotIn("nonfinal (NIEPRAWOMOCNA)", out)
        out, kod = _uruchom(["decyzja", "DKN.5130.3114.2020", "--json"],
                            {"dkn_5130_3114/meta.json": META_DKN3114, "body.html": HTML_DECYZJI})
        stan = json.loads(out)["_stan_prawny"]
        self.assertEqual(stan["status"], "repealed")
        self.assertTrue(stan["opis"].startswith("UCHYLONA wg historii portalu"))
        # status API „repealed” — opis jak dotąd
        self.assertEqual(uodo._status_stanu(uodo._stan_prawny(META_MORELE, uodo._kontrola_sadowa(META_MORELE))),
                         "repealed (UCHYLONA)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
