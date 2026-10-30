"""agent/mt_prep.py — çeviri öncesi temizlik (model gerekmez)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.mt_prep import Segmenter, clean_for_mt, split_hashtag  # noqa: E402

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
    assert clean_for_mt("thanks from#Italy #", seg) == "thanks from Italy"
    assert clean_for_mt("Relief camps open", seg) == "aid camps open"


def test_segmenter_vocabulary_ignores_hashtags_urls_mentions():
    seg = Segmenter(["#zzzz word word word", "@qqqq word http://t.co/abc"], min_count=1)
    assert "zzzz" not in seg.counts and "qqqq" not in seg.counts and seg.counts["word"] == 4
