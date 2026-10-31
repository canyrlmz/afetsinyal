"""agent/mt_prep.py — çeviri öncesi temizlik (model gerekmez)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.mt_prep import Segmenter, clean_for_mt, has_word_loop, split_hashtag  # noqa: E402

CORPUS = ["kerala flood relief camp", "flood relief needed in kerala", "pray for italy", "earthquake hits italy",
          "earthquake relief fund", "kerala flood"] * 3


def test_garbled_emoji_rt_url_mentions_removed():
    s = "RT @debra: Praying for #Ecuador ὢ2ὤFἿB please help @bob http://t.co/x &amp; stay safe ❤️⁦"
    out = clean_for_mt(s)
    assert out == "Praying for Ecuador please help @user & stay safe"


def test_hashtag_camelcase_and_segmentation():
    seg = Segmenter(CORPUS)
    assert split_hashtag("ItalyEarthquake") == "Italy Earthquake"
    assert split_hashtag("HurricaneDorian2019") == "Hurricane Dorian 2019"
    assert split_hashtag("keralafloodrelief", seg) == "kerala flood relief"
    assert split_hashtag("prayforitaly", seg) == "pray for italy"
    assert split_hashtag("kerala", seg) == "kerala"                    # bilinen tek kelime bölünmez
    assert clean_for_mt("Need help #earthquakerelief #SOS", seg) == "Need help earthquake aid SOS"
    assert clean_for_mt("thanks from#Italy #", seg) == "Thanks from italy"     # bu derlemde "italy" hep küçük yazılmış
    assert clean_for_mt("Relief camps open", seg) == "Aid camps open"


CASED = ["Floods hit Kerala and the flood relief camp is full", "a big flood in Kerala today", "pray for Kerala",
         "we need help after the Hurricane Irma", "the hurricane Irma hit", "the hurricane is near",
         "please donate to Haiti now", "we donate to Haiti", "send help to Haiti"] * 3


def test_hashtag_common_words_lowercased_proper_nouns_kept():
    seg = Segmenter(CASED)
    assert seg.is_common("flood") and seg.is_common("hurricane") and not seg.is_common("Kerala")
    assert not seg.is_common("Zanzibar")                                 # bilinmeyen: dokunulmaz
    assert split_hashtag("KeralaFloodRelief", seg) == "Kerala flood relief"
    assert split_hashtag("IrmaHurricane", seg) == "Irma hurricane"
    assert split_hashtag("Hurricane", seg) == "hurricane"
    assert split_hashtag("SOS", seg) == "SOS"


def test_all_caps_runs_normalized():
    seg = Segmenter(CASED)
    assert clean_for_mt("PLEASE DONATE TO HAITI NOW, PLEASE HELP", seg) == "Please donate to Haiti now, please help"
    assert clean_for_mt("Stay safe FEMA says", seg) == "Stay safe FEMA says"     # tek kısaltma: dokunulmaz
    assert clean_for_mt("we NEED HELP NOW", seg) == "We need help now"
    assert clean_for_mt("STILL RECOVERING FROM A EARTHQUAKE 6 YEARS AGO", seg).startswith("Still recovering from a")


def test_title_case_headline_common_words_lowercased():
    seg = Segmenter(CASED)
    assert clean_for_mt("Send Help To Haiti After The Hurricane", seg) == "Send help to Haiti after the hurricane"
    assert clean_for_mt("We need Help in Haiti after the storm", seg) == "We need Help in Haiti after the storm"


def test_disaster_type_before_name_lowercased():
    assert clean_for_mt("Hurricane Harvey Damage report") == "Harvey hurricane Damage report"
    assert clean_for_mt("Cyclone Idai and Tropical Storm Imelda") == "Idai cyclone and Imelda tropical storm"
    assert clean_for_mt("The Hurricane is near") == "The Hurricane is near"
    assert clean_for_mt("Pray #HurricaneHarvey", Segmenter(CASED)) == "Pray Harvey hurricane"
    seg = Segmenter(CASED + ["the hurricane season starts", "a long season"] * 3)
    assert clean_for_mt("the Hurricane Season starts", seg) == "The Hurricane Season starts"     # yaygın kelime: sıra korunur


def test_mention_runs_collapsed_and_leading_hashtag_capitalized():
    assert clean_for_mt("@a @b, @c Please help @d") == "@user Please help @user"
    assert clean_for_mt("#earthquakerelief needed", Segmenter(CORPUS)) == "Earthquake aid needed"


def test_has_word_loop():
    assert has_word_loop("önce önce önce önce arayın") and not has_word_loop("önce önce önce arayın")
    assert has_word_loop("Ha Ha Ha", 3) and not has_word_loop("ve bu ve şu ve")


def test_segmenter_vocabulary_ignores_hashtags_urls_mentions():
    seg = Segmenter(["#zzzz word word word", "@qqqq word http://t.co/abc"], min_count=1)
    assert "zzzz" not in seg.counts and "qqqq" not in seg.counts and seg.counts["word"] == 4
