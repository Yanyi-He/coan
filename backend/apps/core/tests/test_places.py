from apps.core.places import city_in, normalize_city


def test_a_city_typed_in_either_language_is_stored_under_its_english_name():
    assert normalize_city("多伦多") == "Toronto"
    assert normalize_city(" markham ") == "Markham"
    assert normalize_city("Smiths Falls") == "Smiths Falls"


def test_a_city_is_shown_in_the_reader_language_and_never_in_chinese_on_the_english_site():
    assert city_in("Markham", "zh") == "万锦"
    assert city_in("Markham", "en") == "Markham"
    assert city_in("Smiths Falls", "zh") == "Smiths Falls"
    assert city_in("某个小镇", "en") == ""


def test_places_read_in_the_reader_s_language():
    from apps.core.places import place_in

    assert place_in("Toronto", "ON", "CA", "en") == "Toronto, ON"
    assert place_in("Toronto", "ON", "CA", "zh") == "安大略省多伦多"
    assert place_in("Sainte-Brigide-d'Iberville", "QC", "CA", "zh") == "魁北克省"  # no English on the Chinese site
    assert place_in("Seattle", "WA", "US", "zh") == "美国"
    assert place_in("", "", "CA", "zh") == "加拿大"
