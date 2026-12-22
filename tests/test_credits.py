from autopilot import captions, sources
from autopilot.credits import artist_name, repair


def test_artist_name_strips_html():
    assert artist_name('<a href="//commons.wikimedia.org/wiki/User:Nemo" title="User:Nemo">Nemo</a>') == "Nemo"
    assert artist_name('<div class="fn value">\n<a rel="nofollow" href="https://x.com">Ana &amp; Luis</a></div>') == "Ana & Luis"
    assert artist_name("Plain Name") == "Plain Name"
    assert artist_name("") == "Unknown"


def test_repair_saved_credits():
    assert repair('a href="//commons.wikimedia.org/w/index.php?title=User:Ines_Suarez_R.&amp;action / Wikimedia Commons (CC BY-SA 4.0)',
                  "wikimedia-83543553") == "Ines Suarez R. / Wikimedia Commons (CC BY-SA 4.0)"
    assert repair('a rel="nofollow" class="external text" href="https://www.flickr.com/people/46721 / Wikimedia Commons (CC BY 2.0)',
                  "wikimedia-185815500") == "commons.wikimedia.org/?curid=185815500 / Wikimedia Commons (CC BY 2.0)"
    assert repair("Ana López / Pexels", "pexels-1") == "Ana López / Pexels"


def test_search_and_caption_have_no_html(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"query": {"pages": {"1": {"pageid": 1, "imageinfo": [{"url": "u", "extmetadata": {
                "LicenseShortName": {"value": "CC BY-SA 4.0"},
                "Artist": {"value": '<a href="//x/User:Nemo" title="User:Nemo">Nemo</a>'}}}]}}}}
    monkeypatch.setattr(sources, "http_get", lambda *a, **k: R())
    photo = sources.search_wikimedia("office")[0]
    assert captions.credit_line_for(photo) == "📷 Nemo / Wikimedia Commons (CC BY-SA 4.0)"
